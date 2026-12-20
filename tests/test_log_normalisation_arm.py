"""Task 28 (DEV-24): three readings of the adjudicators' log that the backward arm needed and the registered round did not (rules N9, N10 and the extension of N3), proved on
synthetic roots in the registered round's layout. The registered round's own log reads exactly as before: outputs/log_normalisation.csv is byte for byte what Task 23 wrote
(tests/test_log_normalisation.py), and `tests/test_reconcile_backward.py` runs the same code on the arm's layout.

  N9   the adjudicator's remarks on a row, in the field names the arm's log uses (`row_kept`, `row_dropped`, `row_renamed`, `row_added`, `association_row`), are notes: compared with nothing.
  N10  an association column named on a PAPER ALONE, where the paper has several association rows and exactly one of them has a disagreement on that column, is that row.
  N3   a bare `exclude` on `agreed:eligibility` (the adjudicator confirming the readers' agreed exclusion) takes its code from the row, as on `eligibility`.
"""
import importlib

import pandas as pd
import pytest

from test_log_normalisation import table_of
from test_reconcile_runner import (ROUTED, assoc_row, build_failure, dispute, log_row, make_root, paper_row)

rec = importlib.import_module("09_reconcile")


def sole_failure(root):
    """The failure of a build with rule N10 on (the arm's reading)."""
    with pytest.raises(ValueError) as err:
        rec.build(root, sole_row=True)
    return str(err.value)


def test_n9_a_remark_on_a_row_in_the_arms_field_names_is_a_note_and_is_compared_with_nothing(tmp_path):
    root = make_root(tmp_path, adjudicated=[paper_row("pmid:1", state="Kerala"), assoc_row("pmid:1")], disagreements=[dispute("pmid:1", "state", p1="a", p2="b")],
                     log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:1 | DDT | haem_cancer", "row_kept", "present"), log_row("pmid:1 | DDT | haem_cancer", "row_dropped", "none"),
                          log_row("pmid:1 | DDT | haem_cancer", "row_renamed", "neuropathy"), log_row("pmid:1", "association_row", "DDT | haem_cancer")])
    rec.build(root)
    table = table_of(root)
    assert sorted(table.loc[table["rule"] == "N9", "field"]) == ["association_row", "row_dropped", "row_kept", "row_renamed"]
    assert set(table.loc[table["rule"] == "N9", "treated_as"]) == {"note: compared with nothing"}


def test_n9_a_remark_on_a_paper_that_is_not_in_the_study_is_still_a_problem_and_so_is_an_unknown_field(tmp_path):
    other = make_root(tmp_path / "a", adjudicated=[paper_row("pmid:1", state="Kerala"), assoc_row("pmid:1")], disagreements=[dispute("pmid:1", "state", p1="a", p2="b")],
                      log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:9 | DDT | haem_cancer", "row_kept", "present")])
    assert "pmid:9" in build_failure(other)
    unknown = make_root(tmp_path / "b", adjudicated=[paper_row("pmid:1", state="Kerala"), assoc_row("pmid:1")], disagreements=[dispute("pmid:1", "state", p1="a", p2="b")],
                        log=[log_row("pmid:1", "state", "Kerala"), log_row("pmid:1 | DDT | haem_cancer", "row_deleted", "present")])
    assert "row_deleted" in build_failure(unknown)


def two_rows(tmp_path, log, disagreements=None):
    rows = [paper_row("pmid:1"), assoc_row("pmid:1", "DDT", effect_measure="none", estimate="", ci_low="", ci_high="", direction="not_reported", direction_rule="not_applicable"),
            assoc_row("pmid:1", "endosulfan", "parkinson", effect_measure="OR")]
    if disagreements is None:
        disagreements = [dispute("pmid:1", "effect_measure", "DDT", "haem_cancer", "association", "mean_difference", "none")]
    return make_root(tmp_path, adjudicated=rows, disagreements=disagreements, log=log)


def test_n10_a_paper_alone_names_the_one_row_that_has_a_disagreement_on_that_column(tmp_path):
    root = two_rows(tmp_path, [log_row("pmid:1", "effect_measure", "none")])
    rec.build(root, sole_row=True)
    table = table_of(root)
    assert table[["rule", "key", "field", "treated_as"]].values.tolist() == [["N10", "pmid:1", "effect_measure", "resolved to the one row of the paper that has a disagreement on it"]]


def test_n10_stays_a_problem_where_the_paper_alone_does_not_name_exactly_one_disagreement(tmp_path):
    none_disputed = two_rows(tmp_path / "a", [log_row("pmid:1", "effect_measure", "none")], disagreements=[dispute("pmid:1", "state", p1="a", p2="b")])
    assert "'pmid:1' / 'effect_measure'" in sole_failure(none_disputed)
    both = [dispute("pmid:1", "effect_measure", "DDT", "haem_cancer", "association", "mean_difference", "none"),
            dispute("pmid:1", "effect_measure", "endosulfan", "parkinson", "association", "OR", "RR")]
    assert "'pmid:1' / 'effect_measure'" in sole_failure(two_rows(tmp_path / "b", [log_row("pmid:1", "effect_measure", "none")], disagreements=both))


def test_n10_does_not_make_a_wrong_decision_right(tmp_path):
    root = two_rows(tmp_path, [log_row("pmid:1", "effect_measure", "RR")])
    assert "the log decides 'RR' but the row to be analysed says 'none'" in sole_failure(root)


def agreed_exclusion(tmp_path, decision, row):
    return make_root(tmp_path, agreed=[paper_row("pmid:1", eligibility="exclude", reason="review", **ROUTED)], adjudicated=[row], log=[log_row("pmid:1", "agreed:eligibility", decision)])


def test_n3_a_bare_exclude_on_an_agreed_change_takes_its_code_from_the_row_and_a_wrong_verb_stays_a_problem(tmp_path):
    root = agreed_exclusion(tmp_path / "a", "exclude", paper_row("pmid:1", eligibility="exclude", reason="review", **ROUTED))
    rec.build(root, sole_row=True)
    assert table_of(root)[["rule", "field", "treated_as"]].values.tolist() == [["N3", "agreed:eligibility", "exclude review (code_from_row)"]]
    wrong = agreed_exclusion(tmp_path / "b", "exclude", paper_row("pmid:1", **ROUTED))
    assert "is not `include` or `exclude`" in sole_failure(wrong)


def test_n10_is_off_in_the_registered_reading_where_a_paper_alone_over_several_rows_stays_a_problem(tmp_path):
    root = two_rows(tmp_path, [log_row("pmid:1", "effect_measure", "none")])
    assert "'pmid:1' / 'effect_measure'" in build_failure(root)
