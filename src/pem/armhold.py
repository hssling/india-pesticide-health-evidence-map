"""Backward-arm papers the eligibility rule cannot decide, held OUT of the study PROVISIONALLY for the author (Task 28, DEV-24). A NEW module: nothing deposited is changed.

THE PROBLEM. The backward arm was read by the same readers and adjudicators as the registered round, under the same standing rule 16: an abstract that names no place
leaves `india` EMPTY ("an empty india costs nothing and a guess costs the audit"). `pem.evidence.screen` refuses an empty `india`, so such a paper has no eligibility
decision until the basis of its `india` is established (`pem.armbasis`, the arm's counterpart of DEV-17). Where NO basis can be established (no PMID and no text that names
India; or PubMed shows nothing that names India in the title, abstract, MeSH or authors' addresses) there is no evidence either way: the paper is neither included nor
excluded on a guess about India. It is HELD, here, with the question the author is asked.

THE STATE. A held paper is one of three (STATES): the adjudicator coded it `include` and its `india` is empty with no basis (`included_without_india_basis`: the registered
policy, DEV-17, keeps an `affiliation_only` paper included, but that rests on a recorded Indian address, and here there is none); the adjudicator left eligibility BLANK on purpose
for the rule-level decision and `india` still has no basis (`eligibility_blank_without_india_basis`); or the adjudicator left eligibility blank, `india` now HAS a basis, and the rule
ROUTES the paper back to the adjudicator (`eligibility_blank_rule_cannot_decide`: an unrecognised outcome, or a comparison an abstract does not state, are the rule's own routing
codes), so nobody has decided it. In every state the rule cannot decide.

THE PROVISIONAL ANSWER is always `exclude`, never `include` (`table_problems` refuses anything else), with the reason `insufficient_information` unless the rule or the adjudicator
gives a coded one, which here they never do for a paper the rule cannot run on. It is written to the arm's paper status with the same `decided_by` as DEV-22's provisional
overrides (`pem.eligibilityoverride.DECIDED_BY_PROVISIONAL`), so that `is_provisional` recognises it and the author-hold builder reads it from the one place. The author's answer
replaces a row, with a DEV entry; an answer that a paper is Indian human research adds an `india_basis` row (the author's) or removes the hold, and is applied by a rerun.

`data/extraction/provisional_backward.csv` (TABLE_COLUMNS) holds codes, short reasons and the question: never a title, an abstract or a sentence of a paper. It is read strictly at
read time and checked against the paper rows and the arm's india-basis table (`coverage_problems`): a hold for a paper that has a basis, that does not have an empty `india`, that is
excluded on a coded reason, or that is not in the study is refused as stale, and a paper that needs one and has none is a problem.
"""
import datetime
from pathlib import Path

import pandas as pd

from pem import indiabasis
from pem.eligibilityoverride import DECIDED_BY_PROVISIONAL

TABLE_NAME = "provisional"                         # data/extraction/provisional<suffix>.csv, `suffix` from `pem.arms.names`
TABLE_COLUMNS = ["paper", "state", "decision", "reason", "author_question", "checked_on"]
DECISION = "exclude"
REASON = "insufficient_information"
STATES = ("included_without_india_basis", "eligibility_blank_without_india_basis", "eligibility_blank_rule_cannot_decide")
NEEDS_NO_BASIS = ("eligibility_blank_rule_cannot_decide",)      # a state in which the paper MAY have a basis row (india is resolved; the rule still cannot decide)
DECIDED_BY = DECIDED_BY_PROVISIONAL


def table_path(root, suffix) -> Path:
    return Path(root) / "data" / "extraction" / f"{TABLE_NAME}{suffix}.csv"


def table_problems(table, exclusion_codes=()) -> list:
    """Every problem with a loaded table, as text: wrong columns, a blank or repeated paper, a `state` outside STATES, a decision that is not `exclude` (a provisional include is
    refused), a `reason` that is neither `insufficient_information` nor one of `exclusion_codes`, no `author_question`, a `checked_on` that is not an ISO date."""
    if list(table.columns) != TABLE_COLUMNS:
        return [f"the columns are {list(table.columns)}, not {TABLE_COLUMNS}"]
    problems = []
    for paper in sorted(table.loc[table["paper"].duplicated(), "paper"].unique()):
        problems.append(f"{paper}: more than one row")
    for row in table.to_dict("records"):
        paper = row["paper"]
        if not paper.strip():
            problems.append("a row has no paper key")
        if row["state"] not in STATES:
            problems.append(f"{paper}: state {row['state']!r} is not one of {STATES}")
        if row["decision"] != DECISION:
            problems.append(f"{paper}: decision {row['decision']!r} is not {DECISION!r}: a held paper is never provisionally included")
        if row["reason"] != REASON and row["reason"] not in exclusion_codes:
            problems.append(f"{paper}: reason {row['reason']!r} is neither {REASON!r} nor one of the exclusion codes {tuple(exclusion_codes)}")
        if not row["author_question"].strip():
            problems.append(f"{paper}: no author_question: what the author is asked is the reason the paper is held")
        try:
            datetime.date.fromisoformat(row["checked_on"])
        except ValueError:
            problems.append(f"{paper}: checked_on {row['checked_on']!r} is not an ISO date")
    return problems


def read_table(path, exclusion_codes=()) -> pd.DataFrame:
    """The committed table, strictly: ValueError naming every problem of `table_problems`."""
    table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    problems = table_problems(table, exclusion_codes)
    if problems:
        raise ValueError(f"{Path(path).name}: " + "; ".join(problems))
    return table


def as_lookup(table) -> dict | None:
    """{paper: table row as a dict}. None stays None (no table: nothing is held)."""
    return None if table is None else {r["paper"]: r for r in table.to_dict("records")}


def decision_row(paper, entry) -> dict:
    """The `paper_decisions` row of a held paper: excluded, the entry's reason, decided by the provisional mark, no matched phrase."""
    return {"paper": paper, "status": "excluded", "reason": entry["reason"], "decided_by": DECIDED_BY, "matched_phrase": ""}


def _norm(value) -> str:
    return " ".join(str(value).split()).lower()


def state_of(paper_row, exclusion_codes) -> str | None:
    """The state a paper row would be held in, or None when it needs no hold: its `india` is not empty, or it is excluded on a coded reason (the rule is never run on that)."""
    if not indiabasis.is_empty(paper_row["india"]):
        return None
    eligibility, reason = _norm(paper_row["eligibility"]), _norm(paper_row["reason"])
    if eligibility == "exclude" and reason in exclusion_codes:
        return None
    if eligibility == "include":
        return "included_without_india_basis"
    if eligibility == "":
        return "eligibility_blank_without_india_basis"
    return None


def coverage_problems(paper_rows, basis_lookup, held, exclusion_codes) -> list:
    """Problems between the hold table, the india-basis table and the paper rows. A paper with an EMPTY `india`, not excluded on a coded reason, and coded `include` or left
    blank, needs exactly one of a basis row or a hold. A hold is stale if the paper has a basis row, is not in the study, does not need one, or names the wrong state.
    `paper_rows` is a frame or list of dicts with `paper`, `india`, `eligibility`, `reason`; `basis_lookup` is `pem.indiabasis.as_lookup` (or None); `held` is `as_lookup`."""
    rows = paper_rows.to_dict("records") if hasattr(paper_rows, "to_dict") else list(paper_rows)
    basis_lookup, held = basis_lookup or {}, held or {}
    problems, seen = [], set()
    for row in rows:
        paper = row["paper"]
        seen.add(paper)
        state = state_of(row, exclusion_codes)
        if state is not None and paper not in basis_lookup and paper not in held:
            problems.append(f"{paper}: empty india ({state}) with neither a basis row nor a hold: the rule cannot run on it")
        if paper in held and held[paper]["state"] in NEEDS_NO_BASIS:
            if _norm(row["eligibility"]) != "" or _norm(row["reason"]) != "":
                problems.append(f"{paper}: held as {held[paper]['state']!r} but the adjudicator did not leave eligibility blank")
            elif paper not in basis_lookup:
                problems.append(f"{paper}: held as {held[paper]['state']!r} but the paper has no basis row (it would be held as without a basis)")
        elif paper in held:
            if paper in basis_lookup:
                problems.append(f"{paper}: held and also has a basis row: a paper is resolved or held, not both")
            elif state is None:
                problems.append(f"{paper}: provisional_backward.csv has a row but the paper needs no hold (its india is answered, or it is excluded on a coded reason): a stale row")
            elif held[paper]["state"] != state:
                problems.append(f"{paper}: held as {held[paper]['state']!r} but the paper row says {state!r}")
    for paper in sorted(set(held) - seen):
        problems.append(f"{paper}: provisional_backward.csv has a row for a paper that is not in the study")
    return problems
