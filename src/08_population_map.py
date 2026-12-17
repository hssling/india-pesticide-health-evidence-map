"""Phase 2, step 8: the population labels for the grouping pass, and the grouping read back into data/extraction/population_map.csv.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/08_population_map.py            list the labels of the included papers and write the grouping prompt
  PYTHONPATH=src python src/08_population_map.py collect    read the returned grouping, write data/extraction/population_map.csv

WHAT IS LISTED. One row per paper that is a study at this point (the agreed and adjudicated rows, the eligibility rule, the retraction
check: 09_reconcile.py's own decisions), with the label pass 1 (or the adjudicator) wrote, the first author (the label's first word, which
docs/prompts/extract.md asks for; no author list is held), State, period, sample size and report type. A paper that is not a study never
reaches the grouper. The prompt is the frozen docs/prompts/population_group.md followed by that table, in the prompt's own columns, in
data_raw/extraction/population/prompt.txt.

WHAT COMES BACK is the prompt's `paper,population,group,reason`, one row per paper, in data_raw/extraction/population/returned/*.csv. It is
read strictly: every listed paper exactly once and no other; the label echoed as sent; a group on every row; a reason on every paper that
shares a group; and no label split between groups, because `pem.evidence.link_reports` links papers with the same label into one study
and a grouper that separates two papers the extraction labelled alike has said something the label-keyed map cannot carry (it is a
decision for the author, not a guess here). The map (label, population_id, reason) is what 09_reconcile.py links on; a label it does not
hold is refused there, so a change in which papers are studies sends the run back here.
"""
import importlib
import re
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local

rec = importlib.import_module("09_reconcile")

ROOT = Path(__file__).resolve().parents[1]
LIST_COLUMNS = ["paper", "label", "first_author", "state", "period", "n", "report_type"]
PROMPT_COLUMNS = ["paper", "population", "first_author", "state", "period", "n_total", "report_type"]
RETURN_COLUMNS = ["paper", "population", "group", "reason"]
MAP_COLUMNS = ["label", "population_id", "reason"]
USAGE = "usage: PYTHONPATH=src python src/08_population_map.py  |  PYTHONPATH=src python src/08_population_map.py collect"


def _folder(root):
    return Path(root) / "data_raw" / "extraction" / "population"


def population_rows(papers) -> pd.DataFrame:
    """One row per paper row of `papers` (extraction columns): paper, label (its `population`), first_author (a `first_author` column if
    given, else the label's first word), state, period, n (`n_total`) and report_type, in paper order."""
    papers = papers[papers["row_type"] == "paper"] if "row_type" in papers.columns else papers
    first = papers["first_author"] if "first_author" in papers.columns else papers["population"].map(
        lambda label: (re.split(r"[\s,;]+", str(label).strip()) or [""])[0])
    out = pd.DataFrame({"paper": papers["paper"], "label": papers["population"], "first_author": first, "state": papers["state"],
                        "period": papers["period"], "n": papers["n_total"], "report_type": papers["report_type"]})
    return out.sort_values("paper").reset_index(drop=True)[LIST_COLUMNS]


def grouping_prompt(listed) -> str:
    """The frozen grouping prompt, then the table in the prompt's columns."""
    prompt = (Path(ROOT) / "docs" / "prompts" / "population_group.md").read_text(encoding="utf-8").strip()
    table = listed.rename(columns={"label": "population", "n": "n_total"})[PROMPT_COLUMNS].to_csv(index=False, lineterminator="\n")
    return f"{prompt}\n\n---\n\nThe table to group:\n\n{table}"


def _n(value):
    return " ".join(str(value).split()).lower()


def read_grouping(returned, listed) -> pd.DataFrame:
    """The population map (MAP_COLUMNS, one row per distinct label) from the grouper's returned rows. ValueError, naming every problem."""
    if sorted(returned.columns) != sorted(RETURN_COLUMNS):
        raise ValueError(f"the grouping must have the columns {RETURN_COLUMNS}, not {list(returned.columns)}")
    returned = returned.astype(str).apply(lambda col: col.str.strip())
    sent = dict(zip(listed["paper"], listed["label"]))
    problems = []
    for paper in returned.loc[returned["paper"].duplicated(), "paper"].unique():
        problems.append(f"{paper} is grouped more than once")
    for paper in sorted(set(returned["paper"]) - set(sent)):
        problems.append(f"{paper} was not in the list sent")
    absent = sorted(set(sent) - set(returned["paper"]))
    if absent:
        problems.append(f"{len(absent)} papers were not grouped, for example {absent[:5]}")
    rows = returned.drop_duplicates("paper")
    rows = rows[rows["paper"].isin(sent)]
    for r in rows.to_dict("records"):
        if _n(r["population"]) != _n(sent[r["paper"]]):
            problems.append(f"{r['paper']}: the label returned ({r['population']!r}) is not the label sent ({sent[r['paper']]!r})")
        if not r["group"]:
            problems.append(f"{r['paper']}: the row has an empty group")
    size = rows["group"].value_counts()
    for r in rows.to_dict("records"):
        if r["group"] and size[r["group"]] > 1 and not r["reason"]:
            problems.append(f"{r['paper']}: shares group {r['group']} but gives no reason")
    for label, group in rows.assign(_label=rows["paper"].map(sent).map(_n)).groupby("_label"):
        if group["group"].nunique() > 1:
            problems.append(f"papers with the same label {label!r} were put in different groups {sorted(group['group'].unique())}: "
                            "the map is keyed by label and cannot carry that; decide it with the author")
    if problems:
        raise ValueError("; ".join(problems))
    rows = rows.assign(label=rows["paper"].map(sent))
    out = []
    for _, group in rows.assign(_key=rows["label"].map(_n)).groupby("_key", sort=False):
        out.append({"label": group["label"].iloc[0], "population_id": group["group"].iloc[0],
                    "reason": " ; ".join(dict.fromkeys(r for r in group["reason"] if r))})
    return pd.DataFrame(out, columns=MAP_COLUMNS)


def list_labels(root=ROOT) -> pd.DataFrame:
    """The population_rows of the papers that are studies now."""
    kwargs, _ = rec.load_inputs(root, with_corrections=False, need_map=False)
    tables = rec.build_tables(**kwargs)
    return population_rows(tables.included_papers)


def collect(root=ROOT) -> pd.DataFrame:
    """Read the returned grouping, write data/extraction/population_map.csv, return the map."""
    folder = _folder(root) / "returned"
    files = sorted(folder.glob("*.csv")) if folder.is_dir() else []
    if not files:
        raise ValueError(f"no CSV in {folder}")
    returned = pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False, encoding="utf-8-sig") for f in files], ignore_index=True)
    table = read_grouping(returned, list_labels(root))
    path = Path(root) / "data" / "extraction" / "population_map.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    return table


def main(argv):
    assert_pem_is_local()
    if argv not in ([], ["collect"]):
        sys.exit(USAGE)
    try:
        if argv:
            table = collect(ROOT)
            print(f"{len(table)} labels in {table['population_id'].nunique()} populations: data/extraction/population_map.csv")
        else:
            listed = list_labels(ROOT)
            folder = _folder(ROOT)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "prompt.txt").write_text(grouping_prompt(listed), encoding="utf-8", newline="\n")
            print(f"{len(listed)} papers, {listed['label'].map(_n).nunique()} distinct labels: {folder / 'prompt.txt'}")
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")


if __name__ == "__main__":
    main(sys.argv[1:])
