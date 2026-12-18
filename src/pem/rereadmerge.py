"""The adjudicated rows of the study, with the re-read of the repaired full texts superseding the first reading (Task 17, DEV-11, DEV-14).

Four full texts were found to be missing their tables and were repaired; a fresh pair of readers and a fresh adjudicator then read them again
(data_raw/extraction/reread/adjudication/reread_adj_rows.csv). The returned adjudication files are the study's audit record and are NEVER edited
(adjudicator standing rule 23), so the re-read is merged at READ time: `merge_reread` reads every `*_rows.csv` of the returned folder, and for each
paper the re-read file holds it drops ALL of that paper's returned rows and takes ALL of the re-read rows (paper-level replacement, not row-level
precedence: mixing re-read association rows with first-reading ones for one paper would give a record set no reader ever produced). Each drop is logged,
one row per superseded paper. Nothing on disk is written here.

THE STUDY'S INCLUDED SET HAS TWO ROUTES. A paper both readers agreed on never goes to adjudication: it is in data/extraction/agreed.csv and in no
adjudication file. The adjudicated rows alone are therefore not the whole source of truth (121 of the 128 includes before the merge); `study_papers`
reads both routes, refuses a paper on both, and, given the manifest, a paper on neither.
"""
from pathlib import Path

import pandas as pd

from pem.evidence import EXTRACT_COLUMNS

RETURNED_GLOB = "*_rows.csv"
REREAD_SOURCE = "reread"
ROW_COLUMNS = EXTRACT_COLUMNS + ["source"]
LOG_COLUMNS = ["paper", "original_file", "original_rows", "reread_rows", "original_eligibility", "reread_eligibility", "verdict_changed"]


def _read_rows(path):
    """One adjudicated CSV, strictly: the extraction form's header, no blank paper key. ValueError otherwise, naming the file."""
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if list(frame.columns) != EXTRACT_COLUMNS:
        raise ValueError(f"{Path(path).name}: the header is not the extraction form")
    frame["paper"] = frame["paper"].str.strip()
    if (frame["paper"] == "").any():
        raise ValueError(f"{Path(path).name}: a row has no paper key")
    return frame


def _one_paper_row(frame, where):
    """{paper: eligibility} of the paper rows of `frame`; ValueError unless every paper has exactly one."""
    papers = frame[frame["row_type"] == "paper"]
    problems = [f"{p}: {n} paper rows" for p, n in papers["paper"].value_counts().items() if n != 1]
    problems += [f"{p}: no paper row" for p in sorted(set(frame["paper"]) - set(papers["paper"]))]
    if problems:
        raise ValueError(f"{where}: every paper needs exactly one paper row: " + "; ".join(problems))
    return dict(zip(papers["paper"], papers["eligibility"].str.strip()))


def read_returned(returned_dir) -> pd.DataFrame:
    """Every `*_rows.csv` of the returned adjudication folder, as written, with a `source` column naming the file. A paper in two files raises."""
    files = sorted(Path(returned_dir).glob(RETURNED_GLOB))
    if not files:
        raise ValueError(f"{returned_dir} holds no {RETURNED_GLOB} file")
    frames = []
    for path in files:
        frame = _read_rows(path)
        frame["source"] = path.name
        frames.append(frame)
    rows = pd.concat(frames, ignore_index=True)
    homes = rows.groupby("paper")["source"].nunique()
    if (homes > 1).any():
        raise ValueError("a paper is in more than one returned file: " + ", ".join(sorted(homes[homes > 1].index)))
    _one_paper_row(rows, "returned adjudication rows")
    return rows


def merge_reread(returned_dir, reread_path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(the adjudicated rows with the re-read superseding, the supersession log). ROW_COLUMNS and LOG_COLUMNS; one log row per superseded paper.
    ValueError if a re-read paper was never adjudicated, or has not exactly one paper row. Reads only: no file is written or changed."""
    original = read_returned(returned_dir)
    reread = _read_rows(reread_path)
    reread["source"] = REREAD_SOURCE
    new_verdict = _one_paper_row(reread, "re-read rows")
    old_verdict = _one_paper_row(original, "returned adjudication rows")
    unknown = sorted(set(new_verdict) - set(old_verdict))
    if unknown:
        raise ValueError(f"the re-read holds papers that were never adjudicated, so there is nothing to supersede: {unknown}")
    log = []
    for paper in sorted(new_verdict):
        dropped = original[original["paper"] == paper]
        log.append({"paper": paper, "original_file": dropped["source"].iloc[0], "original_rows": len(dropped),
                    "reread_rows": int((reread["paper"] == paper).sum()), "original_eligibility": old_verdict[paper],
                    "reread_eligibility": new_verdict[paper], "verdict_changed": "yes" if old_verdict[paper] != new_verdict[paper] else "no"})
    kept = original[~original["paper"].isin(set(new_verdict))]
    rows = pd.concat([kept, reread], ignore_index=True)[ROW_COLUMNS]
    return rows, pd.DataFrame(log, columns=LOG_COLUMNS)


def counts(rows) -> dict:
    """papers, rows, and the paper rows' eligibility `include` and `exclude` of an adjudicated-rows frame."""
    papers = rows[rows["row_type"] == "paper"]
    return {"papers": int(rows["paper"].nunique()), "rows": len(rows),
            "include": int((papers["eligibility"].str.strip() == "include").sum()),
            "exclude": int((papers["eligibility"].str.strip() == "exclude").sum())}


AGREED_SOURCE = "agreed.csv"
PAPER_COLUMNS = ["paper", "eligibility", "reason", "route", "source"]


def read_agreed(agreed_path) -> pd.DataFrame:
    """The rows of the papers both readers agreed on (data/extraction/agreed.csv), as written, with `source` = agreed.csv."""
    frame = _read_rows(agreed_path)
    frame["source"] = AGREED_SOURCE
    _one_paper_row(frame, "agreed rows")
    return frame[ROW_COLUMNS]


def study_papers(adjudicated_rows, agreed_rows, manifest_keys=None) -> pd.DataFrame:
    """One row per paper of the study, PAPER_COLUMNS: the paper rows of the adjudicated route (route `adjudicated`) and of the agreed route (`agreed`).
    ValueError if a paper is on both routes, or, when `manifest_keys` (every paper sent to the readers) is given, if the two routes do not
    together hold exactly those papers."""
    out = []
    for route, rows in (("adjudicated", adjudicated_rows), ("agreed", agreed_rows)):
        papers = rows[rows["row_type"] == "paper"].assign(route=route)
        out.append(papers[PAPER_COLUMNS])
    table = pd.concat(out, ignore_index=True)
    both = sorted(table.loc[table["paper"].duplicated(), "paper"])
    if both:
        raise ValueError(f"a paper is on both the adjudicated and the agreed route: {both}")
    if manifest_keys is not None and set(table["paper"]) != set(manifest_keys):
        raise ValueError(f"the two routes do not hold the manifest's papers: missing {sorted(set(manifest_keys) - set(table['paper']))[:3]}, "
                         f"extra {sorted(set(table['paper']) - set(manifest_keys))[:3]}")
    table["eligibility"] = table["eligibility"].str.strip()
    return table.sort_values("paper").reset_index(drop=True)


def study_counts(papers) -> dict:
    """papers, include and exclude of a `study_papers` table, and the include count of each route."""
    included = papers[papers["eligibility"] == "include"]
    return {"papers": len(papers), "include": len(included), "exclude": int((papers["eligibility"] == "exclude").sum()),
            "include_adjudicated": int((included["route"] == "adjudicated").sum()), "include_agreed": int((included["route"] == "agreed").sum())}
