"""Task 31 (DEV-27): the `decisions` sheet of the author-check workbook, its scoring, and that the sample stays blind (DEV-11)."""
import importlib
import shutil
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook
from test_author_check_runner import WORKBOOK, _records, _sheet, answered, make_root

from pem import decisions as dec
from pem.eligibilityoverride import provisional_rows

ac = importlib.import_module("13_author_check")
rec09 = importlib.import_module("09_reconcile")
# DEV-29 (Task 32): the author's answers are applied to the live tables, so the decisions sheet can no longer be rebuilt from them. These tests read the committed inputs AS THE DRAW SAW THEM
# (commit 50e27d6, the scored workbook's parent), kept under tests/fixtures/draw_inputs/: the sheet that was issued, and the sample drawn beside it, are frozen with them.
REAL = Path(__file__).resolve().parent / "fixtures" / "draw_inputs"
INPUTS = ["data/extraction/records_combined.csv", "data/extraction/exclusions_combined.csv", "data/extraction/paper_status_combined.csv",
          "data/extraction/eligibility_overrides.csv", "data/extraction/eligibility_overrides_backward.csv", "data/extraction/eligibility_overrides_provisional.csv",
          "data/extraction/provisional_backward.csv", "outputs/population_union_author_check.csv", "data/verification/direction_recheck.csv", "data/extraction/author_hold_informational.csv"]


def real_copy(tmp_path) -> Path:
    """A scratch repository holding the committed inputs of the real draw (never the live tree)."""
    root = tmp_path / "real"
    for rel in INPUTS:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REAL / rel, root / rel)
    return root


def read(rel):
    return pd.read_csv(REAL / rel, dtype=str, keep_default_na=False)


# ---- the five kinds, from the committed files ---------------------------------------------------------------------------

def test_the_real_decisions_are_the_five_kinds_each_from_its_committed_file():
    d = dec.build_decisions(REAL)
    assert d["kind"].value_counts().to_dict() == {"hold_backward": 16, "population_group": 11, "direction": 6, "kept_apart": 5, "eligibility_registered": 1, "design_groups": 1, "comparison_flag": 1}
    assert list(d.columns) == dec.DECISION_COLUMNS and d["decision_id"].tolist() == [f"D{i:03d}" for i in range(1, 42)]
    assert d["question"].str.strip().ne("").all() and (d["author_answer"] == "").all() and d["question"].str.len().max() < 1000
    for kind, rel in dec.FILES.items():
        assert set(d.loc[d["kind"] == kind, "from_file"]) <= {rel} | {f"data/extraction/{p.name}" for p in (REAL / "data/extraction").glob("eligibility_overrides*.csv")}
    # (a) the provisional eligibility rows of the registered round, less the retracted paper (a retraction keeps it out whatever the answer: final review M-2)
    a = set(d.loc[d["kind"] == "eligibility_registered", "record"])
    assert a == {"pmid:20565773"} and a == set(provisional_rows(rec09.EXCLUSION_CODES, REAL)["paper"]) - {"pmid:25647813"}
    assert "pmid:25647813" not in set(d["record"])
    # (b) the arm's 16 provisional holds
    assert set(d.loc[d["kind"] == "hold_backward", "record"]) == set(read("data/extraction/provisional_backward.csv")["paper"])
    # (c) the 11 multi-paper groups
    assert set(d.loc[d["kind"] == "population_group", "record"]) == set(read("outputs/population_union_author_check.csv")["group"])
    # (d) the unresolved records: none since DEV-28 placed the three names by DEV-13's rules
    records = read("data/extraction/records_combined.csv")
    assert set(d.loc[d["kind"] == "unresolved_name", "record"]) == set(records.loc[records["level"] == "unresolved", "record_id"]) == set()
    # (e) the five pmid:30575301 rows and pmid:21584215, and no other row of the re-check
    e = d.loc[d["kind"] == "direction", "record"].tolist()
    assert sorted(e) == sorted([r for r in read("data/verification/direction_recheck.csv")["record_id"] if r.startswith(("pmid:30575301 |", "pmid:21584215 |"))])
    assert len(e) == 6 and sum(r.startswith("pmid:30575301") for r in e) == 5


def test_the_closed_lists_are_the_ones_the_brief_names():
    assert dec.CHOICES["eligibility_registered"] == ("keep_excluded", "include") and dec.CHOICES["population_group"] == ("confirm", "split")
    assert dec.CHOICES["kept_apart"] == ("keep_apart", "merge") and dec.CHOICES["design_groups"] == dec.CHOICES["comparison_flag"] == ("accept", "veto")
    assert dec.CHOICES["unresolved_name"] is None and dec.CHOICES["direction"] == ("not_reported", "inverse", "positive", "null", "mixed")
    assert tuple(dec.CHOICES) == dec.KINDS and set(dec.APPLIED_TO) == set(dec.KINDS)          # every kind says where its answer is applied (M-10)


def test_a_held_paper_is_answered_with_a_frozen_reason_code_so_a_kept_exclusion_publishes_one():
    """Final review I-4(b): the arm's holds carry the non-frozen reason `insufficient_information`; `keep_excluded` alone would publish it. The answer list now carries the reason."""
    assert dec.CHOICES["hold_backward"] == ("include", *(f"exclude_{c}" for c in dec.HOLD_REASONS)) and "keep_excluded" not in dec.CHOICES["hold_backward"]
    codes = set(rec09.EXCLUSION_CODES) - {"duplicate_text", "not_obtained_text"}
    assert set(dec.HOLD_REASONS) == codes                                   # exactly the frozen codes of the plan, none of them a word beyond it
    assert "insufficient_information" not in " ".join(dec.CHOICES["hold_backward"])
    q = dec.build_decisions(REAL)
    holds = q[q["kind"] == "hold_backward"]
    assert len(holds) == 16 and holds["question"].str.contains("exclude_<code>").all() and holds["question"].str.contains("exclude_not_india").all()
    assert not holds["question"].str.contains("Answer keep_excluded").any()


def test_the_question_about_a_collapsed_record_names_the_group_answer_it_depends_on():
    """Final review I-4(a): pmid:21584215's record is not in the combined set (DEV-7 collapsed it into pmid:21461159's), so D033's answer has a target only if the group is split."""
    d = dec.build_decisions(REAL)
    records = read("data/extraction/records_combined.csv")
    row = d[d["record"] == "pmid:21584215 | pesticides | other_solid_cancer"].iloc[0]
    assert row["record"] not in set(records["record_id"])
    group = d[(d["kind"] == "population_group") & (d["record"] == "G004")].iloc[0]
    assert f"Answer this question only if you answer split to {group['decision_id']}" in row["question"] and "pmid:21461159" in group["question"]
    others = d[(d["kind"] == "direction") & (d["record"] != row["record"])]
    assert len(others) == 5 and not others["question"].str.contains("Answer this question only if").any()      # the five pmid:30575301 records are in the set


def test_a_conditional_question_is_not_applicable_when_its_group_is_confirmed_and_missing_when_it_is_split_and_blank(tmp_path):
    d = dec.build_decisions(REAL)
    cond = d[d["question"].str.contains("Answer this question only if")].iloc[0]
    group_id = cond["question"].split("only if you answer split to ")[1][:4]
    for group_answer, status in (("confirm", "not_applicable"), ("split", "missing")):
        returned = d.copy()
        returned.loc[returned["decision_id"] == group_id, "author_answer"] = group_answer
        got = dec.read_answers(d, returned).set_index("decision_id")
        assert got.at[cond["decision_id"], "status"] == status
    returned = d.copy()                                                      # group blank too: the conditional is simply missing
    assert dec.read_answers(d, returned).set_index("decision_id").at[cond["decision_id"], "status"] == "missing"


def test_the_near_misses_the_controller_ruled_into_the_hold_are_asked_incl_the_preprint_twin_and_the_design_and_comparison_flags():
    """Final review I-4(c) and I-3: informational rows the author may veto; the twin is counted as two studies until answered."""
    d = dec.build_decisions(REAL)
    k = d[d["kind"] == "kept_apart"]
    twin = k[k["record"] == "preprint_twin"].iloc[0]
    assert "doi:10.21203/rs.3.rs-1341633/v1" in twin["question"] and "pmid:37322018" in twin["question"] and "SEPARATE studies" in twin["question"]
    status = read("data/extraction/paper_status_combined.csv").set_index("paper")
    assert status.at["doi:10.21203/rs.3.rs-1341633/v1", "study_id"] != status.at["pmid:37322018", "study_id"]          # kept as two studies: not merged by the pipeline
    s118 = d[d["kind"] == "design_groups"].iloc[0]
    assert "pmid:38019237" in s118["question"] and "pmid:39436919" in s118["question"] and "cross-sectional" in s118["question"]
    flag = d[d["kind"] == "comparison_flag"].iloc[0]
    assert "pmid:6470423" in flag["question"] and "baseline" in flag["question"]
    held = dec.held_back(REAL)
    recs = read("data/extraction/records_combined.csv")
    assert {"pmid:38019237", "pmid:39436919", "pmid:6470423"} <= held["direction_papers"]
    assert set(recs.loc[recs["paper"].isin(["pmid:38019237", "pmid:39436919", "pmid:6470423"]), "record_id"]) <= held["records"]      # the design and comparison fields are checked fields


def test_an_informational_row_that_no_longer_matches_the_combined_tables_is_refused(tmp_path):
    root = real_copy(tmp_path)
    path = root / dec.INFORMATIONAL
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    bad = table.copy()
    bad.loc[bad["item"] == "preprint_twin", "papers"] = "pmid:37322018; pmid:37322018"
    bad.to_csv(path, index=False, lineterminator="\n")
    with pytest.raises(ValueError, match="preprint_twin"):
        dec.build_decisions(root)
    bad = table.copy()
    bad.loc[bad["item"] == "comparison_flag_6470423", "papers"] = "pmid:000"
    bad.to_csv(path, index=False, lineterminator="\n")
    with pytest.raises(ValueError, match="not included papers"):
        dec.build_decisions(root)
    bad = table.copy()
    bad.loc[bad["item"] == "design_groups_s118", "papers"] = "pmid:38019237; pmid:6470423"
    bad.to_csv(path, index=False, lineterminator="\n")
    with pytest.raises(ValueError, match="design_groups_s118"):
        dec.build_decisions(root)


def test_a_retracted_paper_is_not_asked_about(tmp_path):
    """Final review M-2: pmid:25647813 is retracted and its row said a retraction keeps it out whatever the answer; the question has no effect, so it is not on the sheet."""
    d = dec.build_decisions(REAL)
    assert "pmid:25647813" not in set(d["record"])
    status = read("data/extraction/paper_status_combined.csv").set_index("paper")
    assert status.at["pmid:25647813", "status"] == "retracted"
    assert "pmid:25647813" in set(read("data/extraction/eligibility_overrides_provisional.csv")["paper"])        # the provisional row is still there; only the question is dropped


def test_a_flagged_ground_is_recognised_and_one_that_only_says_flagged_without_direction_is_not():
    assert dec._FLAGGED.search("a modelling choice; kept not_reported, flagged for the author check")
    assert dec._FLAGGED.search("authors' wording conflicts, flagged")
    assert not dec._FLAGGED.search("paired tests flagged without direction while correlation is null; the two readers' coding kept")


def test_a_missing_input_is_named(tmp_path):
    root = make_root(tmp_path)
    (root / "data/verification/direction_recheck.csv").unlink()
    with pytest.raises(ValueError, match="direction_recheck.csv is missing"):
        dec.build_decisions(root)


# ---- the draw on the real committed tables, in a scratch copy -------------------------------------------------------------

def test_the_real_draw_in_a_scratch_copy_is_60_and_20_with_the_decisions_left_out_and_the_sample_blind(tmp_path):
    root = real_copy(tmp_path)
    counts = ac.draw(root)
    assert (counts["records"], counts["exclusions"]) == (60, 20)
    assert counts["unresolved_left_out"] == 0 and counts["held_records_left_out"] == 21 and counts["held_papers_left_out"] == 17          # 16 arm holds + pmid:20565773; 7 direction records + the 14 of the design and comparison rows
    key = pd.read_csv(root / "outputs/author_check_key.csv", dtype=str, keep_default_na=False)
    held = dec.held_back(root)
    assert not set(key["record_id"]) & (held["records"] | held["papers"]) and not set(key["paper"]) & (held["papers"] | held["direction_papers"])
    records = read("data/extraction/records_combined.csv")
    layers = key[key["check_set"] == "association_record"].merge(records[["record_id", "layer"]], on="record_id")
    assert len(layers) == 60 and layers["layer_x"].eq(layers["layer_y"]).all()
    # the decisions sheet is there, with all 38, and shows the sample sheet's items nothing: no sample record id or paper appears in it
    d = _sheet(root / WORKBOOK, "decisions")
    assert len(d) == 41
    own = d[~d["kind"].isin(["population_group", "kept_apart"])]       # a population-group or kept-apart question names papers by key only (and the sizes they list): no author-check field
    text = " ".join(own["question"]) + " " + " ".join(own["record"])
    sample = _sheet(root / WORKBOOK, "sample")
    assert not any(p in text for p in sample["paper"] if p), "a sample paper is named on the decisions sheet"
    assert "decisions" in load_workbook(root / WORKBOOK).sheetnames
    assert set(sample.columns) >= set(ac.SAMPLE_COLUMNS) and "record_id" not in sample.columns        # the sample sheet is what it was: no record id


def test_the_draw_is_the_same_draw_as_the_registered_reading_makes_on_the_same_pool(tmp_path):
    """Leaving the decisions' records out is the only change: on a pool with nothing to leave out the combined draw is the registered draw, item for item."""
    a, b = make_root(tmp_path / "a"), make_root(tmp_path / "b")
    ac.draw(a)
    ac.draw(b, registered=True)
    ka = pd.read_csv(a / "outputs/author_check_key.csv", dtype=str, keep_default_na=False)
    kb = pd.read_csv(b / "outputs/author_check_key.csv", dtype=str, keep_default_na=False)
    assert ka.equals(kb)


def test_an_unresolved_record_is_left_out_of_the_pool_and_asked_about_on_the_decisions_sheet(tmp_path):
    rec = _records()
    rec.loc[0, ["level", "active", "pesticide_as_named"]] = ["unresolved", "", "Baytex-1000"]
    root = make_root(tmp_path, records=rec)
    counts = ac.draw(root)
    assert counts["unresolved_left_out"] == 1 and counts["records"] == 60
    key = pd.read_csv(root / "outputs/author_check_key.csv", dtype=str, keep_default_na=False)
    assert rec.loc[0, "record_id"] not in set(key["record_id"])
    d = _sheet(root / WORKBOOK, "decisions")
    row = d[d["kind"] == "unresolved_name"]
    assert len(row) == 1 and row["record"].iloc[0] == rec.loc[0, "record_id"] and "Baytex-1000" in row["question"].iloc[0]


def test_a_sample_item_that_is_also_a_decision_stops_the_draw_and_writes_nothing(tmp_path, monkeypatch):
    root = make_root(tmp_path)
    everything = set(_records()["record_id"])
    real = dec.held_back
    calls = []

    def sneaky(r):
        calls.append(1)
        held = real(r)
        return held if len(calls) == 1 else {**held, "records": everything}        # the pool saw nothing held; the blind guard sees every record held
    monkeypatch.setattr(ac.dec, "held_back", sneaky)
    with pytest.raises(RuntimeError, match="also the subject of a decision"):
        ac.draw(root)
    assert not (root / WORKBOOK).exists() and not (root / "outputs/author_check_key.csv").exists()


# ---- the sheet, its dropdowns and the scoring -----------------------------------------------------------------------------

def test_the_decisions_sheet_has_text_cells_dropdowns_and_lists(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    book = load_workbook(root / WORKBOOK)
    assert book.sheetnames[:3] == ["instructions", "sample", "decisions"]
    sheet = book["decisions"]
    header = {c.value: c.column for c in sheet[1]}
    assert list(header) == dec.DECISION_COLUMNS
    for r in range(2, sheet.max_row + 1):
        assert sheet.cell(r, header["author_answer"]).number_format == "@" and sheet.cell(r, header["author_note"]).number_format == "@"
    lists = _sheet(root / WORKBOOK, "lists")
    assert [v for v in lists["decision_eligibility"] if v] == ["keep_excluded", "include"] and [v for v in lists["decision_group"] if v] == ["confirm", "split"]
    assert [v for v in lists["decision_direction"] if v] == ["not_reported", "inverse", "positive", "null", "mixed"] and "unspecified" in set(lists["decision_name"])
    # each answer cell is under the dropdown of its own kind
    by_kind = {}
    for v in sheet.data_validations.dataValidation:
        by_kind[v.formula1] = v
    for r in range(2, sheet.max_row + 1):
        kind = sheet.cell(r, header["kind"]).value
        col = list(lists.columns).index(ac.DECISION_LIST_OF[kind]) + 1
        formula = f"=lists!${chr(64 + col)}$2:${chr(64 + col)}${len([x for x in lists[ac.DECISION_LIST_OF[kind]] if x]) + 1}"
        assert sheet.cell(r, header["author_answer"]).coordinate in by_kind[formula].sqref
    assert any("DECISIONS" in str(c.value) for c in book["instructions"]["A"])


def test_scoring_reads_the_decisions_and_writes_values_only(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    before = {p.name: p.read_bytes() for p in (root / "data").rglob("*") if p.is_file()}
    ac.score(root, answered(root, tmp_path))
    got = pd.read_csv(root / "outputs/author_decisions.csv", dtype=str, keep_default_na=False)
    assert list(got.columns) == ["decision_id", "record", "kind", "answer", "note", "status"] and len(got) == 5
    assert dict(zip(got["kind"], got["answer"])) == {"eligibility_registered": "keep_excluded", "hold_backward": "include", "population_group": "confirm", "kept_apart": "keep_apart", "direction": "not_reported"}
    assert set(got["status"]) == {"answered"}
    assert {p.name: p.read_bytes() for p in (root / "data").rglob("*") if p.is_file()} == before, "scoring applied something"


def test_a_missing_decision_is_reported_and_never_defaulted(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)

    def blank_one(decisions):
        decisions.loc[decisions["kind"] == "population_group", "author_answer"] = ""
    ac.score(root, answered(root, tmp_path, edit_decisions=blank_one))
    got = pd.read_csv(root / "outputs/author_decisions.csv", dtype=str, keep_default_na=False)
    row = got[got["kind"] == "population_group"].iloc[0]
    assert row["status"] == "missing" and row["answer"] == ""
    assert (got["status"] == "answered").sum() == 4


def test_a_returned_workbook_with_no_answers_at_all_scores_with_every_decision_missing(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    ac.score(root, answered(root, tmp_path, decisions_answered=False))
    got = pd.read_csv(root / "outputs/author_decisions.csv", dtype=str, keep_default_na=False)
    assert set(got["status"]) == {"missing"} and (got["answer"] == "").all()


@pytest.mark.parametrize("edit, match", [
    (lambda d: d.__setitem__("author_answer", d["author_answer"].where(d["kind"] != "direction", "maybe")), "outside their list"),
    (lambda d: d.__setitem__("author_answer", d["author_answer"].where(d["kind"] != "population_group", "include")), "outside their list"),
    (lambda d: d.drop(d.index[0], inplace=True), "not the one issued"),
    (lambda d: d.__setitem__("record", d["record"].where(d["kind"] != "hold_backward", "H999")), "not the one issued"),
])
def test_a_decision_sheet_that_is_not_the_one_issued_or_is_off_its_list_is_refused_and_nothing_is_written(tmp_path, edit, match):
    root = make_root(tmp_path)
    ac.draw(root)
    with pytest.raises(ValueError, match=match):
        ac.score(root, answered(root, tmp_path, edit_decisions=edit))
    assert not (root / "outputs/author_decisions.csv").exists() and not (root / "outputs/author_check_result.csv").exists()


def test_a_returned_workbook_without_the_decisions_sheet_is_refused(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    with pytest.raises(ValueError, match="no `decisions` sheet"):
        ac.score(root, answered(root, tmp_path, decisions_sheet=False))
    assert not (root / "outputs/author_check_result.csv").exists()


def test_a_decision_answer_that_is_not_text_is_refused(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root)
    path = answered(root, tmp_path)
    book = load_workbook(path)
    book["decisions"]["G2"] = 5            # column G is author_answer
    book.save(path)
    with pytest.raises(ValueError, match="not text"):
        ac.score(root, path)


def test_a_free_text_answer_is_taken_as_written_for_an_unresolved_name(tmp_path):
    rec = _records()
    rec.loc[0, ["level", "active", "pesticide_as_named"]] = ["unresolved", "", "Baytex-1000"]
    root = make_root(tmp_path, records=rec)
    ac.draw(root)

    def write_name(decisions):
        decisions.loc[decisions["kind"] == "unresolved_name", "author_answer"] = "fenthion (an OP; Baytex is a trade name)"
    ac.score(root, answered(root, tmp_path, edit_decisions=write_name))
    got = pd.read_csv(root / "outputs/author_decisions.csv", dtype=str, keep_default_na=False)
    assert got.loc[got["kind"] == "unresolved_name", "answer"].iloc[0] == "fenthion (an OP; Baytex is a trade name)"


def test_the_registered_reading_has_no_decisions_sheet_and_writes_no_decisions_file(tmp_path):
    root = make_root(tmp_path)
    ac.draw(root, registered=True)
    assert "decisions" not in load_workbook(root / WORKBOOK).sheetnames
    ac.score(root, _registered_answers(root, tmp_path), registered=True)
    assert not (root / "outputs/author_decisions.csv").exists()


def _registered_answers(root, tmp_path):
    sample, key = _sheet(root / WORKBOOK), pd.read_csv(root / "outputs/author_check_key.csv", dtype=str, keep_default_na=False).set_index("item")
    for i, row in sample.iterrows():
        if row["check_set"] == "association_record":
            for f in ac.AUTHOR_CHECK_FIELDS:
                sample.at[i, f] = key.at[row["item"], f]
        else:
            sample.at[i, "exclusion_correct"] = "yes"
    path = tmp_path / "reg.xlsx"
    with pd.ExcelWriter(path) as w:
        sample.to_excel(w, sheet_name="sample", index=False)
    return path
