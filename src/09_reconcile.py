"""Phase 2, step 9: the study-level record table, from the readers' agreed rows and the adjudicated rows.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/09_reconcile.py

INPUTS (all under data/ or outputs/, committed values; no source text):
  data/extraction/manifest.csv            every paper sent to the readers (07_extract_batches.py)
  data/extraction/agreed.csv              ALL rows of every paper with no line in disagreements.csv, as pass 1 wrote them (so the free
                                          text is pass 1's wording, DEV-6)
  data/extraction/disagreements.csv, rule_unrunnable.csv        07's own lists
  data/extraction/adjudicated/*.csv       the adjudicator's rows (docs/prompts/adjudicate.md, step 2): ALL rows of every paper in its
                                          pack, in the form of docs/prompts/extract.md; they REPLACE the readers' rows for the paper
  data/extraction/adjudication.csv        the adjudicator's log: key,field,pass1,pass2,decision,reason
  data/extraction/population_map.csv      label, population_id, reason (08_population_map.py)
  data/extraction/name_settlements.csv    optional: paper, pesticide_as_named, level, cls, reason; the adjudicator's placement of a
                                          pesticide name the tables could not resolve, at `class` or `unspecified` (an alias is a
                                          data/literature_aliases.csv edit with a DEV entry instead)
  data/verification/corrections.csv       optional: the verification disagreements with the adjudicator's `decision` (10_verify.py)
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

WHICH PAPERS ARE STUDIES. The rule (`pem.evidence.screen`) decides, on the paper row as it stands, with three exceptions that name
what the rule cannot see: a reader's `duplicate_text` or `not_obtained_text` stands without it; a paper the rule cannot run on stands
on the readers' coded exclusion (07 let it stay out of the pack only if both readers excluded it alike) and is otherwise refused; and a
paper the rule routes (`ROUTING_CODES`) takes the adjudicator's coded eligibility and reason, and is refused until it has been
adjudicated. A paper the rule keeps but the readers coded `exclude` is a conflict and is refused, because including it would be a
guess; a rule exclusion of a paper the readers included stands (the readers supply fields, the rule decides). A retraction (any block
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

WRITES (data/extraction/): records.csv, paper_status.csv (one row per manifest paper, for the PRISMA flow), exclusions.csv (full-text
exclusions only: the pool `pem.check.draw_excluded` draws from), unresolved.csv, adjudication_log.csv. Nothing is written unless
everything is consistent: every problem found is raised together.
"""
import csv
import importlib
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem import indiabasis, linkage
from pem.check import VERIFY_FIELDS, _cell, verify_compare
from pem.evidence import (_FULLTEXT_RANK, _REPORT_RANK, BIOMARKER_GROUPS, EXTRACT_COLUMNS, OUTCOME_GROUPS,
                          PAPER_COLUMNS, ROUTING_CODES, direction_rule_problem, link_reports, ohat_tier, record_layer, screen)
from pem.linkage import RECORD_COLUMNS
from pem.names import class_can_host_a_study, known_classes, resolve

eb = importlib.import_module("07_extract_batches")

ROOT = Path(__file__).resolve().parents[1]
UNRESOLVED = "unresolved"
# what a reader may write for an exclusion (docs/prompts/extract.md); the two a reader writes BEFORE the rules run stand on their own
EXCLUSION_CODES = ("not_india", "diaspora", "india_not_separable", "animal_or_in_vitro", "review", "acute_poisoning",
                   "poisoning_sequelae", "out_of_scope_outcome", "no_comparison", "duplicate_text", "not_obtained_text")
CODED_BEFORE_RULES = ("duplicate_text", "not_obtained_text")
VALID_OUTCOME_GROUPS = tuple(OUTCOME_GROUPS) + tuple(BIOMARKER_GROUPS)
# columns of records.csv after RECORD_COLUMNS (ruling P-3: what Task 12's Table 1 and Task 13's author key read)
EXTRA_COLUMNS = ["record_id", "paper", "primary_paper", "pesticide_as_named", "outcome_text", "comparison", "effect_measure",
                 "estimate", "ci_low", "ci_high", "direction_rule", "notes", "population", "population_id", "state", "period",
                 "n_participants", "exposure_route", "exposure_method", "fulltext_status", "language", "report_type", "year",
                 "linked_reports", "bm_comparison", "bm_lab_blinded", "bm_n_adequate", "bm_smoking_age", "india_basis", "key_group", "key_group_size"]
RECORD_FILE_COLUMNS = RECORD_COLUMNS + EXTRA_COLUMNS
STATUS_COLUMNS = ["paper", "status", "reason", "decided_by", "matched_phrase", "study_id", "rule_unrunnable", "retraction_signal"]
EXCLUSION_COLUMNS = ["paper", "stage", "reason", "matched_phrase"]
UNRESOLVED_COLUMNS = ["record_id", "paper", "pesticide_as_named", "outcome_group"]
LOG_COLUMNS = ["key", "field", "pass1", "pass2", "decision", "reason"]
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
    """(screen result, None) or (None, error text) for one paper row. `india_basis` (`pem.indiabasis.as_lookup` of data/extraction/india_basis.csv, or None)
    fills an EMPTY `india` before the rule runs (Task 20, DEV-17); a reader's own non-empty answer is never touched."""
    try:
        row, _ = indiabasis.resolve_row(row, india_basis)
        return screen({**row, "design": row["design_group"]}), None
    except (ValueError, KeyError, TypeError) as err:
        return None, f"{type(err).__name__}: {err}"


def routed_papers(rows, india_basis=None) -> set:
    """The papers whose row the eligibility rule routes by one of its own codes: they need the adjudicator whatever the two readers said."""
    out = set()
    for row in rows[rows["row_type"] == "paper"].to_dict("records"):
        if _n(row["eligibility"]) == "exclude" and _n(row["reason"]) in CODED_BEFORE_RULES:
            continue                                  # the text is not the paper: the rule is never consulted, so it routes nothing
        result, _ = _rule(row, india_basis)
        if result is not None and result["adjudicate"]:
            out.add(row["paper"])
    return out


def paper_decisions(rows, adjudicated, problems, india_basis=None) -> pd.DataFrame:
    """One row per paper: paper, status (included | excluded), reason, decided_by, matched_phrase. Problems are appended to the list."""
    out = []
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
                problems.append(f"{paper}: the readers coded it exclude ({row['reason']!r}) but the rule keeps it: a conflict that "
                                "changes the study's counts, so it is not decided here")
                continue
        if status == "included" and paper not in assoc_papers:
            problems.append(f"{paper}: included but has no association row")
            continue
        out.append({"paper": paper, "status": status, "reason": reason, "decided_by": decided, "matched_phrase": phrase})
    return pd.DataFrame(out, columns=["paper", "status", "reason", "decided_by", "matched_phrase"])


# ---- corrections and names -------------------------------------------------------------------------------------------

def _apply_corrections(assoc, corrections, problems):
    if corrections is None or corrections.empty:
        return assoc
    assoc = assoc.copy()
    index = {rid: i for i, rid in zip(assoc.index, assoc["row_id"])}
    seen = set()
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
                assoc.at[index[rid], name] = decision
            elif name in BLANK_WHEN_NONE:
                assoc.at[index[rid], name] = ""          # `none` means "the paper prints no value"
            elif name == "effect_measure":
                assoc.at[index[rid], name] = "none"       # `none` IS the controlled value of a paper that reports no measure
            else:
                problems.append(f"corrections: {rid} / {name}: `none` is not a value of {name}; give the direction the paper reports")
    return assoc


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


def build_tables(rows, population_map=None, *, adjudicated=(), corrections=None, settlements=None, retracted=None, india_basis=None) -> Tables:
    """Everything derived from the settled rows (EXTRACT_COLUMNS, both row types, optionally a `year` on paper rows).

    `adjudicated` is the set of papers whose rows are the adjudicator's; `retracted` maps paper -> retraction signal; `india_basis` is the lookup that
    resolves an EMPTY `india` (`pem.indiabasis.as_lookup`; see that module) and puts each paper's basis in the records' `india_basis` column. With no
    `population_map` it stops after deciding which papers are studies (what 08_population_map.py needs). ValueError, naming every
    problem found, rather than a guess."""
    rows = rows.astype(str).reset_index(drop=True)
    if "year" not in rows.columns:
        rows["year"] = ""
    adjudicated, retracted = set(adjudicated), dict(retracted or {})
    problems = []
    decisions = paper_decisions(rows, adjudicated, problems, india_basis)
    decisions["retraction_signal"] = ""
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
                   "retracted": int((decisions["status"] == "retracted").sum())})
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
    base.records, extra = _records(assoc, linked, problems)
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
                        "unresolved_rows": len(base.unresolved), "records_sharing_a_key": extra,
                        "settled_to_class": int((assoc["settled_to"] == "class").sum()),
                        "settled_to_unspecified": int((assoc["settled_to"] == "unspecified").sum()),
                        "studies_with_conflicting_design_group": int((designs > 1).sum())})
    return base


def _records(assoc, linked, problems):
    """(records, number of records that share a (study, level, pesticide, outcome group) key with another record from the same paper)."""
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
                                 paper["fulltext_status"])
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


def reconcile_studies(papers, population_map, *, adjudicated=(), corrections=None, settlements=None, retracted=None, india_basis=None) -> pd.DataFrame:
    """The association records (RECORD_FILE_COLUMNS) of the studies in `papers`: extraction rows of both kinds, from which the rule picks
    the included papers. See `build_tables` for the arguments."""
    return build_tables(papers, population_map, adjudicated=adjudicated, corrections=corrections, settlements=settlements,
                        retracted=retracted, india_basis=india_basis).records


# ---- the files -------------------------------------------------------------------------------------------------------

def _paths(root):
    root = Path(root)
    ex = root / "data" / "extraction"
    return {"manifest": ex / "manifest.csv", "agreed": ex / "agreed.csv", "disagreements": ex / "disagreements.csv",
            "unrunnable": ex / "rule_unrunnable.csv", "adjudicated": ex / "adjudicated", "log": ex / "adjudication.csv",
            "map": ex / "population_map.csv", "settlements": ex / "name_settlements.csv",
            "corrections": root / "data" / "verification" / "corrections.csv", "retractions": root / "outputs" / "retractions.csv",
            "india_basis": root / indiabasis.TABLE_PATH,
            "pool": root / "data" / "search" / "records.csv", "out": ex}


def _adjudicated_papers_on_disk(folder):
    """The papers named in the adjudicated CSVs (strict header), so that rows for a paper nobody routed are seen even when none is expected."""
    papers = set()
    for path in sorted(folder.glob("*.csv")) if folder.is_dir() else []:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if sorted(reader.fieldnames or []) != sorted(EXTRACT_COLUMNS):
                raise ValueError(f"{path.name}: the header is not the extraction form")
            papers |= {r["paper"].strip() for r in reader if r["paper"].strip()}
    return papers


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
        if (row["routed"] == "yes") != (where == "disputed"):
            problems.append(f"rule_unrunnable.csv says {paper} is routed={row['routed']} but it is {where} (routed papers must be in "
                            "disagreements.csv, the others in agreed.csv)")
    return problems


def clean_log(log, disagreements, routed_papers_set, adjudicated_rows=None) -> tuple[pd.DataFrame, list]:
    """(the adjudication log restricted to real log rows with a `kind` column, problems). Dropped: the informational rule lines.
    Kept: a decision for a disagreement on an extraction column (`disagreement`), for a routed paper's eligibility (`routing`), a change
    to an agreed row (`agreed_changed`, field `agreed:<column>`) and the alias a name needs (`alias`). Anything else is a problem, and so
    is a disagreement with no log row or with no decision."""
    problems = []
    genuine = disagreements[~disagreements["field"].map(_informational) & (disagreements["field"] != "row")]
    notcol = sorted(set(genuine["field"]) - set(EXTRACT_COLUMNS))
    if notcol:
        problems.append(f"disagreements.csv has fields that are not extraction columns: {notcol}")
    wanted = {(" ".join(k.split()), f) for k, f in zip(genuine["key"], genuine["field"])}
    rows, seen = [], set()
    for r in log[~log["field"].map(_informational)].to_dict("records"):
        key, name = " ".join(r["key"].split()), r["field"].strip()
        if (key, name) in wanted:
            kind = "disagreement"
        elif name == "eligibility" and key in routed_papers_set:
            kind = "routing"
        elif name.startswith("agreed:") and name[len("agreed:"):] in EXTRACT_COLUMNS:
            kind = "agreed_changed"
        elif name == "pesticide_as_named_alias":
            kind = "alias"
        else:
            problems.append(f"adjudication.csv: a row for {key!r} / {name!r}, which is not a disagreement, a routed paper's eligibility, an "
                            "agreed:<column> change or a pesticide_as_named_alias")
            continue
        if not r["decision"].strip():
            problems.append(f"adjudication.csv: {key!r} / {name!r} has no decision (write `none` where the paper gives no value)")
        seen.add((key, name))
        rows.append({**{c: r[c] for c in LOG_COLUMNS}, "kind": kind})
    unlogged = sorted(wanted - seen)
    if unlogged:
        problems.append(f"{len(unlogged)} disagreements have no row in adjudication.csv, for example {unlogged[:3]}")
    return pd.DataFrame(rows, columns=LOG_COLUMNS + ["kind"]), problems


def _eligibility_problem(decision, row) -> str | None:
    """Why an adjudicator's eligibility decision (`include`, or `exclude` followed by exactly one exclusion code) is not what the paper row says."""
    tokens = [t for t in re.split(r"[\s:;,]+", str(decision).strip().lower()) if t]
    verb, rest = (tokens[0] if tokens else ""), tokens[1:]
    if not ((verb == "include" and not rest) or (verb == "exclude" and len(rest) == 1 and rest[0] in EXCLUSION_CODES)):
        return f"the log decision {decision!r} is not `include` or `exclude` followed by one of the codes {EXCLUSION_CODES}"
    if _n(row["eligibility"]) != verb or (rest and _n(row["reason"]) != rest[0]):
        return f"the log says {decision!r} but the paper row says eligibility {row['eligibility']!r}, reason {row['reason']!r}"
    return None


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
    for r in kept_log[kept_log["kind"] != "alias"].to_dict("records"):
        key, name = " ".join(r["key"].split()), r["field"].strip()
        column = name[len("agreed:"):] if r["kind"] == "agreed_changed" else name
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
            why = _eligibility_problem(r["decision"], row)
            if why:
                problems.append(f"{where}: {why}")
            continue
        decision = "" if r["decision"].strip().lower() == "none" and column != "effect_measure" else r["decision"]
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
    for r in kept_log.to_dict("records"):
        key, name = " ".join(r["key"].split()), r["field"].strip()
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


def load_inputs(root=None, with_corrections=True, need_map=True):
    """Read and cross-check every input; return the keyword arguments of `build_tables` plus the log and the notes. ValueError, naming
    every problem found, rather than a guess."""
    paths = _paths(ROOT if root is None else root)
    for name in ("manifest", "agreed", "disagreements", "unrunnable") + (("map",) if need_map else ()):
        if not paths[name].exists():
            raise ValueError(f"{paths[name]} is missing")
    manifest, agreed = _read(paths["manifest"]), _read(paths["agreed"])
    disagreements, unrunnable = _read(paths["disagreements"]), _read(paths["unrunnable"])
    missing = [c for c in EXTRACT_COLUMNS if c not in agreed.columns]
    if missing:
        raise ValueError(f"agreed.csv lacks columns {missing}")
    on_disk = _adjudicated_papers_on_disk(paths["adjudicated"])
    india_basis = None                                  # data/extraction/india_basis.csv resolves an EMPTY india (Task 20, DEV-17); absent: nothing is resolved
    if paths["india_basis"].exists():
        try:
            india_basis = indiabasis.as_lookup(indiabasis.read_table(paths["india_basis"]))
        except ValueError as err:
            raise ValueError(f"india_basis: {err}") from err
    routed_agreed = routed_papers(agreed, india_basis)
    problems = check_sources(manifest, agreed, disagreements, unrunnable, on_disk, routed_agreed)
    expected = sorted((set(disagreements["paper"]) | routed_agreed) & set(manifest["key"]))
    sent = dict(zip(manifest["key"], manifest["fulltext_status"]))
    adjudicated = pd.DataFrame(columns=EXTRACT_COLUMNS)
    if expected and on_disk:
        try:
            adjudicated = eb.collect_extraction(paths["adjudicated"], expected, fulltext_status=sent)
        except ValueError as err:
            problems.append(f"adjudicated rows: {err}")
    if problems:
        raise ValueError("; ".join(problems))
    rows = pd.concat([agreed[~agreed["paper"].isin(set(adjudicated["paper"]))][EXTRACT_COLUMNS], adjudicated], ignore_index=True)
    year = dict(zip(*(_read(paths["pool"])[c] for c in ("key", "year")))) if paths["pool"].exists() else {}
    rows["year"] = [year.get(p, "") if t == "paper" else "" for p, t in zip(rows["paper"], rows["row_type"])]
    india_problems = indiabasis.coverage_problems(rows[rows["row_type"] == "paper"], india_basis) if india_basis is not None else []
    log = _read(paths["log"]) if paths["log"].exists() else pd.DataFrame(columns=LOG_COLUMNS)
    kept_log, log_problems = clean_log(log, disagreements, routed_agreed | set(disagreements["paper"]))
    retracted, unreachable, checked, retraction_problems = read_retractions(paths["retractions"], manifest["key"])
    problems = (india_problems + log_problems + check_log_against_rows(kept_log, rows) + check_rows_against_log(kept_log, agreed, adjudicated)
                + retraction_problems)
    if problems:
        raise ValueError("; ".join(problems))
    kwargs = {"rows": rows, "adjudicated": set(adjudicated["paper"]), "retracted": retracted,
              "population_map": _read(paths["map"]) if need_map else None,
              "corrections": _read(paths["corrections"]) if with_corrections and paths["corrections"].exists() else None,
              "settlements": _read(paths["settlements"]) if paths["settlements"].exists() else None, "india_basis": india_basis}
    return kwargs, {"log": kept_log, "unrunnable": set(unrunnable["paper"]), "manifest": manifest,
                    "retraction_unreachable": unreachable, "retraction_checked_on": checked}


def build(root=None) -> dict:
    """Run the whole step and write the tables. Returns the summary counts. ValueError, nothing written, on any problem."""
    root = ROOT if root is None else root
    kwargs, notes = load_inputs(root)
    tables = build_tables(**kwargs)
    check_names_placed(tables.unresolved)
    status = tables.status.assign(rule_unrunnable=["yes" if p in notes["unrunnable"] else "no" for p in tables.status["paper"]])
    status = status.reindex(columns=STATUS_COLUMNS)
    out = _paths(root)["out"]
    out.mkdir(parents=True, exist_ok=True)
    for name, frame in (("records.csv", tables.records), ("paper_status.csv", status), ("exclusions.csv", tables.exclusions),
                        ("unresolved.csv", tables.unresolved), ("adjudication_log.csv", notes["log"])):
        frame.to_csv(out / name, index=False, encoding="utf-8", lineterminator="\n")
    return {**tables.counts, "retraction_unreachable": notes["retraction_unreachable"], "retraction_checked_on": notes["retraction_checked_on"],
            "adjudicated_papers": len(kwargs["adjudicated"]), "log_rows": len(notes["log"])}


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
