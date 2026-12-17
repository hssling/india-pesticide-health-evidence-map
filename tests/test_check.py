import pandas as pd
import pytest

from pem.check import (AUTHOR_CHECK_FIELDS, AUTHOR_FIELD_COLUMNS, MIN_APPLICABLE, NOT_APPLICABLE, OPTIONAL_FIELDS, author_key,
                       draw_excluded, draw_sample, error_rate, error_rate_by_field, fields_to_redo, needs_redo,
                       verify_compare, write_sample)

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


def test_with_fewer_than_n_records_the_author_checks_all_of_them():
    out = draw_sample(_records({"main": 30, "biomarker": 20}))
    assert len(out) == 50 and out["record_id"].is_unique
    assert len(draw_sample(_records({"main": 60}))) == 60


def test_draw_sample_refuses_a_missing_or_duplicated_id():
    with pytest.raises(ValueError, match="record_id"):
        draw_sample(_records({"main": 100}).rename(columns={"record_id": "id"}))
    with pytest.raises(ValueError, match="unique"):
        draw_sample(pd.concat([_records({"main": 100})] * 2, ignore_index=True))


def test_draw_excluded_is_twenty_seeded_and_takes_all_when_fewer():
    papers = pd.DataFrame({"record_id": [f"P{i:03d}" for i in range(75)], "reason": ["no_comparison"] * 75})
    a, b = draw_excluded(papers), draw_excluded(papers.sample(frac=1, random_state=1))
    assert len(a) == 20 and sorted(a["record_id"]) == sorted(b["record_id"])
    assert len(draw_excluded(papers.head(12))) == 12
    assert sorted(draw_excluded(papers, seed=28)["record_id"]) != sorted(a["record_id"])


def test_the_drawn_ids_are_written_to_the_workbook_at_draw_time(tmp_path):
    inc = draw_sample(_records({"main": 140, "biomarker": 30}))
    exc = draw_excluded(pd.DataFrame({"record_id": [f"X{i:03d}" for i in range(40)], "reason": "review"}))
    path = tmp_path / "check.xlsx"
    write_sample(inc, exc, path)
    sheets = pd.read_excel(path, sheet_name=None)
    assert set(sheets) == {"sample", "draw"}
    assert sorted(sheets["sample"]["record_id"]) == sorted(inc["record_id"].tolist() + exc["record_id"].tolist())
    assert sheets["sample"]["check_set"].value_counts().to_dict() == {"association_record": 60, "full_text_exclusion": 20}
    draw = dict(zip(sheets["draw"]["item"], sheets["draw"]["value"]))
    assert draw["seed"] == 27 and draw["n_association_records_drawn"] == 60 and draw["n_full_text_exclusions_drawn"] == 20


def test_needs_redo_is_strictly_above_the_threshold():
    assert needs_redo(0.05) is False
    assert needs_redo(0.055) is True
    assert needs_redo(0.0) is False
    assert needs_redo(0.2, threshold=0.25) is False


F2 = ["estimate", "direction"]


def _key():
    return pd.DataFrame({"record_id": ["R1", "R2", "R3", "R4"], "estimate": [1.8, 2.0, 0.9, 1.1],
                         "direction": ["positive", "positive", "null", "null"]})


def test_error_rate_counts_disagreeing_cells_over_cells_checked():
    answers = _key().assign(estimate=[1.80, 2.5, 0.9, 1.1], direction=["positive", "positive", "positive", "null"])
    rate, bad = error_rate(_key(), answers, fields=F2, optional=())
    assert rate == pytest.approx(2 / 8)
    assert sorted(zip(bad["record_id"], bad["field"])) == [("R2", "estimate"), ("R3", "direction")]
    table = error_rate_by_field(_key(), answers, fields=F2, optional=())
    assert table["rate"].to_dict() == {"estimate": 0.25, "direction": 0.25}
    assert table["n_checked"].tolist() == [4, 4]


def test_error_rate_with_no_disagreement_is_zero_and_unanswered_or_extra_records_are_refused():
    rate, bad = error_rate(_key(), _key(), fields=F2, optional=())
    assert rate == 0.0 and bad.empty
    with pytest.raises(ValueError, match="R4"):
        error_rate(_key(), _key().iloc[:3], fields=F2, optional=())
    extra = pd.concat([_key(), pd.DataFrame({"record_id": ["R9"], "estimate": [1.0], "direction": ["null"]})])
    with pytest.raises(ValueError, match="R9"):
        error_rate(_key(), extra, fields=F2, optional=())
    with pytest.raises(ValueError, match="direction"):
        error_rate(_key(), _key().drop(columns="direction"), fields=F2, optional=())


def test_the_fixed_author_check_fields_are_named_in_the_ruling_and_optional_ones_are_the_three_that_may_be_empty():
    assert AUTHOR_CHECK_FIELDS == ("molecule", "class", "outcome", "outcome_group", "design", "comparison",
                                   "effect_measure", "effect_estimate", "ci_low", "ci_high", "direction", "rob_tier")
    assert OPTIONAL_FIELDS == ("effect_estimate", "ci_low", "ci_high")


def _full(n):
    row = dict(molecule="ddt", cls_="organochlorine", outcome="breast cancer", outcome_group="breast_cancer",
               design="case_control", comparison="yes", effect_measure="OR", effect_estimate=1.8, ci_low=1.1,
               ci_high=2.9, direction="positive", rob_tier="2")
    frame = pd.DataFrame([{**row, "record_id": f"R{i}"} for i in range(n)]).rename(columns={"cls_": "class"})
    return frame[["record_id", *AUTHOR_CHECK_FIELDS]]


def test_a_blank_in_both_is_an_agreement_only_for_the_optional_fields_and_the_denominators_show_it():
    key = _full(10).assign(ci_low=None, ci_high=None)
    ans = key.copy()
    assert error_rate(key, ans)[0] == 0.0
    ans2 = key.assign(molecule=None)             # the key has a molecule, the answer is blank: a disagreement
    assert error_rate(key, ans2)[1]["field"].unique().tolist() == ["molecule"]
    both_blank = key.assign(molecule=None)       # blank in both for a required field: not an agreement
    rate, bad = error_rate(both_blank, both_blank)
    assert rate == pytest.approx(10 / (10 * 12)) and bad["field"].unique().tolist() == ["molecule"]
    table = error_rate_by_field(key, ans)
    assert table.loc["ci_low", "n_blank_both"] == 10 and table.loc["ci_low", "n_applicable"] == 0
    assert table.loc["direction", "n_applicable"] == 10 and list(table.columns[:3]) == ["n_checked", "n_blank_both", "n_disagree"]


def test_the_redo_is_aimed_at_the_field_over_the_threshold_judged_on_records_where_it_applies():
    key = _full(60).assign(ci_low=[None] * 30 + [1.1] * 30)      # ci_low applies to 30 records
    ans = key.copy()
    ans.loc[30:32, "ci_low"] = 9.9                                  # 3 of 30 applicable = 10%, but 3/60 = 5% over all records
    assert fields_to_redo(key, ans) == ["ci_low"]
    ans = key.copy()
    ans.loc[0:2, "direction"] = "null"                              # 3 of 60 = exactly 5%: no redo
    assert fields_to_redo(key, ans) == []
    ans.loc[3, "direction"] = "null"                                # 4 of 60: over
    assert fields_to_redo(key, ans) == ["direction"]


def test_a_field_that_applies_to_fewer_than_twenty_records_cannot_trigger_a_redo_on_its_own():
    key = _full(60).assign(ci_low=[None] * 41 + [1.1] * 19)      # ci_low applies to 19 records
    ans = key.copy()
    ans.loc[41, "ci_low"] = 9.9                                     # 1 of 19 = 5.3%: reported, but below the floor
    table = error_rate_by_field(key, ans)
    assert table.loc["ci_low", "n_applicable"] == 19 and table.loc["ci_low", "rate_applicable"] > 0.05
    assert fields_to_redo(key, ans) == []
    key20 = _full(60).assign(ci_low=[None] * 40 + [1.1] * 20)
    ans20 = key20.copy()
    ans20.loc[40:41, "ci_low"] = 9.9                                # 2 of 20 = 10%, at the floor
    assert fields_to_redo(key20, ans20) == ["ci_low"]
    assert MIN_APPLICABLE == 20


def test_a_class_only_majority_does_not_dilute_the_molecule_field_and_the_floor_counts_applicable_records():
    molecule_level = _full(20)
    class_only = pd.concat([author_key(_assoc("class", "", "organochlorine")).assign(record_id=f"C{i}") for i in range(40)],
                           ignore_index=True)
    key = pd.concat([class_only, molecule_level], ignore_index=True)
    ans = key.copy()
    ans.loc[40:41, "molecule"] = "endosulfan"                        # 2 of the 20 molecule-level records are wrong
    table = error_rate_by_field(key, ans)
    assert table.loc["molecule", "n_na_both"] == 40 and table.loc["molecule", "n_applicable"] == 20
    assert table.loc["molecule", "rate_applicable"] == pytest.approx(0.10)       # true 10%, not 2/60 = 3.3%
    assert fields_to_redo(key, ans) == ["molecule"]
    few = pd.concat([class_only, _full(19)], ignore_index=True)                  # 19 applicable: below the floor
    wrong = few.copy()
    wrong.loc[40, "molecule"] = "endosulfan"
    assert error_rate_by_field(few, wrong).loc["molecule", "n_applicable"] == 19
    assert fields_to_redo(few, wrong) == []


def test_the_word_none_is_a_value_not_a_blank_so_a_none_effect_measure_is_an_agreement():
    key = _full(60)
    key.loc[:7, "effect_measure"] = "none"                            # 8 of 60 records report no estimate
    ans = key.copy()
    assert error_rate(key, ans)[0] == 0.0 and fields_to_redo(key, ans) == []
    assert error_rate_by_field(key, ans).loc["effect_measure", "n_disagree"] == 0
    ans.loc[0, "effect_measure"] = "OR"                               # but "none" against "OR" is a disagreement
    assert error_rate(key, ans)[1]["field"].tolist() == ["effect_measure"]
    assert error_rate_by_field(key, ans).loc["effect_measure", "n_applicable"] == 60


def test_the_overall_rate_still_applies_when_no_field_qualifies_for_a_redo_on_its_own():
    optional = list(OPTIONAL_FIELDS)
    key = _full(60).assign(ci_low=[None] * 41 + [1.1] * 19, ci_high=[None] * 41 + [2.9] * 19,
                           effect_estimate=[None] * 41 + [1.8] * 19)   # each applies to 19 records: below the floor
    ans = key.copy()
    ans.loc[41:59, optional] = 9.9                                     # every applicable optional cell wrong
    for name in AUTHOR_CHECK_FIELDS:
        if name not in optional:
            ans.loc[0:2, name] = "zzz"                                 # exactly 3 of 60 = 5%: not over, in each of 9 fields
    rate, _ = error_rate(key, ans)
    assert rate == pytest.approx((9 * 3 + 3 * 19) / 720) and needs_redo(rate)
    table = error_rate_by_field(key, ans)
    assert (table.loc[optional, "rate_applicable"] == 1.0).all() and (table.loc[optional, "n_applicable"] == 19).all()
    redo = fields_to_redo(key, ans)
    assert set(redo) == set(AUTHOR_CHECK_FIELDS)                       # the overall rate sends every erring field back


def _assoc(level, active, cls):
    return pd.DataFrame([dict(record_id="R1", level=level, active=active, cls=cls, outcome_text="breast cancer",
                              outcome_group="breast_cancer", design_group="ecological", comparison="yes",
                              effect_measure="OR", estimate=1.8, ci_low=1.1, ci_high=2.9, direction="positive",
                              rob_tier="2")])


def test_the_key_maps_each_field_to_its_extraction_column_and_design_is_the_design_group():
    key = author_key(_assoc("molecule", "ddt", "organochlorine"))
    assert key.columns.tolist() == ["record_id", *AUTHOR_CHECK_FIELDS]
    row = key.iloc[0].to_dict()
    assert row["molecule"] == "ddt" and row["class"] == "organochlorine" and row["design"] == "ecological"
    assert row["effect_estimate"] == 1.8 and row["outcome"] == "breast cancer"
    assert set(AUTHOR_FIELD_COLUMNS) == set(AUTHOR_CHECK_FIELDS)
    assert AUTHOR_FIELD_COLUMNS["design"] == "design_group" and AUTHOR_FIELD_COLUMNS["effect_estimate"] == "estimate"


def test_a_class_only_or_unspecified_record_is_an_agreement_with_n_a_and_not_a_spurious_molecule_redo():
    class_only = author_key(_assoc("class", "", "organochlorine"))
    unspecified = author_key(_assoc("unspecified", "", ""))
    assert class_only.at[0, "molecule"] == NOT_APPLICABLE and class_only.at[0, "class"] == "organochlorine"
    assert unspecified.at[0, "molecule"] == NOT_APPLICABLE and unspecified.at[0, "class"] == NOT_APPLICABLE
    rows = pd.concat([class_only.assign(record_id=f"C{i}") for i in range(30)] +
                     [unspecified.assign(record_id=f"U{i}") for i in range(30)], ignore_index=True)
    assert error_rate(rows, rows)[0] == 0.0 and fields_to_redo(rows, rows) == []
    left_blank = rows.assign(molecule="", **{"class": ""})        # a blank in both is not "n/a": a disagreement
    assert set(error_rate(left_blank, left_blank)[1]["field"]) == {"molecule", "class"}
    with pytest.raises(ValueError, match="level"):
        author_key(_assoc("molecule", "ddt", "organochlorine").drop(columns="level"))


def test_one_error_in_every_field_is_over_a_one_percent_threshold_in_every_field():
    key = _full(60)
    ans = key.copy()
    for i, name in enumerate(AUTHOR_CHECK_FIELDS):
        ans.loc[i, name] = "zzz" if name not in OPTIONAL_FIELDS else 99.0
    assert error_rate(key, ans)[0] == pytest.approx(12 / 720)
    assert fields_to_redo(key, ans, threshold=0.01) == list(AUTHOR_CHECK_FIELDS)
    assert fields_to_redo(key, ans) == []                      # 1 of 60 in each field is under 5%
