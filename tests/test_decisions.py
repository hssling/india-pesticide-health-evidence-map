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
REAL = Path(__file__).resolve().parents[1]
INPUTS = ["data/extraction/records_combined.csv", "data/extraction/exclusions_combined.csv", "data/extraction/paper_status_combined.csv",
          "data/extraction/eligibility_overrides.csv", "data/extraction/eligibility_overrides_backward.csv", "data/extraction/eligibility_overrides_provisional.csv",
          "data/extraction/provisional_backward.csv", "outputs/population_union_author_check.csv", "data/verification/direction_recheck.csv"]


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
    assert d["kind"].value_counts().to_dict() == {"hold_backward": 16, "population_group": 11, "direction": 6, "unresolved_name": 3, "eligibility_registered": 2}
    assert list(d.columns) == dec.DECISION_COLUMNS and d["decision_id"].tolist() == [f"D{i:03d}" for i in range(1, 39)]
    assert d["question"].str.strip().ne("").all() and (d["author_answer"] == "").all() and d["question"].str.len().max() < 1000
    for kind, rel in dec.FILES.items():
        assert set(d.loc[d["kind"] == kind, "from_file"]) <= {rel} | {f"data/extraction/{p.name}" for p in (REAL / "data/extraction").glob("eligibility_overrides*.csv")}
    # (a) the provisional eligibility rows of the registered round: at least the two the brief names, and exactly the table's own listing
    a = set(d.loc[d["kind"] == "eligibility_registered", "record"])
    assert {"pmid:20565773", "pmid:25647813"} <= a and a == set(provisional_rows(rec09.EXCLUSION_CODES, REAL)["paper"])
    q = d[d["record"] == "pmid:25647813"]["question"].iloc[0]
    assert "retracted" in q and "keep_excluded" in q                       # the paper is retracted: the question says so
    # (b) the arm's 16 provisional holds
    assert set(d.loc[d["kind"] == "hold_backward", "record"]) == set(read("data/extraction/provisional_backward.csv")["paper"])
    # (c) the 11 multi-paper groups
    assert set(d.loc[d["kind"] == "population_group", "record"]) == set(read("outputs/population_union_author_check.csv")["group"])
    # (d) the 3 unresolved records
    records = read("data/extraction/records_combined.csv")
    assert set(d.loc[d["kind"] == "unresolved_name", "record"]) == set(records.loc[records["level"] == "unresolved", "record_id"])
    # (e) the five pmid:30575301 rows and pmid:21584215, and no other row of the re-check
    e = d.loc[d["kind"] == "direction", "record"].tolist()
    assert sorted(e) == sorted([r for r in read("data/verification/direction_recheck.csv")["record_id"] if r.startswith(("pmid:30575301 |", "pmid:21584215 |"))])
    assert len(e) == 6 and sum(r.startswith("pmid:30575301") for r in e) == 5


def test_the_closed_lists_are_the_ones_the_brief_names():
    assert dec.CHOICES == {"eligibility_registered": ("keep_excluded", "include"), "hold_backward": ("keep_excluded", "include"), "population_group": ("confirm", "split"),
                           "unresolved_name": None, "direction": ("not_reported", "inverse", "positive", "null", "mixed")}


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
    assert counts["unresolved_left_out"] == 3 and counts["held_records_left_out"] == 7 and counts["held_papers_left_out"] == 17          # 16 arm holds + pmid:20565773; pmid:25647813 is retracted, not an exclusion
    key = pd.read_csv(root / "outputs/author_check_key.csv", dtype=str, keep_default_na=False)
    held = dec.held_back(root)
    assert not set(key["record_id"]) & (held["records"] | held["papers"]) and not set(key["paper"]) & (held["papers"] | held["direction_papers"])
    records = read("data/extraction/records_combined.csv")
    layers = key[key["check_set"] == "association_record"].merge(records[["record_id", "layer"]], on="record_id")
    assert len(layers) == 60 and layers["layer_x"].eq(layers["layer_y"]).all()
    # the decisions sheet is there, with all 38, and shows the sample sheet's items nothing: no sample record id or paper appears in it
    d = _sheet(root / WORKBOOK, "decisions")
    assert len(d) == 38
    own = d[d["kind"] != "population_group"]                  # a population-group question names papers by key only (and the sizes they list): no author-check field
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
    assert list(got.columns) == ["decision_id", "record", "kind", "answer", "note", "status"] and len(got) == 4
    assert dict(zip(got["kind"], got["answer"])) == {"eligibility_registered": "keep_excluded", "hold_backward": "keep_excluded", "population_group": "confirm", "direction": "not_reported"}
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
    assert (got["status"] == "answered").sum() == 3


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
