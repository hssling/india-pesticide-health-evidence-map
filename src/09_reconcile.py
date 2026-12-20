"""Phase 2, step 9: the study-level record table, from the readers' agreed rows and the adjudicated rows.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/09_reconcile.py

INPUTS (all under data/ or outputs/, committed values; no source text):
  data/extraction/manifest.csv            every paper sent to the readers (07_extract_batches.py)
  data/extraction/agreed.csv              ALL rows of every paper with no line in disagreements.csv, as pass 1 wrote them (so the free
                                          text is pass 1's wording, DEV-6)
  data/extraction/disagreements.csv, rule_unrunnable.csv        07's own lists
  data_raw/extraction/adjudication/returned/*_rows.csv                the adjudicator's rows (docs/prompts/adjudicate.md, step 2): ALL rows of every paper in its
                                          pack, in the form of docs/prompts/extract.md; they REPLACE the readers' rows for the paper. They are the audit record and are
                                          never edited (standing rule 23). Read through `pem.rereadmerge`, which also applies the RE-READ
  data_raw/extraction/reread/adjudication/reread_adj_rows.csv         of the four repaired full texts as a paper-level replacement at read time (Task 17, DEV-11); the paper is then in
                                          the study once, on one of its two routes (adjudicated, or agreed.csv for a paper both readers agreed on: `study_routes`)
  data_raw/extraction/reread_02/adjudication/reread_adj_{rows,log}.csv   the targeted second re-read (Task 24, DEV-21), merged the same way once its adjudicator has returned
                                          BOTH files; while neither exists the round has not run and is skipped, one without the other is refused
  data_raw/extraction/adjudication/returned/*_log.csv, reread_adj_log.csv   the adjudicator's log: key,field,pass1,pass2,decision,reason. The first-reading lines of a re-read paper
                                          are dropped (they describe rows that no longer exist) and the re-read's own lines are put into the same key form
  data/extraction/eligibility_overrides.csv  optional: the papers the readers or the adjudicator EXCLUDED on a ground the protocol states and the deposited rule keeps (Task 22,
                                          DEV-19, `pem.eligibilityoverride`); applied at read time in that one state only, refused anywhere else, and decided_by names it
  data/extraction/eligibility_overrides_provisional.csv  optional: the same, for the papers that are the AUTHOR'S call and not the plan's (Task 25, DEV-22): the readers' own exclusion is applied
                                          PROVISIONALLY and `decided_by` says so (`eligibilityoverride.DECIDED_BY_PROVISIONAL`); `eligibilityoverride.provisional_rows` lists them
  data/extraction/zero_row_includes.csv   optional: paper, evidence: the included papers that have NO association row by the adjudicator's own word (standing rule 14), each pointing at the
                                          returned log line that says so (Task 25, DEV-22, `pem.zerorowinclude`); an included paper with no association row that is not listed is a problem, and
                                          a listed paper that is not such a paper is refused as stale
  data/extraction/population_map.csv      label, population_id, reason (08_population_map.py)
  data/extraction/name_settlements.csv    optional: paper, pesticide_as_named, level, cls, reason; the adjudicator's placement of a
                                          pesticide name the tables could not resolve, at `class` or `unspecified` (an alias is a
                                          data/literature_aliases.csv edit with a DEV entry instead)
  data/verification/corrections.csv       optional: the verification disagreements with the adjudicator's `decision` (10_verify.py)
  data/extraction/log_exceptions.csv      optional: key,field,reason: the log lines that name no row the rules can find and are admitted one by one (Task 23 fix 1, DEV-20); each must match a line of
                                          the log that is a problem without it, or it is itself a problem
  data/extraction/india_basis.csv         optional: the basis of each EMPTY `india` answer of a paper coded include (Task 20, DEV-17, `pem.indiabasis`);
                                          it fills the empty cell in the dict `_rule` hands to `screen`, never overwrites a reader's own answer, and its
                                          basis reaches records.csv as `india_basis` (so the primary measure can be taken with and without affiliation-only papers)
  outputs/retractions.csv                 05_retractions.py; data/search/records.csv for each paper's year

WHAT IS CHECKED, NOT ASSUMED. Task 8 withholds every row of a paper that has any line in disagreements.csv from agreed.csv, so the
agreed rows are paper-level in effect. That is a property of another script's output, so it is checked here: every manifest paper must
be in the agreed rows or the adjudicated rows; no paper with a line in disagreements.csv may be in the agreed rows; every such paper
must have adjudicated rows; and a paper in both sets must be one the eligibility rule routes by its own code (`ROUTING_CODES`: the
adjudicator reads those too), never any other. For every paper with adjudicated rows ALL its agreed rows are dropped and the adjudicated
rows are taken wholesale (paper-level replacement, not row-level precedence): an agreed row the adjudicator left out stays out. rule_unrunnable.csv must say the same as disagreements.csv about
where each paper went. Every disagreement on a real extraction column must have a log row with a decision; the informational
`rule_verdict` and `rule:<part>` lines are not log rows and are dropped from the log kept here.
The log is also COMPARED with the rows that are analysed (`check_log_against_rows`): the decision a log row records must equal the value of that field
in the adjudicated row (numbers as `pem.check.verify_compare` reads them), and a routed paper's eligibility decision must match its eligibility and
reason; a difference stops the run, naming the paper, the field and both values.
The other way round (`check_rows_against_log`): on a routed paper that has both agreed and adjudicated rows, a compared value the adjudicator
changed, and a row the adjudicator added or renamed, must be accounted for by a log line (`agreed:<column>`, or the `routing` line for eligibility
and reason); a row the adjudicator dropped stays dropped without one. A paper the readers disputed has no agreed rows to compare with.
WHAT AN ADDED OR RENAMED ROW MUST SHOW (F7, enforced): a row the adjudicator adds to a routed paper must be named by an `agreed:<column>` or
`pesticide_as_named_alias` line with its own key, and every populated compared value it has (`estimate`, `ci_low`, `ci_high`, `direction`,
`direction_rule`, `effect_measure`) must have its own `agreed:<column>` line for that row, EXCEPT that a row renamed from ONE dropped row of the same
paper and outcome group whose name `pem.names.resolve` could not place (level `unresolved`: the only case `adjudicate.md` offers an alias for) and
which the new row's alias line renames carries that row's values over. The values come from that one row or from their own lines, never a
column from one dropped row and a column from another, never from a row the adjudicator kept, and never from a molecule or class the code had
already placed (the prompt nowhere authorises renaming one: its numbers all need their own lines).
KNOWN LIMITS, disclosed and not closed (decisions of 18 Dec 2026):
(1) A paper the readers DISPUTED: 07 withholds all of its rows from agreed.csv and the readers' rows live only in pass1.csv/pass2.csv, which are not
read here, so nothing here checks what the adjudicator changed on it. A change to anything the readers agreed on (probe G: on a paper disputed only
on `direction`, an agreed `n_total` 200 -> 999 and an agreed `estimate` 2.1 -> 9.9 build with only the `direction` line logged) and a row added or
renamed there (probes H and H2) build unlogged; `adjudicate.md`'s `agreed:<column>` instruction is all that covers it. Task 11 (verification)
re-reads the values of the records it is given, but it does not verify a molecule name or whether a row should exist, so an added or renamed row
rests on the author check alone, and so do the descriptive fields (`n_total`, `state`, `period`); that a changed `estimate` or interval is caught
downstream holds only for a record Task 11 is given.
(2) A row the adjudicator drops leaves no trace in the log, on a routed paper (the documented paper-level replacement) and equally on a disputed one,
and a dropped row silently leaves the analysed set.
(3) The log's own `pass1` and `pass2` columns are never compared with what the readers said, and are copied as written into
outputs/adjudication_log.csv, so the published log can misstate what the readers said.

HOW THE LOG IS READ (Task 23, DEV-20). The adjudicators' log was written by many hands and does not follow one form. `clean_log` reads it at READ time, never in the returned files
(standing rule 23), by ten rules (N1-N10; N9 and N10 are Task 28's, DEV-24) each stated in its own docstring (`clean_log`, `check_sources`, `_text_read`), and writes one line per log line it read other than as
written to outputs/log_normalisation.csv (rule, key, field, the decision as written, how it was treated). A normalisation never turns a value the log and the row DISAGREE on into
agreement: a blank decision is `none` only where the row is blank; a bare `exclude` is accepted only where the row says exclude, with the row's own code; a line `check_log_against_rows`
can compare with a row still is compared. `outputs/log_normalisation.csv` holds codes and short values only (a free-text value is shown by its length).

WHICH PAPERS ARE STUDIES. The rule (`pem.evidence.screen`) decides, on the paper row as it stands, with three exceptions that name
what the rule cannot see: a reader's `duplicate_text` or `not_obtained_text` stands without it; a paper the rule cannot run on stands
on the readers' coded exclusion (07 let it stay out of the pack only if both readers excluded it alike) and is otherwise refused; and a
paper the rule routes (`ROUTING_CODES`) takes the adjudicator's coded eligibility and reason, and is refused until it has been
adjudicated. A paper the rule keeps but the readers coded `exclude` is a conflict and is refused, because including it would be a
guess, UNLESS the committed table of `pem.eligibilityoverride` settles it on a ground the registered protocol states, or its provisional twin holds it for the author (those tables
never turn a coded include into an exclusion, and a row for a paper in any other state is refused as stale); a rule exclusion of a paper the readers included stands (the readers supply fields, the rule decides). A retraction (any block
of outputs/retractions.csv) removes the paper as `retracted`: its own line in the PRISMA flow, not a full-text exclusion.

THE UNIT OF A RECORD is one extracted row: record_id is `paper | pesticide as printed | outcome group` (case and spacing aside), the
same id the verifier is given, so the verification, the author check and this table share one key. Reports are linked into studies on
the RECONCILED labels (`population_id`). Across the reports of one study a (level, pesticide, outcome group) is one record, taken from
the best-ranked report that has it (the primary first), so a molecule named only in a non-primary report still counts for the study.
Rows of ONE paper that resolve to the same molecule (p,p'-DDE and p,p'-DDT) are all kept (DEV-7): they are different reported estimates and
dropping one would lose a finding silently. Such records carry the same `key_group` (study, level, resolved molecule or class, outcome
group) and a `key_group_size` above 1, so a reader can collapse them and an analysis cannot double-count by accident; any count of
RECORDS must be called records, never studies. The number of records in a shared key group is reported.

`level`, `active` and `cls` are written by `pem.names.resolve`, whatever the reader wrote. A name it cannot place is written
`level = unresolved`, `active = unresolved`, never guessed, never a blank (a blank is indistinguishable from "not applicable" and is
what a join silently drops). `pem.linkage` refuses a frame that holds an unresolved row, so it can reach no count until it has been
placed; data/extraction/unresolved.csv lists them. `check_records` states that as an invariant.

THE NAME GUARD. `build` (the step as it is run) refuses to write anything while any `pesticide_as_named` of the merged rows resolves to
`unresolved` (`check_names_placed`), and the error names every such string and its papers. An unplaced name drops its molecule out of the
evidence map and makes that pesticide look unstudied, which inflates the primary measure (tier-3 pesticides with no Indian study); a name
is placed by an alias row (data/literature_aliases.csv, with a DEV entry) or by a `name_settlements.csv` row at class or unspecified. The
table builders (`build_tables`, `reconcile_studies`) still carry an unresolved name so that it can be listed and tested.

WRITES (outputs/log_normalisation.csv; data/extraction/): records.csv, paper_status.csv (one row per manifest paper, for the PRISMA flow; `india_basis` is carried here as in records.csv), exclusions.csv
(full-text exclusions only: the pool `pem.check.draw_excluded` draws from), unresolved.csv, adjudication_log.csv, and reconcile_counts.csv (measure,value: `included_papers` is
what this step counts as included, the number every later table uses; `coded_include_papers` is the raw count of `include` in outputs/included_set.csv, which can be larger by
the papers refused here, for example an included paper with no association row that `zero_row_includes.csv` does not name; `zero_row_included_papers` counts the ones it does, and
`provisional_overrides_applied` the exclusions that are provisional; `records_main_layer` + `records_biomarker_layer` = `records`, the split by evidence layer). Nothing is written unless everything is consistent: every problem found is raised together.
"""
import csv
import importlib
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem import correctionnotice, eligibilityoverride, indiabasis, linkage, rereadmerge, robredo, zerorowinclude
from pem.adjudicationlog import public_log
from pem.check import VERIFY_FIELDS, _cell, verify_compare
from pem.evidence import (_FULLTEXT_RANK, _REPORT_RANK, ASSOCIATION_COLUMNS, BIOMARKER_GROUPS, EXTRACT_COLUMNS, OUTCOME_GROUPS,
                          PAPER_COLUMNS, ROUTING_CODES, direction_rule_problem, link_reports, ohat_tier, record_layer, screen)
from pem.linkage import RECORD_COLUMNS
from pem.names import class_can_host_a_study, known_classes, resolve

eb = importlib.import_module("07_extract_batches")

ROOT = Path(__file__).resolve().parents[1]
UNRESOLVED = "unresolved"
# where the adjudication lives (Task 22): the returned files are the audit record and are never edited; the re-read of the four repaired full texts supersedes
# its papers at READ time (`pem.rereadmerge`), and the log is the returned `*_log.csv` files plus the re-read's own
RETURNED = Path("data_raw") / "extraction" / "adjudication" / "returned"
REREAD = Path("data_raw") / "extraction" / "reread" / "adjudication" / "reread_adj_rows.csv"
REREAD_LOG = Path("data_raw") / "extraction" / "reread" / "adjudication" / "reread_adj_log.csv"
LOG_GLOB = "*_log.csv"
# what a reader may write for an exclusion (docs/prompts/extract.md); the two a reader writes BEFORE the rules run stand on their own
EXCLUSION_CODES = ("not_india", "diaspora", "india_not_separable", "animal_or_in_vitro", "review", "acute_poisoning",
                   "poisoning_sequelae", "out_of_scope_outcome", "no_comparison", "duplicate_text", "not_obtained_text")
CODED_BEFORE_RULES = rereadmerge.CODED_BEFORE_RULES
VALID_OUTCOME_GROUPS = tuple(OUTCOME_GROUPS) + tuple(BIOMARKER_GROUPS)
# columns of records.csv after RECORD_COLUMNS (ruling P-3: what Task 12's Table 1 and Task 13's author key read)
EXTRA_COLUMNS = ["record_id", "paper", "primary_paper", "pesticide_as_named", "outcome_text", "comparison", "effect_measure",
                 "estimate", "ci_low", "ci_high", "direction_rule", "notes", "population", "population_id", "state", "period",
                 "n_participants", "exposure_route", "exposure_method", "fulltext_status", "language", "report_type", "year",
                 "linked_reports", "bm_comparison", "bm_lab_blinded", "bm_n_adequate", "bm_smoking_age", "india_basis", "key_group", "key_group_size"]
RECORD_FILE_COLUMNS = RECORD_COLUMNS + EXTRA_COLUMNS
STATUS_COLUMNS = ["paper", "status", "reason", "decided_by", "matched_phrase", "study_id", "rule_unrunnable", "retraction_signal", "india_basis"]
EXCLUSION_COLUMNS = ["paper", "stage", "reason", "matched_phrase"]
UNRESOLVED_COLUMNS = ["record_id", "paper", "pesticide_as_named", "outcome_group"]
LOG_COLUMNS = ["key", "field", "pass1", "pass2", "decision", "reason"]
LOG_KINDS = ("disagreement", "routing", "agreed_changed", "alias", "extra", "note")
# the committed record of every read-time reading of the adjudication log (Task 23, DEV-20): one line per log line touched
NORMALISATION_PATH = Path("outputs") / "log_normalisation.csv"
NORMALISATION_COLUMNS = ["rule", "key", "field", "decision_as_written", "treated_as"]
# the log lines an adjudicator wrote that no rule can compare with a row and that are admitted one by one, with the reason (Task 23 fix 1, DEV-20)
EXCEPTIONS_PATH = Path("data") / "extraction" / "log_exceptions.csv"
EXCEPTION_COLUMNS = ["key", "field", "reason"]
# the free-text columns: the readers' wording, never agreed or compared by 07 (one reader's wording is kept, DEV-6). A log decision on one is the adjudicator's remark or
# summary of what the row says, not a value to be matched against it (Task 23, N4)
FREE_TEXT_COLUMNS = ("population", "exposure", "outcome", "outcome_text", "notes")
# columns whose log values the normalisation table shows by their length: free text, and a name as printed
NOT_SHOWN_COLUMNS = FREE_TEXT_COLUMNS + ("pesticide_as_named",)
SHORT_VALUE = 40
# the adjudicator's own remarks on a row, not a value of a column: `row`, `rows`, `agreed:row`, `row added (...)`, `row dropped ...`
COLUMNS_OF_A_ROW = tuple(PAPER_COLUMNS + ASSOCIATION_COLUMNS)
_NOTE_FIELD = re.compile(r"^(?:agreed:)?rows?(?:\s+(?:added|dropped|removed|renamed)\b.*)?$", re.IGNORECASE)
# N9 (Task 28, DEV-24): the field names the backward arm's adjudicators used for the same remarks (`row_kept`, `row_dropped`, `row_renamed`, `row_added`, `association_row`)
_ROW_REMARK = re.compile(r"^(?:association_row|row_(?:added|dropped|removed|renamed|kept))$", re.IGNORECASE)
CORRECTION_COLUMNS = ["record_id", "field", "primary", "verifier", "decision", "reason"]
SETTLEMENT_COLUMNS = ["paper", "pesticide_as_named", "level", "cls", "reason"]
# the verified fields on which a decision of `none` means "no value": blank the field. For effect_measure `none` is itself the
# value (docs/prompts/extract.md); for direction it is no value at all and is refused.
BLANK_WHEN_NONE = ("estimate", "ci_low", "ci_high")


def _n(value) -> str:
    return " ".join(str(value).split()).lower()


def row_id(paper, pesticide_as_named, outcome_group) -> str:
    """The id of one extracted association row: the paper, the name as printed and the outcome group, case and spacing aside."""
    return " | ".join((str(paper).strip(), _n(pesticide_as_named), _n(outcome_group)))


def _read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _informational(field_name) -> bool:
    """The lines 07 writes to say WHY the eligibility rule routed a paper: not extraction columns, so not log rows."""
    return field_name == "rule_verdict" or str(field_name).startswith("rule:")


# ---- which papers are studies ----------------------------------------------------------------------------------------

def _rule(row, india_basis=None):
    """(screen result, None) or (None, error text) for one paper row: `pem.rereadmerge.rule_result` (the one copy; DEV-17's `india_basis` fills an EMPTY `india` first)."""
    return rereadmerge.rule_result(row, india_basis)


def routed_papers(rows, india_basis=None) -> set:
    """The papers whose row the eligibility rule routes by one of its own codes: they need the adjudicator whatever the two readers said (`pem.rereadmerge.routed_papers`,
    the one copy, which every step that reads the two routes uses)."""
    return rereadmerge.routed_papers(rows, india_basis)


def _override_problem(entry, row, coded) -> str | None:
    """Why an eligibility-override row cannot be applied to this paper row, or None. The exclusion code must be the reader's own where that is one of the frozen codes
    (the table settles a conflict, it does not re-code a reader), and the group and words the table says the rule kept the paper on must be what the rule does."""
    if coded[1] in EXCLUSION_CODES and entry["reason"] != coded[1]:
        return f"the readers' own exclusion code is {coded[1]!r} and the table says {entry['reason']!r}: the table does not re-code a reader"
    return eligibilityoverride.trace_problem(entry, row["outcome"])


def paper_decisions(rows, adjudicated, problems, india_basis=None, overrides=None, zero_rows=None, notices=None) -> pd.DataFrame:
    """One row per paper: paper, status (included | excluded), reason, decided_by, matched_phrase. Problems are appended to the list.
    `overrides` (`pem.eligibilityoverride.as_lookup`, or None) settles ONE state only: the readers or the adjudicator coded the paper `exclude`, the rule keeps it and
    does not route it. It is applied there and nowhere else, and a row for a paper in any other state is a problem (a stale override). A row of the provisional table
    (`pem.eligibilityoverride.merge_lookups`) is applied the same way and writes `decided_by` as provisional. `zero_rows` (`pem.zerorowinclude.as_lookup`, or None) names the
    papers that may be INCLUDED with no association row; an included paper with none that is not named is a problem, and a name that is not such a paper is a stale row.
    `notices` (`pem.correctionnotice.as_lookup`, or None; the backward arm's, DEV-25) names included papers that are correction notices: a paper decided `included` here that
    is named turns into an exclusion (`duplicate_text`, the corrected work in `matched_phrase`); a name that is not an included paper is a stale row. None (the registered round)
    changes nothing."""
    out = []
    overrides, reached, zero_rows, zero_reached = overrides or {}, set(), zero_rows or {}, set()
    notices, notice_reached = notices or {}, set()
    counts = rows[rows["row_type"] == "paper"]["paper"].value_counts()
    for paper in sorted(set(rows["paper"]) - set(counts.index)):
        problems.append(f"{paper}: association rows but no paper row")
    for paper in counts[counts > 1].index:
        problems.append(f"{paper}: more than one paper row")
    assoc_papers = set(rows.loc[rows["row_type"] == "association", "paper"])
    for row in rows[rows["row_type"] == "paper"].drop_duplicates("paper").to_dict("records"):
        paper, coded = row["paper"], (_n(row["eligibility"]), _n(row["reason"]))
        result, error = _rule(row, india_basis)
        decided, status, reason, phrase = "rule", "included", "include", ""
        if coded[0] == "exclude" and coded[1] in CODED_BEFORE_RULES:
            decided, status, reason = "reader_code", "excluded", coded[1]
        elif result is None:
            if coded[0] == "exclude" and coded[1] in EXCLUSION_CODES:
                decided, status, reason = "reader_code (the rule cannot run)", "excluded", coded[1]
            else:
                problems.append(f"{paper}: the eligibility rule cannot run on it ({error}) and it is not excluded on a coded reason "
                                f"(eligibility {row['eligibility']!r}, reason {row['reason']!r})")
                continue
        elif result["adjudicate"]:
            phrase = result["matched_phrase"]
            if paper not in adjudicated:
                problems.append(f"{paper}: the rule routes it to adjudication ({result['reason']}) and it has no adjudicated rows")
                continue
            decided = "adjudicator"
            if coded[0] == "include":
                pass
            elif coded[0] == "exclude" and coded[1] in EXCLUSION_CODES:
                status, reason = "excluded", coded[1]
            else:
                problems.append(f"{paper}: the adjudicator's eligibility {row['eligibility']!r} and reason {row['reason']!r} are not "
                                f"include or an exclusion with one of the codes {EXCLUSION_CODES}")
                continue
        else:
            phrase = result["matched_phrase"]
            status, reason = ("included", "include") if result["keep"] else ("excluded", result["reason"])
            if status == "included" and coded[0] == "exclude":
                entry = overrides.get(paper)
                if entry is None:
                    problems.append(f"{paper}: the readers coded it exclude ({row['reason']!r}) but the rule keeps it: a conflict that "
                                    "changes the study's counts, so it is not decided here")
                    continue
                reached.add(paper)
                why = _override_problem(entry, row, coded)
                if why:
                    problems.append(f"{paper}: eligibility_overrides.csv cannot be applied: {why}")
                    continue
                decided = eligibilityoverride.DECIDED_BY_PROVISIONAL if entry.get("provisional") else eligibilityoverride.DECIDED_BY
                status, reason, phrase = "excluded", entry["reason"], entry["rule_matched_phrase"]
        if status == "included" and paper in notices:
            notice_reached.add(paper)
            decided, status, reason, phrase = correctionnotice.DECIDED_BY, "excluded", notices[paper]["reason"], notices[paper]["corrected_work"]
        if status == "included" and paper not in assoc_papers:
            if paper not in zero_rows:
                problems.append(f"{paper}: included but has no association row (an included paper with zero association rows is admitted only by name, in "
                                "data/extraction/zero_row_includes.csv)")
                continue
            zero_reached.add(paper)
        out.append({"paper": paper, "status": status, "reason": reason, "decided_by": decided, "matched_phrase": phrase})
    held = {r["paper"]: r for r in rows[rows["row_type"] == "paper"].drop_duplicates("paper").to_dict("records")}
    decided_status = {r["paper"]: r["status"] for r in out}
    for paper in sorted(set(zero_rows) - zero_reached):
        if paper not in held:
            why = "the paper is not in the study"
        elif paper in assoc_papers:
            why = "the paper has association rows"
        else:
            why = f"the paper is {decided_status.get(paper, 'not decided')}, not included"
        problems.append(f"{paper}: zero_row_includes.csv has a row but the paper is not an included paper with no association row ({why}): a stale row")
    for paper in sorted(set(notices) - notice_reached):
        problems.append(f"{paper}: correction_notices_backward.csv has a row for a paper that is not an included paper ({decided_status.get(paper, 'not in the study')}): a stale row")
    for paper in sorted(set(overrides) - reached):
        table = "eligibility_overrides_provisional.csv" if overrides[paper].get("provisional") else "eligibility_overrides.csv"
        if paper not in held:
            problems.append(f"{paper}: {table} has a row for a paper that is not in the study")
        else:
            problems.append(f"{paper}: {table} has a row but the paper is not in the conflict it settles (readers coded it exclude, the rule keeps "
                            f"it and does not route it): the readers coded {held[paper]['eligibility']!r} / {held[paper]['reason']!r}; a stale override, "
                            "which would turn a decision the readers or the rule made into one the table makes")
    return pd.DataFrame(out, columns=["paper", "status", "reason", "decided_by", "matched_phrase"])


# ---- corrections and names -------------------------------------------------------------------------------------------

def _apply_corrections(assoc, corrections, problems):
    if corrections is None or corrections.empty:
        return assoc
    assoc = assoc.copy()
    index = {rid: i for i, rid in zip(assoc.index, assoc["row_id"])}
    seen, moved = set(), {}
    for c in corrections.to_dict("records"):
        parts = [p.strip() for p in c["record_id"].split(" | ")]
        rid, name = (row_id(*parts) if len(parts) == 3 else c["record_id"].strip()), c["field"].strip()
        if (rid, name) in seen:
            problems.append(f"corrections: {rid} / {name} is corrected twice")
            continue
        seen.add((rid, name))
        if name not in VERIFY_FIELDS:
            problems.append(f"corrections: {rid}: {name!r} is not one of the verified fields {VERIFY_FIELDS}")
        elif rid not in index:
            problems.append(f"corrections: no such included row {rid!r} (a stale correction, or a row of a paper that is no longer included)")
        elif not c["decision"].strip():
            problems.append(f"corrections: {rid} / {name} has no decision; every disagreement is settled against the paper")
        elif _cell(assoc.at[index[rid], name]) != _cell(c["primary"]):
            problems.append(f"corrections: {rid} / {name} is stale: it was verified against {c['primary']!r} but the row now reads "
                            f"{assoc.at[index[rid], name]!r}")
        else:
            decision = c["decision"].strip()
            if decision.lower() != "none":
                if name == "direction" and _cell(assoc.at[index[rid], name]) != _cell(decision):
                    moved[rid] = decision                  # the rule that decided it follows, below (Task 30 step 3b, DEV-26)
                assoc.at[index[rid], name] = decision
            elif name in BLANK_WHEN_NONE:
                assoc.at[index[rid], name] = ""          # `none` means "the paper prints no value"
            elif name == "effect_measure":
                assoc.at[index[rid], name] = "none"       # `none` IS the controlled value of a paper that reports no measure
            else:
                problems.append(f"corrections: {rid} / {name}: `none` is not a value of {name}; give the direction the paper reports")
    for rid in moved:
        assoc.at[index[rid], "direction_rule"] = _rule_after_direction_change(assoc.loc[index[rid]], moved[rid])
    return assoc


def _rule_after_direction_change(row, direction) -> str:
    """The `direction_rule` a corrected `direction` leaves on its row, as the rule's own consequence (`pem.evidence.direction_rule_problem`; Task 30 step 3b, DEV-26): a new direction of
    mixed or not_reported is `not_applicable`; a row that WAS `not_applicable` and is now a direction again is `interval` when both interval ends are printed (after every correction of
    the row) and `authors` when not; any other row keeps its rule. `row` carries the corrected values."""
    old = str(row["direction_rule"]).strip()
    if direction.strip().lower() in ("mixed", "not_reported"):
        return "not_applicable"
    if old == "not_applicable":
        return "interval" if str(row["ci_low"]).strip() and str(row["ci_high"]).strip() else "authors"
    return old


def _resolve_names(assoc, settlements, problems):
    """level, active, cls for every association row: from `pem.names.resolve`, whatever the reader wrote, and `unresolved` for a name
    it cannot place unless the adjudicator has placed that row at `class` or `unspecified`."""
    settle = {}
    if settlements is not None:
        for s in settlements.to_dict("records"):
            settle[(s["paper"].strip(), _n(s["pesticide_as_named"]))] = s
    placed, settled = [], []
    for row in assoc.to_dict("records"):
        name, key = row["pesticide_as_named"], (row["paper"], _n(row["pesticide_as_named"]))
        r = resolve(name)
        if r.level != UNRESOLVED:
            if key in settle:
                problems.append(f"settlements: {key[0]} / {name!r} already resolves ({r.level}); a settlement may not override the code")
            placed.append((r.level, r.active or "", r.cls or "")), settled.append("")
            continue
        s = settle.get(key)
        if s is None:
            placed.append((UNRESOLVED, UNRESOLVED, "")), settled.append("")
            continue
        level, cls = s["level"].strip(), s["cls"].strip()
        if level == "unspecified" and not cls:
            placed.append(("unspecified", "", "")), settled.append("unspecified")
        elif level == "class" and cls in known_classes() and class_can_host_a_study(cls):
            placed.append(("class", "", cls)), settled.append("class")
        else:
            problems.append(f"settlements: {key[0]} / {name!r}: " + (
                "a molecule is placed by adding an alias (data/literature_aliases.csv, with a DEV entry), not by a row settlement"
                if level == "molecule" else
                f"level {level!r} with class {cls!r} is not unspecified (no class) or a class of the taxonomy that can hold a study (not 'other')"))
            placed.append((UNRESOLVED, UNRESOLVED, "")), settled.append("")
    for key in sorted(set(settle) - {(p, _n(n)) for p, n in zip(assoc["paper"], assoc["pesticide_as_named"])}):
        problems.append(f"settlements: no such row {key[0]} / {key[1]!r}")
    assoc = assoc.copy()
    assoc["level"], assoc["active"], assoc["cls"] = (list(c) for c in zip(*placed)) if placed else ([], [], [])
    assoc["settled_to"] = settled      # the level an adjudicator's settlement gave the row, else ""
    return assoc


def check_records(records):
    """The invariants of the record table that make an unresolved name safe: no molecule-level record without a real active, and an
    unresolved record that says so in both `level` and `active` and holds no class. ValueError naming the first breach."""
    molecule = records["level"].eq("molecule")
    if (molecule & records["active"].isin(["", UNRESOLVED])).any():
        raise ValueError("a molecule-level record has no real active ('' or 'unresolved'): it would count as a molecule-level study")
    unresolved = records["level"].eq(UNRESOLVED)
    if (unresolved != records["active"].eq(UNRESOLVED)).any() or (unresolved & records["cls"].ne("")).any():
        raise ValueError("an unresolved record must have level 'unresolved', active 'unresolved' and no class, and nothing else may "
                         "carry the word 'unresolved'")


# ---- the study-level table -------------------------------------------------------------------------------------------

@dataclass
class Tables:
    records: pd.DataFrame | None
    status: pd.DataFrame
    exclusions: pd.DataFrame
    unresolved: pd.DataFrame
    included_papers: pd.DataFrame
    assoc_rows: pd.DataFrame
    counts: dict = field(default_factory=dict)


def check_names_placed(unresolved) -> None:
    """ValueError naming every `pesticide_as_named` that `pem.names.resolve` could not place (and the papers that print it).
    `unresolved` is `Tables.unresolved`: the association rows left at level `unresolved`. Silent loss becomes loud: such a row would
    leave its molecule out of the evidence map and so overstate the pesticides with no Indian study."""
    if not len(unresolved):
        return
    papers = {}
    for paper, name in zip(unresolved["paper"], unresolved["pesticide_as_named"]):
        papers.setdefault(name, []).append(paper)
    listing = "; ".join(f"{name!r} ({', '.join(sorted(set(p)))})" for name, p in sorted(papers.items()))
    raise ValueError(f"{len(papers)} pesticide name(s) in the merged extraction resolve to 'unresolved' and would drop out of the evidence "
                     f"map, making their pesticides look unstudied: {listing}. Add an alias row to data/literature_aliases.csv (with a "
                     "DEV entry), or a class or unspecified row to data/extraction/name_settlements.csv.")


def _problems_raise(problems):
    if problems:
        raise ValueError("; ".join(problems))


def build_tables(rows, population_map=None, *, adjudicated=(), corrections=None, settlements=None, retracted=None, india_basis=None,
                 overrides=None, zero_rows=None, notices=None, rob_redo=None) -> Tables:
    """Everything derived from the settled rows (EXTRACT_COLUMNS, both row types, optionally a `year` on paper rows).

    `adjudicated` is the set of papers whose rows are the adjudicator's; `retracted` maps paper -> retraction signal; `india_basis` is the lookup that
    resolves an EMPTY `india` (`pem.indiabasis.as_lookup`; see that module) and puts each paper's basis in the records' and the status table's `india_basis` column; `overrides` is the lookup of
    `pem.eligibilityoverride.merge_lookups` (the papers the protocol excludes and the rule keeps, and the provisional ones; see that module); `zero_rows` is `pem.zerorowinclude.as_lookup` (the included
    papers with no association row; see that module). With no
    `population_map` it stops after deciding which papers are studies (what 08_population_map.py needs). ValueError, naming every
    problem found, rather than a guess."""
    rows = rows.astype(str).reset_index(drop=True)
    if "year" not in rows.columns:
        rows["year"] = ""
    adjudicated, retracted = set(adjudicated), dict(retracted or {})
    problems = []
    decisions = paper_decisions(rows, adjudicated, problems, india_basis, overrides, zero_rows, notices)
    decisions["retraction_signal"] = ""
    basis = {r["paper"]: indiabasis.resolve_row(r, india_basis)[1] for r in rows[rows["row_type"] == "paper"].drop_duplicates("paper").to_dict("records")}
    decisions["india_basis"] = decisions["paper"].map(basis).fillna("")      # every paper's basis, so the sensitivity analysis can filter paper_status.csv too
    for i, paper in enumerate(decisions["paper"]):
        if paper in retracted:
            decisions.loc[i, ["status", "reason", "decided_by", "retraction_signal"]] = ["retracted", "retracted", "retraction check", retracted[paper]]
    included = set(decisions.loc[decisions["status"] == "included", "paper"])
    paper_rows = rows[(rows["row_type"] == "paper") & rows["paper"].isin(included)].drop_duplicates("paper").reset_index(drop=True)
    paper_rows["india_basis"] = [indiabasis.resolve_row(r, india_basis)[1] for r in paper_rows.to_dict("records")]
    assoc = rows[(rows["row_type"] == "association") & rows["paper"].isin(included)].copy()
    assoc["row_id"] = [row_id(p, n, g) for p, n, g in zip(assoc["paper"], assoc["pesticide_as_named"], assoc["outcome_group"])]
    bad = sorted(set(assoc.loc[~assoc["outcome_group"].map(_n).isin(VALID_OUTCOME_GROUPS), "outcome_group"]))
    if bad:
        problems.append(f"outcome_group outside the twelve groups {VALID_OUTCOME_GROUPS}: {bad}")
    assoc["outcome_group"] = assoc["outcome_group"].map(_n)
    assoc = _apply_corrections(assoc, corrections, problems)
    for r in assoc.to_dict("records"):
        why = direction_rule_problem(r)
        if why:
            problems.append(f"{r['row_id']}: {why}")
    assoc = _resolve_names(assoc, settlements, problems)
    exclusions = decisions[(decisions["status"] == "excluded")][["paper", "reason", "matched_phrase"]].assign(stage="full_text")[EXCLUSION_COLUMNS]
    base = Tables(None, decisions, exclusions.reset_index(drop=True), pd.DataFrame(columns=UNRESOLVED_COLUMNS), paper_rows, assoc.reset_index(drop=True),
                  {"papers": len(decisions), "included_papers": len(included), "excluded": int((decisions["status"] == "excluded").sum()),
                   "retracted": int((decisions["status"] == "retracted").sum()),
                   "eligibility_overrides_applied": int((decisions["decided_by"] == eligibilityoverride.DECIDED_BY).sum()),
                   "provisional_overrides_applied": int(decisions["decided_by"].map(eligibilityoverride.is_provisional).sum()),
                   "zero_row_included_papers": int((decisions["status"].eq("included") & ~decisions["paper"].isin(set(assoc["paper"]))).sum())})
    if population_map is None:
        _problems_raise(problems)
        return base
    unresolved = assoc[assoc["level"] == UNRESOLVED]
    base.unresolved = unresolved.assign(record_id=unresolved["row_id"])[UNRESOLVED_COLUMNS].reset_index(drop=True)
    pop = {_n(a): b for a, b in zip(population_map["label"], population_map["population_id"])}
    absent = sorted(set(paper_rows["population"]) - {p for p in paper_rows["population"] if _n(p) in pop})
    if absent:
        problems.append(f"population labels not in population_map.csv (run 08_population_map.py again): {absent}")
    if problems:
        _problems_raise(problems)
    paper_rows["population_id"] = [pop[_n(p)] for p in paper_rows["population"]]
    linked = link_reports(paper_rows.assign(paper_id=paper_rows["paper"]).assign(population_label=paper_rows["population"])
                          .assign(population=paper_rows["population_id"]))
    linked["population"] = linked["population_label"]
    linked = linked.set_index("paper")
    base.records, extra = _records(assoc, linked, problems, rob=rob_redo)
    _problems_raise(problems)
    check_records(base.records)
    resolved = base.records[base.records["level"] != UNRESOLVED]
    try:
        linkage._records(resolved)          # the linkage code's own checks (allowed values, a name where the level needs one)
    except ValueError as err:
        problems.append(str(err))
    _problems_raise(problems)
    status = base.status.set_index("paper")
    study = linked["study_id"]
    status["study_id"] = [study.get(p, "") if s == "included" else "" for p, s in zip(status.index, status["status"])]
    base.status = status.reset_index()
    designs = linked.groupby("study_id")["design_group"].nunique()
    base.counts.update({"studies": int(linked["study_id"].nunique()), "records": len(base.records),
                        "records_main_layer": int((base.records["layer"] == "main").sum()),
                        "records_biomarker_layer": int((base.records["layer"] == "biomarker").sum()),
                        "unresolved_rows": len(base.unresolved), "records_sharing_a_key": extra,
                        "conference_abstract_records_not_assessable": int((base.records["report_type"].map(_n).eq("conference_abstract")
                                                                           & base.records["fulltext_status"].ne("abstract_only")
                                                                           & base.records["rob_tier"].ne("checklist")).sum()),
                        "settled_to_class": int((assoc["settled_to"] == "class").sum()),
                        "settled_to_unspecified": int((assoc["settled_to"] == "unspecified").sum()),
                        "studies_with_conflicting_design_group": int((designs > 1).sum())})
    return base


def _text_read(paper) -> str:
    """What the record's text was for the risk-of-bias tier: `abstract_only` for a conference abstract whatever the retrieval status says. The plan rates
    `not_assessable` "any abstract-only record, whatever the ratings" (ANALYSIS_PLAN.md L198, L404): a conference abstract is abstract-only in content even where
    the retrieval step labelled the text it found `full` (Task 23, N8, DEV-20). `pem.evidence.ohat_tier` is deposited and is not changed."""
    return "abstract_only" if _n(paper["report_type"]) == "conference_abstract" else paper["fulltext_status"]


def _records(assoc, linked, problems, rob=None):
    """(records, number of records that share a (study, level, pesticide, outcome group) key with another record from the same paper).

    `rob` (Task 33, DEV-30; `pem.robredo.read_lookup`) is the risk-of-bias redo's final rating of each key item, paper -> item -> rating: laid over the paper's three `rob_*` cells before the tier is
    computed, as a correction is laid over a row; None or {} changes nothing."""
    if rob:
        linked = robredo.apply(linked, rob)
    study = linked["study_id"]
    order = linked.assign(_rank=lambda t: list(zip(~t["primary"], t["report_type"].map(_REPORT_RANK), t["fulltext_status"].map(_FULLTEXT_RANK),
                                                    -pd.to_numeric(t["year"], errors="coerce").fillna(0), t.index)))["_rank"]
    assoc = assoc.assign(study_id=assoc["paper"].map(study))

    def key(r):
        name = _n(r["pesticide_as_named"]) if r["level"] == UNRESOLVED else (r["active"] if r["level"] == "molecule" else r["cls"])
        return (r["study_id"], r["level"], name, r["outcome_group"])
    assoc["_key"] = [key(r) for r in assoc.to_dict("records")]
    kept = []
    for _, group in assoc.groupby("_key", sort=False):
        best = min(group["paper"], key=lambda p: order[p])
        kept.append(group[group["paper"] == best])
    assoc = pd.concat(kept).sort_values(["study_id", "paper", "row_id"]) if kept else assoc.iloc[0:0]
    primary_paper = {s: p for s, p in zip(linked["study_id"], linked.index) if linked.at[p, "primary"]}
    rows = []
    for r in assoc.to_dict("records"):
        paper = linked.loc[r["paper"]]
        layer = record_layer(r["outcome_group"])
        if layer == "biomarker":
            tier = "checklist"
        else:
            try:
                tier = ohat_tier({"confounding": paper["rob_confounding"], "exposure": paper["rob_exposure"], "outcome": paper["rob_outcome"]},
                                 _text_read(paper))
            except ValueError as err:
                problems.append(f"{r['paper']}: risk of bias cannot be rated: {err}")
                continue
        rows.append({"study_id": r["study_id"], "layer": layer, "design_group": paper["design_group"], "level": r["level"], "active": r["active"],
                     "cls": r["cls"], "outcome_group": r["outcome_group"], "direction": r["direction"], "rob_tier": tier,
                     "record_id": r["row_id"], "paper": r["paper"], "primary_paper": primary_paper[r["study_id"]],
                     "pesticide_as_named": r["pesticide_as_named"], "outcome_text": r["outcome_text"], "comparison": paper["comparison"],
                     "effect_measure": r["effect_measure"], "estimate": r["estimate"], "ci_low": r["ci_low"], "ci_high": r["ci_high"],
                     "direction_rule": r["direction_rule"], "notes": r["notes"], "population": paper["population"],
                     "population_id": paper["population_id"], "state": paper["state"], "period": paper["period"],
                     "n_participants": paper["n_total"], "exposure_route": paper["exposure_route"], "exposure_method": paper["exposure_method"],
                     "fulltext_status": paper["fulltext_status"], "language": paper["language"], "report_type": paper["report_type"],
                     "year": paper["year"], "linked_reports": paper["linked_reports"], "bm_comparison": paper["bm_comparison"],
                     "bm_lab_blinded": paper["bm_lab_blinded"], "bm_n_adequate": paper["bm_n_adequate"], "bm_smoking_age": paper["bm_smoking_age"],
                     "india_basis": paper["india_basis"],
                     "key_group": " | ".join((r["study_id"], r["level"], r["_key"][2], r["outcome_group"]))})
    records = pd.DataFrame(rows, columns=[c for c in RECORD_FILE_COLUMNS if c != "key_group_size"])
    records["key_group_size"] = records.groupby("key_group")["record_id"].transform("size").astype(str) if len(records) else []
    records = records[RECORD_FILE_COLUMNS]
    if not records["record_id"].is_unique:
        problems.append("record_id is not unique: " + str(sorted(records.loc[records["record_id"].duplicated(), "record_id"])))
    return records.reset_index(drop=True), int((records["key_group_size"].astype(int) > 1).sum())


def reconcile_studies(papers, population_map, *, adjudicated=(), corrections=None, settlements=None, retracted=None, india_basis=None,
                      overrides=None, zero_rows=None, rob_redo=None) -> pd.DataFrame:
    """The association records (RECORD_FILE_COLUMNS) of the studies in `papers`: extraction rows of both kinds, from which the rule picks
    the included papers. See `build_tables` for the arguments."""
    return build_tables(papers, population_map, adjudicated=adjudicated, corrections=corrections, settlements=settlements,
                        retracted=retracted, india_basis=india_basis, overrides=overrides, zero_rows=zero_rows, rob_redo=rob_redo).records


# ---- the files -------------------------------------------------------------------------------------------------------

def _paths(root):
    root = Path(root)
    ex = root / "data" / "extraction"
    return {"manifest": ex / "manifest.csv", "agreed": ex / "agreed.csv", "disagreements": ex / "disagreements.csv",
            "unrunnable": ex / "rule_unrunnable.csv", "returned": root / RETURNED, "reread": root / REREAD, "reread_log": root / REREAD_LOG,
            "rounds": [("reread", root / REREAD, root / REREAD_LOG)] + [(n, *rereadmerge.round_paths(root, n)) for n in rereadmerge.REREAD_ROUNDS[1:]],
            "overrides": root / eligibilityoverride.TABLE_PATH, "overrides_provisional": root / eligibilityoverride.PROVISIONAL_PATH,
            "zero_rows": root / zerorowinclude.TABLE_PATH, "map": ex / "population_map.csv", "settlements": ex / "name_settlements.csv",
            "corrections": root / "data" / "verification" / "corrections.csv", "retractions": root / "outputs" / "retractions.csv",
            "india_basis": root / indiabasis.TABLE_PATH, "normalisation": root / NORMALISATION_PATH, "log_exceptions": root / EXCEPTIONS_PATH,
            "pool": root / "data" / "search" / "records.csv", "out": ex}


def study_routes(paths, manifest, adjudicated_all, routed_agreed) -> pd.DataFrame:
    """One row per paper of the study with its eligibility, reason and route (`pem.rereadmerge.study_papers`, the table behind outputs/included_set.csv): the
    adjudicated route (the returned files with the re-read superseding) and the agreed route, read together. A paper on both routes, or on neither, is refused. One
    paper may be on both: a paper in agreed.csv that the eligibility rule routes (`routed_agreed`) and the adjudicator then read; its adjudicated rows replace the agreed ones
    here, as in `load_inputs`, so it is counted on the adjudicated route only."""
    agreed = rereadmerge.read_agreed(paths["agreed"])
    return rereadmerge.study_papers(adjudicated_all, agreed, manifest["key"], routed=routed_agreed)


def _reread_key(key) -> str:
    """The re-read log writes its keys as `paper|paper` and `paper|assoc:<pesticide>|<group>`; the returned logs write `paper` and `paper | pesticide | group`
    (`docs/prompts/adjudicate.md`). The first two forms are put into the second; any other key is left as written, so that the log checks name it."""
    parts = [p.strip() for p in str(key).split("|")]
    if len(parts) == 2 and parts[1] == "paper":
        return parts[0]
    if len(parts) == 3 and parts[1].startswith("assoc:"):
        return " | ".join((parts[0], parts[1][len("assoc:"):], parts[2]))
    return str(key)


def _read_log(path) -> pd.DataFrame:
    log = _read(path)
    if list(log.columns) != LOG_COLUMNS:
        raise ValueError(f"{Path(path).name}: the log header is {list(log.columns)}, not {LOG_COLUMNS}")
    return log


def read_adjudication(paths):
    """(the adjudicated rows with the re-reads superseding, as `rereadmerge.merge_reread` reads them, with a `source` column; the adjudication log; the supersession
    log). The log is every returned `*_log.csv` WITHOUT the first-reading lines of a re-read paper (they describe rows that no longer exist) plus each re-read's own
    log, its keys in the returned form. The first re-read is required; a later one (`reread_02`, Task 24, DEV-21) is read once its adjudicator has returned rows and log
    and skipped, with nothing read, while it has not (`rereadmerge.select_rounds`). Nothing is written. ValueError if the returned folder, the first re-read or its log
    is missing, or a later round holds one of its two files only."""
    candidates = paths["rounds"] if "rounds" in paths else [("reread", paths["reread"], paths["reread_log"])]
    for name in ("returned",) + (("reread", "reread_log") if candidates else ()):          # `rounds` == [] is a round set with NO re-read (the backward arm, Task 28)
        if not paths[name].exists():
            raise ValueError(f"{paths[name]} is missing")
    rounds = rereadmerge.select_rounds(candidates)
    rows, supersession = rereadmerge.merge_reread(paths["returned"], [(name, rows_path) for name, rows_path, _ in rounds])
    superseded = set(supersession["paper"])
    first = [_read_log(p) for p in sorted(paths["returned"].glob(LOG_GLOB))]
    first = pd.concat(first, ignore_index=True) if first else pd.DataFrame(columns=LOG_COLUMNS)
    first = first[~first["key"].map(lambda k: str(k).split("|")[0].strip()).isin(superseded)]
    again = []
    for _, _, log_path in rounds:
        part = _read_log(log_path)
        again.append(part.assign(key=part["key"].map(_reread_key)))
    return rows, pd.concat([first] + again, ignore_index=True), supersession


def _validated(rows, expected, sent) -> pd.DataFrame:
    """`rows` (the merged adjudicated rows, with `source`) through `07_extract_batches.collect_extraction`, which reads a folder: each source file is written under its own
    name into a scratch folder, so the form's checks (header, whole rows, one paper row, no repeated association row, the full-text status the reader was given) are
    the ones every other step applies and a problem names the file it came from."""
    with tempfile.TemporaryDirectory() as scratch:
        for source, part in rows.groupby("source"):
            part[EXTRACT_COLUMNS].to_csv(Path(scratch) / (source if source.endswith(".csv") else source + ".csv"), index=False, encoding="utf-8", lineterminator="\n")
        return eb.collect_extraction(scratch, expected, fulltext_status=sent)


def check_sources(manifest, agreed, disagreements, unrunnable, adjudicated_on_disk, routed_in_agreed) -> list:
    """Problems with how the agreed rows, the disagreements and the adjudicated rows fit together (see the module docstring)."""
    problems = []
    keys = set(manifest["key"])
    in_agreed = set(agreed["paper"])
    disputed = set(disagreements["paper"])
    if manifest["key"].duplicated().any():
        problems.append("manifest.csv lists a paper twice")
    for name, papers in (("agreed.csv", in_agreed), ("disagreements.csv", disputed), ("the adjudicated rows", adjudicated_on_disk)):
        stray = sorted(papers - keys)
        if stray:
            problems.append(f"{name} holds papers that are not in the manifest: {stray[:10]}")
    both = sorted(disputed & in_agreed)
    if both:
        problems.append(f"papers with a line in disagreements.csv are in agreed.csv, which 07 is built never to do: {both[:10]}")
    unadjudicated = sorted(disputed - adjudicated_on_disk)
    if unadjudicated:
        problems.append(f"{len(unadjudicated)} disputed papers have no adjudicated rows, for example {unadjudicated[:5]}")
    unrouted = sorted((adjudicated_on_disk - disputed) - routed_in_agreed)
    if unrouted:
        problems.append(f"adjudicated rows for papers that are neither disputed nor routed by the rule would silently replace the agreed "
                        f"reading (or have no agreed reading): {unrouted[:10]}")
    missing = sorted(keys - in_agreed - adjudicated_on_disk)
    if missing:
        problems.append(f"{len(missing)} manifest papers are in neither the agreed rows nor the adjudicated rows, for example {missing[:5]}")
    for row in unrunnable.to_dict("records"):
        paper, where = row["paper"], ("disputed" if row["paper"] in disputed else "agreed" if row["paper"] in in_agreed else "nowhere")
        # `routed` says whether the eligibility RULE routed the paper (`no`: both readers excluded it alike). 07 sends a paper to adjudication for ANY field
        # dispute, so a `no` paper may be disputed (Task 23, N7, DEV-20): only a `yes` paper must be in disagreements.csv
        if row["routed"] == "yes" and where != "disputed":
            problems.append(f"rule_unrunnable.csv says {paper} is routed=yes but it is {where} (a paper the rule routed must be in disagreements.csv)")
    return problems


def _paper_of(key) -> str:
    """The paper a log or disagreement key names: its first part, whether the parts are spaced (`paper | pesticide | group`) or not."""
    return str(key).split("|")[0].strip()


def _short(column, value) -> str:
    """A log value as the normalisation table shows it: codes and short values only. A free-text column, or anything long, is shown by its length, never by its
    words (no abstract or full-text wording is committed)."""
    text = " ".join(str(value).split())
    if not text:
        return "(blank)"
    return f"<text, {len(text)} characters>" if column in NOT_SHOWN_COLUMNS or len(text) > SHORT_VALUE else text


class _Rows:
    """The rows that will be analysed, indexed for the log reading: a paper's row, an association row by its id, and the association rows of a paper."""

    def __init__(self, rows):
        rows = rows if rows is not None else pd.DataFrame(columns=EXTRACT_COLUMNS)
        self.papers = {r["paper"]: r for r in rows[rows["row_type"] == "paper"].to_dict("records")}
        self.assoc, self.of_paper = {}, {}
        for r in rows[rows["row_type"] == "association"].to_dict("records"):
            rid = row_id(r["paper"], r["pesticide_as_named"], r["outcome_group"])
            self.assoc[rid] = r
            self.of_paper.setdefault(r["paper"], []).append(rid)

    def renamed(self, key, decision):
        """(the association row of `paper | pesticide | group` with the pesticide replaced by the DECIDED name, and its key), or (None, key)."""
        parts = [p.strip() for p in key.split(" | ")]
        if len(parts) == 3 and str(decision).strip():
            rid = row_id(parts[0], str(decision).strip(), parts[2])
            if rid in self.assoc:
                return self.assoc[rid], " | ".join((parts[0], str(decision).strip(), parts[2]))
        return None, key

    def locate(self, key, column, paper_alone=True):
        """(the row a log line about `column` of `key` is about, the key written so that `row_id` of its parts is that row's id), or (None, key). A paper column is
        the paper's row; an association column needs `paper | pesticide | outcome group`, or (`paper_alone`) a paper alone with exactly one association row."""
        parts = [p.strip() for p in key.split(" | ")]
        if column in PAPER_COLUMNS:
            return self.papers.get(_paper_of(key)), key
        if column in ASSOCIATION_COLUMNS:
            if len(parts) == 3:
                return self.assoc.get(row_id(*parts)), key
            if paper_alone and len(parts) == 1 and len(self.of_paper.get(parts[0], [])) == 1:
                row = self.assoc[self.of_paper[parts[0]][0]]
                return row, " | ".join((row["paper"], row["pesticide_as_named"], row["outcome_group"]))
        return None, key


def read_log_exceptions(path) -> dict:
    """{(key, field): reason} of data/extraction/log_exceptions.csv, read strictly: the header is EXCEPTION_COLUMNS, no cell is blank, no (key, field) twice. The key is
    written as `clean_log` sees it (`paper | pesticide as printed | outcome group`, spaces as single spaces). ValueError otherwise."""
    table = _read(path)
    if list(table.columns) != EXCEPTION_COLUMNS:
        raise ValueError(f"{Path(path).name}: the header is {list(table.columns)}, not {EXCEPTION_COLUMNS}")
    out = {}
    for r in table.to_dict("records"):
        key, name, reason = " ".join(r["key"].split()), r["field"].strip(), r["reason"].strip()
        if not (key and name and reason):
            raise ValueError(f"{Path(path).name}: a row with a blank key, field or reason: {r}")
        if (key, name) in out:
            raise ValueError(f"{Path(path).name}: {key!r} / {name!r} is listed twice")
        out[(key, name)] = reason
    return out


def _column_line_kind(index, key, name, decision, exceptions, admitted):
    """The kind of a log line on a column of a row that is not a disagreement, a routing line or an alias: `note` for a free-text column (the adjudicator's summary of
    a text, compared with nothing), `extra` where its row can be found (for `pesticide_as_named`, under the decided name too), `note` where the line is listed in
    `exceptions` (and is then marked `admitted`), else None: the line is a problem."""
    if name in FREE_TEXT_COLUMNS:
        return "note"
    if index.locate(key, name)[0] is not None or (name == "pesticide_as_named" and index.renamed(key, decision)[0] is not None):
        return "extra"
    if (key, name) in exceptions:
        admitted.add((key, name))
        return "note"
    return None


def clean_log(log, disagreements, routed_papers_set, rows=None, superseded=(), exceptions=None, sole_row=False) -> tuple[pd.DataFrame, list, pd.DataFrame]:
    """(the adjudication log restricted to real log rows, with a `kind` column; problems; the normalisation table). Dropped: the informational rule lines.
    Kept: a decision for a disagreement on an extraction column (`disagreement`), for a routed paper's eligibility (`routing`), a change to an agreed row
    (`agreed_changed`, field `agreed:<column>`) and the alias a name needs (`alias`). Anything else is a problem, and so is a disagreement with no log row or with no
    decision, EXCEPT the readings below, which need the rows that will be analysed (`rows`) and are applied at READ time, never in the returned files (standing
    rule 23), each written to the normalisation table (`NORMALISATION_COLUMNS`) and counted in DEV-20 (Task 23). Given no `rows`, none is applied.
      N1  a blank decision where the analysed row's value for that field is also blank is `none` (adjudicate.md step 1: `none` where the paper gives no value);
          where the row holds a value the line stays a problem.
      N2  a decision written `(empty)` is `none`.
      N3  an `eligibility` decision `exclude` with no code, or `include` followed by a parenthetical: the VERB is compared with the row's eligibility and the
          code is the row's (`code_from_row`); a verb that disagrees with the row is left as written, so the eligibility comparison refuses it.
      N4  a line that is none of the kinds above: for an extraction column of an analysed row (a paper alone for an association column only where the paper has
          exactly one association row) it is kept as `extra` and COMPARED with that row like any other; the adjudicator's own remarks on a row (`row`, `rows`,
          `agreed:row`, `row added (...)`) are kept as `note` and compared with nothing. A decision about the eligibility of a paper nobody routed, and any other
          field, stay problems.
      N5  `agreed:outcome_group` changes the id of the row: the row is looked up with the outcome group REPLACED by the decision (`row_key`).
      N4 does NOT keep a line on a compared column as a `note` because its row cannot be found: that is a problem, as it was before Task 23. The one search beyond the key
          is for `pesticide_as_named`, which is looked up under the DECIDED name as N5 does for the outcome group. A line that still has no row is admitted only if
          `exceptions` (`read_log_exceptions`, data/extraction/log_exceptions.csv) lists its key and field, and an exception that admits no line is itself a problem.
      N6  a disagreement of a paper in `superseded` (re-read whole, `pem.rereadmerge`) with no log line is settled by the re-read rows, not unlogged.
      N9  (Task 28, DEV-24) the backward arm's adjudicators wrote their remarks on a row under the field names `row_kept`, `row_dropped`, `row_renamed`, `row_added` and `association_row`:
          they are notes, compared with nothing, like `row` and `rows` (N4).
      N10 (Task 28; ONLY where `sole_row` is True, which the arm's runner sets and the registered round does not: its reading is pinned by tests/test_log_normalisation.py) an association column named on a PAPER ALONE, where the paper has several association rows, is the one row of the paper that has a disagreement on that column, if
          exactly one has; the line is then compared with that row like any other. N3 also reads a bare `exclude` or `include (...)` on `agreed:eligibility`.
    The kept log carries two internal columns, `treated` (the decision as compared) and `row_key` (the key the row is looked up by); `decision` and `key` stay as written."""
    problems, norm = [], []
    superseded, exceptions, admitted = set(superseded), dict(exceptions or {}), set()
    index = _Rows(rows)
    use_rows = rows is not None

    def record(rule, key, field_name, written, treated, column=None):
        norm.append({"rule": rule, "key": key, "field": field_name, "decision_as_written": _short(column or field_name, written), "treated_as": treated})

    genuine = disagreements[~disagreements["field"].map(_informational) & (disagreements["field"] != "row")]
    notcol = sorted(set(genuine["field"]) - set(EXTRACT_COLUMNS))
    if notcol:
        problems.append(f"disagreements.csv has fields that are not extraction columns: {notcol}")
    wanted = {(" ".join(k.split()), f) for k, f in zip(genuine["key"], genuine["field"])}
    kept, seen = [], set()
    for r in log[~log["field"].map(_informational)].to_dict("records"):
        key, name = " ".join(r["key"].split()), r["field"].strip()
        column = name[len("agreed:"):] if name.startswith("agreed:") else name
        rkey = index.locate(key, column)[1] if use_rows and column == name else key      # a paper-alone key for an association column, as the one row's own key
        sole = None
        if sole_row and use_rows and column == name and column in ASSOCIATION_COLUMNS and " | " not in key and rkey == key and _paper_of(key) in index.papers:
            disputed = sorted({w[0] for w in wanted if w[1] == name and _paper_of(w[0]) == key and len(w[0].split(" | ")) == 3})
            sole = disputed[0] if len(disputed) == 1 and index.locate(disputed[0], column)[0] is not None else None
            rkey = sole or rkey                                                              # N10: the paper's one row that has a disagreement on this column
        if (key, name) in wanted or (rkey, name) in wanted:
            kind = "disagreement"
        elif name == "eligibility" and key in routed_papers_set:
            kind = "routing"
        elif name.startswith("agreed:") and column in EXTRACT_COLUMNS:
            kind = "agreed_changed"
        elif name == "pesticide_as_named_alias":
            kind = "alias"
        elif use_rows and name != "eligibility" and name in COLUMNS_OF_A_ROW and _paper_of(key) in index.papers and (
                kind := _column_line_kind(index, key, name, r["decision"], exceptions, admitted)) is not None:
            pass
        elif use_rows and (_NOTE_FIELD.match(name) or _ROW_REMARK.match(name)) and _paper_of(key) in index.papers:
            kind = "note"
        else:
            problems.append(f"adjudication.csv: a row for {key!r} / {name!r}, which is not a disagreement, a routed paper's eligibility, an "
                            "agreed:<column> change or a pesticide_as_named_alias")
            continue
        decision = treated = r["decision"]
        row_key, row, resolved, renamed = key, None, False, False
        if use_rows and kind in ("disagreement", "routing", "agreed_changed", "extra"):
            # an `agreed:<column>` line must name its row (a paper alone is accepted for `notes` only, N4); the other kinds may be keyed by a paper alone
            row, row_key = index.locate(sole or key, column, paper_alone=kind != "agreed_changed" or column == "notes")
            resolved = row is not None and row_key != key
            if kind == "extra" and row is None and name == "pesticide_as_named":
                row, row_key = index.renamed(key, treated)
                renamed = row is not None
            parts = [p.strip() for p in key.split(" | ")]
            if name == "agreed:outcome_group" and len(parts) == 3 and treated.strip():
                moved = " | ".join((parts[0], parts[1], treated.strip()))
                if row_id(parts[0], parts[1], treated.strip()) in index.assoc:
                    row, row_key = index.assoc[row_id(parts[0], parts[1], treated.strip())], moved
                    record("N5", key, name, treated, "row looked up with the outcome group replaced by the decision", column)
        where = "resolved to the one association row of the paper; " if resolved else ("row looked up under the decided name; " if renamed else "")
        if kind == "extra":
            record("N4", key, name, decision, where + "extra: compared with the row", column)
        elif kind == "note":
            listed = (key, name) in admitted
            record("N9" if _ROW_REMARK.match(name) else "N4", key, name, decision,
                   "note: listed in log_exceptions.csv, compared with nothing" if listed else "note: compared with nothing", column)
        elif kind == "agreed_changed" and use_rows and column in FREE_TEXT_COLUMNS:
            record("N4", key, name, decision, where + "free text: declared, not compared with the row", column)
        elif sole and resolved:
            record("N10", key, name, decision, "resolved to the one row of the paper that has a disagreement on it", column)
        elif resolved:
            record("N4", key, name, decision, "resolved to the one association row of the paper", column)
        if treated.strip() == "(empty)":
            treated = "none"
            record("N2", key, name, decision, "none", column)
        elif not treated.strip() and kind in ("disagreement", "agreed_changed", "extra") and row is not None and not str(row.get(column, "")).strip():
            treated = "none"
            record("N1", key, name, decision, "none", column)
        if name in ("eligibility", "agreed:eligibility") and use_rows:           # `agreed:eligibility` too (Task 28: the adjudicator confirming an agreed exclusion)
            paper = index.papers.get(_paper_of(key))
            text = treated.strip().lower()
            verb = "include" if re.fullmatch(r"include\s*\([^)]*\)", text) else ("exclude" if text == "exclude" else None)
            if paper is not None and verb is not None and _n(paper["eligibility"]) == verb:
                treated = verb if verb == "include" else f"exclude {_n(paper['reason'])}"
                record("N3", key, name, decision, f"{treated} (code_from_row)", column)
        if not treated.strip():
            problems.append(f"adjudication.csv: {key!r} / {name!r} has no decision (write `none` where the paper gives no value)")
        seen.update({(key, name), (rkey, name)})
        kept.append({**{c: r[c] for c in LOG_COLUMNS}, "kind": kind, "treated": treated, "row_key": row_key})
    if use_rows:
        every = {(" ".join(r["key"].split()), r["field"].strip()) for r in log.to_dict("records")}
        for key, name in sorted(set(exceptions) - admitted):
            problems.append(f"log_exceptions.csv: {key!r} / {name!r} " + (
                "admits no line: the line is not a problem without it (a stale exception)" if (key, name) in every else "matches no line of the adjudication log (a stale exception)"))
    unlogged = sorted(wanted - seen)
    settled = [w for w in unlogged if _paper_of(w[0]) in superseded]
    for w in settled:
        record("N6", w[0], w[1], "(no log line)", "settled by the re-read rows of the paper", w[1])
    unlogged = [w for w in unlogged if w not in settled]
    if unlogged:
        problems.append(f"{len(unlogged)} disagreements have no row in adjudication.csv, for example {unlogged[:3]}")
    return (pd.DataFrame(kept, columns=LOG_COLUMNS + ["kind", "treated", "row_key"]), problems,
            pd.DataFrame(norm, columns=NORMALISATION_COLUMNS).sort_values(["rule", "key", "field"], kind="stable").reset_index(drop=True))


def _eligibility_problem(decision, row) -> str | None:
    """Why an adjudicator's eligibility decision (`include`, or `exclude` followed by exactly one exclusion code) is not what the paper row says."""
    tokens = [t for t in re.split(r"[\s:;,]+", str(decision).strip().lower()) if t]
    verb, rest = (tokens[0] if tokens else ""), tokens[1:]
    if not ((verb == "include" and not rest) or (verb == "exclude" and len(rest) == 1 and rest[0] in EXCLUSION_CODES)):
        return f"the log decision {decision!r} is not `include` or `exclude` followed by one of the codes {EXCLUSION_CODES}"
    if _n(row["eligibility"]) != verb or (rest and _n(row["reason"]) != rest[0]):
        return f"the log says {decision!r} but the paper row says eligibility {row['eligibility']!r}, reason {row['reason']!r}"
    return None


def _treated(line) -> str:
    """The decision of a kept log line as it is compared: `treated` (clean_log's reading of it) where the line has one, else the decision as written."""
    return line["treated"] if "treated" in line else line["decision"]


def _looked_up_by(line) -> str:
    """The key the row of a kept log line is looked up by: `row_key` (clean_log's resolution of it) where the line has one, else the key as written."""
    return line["row_key"] if "row_key" in line else line["key"]


def check_log_against_rows(kept_log, rows) -> list:
    """Problems where the adjudicator's log and the rows that will be analysed disagree. The log is what the adjudicator says they
    decided, the rows are what is counted: if they differ one of them is wrong and nothing computed from either can be trusted.

    Compared, for every `disagreement`, `routing` and `agreed_changed` line, the log `decision` with the same field of the row it names
    (a paper's row for a paper column, the association row `paper | pesticide | outcome group` for an association column), numbers as
    `pem.check.verify_compare` compares them (1.8 is 1.80; 1.83 is not 1.8), a State list without order (as 07 does), text without
    case or spacing; a decision `none` means a blank row except for effect_measure, where `none` is the value. An eligibility
    decision is `include`, or `exclude` and one code, and is compared with the row's eligibility and reason. `alias` lines name no
    row. A `disagreement` line about an association row the adjudicator did not write is settled by the rows, as a `row` line is, and
    is not a mismatch; an `agreed:` change to a row that is not there is.

    DELIBERATE, not gaps (do not raise them again): `active`, `level` and `cls` are written by `pem.names.resolve` whatever any reader or
    log line says, so a log decision cannot override them and is compared only with the row as written; the check runs on the rows
    BEFORE a verification correction, and a later correction overriding a logged value is the documented order (10_verify.py); a
    `pesticide_as_named_alias` line names no row, is compared with nothing and is not applied (a name is placed by a data/literature_aliases.csv
    edit with a DEV entry); and a routed paper's `include` stands only if the rule agrees (the rule decides, DEV-7 and above). The opposite
    direction, rows that differ from the readers' agreement with no log line, is `check_rows_against_log`."""
    problems, left, right = [], [], []
    papers = {r["paper"]: r for r in rows[rows["row_type"] == "paper"].to_dict("records")}
    assoc = {row_id(r["paper"], r["pesticide_as_named"], r["outcome_group"]): r
             for r in rows[rows["row_type"] == "association"].to_dict("records")}
    for r in kept_log[~kept_log["kind"].isin(["alias", "note"])].to_dict("records"):
        key, name = " ".join(_looked_up_by(r).split()), r["field"].strip()
        decided = _treated(r)
        column = name[len("agreed:"):] if r["kind"] == "agreed_changed" else name
        if r["kind"] == "agreed_changed" and column in FREE_TEXT_COLUMNS:
            continue                                      # declared (check_rows_against_log) but the adjudicator's summary of a free text is not a value to match (N4)
        parts = [p.strip() for p in key.split(" | ")]
        where = f"adjudication.csv: {key!r} / {name!r}"
        if column in PAPER_COLUMNS:
            row = papers.get(parts[0])
        elif len(parts) == 3:
            row = assoc.get(row_id(*parts))
        else:
            problems.append(f"{where}: {column} is an association column, so the key must be `paper | pesticide | outcome group`")
            continue
        if row is None:
            if r["kind"] != "disagreement":
                problems.append(f"{where}: the rows to be analysed have no such row")
            continue
        if column == "eligibility":
            if decided.strip().lower() == "none" and not row["eligibility"].strip() and not row["reason"].strip():
                continue          # the adjudicator left eligibility BLANK on purpose (india unstated, standing rule 16: "left for the rule-level decision"); the row says so too
            why = _eligibility_problem(decided, row)
            if why:
                problems.append(f"{where}: {why}")
            continue
        decision = "" if decided.strip().lower() == "none" and column != "effect_measure" else decided
        left.append({"record_id": str(len(left)), "value": eb._canonical(column, decision), "_where": where, "_log": r["decision"]})
        right.append({"record_id": str(len(right)), "value": eb._canonical(column, row[column]), "_row": row[column]})
    if left:
        for diff in verify_compare(pd.DataFrame(left), pd.DataFrame(right), fields=("value",)).to_dict("records"):
            i = int(diff["record_id"])
            problems.append(f"{left[i]['_where']}: the log decides {left[i]['_log']!r} but the row to be analysed says {right[i]['_row']!r}")
    return problems


def check_rows_against_log(kept_log, agreed, adjudicated) -> list:
    """Problems where the adjudicator's rows differ from what the two readers AGREED on, and the log does not say so. The other
    direction of `check_log_against_rows`: there the log is the claim and the rows are checked against it; here the rows have changed
    and the log must account for it, because an unlogged change to a published number is worse than a logged one that is wrong.

    Only a paper that has agreed rows AND adjudicated rows (a paper the rule routed that the readers did not dispute) has an agreement to
    change. For each, on the fields 07 compared (`PAPER_FIELDS`, `ASSOCIATION_FIELDS`; the free-text and code-filled columns were never
    agreed), compared as 07 compared them (numbers as numbers, a State list without order, case and spacing aside):
      - a value that differs needs an `agreed:<column>` line for that row (a paper column: any key whose first part is the paper);
        `eligibility` and `reason` need the `routing` line for the paper (one line settles both, and `check_log_against_rows` then
        compares it with the row);
      - an association row the adjudicator ADDED (its id is not among the readers' rows of that paper) must be named by an
        `agreed:<column>` line or a `pesticide_as_named_alias` line with its own key (the only kinds of line a three-part key can carry here), AND
        every compared value it carries must be accounted for, by its own `agreed:<column>` line for the new row or by ONE source row:
        a row the adjudicator dropped from the same paper and outcome group, which `pem.names.resolve` could not place (`unresolved`, the
        only case `adjudicate.md` offers an alias for: a trade name, a local name, an unusual spelling) and which the new row's
        `pesticide_as_named_alias` line renames. The source is the same row for every carried value (never a column from one dropped row and a
        column from another), is never a row the adjudicator kept, and is never a molecule or class the code had already placed: renaming
        one of those carries nothing over, so every populated value of the new row needs its own `agreed:<column>` line. A line for one
        column therefore never licenses another. A RENAMED row is a dropped row and an added row, and is judged as an added row.
        A row the adjudicator DROPPED stays dropped without a line (documented: the paper's rows are replaced wholesale).
    NOT covered, by construction: a paper the readers disputed has no agreed rows, so a row the adjudicator adds there has nothing to be
    compared with in this table (07's pass1.csv and pass2.csv hold the readers' rows; they are not read here)."""
    problems, declared, named, aliased = [], set(), set(), set()
    for r in kept_log[~kept_log["kind"].isin(["extra", "note"])].to_dict("records"):      # a remark or a call on an undisputed field names no new row
        key, name = " ".join(_looked_up_by(r).split()), r["field"].strip()
        parts = [p.strip() for p in key.split(" | ")]
        if len(parts) == 3:
            named.add(row_id(*parts))
            if r["kind"] == "alias":
                aliased.add(row_id(*parts))
        if r["kind"] == "routing":
            declared.update({(parts[0], "eligibility"), (parts[0], "reason")})
        elif r["kind"] == "agreed_changed":
            column = name[len("agreed:"):]
            declared.add((parts[0] if column in PAPER_COLUMNS else (row_id(*parts) if len(parts) == 3 else key), column))

    def same(column, one, two):
        return _n(eb._canonical(column, one)) == _n(eb._canonical(column, two))

    for paper in sorted(set(agreed["paper"]) & set(adjudicated["paper"])):
        kinds = {}
        for name, frame in (("agreed", agreed), ("adjudicated", adjudicated)):
            part = frame[frame["paper"] == paper]
            kinds[name] = (part[part["row_type"] == "paper"].to_dict("records"),
                           {row_id(r["paper"], r["pesticide_as_named"], r["outcome_group"]): r
                            for r in part[part["row_type"] == "association"].to_dict("records")})
        (agreed_paper, agreed_assoc), (new_paper, new_assoc) = kinds["agreed"], kinds["adjudicated"]
        for was, now in zip(agreed_paper[:1], new_paper[:1]):
            for column in eb.PAPER_FIELDS:
                if not same(column, was[column], now[column]) and (paper, column) not in declared:
                    line = "`routing` line (field eligibility)" if column in ("eligibility", "reason") else f"`agreed:{column}` line"
                    problems.append(f"adjudication.csv: {paper!r} / {column}: the readers agreed on {was[column]!r}, the adjudicated row says "
                                    f"{now[column]!r} and the log has no {line} for it")
        dropped = [r for rid, r in agreed_assoc.items() if rid not in new_assoc]
        for rid, now in new_assoc.items():
            was = agreed_assoc.get(rid)
            if was is None:
                shown = " | ".join((now["paper"], now["pesticide_as_named"], now["outcome_group"]))
                if rid not in named:
                    problems.append(f"adjudication.csv: {shown!r}: the adjudicator added this row (or renamed one: the readers' rows of {paper} "
                                    "do not include it) and the log has no `agreed:<column>` or alias line naming it")
                # a value is accounted for by its own `agreed:` line, or carried over from ONE dropped row that the alias line licenses
                sources = [r for r in dropped if rid in aliased and _n(r["outcome_group"]) == _n(now["outcome_group"])
                           and resolve(r["pesticide_as_named"]).level == UNRESOLVED]
                owing = [[c for c in eb.ASSOCIATION_FIELDS if _n(eb._canonical(c, now[c])) and (rid, c) not in declared
                          and not same(c, src[c], now[c])] for src in sources] or [[c for c in eb.ASSOCIATION_FIELDS
                          if _n(eb._canonical(c, now[c])) and (rid, c) not in declared]]
                for column in min(owing, key=len):
                    problems.append(f"adjudication.csv: {shown!r} / {column}: the adjudicator added this row (or renamed one) with "
                                    f"{column} {now[column]!r}, which is not carried over from the one dropped row (same paper and outcome group, a name the "
                                    f"code could not place) that this row's alias line renames, and the log has no `agreed:{column}` line "
                                    "for the new row")
                continue
            for column in eb.ASSOCIATION_FIELDS:
                if not same(column, was[column], now[column]) and (rid, column) not in declared:
                    shown = " | ".join((now["paper"], now["pesticide_as_named"], now["outcome_group"]))
                    problems.append(f"adjudication.csv: {shown!r} / {column}: the readers agreed on {was[column]!r}, the adjudicated row says "
                                    f"{now[column]!r} and the log has no `agreed:{column}` line for it")
    return problems


def read_retractions(path, keys):
    """(retracted: paper -> signal, number of papers whose latest check was `unreachable`, date of the latest block, problems). A retraction
    in ANY block stands: the check is sensitive on purpose, and a later clean answer does not undo an earlier retraction."""
    if not Path(path).exists():
        return {}, 0, "", [f"{path} is missing: the retraction check must have run (05_retractions.py)"]
    table = _read(path)
    if "signal" not in table.columns:
        table["signal"] = ""
    table = table.sort_values("checked_on", kind="stable")
    absent = sorted(set(keys) - set(table["key"]))
    problems = [f"outputs/retractions.csv has no row for {len(absent)} manifest papers, for example {absent[:5]}"] if absent else []
    retracted = {k: s for k, v, s in zip(table["key"], table["verdict"], table["signal"]) if v == "retracted"}
    latest = table.drop_duplicates("key", keep="last")
    return retracted, int((latest["verdict"] == "unreachable").sum()), table["checked_on"].max(), problems


def load_inputs(root=None, with_corrections=True, need_map=True, paths=None, held=(), zero_evidence=None, sole_row=False):
    """Read and cross-check every input; return the keyword arguments of `build_tables` plus the log and the notes. ValueError, naming
    every problem found, rather than a guess. `paths` is `_paths(root)` unless the caller gives another set of the same keys (the backward arm and its top-up,
    `src/19_reconcile_backward.py`, Task 28); `held` is a set of papers the caller holds out of the india-basis coverage check because it settles them itself
    (the arm's provisional table, `pem.armhold`): a paper there is not required to have an india-basis row. `zero_evidence` replaces `pem.zerorowinclude.evidence_problems` as the
    check of the zero-row table's evidence (the arm's, `pem.armzero`: the adjudicator did not log that paper's zero rows). `sole_row` switches on rule N10 of `clean_log` (the arm's only)."""
    paths = _paths(ROOT if root is None else root) if paths is None else paths
    for name in ("manifest", "agreed", "disagreements", "unrunnable") + (("map",) if need_map else ()):
        if not paths[name].exists():
            raise ValueError(f"{paths[name]} is missing")
    manifest, agreed = _read(paths["manifest"]), _read(paths["agreed"])
    disagreements, unrunnable = _read(paths["disagreements"]), _read(paths["unrunnable"])
    missing = [c for c in EXTRACT_COLUMNS if c not in agreed.columns]
    if missing:
        raise ValueError(f"agreed.csv lacks columns {missing}")
    adjudicated_all, log, supersession = read_adjudication(paths)     # the re-read already supersedes its papers (paper-level): rows and log alike
    on_disk = set(adjudicated_all["paper"])
    india_basis = None                                  # data/extraction/india_basis.csv resolves an EMPTY india (Task 20, DEV-17); absent: nothing is resolved
    if paths["india_basis"].exists():
        try:
            india_basis = indiabasis.as_lookup(indiabasis.read_table(paths["india_basis"]))
        except ValueError as err:
            raise ValueError(f"india_basis: {err}") from err
    overrides = None                                    # data/extraction/eligibility_overrides.csv (Task 22, DEV-19) and its provisional twin (Task 25, DEV-22); absent: nothing is overridden
    provisional = None
    if paths["overrides"].exists():
        try:
            overrides = eligibilityoverride.as_lookup(eligibilityoverride.read_table(paths["overrides"], EXCLUSION_CODES))
        except ValueError as err:
            raise ValueError(f"eligibility_overrides: {err}") from err
    if paths["overrides_provisional"].exists():
        try:
            provisional = eligibilityoverride.as_lookup(eligibilityoverride.read_table(paths["overrides_provisional"], EXCLUSION_CODES, provisional=True), provisional=True)
            overrides = eligibilityoverride.merge_lookups(overrides, provisional)
        except ValueError as err:
            raise ValueError(f"eligibility_overrides_provisional: {err}") from err
    zero_rows = None                                    # data/extraction/zero_row_includes.csv (Task 25, DEV-22); absent: an included paper with no association row is a problem
    if paths["zero_rows"].exists():
        try:
            zero_rows = zerorowinclude.as_lookup(zerorowinclude.read_table(paths["zero_rows"]))
        except ValueError as err:
            raise ValueError(f"zero_row_includes: {err}") from err
    log_exceptions = None                               # data/extraction/log_exceptions.csv (Task 23 fix 1, DEV-20); absent: no line is admitted by name
    if paths["log_exceptions"].exists():
        try:
            log_exceptions = read_log_exceptions(paths["log_exceptions"])
        except ValueError as err:
            raise ValueError(f"log_exceptions: {err}") from err
    if zero_rows:
        zero_problems = (zero_evidence or zerorowinclude.evidence_problems)(zero_rows, paths["returned"], superseded=set(supersession["paper"]))
        if zero_problems:
            raise ValueError("zero_row_includes: " + "; ".join(zero_problems))
    routed_agreed = routed_papers(agreed, india_basis)
    problems = check_sources(manifest, agreed, disagreements, unrunnable, on_disk, routed_agreed)
    routes = None
    if not problems:
        try:
            routes = study_routes(paths, manifest, adjudicated_all, routed_agreed)
        except ValueError as err:
            problems.append(str(err))
    expected = sorted((set(disagreements["paper"]) | routed_agreed) & set(manifest["key"]))
    sent = dict(zip(manifest["key"], manifest["fulltext_status"]))
    adjudicated = pd.DataFrame(columns=EXTRACT_COLUMNS)
    if expected and on_disk:
        try:
            adjudicated = _validated(adjudicated_all, expected, sent)
        except ValueError as err:
            problems.append(f"adjudicated rows: {err}")
    if problems:
        raise ValueError("; ".join(problems))
    rows = pd.concat([agreed[~agreed["paper"].isin(set(adjudicated["paper"]))][EXTRACT_COLUMNS], adjudicated], ignore_index=True)
    year = dict(zip(*(_read(paths["pool"])[c] for c in ("key", "year")))) if paths["pool"].exists() else {}
    rows["year"] = [year.get(p, "") if t == "paper" else "" for p, t in zip(rows["paper"], rows["row_type"])]
    paper_rows = rows[rows["row_type"] == "paper"]
    unheld = {k: v for k, v in india_basis.items() if k not in set(held)} if india_basis is not None else None        # a held paper is checked against its basis row by `pem.armhold`
    india_problems = indiabasis.coverage_problems(paper_rows[~paper_rows["paper"].isin(set(held))], unheld) if india_basis is not None else []
    kept_log, log_problems, normalisation = clean_log(log, disagreements, routed_agreed | set(disagreements["paper"]), rows=rows,
                                                      superseded=set(supersession["paper"]), exceptions=log_exceptions, sole_row=sole_row)
    retracted, unreachable, checked, retraction_problems = read_retractions(paths["retractions"], manifest["key"])
    problems = (india_problems + log_problems + check_log_against_rows(kept_log, rows) + check_rows_against_log(kept_log, agreed, adjudicated)
                + retraction_problems)
    if problems:
        raise ValueError("; ".join(problems))
    kwargs = {"rows": rows, "adjudicated": set(adjudicated["paper"]), "retracted": retracted,
              "population_map": _read(paths["map"]) if need_map else None,
              "corrections": _read(paths["corrections"]) if with_corrections and paths["corrections"].exists() else None,
              "settlements": _read(paths["settlements"]) if paths["settlements"].exists() else None, "india_basis": india_basis, "overrides": overrides,
              "zero_rows": zero_rows, "rob_redo": robredo.read_lookup(ROOT if root is None else root)}      # data/extraction/rob_redo_items.csv (Task 33, DEV-30); absent: nothing is redone
    return kwargs, {"log": kept_log, "normalisation": normalisation, "unrunnable": set(unrunnable["paper"]), "manifest": manifest, "routes": routes, "supersession": supersession,
                    "retraction_unreachable": unreachable, "retraction_checked_on": checked}


def build(root=None, sole_row=False) -> dict:
    """Run the whole step and write the tables. Returns the summary counts. ValueError, nothing written, on any problem."""
    root = ROOT if root is None else root
    kwargs, notes = load_inputs(root, sole_row=sole_row)
    tables = build_tables(**kwargs)
    check_names_placed(tables.unresolved)
    status = tables.status.assign(rule_unrunnable=["yes" if p in notes["unrunnable"] else "no" for p in tables.status["paper"]])
    status = status.reindex(columns=STATUS_COLUMNS)
    out = _paths(root)["out"]
    out.mkdir(parents=True, exist_ok=True)
    log = notes["log"][LOG_COLUMNS + ["kind"]]
    for name, frame in (("records.csv", tables.records), ("paper_status.csv", status), ("exclusions.csv", tables.exclusions),
                        ("unresolved.csv", tables.unresolved), ("adjudication_log.csv", log),
                        ("adjudication_log_public.csv", public_log(log))):            # committed (final review M-7): log, minus the one column that is not
        frame.to_csv(out / name, index=False, encoding="utf-8", lineterminator="\n")
    _paths(root)["normalisation"].parent.mkdir(parents=True, exist_ok=True)
    notes["normalisation"].to_csv(_paths(root)["normalisation"], index=False, encoding="utf-8", lineterminator="\n")
    summary = {**tables.counts, "coded_include_papers": int((notes["routes"]["eligibility"] == "include").sum()),
               "retraction_unreachable": notes["retraction_unreachable"], "retraction_checked_on": notes["retraction_checked_on"],
               "adjudicated_papers": len(kwargs["adjudicated"]), "log_rows": len(notes["log"])}
    # THE NUMBER EVERY LATER TABLE USES comes from here, not from prose: `included_papers` is what reconcile counts as included (the rule's and the table's decisions,
    # a paper with no association row refused), `coded_include_papers` is the readers' and adjudicator's raw count of `include` (outputs/included_set.csv).
    pd.DataFrame(list(summary.items()), columns=["measure", "value"]).to_csv(out / "reconcile_counts.csv", index=False, encoding="utf-8", lineterminator="\n")
    return summary


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/09_reconcile.py")
    try:
        summary = build(ROOT)
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")
    print(", ".join(f"{k} {v}" for k, v in summary.items()))


if __name__ == "__main__":
    main(sys.argv[1:])
