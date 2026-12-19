"""Papers that are INCLUDED and have NO association row, admitted by name (Task 25, DEV-22). A NEW module: nothing deposited at v0.1.0 is changed.

THE PROBLEM. `src/09_reconcile.py` refused every included paper with no association row ("included but has no association row"): a study that counts for no
pesticide may be a gap in the extraction, and a silent zero hides a lost result. Two papers are not a gap. The adjudicator's standing rule 14 says that an otherwise
eligible paper whose molecule has no analysed result "is still INCLUDED with zero association rows; say so in the log", and the plan agrees that a study counts for a
pesticide only through an association record (docs/ANALYSIS_PLAN.md L44, L304): so such a paper counts as an included study and adds to no molecule's count.

THE LAYER. `data/extraction/zero_row_includes.csv` (TABLE_COLUMNS: `paper`, `evidence`) lists the papers, and each row POINTS AT the log line in which the adjudicator
said it: `evidence` is `<returned log file>:<key>/<field>` (for example `adj_full_10_log.csv:pmid:35050157 | tricyclazole | other_solid_cancer/agreed:row`), the key and
field of one line of a file in data_raw/extraction/adjudication/returned/. The table holds codes and file names only, never a title, an abstract or a sentence of a paper.

READ STRICTLY, AT READ TIME. The table is read by `read_table` (the columns, a blank or repeated paper, an evidence that is not of that form or whose key is not the
paper's). `src/09_reconcile.py` applies a row in ONE state only: the paper is included by the rule and has no association row. A listed paper that is in any other state
(it has association rows, or it is excluded, or it is not in the study) is REFUSED as stale; an included paper with no association row that is NOT listed stays a problem,
as before. `evidence_problems` checks the evidence against the returned log files themselves: the file exists, it holds a line with that key and field, that line says
the paper is included with zero association rows, and the paper was not superseded by a re-read (a superseded paper's first-reading lines describe rows that no longer
exist). A returned file is never edited (standing rule 23).
"""
import re
from pathlib import Path

import pandas as pd

TABLE_PATH = Path("data") / "extraction" / "zero_row_includes.csv"
TABLE_COLUMNS = ["paper", "evidence"]
LOG_COLUMNS = ["key", "field", "pass1", "pass2", "decision", "reason"]
SAYS = re.compile(r"zero association rows", re.IGNORECASE)
_EVIDENCE = re.compile(r"^(?P<file>[A-Za-z0-9_.\-]+_log\.csv):(?P<key>.+)/(?P<field>[^/]+)$")


def _spaces(text) -> str:
    return " ".join(str(text).split())


def parse_evidence(evidence):
    """(file, key, field) of an evidence string, or None when it is not `<file>_log.csv:<key>/<field>`. The key is returned with its spaces as single spaces."""
    match = _EVIDENCE.match(str(evidence).strip())
    if not match:
        return None
    return match.group("file"), _spaces(match.group("key")), match.group("field").strip()


def table_problems(table) -> list:
    """Every problem with a loaded table, as text: wrong columns, a blank or repeated paper, an evidence that is not `<log file>:<key>/<field>`, or whose key does not
    begin with the paper."""
    if list(table.columns) != TABLE_COLUMNS:
        return [f"the columns are {list(table.columns)}, not {TABLE_COLUMNS}"]
    problems = []
    for paper in sorted(table.loc[table["paper"].duplicated(), "paper"].unique()):
        problems.append(f"{paper}: more than one row")
    for row in table.to_dict("records"):
        paper = row["paper"]
        if not paper.strip():
            problems.append("a row has no paper key")
            continue
        parsed = parse_evidence(row["evidence"])
        if parsed is None:
            problems.append(f"{paper}: evidence {row['evidence']!r} is not `<log file>:<key>/<field>`")
        elif parsed[1].split("|")[0].strip() != paper:
            problems.append(f"{paper}: the evidence line {parsed[1]!r} is not a line about this paper")
    return problems


def read_table(path) -> pd.DataFrame:
    """The committed table, strictly: ValueError naming every problem of `table_problems`."""
    table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    problems = table_problems(table)
    if problems:
        raise ValueError(f"{Path(path).name}: " + "; ".join(problems))
    return table


def as_lookup(table) -> dict | None:
    """{paper: evidence}. None stays None (no table: nothing is admitted)."""
    return None if table is None else dict(zip(table["paper"], table["evidence"]))


def evidence_problems(lookup, returned_dir, superseded=()) -> list:
    """Problems with the evidence of each listed paper, against the returned log files in `returned_dir`: the file is there, it has a line with the evidence's key and field,
    that line (its decision or its reason) says the paper is included with zero association rows, and the paper is not in `superseded`."""
    problems, cache = [], {}
    for paper, evidence in sorted((lookup or {}).items()):
        file, key, name = parse_evidence(evidence)
        if paper in set(superseded):
            problems.append(f"{paper}: a re-read superseded the paper, so a line of its first reading ({file}) describes rows that no longer exist")
            continue
        path = Path(returned_dir) / file
        if not path.exists():
            problems.append(f"{paper}: the evidence file {file} is not in {returned_dir}")
            continue
        if file not in cache:
            log = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
            if list(log.columns) != LOG_COLUMNS:
                problems.append(f"{paper}: {file} has the header {list(log.columns)}, not {LOG_COLUMNS}")
                cache[file] = None
                continue
            cache[file] = log
        log = cache[file]
        if log is None:
            continue
        lines = log[(log["key"].map(_spaces) == key) & (log["field"].str.strip() == name)]
        if lines.empty:
            problems.append(f"{paper}: {file} has no line with key {key!r} and field {name!r}")
        elif not any(SAYS.search(f"{r['decision']} {r['reason']}") for r in lines.to_dict("records")):
            problems.append(f"{paper}: the line {key!r} / {name!r} of {file} does not say the paper is included with zero association rows")
    return problems
