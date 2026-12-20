"""Phase 2, step 13: the author-check workbook, and its scoring. The study's ONE human audit.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/13_author_check.py                     draw the sample; write the workbook and the key
  PYTHONPATH=src python src/13_author_check.py score RETURNED.xlsx  read the author's returned workbook; write the result
  (either with --registered: the registered round alone, without the `decisions` sheet: the reading of Task 13)

INPUTS (the combined tables of 20_combine.py, after verification and adjudication; with --registered, 09_reconcile.py's own):
  data/extraction/records_combined.csv     the association records: `record_id`, `layer` and the columns of `pem.check.AUTHOR_FIELD_COLUMNS`
  data/extraction/exclusions_combined.csv  the papers excluded at full text (`paper`, `stage`, `reason`, `matched_phrase`); the arm's `no_pesticide_exposure` is carried as `out_of_scope_outcome`
  and, for the `decisions` sheet (`pem.decisions`): data/extraction/eligibility_overrides_provisional.csv, provisional_backward.csv, paper_status_combined.csv,
  outputs/population_union_author_check.csv, data/extraction/author_hold_informational.csv, data/verification/direction_recheck.csv

THE COMBINED POOLS (DEV-27). The draw is the one of Task 13 (seed 27, 60 records stratified by layer, 20 exclusions) over the combined pools, except that the pools do NOT hold what the author
decides on the `decisions` sheet: the unresolved records (the author cannot answer a pesticide that was never placed: it is a decision), the records of the papers and studies of the direction
decisions and of the design_groups and comparison_flag questions (a decision shows the extracted direction, design or comparison; a blind item must not), and the papers whose exclusion is provisional (their exclusion IS the decision). The draw says how many it left out.

THE DRAW (plan, "Verification and the author check"): seed 27, 60 association records stratified by layer (`pem.check.draw_sample`) and 20
papers excluded at full text (`pem.check.draw_excluded`); fewer than that in a pool gives all of them. Both draws are made HERE and the
frames are handed to `pem.check.write_sample`, which does not draw: it writes the frames it is given and repeats `n` and `n_excluded` on its
`draw` sheet, so handing it a whole pool would write a workbook of every record whose own audit sheet claims 60. The workbook is read back
and must hold exactly the drawn items; the sample is a deposited fact and never depends on re-running `random.sample` on another Python
version. A draw is never repeated: an existing workbook or key stops the run.

An excluded paper has no `record_id` in exclusions.csv; its id is its `paper` key. Only full-text exclusions are audited (plan:
title-and-abstract exclusions are NOT audited; that is the study's largest standing weakness and is disclosed); the pool is refused, not
filtered, if it holds any other stage. WITHIN the full-text exclusions the draw is made from the reasons a reader of the paper can audit: not
`duplicate_text`, `not_obtained_text` (the text is not the paper) or the poisoning codes (the plan: the author "is not asked to settle poisoning
records"). DEV-11.

WHAT THE AUTHOR SEES (DEV-11). The `sample` sheet is a set of ITEMS, numbered 1 to 80 in a seeded shuffle, so that position carries no information, each with its
paper and the pesticide as printed (the locator), never the internal record id (`paper | pesticide | outcome group`, which would hand over the
`outcome_group` answer). It shows nothing the extraction found except two code-made facts and one text: `text_read` (full or abstract_only,
which decides `rob_tier` by rule) and, for an association record, `outcome_as_extracted`, which is shown because `outcome` is free text that no
independent reader reproduces, so that field is scored as a verdict (yes / no: does this describe the paper's outcome) and its key is `yes`.
It is the ONLY field whose extracted value is shown, and the verdict has an acquiescence risk; both are stated in the instructions. For an excluded
paper the sheet shows the reason code (the question is whether that rule applied) and not the phrase that matched. The other eleven fields are
blank answer columns formatted as text, with dropdowns where the field is a closed list (the `lists` sheet), and instructions that state the
conventions the key follows (`molecule` is the registry parent, `rob_tier` is `checklist` or `not_assessable` by rule).

WRITES (outputs/): author_check_workbook.xlsx (sheets `instructions`, `sample`, `lists`, `draw`) and author_check_key.csv: item, record_id,
check_set, paper, reason, layer, the extracted outcome text and the twelve fields after verification (`pem.check.author_key`: `n/a` where a field
cannot apply; `outcome` is `yes`). The real record id is in the key and nowhere else.

SCORE reads the returned workbook and writes outputs/author_check_result.csv (scope overall / field / exclusions / exclusion_reason),
outputs/author_check_disagreements.csv (every cell on which the author and the key differ: item, record_id, paper, field, key, answer) and
outputs/author_check_wrong_exclusions.csv (the papers the author says should not have been excluded, with the reason code: the plan corrects
each one and looks for the same code across all exclusions). Per field it gives the three denominators (records checked, blank in both, `n/a`
in both, so the records where the field applies) and the rate over the records where it applies; `redo` is `pem.check.fields_to_redo`: a field
whose rate is strictly above 5% with at least 20 applicable records, or, if none qualifies and the overall rate is above 5%, every field
with a disagreement. The OVERALL rate is over the ELEVEN compared fields, not twelve: the `outcome` verdict is `yes` in the key for every
record and would dilute a rate the plan uses as a decision (DEV-12). The REMEDY is not: when the overall rate fires, all twelve fields with a
disagreement are redone, `outcome` included. `outcome` has its own `outcome_verdict` row, labelled a verdict rate, and also redoes on its own
per-field rule. The exclusions row COUNTS the papers judged wrongly excluded: it carries no rate (the plan says it is not one), enters no field
rate and no redo. Nothing is written unless the whole workbook can be scored. REFUSED: an answer cell that is not text (Excel turns a typed
date or number into one; it would be scored as a disagreement with nothing flagged), a record with no answer in any field (it would score as
twelve errors), an exclusion not answered yes or no, an item that was not drawn or whose paper is not the drawn one, a drawn item missing.
"""
import random
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem import decisions as dec
from pem.check import (AUTHOR_CHECK_FIELDS, MIN_APPLICABLE, author_key, draw_excluded, draw_sample, error_rate,
                       error_rate_by_field, fields_to_redo, needs_redo, write_sample)
from pem.evidence import BIOMARKER_GROUPS, DESIGNS, OUTCOME_GROUPS, POISONING_CODES
from pem.names import known_actives, known_classes

ROOT = Path(__file__).resolve().parents[1]
SEED, N_RECORDS, N_EXCLUDED = 27, 60, 20          # the registered values (plan, "Verification and the author check")
RECORD = "association_record"
EXCLUSION = "full_text_exclusion"
VERDICT = "exclusion_correct"
OUTCOME_SHOWN = "outcome_as_extracted"
# full-text exclusions the author cannot audit from the paper: the text is not the paper, or the plan says the author does not settle them
NOT_AUDITABLE = ("duplicate_text", "not_obtained_text", *POISONING_CODES)
SAMPLE_COLUMNS = ["item", "paper", "pesticide_as_named", "text_read", OUTCOME_SHOWN, "reason", *AUTHOR_CHECK_FIELDS, VERDICT]
ANSWER_COLUMNS = [*AUTHOR_CHECK_FIELDS, VERDICT]
KEY_COLUMNS = ["item", "record_id", "check_set", "paper", "reason", "layer", OUTCOME_SHOWN, *AUTHOR_CHECK_FIELDS]
RESULT_COLUMNS = ["scope", "name", "n_checked", "n_blank_both", "n_na_both", "n_applicable", "n_disagree", "rate", "rate_applicable", "redo"]
YES_NO = ("yes", "no")
# docs/prompts/extract.md: the values a reader may write; the closed lists the author chooses from. `molecule` is the registry parent
# (pem.names.known_actives) and is a warning, not a stop, because a reader may know an active the registry does not
CLOSED_LISTS = {
    "molecule": ("n/a", *sorted(known_actives())),
    "class": ("n/a", *sorted(known_classes())),
    "outcome": YES_NO,
    "outcome_group": (*OUTCOME_GROUPS, *BIOMARKER_GROUPS),
    "design": DESIGNS,
    "comparison": ("yes", "no", "unclear"),
    "effect_measure": ("OR", "RR", "HR", "IRR", "PR", "SMR", "mean_difference", "correlation", "beta", "prevalence_difference", "none"),
    "direction": ("positive", "null", "inverse", "mixed", "not_reported"),
    "rob_tier": ("1", "2", "3", "not_assessable", "checklist"),
}
WARN_ONLY = ("molecule",)
THRESHOLD = 0.05                                  # strictly above: pem.check.needs_redo
COMPARED = [f for f in AUTHOR_CHECK_FIELDS if f != "outcome"]      # the eleven fields the overall rate is over
USAGE = "usage: PYTHONPATH=src python src/13_author_check.py [--registered]  |  PYTHONPATH=src python src/13_author_check.py score RETURNED.xlsx [--registered]"
# the closed lists of the `decisions` sheet (appended to the `lists` sheet after the sample's own lists); the name list only warns, the answer may be free text
DECISION_LISTS = {"decision_eligibility": dec.ELIGIBILITY, "decision_hold": dec.HOLD, "decision_group": dec.GROUP, "decision_kept": dec.KEPT, "decision_accept": dec.ACCEPT,
                  "decision_direction": dec.DIRECTION, "decision_name": ("unspecified", *sorted(known_actives()), *sorted(known_classes()))}
DECISION_LIST_OF = {"eligibility_registered": "decision_eligibility", "hold_backward": "decision_hold", "population_group": "decision_group", "kept_apart": "decision_kept",
                    "design_groups": "decision_accept", "comparison_flag": "decision_accept", "direction": "decision_direction", "unresolved_name": "decision_name"}
DECISIONS_SHEET = "decisions"
DECISION_INSTRUCTIONS = [
    "DECISIONS (sheet `decisions`). These are questions the pipeline held for you, not a check of the extraction: nothing on this sheet is a sample item. Each row says what is asked "
    "(`question`) and which answers are allowed (`choices`); answer in `author_answer` from the dropdown. `author_note` is free text for anything you want to add (for an include, where "
    "the paper states its people live; for a veto, why).",
    "A held paper (kind hold_backward) is answered include, or exclude_<code>: the code is the ONE reason the paper is published as excluded for (exclude_not_india, exclude_out_of_scope_outcome, "
    "exclude_no_comparison and so on: the frozen codes of the plan). A blank leaves it held, provisionally excluded as insufficient_information.",
    "A blank answer is reported as missing and is never read as yes, no or any default. A kept_apart row is counted as separate studies until you answer merge. A direction question that says it "
    "applies only if you answer split to another row falls away (it is reported as not_applicable) when you confirm that row. Nothing here is applied when the workbook is scored: the answers "
    "are written to outputs/author_decisions.csv and applied later, as a recorded deviation. Do not change the decision_id, kind or record columns, and do not delete or add rows.",
    "WHERE EACH ANSWER IS APPLIED LATER: " + " | ".join(f"{kind}: {where}" for kind, where in dec.APPLIED_TO.items()),
    "The eligibility, hold, name, direction, design and comparison questions concern papers and records that are NOT in the sample: none of them is also an item of the `sample` sheet. A "
    "population-group or kept_apart question names its papers by key only (and the sample sizes they list), which is not one of the twelve fields of the check.",
]
INSTRUCTIONS = [
    "AUTHOR CHECK. One hold. Each row of the `sample` sheet is an item numbered 1 to 80. Do not change the item, paper or pesticide columns, "
    "and do not delete or add rows.",
    "TYPE EXACTLY. Every answer cell is formatted as text. Choose from the dropdown where there is one (the choices are on the `lists` sheet). "
    "Do not paste a date or let Excel convert what you type to a number or a date: a cell that is not text is refused when the workbook is scored.",
    "ASSOCIATION RECORDS (check_set = association_record). Read the paper and write what it says for that pesticide and that outcome. The item "
    "is one pesticide (as printed in the paper, column pesticide_as_named) for one outcome.",
    "outcome: the ONLY field whose extracted value is shown (outcome_as_extracted), because free text cannot be reproduced word for word. Write "
    "yes if that text describes the paper's outcome for this item, no if it does not. A shown value can invite a yes; read the paper first.",
    "molecule: write the registry PARENT active, in lower case, as it is on the `lists` sheet: a metabolite or isomer is written as its parent "
    "(p,p'-DDE and p,p'-DDT are both ddt); lindane is its own. Write n/a where the item names only a class or no pesticide. The printed name "
    "is shown, which gives most of this answer away: the real question is whether the name was mapped to the right parent.",
    "class: the chemical class of the pesticide, from the list; n/a where the item names no pesticide (a bare 'pesticides' or 'agrochemicals').",
    "outcome_group: choose from the list. The item numbers hide the internal record id, but the outcome text shown on the same row gives most of "
    "this answer away: this field checks the mapping from the outcome text to its group, not an unaided reading, as molecule checks the "
    "mapping from the printed name.",
    "design: the study's design GROUP (cohort, case_control, cross_sectional, ecological), not the paper's own words. comparison: yes if the "
    "study has an unexposed group, an exposure gradient or controls; no if it has none; unclear only if the abstract is silent.",
    "effect_measure: as printed; write none if the paper prints no estimate for this item. effect_estimate, ci_low, ci_high: the numbers as "
    "printed, never recomputed; leave blank if the paper gives none (a blank there is an answer). Everywhere else a blank is an error.",
    "direction: the paper's finding. Where the paper prints a confidence interval it decides (positive or inverse if the interval excludes no "
    "difference, null if it includes it), even against the authors' wording; where it prints none, the authors' stated significance decides. "
    "mixed or not_reported as the rules in the extraction form say.",
    "rob_tier (risk of bias): checklist for every record whose outcome is genotoxicity or cholinesterase (a biomarker record is not tiered). "
    "not_assessable for an item whose text_read is abstract_only. Otherwise the OHAT tier of the three key items (confounding, exposure "
    "assessment, outcome assessment): 1 if all three are low risk (definitely or probably low); 3 if any one is definitely high or at least two "
    "are high (probably or definitely); 2 for everything else.",
    "A record with no answer in any of its twelve fields is treated as not done and the workbook is refused.",
    "EXCLUDED PAPERS (check_set = full_text_exclusion). Read the paper and write yes in exclusion_correct if the exclusion for the reason shown "
    "was right, no if the paper should have been included. Do not fill the twelve fields for these rows. Papers excluded as duplicate text, "
    "text not obtained, or for poisoning are not in this sample. The reason is shown, not the words that matched.",
    "What is a check and what is not: nothing here audits papers excluded at title and abstract; that is the study's largest standing weakness "
    "and is disclosed.",
]


def _read(path) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise ValueError(f"{path} is missing")
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _paths(root, out=None) -> dict:
    out = Path(out) if out is not None else Path(root) / "outputs"
    return {"workbook": out / "author_check_workbook.xlsx", "key": out / "author_check_key.csv",
            "result": out / "author_check_result.csv", "disagreements": out / "author_check_disagreements.csv",
            "wrong": out / "author_check_wrong_exclusions.csv", "decisions": out / "author_decisions.csv"}


# ---- the draw ----------------------------------------------------------------------------------------------------------

def load_pools(root, registered=False) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """(association records, auditable full-text exclusions with `record_id` set from `paper`, how many full-text exclusions are not
    auditable). ValueError, nothing drawn, for a pool that cannot be audited as it stands. `registered=False` reads the combined tables and leaves out what the `decisions` sheet
    asks the author (`pools_left_out` says how much)."""
    records, exclusions, n_not_auditable, _ = _pools(root, registered)
    return records, exclusions, n_not_auditable


def _pools(root, registered):
    root = Path(root)
    suffix = "" if registered else "_combined"
    records, exclusions = _read(root / f"data/extraction/records{suffix}.csv"), _read(root / f"data/extraction/exclusions{suffix}.csv")
    left_out = {"unresolved_left_out": 0, "held_records_left_out": 0, "held_papers_left_out": 0}
    if records.empty:
        raise ValueError(f"data/extraction/records{suffix}.csv has no association records: nothing to check")
    unresolved = pd.Series(False, index=records.index)
    for column in ("level", "active"):
        if column in records.columns:
            unresolved |= records[column].eq("unresolved")
    if unresolved.any():
        if registered:
            raise ValueError(f"{int(unresolved.sum())} records are unresolved (09_reconcile.py lists them); the author cannot answer a "
                             "pesticide that was never placed")
        left_out["unresolved_left_out"] = int(unresolved.sum())              # the combined set: they are decisions (`pem.decisions`), not sample items
        records = records[~unresolved]
    if exclusions.empty:
        raise ValueError(f"data/extraction/exclusions{suffix}.csv has no full-text exclusions: the wrong-exclusion check has nothing to draw from")
    absent = [c for c in ("stage", "paper", "reason") if c not in exclusions.columns]
    if absent:
        raise ValueError(f"exclusions.csv lacks the columns {absent}")
    other = sorted(set(exclusions["stage"]) - {"full_text"})
    if other:
        raise ValueError(f"exclusions.csv holds stages other than full_text ({other}); only full-text exclusions are audited, and the "
                         "sample is not widened to the others")
    if exclusions["paper"].str.strip().eq("").any():
        raise ValueError("exclusions.csv has an exclusion with no paper key")
    if not registered:
        held = dec.held_back(root)
        before = len(records)
        records = records[~records["record_id"].isin(held["records"])]
        left_out["held_records_left_out"] = before - len(records)
        kept = exclusions[~exclusions["paper"].isin(held["papers"])]
        left_out["held_papers_left_out"] = len(exclusions) - len(kept)
        exclusions = kept
        if records.empty:
            raise ValueError("data/extraction/records_combined.csv has no association records left once the decisions' records are left out: nothing to check")
        if exclusions.empty:
            raise ValueError("data/extraction/exclusions_combined.csv has no full-text exclusions left once the decisions' papers are left out: the wrong-exclusion check has nothing to draw from")
    auditable = exclusions[~exclusions["reason"].isin(NOT_AUDITABLE)]
    if auditable.empty:
        raise ValueError(f"every full-text exclusion has a reason the author cannot audit ({', '.join(NOT_AUDITABLE)}): no auditable exclusions")
    return records, auditable.assign(record_id=auditable["paper"]), len(exclusions) - len(auditable), left_out


def sample_frames(records: pd.DataFrame, exclusions: pd.DataFrame):
    """(included, excluded, drawn records, drawn exclusions): the first two are the rows of the author's `sample` sheet as `SAMPLE_COLUMNS`
    (items numbered through both, answers blank, the record id nowhere), the last two the `pem.check` draws the key is made from."""
    # draw_* return the rows sorted by record id, which is grouped by layer; the items are numbered in a seeded shuffle so that the position
    # of an item tells the author nothing (the key, written at draw time, is the deposited map from item to record)
    drawn, dropped = draw_sample(records, N_RECORDS, SEED), draw_excluded(exclusions, N_EXCLUDED, SEED)
    drawn, dropped = (f.iloc[random.Random(SEED).sample(range(len(f)), len(f))].reset_index(drop=True) for f in (drawn, dropped))
    blank = {c: "" for c in SAMPLE_COLUMNS}
    included = pd.DataFrame([{**blank, "item": i, "paper": r.paper, "pesticide_as_named": r.pesticide_as_named,
                              "text_read": getattr(r, "fulltext_status", ""), OUTCOME_SHOWN: r.outcome_text}
                             for i, r in enumerate(drawn.itertuples(), start=1)], columns=SAMPLE_COLUMNS)
    excluded = pd.DataFrame([{**blank, "item": len(drawn) + i, "paper": r.paper, "reason": r.reason}
                             for i, r in enumerate(dropped.itertuples(), start=1)], columns=SAMPLE_COLUMNS)
    return included, excluded, drawn, dropped


def _vocabulary_problems(key: pd.DataFrame) -> list:
    """Key values the author could not write from the lists: the instrument would score an honest answer as an error."""
    problems = []
    records = key[key["check_set"] == RECORD]
    for field, allowed in CLOSED_LISTS.items():
        ok = {a.lower() for a in allowed}
        bad = sorted({v for v in records[field] if v.strip().lower() not in ok})
        if bad:
            problems.append(f"{field}: {bad[:5]} is not in the list the author chooses from")
    return problems


def _decorate(path, decisions=None) -> None:
    """Instructions and lists sheets, text format on every answer cell, dropdowns on the closed fields; on the workbook `write_sample` wrote. `decisions` (`pem.decisions.build_decisions`) adds the
    `decisions` sheet, its answer cells as text, its dropdowns and the lists they point at."""
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    book = load_workbook(path)
    sheet = book["sample"]
    header = {c.value: c.column for c in sheet[1]}
    rows = {RECORD: [], EXCLUSION: []}
    for r in range(2, sheet.max_row + 1):
        rows.get(sheet.cell(r, header["check_set"]).value, []).append(r)         # a stray row is for _read_back to refuse
    for name in ANSWER_COLUMNS:
        for r in rows[RECORD] + rows[EXCLUSION]:
            sheet.cell(r, header[name]).number_format = "@"
    listing = book.create_sheet("lists")
    where = {}
    for col, (field, allowed) in enumerate(CLOSED_LISTS.items(), start=1):
        listing.cell(1, col, field)
        for r, value in enumerate(allowed, start=2):
            listing.cell(r, col, value).number_format = "@"
        where[field] = f"=lists!${get_column_letter(col)}$2:${get_column_letter(col)}${len(allowed) + 1}"
    for field, ref in where.items():
        validation = DataValidation(type="list", formula1=ref, allow_blank=True, showErrorMessage=True,
                                    errorStyle="warning" if field in WARN_ONLY else "stop",
                                    errorTitle="Not on the list", error="Choose a value from the list.")
        sheet.add_data_validation(validation)
        for r in rows[RECORD]:
            validation.add(sheet.cell(r, header[field]))
    verdict = DataValidation(type="list", formula1='"yes,no"', allow_blank=True, showErrorMessage=True, errorStyle="stop",
                             errorTitle="yes or no", error="Write yes or no.")
    sheet.add_data_validation(verdict)
    for r in rows[EXCLUSION]:
        verdict.add(sheet.cell(r, header[VERDICT]))
    if decisions is not None:
        _decisions_sheet(book, listing, len(CLOSED_LISTS), decisions)
    notes = book.create_sheet("instructions", 0)
    for line in INSTRUCTIONS + (DECISION_INSTRUCTIONS if decisions is not None else []):
        notes.append([line])
    notes.column_dimensions["A"].width = 160
    book.save(path)


def _decisions_sheet(book, listing, first_free, decisions) -> None:
    """The `decisions` sheet after `sample`, and its closed lists after the sample's own on the `lists` sheet."""
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    where = {}
    for col, (name, allowed) in enumerate(DECISION_LISTS.items(), start=first_free + 1):
        listing.cell(1, col, name)
        for r, value in enumerate(allowed, start=2):
            listing.cell(r, col, value).number_format = "@"
        where[name] = f"=lists!${get_column_letter(col)}$2:${get_column_letter(col)}${len(allowed) + 1}"
    sheet = book.create_sheet(DECISIONS_SHEET, book.sheetnames.index("sample") + 1)
    sheet.append(list(dec.DECISION_COLUMNS))
    for row in decisions.itertuples(index=False):
        sheet.append(list(row))
    header = {c.value: c.column for c in sheet[1]}
    validations = {}
    for name, ref in where.items():
        free = name == "decision_name"
        validations[name] = DataValidation(type="list", formula1=ref, allow_blank=True, showErrorMessage=True, errorStyle="warning" if free else "stop",
                                           errorTitle="Not on the list", error="Choose a value from the list." if not free else "A registry name, a class or unspecified; other text is allowed.")
        sheet.add_data_validation(validations[name])
    for r in range(2, sheet.max_row + 1):
        for name in ("author_answer", "author_note"):
            sheet.cell(r, header[name]).number_format = "@"
        validations[DECISION_LIST_OF[sheet.cell(r, header["kind"]).value]].add(sheet.cell(r, header["author_answer"]))
    for name, width in (("decision_id", 9), ("kind", 22), ("record", 38), ("question", 110), ("choices", 36), ("from_file", 44), ("author_answer", 22), ("author_note", 40)):
        sheet.column_dimensions[get_column_letter(header[name])].width = width


def _read_back(path, included: pd.DataFrame, excluded: pd.DataFrame, seed) -> None:
    """The workbook as written must hold exactly the drawn items and its own audit sheet must say so; RuntimeError otherwise."""
    sample = pd.read_excel(path, sheet_name="sample", dtype=str, keep_default_na=False)
    audit = pd.read_excel(path, sheet_name="draw", dtype=str, keep_default_na=False).set_index("item")["value"]
    ours = {RECORD: included, EXCLUSION: excluded}
    got = {k: set(zip(sample.loc[sample["check_set"] == k, "item"], sample.loc[sample["check_set"] == k, "paper"])) for k in ours}
    want = {k: set(zip(f["item"].astype(str), f["paper"])) for k, f in ours.items()}
    if got[RECORD] != want[RECORD]:
        raise RuntimeError("the workbook does not hold the drawn association records")
    if got[EXCLUSION] != want[EXCLUSION]:
        raise RuntimeError("the workbook does not hold the drawn exclusions")
    if len(sample) != len(included) + len(excluded):
        raise RuntimeError("the workbook has rows that are neither a drawn record nor a drawn exclusion")
    said = (audit["n_association_records_drawn"], audit["n_full_text_exclusions_drawn"], audit["seed"])
    if said != (str(len(included)), str(len(excluded)), str(seed)):
        raise RuntimeError(f"the workbook's audit sheet {said} disagrees with its rows")


def draw(root=None, out=None, registered=False) -> dict:
    """Draw the sample, write the workbook and the key, return {"records": n, "exclusions": n, "not_auditable": n} (and, in the combined reading, how many records and papers the pools left
    out for the `decisions` sheet: unresolved_left_out, held_records_left_out, held_papers_left_out). RuntimeError if either file
    exists (a draw is never repeated); ValueError for a pool that cannot be audited or a key the author could not answer. Nothing is left
    behind if the workbook cannot be written or is not what was drawn."""
    root = Path(ROOT if root is None else root)
    paths = _paths(root, out)
    present = [str(p) for k, p in paths.items() if k in ("workbook", "key") and p.exists()]
    if present:
        raise RuntimeError(f"{' and '.join(present)} already exists: the draw is a deposited fact and is never repeated (the author may hold the workbook)")
    records, exclusions, n_not_auditable, left_out = _pools(root, registered)
    decisions = None if registered else dec.build_decisions(root)        # built before anything is drawn: a missing input stops the run here
    included, excluded, drawn, dropped = sample_frames(records, exclusions)
    if decisions is not None:                                          # the sample stays blind (DEV-11): nothing a decision shows is a sample item
        held = dec.held_back(root)
        if set(drawn["record_id"]) & held["records"] or set(dropped["paper"]) & held["papers"] or set(drawn["paper"]) & held["direction_papers"]:
            raise RuntimeError("a sample item is also the subject of a decision: the decisions sheet would show the author an extracted value of a blind item")
    key = author_key(drawn).assign(check_set=RECORD, item=included["item"].to_numpy(), paper=drawn["paper"].to_numpy(),
                                   layer=drawn["layer"].to_numpy(), reason="")
    key[OUTCOME_SHOWN] = drawn["outcome_text"].to_numpy()
    key["outcome"] = "yes"                      # the verdict field: the extracted text is right if the author says yes
    key["record_id"] = drawn["record_id"].to_numpy()
    gone = pd.DataFrame({"item": excluded["item"].to_numpy(), "record_id": dropped["record_id"].to_numpy(), "check_set": EXCLUSION,
                         "paper": dropped["paper"].to_numpy(), "reason": dropped["reason"].to_numpy()})
    key = pd.concat([key, gone], ignore_index=True).fillna("")[KEY_COLUMNS]
    problems = _vocabulary_problems(key)
    if problems:
        raise ValueError("the key holds values the author cannot choose from the lists: " + "; ".join(problems))
    paths["workbook"].parent.mkdir(parents=True, exist_ok=True)
    try:
        write_sample(included, excluded, paths["workbook"], n=N_RECORDS, n_excluded=N_EXCLUDED, seed=SEED)
        _decorate(paths["workbook"], decisions)
        _read_back(paths["workbook"], included, excluded, SEED)
    except Exception:
        paths["workbook"].unlink(missing_ok=True)
        raise
    key.to_csv(paths["key"], index=False, encoding="utf-8", lineterminator="\n")
    return {"records": len(included), "exclusions": len(excluded), "not_auditable": n_not_auditable, **({} if registered else left_out)}


# ---- the score ---------------------------------------------------------------------------------------------------------

def _blank(column: pd.Series) -> pd.Series:
    return column.astype(str).str.strip().eq("")


def _item(value, problems, where):
    if isinstance(value, bool):
        problems.append(f"{where}: item {value!r} is not a number")
    elif isinstance(value, int):
        return str(value)
    elif isinstance(value, float) and value.is_integer():
        return str(int(value))
    elif isinstance(value, str) and value.strip().isdigit():
        return str(int(value.strip()))
    else:
        problems.append(f"{where}: item {value!r} is not a number")
    return ""


def read_returned(path) -> pd.DataFrame:
    """The `sample` sheet of the returned workbook as strings. ValueError for a file that cannot be read, a missing column, or any ANSWER cell
    that is not text (read from the cells, not through pandas, which would turn a date into 2026-10-20 00:00:00 and score it as an answer)."""
    from openpyxl import load_workbook
    path = Path(path)
    if not path.exists():
        raise ValueError(f"{path} is missing")
    try:
        book = load_workbook(path, data_only=True)
    except Exception as err:
        raise ValueError(f"{path} cannot be read as a workbook: {err}") from err
    if "sample" not in book.sheetnames:
        raise ValueError("the returned workbook has no `sample` sheet")
    rows = list(book["sample"].iter_rows())
    header = [c.value for c in rows[0]] if rows else []
    needed = ["item", "paper", "check_set", *ANSWER_COLUMNS]
    missing = [c for c in needed if c not in header]
    if missing:
        raise ValueError(f"the returned workbook lacks columns {missing}")
    at = {name: header.index(name) for name in needed}
    out, problems = [], []
    for row in rows[1:]:
        if all(c.value is None or (isinstance(c.value, str) and not c.value.strip()) for c in row):
            continue
        rec = {}
        for name in needed:
            cell = row[at[name]]
            if name == "item":
                rec[name] = _item(cell.value, problems, cell.coordinate)
            elif name in ANSWER_COLUMNS and cell.value is not None and not isinstance(cell.value, str):
                problems.append(f"{cell.coordinate} ({name}) holds {type(cell.value).__name__} {cell.value!r}, not text")
                rec[name] = ""
            else:
                rec[name] = "" if cell.value is None else str(cell.value)
        out.append(rec)
    if problems:
        raise ValueError(f"{len(problems)} answer cells are not text and are not scored (retype them as text; a date or a number the "
                         f"program converted cannot be told from an answer): {'; '.join(problems[:8])}")
    return pd.DataFrame(out, columns=needed)


def read_returned_decisions(path) -> pd.DataFrame:
    """The `decisions` sheet of the returned workbook as strings (cells read as cells, so that a date or a number Excel made of an answer is refused, not read). ValueError for a missing
    sheet or column, or an answer or note cell that is not text."""
    from openpyxl import load_workbook
    if not Path(path).exists():
        raise ValueError(f"{path} is missing")
    try:
        book = load_workbook(Path(path), data_only=True)
    except Exception as err:
        raise ValueError(f"{path} cannot be read as a workbook: {err}") from err
    if DECISIONS_SHEET not in book.sheetnames:
        raise ValueError(f"the returned workbook has no `{DECISIONS_SHEET}` sheet: it is not the workbook that was issued")
    rows = list(book[DECISIONS_SHEET].iter_rows())
    header = [c.value for c in rows[0]] if rows else []
    needed = ["decision_id", "kind", "record", "author_answer", "author_note"]
    missing = [c for c in needed if c not in header]
    if missing:
        raise ValueError(f"the returned decisions sheet lacks columns {missing}")
    at = {name: header.index(name) for name in needed}
    out, problems = [], []
    for row in rows[1:]:
        if all(c.value is None or (isinstance(c.value, str) and not c.value.strip()) for c in row):
            continue
        rec = {}
        for name in needed:
            cell = row[at[name]]
            if name in ("author_answer", "author_note") and cell.value is not None and not isinstance(cell.value, str):
                problems.append(f"{cell.coordinate} ({name}) holds {type(cell.value).__name__} {cell.value!r}, not text")
                rec[name] = ""
            else:
                rec[name] = "" if cell.value is None else str(cell.value)
        out.append(rec)
    if problems:
        raise ValueError(f"{len(problems)} decision cells are not text and are not read: {'; '.join(problems[:8])}")
    return pd.DataFrame(out, columns=needed)


def score(root, returned, out=None, registered=False) -> pd.DataFrame:
    """The author's returned workbook against the key: the result table (RESULT_COLUMNS), also written, with the disagreements and the wrong
    exclusions. In the combined reading the `decisions` sheet is read too and written to outputs/author_decisions.csv (decision_id, record, kind, answer, note, status; a missing
    answer is `missing` and blank, never defaulted; nothing is applied). ValueError, nothing written, if the workbook cannot be scored as it stands."""
    root = Path(ROOT if root is None else root)
    paths = _paths(root, out)
    key = _read(paths["key"])
    decided = None
    if not registered:                                              # refused before anything is scored or written: a workbook without its decisions is not the one issued
        decided = dec.read_answers(dec.build_decisions(root), read_returned_decisions(returned))
    sample = read_returned(returned)
    unknown = sorted(set(sample["check_set"]) - {RECORD, EXCLUSION})
    if unknown:
        raise ValueError(f"the returned workbook has check_set values {unknown}")
    fields = list(AUTHOR_CHECK_FIELDS)
    drawn = key.set_index("item")
    not_drawn = sorted(set(sample["item"]) - set(drawn.index), key=int)
    if not_drawn:
        raise ValueError(f"items {not_drawn} were not drawn (not in the key)")
    moved = sorted(i for i, p in zip(sample["item"], sample["paper"]) if i in drawn.index and drawn.at[i, "paper"] != p)
    if moved:
        raise ValueError(f"items {moved} are not the papers that were drawn for them: an item number or a paper was changed")
    answers = sample[sample["check_set"] == RECORD][["item", *fields]].rename(columns={"item": "record_id"})
    key_records = key[key["check_set"] == RECORD][["item", *fields]].rename(columns={"item": "record_id"})
    unanswered = sorted(answers.loc[answers[fields].apply(_blank).all(axis=1), "record_id"], key=int)
    if unanswered:
        raise ValueError(f"records with no answer in any field (not done, not twelve errors): items {unanswered}")
    # The OVERALL rate (a decision input in the plan) is over the eleven compared fields: the `outcome` verdict has a key that is always `yes`,
    # so pooled it would dilute the rate (DEV-12). `outcome` keeps its own per-field redo and is reported as a verdict rate.
    bad_all = error_rate(key_records, answers)[1]            # refuses a record missing from either side; every disagreement, for the listing
    rate, _ = error_rate(key_records, answers, fields=COMPARED)
    n_compared = int((bad_all["field"] != "outcome").sum())
    by_field = error_rate_by_field(key_records, answers)
    verdict = by_field.loc["outcome"]
    # the redo, as pem.check.fields_to_redo but with the remedy over all twelve fields: every field that clears both gates on its own (outcome too),
    # and, if none of the compared fields does and the overall rate over the eleven is above the threshold, every one of the twelve with a disagreement
    qualifying = set(by_field.index[(by_field["rate_applicable"] > THRESHOLD) & (by_field["n_applicable"] >= MIN_APPLICABLE)])
    redo = set(qualifying)
    if not qualifying & set(COMPARED) and needs_redo(rate, THRESHOLD):
        redo |= set(by_field.index[by_field["n_disagree"] > 0])
    verdicts = sample[sample["check_set"] == EXCLUSION]
    expected = set(key.loc[key["check_set"] == EXCLUSION, "item"])
    if len(verdicts) != len(set(verdicts["item"])) or set(verdicts["item"]) != expected:
        raise ValueError("the excluded papers in the returned workbook are not the ones drawn "
                         f"(missing {sorted(expected - set(verdicts['item']), key=int)}, extra {sorted(set(verdicts['item']) - expected, key=int)})")
    said = verdicts[VERDICT].astype(str).str.strip().str.lower()
    badly = sorted(verdicts.loc[~said.isin(YES_NO), "item"], key=int)
    if badly:
        raise ValueError(f"{VERDICT} must be yes or no for every excluded paper: items {badly}")
    # one row per drawn exclusion: its item, paper, reason and whether the author says it was wrongly excluded (the reason mix is read from here)
    judged = pd.DataFrame({"item": verdicts["item"].to_numpy(), "wrong": said.eq("no").to_numpy()})
    judged = judged.assign(paper=drawn.loc[judged["item"], "paper"].to_numpy(), reason=drawn.loc[judged["item"], "reason"].to_numpy(),
                           record_id=drawn.loc[judged["item"], "record_id"].to_numpy())
    wrong = judged[judged["wrong"]]
    by_reason = judged.groupby("reason")["wrong"].agg(n_checked="size", n_disagree="sum")
    table = by_field.reset_index().rename(columns={"field": "name"}).assign(scope="field")
    table["redo"] = table["name"].isin(redo)
    rows = [{"scope": "overall", "name": "eleven compared fields (not outcome)", "n_checked": len(key_records), "n_disagree": n_compared,
             "rate": rate, "redo": bool(needs_redo(rate, THRESHOLD))},
            {"scope": "outcome_verdict", "name": "outcome (yes/no verdict rate, not comparable with the field rates)",
             "n_checked": len(key_records), "n_disagree": int(verdict["n_disagree"]), "rate": verdict["rate"],
             "rate_applicable": verdict["rate_applicable"], "redo": "outcome" in redo},
            {"scope": "exclusions", "name": VERDICT, "n_checked": len(verdicts), "n_disagree": len(wrong), "redo": False}]
    rows += [{"scope": "exclusion_reason", "name": reason, "n_checked": int(r["n_checked"]), "n_disagree": int(r["n_disagree"]), "redo": False}
             for reason, r in by_reason.iterrows()]
    result = pd.concat([pd.DataFrame(rows[:2]), table, pd.DataFrame(rows[2:])], ignore_index=True)[RESULT_COLUMNS]
    result["redo"] = result["redo"].astype(bool)
    bad = bad_all.rename(columns={"record_id": "item"}).assign(record_id=lambda f: drawn.loc[f["item"], "record_id"].to_numpy(),
                                                           paper=lambda f: drawn.loc[f["item"], "paper"].to_numpy())
    paths["result"].parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(paths["result"], index=False, encoding="utf-8", lineterminator="\n")
    bad[["item", "record_id", "paper", "field", "key", "answer"]].to_csv(paths["disagreements"], index=False, encoding="utf-8", lineterminator="\n")
    wrong[["item", "paper", "reason"]].to_csv(paths["wrong"], index=False, encoding="utf-8", lineterminator="\n")
    if decided is not None:
        decided.rename(columns={"record": "record", "author_answer": "answer", "author_note": "note"})[["decision_id", "record", "kind", "answer", "note", "status"]].to_csv(
            paths["decisions"], index=False, encoding="utf-8", lineterminator="\n")
    return result


def main(argv):
    assert_pem_is_local()
    registered = "--registered" in argv
    argv = [a for a in argv if a != "--registered"]
    try:
        if not argv:
            counts = draw(registered=registered)
            left = "" if registered else (f"; left out of the pools for the decisions sheet: {counts['unresolved_left_out']} unresolved records, {counts['held_records_left_out']} records of "
                                          f"the direction, design and comparison decisions, {counts['held_papers_left_out']} papers whose exclusion is provisional")
            print(f"drew {counts['records']} association records and {counts['exclusions']} full-text exclusions at seed {SEED} "
                  f"({counts['not_auditable']} full-text exclusions are not auditable and were not in the pool){left}; workbook and key are in outputs/")
        elif len(argv) == 2 and argv[0] == "score":
            result = score(ROOT, argv[1], registered=registered)
            overall = result[result["scope"] == "overall"].iloc[0]
            excl = result[result["scope"] == "exclusions"].iloc[0]
            print(f"overall error rate {overall['rate']:.3f} ({int(overall['n_disagree'])} cells); fields to redo: "
                  f"{result.loc[(result['scope'] == 'field') & result['redo'], 'name'].tolist() or 'none'}; "
                  f"{int(excl['n_disagree'])} of {int(excl['n_checked'])} excluded papers judged wrongly excluded "
                  "(outputs/author_check_wrong_exclusions.csv)")
            if not registered:
                decided = pd.read_csv(_paths(ROOT)["decisions"], dtype=str, keep_default_na=False)
                missing = decided[decided["status"] == "missing"]
                print(f"decisions: {len(decided) - len(missing)} answered, {len(missing)} MISSING (never defaulted; nothing applied): outputs/author_decisions.csv"
                      + (f"; missing: {', '.join(missing['decision_id'])}" if len(missing) else ""))
        else:
            sys.exit(USAGE)
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")


if __name__ == "__main__":
    main(sys.argv[1:])
