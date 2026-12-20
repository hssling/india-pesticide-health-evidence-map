"""Task 23 (DEV-20): how `src/09_reconcile.py` reads the adjudicators' log (rules N1-N8), proved on synthetic data, and the committed table that records it.

THREE LAYERS, because `data_raw/` is git-ignored and a test that skips on a clean checkout protects nothing:
  1. UNIT tests on synthetic roots (they run everywhere): for each rule N1-N8 the case it applies to and the cases that must STAY problems.
  2. COMMITTED-FILE tests (a clean checkout runs them): outputs/log_normalisation.csv against its columns, its size and DEV-20's own figures.
  3. RAW-DATA tests (they SKIP on a clean checkout, with the reason): the table is what the real log reads as, and nothing else in the log is a problem.
No test writes under the repository root: every build runs in a `tmp_path` root.
"""
import importlib
import re
from pathlib import Path

import pandas as pd
import pytest

from pem.evidence import EXTRACT_COLUMNS
from test_reconcile_runner import (ROUTED, assoc_row, build_failure, dispute, frame, log_row, make_root, paper_row, pmap)

rec = importlib.import_module("09_reconcile")

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")
TABLE_FILE = ROOT / "outputs" / "log_normalisation.csv"
RAW = ROOT / "data_raw" / "extraction" / "adjudication" / "returned"
needs_raw = pytest.mark.skipif(not RAW.is_dir(), reason="needs the returned adjudication files under data_raw/ (git-ignored): skipped on a clean checkout, "
                                                       "where the committed-file tests hold the same figures")


def table_of(root):
    return pd.read_csv(root / "outputs" / "log_normalisation.csv", dtype=str, keep_default_na=False)


def one_paper(tmp_path, field="state", row_value="", decision="", p1="Kerala", p2="", log_field=None, key="pmid:1", paper_values=None, extra_log=(), **kwargs):
    """A disputed, adjudicated paper pmid:1 whose paper row holds `row_value` in `field`, a dispute on `field` and a log line with `decision`."""
    paper = paper_row("pmid:1", **{field: row_value}, **(paper_values or {}))
    log = [log_row(key, log_field or field, decision)] + list(extra_log)
    return make_root(tmp_path, adjudicated=[paper, assoc_row("pmid:1")], disagreements=[dispute("pmid:1", field, p1=p1, p2=p2)], log=log, **kwargs)


# ---- N1: a blank decision is `none` where the row is blank ------------------------------------------------------------

def test_n1_a_blank_decision_is_none_where_the_analysed_row_is_blank(tmp_path):
    root = one_paper(tmp_path, row_value="", decision="")
    rec.build(root)
    assert table_of(root).values.tolist() == [["N1", "pmid:1", "state", "(blank)", "none"]]


def test_n1_an_agreed_change_to_a_blank_field_is_read_the_same_way(tmp_path):
    root = make_root(tmp_path, adjudicated=[paper_row("pmid:1", state=""), assoc_row("pmid:1")], disagreements=[dispute("pmid:1", "period", p1="2008", p2="2009")],
                     log=[log_row("pmid:1", "period", "2008"), log_row("pmid:1", "agreed:state", "")])
    rec.build(root)
    assert table_of(root)[["rule", "field"]].values.tolist() == [["N1", "agreed:state"]]


def test_n1_stays_a_problem_where_the_row_holds_a_value(tmp_path):
    text = build_failure(one_paper(tmp_path, row_value="Kerala", decision=""))
    assert "'pmid:1' / 'state' has no decision" in text


def test_n1_stays_a_problem_for_a_remark_and_where_no_row_can_be_found(tmp_path):
    note = make_root(tmp_path / "n", adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1")], disagreements=[dispute("pmid:1", "state", p1="a", p2="b")],
                     log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:1 | DDT | haem_cancer", "row", "")])
    assert "'row' has no decision" in build_failure(note)
    # an association column of a paper with two association rows and the paper alone as the key names no row
    two = make_root(tmp_path / "t", adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1"), assoc_row("pmid:1", "endosulfan")],
                    disagreements=[dispute("pmid:1", "state", p1="a", p2="b")],
                    log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:1", "agreed:notes", ""), log_row("pmid:1", "agreed:estimate", "")])
    text = build_failure(two)
    assert "'agreed:estimate' has no decision" in text


# ---- N2: `(empty)` is `none` -------------------------------------------------------------------------------------------

def test_n2_the_word_empty_in_brackets_is_none_where_the_row_is_blank(tmp_path):
    root = one_paper(tmp_path, row_value="", decision="(empty)")
    rec.build(root)
    assert table_of(root).values.tolist() == [["N2", "pmid:1", "state", "(empty)", "none"]]


def test_n2_stays_a_problem_where_the_row_holds_a_value(tmp_path):
    text = build_failure(one_paper(tmp_path, row_value="Kerala", decision="(empty)"))
    assert "the log decides '(empty)' but the row to be analysed says 'Kerala'" in text


# ---- N3: a bare exclude or an `include (...)` on a routed paper takes its code from the row ----------------------------

def routed_root(tmp_path, decision, row):
    return make_root(tmp_path, agreed=[paper_row("pmid:1", **ROUTED), assoc_row("pmid:1")], adjudicated=[row, assoc_row("pmid:1")], log=[log_row("pmid:1", "eligibility", decision)])


def test_n3_a_bare_exclude_takes_its_code_from_the_row_and_an_include_with_a_remark_is_an_include(tmp_path):
    out = routed_root(tmp_path / "x", "exclude", paper_row("pmid:1", **ROUTED, eligibility="exclude", reason="acute_poisoning"))
    rec.build(out)
    assert table_of(out).values.tolist() == [["N3", "pmid:1", "eligibility", "exclude", "exclude acute_poisoning (code_from_row)"]]
    inc = routed_root(tmp_path / "i", "include (india empty)", paper_row("pmid:1", **ROUTED))
    rec.build(inc)
    assert table_of(inc).values.tolist() == [["N3", "pmid:1", "eligibility", "include (india empty)", "include (code_from_row)"]]


def test_n3_a_verb_that_disagrees_with_the_row_stays_a_problem(tmp_path):
    wrong_exclude = routed_root(tmp_path / "a", "exclude", paper_row("pmid:1", **ROUTED))
    assert "the log decision 'exclude' is not `include` or `exclude`" in build_failure(wrong_exclude)
    wrong_include = routed_root(tmp_path / "b", "include (india empty)", paper_row("pmid:1", **ROUTED, eligibility="exclude", reason="acute_poisoning"))
    assert "the log decision 'include (india empty)' is not `include` or `exclude`" in build_failure(wrong_include)


def test_n3_does_not_invent_a_code_the_row_does_not_have_and_leaves_other_malformed_decisions_alone(tmp_path):
    no_code = routed_root(tmp_path / "a", "exclude", paper_row("pmid:1", **ROUTED, eligibility="exclude", reason=""))
    assert "is not `include` or `exclude`" in build_failure(no_code)
    for name, decision in (("because", "exclude acute_poisoning because it is acute"), ("keep", "keep"), ("inccode", "include acute_poisoning")):
        row = paper_row("pmid:1", **ROUTED, eligibility="exclude", reason="acute_poisoning") if decision.startswith("exclude") else paper_row("pmid:1", **ROUTED)
        assert "is not `include` or `exclude`" in build_failure(routed_root(tmp_path / name, decision, row)), decision


# ---- N4: a call on a field nobody disputed ------------------------------------------------------------------------------

def test_n4_a_call_on_an_undisputed_field_is_kept_and_compared_with_the_row(tmp_path):
    root = one_paper(tmp_path / "a", row_value="Kerala", decision="Kerala", p1="Kerala", p2="Goa", log_field="state",
                     extra_log=[log_row("pmid:1", "period", "2008")])
    rec.build(root)
    kept = pd.read_csv(root / "data" / "extraction" / "adjudication_log.csv", dtype=str, keep_default_na=False)
    assert dict(zip(kept["field"], kept["kind"])) == {"state": "disagreement", "period": "extra"}
    assert list(kept.columns) == ["key", "field", "pass1", "pass2", "decision", "reason", "kind"]        # the internal columns are not published
    assert table_of(root).values.tolist() == [["N4", "pmid:1", "period", "2008", "extra: compared with the row"]]


def test_n4_a_call_that_differs_from_the_row_is_still_a_problem(tmp_path):
    root = one_paper(tmp_path, row_value="Kerala", decision="Kerala", p1="Kerala", p2="Goa", extra_log=[log_row("pmid:1", "period", "1999")])
    assert "the log decides '1999' but the row to be analysed says '2008'" in build_failure(root)
    assoc = make_root(tmp_path / "b", adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1", estimate="2.1")], disagreements=[dispute("pmid:1", "state", p1="a", p2="b")],
                      log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:1 | DDT | haem_cancer", "estimate", "9.9")])
    assert "the log decides '9.9' but the row to be analysed says '2.1'" in build_failure(assoc)


def test_n4_the_adjudicators_remarks_on_a_row_are_notes_and_are_compared_with_nothing(tmp_path):
    notes = [log_row("pmid:1 | DDT | haem_cancer", "row", "present, reworked"), log_row("pmid:1", "rows", "all rows accepted"),
             log_row("pmid:1 | DDT | haem_cancer", "agreed:row", "removed: no result printed"),
             log_row("pmid:1 | DDT | haem_cancer", "row added (pass 1 wrote it as neuropathy)", "adult_function row")]
    root = one_paper(tmp_path, row_value="Kerala", decision="Kerala", p1="Kerala", p2="Goa", extra_log=notes)
    rec.build(root)
    kept = pd.read_csv(root / "data" / "extraction" / "adjudication_log.csv", dtype=str, keep_default_na=False)
    assert sorted(kept.loc[kept["kind"] == "note", "field"]) == sorted(["row", "rows", "agreed:row", "row added (pass 1 wrote it as neuropathy)"])
    assert set(table_of(root)["treated_as"]) == {"note: compared with nothing"}


def test_n4_a_free_text_decision_is_a_remark_never_compared_and_never_copied_into_the_table(tmp_path):
    secret = "A SENTENCE QUOTED FROM A PAPER THAT MUST NOT BE COMMITTED"
    root = one_paper(tmp_path, row_value="Kerala", decision="Kerala", p1="Kerala", p2="Goa", extra_log=[log_row("pmid:1", "exposure", secret),
                                                                                                         log_row("pmid:1 | DDT | haem_cancer", "agreed:notes", secret)])
    rec.build(root)
    text = (root / "outputs" / "log_normalisation.csv").read_text(encoding="utf-8")
    assert "SENTENCE" not in text and f"<text, {len(secret)} characters>" in text


def test_n4_a_paper_alone_names_a_row_only_where_the_paper_has_exactly_one_association_row(tmp_path):
    one = make_root(tmp_path / "1", adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1")], disagreements=[dispute("pmid:1", "state", p1="a", p2="b")],
                    log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:1", "direction", "positive")])
    rec.build(one)
    assert table_of(one).values.tolist() == [["N4", "pmid:1", "direction", "positive", "resolved to the one association row of the paper; extra: compared with the row"]]
    wrong = make_root(tmp_path / "w", adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1")], disagreements=[dispute("pmid:1", "state", p1="a", p2="b")],
                      log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:1", "direction", "inverse")])
    assert "the log decides 'inverse' but the row to be analysed says 'positive'" in build_failure(wrong)
    unnamed = make_root(tmp_path / "u", adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1")], disagreements=[dispute("pmid:1", "state", p1="a", p2="b")],
                        log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:1", "agreed:estimate", "2.1")])
    assert "agreed:estimate" in build_failure(unnamed) and "key must be" in build_failure(unnamed)        # an `agreed:` line must name its row; only `notes` may name the paper
    two = make_root(tmp_path / "2", adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1"), assoc_row("pmid:1", "endosulfan")],
                    disagreements=[dispute("pmid:1", "state", p1="a", p2="b")], log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:1", "direction", "inverse")])
    assert "'pmid:1' / 'direction'" in build_failure(two)                                         # two rows: the line names none, so it is a problem again (S2)


def test_n4_a_dispute_logged_under_the_paper_alone_is_logged_where_the_paper_has_one_association_row(tmp_path):
    key = "pmid:1 | DDT | haem_cancer"
    disputes = [dispute("pmid:1", "state", p1="a", p2="b"), dispute("pmid:1", "direction", "DDT", "haem_cancer", "association", "positive", "null")]
    root = make_root(tmp_path, adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1")], disagreements=disputes,
                     log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:1", "direction", "positive")])
    rec.build(root)
    assert key.split(" | ")[0] == "pmid:1"
    gone = make_root(tmp_path / "g", adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1"), assoc_row("pmid:1", "endosulfan")], disagreements=disputes,
                     log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:1", "direction", "positive")])
    assert "1 disagreements have no row in adjudication.csv" in build_failure(gone)               # two rows: the line cannot say which row it settles


def test_n4_does_not_let_through_a_field_that_is_not_a_column_nor_a_paper_nobody_adjudicated_nor_an_eligibility_nobody_routed(tmp_path):
    base = dict(row_value="Kerala", decision="Kerala", p1="Kerala", p2="Goa")
    assert "'mood'" in build_failure(one_paper(tmp_path / "a", **base, extra_log=[log_row("pmid:1", "mood", "x")]))
    assert "'row'" in build_failure(one_paper(tmp_path / "b", **base, extra_log=[log_row("pmid:9", "row", "present")]))        # a paper that is not in the rows
    nobody = make_root(tmp_path / "c", agreed=[paper_row("pmid:2"), assoc_row("pmid:2")], adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1")],
                       disagreements=[dispute("pmid:1", "state", p1="a", p2="b")], log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:2", "eligibility", "include")])
    assert "routed paper's eligibility" in build_failure(nobody)


def with_extra_line(tmp_path, line, extra_assoc=(), exceptions=None, extra_rows=()):
    """pmid:1 with one DDT row, a dispute on `state` and its line, and `line` as the extra log line under test."""
    root = make_root(tmp_path, adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1"), *extra_assoc], disagreements=[dispute("pmid:1", "state", p1="a", p2="b")],
                     log=[log_row("pmid:1", "state", "Kerala"), line])
    if exceptions is not None:
        from test_reconcile_runner import write_csv
        write_csv(root / "data" / "extraction" / "log_exceptions.csv", exceptions, rec.EXCEPTION_COLUMNS)
    return root


def test_n4_a_line_on_a_compared_column_whose_row_cannot_be_found_is_a_problem(tmp_path):
    # S1: a row that does not exist; S1b: the same on another column and group
    assert "'pmid:1 | Ghost | haem_cancer' / 'estimate'" in build_failure(with_extra_line(tmp_path / "1", log_row("pmid:1 | Ghost | haem_cancer", "estimate", "9.9")))
    assert "'pmid:1 | DDT | parkinson' / 'direction'" in build_failure(with_extra_line(tmp_path / "1b", log_row("pmid:1 | DDT | parkinson", "direction", "inverse")))
    # S3: a rename to a name no row has
    assert "'pesticide_as_named'" in build_failure(with_extra_line(tmp_path / "3", log_row("pmid:1 | DDT | haem_cancer", "pesticide_as_named", "Ghost compound")))


def test_n4_a_pesticide_name_line_is_looked_up_under_the_decided_name(tmp_path):
    root = with_extra_line(tmp_path, log_row("pmid:1 | OP pesticides | haem_cancer", "pesticide_as_named", "DDT"))
    rec.build(root)
    assert table_of(root).values.tolist() == [["N4", "pmid:1 | OP pesticides | haem_cancer", "pesticide_as_named", "<text, 3 characters>",
                                               "row looked up under the decided name; extra: compared with the row"]]


def test_n4_a_free_text_line_on_a_row_that_cannot_be_found_stays_a_note(tmp_path):
    root = with_extra_line(tmp_path, log_row("pmid:1 | Ghost | haem_cancer", "notes", "a summary"))
    rec.build(root)
    assert table_of(root)["treated_as"].tolist() == ["note: compared with nothing"]


# ---- the exceptions table ----------------------------------------------------------------------------------------------------

GHOST = log_row("pmid:1 | Ghost | haem_cancer", "estimate", "9.9")
EXC = {"key": "pmid:1 | Ghost | haem_cancer", "field": "estimate", "reason": "names a pair of rows that are both present; a naming remark, not a value"}


def test_a_listed_exception_admits_exactly_its_line_as_an_uncompared_note(tmp_path):
    root = with_extra_line(tmp_path, GHOST, exceptions=[EXC])
    rec.build(root)
    assert table_of(root).values.tolist() == [["N4", "pmid:1 | Ghost | haem_cancer", "estimate", "9.9", "note: listed in log_exceptions.csv, compared with nothing"]]
    other = with_extra_line(tmp_path / "o", log_row("pmid:1 | Ghost | haem_cancer", "direction", "inverse"), exceptions=[EXC])     # same key, another field
    text = build_failure(other)
    assert "'direction'" in text and "matches no line" in text


def test_an_exception_that_matches_no_line_or_admits_a_line_that_is_no_problem_is_itself_a_problem(tmp_path):
    stale = with_extra_line(tmp_path / "s", log_row("pmid:1", "period", "2008"), exceptions=[EXC])
    assert "'pmid:1 | Ghost | haem_cancer' / 'estimate' matches no line of the adjudication log" in build_failure(stale)
    needless = with_extra_line(tmp_path / "n", log_row("pmid:1 | DDT | haem_cancer", "estimate", "2.1"),
                               exceptions=[{**EXC, "key": "pmid:1 | DDT | haem_cancer"}])
    assert "admits no line: the line is not a problem without it" in build_failure(needless)


def test_the_exceptions_table_is_read_strictly(tmp_path):
    from test_reconcile_runner import write_csv
    path = tmp_path / "e.csv"
    write_csv(path, [EXC, EXC], rec.EXCEPTION_COLUMNS)
    with pytest.raises(ValueError, match="listed twice"):
        rec.read_log_exceptions(path)
    write_csv(path, [{**EXC, "reason": ""}], rec.EXCEPTION_COLUMNS)
    with pytest.raises(ValueError, match="blank key, field or reason"):
        rec.read_log_exceptions(path)
    write_csv(path, [{"key": "k", "field": "f"}], ["key", "field"])
    with pytest.raises(ValueError, match="header"):
        rec.read_log_exceptions(path)
    write_csv(path, [EXC], rec.EXCEPTION_COLUMNS)
    assert rec.read_log_exceptions(path) == {(EXC["key"], EXC["field"]): EXC["reason"]}


# ---- N5: agreed:outcome_group moves the row ------------------------------------------------------------------------------

def test_n5_an_outcome_group_change_looks_the_row_up_under_the_new_group(tmp_path):
    root = make_root(tmp_path, adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1", "DDT", group="parkinson", outcome_text="PD")],
                     disagreements=[dispute("pmid:1", "state", p1="a", p2="b")],
                     log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:1 | DDT | neuropathy", "agreed:outcome_group", "parkinson")])
    rec.build(root)
    assert table_of(root).values.tolist() == [["N5", "pmid:1 | DDT | neuropathy", "agreed:outcome_group", "parkinson", "row looked up with the outcome group replaced by the decision"]]


def test_n5_not_finding_the_row_under_the_new_group_is_still_a_problem(tmp_path):
    root = make_root(tmp_path, adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1", "DDT", group="parkinson", outcome_text="PD")],
                     disagreements=[dispute("pmid:1", "state", p1="a", p2="b")],
                     log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:1 | DDT | neuropathy", "agreed:outcome_group", "dementia_cognitive")])
    assert "the rows to be analysed have no such row" in build_failure(root)


# ---- N6: a re-read paper's first-reading disputes are settled by the re-read rows ------------------------------------------
# (the unit test is test_eligibility_overrides.test_a_superseded_papers_disputes_need_no_line_once_the_reread_rows_settle_them_but_another_papers_do, which has the
#  re-read world; the function level is here)

def test_n6_a_disagreement_of_a_superseded_paper_with_no_line_is_settled_and_recorded_and_any_other_is_not():
    dis = pd.DataFrame([{"key": "pmid:1", "field": "state", "paper": "pmid:1"}, {"key": "pmid:2", "field": "state", "paper": "pmid:2"}])
    log = pd.DataFrame(columns=["key", "field", "pass1", "pass2", "decision", "reason"])
    kept, problems, norm = rec.clean_log(log, dis, set(), rows=frame([paper_row("pmid:1"), paper_row("pmid:2")]), superseded={"pmid:1"})
    assert norm[["rule", "key", "field"]].values.tolist() == [["N6", "pmid:1", "state"]]
    assert len(problems) == 1 and "1 disagreements have no row" in problems[0] and "pmid:2" in problems[0]
    _, problems, norm = rec.clean_log(log, dis, set(), rows=frame([paper_row("pmid:1"), paper_row("pmid:2")]), superseded=set())
    assert len(norm) == 0 and "2 disagreements have no row" in problems[0]


# ---- N7: `routed=no` is about the rule, not about whether the paper was disputed ---------------------------------------------

UNRUN = {"pass1_error": "ValueError: x", "pass2_error": "ValueError: x", "eligibility1": "exclude", "reason1": "not_india", "eligibility2": "exclude", "reason2": "not_india"}


def test_n7_a_paper_the_rule_did_not_route_may_still_be_disputed_on_a_field(tmp_path):
    paper = paper_row("pmid:1", design_group="", eligibility="exclude", reason="not_india")
    root = make_root(tmp_path, adjudicated=[paper, assoc_row("pmid:1")], disagreements=[dispute("pmid:1", "state", p1="a", p2="b")],
                     log=[log_row("pmid:1", "state", "Kerala")], unrunnable=[{"paper": "pmid:1", **UNRUN, "routed": "no"}])
    rec.build(root)
    status = pd.read_csv(root / "data" / "extraction" / "paper_status.csv", dtype=str, keep_default_na=False).set_index("paper")
    assert status.loc["pmid:1", "rule_unrunnable"] == "yes"


def test_n7_a_paper_the_rule_routed_must_be_in_the_disagreements(tmp_path):
    root = make_root(tmp_path, agreed=[paper_row("pmid:1", design_group="", eligibility="exclude", reason="not_india")],
                     unrunnable=[{"paper": "pmid:1", **UNRUN, "routed": "yes"}])
    text = build_failure(root)
    assert "pmid:1" in text and "routed=yes" in text and "agreed" in text


# ---- N8: a conference abstract is abstract-only whatever retrieval labelled it ----------------------------------------------

def test_n8_a_conference_abstract_is_not_assessable_even_where_the_text_was_labelled_full():
    rows = [paper_row("P1", report_type="conference_abstract", rob_confounding="", rob_exposure="", rob_outcome=""), assoc_row("P1")]
    tables = rec.build_tables(frame(rows), pmap("Pop P1"))
    assert tables.records["rob_tier"].tolist() == ["not_assessable"]
    assert tables.records["fulltext_status"].tolist() == ["full"]                                # what retrieval said is not rewritten
    assert tables.counts["conference_abstract_records_not_assessable"] == 1


def test_n8_a_conference_abstract_with_ratings_is_not_assessable_too_and_a_full_paper_is_still_rated_or_refused():
    rated = rec.build_tables(frame([paper_row("P1", report_type="conference_abstract"), assoc_row("P1")]), pmap("Pop P1"))
    assert rated.records["rob_tier"].tolist() == ["not_assessable"]
    short = rec.build_tables(frame([paper_row("P1", report_type="short_report"), assoc_row("P1")]), pmap("Pop P1"))
    assert short.records["rob_tier"].tolist() == ["1"] and short.counts["conference_abstract_records_not_assessable"] == 0
    with pytest.raises(ValueError, match="risk of bias cannot be rated"):
        rec.build_tables(frame([paper_row("P1", rob_confounding="", rob_exposure="", rob_outcome=""), assoc_row("P1")]), pmap("Pop P1"))
    both = rec.build_tables(frame([paper_row("P1", status="abstract_only", report_type="conference_abstract"), assoc_row("P1")]), pmap("Pop P1"))
    assert both.counts["conference_abstract_records_not_assessable"] == 0                         # already abstract-only: the rule changed nothing


def test_n8_a_biomarker_record_of_a_conference_abstract_stays_a_checklist_record():
    rows = [paper_row("P1", report_type="conference_abstract"), assoc_row("P1"), assoc_row("P1", "DDT", "genotoxicity", outcome_text="micronuclei")]
    tables = rec.build_tables(frame(rows), pmap("Pop P1")).records.set_index("outcome_group")
    assert tables.loc["genotoxicity", "rob_tier"] == "checklist" and tables.loc["haem_cancer", "rob_tier"] == "not_assessable"


# ---- the committed table ----------------------------------------------------------------------------------------------------

def test_the_committed_table_has_its_columns_holds_no_prose_and_matches_the_figures_deviations_dev_20_states():
    assert TABLE_FILE.exists(), "outputs/log_normalisation.csv is committed"
    table = pd.read_csv(TABLE_FILE, dtype=str, keep_default_na=False)
    assert list(table.columns) == ["rule", "key", "field", "decision_as_written", "treated_as"]
    assert set(table["rule"]) <= {"N1", "N2", "N3", "N4", "N5", "N6"}
    assert max(len(v) for v in table["decision_as_written"]) <= rec.SHORT_VALUE + 25 and max(len(v) for v in table["treated_as"]) <= 120
    assert not table.duplicated(["rule", "key", "field"]).any()
    exceptions = pd.read_csv(ROOT / "data" / "extraction" / "log_exceptions.csv", dtype=str, keep_default_na=False)
    assert list(exceptions.columns) == ["key", "field", "reason"] and len(exceptions) == 1
    assert (table["treated_as"] == "note: listed in log_exceptions.csv, compared with nothing").sum() == len(exceptions)
    entry = [line for line in DOC.splitlines() if line.startswith("| DEV-20 |")]
    assert "**the one exception, 1 line**" in entry[0]
    assert len(entry) == 1 and "merge_reread" not in entry[0]
    # DEV-20 counted the lines it read on 19 December. The targeted round (DEV-21, Task 25) adds the lines of its two re-read papers (pmid:23543683, pmid:29450776: 12 N4 and
    # 1 N6, listed in DEV-21's completion), which DEV-20's figures do not include: they are checked on the lines of every other paper.
    LEFT = ("pmid:23543683", "pmid:29450776")          # the two papers of DEV-21's targeted round: it is DEV-20's figures that predate them, not a 129-based figure
    older = table[~table["key"].map(lambda key: key.split("|")[0].strip()).isin(LEFT)]
    assert table.drop(older.index)["rule"].value_counts().to_dict() == {"N4": 12, "N6": 1}
    counts = older["rule"].value_counts()
    for rule in ("N1", "N2", "N3", "N4", "N5", "N6"):
        found = re.findall(rf"\*\*{rule}\*\* \((\d+) lines?\)", entry[0])
        assert found == [str(counts[rule])], (rule, found, counts[rule])


# ---- the real data ------------------------------------------------------------------------------------------------------------

@needs_raw
def test_on_the_real_log_load_inputs_reads_everything_and_the_table_is_what_the_log_reads_as():
    """Since the targeted round (DEV-21) pmid:38449835 is adjudicated, so `load_inputs` reads the whole real log with no problem (Task 22 and 23 left it the one refusal)."""
    kwargs, notes = rec.load_inputs(ROOT, with_corrections=False, need_map=False)
    committed = pd.read_csv(TABLE_FILE, dtype=str, keep_default_na=False)
    assert notes["normalisation"].astype(str).values.tolist() == committed.values.tolist()
    assert set(notes["log"]["kind"]) <= set(rec.LOG_KINDS) and (notes["log"]["treated"].str.strip() != "").all()
