"""Phase 2, step 8: the population labels for the grouping pass, and the grouping read back into data/extraction/population_map.csv.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/08_population_map.py            list the labels of the included papers and write the grouping prompt
  PYTHONPATH=src python src/08_population_map.py collect    read the returned grouping, write data/extraction/population_map.csv
  PYTHONPATH=src python src/08_population_map.py --union           the same listing over BOTH rounds (Task 29, DEV-25): the registered round's studies and the backward arm's
                                                                   included papers, written to data_raw/extraction/population_union/prompt.txt
  PYTHONPATH=src python src/08_population_map.py collect --union   read the union grouping, write data/extraction/population_map_union.csv and
                                                                   outputs/population_union_vs_registered.csv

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

THE UNION (Task 29). The evidence map reports ONE set of studies, and an arm paper can be another report of a population the registered round holds, so the two rounds are
grouped together, in one session of the same frozen prompt over every included paper of both. The registered round's rows are exactly `list_labels`; the arm's are
`19_reconcile_backward.included_papers` (code, not its committed tables; the provisional holds are not included and are not sent). A `source` column (registered / backward)
is kept on this side and is NOT in the prompt: the prompt's columns are frozen. Labels are keyed by `_n`; the same label on a registered paper and an arm paper would force them
into one study without anybody having decided it, so that is a ValueError naming the labels, never a silent merge. The registered-only map (population_map.csv) is unchanged: it is
the registered round's own record. Where the union groups two REGISTERED papers differently from it, the pair is written to outputs/population_union_vs_registered.csv, not
corrected by hand.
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
USAGE = "usage: PYTHONPATH=src python src/08_population_map.py [collect] [--union]"
UNION_COLUMNS = LIST_COLUMNS + ["source"]
COMPARISON_COLUMNS = ["paper_a", "paper_b", "together_registered", "together_union"]
SOURCES = ("registered", "backward")


def _folder(root, union=False):
    return Path(root) / "data_raw" / "extraction" / ("population_union" if union else "population")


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


def label_clashes(listed) -> dict:
    """{label as `_n` normalises it: the papers of each round that carry it} for every label held by papers of BOTH rounds. `listed` has a `source` column."""
    keyed = listed.assign(_key=listed["label"].map(_n))
    out = {}
    for key, group in keyed.groupby("_key"):
        if group["source"].nunique() > 1:
            out[key] = {s: sorted(g["paper"]) for s, g in group.groupby("source")}
    return out


def union_listing(registered, arm) -> pd.DataFrame:
    """The registered round's rows (`population_rows`) and the arm's, as one table in UNION_COLUMNS, sorted by paper. ValueError, naming each, when a paper is in both
    rounds or a label is carried by papers of both (the label-keyed map would join them without anyone deciding it)."""
    union = pd.concat([registered.assign(source="registered"), arm.assign(source="backward")], ignore_index=True)
    problems = []
    twice = sorted(set(registered["paper"]) & set(arm["paper"]))
    if twice:
        problems.append(f"{len(twice)} papers are listed in both rounds: {twice[:5]}")
    for label, by_round in label_clashes(union).items():
        problems.append(f"the label {label!r} is on papers of both rounds ({by_round}); the map is keyed by label and would join them, decide it with the author")
    if problems:
        raise ValueError("; ".join(problems))
    return union.sort_values("paper").reset_index(drop=True)[UNION_COLUMNS]


def list_union(root=ROOT) -> pd.DataFrame:
    """The union listing: `list_labels` for the registered round and `19_reconcile_backward.included_papers` for the arm."""
    arm = importlib.import_module("19_reconcile_backward")
    return union_listing(list_labels(root), population_rows(arm.included_papers(root)))


def pair_changes(groups_a, groups_b, papers, name_a, name_b) -> pd.DataFrame:
    """One row (paper_a, paper_b, together_<name_a>, together_<name_b>) for every pair of `papers` that is in one group in one grouping and not in the other. `groups_a` and
    `groups_b` map paper -> the grouping's own group id (ids are names within one session, so only equality is compared). A paper missing from either is a ValueError."""
    papers = sorted(papers)
    missing = [p for p in papers if p not in groups_a or p not in groups_b]
    if missing:
        raise ValueError(f"papers absent from one of the two groupings: {missing[:5]}")
    columns = ["paper_a", "paper_b", f"together_{name_a}", f"together_{name_b}"]
    rows = []
    for i, a in enumerate(papers):
        for b in papers[i + 1:]:
            together = (groups_a[a] == groups_a[b], groups_b[a] == groups_b[b])
            if together[0] != together[1]:
                rows.append(dict(zip(columns, [a, b, "yes" if together[0] else "no", "yes" if together[1] else "no"])))
    return pd.DataFrame(rows, columns=columns)


def groups_by_paper(label_map, listed) -> dict:
    """{paper: population_id} for the papers of `listed`, through the label-keyed map."""
    by_label = {_n(a): b for a, b in zip(label_map["label"], label_map["population_id"])}
    missing = sorted({label for label in listed["label"] if _n(label) not in by_label})
    if missing:
        raise ValueError(f"labels absent from the map: {missing[:5]}")
    return {paper: by_label[_n(label)] for paper, label in zip(listed["paper"], listed["label"])}


def togetherness_changes(registered_map, union_map, registered_listed) -> pd.DataFrame:
    """One row (COMPARISON_COLUMNS) for every pair of REGISTERED papers (`registered_listed`: paper, label) that are in one population in one map and not in the other.
    A pair is together when their labels carry the same population_id; population ids are the grouper's own names for a session, so only the equality is compared."""
    try:
        reg, uni = groups_by_paper(registered_map, registered_listed), groups_by_paper(union_map, registered_listed)
    except ValueError as err:
        raise ValueError(str(err).replace("absent from the map", "absent from one of the two maps")) from None
    return pair_changes(reg, uni, reg, "registered", "union")


AUTHOR_CHECK_COLUMNS = ["group", "papers", "n_papers", "rounds", "n_values", "n_differ", "registered_map_kept_apart", "run1_kept_apart", "author_decision"]
NOT_STATED = "not stated"


def author_check_table(listed, union_groups, registered_groups, run1_groups=None) -> pd.DataFrame:
    """One row for every group of the union grouping that holds more than one paper (AUTHOR_CHECK_COLUMNS), for the author to confirm or split.
    `n_values` is `paper=n` for each paper from the listing's n column (blank is `not stated`); `n_differ` is `yes` when the papers' n are not all the same (a stated n and a
    blank one differ); `registered_map_kept_apart` is `yes` when the registered-only map put two of the group's REGISTERED papers in different populations (`n/a` with fewer
    than two); `run1_kept_apart` is the same for the first union run over the papers present in it (`n/a` with fewer than two there, `not run` without that run). `author_decision`
    is empty: the author's answer (confirm or split) is a later, committed override, which is not built here."""
    info = listed.set_index("paper")
    rows = []
    for group in sorted(set(union_groups.values())):
        papers = sorted(p for p, g in union_groups.items() if g == group)
        if len(papers) < 2:
            continue
        n = {p: (str(info.at[p, "n"]).strip() or NOT_STATED) for p in papers}
        registered = [p for p in papers if info.at[p, "source"] == "registered"]
        rounds = ", ".join(f"{s} {sum(info.at[p, 'source'] == s for p in papers)}" for s in SOURCES if any(info.at[p, "source"] == s for p in papers))

        def apart(members, groups):
            members = [p for p in members if p in groups]
            return "n/a" if len(members) < 2 else ("yes" if len({groups[p] for p in members}) > 1 else "no")
        rows.append({"group": group, "papers": "; ".join(papers), "n_papers": str(len(papers)), "rounds": rounds,
                     "n_values": "; ".join(f"{p}={v}" for p, v in n.items()), "n_differ": "yes" if len(set(n.values())) > 1 else "no",
                     "registered_map_kept_apart": apart(registered, registered_groups),
                     "run1_kept_apart": "not run" if run1_groups is None else apart(papers, run1_groups), "author_decision": ""})
    return pd.DataFrame(rows, columns=AUTHOR_CHECK_COLUMNS)


def read_superseded(root):
    """The first union run's grouping as {paper: group}, from data_raw/extraction/population_union/returned_superseded/*.csv, or None when there is no such folder. Read as is
    (the file is the controller's record and is never edited); only `paper` and `group` are used."""
    folder = _folder(root, True) / "returned_superseded"
    files = sorted(folder.glob("*.csv")) if folder.is_dir() else []
    if not files:
        return None
    frame = pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False, encoding="utf-8-sig") for f in files], ignore_index=True)
    if frame["paper"].duplicated().any():
        raise ValueError("the superseded grouping names a paper more than once")
    return dict(zip(frame["paper"].str.strip(), frame["group"].str.strip()))


def _returned(root, union=False) -> pd.DataFrame:
    folder = _folder(root, union) / "returned"
    files = sorted(folder.glob("*.csv")) if folder.is_dir() else []
    if not files:
        raise ValueError(f"no CSV in {folder}")
    return pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False, encoding="utf-8-sig") for f in files], ignore_index=True)


def collect_union(root=ROOT, listed=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read the union grouping (as strictly as `read_grouping`) and write, under `root`:
      data/extraction/population_map_union.csv          the union map (MAP_COLUMNS)
      outputs/population_union_vs_registered.csv        the pairs of REGISTERED papers the union groups differently from the registered-only map
      outputs/population_union_author_check.csv         every multi-paper group of the union, for the author (AUTHOR_CHECK_COLUMNS, `author_decision` empty)
    and, when the first, superseded run is on disk (returned_superseded/):
      data/extraction/population_union_run1.csv         that run's grouping, paper -> group (ids only)
      outputs/population_union_vs_run1.csv              the pairs of papers present in both runs that the two runs group differently
    Returns (the union map, the registered comparison). `listed` is `list_union(root)` unless given (tests give it). The registered-only map is read, never written."""
    root = Path(root)
    listed = list_union(root) if listed is None else listed
    table = read_grouping(_returned(root, union=True), listed)
    registered_map = pd.read_csv(root / "data" / "extraction" / "population_map.csv", dtype=str, keep_default_na=False, encoding="utf-8")
    registered = listed[listed["source"] == "registered"]
    changes = togetherness_changes(registered_map, table, registered)
    union_groups = groups_by_paper(table, listed)
    run1 = read_superseded(root)
    outputs = [(table, root / "data" / "extraction" / "population_map_union.csv"), (changes, root / "outputs" / "population_union_vs_registered.csv"),
               (author_check_table(listed, union_groups, groups_by_paper(registered_map, registered), run1), root / "outputs" / "population_union_author_check.csv")]
    if run1 is not None:
        both = sorted(set(run1) & set(listed["paper"]))
        outputs += [(pd.DataFrame({"paper": sorted(run1), "group": [run1[p] for p in sorted(run1)]}), root / "data" / "extraction" / "population_union_run1.csv"),
                    (pair_changes(run1, union_groups, both, "run1", "union"), root / "outputs" / "population_union_vs_run1.csv")]
    for frame, path in outputs:
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    return table, changes


def collect(root=ROOT) -> pd.DataFrame:
    """Read the returned grouping, write data/extraction/population_map.csv, return the map."""
    table = read_grouping(_returned(root), list_labels(root))
    path = Path(root) / "data" / "extraction" / "population_map.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    return table


def main(argv):
    assert_pem_is_local()
    if argv not in ([], ["collect"], ["--union"], ["collect", "--union"]):
        sys.exit(USAGE)
    try:
        if argv == ["collect", "--union"]:
            table, changes = collect_union(ROOT)
            print(f"{len(table)} labels in {table['population_id'].nunique()} populations: data/extraction/population_map_union.csv; "
                  f"{len(changes)} registered pairs grouped differently from the registered-only map: outputs/population_union_vs_registered.csv")
        elif argv == ["collect"]:
            table = collect(ROOT)
            print(f"{len(table)} labels in {table['population_id'].nunique()} populations: data/extraction/population_map.csv")
        else:
            union = argv == ["--union"]
            listed = list_union(ROOT) if union else list_labels(ROOT)
            folder = _folder(ROOT, union)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "prompt.txt").write_text(grouping_prompt(listed), encoding="utf-8", newline="\n")
            by_round = f" ({', '.join(f'{n} {s}' for s, n in listed['source'].value_counts().items())})" if union else ""
            print(f"{len(listed)} papers{by_round}, {listed['label'].map(_n).nunique()} distinct labels: {folder / 'prompt.txt'}")
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")


if __name__ == "__main__":
    main(sys.argv[1:])
