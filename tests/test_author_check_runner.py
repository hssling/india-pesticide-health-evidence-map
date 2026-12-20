"""Phase 2, Task 13: the single author-check workbook (src/13_author_check.py) and the rules of pem.check it relies on."""
import datetime
import importlib
import random
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook

from pem.check import (AUTHOR_CHECK_FIELDS, AUTHOR_FIELD_COLUMNS, MIN_APPLICABLE, NOT_APPLICABLE, author_key, draw_excluded,
                       draw_sample, error_rate, error_rate_by_field, fields_to_redo)
from pem.names import known_actives, known_classes

ac = importlib.import_module("13_author_check")
ACTIVES, CLASSES = sorted(known_actives()), sorted(known_classes())
REASONS = ["not_india", "review", "no_comparison", "out_of_scope_outcome", "duplicate_text", "not_obtained_text", "acute_poisoning",
           "poisoning_sequelae"]


# ---- a scratch repository: 160 association records in two layers, 48 full-text exclusions ------------------------------

def _records() -> pd.DataFrame:
    rows = []
    for layer, n in (("main", 120), ("biomarker", 40)):
        group = "haem_cancer" if layer == "main" else "genotoxicity"
        for i in range(n):
            level = "class" if i % 5 == 0 else "molecule"
            rows.append({"record_id": f"P{layer[:2]}{i:03d} | pesticide {i} | {group}", "paper": f"P{layer[:2]}{i:03d}", "study_id": f"S{layer[:2]}{i:03d}", "layer": layer,
                         "pesticide_as_named": f"pesticide {i}", "level": level,
                         "active": "" if level == "class" else ACTIVES[i], "cls": CLASSES[i % len(CLASSES)],
                         "outcome_text": f"outcome {i}", "outcome_group": group,
                         "design_group": "case_control", "comparison": "yes", "effect_measure": "OR",
                         "estimate": f"{1 + i / 10:.1f}", "ci_low": "" if i % 7 == 0 else "0.9", "ci_high": "" if i % 7 == 0 else "3.1",
                         "direction": "positive", "rob_tier": "checklist" if layer == "biomarker" else ("not_assessable" if i % 3 == 0 else "2"),
                         "fulltext_status": "abstract_only" if i % 3 == 0 else "full"})
    return pd.DataFrame(rows)


def _exclusions() -> pd.DataFrame:
    return pd.DataFrame({"paper": [f"X{i:03d}" for i in range(48)], "stage": "full_text", "reason": [REASONS[i % 8] for i in range(48)],
                         "matched_phrase": "Brazil"})


def decision_files() -> dict:
    """The committed inputs of the `decisions` sheet, small: one provisional eligibility row, one arm hold, one multi-paper group, one kept-apart near-miss, one direction judgement. None of their papers or records is
    in the pools, so the pools (160 records, 48 exclusions) are what they were before the decisions existed."""
    return {
        "data/extraction/eligibility_overrides_provisional.csv": pd.DataFrame({"paper": ["E001"], "decision": "exclude", "reason": "out_of_scope_outcome", "protocol_basis": "x",
                                                                               "rule_group": "x", "rule_matched_phrase": "x", "checked_on": "2026-12-20", "author_question": "Is E001 in scope?"}),
        "data/extraction/provisional_backward.csv": pd.DataFrame({"paper": ["H001"], "state": "x", "decision": "exclude", "reason": "insufficient_information",
                                                                  "author_question": "Does H001 belong?", "checked_on": "2026-12-20"}),
        "outputs/population_union_author_check.csv": pd.DataFrame({"group": ["G001"], "papers": "G1; G2", "n_papers": "2", "rounds": "registered 2", "n_values": "G1=10; G2=12", "n_differ": "yes",
                                                                    "registered_map_kept_apart": "no", "run1_kept_apart": "yes", "author_decision": ""}),
        "data/verification/direction_recheck.csv": pd.DataFrame({"record_id": ["D001 | atrazine | breast_cancer", "D002 | x | breast_cancer"], "extracted": "not_reported",
                                                                 "adjudicator": ["inverse", "positive"], "applied": "not_reported", "changed": "no",
                                                                 "ground": ["a modelling choice; kept not_reported, flagged for the author check", "direction not printed; not applied"]}),
        "data/extraction/paper_status_combined.csv": pd.DataFrame({"paper": ["E001", "H001", "D001", "K001", "K002"], "status": ["excluded", "excluded", "included", "included", "included"],
                                                                   "reason": ["out_of_scope_outcome", "insufficient_information", "include", "include", "include"],
                                                                   "study_id": ["", "", "SD1", "SK1", "SK2"]}),
        "data/extraction/author_hold_informational.csv": pd.DataFrame({"item": ["near_miss"], "kind": ["kept_apart"], "papers": ["K001; K002"], "why": ["two reports kept apart"]})}


def make_root(tmp_path, records=None, exclusions=None, **replace) -> Path:
    root = tmp_path / "repo"
    (root / "data" / "extraction").mkdir(parents=True)
    r, x = (_records() if records is None else records), (_exclusions() if exclusions is None else exclusions)
    for suffix in ("", "_combined"):                       # the registered reading and the combined one see the same pools
        r.to_csv(root / f"data/extraction/records{suffix}.csv", index=False, lineterminator="\n")
        x.to_csv(root / f"data/extraction/exclusions{suffix}.csv", index=False, lineterminator="\n")
    files = {**decision_files(), **replace}
    for rel, frame in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(root / rel, index=False, lineterminator="\n")
    return root


WORKBOOK = "outputs/author_check_workbook.xlsx"


def _sheet(path, name="sample") -> pd.DataFrame:
    return pd.read_excel(path, sheet_name=name, dtype=str, keep_default_na=False)


def _key(root) -> pd.DataFrame:
    return pd.read_csv(root / "outputs/author_check_key.csv", dtype=str, keep_default_na=False)


def _auditable() -> pd.DataFrame:
    ex = _exclusions()
    return ex[~ex["reason"].isin(ac.NOT_AUDITABLE)].assign(record_id=lambda f: f["paper"])


def answered(root, tmp_path, edit=None, name="returned.xlsx", decisions_answered=True, edit_decisions=None, decisions_sheet=True) -> Path:
    """The workbook as the author would return it: every answer equal to the key, then `edit(sample, key)` applied (the key is
    indexed by item)."""
    sample, key = _sheet(root / WORKBOOK), _key(root).set_index("item")
    for i, row in sample.iterrows():
        if row["check_set"] == "association_record":
            for f in AUTHOR_CHECK_FIELDS:
                sample.at[i, f] = key.at[row["item"], f]
        else:
            sample.at[i, "exclusion_correct"] = "yes"
    if edit:
        edit(sample, key)
    decisions = _sheet(root / WORKBOOK, "decisions")
    for i, row in decisions.iterrows():
        decisions.at[i, "author_answer"] = (ac.dec.CHOICES[row["kind"]] or ("unspecified",))[0] if decisions_answered else ""
    if edit_decisions:
        edit_decisions(decisions)
    path = tmp_path / name
    with pd.ExcelWriter(path) as w:
        sample.to_excel(w, sheet_name="sample", index=False)
        if decisions_sheet:
            decisions.to_excel(w, sheet_name="decisions", index=False)
    return path


def tamper(path, item, column, value):
    """Put a non-text value into one cell of a returned workbook, as Excel would."""
    book = load_workbook(path)
    sheet = book["sample"]
    header = {c.value: c.column for c in sheet[1]}
    for r in range(2, sheet.max_row + 1):
        if str(sheet.cell(r, header["item"]).value) == str(item):
            sheet.cell(r, header[column]).value = value
    book.save(path)


def _rows_of(sample, check_set):
    return sample.index[sample["check_set"] == check_set]


# ---- the draw ----------------------------------------------------------------------------------------------------------

def test_the_workbook_holds_60_records_and_20_exclusions_at_seed_27(tmp_path):
    root = make_root(tmp_path)
    counts = ac.draw(root)
    assert counts == {"records": 60, "exclusions": 20, "not_auditable": 24, "unresolved_left_out": 0, "held_records_left_out": 0, "held_papers_left_out": 0}
    assert (ac.SEED, ac.N_RECORDS, ac.N_EXCLUDED, ac.MIN_APPLICABLE) == (27, 60, 20, 20)
    sample = _sheet(root / WORKBOOK)
    assert sample["check_set"].value_counts().to_dict() == {"association_record": 60, "full_text_exclusion": 20}
    draw = _sheet(root / WORKBOOK, "draw").set_index("item")["value"]
    # `write_sample` does not draw: its audit sheet repeats the sizes it was handed, so it must agree with the rows
    assert draw.to_dict() == {"seed": "27", "n_association_records_asked": "60", "n_association_records_drawn": "60",
                              "n_full_text_exclusions_asked": "20", "n_full_text_exclusions_drawn": "20",
                              "date_drawn": draw["date_drawn"]}


def test_the_drawn_items_are_in_the_workbook_at_draw_time_and_the_key_maps_them_to_the_seed_27_draw(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    sample, key = _sheet(root / WORKBOOK), _key(root)
    wb = sample[sample["check_set"] == "association_record"]
    kr = key[key["check_set"] == "association_record"]
    assert set(zip(wb["item"], wb["paper"])) == set(zip(kr["item"], kr["paper"])) and len(wb) == 60 and wb["item"].is_unique
    assert set(kr["record_id"]) == set(draw_sample(_records(), 60, 27)["record_id"])
    assert sorted(sample["item"], key=int) == [str(i) for i in range(1, 81)]            # numbered through both sets


def test_item_numbers_are_in_a_shuffle_so_that_position_does_not_reveal_the_layer(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    key = _key(root)
    recs = key[key["check_set"] == "association_record"].assign(n=lambda f: f["item"].astype(int)).sort_values("n")
    assert recs["record_id"].tolist() != sorted(recs["record_id"])                   # not in record-id order (which is grouped by layer)
    assert set(recs["layer"].iloc[:15]) == {"main", "biomarker"}                      # and both layers occur among the first 15 items
    again = tmp_path / "again"
    root2 = make_root(again)
    ac.draw(root2)
    assert _key(root2)["record_id"].tolist() == key["record_id"].tolist()            # the same seed gives the same numbering


def test_the_excluded_papers_come_from_the_auditable_reasons_by_their_paper_key(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    sample, key = _sheet(root / WORKBOOK), _key(root)
    wanted = draw_excluded(_auditable(), 20, 27)
    ex, kx = sample[sample["check_set"] == "full_text_exclusion"], key[key["check_set"] == "full_text_exclusion"]
    assert set(ex["paper"]) == set(wanted["record_id"]) == set(kx["record_id"]) == set(kx["paper"]) and len(ex) == 20
    assert not set(ex["reason"]) & set(ac.NOT_AUDITABLE) and set(kx["reason"]) == set(ex["reason"])
    assert "matched_phrase" not in sample.columns and "Brazil" not in sample.to_csv()      # the rule is shown, the phrase is not


def test_every_stratum_keeps_its_floor_of_10_even_in_the_small_layer(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    key = _key(root)
    assert key.loc[key["check_set"] == "association_record", "layer"].value_counts().to_dict() == {"main": 45, "biomarker": 15}


def test_the_workbook_shows_the_author_no_extracted_value_but_the_outcome_text_and_hides_the_record_id(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    sample, key = _sheet(root / WORKBOOK), _key(root).set_index("item")
    assert "record_id" not in sample.columns and "layer" not in sample.columns
    assert not any(" | " in v for v in sample.to_numpy().ravel()), "the internal record id (paper | pesticide | outcome group) is in the sheet"
    for f in [*AUTHOR_CHECK_FIELDS, "exclusion_correct"]:
        assert (sample[f] == "").all(), f"{f} carries a value the author did not write"
    recs = sample[sample["check_set"] == "association_record"]
    assert (recs["outcome_as_extracted"].to_numpy() == key.loc[recs["item"], "outcome_as_extracted"].to_numpy()).all()
    assert recs["outcome_as_extracted"].str.startswith("outcome ").all() and (recs["paper"] != "").all() and (recs["pesticide_as_named"] != "").all()
    assert set(recs["text_read"]) <= {"full", "abstract_only"}
    assert (sample.loc[sample["check_set"] == "full_text_exclusion", "outcome_as_extracted"] == "").all()


def test_the_key_is_the_post_verification_value_with_n_a_where_a_field_cannot_apply_and_yes_for_the_outcome_verdict(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    key = _key(root)
    recs = key[key["check_set"] == "association_record"].set_index("record_id")
    source = _records().set_index("record_id")
    assert list(key.columns) == ac.KEY_COLUMNS
    for rid, row in recs.iterrows():
        assert row["molecule"] == (NOT_APPLICABLE if source.at[rid, "level"] == "class" else source.at[rid, "active"])
        assert row["effect_estimate"] == source.at[rid, "estimate"] and row["design"] == source.at[rid, "design_group"]
        assert row["outcome"] == "yes" and row["outcome_as_extracted"] == source.at[rid, "outcome_text"]
        assert row["rob_tier"] == source.at[rid, "rob_tier"]


def test_a_second_draw_does_not_overwrite_the_workbook_the_author_may_already_hold(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    before = (root / WORKBOOK).read_bytes()
    with pytest.raises(RuntimeError, match="already exists"):
        ac.draw(root)
    assert (root / WORKBOOK).read_bytes() == before


def test_a_key_left_behind_also_stops_a_second_draw(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    (root / WORKBOOK).unlink()
    before = (root / "outputs/author_check_key.csv").read_bytes()
    with pytest.raises(RuntimeError, match="already exists"):
        ac.draw(root)
    assert (root / "outputs/author_check_key.csv").read_bytes() == before and not (root / WORKBOOK).exists()


def test_an_exclusion_that_is_not_a_full_text_one_is_refused_not_quietly_audited(tmp_path):
    root = make_root(tmp_path, exclusions=_exclusions().assign(stage="title_abstract"))
    with pytest.raises(ValueError, match="full_text"):
        ac.draw(root)
    assert not (root / WORKBOOK).exists()


def _refused(tmp_path, match, registered=False, **pools):
    root = make_root(tmp_path, **pools)
    with pytest.raises(ValueError, match=match):
        ac.draw(root, registered=registered)
    assert not list((root / "outputs").glob("author_check*")), "something was written although the draw was refused"


def test_pools_that_cannot_be_audited_stop_the_draw_and_write_nothing(tmp_path):
    rec = _records()
    _refused(tmp_path / "a", "unresolved", registered=True, records=rec.assign(level=["unresolved"] + ["molecule"] * (len(rec) - 1)))     # the registered reading refuses them
    _refused(tmp_path / "b", "unresolved", registered=True, records=rec.assign(active=["unresolved"] + list(rec["active"][1:])))
    _refused(tmp_path / "c", "no association records", records=rec.iloc[:0])                  # a header only
    _refused(tmp_path / "d", "no full-text exclusions", exclusions=_exclusions().iloc[:0])
    _refused(tmp_path / "e", "no auditable exclusions", exclusions=_exclusions().assign(reason="duplicate_text"))
    _refused(tmp_path / "f", "lacks the columns.*stage", exclusions=_exclusions().drop(columns="stage"))
    _refused(tmp_path / "g", "lacks the columns.*paper", exclusions=_exclusions().drop(columns="paper"))
    _refused(tmp_path / "h", "lacks the columns.*reason", exclusions=_exclusions().drop(columns="reason"))
    _refused(tmp_path / "i", "no paper key", exclusions=_exclusions().assign(paper=["  "] + [f"X{i}" for i in range(1, 48)]))


def test_a_key_value_the_author_could_not_choose_from_the_lists_stops_the_draw(tmp_path):
    rec = _records()
    _refused(tmp_path, "effect_measure", records=rec.assign(effect_measure="OR (adjusted)"))


def test_the_pool_is_filtered_to_auditable_reasons_and_says_how_many_it_left_out(tmp_path):
    root = make_root(tmp_path)
    records, pool, left_out = ac.load_pools(root)
    assert left_out == 24 and len(pool) == 24 and not set(pool["reason"]) & set(ac.NOT_AUDITABLE)
    assert set(ac.NOT_AUDITABLE) == {"duplicate_text", "not_obtained_text", "acute_poisoning", "poisoning_sequelae"}


def test_with_fewer_than_the_sample_size_the_author_checks_all_of_them(tmp_path):
    root = make_root(tmp_path, records=_records().iloc[:30], exclusions=_exclusions().iloc[:8])
    assert ac.draw(root) == {"records": 30, "exclusions": 4, "not_auditable": 4, "unresolved_left_out": 0, "held_records_left_out": 0, "held_papers_left_out": 0}
    assert ac.draw(make_root(tmp_path / "reg", records=_records().iloc[:30], exclusions=_exclusions().iloc[:8]), registered=True) == {"records": 30, "exclusions": 4, "not_auditable": 4}


# ---- the workbook is checked after it is written ---------------------------------------------------------------------------

def _break_write(monkeypatch, fault):
    real = ac.write_sample

    def broken(included, excluded, path, **kw):
        fault(real, included, excluded, path, kw)
    monkeypatch.setattr(ac, "write_sample", broken)


def _more_records(real, included, excluded, path, kw):
    real(pd.concat([included, included.assign(item=[1000 + i for i in range(len(included))], paper="Pextra")], ignore_index=True), excluded, path, **kw)


def _fewer_records(real, included, excluded, path, kw):
    real(included.iloc[1:], excluded, path, **kw)


def _more_exclusions(real, included, excluded, path, kw):
    real(included, pd.concat([excluded, excluded.assign(item=[2000 + i for i in range(len(excluded))], paper="Xextra")], ignore_index=True), path, **kw)


def _a_record_swapped_for_another_paper(real, included, excluded, path, kw):
    real(included.assign(paper=["Pswapped"] + list(included["paper"][1:])), excluded, path, **kw)


def _an_exclusion_swapped_for_another_paper(real, included, excluded, path, kw):
    real(included, excluded.assign(paper=["Xswapped"] + list(excluded["paper"][1:])), path, **kw)


def _a_third_kind_of_row(real, included, excluded, path, kw):
    real(included, excluded, path, **kw)
    book = load_workbook(path)
    sheet = book["sample"]
    header = {c.value: c.column for c in sheet[1]}
    sheet.append([None] * len(header))
    sheet.cell(sheet.max_row, header["item"], 3000)
    sheet.cell(sheet.max_row, header["check_set"], "something_else")
    book.save(path)


def _audit_sheet_lies(real, included, excluded, path, kw):
    real(included, excluded, path, **{**kw, "seed": 28})


def _audit_sheet_counts_lie(real, included, excluded, path, kw):
    real(included, excluded, path, **kw)
    book = load_workbook(path)
    book["draw"]["B4"] = 59
    book.save(path)


@pytest.mark.parametrize("fault", [_more_records, _fewer_records, _more_exclusions, _a_record_swapped_for_another_paper,
                                   _an_exclusion_swapped_for_another_paper, _a_third_kind_of_row, _audit_sheet_lies,
                                   _audit_sheet_counts_lie],
                         ids=lambda f: f.__name__.strip("_"))
def test_a_workbook_that_is_not_what_was_drawn_is_removed_and_no_key_is_written(tmp_path, monkeypatch, fault):
    root = make_root(tmp_path)
    _break_write(monkeypatch, fault)
    with pytest.raises(RuntimeError, match="workbook"):
        ac.draw(root)
    assert not (root / WORKBOOK).exists() and not (root / "outputs/author_check_key.csv").exists()


def test_a_failure_while_writing_leaves_no_partial_workbook_to_block_the_next_run(tmp_path, monkeypatch):
    root = make_root(tmp_path)

    def dies_half_way(real, included, excluded, path, kw):
        Path(path).write_bytes(b"half a workbook")
        raise OSError("disk full")
    with monkeypatch.context() as m:
        _break_write(m, dies_half_way)
        with pytest.raises(OSError):
            ac.draw(root)
    assert not (root / WORKBOOK).exists()
    assert ac.draw(root)["records"] == 60                  # and the next run is not refused as 'already drawn'


# ---- what the author is given: vocabulary, dropdowns, text cells --------------------------------------------------------------

def test_the_lists_sheet_holds_every_closed_vocabulary_and_the_dropdowns_point_at_it(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    lists = _sheet(root / WORKBOOK, "lists")
    for field, allowed in ac.CLOSED_LISTS.items():
        assert [v for v in lists[field] if v] == list(allowed)
    assert {"ddt", "lindane", "n/a"} <= set(lists["molecule"]) and {"organophosphate", "n/a"} <= set(lists["class"])
    assert lists["rob_tier"].tolist()[:5] == ["1", "2", "3", "not_assessable", "checklist"]
    assert "none" in set(lists["effect_measure"]) and set(lists["direction"]) >= {"positive", "null", "inverse", "mixed", "not_reported"}
    sheet = load_workbook(root / WORKBOOK)["sample"]
    header = {c.value: c.column for c in sheet[1]}
    first_record = next(r for r in range(2, sheet.max_row + 1) if sheet.cell(r, header["check_set"]).value == "association_record")
    first_exclusion = next(r for r in range(2, sheet.max_row + 1) if sheet.cell(r, header["check_set"]).value == "full_text_exclusion")
    for number, field in enumerate(ac.CLOSED_LISTS, start=1):
        formula = f"=lists!${chr(64 + number)}$2:${chr(64 + number)}${len(ac.CLOSED_LISTS[field]) + 1}"
        style = "warning" if field == "molecule" else "stop"
        found = [v for v in sheet.data_validations.dataValidation if v.formula1 == formula]
        assert len(found) == 1, f"no dropdown for {field}"
        assert found[0].errorStyle == style
        assert sheet.cell(first_record, header[field]).coordinate in found[0].sqref, f"the {field} dropdown is not on the answer cells"
        assert sheet.cell(first_exclusion, header[field]).coordinate not in found[0].sqref
    verdict = [v for v in sheet.data_validations.dataValidation if v.formula1 == '"yes,no"']
    assert any(sheet.cell(first_exclusion, header["exclusion_correct"]).coordinate in v.sqref for v in verdict)


def test_every_answer_cell_is_formatted_as_text(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    sheet = load_workbook(root / WORKBOOK)["sample"]
    header = {c.value: c.column for c in sheet[1]}
    for name in [*AUTHOR_CHECK_FIELDS, "exclusion_correct"]:
        assert {sheet.cell(r, header[name]).number_format for r in range(2, sheet.max_row + 1)} == {"@"}, name


def test_the_instructions_state_the_conventions_the_key_follows(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    book = load_workbook(root / WORKBOOK)
    assert book.sheetnames[0] == "instructions"
    text = " ".join(r[0].value for r in book["instructions"].iter_rows() if r[0].value)
    assert "real check" not in text                           # an overstated claim about a check: the author calibrates effort by it
    assert "the outcome text shown on the same row gives most of this answer away" in text
    assert "checks the mapping from the outcome text to its group" in text
    for phrase in ("ddt", "checklist", "not_assessable", "write none", "ONLY field whose extracted value is shown", "yes if that text",
                   "not text", "OHAT tier", "n/a", "duplicate text", "title and abstract", "hide the internal record id", "gives most of this answer away"):
        assert phrase in text, phrase


# ---- the score -----------------------------------------------------------------------------------------------------------

def test_an_author_who_agrees_with_every_cell_scores_zero_and_no_redo(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    result = ac.score(root, answered(root, tmp_path))
    overall = result[result["scope"] == "overall"].iloc[0]
    assert overall["n_disagree"] == 0 and float(overall["rate"]) == 0.0 and not overall["redo"]
    assert not result["redo"].any()
    assert (root / "outputs/author_check_result.csv").exists()
    assert result.loc[result["scope"] == "exclusions", "n_disagree"].iloc[0] == 0
    assert len(pd.read_csv(root / "outputs/author_check_wrong_exclusions.csv")) == 0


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
    found = pd.read_csv(root / "outputs/author_check_disagreements.csv")
    assert len(found) == 8 and list(found.columns) == ["item", "record_id", "paper", "field", "key", "answer"]
    assert found["record_id"].str.contains(" | ", regex=False).all() and set(found["field"]) == {"direction"}


def test_the_outcome_is_a_verdict_and_a_no_is_a_disagreement_on_that_field(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def edit(sample, key):
        for i in list(_rows_of(sample, "association_record"))[:9]:
            sample.at[i, "outcome"] = "No"
    result = ac.score(root, answered(root, tmp_path, edit))
    fields = result[result["scope"] == "field"].set_index("name")
    assert fields.loc["outcome", "n_disagree"] == 9 and fields.loc[fields["redo"]].index.tolist() == ["outcome"]
    overall = result[result["scope"] == "overall"].iloc[0]
    assert overall["n_disagree"] == 0 and overall["rate"] == 0.0 and not overall["redo"]      # the verdict is not in the overall rate
    verdict = result[result["scope"] == "outcome_verdict"].iloc[0]
    assert (verdict["n_checked"], verdict["n_disagree"], verdict["redo"]) == (60, 9, True) and verdict["rate"] == pytest.approx(9 / 60)
    assert "verdict" in verdict["name"]
    found = pd.read_csv(root / "outputs/author_check_disagreements.csv")
    assert set(found["field"]) == {"outcome"} and len(found) == 9                            # still listed with the other disagreements


def test_an_overall_rate_above_5_percent_is_flagged_on_the_overall_row_and_every_field_with_errors_is_redone(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def edit(sample, key):
        for i in list(_rows_of(sample, "association_record"))[:4]:      # 4 records wrong in all 12 fields: 44 of 660 cells in the eleven compared
            for f in AUTHOR_CHECK_FIELDS:
                sample.at[i, f] = "something else"
    result = ac.score(root, answered(root, tmp_path, edit))
    overall = result[result["scope"] == "overall"].iloc[0]
    assert overall["n_disagree"] == 44 and overall["rate"] == pytest.approx(44 / 660) and overall["redo"]
    assert result.loc[(result["scope"] == "field") & result["redo"], "name"].tolist() == list(AUTHOR_CHECK_FIELDS)


ELEVEN = [f for f in AUTHOR_CHECK_FIELDS if f != "outcome"]


def test_the_overall_rate_is_over_the_eleven_compared_fields_so_the_verdict_cannot_dilute_it(tmp_path):
    """The plan makes the overall rate a decision input (strictly above 5% and no field qualifying: every field with a disagreement is redone).
    One of the twelve cells per record is the outcome verdict, whose key is always `yes`; pooled, it would pull 11 errors in 209 cells
    (5.26%) down to 11 in 228 (4.82%) and the redo would not happen. 19 records, so that no field reaches the floor of 20 applicable."""
    root = make_root(tmp_path, records=_records().iloc[:19])
    ac.draw(root)

    def edit(sample, key):
        rows = _rows_of(sample, "association_record")
        for j, f in enumerate(ELEVEN):              # one error in each compared field, each on a different record
            sample.at[rows[j], f] = "something else"
    result = ac.score(root, answered(root, tmp_path, edit))
    assert 11 / 228 <= 0.05 < 11 / 209                                            # the old denominator would not have fired
    overall = result[result["scope"] == "overall"].iloc[0]
    assert (overall["n_checked"], overall["n_disagree"]) == (19, 11) and overall["rate"] == pytest.approx(11 / 209) and overall["redo"]
    assert "eleven" in overall["name"] and "outcome" in overall["name"]
    fields = result[result["scope"] == "field"].set_index("name")
    assert sorted(fields.index[fields["redo"]]) == sorted(ELEVEN)                  # the fallback: every field with a disagreement
    assert not fields.loc["outcome", "redo"] and fields["n_applicable"].max() < MIN_APPLICABLE


def test_when_the_overall_rate_fires_every_field_with_a_disagreement_is_redone_outcome_included(tmp_path):
    """The plan: "every field with at least one disagreement is redone" is all twelve. The overall rate is computed on eleven (the verdict would
    dilute it) but the remedy is not: an author who answered no on an outcome has registered a real disagreement."""
    root = make_root(tmp_path, records=_records().iloc[:19])
    ac.draw(root)

    def edit(sample, key):
        rows = _rows_of(sample, "association_record")
        for j, f in enumerate(ELEVEN):
            sample.at[rows[j], f] = "something else"
        sample.at[rows[12], "outcome"] = "no"                     # one verdict disagreement, in 19 records: under the floor of 20 on its own
    result = ac.score(root, answered(root, tmp_path, edit))
    overall = result[result["scope"] == "overall"].iloc[0]
    assert (overall["n_disagree"], overall["redo"]) == (11, True)                      # the eleven drive it; the verdict is not in it
    fields = result[result["scope"] == "field"].set_index("name")
    assert fields.loc["outcome", "n_applicable"] < MIN_APPLICABLE and fields.loc["outcome", "n_disagree"] == 1
    assert sorted(fields.index[fields["redo"]]) == sorted(AUTHOR_CHECK_FIELDS)         # all twelve, outcome included
    assert result.loc[result["scope"] == "outcome_verdict", "redo"].iloc[0]


def test_an_outcome_disagreement_alone_does_not_fire_the_overall_fallback(tmp_path):
    root = make_root(tmp_path, records=_records().iloc[:19])
    ac.draw(root)

    def edit(sample, key):
        sample.at[_rows_of(sample, "association_record")[0], "outcome"] = "no"
    result = ac.score(root, answered(root, tmp_path, edit))
    assert not result["redo"].any()                      # one verdict in 19 records: no field qualifies, the overall (eleven fields) is 0


def test_a_field_that_applies_to_fewer_than_20_sampled_records_is_reported_but_does_not_trigger_a_redo(tmp_path):
    rec = _records()
    rec["level"] = ["molecule" if i % 10 == 0 else "class" for i in range(len(rec))]
    rec["active"] = ["" if lv == "class" else ACTIVES[i % len(ACTIVES)] for i, lv in enumerate(rec["level"])]
    root = make_root(tmp_path, records=rec)
    ac.draw(root)

    def edit(sample, key):
        i = [j for j in _rows_of(sample, "association_record") if key.at[sample.at[j, "item"], "molecule"] != NOT_APPLICABLE][0]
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


def test_wrong_exclusions_are_named_with_their_reason_but_carry_no_rate_and_no_redo(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    key = _key(root).set_index("item")
    ex = key[key["check_set"] == "full_text_exclusion"]
    first_of = ex.groupby("reason").head(1)                    # one paper from each of two different reasons are judged wrongly excluded
    two = list(first_of.index[:2])
    assert len(two) == 2 and key.loc[two[0], "reason"] != key.loc[two[1], "reason"]

    def edit(sample, key_):
        for i in sample.index[sample["item"].isin(two)]:
            sample.at[i, "exclusion_correct"] = "No"
    result = ac.score(root, answered(root, tmp_path, edit))
    exclusions = result[result["scope"] == "exclusions"].iloc[0]
    assert (exclusions["n_checked"], exclusions["n_disagree"]) == (20, 2) and pd.isna(exclusions["rate"])
    assert not exclusions["redo"]
    assert float(result.loc[result["scope"] == "overall", "rate"].iloc[0]) == 0.0
    assert not result["redo"].any()
    wrong = pd.read_csv(root / "outputs/author_check_wrong_exclusions.csv", dtype=str)
    assert list(wrong.columns) == ["item", "paper", "reason"]
    assert dict(zip(wrong["item"], wrong["paper"])) == {i: key.at[i, "paper"] for i in two}
    assert dict(zip(wrong["item"], wrong["reason"])) == {i: key.at[i, "reason"] for i in two}
    # the reason mix is the ATTRIBUTION, reason by reason: how many drawn papers carry each reason and which reason the two wrong ones carry
    mix = result[result["scope"] == "exclusion_reason"].set_index("name")
    assert mix["n_checked"].to_dict() == ex.groupby("reason").size().to_dict()
    assert mix["n_disagree"].to_dict() == {r: int(r in {key.at[i, "reason"] for i in two}) for r in ex["reason"].unique()}
    assert set(mix.index) <= set(REASONS) - set(ac.NOT_AUDITABLE)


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


def test_a_record_of_only_spaces_is_unanswered_too(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def edit(sample, key):
        i = _rows_of(sample, "association_record")[4]
        for f in AUTHOR_CHECK_FIELDS:
            sample.at[i, f] = "  "
    with pytest.raises(ValueError, match="no answer"):
        ac.score(root, answered(root, tmp_path, edit))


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


def test_the_excluded_papers_in_the_returned_workbook_must_be_the_ones_drawn(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def swap(sample, key):
        sample.at[_rows_of(sample, "full_text_exclusion")[0], "item"] = "90"

    def twice(sample, key):
        rows = _rows_of(sample, "full_text_exclusion")
        sample.at[rows[1], "item"] = sample.at[rows[0], "item"]
    for edit in (swap, twice):
        with pytest.raises(ValueError, match="not the ones drawn|not drawn|changed"):
            ac.score(root, answered(root, tmp_path, edit))


def test_a_returned_workbook_missing_a_drawn_exclusion_is_refused(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def drop(sample, key):
        sample.drop(index=_rows_of(sample, "full_text_exclusion")[0], inplace=True)
    with pytest.raises(ValueError, match="not the ones drawn"):
        ac.score(root, answered(root, tmp_path, drop))


def test_a_returned_workbook_with_an_item_not_drawn_a_changed_paper_or_a_missing_record_is_refused(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def swap(sample, key):
        sample.at[_rows_of(sample, "association_record")[0], "item"] = "999"

    def relabel(sample, key):
        sample.at[_rows_of(sample, "association_record")[0], "paper"] = "another paper"

    def drop(sample, key):
        sample.drop(index=_rows_of(sample, "association_record")[0], inplace=True)
    for edit, match in ((swap, "not drawn"), (relabel, "changed"), (drop, "no answer")):
        with pytest.raises(ValueError, match=match):
            ac.score(root, answered(root, tmp_path, edit))


def test_a_returned_workbook_with_an_unknown_check_set_or_a_missing_column_is_refused(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def odd(sample, key):
        sample.at[_rows_of(sample, "association_record")[0], "check_set"] = "association"

    def lost(sample, key):
        sample.drop(columns=["direction"], inplace=True)
    with pytest.raises(ValueError, match="check_set values"):
        ac.score(root, answered(root, tmp_path, odd))
    with pytest.raises(ValueError, match="lacks columns.*direction"):
        ac.score(root, answered(root, tmp_path, lost))
    with pytest.raises(ValueError, match="no `sample` sheet"):
        other = tmp_path / "other.xlsx"
        pd.DataFrame({"a": [1]}).to_excel(other, sheet_name="elsewhere", index=False)
        ac.score(root, other, registered=True)


def test_a_returned_workbook_that_does_not_exist_is_refused_with_a_message(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    with pytest.raises(ValueError, match="is missing"):
        ac.score(root, tmp_path / "nothing.xlsx")


@pytest.mark.parametrize("value", [datetime.datetime(2026, 10, 20), 1.8, 2, True], ids=["date", "float", "int", "bool"])
def test_an_answer_cell_that_is_not_text_is_refused_and_named_not_scored(tmp_path, value):
    """Excel turns a typed date or number into a non-text cell; read through pandas it would come back as '2026-10-20 00:00:00' or '2'
    and be scored as a disagreement with nothing flagged."""
    root = make_root(tmp_path)
    ac.draw(root)
    path = answered(root, tmp_path)
    item = _sheet(path).loc[lambda f: f["check_set"] == "association_record", "item"].iloc[3]
    tamper(path, item, "comparison", value)
    with pytest.raises(ValueError, match=r"not text.*\(comparison\)|\(comparison\).*not text"):
        ac.score(root, path)
    assert not (root / "outputs/author_check_result.csv").exists()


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


def test_the_command_line_summary_names_the_wrong_exclusions(tmp_path, capsys, monkeypatch):
    root = make_root(tmp_path)
    ac.draw(root)

    def edit(sample, key):
        sample.at[_rows_of(sample, "full_text_exclusion")[0], "exclusion_correct"] = "no"
    path = answered(root, tmp_path, edit)
    monkeypatch.setattr(ac, "ROOT", root)
    ac.main(["score", str(path)])
    out = capsys.readouterr().out
    assert "1 of 20 excluded papers judged wrongly excluded" in out and "author_check_wrong_exclusions.csv" in out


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
