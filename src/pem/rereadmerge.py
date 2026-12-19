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
FIRST_LOG_COLUMNS = ["paper", "original_file", "original_rows", "reread_rows", "original_eligibility", "reread_eligibility", "verdict_changed"]
LOG_COLUMNS = FIRST_LOG_COLUMNS + ["reread"]
# The re-read rounds, in the order they are merged (Task 24, DEV-21): each lives in data_raw/extraction/<name>/adjudication/. The first is the re-read of the four
# repaired full texts (DEV-11); `reread_02` is the targeted round of two more papers. A round that has not been run yet has no adjudicator output and is skipped.
REREAD_ROUNDS = ("reread", "reread_02")
ROUND_ROWS, ROUND_LOG = "reread_adj_rows.csv", "reread_adj_log.csv"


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


def round_paths(root, name):
    """(rows path, log path) of the re-read round `name` under `root`: data_raw/extraction/<name>/adjudication/reread_adj_{rows,log}.csv."""
    folder = Path(root) / "data_raw" / "extraction" / name / "adjudication"
    return folder / ROUND_ROWS, folder / ROUND_LOG


def select_rounds(candidates) -> list:
    """[(name, rows path, log path)] of the re-read rounds to merge, from the ordered `candidates` of the same form. The first is always kept (it is the registered
    re-read: a missing file is then the reader's error, as before). A later round is kept only when its adjudicator has returned: neither file on disk means the round
    has not run and it is skipped with nothing read; a rows file without its log, or a log without its rows, is a half-written round and ValueError."""
    out = []
    for index, (name, rows, log) in enumerate(candidates):
        rows, log = Path(rows), Path(log)
        if index and not rows.exists() and not log.exists():
            continue
        if index and rows.exists() != log.exists():
            raise ValueError(f"{name}: the adjudication holds {'rows without its log' if rows.exists() else 'a log without its rows'} "
                             f"({rows.name} / {log.name}): a round is read whole or not at all")
        out.append((name, rows, log))
    return out


def present_rereads(root, rounds=REREAD_ROUNDS) -> list:
    """`select_rounds` over the standard layout of `round_paths` under `root`."""
    return select_rounds([(name, *round_paths(root, name)) for name in rounds])


def _named(rereads) -> list:
    """[(name, path)] from a path, or an ordered list of paths or (name, path). A bare path is named `reread` if it is the first, else `reread_<nn>` by position."""
    if isinstance(rereads, (str, Path)):
        rereads = [rereads]
    out = []
    for index, item in enumerate(rereads):
        name, path = item if isinstance(item, tuple) else (REREAD_ROUNDS[0] if index == 0 else f"reread_{index + 1:02d}", item)
        out.append((name, path))
    if len({name for name, _ in out}) != len(out):
        raise ValueError(f"two re-reads share a name: {[name for name, _ in out]}")
    return out


def merge_reread(returned_dir, rereads) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(the adjudicated rows with the re-reads superseding, the supersession log). ROW_COLUMNS and LOG_COLUMNS; one log row per superseded paper, its `reread` column
    naming the re-read that replaced it. `rereads` is one path or an ORDERED list of paths or (name, path): each re-read's papers replace the returned papers, rows
    taking `source` = the re-read's name. ValueError if a re-read paper was never adjudicated, has not exactly one paper row, or is in two re-reads. Reads only: no file
    is written or changed."""
    original = read_returned(returned_dir)
    old_verdict = _one_paper_row(original, "returned adjudication rows")
    log, frames, seen = [], [], {}
    for name, path in _named(rereads):
        reread = _read_rows(path)
        reread["source"] = name
        new_verdict = _one_paper_row(reread, f"re-read rows ({name})")
        unknown = sorted(set(new_verdict) - set(old_verdict))
        if unknown:
            raise ValueError(f"the re-read holds papers that were never adjudicated, so there is nothing to supersede: {unknown}")
        twice = sorted(p for p in new_verdict if p in seen)
        if twice:
            raise ValueError(f"a paper is in more than one re-read: {[(p, seen[p], name) for p in twice]}")
        seen.update({p: name for p in new_verdict})
        for paper in sorted(new_verdict):
            dropped = original[original["paper"] == paper]
            log.append({"paper": paper, "original_file": dropped["source"].iloc[0], "original_rows": len(dropped),
                        "reread_rows": int((reread["paper"] == paper).sum()), "original_eligibility": old_verdict[paper],
                        "reread_eligibility": new_verdict[paper], "verdict_changed": "yes" if old_verdict[paper] != new_verdict[paper] else "no",
                        "reread": name})
        frames.append(reread)
    kept = original[~original["paper"].isin(set(seen))]
    rows = pd.concat([kept] + frames, ignore_index=True)[ROW_COLUMNS]
    return rows, pd.DataFrame(log, columns=LOG_COLUMNS)


def committed_log(log) -> pd.DataFrame:
    """The supersession log as outputs/reread_supersession_log.csv holds it: the `reread` column is written only once a round beyond the first has superseded a
    paper. While the first re-read is the only one the file keeps the seven columns it was committed with (the column would repeat one value on every row)."""
    if set(log["reread"]) <= {REREAD_ROUNDS[0]}:
        return log[FIRST_LOG_COLUMNS]
    return log[LOG_COLUMNS]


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
