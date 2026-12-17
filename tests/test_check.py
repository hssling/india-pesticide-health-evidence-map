import pandas as pd
import pytest

from pem.check import draw_sample, error_rate, error_rate_by_field, needs_redo, verify_compare

FIELDS = ["estimate", "ci_low", "ci_high", "direction", "effect_measure"]


def _frame(**row):
    base = dict(record_id="R1", estimate=1.8, ci_low=1.2, ci_high=2.6, direction="positive", effect_measure="OR")
    return pd.DataFrame([{**base, **row}])


def test_equal_numbers_at_different_printed_precision_agree_and_different_numbers_do_not():
    assert verify_compare(_frame(estimate=1.8), _frame(estimate=1.80)).empty
    assert verify_compare(_frame(estimate="1.8"), _frame(estimate="1.80")).empty
    out = verify_compare(_frame(estimate=1.8), _frame(estimate=2.1))
    assert out.columns.tolist() == ["record_id", "field", "primary", "verifier"]
    assert out.to_dict("records") == [{"record_id": "R1", "field": "estimate", "primary": "1.8", "verifier": "2.1"}]


def test_a_difference_in_the_last_printed_digit_is_a_disagreement():
    assert len(verify_compare(_frame(estimate=1.83), _frame(estimate=1.8))) == 1


def test_direction_positive_against_null_is_a_disagreement_and_case_is_not():
    out = verify_compare(_frame(direction="positive"), _frame(direction="null"))
    assert out["field"].tolist() == ["direction"]
    assert verify_compare(_frame(direction="Positive "), _frame(direction="positive")).empty


def test_two_blanks_agree_and_a_blank_against_a_value_does_not():
    assert verify_compare(_frame(ci_low=None), _frame(ci_low=float("nan"))).empty
    assert verify_compare(_frame(ci_low=None, effect_measure=""), _frame(ci_low="", effect_measure=None)).empty
    assert verify_compare(_frame(ci_low=None), _frame(ci_low=1.2))["field"].tolist() == ["ci_low"]


def test_a_record_in_only_one_pass_is_reported_not_dropped():
    primary = pd.concat([_frame(), _frame(record_id="R2")], ignore_index=True)
    out = verify_compare(primary, _frame())
    assert out.to_dict("records") == [{"record_id": "R2", "field": "record_id", "primary": "present",
                                       "verifier": "absent"}]


def test_a_missing_column_or_a_duplicated_record_is_refused():
    with pytest.raises(ValueError, match="effect_measure"):
        verify_compare(_frame().drop(columns="effect_measure"), _frame())
    with pytest.raises(ValueError, match="twice"):
        verify_compare(pd.concat([_frame(), _frame()], ignore_index=True), _frame())


def _records(sizes):
    rows = [(f"{layer[:2]}{i:03d}", layer) for layer, n in sizes.items() for i in range(n)]
    return pd.DataFrame(rows, columns=["record_id", "layer"])


def test_draw_sample_is_exactly_n_repeatable_and_order_independent():
    recs = _records({"main": 140, "biomarker": 30})
    a, b = draw_sample(recs), draw_sample(recs)
    assert len(a) == 60 and a.equals(b) and a["record_id"].is_unique
    shuffled = recs.sample(frac=1, random_state=3).reset_index(drop=True)
    assert sorted(draw_sample(shuffled)["record_id"]) == sorted(a["record_id"])
    assert sorted(draw_sample(recs, seed=28)["record_id"]) != sorted(a["record_id"])


def test_draw_sample_holds_at_least_ten_of_a_small_layer_and_is_otherwise_proportional():
    recs = _records({"main": 400, "biomarker": 20})        # proportional would give biomarker 2 or 3
    out = draw_sample(recs)
    assert out["layer"].value_counts().to_dict() == {"main": 50, "biomarker": 10}
    recs = _records({"main": 300, "biomarker": 100})       # proportional: 45 and 15
    assert draw_sample(recs)["layer"].value_counts().to_dict() == {"main": 45, "biomarker": 15}


def test_draw_sample_takes_a_whole_stratum_smaller_than_ten_and_still_returns_n():
    out = draw_sample(_records({"main": 200, "biomarker": 6}))
    assert len(out) == 60 and (out["layer"] == "biomarker").sum() == 6


def test_draw_sample_with_three_strata_sums_to_n_and_respects_the_floor():
    out = draw_sample(_records({"main": 500, "biomarker": 40, "unclassified": 12}))
    counts = out["layer"].value_counts()
    assert len(out) == 60 and counts.min() >= 10 and counts["main"] > counts["biomarker"]


def test_draw_sample_refuses_what_it_cannot_do_instead_of_returning_fewer():
    with pytest.raises(ValueError, match="60"):
        draw_sample(_records({"main": 30, "biomarker": 20}))
    with pytest.raises(ValueError, match="record_id"):
        draw_sample(_records({"main": 100}).rename(columns={"record_id": "id"}))
    with pytest.raises(ValueError, match="unique"):
        draw_sample(pd.concat([_records({"main": 100})] * 2, ignore_index=True))


def test_needs_redo_is_strictly_above_the_threshold():
    assert needs_redo(0.05) is False
    assert needs_redo(0.055) is True
    assert needs_redo(0.0) is False
    assert needs_redo(0.2, threshold=0.25) is False


def _key():
    return pd.DataFrame({"record_id": ["R1", "R2", "R3", "R4"], "estimate": [1.8, 2.0, 0.9, 1.1],
                         "direction": ["positive", "positive", "null", "null"]})


def test_error_rate_counts_disagreeing_cells_over_cells_checked():
    answers = _key().assign(estimate=[1.80, 2.5, 0.9, 1.1], direction=["positive", "positive", "positive", "null"])
    rate, bad = error_rate(_key(), answers)
    assert rate == pytest.approx(2 / 8)
    assert sorted(zip(bad["record_id"], bad["field"])) == [("R2", "estimate"), ("R3", "direction")]
    assert error_rate_by_field(_key(), answers).to_dict() == {"estimate": 0.25, "direction": 0.25}


def test_error_rate_with_no_disagreement_is_zero_and_an_unanswered_record_is_refused():
    rate, bad = error_rate(_key(), _key())
    assert rate == 0.0 and bad.empty
    with pytest.raises(ValueError, match="R4"):
        error_rate(_key(), _key().iloc[:3])
    with pytest.raises(ValueError, match="no fields"):
        error_rate(_key(), _key()[["record_id"]])
