"""Phase 2, Task 13: the single author-check workbook (src/13_author_check.py) and the rules of pem.check it relies on."""
import importlib
import random
from pathlib import Path

import pandas as pd
import pytest

from pem.check import (AUTHOR_CHECK_FIELDS, AUTHOR_FIELD_COLUMNS, MIN_APPLICABLE, NOT_APPLICABLE, author_key, draw_excluded,
                       draw_sample, error_rate, error_rate_by_field, fields_to_redo)

ac = importlib.import_module("13_author_check")


# ---- a scratch repository: 160 association records in two layers, 45 full-text exclusions ------------------------------

def _records() -> pd.DataFrame:
    rows = []
    for layer, n in (("main", 120), ("biomarker", 40)):
        for i in range(n):
            level = "class" if i % 5 == 0 else "molecule"
            rows.append({"record_id": f"P{layer[:2]}{i:03d} | pesticide {i} | cancer", "paper": f"P{layer[:2]}{i:03d}", "layer": layer,
                         "pesticide_as_named": f"pesticide {i}", "level": level,
                         "active": "" if level == "class" else f"molecule{i}", "cls": f"class{i % 4}",
                         "outcome_text": f"outcome {i}", "outcome_group": "cancer" if layer == "main" else "genotoxicity",
                         "design_group": "case_control", "comparison": "exposed vs unexposed", "effect_measure": "OR",
                         "estimate": f"{1 + i / 10:.1f}", "ci_low": "" if i % 7 == 0 else "0.9", "ci_high": "" if i % 7 == 0 else "3.1",
                         "direction": "positive", "rob_tier": "moderate"})
    return pd.DataFrame(rows)


def _exclusions() -> pd.DataFrame:
    return pd.DataFrame({"paper": [f"X{i:03d}" for i in range(45)], "stage": "full_text", "reason": "not_india",
                         "matched_phrase": "Brazil"})


def make_root(tmp_path, records=None, exclusions=None) -> Path:
    root = tmp_path / "repo"
    (root / "data" / "extraction").mkdir(parents=True)
    (_records() if records is None else records).to_csv(root / "data/extraction/records.csv", index=False, lineterminator="\n")
    (_exclusions() if exclusions is None else exclusions).to_csv(root / "data/extraction/exclusions.csv", index=False,
                                                                 lineterminator="\n")
    return root


def _sheet(path, name="sample") -> pd.DataFrame:
    return pd.read_excel(path, sheet_name=name, dtype=str, keep_default_na=False)


def _key(root) -> pd.DataFrame:
    return pd.read_csv(root / "outputs/author_check_key.csv", dtype=str, keep_default_na=False)


def answered(root, tmp_path, edit=None, name="returned.xlsx") -> Path:
    """The workbook as the author would return it: every answer equal to the key, then `edit(sample, key)` applied."""
    sample, key = _sheet(root / "outputs/author_check_workbook.xlsx"), _key(root).set_index("record_id")
    for i, row in sample.iterrows():
        if row["check_set"] == "association_record":
            for f in AUTHOR_CHECK_FIELDS:
                sample.at[i, f] = key.at[row["record_id"], f]
        else:
            sample.at[i, "exclusion_correct"] = "yes"
    if edit:
        edit(sample, key)
    path = tmp_path / name
    with pd.ExcelWriter(path) as w:
        sample.to_excel(w, sheet_name="sample", index=False)
        _sheet(root / "outputs/author_check_workbook.xlsx", "draw").to_excel(w, sheet_name="draw", index=False)
    return path


def _rows_of(sample, check_set):
    return sample.index[sample["check_set"] == check_set]


# ---- the draw ----------------------------------------------------------------------------------------------------------

def test_the_workbook_holds_60_records_and_20_exclusions_at_seed_27(tmp_path):
    root = make_root(tmp_path)
    counts = ac.draw(root)
    assert counts == {"records": 60, "exclusions": 20}
    assert (ac.SEED, ac.N_RECORDS, ac.N_EXCLUDED, ac.MIN_APPLICABLE) == (27, 60, 20, 20)
    sample = _sheet(root / "outputs/author_check_workbook.xlsx")
    assert sample["check_set"].value_counts().to_dict() == {"association_record": 60, "full_text_exclusion": 20}
    draw = _sheet(root / "outputs/author_check_workbook.xlsx", "draw").set_index("item")["value"]
    # `write_sample` does not draw: its audit sheet repeats the sizes it was handed, so it must agree with the rows
    assert draw.to_dict() == {"seed": "27", "n_association_records_asked": "60", "n_association_records_drawn": "60",
                              "n_full_text_exclusions_asked": "20", "n_full_text_exclusions_drawn": "20",
                              "date_drawn": draw["date_drawn"]}


def test_the_drawn_ids_are_written_into_the_workbook_at_draw_time(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    sample, key = _sheet(root / "outputs/author_check_workbook.xlsx"), _key(root)
    records = sample[sample["check_set"] == "association_record"]
    assert set(records["record_id"]) == set(key.loc[key["check_set"] == "association_record", "record_id"])
    # the ids are the ones pem.check draws at seed 27, in the order-independent way
    assert set(records["record_id"]) == set(draw_sample(_records(), 60, 27)["record_id"])
    assert len(records) == 60 and records["record_id"].is_unique


def test_the_excluded_papers_are_drawn_by_their_paper_key_and_that_key_is_the_id_in_workbook_and_key(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    sample, key = _sheet(root / "outputs/author_check_workbook.xlsx"), _key(root)
    wanted = draw_excluded(_exclusions().assign(record_id=lambda f: f["paper"]), 20, 27)["record_id"]
    ex = sample[sample["check_set"] == "full_text_exclusion"]
    assert set(ex["record_id"]) == set(wanted) and len(ex) == 20
    assert set(key.loc[key["check_set"] == "full_text_exclusion", "record_id"]) == set(wanted)
    assert set(ex["reason"]) == {"not_india"}          # the author sees the rule that fired


def test_every_stratum_keeps_its_floor_of_10_even_in_the_small_layer(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    sample = _sheet(root / "outputs/author_check_workbook.xlsx")
    assert sample.loc[sample["check_set"] == "association_record", "layer"].value_counts().to_dict() == {"main": 45, "biomarker": 15}


def test_the_workbook_is_blind_to_the_key_and_has_one_blank_answer_column_per_field(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    sample = _sheet(root / "outputs/author_check_workbook.xlsx")
    assert all(f in sample.columns for f in AUTHOR_CHECK_FIELDS)
    for f in AUTHOR_CHECK_FIELDS:
        assert (sample[f] == "").all(), f"{f} carries a value the author did not write"
    assert (sample["exclusion_correct"] == "").all()
    assert "instructions" in pd.ExcelFile(root / "outputs/author_check_workbook.xlsx").sheet_names


def test_the_key_is_the_post_verification_value_with_n_a_where_a_field_cannot_apply(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    key = _key(root)
    recs = key[key["check_set"] == "association_record"].set_index("record_id")
    source = _records().set_index("record_id")
    assert list(recs.columns[1:]) == list(AUTHOR_CHECK_FIELDS)
    for rid, row in recs.iterrows():
        if source.at[rid, "level"] == "class":
            assert row["molecule"] == NOT_APPLICABLE
        else:
            assert row["molecule"] == source.at[rid, "active"]
        assert row["effect_estimate"] == source.at[rid, "estimate"]
        assert row["design"] == source.at[rid, "design_group"]


def test_a_second_draw_does_not_overwrite_the_workbook_the_author_may_already_hold(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    before = (root / "outputs/author_check_workbook.xlsx").read_bytes()
    with pytest.raises(RuntimeError, match="already exists"):
        ac.draw(root)
    assert (root / "outputs/author_check_workbook.xlsx").read_bytes() == before


def test_a_key_left_behind_also_stops_a_second_draw(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    (root / "outputs/author_check_workbook.xlsx").unlink()
    before = (root / "outputs/author_check_key.csv").read_bytes()
    with pytest.raises(RuntimeError, match="already exists"):
        ac.draw(root)
    assert (root / "outputs/author_check_key.csv").read_bytes() == before and not (root / "outputs/author_check_workbook.xlsx").exists()


def test_a_workbook_that_is_not_what_was_drawn_is_removed_and_no_key_is_written(tmp_path, monkeypatch):
    """The failure `write_sample` allows: it writes whatever frames it is handed, so a whole pool gives a workbook of every record."""
    root = make_root(tmp_path)
    real = ac.write_sample

    def hand_it_more(included, excluded, path, **kw):
        extra = included.assign(record_id=[f"extra {i}" for i in range(len(included))])
        real(pd.concat([included, extra], ignore_index=True), excluded, path, **kw)
    monkeypatch.setattr(ac, "write_sample", hand_it_more)
    with pytest.raises(RuntimeError, match="does not hold the drawn ids"):
        ac.draw(root)
    assert not (root / "outputs/author_check_workbook.xlsx").exists() and not (root / "outputs/author_check_key.csv").exists()


def test_an_exclusion_that_is_not_a_full_text_one_is_refused_not_quietly_audited(tmp_path):
    bad = _exclusions().assign(stage="title_abstract")
    root = make_root(tmp_path, exclusions=bad)
    with pytest.raises(ValueError, match="full_text"):
        ac.draw(root)
    assert not (root / "outputs/author_check_workbook.xlsx").exists()


def test_an_unresolved_record_or_an_empty_pool_stops_the_draw_and_writes_nothing(tmp_path):
    rec = _records()
    rec.loc[3, "level"] = "unresolved"
    root = make_root(tmp_path, records=rec)
    with pytest.raises(ValueError, match="unresolved"):
        ac.draw(root)
    root2 = make_root(tmp_path / "b", exclusions=_exclusions().iloc[:0])
    with pytest.raises(ValueError, match="no full-text exclusions"):
        ac.draw(root2)
    assert not (root / "outputs").exists() and not (root2 / "outputs").exists()


def test_with_fewer_than_the_sample_size_the_author_checks_all_of_them(tmp_path):
    root = make_root(tmp_path, records=_records().iloc[:30], exclusions=_exclusions().iloc[:7])
    assert ac.draw(root) == {"records": 30, "exclusions": 7}


# ---- the score -----------------------------------------------------------------------------------------------------------

def test_an_author_who_agrees_with_every_cell_scores_zero_and_no_redo(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    result = ac.score(root, answered(root, tmp_path))
    overall = result[result["scope"] == "overall"].iloc[0]
    assert overall["n_disagree"] == 0 and float(overall["rate"]) == 0.0 and not overall["redo"]
    assert not result.loc[result["scope"] == "field", "redo"].any()
    assert (root / "outputs/author_check_result.csv").exists()
    assert result.loc[result["scope"] == "exclusions", "n_disagree"].iloc[0] == 0


def test_a_field_with_errors_above_5_percent_is_redone_and_only_that_field(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def edit(sample, key):
        for i in list(_rows_of(sample, "association_record"))[:8]:      # 8 of 60 = 13.3% on direction
            sample.at[i, "direction"] = "negative"
    result = ac.score(root, answered(root, tmp_path, edit))
    fields = result[result["scope"] == "field"].set_index("name")
    assert fields.index.tolist() == list(AUTHOR_CHECK_FIELDS)
    assert fields.loc[fields["redo"], :].index.tolist() == ["direction"]
    d = fields.loc["direction"]
    assert (d["n_checked"], d["n_disagree"], d["n_applicable"]) == (60, 8, 60)
    assert {"n_checked", "n_blank_both", "n_na_both", "n_applicable", "rate", "rate_applicable"} <= set(result.columns)
    assert len(pd.read_csv(root / "outputs/author_check_disagreements.csv")) == 8


def test_a_field_that_applies_to_fewer_than_20_sampled_records_is_reported_but_does_not_trigger_a_redo(tmp_path):
    rec = _records()
    rec["level"] = ["molecule" if i % 10 == 0 else "class" for i in range(len(rec))]
    rec["active"] = ["" if lv == "class" else f"molecule{i}" for i, lv in enumerate(rec["level"])]
    root = make_root(tmp_path, records=rec)
    ac.draw(root)

    def edit(sample, key):
        i = [j for j in _rows_of(sample, "association_record") if key.at[sample.at[j, "record_id"], "molecule"] != NOT_APPLICABLE][0]
        sample.at[i, "molecule"] = "wrong molecule"
    result = ac.score(root, answered(root, tmp_path, edit))
    mol = result[(result["scope"] == "field") & (result["name"] == "molecule")].iloc[0]
    assert mol["n_disagree"] == 1 and 0 < mol["n_applicable"] < MIN_APPLICABLE and mol["rate_applicable"] > 0.05      # reported ...
    assert not result["redo"].any()                                                                                    # ... and not a redo


def test_exactly_5_percent_on_a_field_does_not_trigger_a_redo(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def edit(sample, key):
        for i in list(_rows_of(sample, "association_record"))[:3]:      # 3 of 60 = 5.0% exactly
            sample.at[i, "direction"] = "negative"
    result = ac.score(root, answered(root, tmp_path, edit))
    assert not result["redo"].any()


def test_a_class_only_record_answered_n_a_is_not_an_error_on_molecule(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    key = _key(root)
    assert (key.loc[key["check_set"] == "association_record", "molecule"] == NOT_APPLICABLE).any()      # the fixture does exercise it
    result = ac.score(root, answered(root, tmp_path))
    mol = result[(result["scope"] == "field") & (result["name"] == "molecule")].iloc[0]
    assert mol["n_disagree"] == 0 and mol["n_na_both"] > 0 and mol["n_applicable"] == 60 - mol["n_na_both"]


def test_a_wrong_exclusion_is_reported_but_does_not_enter_the_field_rates_or_the_redo(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def edit(sample, key):
        for i in list(_rows_of(sample, "full_text_exclusion"))[:2]:
            sample.at[i, "exclusion_correct"] = "No"
    result = ac.score(root, answered(root, tmp_path, edit))
    ex = result[result["scope"] == "exclusions"].iloc[0]
    assert (ex["n_checked"], ex["n_disagree"]) == (20, 2) and float(ex["rate"]) == 0.1
    assert float(result.loc[result["scope"] == "overall", "rate"].iloc[0]) == 0.0
    assert not result.loc[result["scope"] != "exclusions", "redo"].any()


def test_an_overall_rate_above_5_percent_is_flagged_on_the_overall_row_and_every_field_with_errors_is_redone(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def edit(sample, key):
        for i in list(_rows_of(sample, "association_record"))[:4]:      # 4 records wrong in all 12 fields: 48 of 720 cells = 6.7%
            for f in AUTHOR_CHECK_FIELDS:
                sample.at[i, f] = "something else"
    result = ac.score(root, answered(root, tmp_path, edit))
    overall = result[result["scope"] == "overall"].iloc[0]
    assert overall["n_disagree"] == 48 and overall["rate"] == pytest.approx(48 / 720) and overall["redo"]
    assert result.loc[(result["scope"] == "field") & result["redo"], "name"].tolist() == list(AUTHOR_CHECK_FIELDS)


def test_the_excluded_papers_in_the_returned_workbook_must_be_the_ones_drawn(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def swap(sample, key):
        sample.at[_rows_of(sample, "full_text_exclusion")[0], "record_id"] = "X999"

    def twice(sample, key):
        rows = _rows_of(sample, "full_text_exclusion")
        sample.at[rows[1], "record_id"] = sample.at[rows[0], "record_id"]
    for edit in (swap, twice):
        with pytest.raises(ValueError, match="not the ones drawn"):
            ac.score(root, answered(root, tmp_path, edit))


def test_a_returned_workbook_that_does_not_exist_is_refused_with_a_message(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    with pytest.raises(ValueError, match="is missing"):
        ac.score(root, tmp_path / "nothing.xlsx")


def test_an_unanswered_record_is_refused_not_scored_as_twelve_errors(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def edit(sample, key):
        i = _rows_of(sample, "association_record")[4]
        for f in AUTHOR_CHECK_FIELDS:
            sample.at[i, f] = ""
    with pytest.raises(ValueError, match="no answer"):
        ac.score(root, answered(root, tmp_path, edit))
    assert not (root / "outputs/author_check_result.csv").exists()


def test_an_unanswered_exclusion_or_one_answered_with_something_else_is_refused(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def blank(sample, key):
        sample.at[_rows_of(sample, "full_text_exclusion")[0], "exclusion_correct"] = ""

    def maybe(sample, key):
        sample.at[_rows_of(sample, "full_text_exclusion")[0], "exclusion_correct"] = "maybe"
    for edit in (blank, maybe):
        with pytest.raises(ValueError, match="exclusion_correct"):
            ac.score(root, answered(root, tmp_path, edit))


def test_a_returned_workbook_with_a_record_that_was_not_drawn_or_one_missing_is_refused(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def swap(sample, key):
        sample.at[_rows_of(sample, "association_record")[0], "record_id"] = "not drawn | x | cancer"

    def drop(sample, key):
        sample.drop(index=_rows_of(sample, "association_record")[0], inplace=True)
    for edit in (swap, drop):
        with pytest.raises(ValueError, match="not in the key|no answer"):
            ac.score(root, answered(root, tmp_path, edit))


def test_a_blank_optional_field_answered_blank_is_an_agreement_and_a_blank_required_field_is_not(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    key = _key(root)
    blank_ci = key[(key["check_set"] == "association_record") & (key["ci_low"] == "")]
    assert len(blank_ci), "the fixture has records with no interval"
    result = ac.score(root, answered(root, tmp_path))
    ci = result[(result["scope"] == "field") & (result["name"] == "ci_low")].iloc[0]
    assert ci["n_disagree"] == 0 and ci["n_blank_both"] == len(blank_ci) and ci["n_applicable"] == 60 - len(blank_ci)

    def edit(sample, key):
        sample.at[_rows_of(sample, "association_record")[0], "outcome_group"] = ""
    r2 = ac.score(root, answered(root, tmp_path, edit, "r2.xlsx"))
    assert r2[(r2["scope"] == "field") & (r2["name"] == "outcome_group")]["n_disagree"].iloc[0] == 1


# ---- the rules of pem.check the workbook relies on (the brief's tests, as corrected by the rulings) ---------------------------

def _table(n, applicable_in, wrong_in, fields=AUTHOR_CHECK_FIELDS):
    """key and answers for n records: every field agrees except `wrong_in` (field -> number of records answered wrongly);
    `applicable_in` (field -> number of records it applies to; the rest are n/a in both)."""
    rows = []
    for i in range(n):
        row = {"record_id": f"R{i:02d}"}
        for f in fields:
            row[f] = "v" if i < applicable_in.get(f, n) else NOT_APPLICABLE
        rows.append(row)
    key = pd.DataFrame(rows)
    answers = key.copy()
    for f, k in wrong_in.items():
        answers.loc[:k - 1, f] = "other"
    return key, answers


def test_a_field_below_the_floor_of_20_applicable_records_cannot_alone_force_a_redo():
    key, answers = _table(40, {"direction": 19}, {"direction": 1})       # one error in 19 applicable records: 5.3%
    table = error_rate_by_field(key, answers)
    assert table.loc["direction", "n_applicable"] == 19 and table.loc["direction", "rate_applicable"] > 0.05
    assert table.loc["direction", "n_applicable"] < MIN_APPLICABLE
    assert fields_to_redo(key, answers) == []
    key20, answers20 = _table(40, {"direction": 20}, {"direction": 2})   # at the floor, 10%: it does
    assert fields_to_redo(key20, answers20) == ["direction"]


def test_n_a_in_both_key_and_answer_is_an_agreement():
    frame = pd.DataFrame({"record_id": ["A", "B"], "molecule": [NOT_APPLICABLE, "DDT"], "class": ["organochlorine", "organochlorine"]})
    rate, bad = error_rate(frame, frame.copy(), fields=["molecule", "class"], optional=())
    assert rate == 0.0 and bad.empty
    # and the frame is the evidence: a blank in place of n/a is a disagreement that the frame lists
    blank = frame.copy()
    blank.loc[0, "molecule"] = ""
    rate, bad = error_rate(frame, blank, fields=["molecule", "class"], optional=())
    assert rate == 0.25 and bad["field"].tolist() == ["molecule"]


def test_the_overall_rate_still_applies_when_no_single_field_qualifies():
    # 20 records; molecule and direction each apply to 19 and are wrong in 13 of them: 26 of 240 cells = 10.8% overall, while
    # each field's own n_applicable of 19 is below the floor of 20
    key, answers = _table(20, {"molecule": 19, "direction": 19}, {"molecule": 13, "direction": 13})
    table = error_rate_by_field(key, answers)
    assert (table["n_applicable"][["molecule", "direction"]] == 19).all()
    rate, bad = error_rate(key, answers)
    assert rate == pytest.approx(26 / 240) and len(bad) == 26 and rate > 0.05
    assert not ((table["rate_applicable"] > 0.05) & (table["n_applicable"] >= MIN_APPLICABLE)).any()     # no field qualifies alone
    assert set(fields_to_redo(key, answers)) == {"molecule", "direction"}


def test_author_key_reads_the_twelve_fields_from_their_renamed_columns():
    records = _records().iloc[:3]
    key = author_key(records)
    assert key.columns.tolist() == ["record_id", *AUTHOR_CHECK_FIELDS]
    for field, column in AUTHOR_FIELD_COLUMNS.items():
        if field not in ("molecule", "class"):
            assert key[field].tolist() == records[column].tolist()


def test_the_draw_does_not_depend_on_row_order_or_a_second_random_state():
    recs = _records()
    a = draw_sample(recs, 60, 27)["record_id"].tolist()
    b = draw_sample(recs.sample(frac=1, random_state=1), 60, 27)["record_id"].tolist()
    random.seed(999)
    assert a == b == draw_sample(recs, 60, 27)["record_id"].tolist()
