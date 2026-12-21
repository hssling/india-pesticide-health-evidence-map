"""The author's scored decisions, applied (Task 32, DEV-29). A NEW module: nothing deposited at v0.1.0 is changed.

`outputs/author_decisions.csv` (`13_author_check.py score`) holds the author's 41 answers, `decision_id, record, kind, answer, note, status`. This module READS it strictly and turns each
kind of answer into the committed override rows the workbook promised (`pem.decisions.APPLIED_TO`); `src/14_apply_decisions.py` writes them, and the reading code reads them back:

  eligibility_registered  keep_excluded  the provisional row of `eligibility_overrides_provisional.csv` becomes a final row of `eligibility_overrides.csv` (same frozen code, `author_question` dropped)
  hold_backward           exclude_<code> a final row in `eligibility_overrides_backward.csv` carrying that frozen code (the paper is NOT in the conflict state that table otherwise settles: its readers
                                         left eligibility blank or coded it include, and the rule could not run; `resolved_exclusions` recognises such a row by the decision, and 19 reads it as a final exclusion)
                          include        an `india_basis_backward.csv` row of basis `author` (the India terms the author's own note names) where the paper has no basis row, and the paper is read again by
                                         the rule. Where the readers left eligibility blank and the rule still routes the paper to an adjudicator who did not decide, the author's `include` stands in for
                                         that missing decision (`author_includes_backward.csv`): the paper is included on the author's word, with whatever association rows it has (here none: it is a zero-row include)
                          every row of `provisional_backward.csv` the answer resolves is removed
  population_group        split          `population_overrides.csv`: one population per report of the group
  kept_apart              merge          `population_overrides.csv`: the reports become one population
  direction               <code>         a `data/verification/corrections.csv` row; `09_reconcile._apply_corrections` then moves `direction_rule` with it (step 3b)
  design_groups / comparison_flag accept a note in DEV-29, no data
  confirm / keep_apart                   no change

A MISSING or unanswered applicable decision is an error, never defaulted, with ONE exception (Task 37, DEV-33): a BLANK answer to a hold (`hold_backward`, status `missing`) is the answer the workbook itself
promises -- "a blank leaves it held, provisionally excluded as insufficient_information" -- so the paper stays a held decision (its row stays in `provisional_backward.csv`, no override row is written). An answer this step does not know how to apply (`include` on a registered provisional row, a `veto`, a free-text name)
is an error too: it needs its own recorded step.
"""
from pathlib import Path

import pandas as pd

from pem import decisions as dec
from pem.eligibilityoverride import TABLE_COLUMNS as OVERRIDE_COLUMNS
from pem.eligibilityoverride import trace_phrase

DECISIONS_PATH = Path("outputs") / "author_decisions.csv"
COLUMNS = ["decision_id", "record", "kind", "answer", "note", "status"]
STATUSES = ("answered", "not_applicable")
HELD_KIND = "hold_backward"                                     # the one kind whose blank answer (status `missing`) is valid: the paper stays held (DEV-33)
APPLIED_ON = "2026-12-20"
DECIDED_BY = "author decision (DEV-29)"
INCLUDES_PATH = Path("data") / "extraction" / "author_includes_backward.csv"
INCLUDES_COLUMNS = ["paper", "decision_id", "ground", "checked_on"]
AUTHOR_BASIS = "author"
SUPPORTED = {"eligibility_registered": ("keep_excluded",), "hold_backward": dec.HOLD, "population_group": dec.GROUP, "kept_apart": dec.KEPT,
             "design_groups": ("accept",), "comparison_flag": ("accept",), "direction": dec.DIRECTION, "unresolved_name": ()}
# the plan lines each exclusion code of a resolved hold stands on (`pem.eligibilityoverride`'s `protocol_basis` form)
PROTOCOL_BASIS = {"not_india": "docs/ANALYSIS_PLAN.md L219; docs/ANALYSIS_PLAN.md L228-229",
                  "no_comparison": "docs/ANALYSIS_PLAN.md L224-225; docs/ANALYSIS_PLAN.md L233-234"}
EXCLUDE_PREFIX = "exclude_"


def read_decisions(root) -> pd.DataFrame:
    """The scored decisions, strictly: ValueError naming every problem (the columns; an id that is not D### or is repeated; a kind that is not one of `pem.decisions.KINDS`; a status that is neither
    `answered` nor `not_applicable` -- a `missing` answer is the author's to give, never defaulted; an answer outside its kind's list or one this step cannot apply; an `include` hold with no
    note; a `not_applicable` row that is not a direction question or carries an answer)."""
    path = Path(root) / DECISIONS_PATH
    if not path.exists():
        raise ValueError(f"{path} is missing: run `13_author_check.py score` first")
    table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    if list(table.columns) != COLUMNS:
        raise ValueError(f"{DECISIONS_PATH.name}: the columns are {list(table.columns)}, not {COLUMNS}")
    problems = []
    for decision in sorted(table.loc[table["decision_id"].duplicated(), "decision_id"].unique()):
        problems.append(f"{decision}: more than one row")
    for r in table.to_dict("records"):
        d = r["decision_id"]
        if not d.startswith("D") or not d[1:].isdigit():
            problems.append(f"{d!r}: not a decision id")
        if r["kind"] not in dec.KINDS:
            problems.append(f"{d}: kind {r['kind']!r} is not one of {dec.KINDS}")
            continue
        if r["status"] == "missing" and r["kind"] == HELD_KIND and not r["answer"]:
            continue                                        # a blank answer to a hold leaves the paper held, provisionally excluded as insufficient_information (DEV-33)
        if r["status"] not in STATUSES:
            problems.append(f"{d}: status {r['status']!r} is not answered or not_applicable: an unanswered decision is the author's to answer, never defaulted")
            continue
        if r["status"] == "not_applicable":
            if r["kind"] != "direction" or r["answer"]:
                problems.append(f"{d}: only a direction question can be not_applicable, and it carries no answer")
            continue
        if not r["answer"]:
            problems.append(f"{d}: answered but no answer")
        elif r["answer"] not in SUPPORTED[r["kind"]]:
            problems.append(f"{d} ({r['kind']}): {r['answer']!r} is not an answer this step applies ({', '.join(SUPPORTED[r['kind']]) or 'none'}); it needs its own recorded step")
        if r["kind"] == "hold_backward" and r["answer"] == "include" and not r["note"].strip():
            problems.append(f"{d}: an include answer to a hold needs the author's note saying where the paper states its people live")
    if problems:
        raise ValueError(f"{DECISIONS_PATH.name}: " + "; ".join(problems))
    return table


def answered(decisions, kind) -> pd.DataFrame:
    return decisions[(decisions["kind"] == kind) & (decisions["status"] == "answered")].reset_index(drop=True)


def hold_exclusions(decisions) -> dict:
    """{paper: frozen exclusion code} of the `exclude_<code>` answers to the arm's holds. ValueError for a code the plan does not freeze."""
    out = {}
    for r in answered(decisions, "hold_backward").to_dict("records"):
        if r["answer"].startswith(EXCLUDE_PREFIX):
            out[r["record"]] = r["answer"][len(EXCLUDE_PREFIX):]
    unknown = {p: c for p, c in out.items() if c not in dec.HOLD_REASONS}
    if unknown:
        raise ValueError(f"exclusion codes the plan does not freeze: {unknown}")
    return out


def hold_held(decisions) -> dict:
    """{paper: decision_id} of the holds the author left blank: the paper stays a held decision, provisionally excluded as `insufficient_information` (DEV-33)."""
    return {r["record"]: r["decision_id"] for r in decisions[(decisions["kind"] == HELD_KIND) & (decisions["status"] == "missing")].to_dict("records")}


def hold_includes(decisions) -> dict:
    """{paper: (decision_id, the author's note)} of the `include` answers to the arm's holds."""
    return {r["record"]: (r["decision_id"], r["note"].strip()) for r in answered(decisions, "hold_backward").to_dict("records") if r["answer"] == "include"}


def registered_kept_excluded(decisions) -> dict:
    """{paper: decision_id} of the registered round's provisional exclusions the author confirmed."""
    return {r["record"]: r["decision_id"] for r in answered(decisions, "eligibility_registered").to_dict("records")}


def direction_answers(decisions) -> dict:
    """{record_id: (decision_id, direction)} of the answered direction questions."""
    return {r["record"]: (r["decision_id"], r["answer"]) for r in answered(decisions, "direction").to_dict("records")}


def exclusion_row(paper, code, outcome, checked_on=APPLIED_ON) -> dict:
    """The `eligibility_overrides_backward.csv` row (`pem.eligibilityoverride.TABLE_COLUMNS`) of a resolved hold: the frozen code, the plan lines it stands on, and what the deposited
    rule's reading of the paper's outcome text gives (the table says what the rule did and `trace_phrase` re-derives it). ValueError where the rule gives no group or the code has no plan basis."""
    if code not in PROTOCOL_BASIS:
        raise ValueError(f"{paper}: no plan basis is recorded for the exclusion code {code!r}")
    group, phrase = trace_phrase(outcome)
    if group is None or not phrase:
        raise ValueError(f"{paper}: the rule's outcome reading gives no group for {outcome!r}, so the table row cannot say what the rule did")
    return dict(zip(OVERRIDE_COLUMNS, [paper, "exclude", code, PROTOCOL_BASIS[code], group, phrase, checked_on]))


def basis_row(paper, note, terms, checked_on=APPLIED_ON) -> dict:
    """The `india_basis_backward.csv` row of an `include` answer: basis `author`, india `yes`, evidence the registered India terms the author's own note names (whole words). ValueError when
    the note names none: the author's include has to say where the people live."""
    from pem import indiabasis
    found = indiabasis.matched_terms(note, terms)
    if not found:
        raise ValueError(f"{paper}: the author's note names no India term of the registered list: an include has to say where the people live")
    return {"paper": paper, "basis": AUTHOR_BASIS, "india": "yes", "evidence": indiabasis.SEPARATOR.join(found), "checked_on": checked_on}


def correction_row(record_id, current, proposed, answer, decision_id) -> dict:
    """The `data/verification/corrections.csv` row (record_id, field, primary, verifier, decision, reason) of a direction answer: `current` is what the combined table reads now, `proposed` the
    verification re-read's suggestion (the direction recheck's `adjudicator` column), the reason the author's decision and nothing from a paper."""
    return {"record_id": record_id, "field": "direction", "primary": current, "verifier": proposed, "decision": answer,
            "reason": f"author decision {decision_id} (DEV-29): the direction of the antibody titre, which is what the comparison measured"}


# ---- the files the reading code reads ---------------------------------------------------------------------------------------

def read_includes(root, suffix="_backward") -> pd.DataFrame:
    """The author's includes of papers the rule cannot decide (`author_includes_backward.csv`), strictly; an empty frame when the round has none."""
    path = Path(root) / INCLUDES_PATH.parent / f"author_includes{suffix}.csv"
    if not path.exists():
        return pd.DataFrame(columns=INCLUDES_COLUMNS)
    table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    problems = []
    if list(table.columns) != INCLUDES_COLUMNS:
        raise ValueError(f"{path.name}: the columns are {list(table.columns)}, not {INCLUDES_COLUMNS}")
    for paper in sorted(table.loc[table["paper"].duplicated(), "paper"].unique()):
        problems.append(f"{paper}: more than one row")
    for r in table.to_dict("records"):
        if not r["paper"].strip() or not r["decision_id"].strip() or not r["ground"].strip():
            problems.append(f"{r['paper']!r}: a row needs a paper, a decision and the ground the rule could not decide on")
        try:
            pd.Timestamp(r["checked_on"])
        except ValueError:
            problems.append(f"{r['paper']}: checked_on {r['checked_on']!r} is not a date")
    if problems:
        raise ValueError(f"{path.name}: " + "; ".join(problems))
    return table


def includes_lookup(root, decisions=None, suffix="_backward") -> dict:
    """{paper: row} of the author's includes, each checked against the scored decision it names (an `include` answer to that paper's hold)."""
    table = read_includes(root, suffix)
    if table.empty:
        return {}
    decisions = read_decisions(root) if decisions is None else decisions
    given = {p: d for p, (d, _) in hold_includes(decisions).items()}
    bad = [f"{r['paper']}: decision {r['decision_id']!r} is not the author's include for it" for r in table.to_dict("records") if given.get(r["paper"]) != r["decision_id"]]
    if bad:
        raise ValueError(f"author_includes{suffix}.csv: " + "; ".join(bad))
    return {r["paper"]: r for r in table.to_dict("records")}


def resolved_exclusions(root, overrides, decisions=None) -> dict:
    """{paper: override row} of the rows of an `eligibility_overrides_backward.csv` frame (`overrides`, or None) that are the author's resolved holds: a row for a paper the scored decisions
    exclude as `exclude_<code>`, carrying that code. ValueError where such a paper's row carries another code. Rows of other papers are the DEV-19/DEV-24 conflict rows and are not returned."""
    if overrides is None or overrides.empty:
        return {}
    path = Path(root) / DECISIONS_PATH
    if decisions is None:
        if not path.exists():
            return {}
        decisions = read_decisions(root)
    wanted = hold_exclusions(decisions)
    out = {}
    for r in overrides.to_dict("records"):
        if r["paper"] in wanted:
            if r["reason"] != wanted[r["paper"]]:
                raise ValueError(f"{r['paper']}: the override row says {r['reason']!r}, the author's decision {wanted[r['paper']]!r}")
            out[r["paper"]] = r
    return out
