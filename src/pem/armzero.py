"""The backward arm's one included paper with no association row, admitted by name (Task 28, DEV-24). A NEW module: nothing deposited is changed.

`pem.zerorowinclude` admits an included paper with no association row only by a committed row that points at the returned log line in which the adjudicator SAID so (standing rule 14:
"say so in the log"), and `evidence_problems` checks that the line says "zero association rows". The arm has one such paper (doi:10.9790/3008-09545563) and the adjudicator did NOT log
it: the line is in the adjudicator's REPORT (`arm-adj-adj_bfull_02-report.md`: "no association row; included with zero rows"), which is not in the repository, and the returned log holds
only the paper's `eligibility` line (`include`, chlorpyrifos measured in serum of cases, controls present). A returned file is never edited (standing rule 23), so the line cannot be added.

`evidence_problems` here is the check that can be made from the returned files, and it is weaker than the registered round's, on purpose and disclosed (DEV-24): the table is read by
`pem.zerorowinclude.read_table` (the same columns and the same form of evidence); the evidence line must exist in the named returned log file, be about the paper, and decide `include`; and the
paper's returned rows must hold a paper row and NO association row (the adjudicator wrote none, which is what "included with zero rows" means). That the adjudicator MEANT zero rows rather than
forgot them rests on the report, which DEV-24 quotes.
"""
from pathlib import Path

import pandas as pd

from pem import rereadmerge, zerorowinclude
from pem.zerorowinclude import LOG_COLUMNS, parse_evidence


def _spaces(text) -> str:
    return " ".join(str(text).split())


def evidence_problems(lookup, returned_dir, superseded=()) -> list:
    """Problems with the evidence of each listed paper (`lookup` is `pem.zerorowinclude.as_lookup`), against the returned files in `returned_dir` (the arm has no re-read, so
    `superseded` is empty and unused: the signature is `pem.zerorowinclude.evidence_problems`'s, which `09_reconcile.load_inputs` calls through its `zero_evidence` argument): the log
    file is there, it has a line with the evidence's key and field, that line's decision begins with `include`, and the returned rows hold a paper row for the paper and no association row."""
    rows = rereadmerge.read_returned(returned_dir)
    problems, cache = [], {}
    for paper, evidence in sorted((lookup or {}).items()):
        parsed = parse_evidence(evidence)
        if parsed is None:
            problems.append(f"{paper}: evidence {evidence!r} is not `<log file>:<key>/<field>`")
            continue
        file, key, name = parsed
        path = Path(returned_dir) / file
        if not path.exists():
            problems.append(f"{paper}: the evidence file {file} is not in {returned_dir}")
            continue
        if file not in cache:
            log = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
            cache[file] = log if list(log.columns) == LOG_COLUMNS else None
        log = cache[file]
        if log is None:
            problems.append(f"{paper}: {file} has the wrong header")
            continue
        lines = log[(log["key"].map(_spaces) == key) & (log["field"].str.strip() == name)]
        if lines.empty:
            problems.append(f"{paper}: {file} has no line with key {key!r} and field {name!r}")
        elif not any(str(d).strip().lower().startswith("include") for d in lines["decision"]):
            problems.append(f"{paper}: the line {key!r} / {name!r} of {file} does not decide `include`")
        mine = rows[rows["paper"] == paper]
        if mine[mine["row_type"] == "paper"].empty:
            problems.append(f"{paper}: the adjudicated rows hold no paper row for it")
        if not mine[mine["row_type"] == "association"].empty:
            problems.append(f"{paper}: the adjudicated rows hold association rows for it, so it is not a zero-row include")
    return problems


read_table, as_lookup = zerorowinclude.read_table, zerorowinclude.as_lookup
