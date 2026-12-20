"""Task 25 (DEV-22): the two tables that let `src/09_reconcile.py` run to completion on the real data.

  1. `data/extraction/zero_row_includes.csv` (`pem.zerorowinclude`): an included paper with NO association row is valid by the adjudicator's standing rule 14 and the
     plan (L44, L304), admitted ONLY by name, each row pointing at the returned log line that says so. Listed and such a paper: admitted. Listed and not such a paper:
     refused as stale. Such a paper and not listed: still a problem.
  2. `data/extraction/eligibility_overrides_provisional.csv` (`pem.eligibilityoverride`, provisional=True): the two papers that are the AUTHOR's call. The readers' own
     exclusion is applied PROVISIONALLY, `decided_by` says so, and `provisional_rows` is the one function that lists them. DEV-19's six rows are untouched.

THREE LAYERS, as in tests/test_eligibility_overrides.py: unit tests on synthetic rows and synthetic roots (run everywhere); committed-file tests (run on a clean
checkout); raw-data tests (skip on a clean checkout, with the reason). No test writes under the repository root: every build runs in a `tmp_path` root.
"""
import importlib
from pathlib import Path

import pandas as pd
import pytest

from pem import eligibilityoverride as eo
from pem import zerorowinclude as zr
from test_eligibility_overrides import OUTCOME, conflict, entry
from test_reconcile_runner import LOG_HEADER, RETURNED, assoc_row, build_failure, dispute, frame, make_root, paper_row, write_csv

rec = importlib.import_module("09_reconcile")

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")
ZERO_FILE = ROOT / "data" / "extraction" / "zero_row_includes.csv"
PROVISIONAL_FILE = ROOT / "data" / "extraction" / "eligibility_overrides_provisional.csv"
FINAL_FILE = ROOT / "data" / "extraction" / "eligibility_overrides.csv"
RAW = ROOT / "data_raw" / "extraction" / "adjudication" / "returned"
needs_raw = pytest.mark.skipif(not RAW.is_dir(), reason="needs the returned adjudication files under data_raw/ (git-ignored): skipped on a clean checkout, "
                                                       "where the committed-file tests hold the same figures")
SAYS = "Eligible; included with zero association rows because the abstract names no analysed result (rule 14)"


def provisional_entry(paper="P1", **values):
    return {**entry(paper), "author_question": "Is this outcome in scope?", **values}


def provisional_lookup(*entries):
    return eo.as_lookup(pd.DataFrame(list(entries), columns=eo.PROVISIONAL_COLUMNS), provisional=True)


def decide(rows, overrides=None, zero_rows=None, adjudicated=()):
    problems = []
    decisions = rec.paper_decisions(frame(rows), set(adjudicated), problems, None, overrides, zero_rows)
    return decisions.set_index("paper"), problems


# ---- zero-row includes: the unit rule -----------------------------------------------------------------------------------

def test_a_listed_included_paper_with_no_association_row_is_admitted_and_an_unlisted_one_is_still_a_problem():
    rows = [paper_row("P1"), paper_row("P2"), paper_row("P3"), assoc_row("P3")]
    decisions, problems = decide(rows, zero_rows={"P1": "adj_x_log.csv:P1/rule_verdict"})
    assert list(decisions.index) == ["P1", "P3"] and set(decisions["status"]) == {"included"}
    assert len(problems) == 1 and problems[0].startswith("P2: included but has no association row")
    assert "zero_row_includes.csv" in problems[0]
    decisions, problems = decide(rows)                                                      # no table at all: both are problems
    assert sorted(p.split(":")[0] for p in problems) == ["P1", "P2"]


def test_a_listed_paper_that_is_not_an_included_zero_row_paper_is_refused_as_stale():
    with_rows = [paper_row("P1"), assoc_row("P1")]                                          # included, and it has an association row
    excluded = [paper_row("P2", india="no", eligibility="exclude", reason="not_india")]    # excluded
    zero = {"P1": "e", "P2": "e", "P9": "e"}                                                # P9 is in no row at all
    _, problems = decide(with_rows + excluded, zero_rows=zero)
    stale = {p.split(":")[0]: p for p in problems}
    assert set(stale) == {"P1", "P2", "P9"} and all("zero_row_includes.csv has a row" in p and "a stale row" in p for p in problems)
    assert "has association rows" in stale["P1"] and "is excluded, not included" in stale["P2"] and "not in the study" in stale["P9"]


def test_a_zero_row_include_counts_as_an_included_study_and_adds_to_no_molecule(tmp_path):
    agreed = [paper_row("pmid:1"), assoc_row("pmid:1"), paper_row("pmid:2", exposure_route="residential")]
    root = make_root(tmp_path, agreed=agreed)
    write_csv(root / "data" / "extraction" / "zero_row_includes.csv", [], zr.TABLE_COLUMNS)
    assert "pmid:2: included but has no association row" in build_failure(root)
    adjudicated = [paper_row("pmid:2"), assoc_row("pmid:2")][:1]
    world = make_root(tmp_path / "w", agreed=[paper_row("pmid:1"), assoc_row("pmid:1")], adjudicated=adjudicated, disagreements=[dispute("pmid:2", field="state")],
                      log=[{"key": "pmid:2", "field": "state", "pass1": "Kerala", "pass2": "Goa", "decision": "Kerala", "reason": "Table 1"},
                           {"key": "pmid:2", "field": "rule_verdict", "pass1": "keep=True", "pass2": "keep=True", "decision": "include layer=main", "reason": SAYS}])
    write_csv(world / "data" / "extraction" / "zero_row_includes.csv", [{"paper": "pmid:2", "evidence": "adj_test_log.csv:pmid:2/rule_verdict"}], zr.TABLE_COLUMNS)
    summary = rec.build(world)
    records = pd.read_csv(world / "data" / "extraction" / "records.csv", dtype=str, keep_default_na=False)
    status = pd.read_csv(world / "data" / "extraction" / "paper_status.csv", dtype=str, keep_default_na=False).set_index("paper")
    assert summary["included_papers"] == 2 and summary["zero_row_included_papers"] == 1 and summary["coded_include_papers"] == 2
    assert status.at["pmid:2", "status"] == "included" and status.at["pmid:2", "study_id"] != ""
    assert set(records["paper"]) == {"pmid:1"}                                              # it adds to no molecule: no association record
    assert summary["studies"] == 2 and summary["records"] == 1


def test_the_build_refuses_a_stale_zero_row_and_writes_nothing(tmp_path):
    root = make_root(tmp_path, agreed=[paper_row("pmid:1"), assoc_row("pmid:1")],
                     log=[{"key": "pmid:1", "field": "rule_verdict", "pass1": "keep=True", "pass2": "keep=True", "decision": "include layer=main", "reason": SAYS}])
    write_csv(root / "data" / "extraction" / "zero_row_includes.csv", [{"paper": "pmid:1", "evidence": "adj_test_log.csv:pmid:1/rule_verdict"}], zr.TABLE_COLUMNS)
    message = build_failure(root)
    assert "pmid:1: zero_row_includes.csv has a row but the paper is not an included paper with no association row (the paper has association rows)" in message
    assert not (root / "data" / "extraction" / "records.csv").exists()


# ---- zero-row includes: the table and its evidence ----------------------------------------------------------------------

@pytest.mark.parametrize("row,message", [
    ({"paper": "P1", "evidence": "free text"}, "is not `<log file>:<key>/<field>`"),
    ({"paper": "P1", "evidence": "adj_x_log.csv:P2/rule_verdict"}, "is not a line about this paper"),
    ({"paper": "P1", "evidence": "notes.csv:P1/rule_verdict"}, "is not `<log file>:<key>/<field>`"),
    ({"paper": " ", "evidence": "adj_x_log.csv: /rule_verdict"}, "a row has no paper key")])
def test_the_zero_row_table_is_read_strictly(row, message, tmp_path):
    path = tmp_path / "zero_row_includes.csv"
    pd.DataFrame([row], columns=zr.TABLE_COLUMNS).to_csv(path, index=False)
    with pytest.raises(ValueError, match="zero_row_includes.csv: ") as err:
        zr.read_table(path)
    assert message in str(err.value)
    pd.DataFrame([{"paper": "P1", "evidence": "adj_x_log.csv:P1/rule_verdict"}] * 2, columns=zr.TABLE_COLUMNS).to_csv(path, index=False)
    with pytest.raises(ValueError, match="P1: more than one row"):
        zr.read_table(path)
    pd.DataFrame([{"paper": "P1"}]).to_csv(path, index=False)
    with pytest.raises(ValueError, match="the columns are"):
        zr.read_table(path)


def test_the_evidence_must_be_a_line_of_a_returned_log_that_says_the_paper_has_zero_rows(tmp_path):
    returned = tmp_path.joinpath(*RETURNED)
    write_csv(returned / "adj_a_log.csv", [
        {"key": "P1 | drug | breast_cancer", "field": "agreed:row", "pass1": "", "pass2": "", "decision": "removed: paper included with zero association rows", "reason": "x"},
        {"key": "P2", "field": "rule_verdict", "pass1": "", "pass2": "", "decision": "include layer=main", "reason": SAYS},
        {"key": "P3", "field": "rule_verdict", "pass1": "", "pass2": "", "decision": "include layer=main", "reason": "a row was written"}], LOG_HEADER)
    ok = {"P1": "adj_a_log.csv:P1 | drug | breast_cancer/agreed:row", "P2": "adj_a_log.csv:P2/rule_verdict"}
    assert zr.evidence_problems(ok, returned) == []
    bad = {"P3": "adj_a_log.csv:P3/rule_verdict", "P4": "adj_a_log.csv:P4/rule_verdict", "P5": "adj_missing_log.csv:P5/rule_verdict",
           "P2": "adj_a_log.csv:P2/routing"}
    problems = zr.evidence_problems(bad, returned)
    text = "; ".join(problems)
    assert len(problems) == 4
    assert "P3: the line 'P3' / 'rule_verdict' of adj_a_log.csv does not say" in text and "P4: adj_a_log.csv has no line" in text
    assert "P5: the evidence file adj_missing_log.csv is not in" in text and "P2: adj_a_log.csv has no line with key 'P2' and field 'routing'" in text
    assert "superseded" in "; ".join(zr.evidence_problems({"P2": ok["P2"]}, returned, superseded={"P2"}))


def test_the_build_checks_the_evidence_against_the_returned_log(tmp_path):
    world = make_root(tmp_path, agreed=[paper_row("pmid:1"), assoc_row("pmid:1")], adjudicated=[paper_row("pmid:2")], disagreements=[dispute("pmid:2", field="state")],
                      log=[{"key": "pmid:2", "field": "state", "pass1": "Kerala", "pass2": "Goa", "decision": "Kerala", "reason": "Table 1"}])
    write_csv(world / "data" / "extraction" / "zero_row_includes.csv", [{"paper": "pmid:2", "evidence": "adj_test_log.csv:pmid:2/rule_verdict"}], zr.TABLE_COLUMNS)
    assert "zero_row_includes: pmid:2: adj_test_log.csv has no line with key 'pmid:2' and field 'rule_verdict'" in build_failure(world)


# ---- provisional overrides: the unit rule -------------------------------------------------------------------------------

def test_a_provisional_override_applies_the_readers_exclusion_and_says_it_is_provisional():
    decisions, problems = decide([conflict()], provisional_lookup(provisional_entry()))
    assert problems == []
    assert decisions.loc["P1"].to_dict() == {"status": "excluded", "reason": "out_of_scope_outcome", "decided_by": eo.DECIDED_BY_PROVISIONAL, "matched_phrase": "cancer"}
    assert eo.is_provisional(decisions.at["P1", "decided_by"]) and not eo.is_provisional(eo.DECIDED_BY)
    assert "PROVISIONAL" in eo.DECIDED_BY_PROVISIONAL and eo.DECIDED_BY == "eligibility override (DEV-19)"      # DEV-19's mark is unchanged


def test_a_provisional_row_cannot_apply_to_a_paper_the_readers_included():
    rows = [paper_row("P1", outcome=OUTCOME), assoc_row("P1", group="other_solid_cancer", outcome_text="cancer")]        # coded include, and the rule keeps it
    decisions, problems = decide(rows, provisional_lookup(provisional_entry()))
    assert decisions.at["P1", "status"] == "included" and decisions.at["P1", "decided_by"] == "rule"
    assert len(problems) == 1 and "P1: eligibility_overrides_provisional.csv has a row but the paper is not in the conflict it settles" in problems[0]
    _, problems = decide([conflict("P1")], provisional_lookup(provisional_entry("P1"), provisional_entry("P9")))
    assert len(problems) == 1 and problems[0].startswith("P9: eligibility_overrides_provisional.csv has a row for a paper that is not in the study")


def test_a_provisional_row_is_applied_by_the_same_checks_as_a_final_row():
    _, problems = decide([conflict()], provisional_lookup(provisional_entry(reason="no_comparison")))
    assert len(problems) == 1 and "the table does not re-code a reader" in problems[0]
    _, problems = decide([conflict()], provisional_lookup(provisional_entry(rule_matched_phrase="tumour")))
    assert len(problems) == 1 and "the rule gives 'other_solid_cancer' by 'cancer'" in problems[0]
    _, problems = decide([conflict()])                                                                                 # no row at all: refused as before
    assert len(problems) == 1 and "the readers coded it exclude" in problems[0]


def test_a_paper_in_both_tables_is_refused_and_the_merge_marks_only_the_provisional_rows():
    final = eo.as_lookup(pd.DataFrame([entry("P1"), entry("P2")], columns=eo.TABLE_COLUMNS))
    provisional = provisional_lookup(provisional_entry("P3"))
    merged = eo.merge_lookups(final, provisional)
    assert set(merged) == {"P1", "P2", "P3"} and [bool(merged[p].get("provisional")) for p in ("P1", "P2", "P3")] == [False, False, True]
    with pytest.raises(ValueError, match=r"\['P1'\] are in both"):
        eo.merge_lookups(final, provisional_lookup(provisional_entry("P1")))
    assert eo.merge_lookups(None, None) is None and set(eo.merge_lookups(None, provisional)) == {"P3"} and set(eo.merge_lookups(final, None)) == {"P1", "P2"}


@pytest.mark.parametrize("change,message", [({"author_question": " "}, "has no author_question"), ({"decision": "include"}, "decision 'include' is not 'exclude'"),
                                            ({"checked_on": "today"}, "is not an ISO date"), ({"protocol_basis": "the plan"}, "does not cite the plan")])
def test_the_provisional_table_is_read_strictly(change, message, tmp_path):
    path = tmp_path / "eligibility_overrides_provisional.csv"
    pd.DataFrame([provisional_entry(**change)], columns=eo.PROVISIONAL_COLUMNS).to_csv(path, index=False)
    with pytest.raises(ValueError) as err:
        eo.read_table(path, rec.EXCLUSION_CODES, provisional=True)
    assert message in str(err.value)
    pd.DataFrame([entry()], columns=eo.TABLE_COLUMNS).to_csv(path, index=False)                                        # the first table's columns are not this table's
    with pytest.raises(ValueError, match="the columns are"):
        eo.read_table(path, rec.EXCLUSION_CODES, provisional=True)


# ---- provisional overrides: the build and the one listing ---------------------------------------------------------------

def agreed_world():
    return [paper_row("pmid:1"), assoc_row("pmid:1"), conflict("pmid:2"), conflict("pmid:4"), paper_row("pmid:3", india="no", eligibility="exclude", reason="not_india")]


def test_the_build_marks_a_provisional_exclusion_in_paper_status_and_counts_it_apart(tmp_path):
    root = make_root(tmp_path, agreed=agreed_world(), overrides=[entry("pmid:2")])
    write_csv(root / "data" / "extraction" / "eligibility_overrides_provisional.csv", [provisional_entry("pmid:4")], eo.PROVISIONAL_COLUMNS)
    summary = rec.build(root)
    ex = root / "data" / "extraction"
    status = pd.read_csv(ex / "paper_status.csv", dtype=str, keep_default_na=False).set_index("paper")
    assert status.at["pmid:4", "decided_by"] == eo.DECIDED_BY_PROVISIONAL and status.at["pmid:2", "decided_by"] == eo.DECIDED_BY
    provisional = status[status["decided_by"].map(eo.is_provisional)]
    assert list(provisional.index) == ["pmid:4"] and set(provisional["status"]) == {"excluded"}
    assert summary["eligibility_overrides_applied"] == 1 and summary["provisional_overrides_applied"] == 1 and summary["included_papers"] == 1
    assert "pmid:4" in set(pd.read_csv(ex / "exclusions.csv", dtype=str)["paper"])


def test_the_build_refuses_a_paper_in_both_tables_a_stale_provisional_row_and_a_missing_row(tmp_path):
    both = make_root(tmp_path / "a", agreed=agreed_world(), overrides=[entry("pmid:2"), entry("pmid:4")])
    write_csv(both / "data" / "extraction" / "eligibility_overrides_provisional.csv", [provisional_entry("pmid:4")], eo.PROVISIONAL_COLUMNS)
    assert "eligibility_overrides_provisional: ['pmid:4'] are in both" in build_failure(both)
    stale = make_root(tmp_path / "b", agreed=agreed_world(), overrides=[entry("pmid:2"), entry("pmid:4")])
    write_csv(stale / "data" / "extraction" / "eligibility_overrides_provisional.csv", [provisional_entry("pmid:1")], eo.PROVISIONAL_COLUMNS)
    assert "pmid:1: eligibility_overrides_provisional.csv has a row but the paper is not in the conflict" in build_failure(stale)
    missing = make_root(tmp_path / "c", agreed=agreed_world(), overrides=[entry("pmid:2")])
    assert "pmid:4: the readers coded it exclude" in build_failure(missing)


def test_provisional_rows_is_the_one_listing_and_returns_exactly_the_provisional_rows(tmp_path):
    root = make_root(tmp_path, agreed=agreed_world(), overrides=[entry("pmid:2")])
    assert list(eo.provisional_rows(rec.EXCLUSION_CODES, root).columns) == eo.PROVISIONAL_COLUMNS and eo.provisional_rows(rec.EXCLUSION_CODES, root).empty
    write_csv(root / "data" / "extraction" / "eligibility_overrides_provisional.csv", [provisional_entry("pmid:4")], eo.PROVISIONAL_COLUMNS)
    listed = eo.provisional_rows(rec.EXCLUSION_CODES, root)
    assert list(listed["paper"]) == ["pmid:4"] and listed.at[0, "author_question"] == "Is this outcome in scope?"      # not pmid:2, which the plan settled
    rec.build(root)
    status = pd.read_csv(root / "data" / "extraction" / "paper_status.csv", dtype=str, keep_default_na=False)
    assert set(listed["paper"]) == set(status.loc[status["decided_by"].map(eo.is_provisional), "paper"])              # the output agrees with the listing


# ---- committed files ----------------------------------------------------------------------------------------------------

def test_the_committed_zero_row_table_names_the_two_papers_and_each_evidence_line_is_about_its_paper():
    table = zr.read_table(ZERO_FILE)
    assert sorted(table["paper"]) == ["pmid:33090952", "pmid:35050157"]
    assert dict(zip(table["paper"], table["evidence"])) == {"pmid:33090952": "adj_abs_22_log.csv:pmid:33090952/rule_verdict",
                                                           "pmid:35050157": "adj_full_10_log.csv:pmid:35050157 | tricyclazole | other_solid_cancer/agreed:row"}


def test_the_committed_provisional_table_names_the_two_author_judgement_calls_and_leaves_the_six_alone():
    table = eo.read_table(PROVISIONAL_FILE, rec.EXCLUSION_CODES, provisional=True)
    # DEV-29 (20 Dec 2026): the author answered D001 (keep pmid:20565773 excluded), so that row moved to the final table; pmid:25647813 (retracted) is the one provisional row left
    assert sorted(table["paper"]) == ["pmid:25647813"] and set(table["reason"]) == {"out_of_scope_outcome"}
    final = eo.read_table(FINAL_FILE, rec.EXCLUSION_CODES)
    assert len(final) == 7 and "pmid:20565773" in set(final["paper"]) and not set(final["paper"]) & set(table["paper"]) and list(final.columns) == eo.TABLE_COLUMNS
    assert sorted(eo.provisional_rows(rec.EXCLUSION_CODES, ROOT)["paper"]) == sorted(table["paper"])


def test_deviation_22_names_both_tables_all_four_papers_and_says_what_is_provisional():
    rows = [line for line in DOC.splitlines() if line.startswith("| DEV-22 |")]
    assert len(rows) == 1
    for paper in ("pmid:33090952", "pmid:35050157", "pmid:25647813", "pmid:20565773"):
        assert paper in rows[0]
    assert "zero_row_includes.csv" in rows[0] and "eligibility_overrides_provisional.csv" in rows[0] and "PROVISIONAL" in rows[0] and "author" in rows[0]
    assert "merge_reread" not in DOC


# ---- the real data -------------------------------------------------------------------------------------------------------

@needs_raw
def test_the_zero_row_evidence_is_a_line_of_the_real_returned_logs():
    assert zr.evidence_problems(zr.as_lookup(zr.read_table(ZERO_FILE)), RAW) == []


@needs_raw
def test_the_real_rows_are_decided_with_no_problem_127_included_two_of_them_with_no_association_row():
    kwargs, notes = rec.load_inputs(ROOT, with_corrections=False, need_map=False)
    tables = rec.build_tables(**kwargs)
    assert tables.counts["included_papers"] == 127 and int((notes["routes"]["eligibility"] == "include").sum()) == 127
    assert tables.counts["zero_row_included_papers"] == 2 and tables.counts["eligibility_overrides_applied"] == 7
    status = tables.status.set_index("paper")
    assert status.at["pmid:20565773", "decided_by"] == eo.DECIDED_BY and status.at["pmid:20565773", "status"] == "excluded"       # provisional until DEV-29 (author's D001)
    # pmid:25647813 is flagged RETRACTED by the retraction check, which comes after the override: the paper leaves the study as `retracted` whatever the author says
    assert status.at["pmid:25647813", "status"] == "retracted" and status.at["pmid:25647813", "decided_by"] == "retraction check"
    assert tables.counts["provisional_overrides_applied"] == 0
    assert set(status.loc[["pmid:33090952", "pmid:35050157"], "status"]) == {"included"}
    assert not set(tables.assoc_rows["paper"]) & {"pmid:33090952", "pmid:35050157"}
