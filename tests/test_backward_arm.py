"""Phase 2, Task 15: the backward-citation arm enters the pipeline as its own table (src/14_backward_arm.py).

The registered pool (data/search/records.csv) is never touched; the arm is the union of the two screening passes taken by
record id through the batch index, never by batch file."""
import hashlib
import importlib
from pathlib import Path

import pandas as pd
import pytest

arm = importlib.import_module("14_backward_arm")
COLUMNS = ["key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources"]
ROOT = Path(__file__).resolve().parents[1]


def _csv(path, rows, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=columns).to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


def _scratch(root, pass1, pass2, layout2=None):
    """A scratch root with R0001..R0004. `pass1`/`pass2` map id -> decision. Pass 2 puts the same ids into DIFFERENT batch
    files than pass 1 (R0001 and R0002 sit in B01 in pass 1 but in B02 in pass 2), which is what the real passes do."""
    ids = ["R0001", "R0002", "R0003", "R0004"]
    layout2 = layout2 or {"R0001": "B02", "R0002": "B02", "R0003": "B01", "R0004": "B01"}
    layout1 = {"R0001": "B01", "R0002": "B01", "R0003": "B02", "R0004": "B02"}
    index = [[i, f"pmid:{n}", f"{layout1[i]}.txt", "1"] for n, i in enumerate(ids, 1)]
    index += [[i, f"pmid:{n}", f"{layout2[i]}.txt", "2"] for n, i in enumerate(ids, 1)]
    _csv(root / "data" / "screening" / "batch_index.csv", index, ["batch_id", "key", "batch_file", "pass"])
    for number, decisions, layout in ((1, pass1, layout1), (2, pass2, layout2)):
        for batch in sorted(set(layout.values())):
            rows = [[i, decisions[i], "" if decisions[i] == "include" else "out_of_scope_outcome"]
                    for i in ids if layout[i] == batch]
            _csv(root / "data_raw" / "screening" / "decisions" / f"pass{number}" / f"{batch}.csv", rows,
                 ["id", "decision", "reason"])
    return ids


def test_the_backward_arm_is_the_union_of_the_two_passes_and_nothing_else(tmp_path):
    # R0001 kept by pass 1 alone, R0002 by pass 2 alone, R0003 by both, R0004 by neither
    _scratch(tmp_path, {"R0001": "include", "R0002": "exclude", "R0003": "include", "R0004": "exclude"},
             {"R0001": "exclude", "R0002": "include", "R0003": "include", "R0004": "exclude"})
    # a voided file that would keep R0004 must not count
    _csv(tmp_path / "data_raw" / "screening" / "decisions_void" / "pass1_B03.csv", [["R0004", "include", ""]],
         ["id", "decision", "reason"])
    assert set(arm.backward_kept(tmp_path)) == {"R0001", "R0002", "R0003"}
    assert arm.pass_split(tmp_path) == {"both": 1, "pass1_only": 1, "pass2_only": 1}


def test_a_pass_that_misses_a_record_or_decides_one_twice_is_refused(tmp_path):
    same = {"R0001": "include", "R0002": "exclude", "R0003": "exclude", "R0004": "exclude"}
    _scratch(tmp_path, same, same)
    path = tmp_path / "data_raw" / "screening" / "decisions" / "pass2" / "B01.csv"
    rows = pd.read_csv(path, dtype=str, keep_default_na=False)
    rows.iloc[:1].to_csv(path, index=False)  # drops one id from pass 2
    with pytest.raises(ValueError, match="missing"):
        arm.backward_kept(tmp_path)
    pd.concat([rows, rows.iloc[:1]]).to_csv(path, index=False)  # one id twice
    with pytest.raises(ValueError, match="twice"):
        arm.backward_kept(tmp_path)


def test_the_two_passes_must_map_an_id_to_the_same_key(tmp_path):
    same = {i: "include" for i in ("R0001", "R0002", "R0003", "R0004")}
    _scratch(tmp_path, same, same)
    path = tmp_path / "data" / "screening" / "batch_index.csv"
    index = pd.read_csv(path, dtype=str, keep_default_na=False)
    index.loc[(index["batch_id"] == "R0002") & (index["pass"] == "2"), "key"] = "pmid:999"
    index.to_csv(path, index=False)
    with pytest.raises(ValueError, match="R0002"):
        arm.backward_kept(tmp_path)


def test_a_stage_whose_count_differs_from_dev14_is_an_error_naming_both_numbers():
    with pytest.raises(RuntimeError, match=r"13,106.*13,107|13,107.*13,106"):
        arm.check_stage("unique_references", 13106, 13107)
    arm.check_stage("unique_references", 13107, 13107)


def _full(tmp_path):
    """A tiny but complete world: a repo root with the pool and provenance, and a scratch root with the screened arm."""
    root, scratch = tmp_path / "repo", tmp_path / "scratch"
    pool = [["pmid:1", "1", "10.1/a", "Pool one", "2000", "J", "eng", "", "Journal Article", "pubmed"],
            ["doi:10.1/b", "", "10.1/b", "Pool two", "2001", "J", "eng", "", "Journal Article", "europepmc"]]
    _csv(root / "data" / "search" / "records.csv", pool, COLUMNS)
    ref = ["source_key", "ref_id", "pmid", "doi", "year", "type", "countries", "india_signal", "title"]
    inc = [["pmid:77", "W1", "11", "https://doi.org/10.9/new1", "1990", "article", "IN", "india", "New one"],
           ["pmid:77", "W2", "1", "", "2000", "article", "IN", "india", "In the pool by PMID"],          # in the pool
           ["pmid:77", "W3", "", "https://doi.org/10.1/B", "2001", "article", "", "no_affiliation", "In pool by DOI"],
           ["pmid:77", "W4", "12", "", "1980", "article", "US", "foreign", "Foreign"],
           ["pmid:77", "W5", "", "", "1950", "article", "", "no_affiliation", "No ids"]]
    rev = [["pmid:88", "W1", "11", "https://doi.org/10.9/new1", "1990", "article", "IN", "india", "New one"],  # repeated
           ["pmid:88", "W6", "13", "", "1995", "article", "IN", "india", "Not topical"],
           ["pmid:99", "W7", "14", "", "1996", "article", "IN", "india", "From an irrelevant review"]]
    _csv(root / "data_raw" / "backward" / "refs_included.csv", inc, ref)
    _csv(root / "data_raw" / "backward" / "refs_reviews.csv", rev, ref)
    _csv(root / "data_raw" / "backward" / "review_relevance.csv",
         [["pmid:88", "01", "yes", "r"], ["pmid:99", "01", "no", "r"]], ["key", "pack", "relevant", "reason"])
    cand = [["W1", "11", "https://doi.org/10.9/new1", "1990", "article", "IN", "india", "openalex", "keep_topical", "New one"],
            ["W5", "", "", "1950", "article", "", "no_affiliation", "", "keep_no_abstract", "No ids"],
            ["W6", "13", "", "1995", "article", "IN", "india", "openalex", "drop_not_topical", "Not topical"]]
    _csv(root / "data_raw" / "backward" / "candidates.csv", cand,
         ["ref_id", "pmid", "doi", "year", "type", "countries", "india_signal", "abstract_source", "topical", "title"])
    # W7 comes only from an irrelevant review, so it is not in the 5 unique references
    arm_rows = [["pmid:11", "11", "10.9/new1", "New one", "1990", "", "", "", "article", "backward"],
                ["title:noids", "", "", "No ids", "1950", "", "", "", "article", "backward"]]
    _csv(scratch / "data" / "search" / "records.csv", arm_rows, COLUMNS)
    index = [["R0001", "pmid:11", "B01.txt", "1"], ["R0002", "title:noids", "B01.txt", "1"],
             ["R0001", "pmid:11", "B01.txt", "2"], ["R0002", "title:noids", "B01.txt", "2"]]
    _csv(scratch / "data" / "screening" / "batch_index.csv", index, ["batch_id", "key", "batch_file", "pass"])
    for number, rows in ((1, [["R0001", "include", ""], ["R0002", "exclude", "review"]]),
                         (2, [["R0001", "exclude", "review"], ["R0002", "exclude", "review"]])):
        _csv(scratch / "data_raw" / "screening" / "decisions" / f"pass{number}" / "B01.csv", rows, ["id", "decision", "reason"])
    # unique 5 (W1..W6 minus W7 = W1,W2,W3,W4,W5,W6 -> 6), country 5, new 3, screen 2, dedup 2, kept 1
    expected = {"unique_references": 6, "after_country_filter": 5, "new_not_in_pool": 3, "new_not_in_pool_india_linked": 2,
                "new_not_in_pool_no_affiliation": 1, "new_not_in_pool_no_metadata": 0, "to_screen": 2,
                "after_key_dedup": 2, "kept": 1, "kept_by_both": 0, "kept_by_pass1_only": 1, "kept_by_pass2_only": 0}
    return root, scratch, expected


def test_a_backward_record_is_never_written_into_the_registered_pool(tmp_path):
    root, scratch, expected = _full(tmp_path)
    pool = root / "data" / "search" / "records.csv"
    before = hashlib.sha256(pool.read_bytes()).hexdigest()
    table, log = arm.build(scratch, root, expected=expected)
    assert hashlib.sha256(pool.read_bytes()).hexdigest() == before  # byte for byte
    written = pd.read_csv(root / "data" / "search" / "records_backward.csv", dtype=str, keep_default_na=False)
    assert list(written.columns) == COLUMNS and list(written["key"]) == ["pmid:11"]
    assert set(written["sources"]) == {"backward"}
    assert not set(written["key"]) & set(pd.read_csv(pool, dtype=str, keep_default_na=False)["key"])
    assert dict(zip(log["stage"], log["count"])) == expected
    assert list(pd.read_csv(root / "outputs" / "backward_log.csv", dtype=str)["stage"]) == list(expected) + ["kept_without_any_metadata", "kept_no_identifier_with_title"]


def test_the_funnel_is_computed_from_the_data_and_a_wrong_figure_stops_the_build(tmp_path):
    root, scratch, expected = _full(tmp_path)
    with pytest.raises(RuntimeError, match=r"unique_references.*\b6\b.*\b7\b|unique_references.*\b7\b.*\b6\b"):
        arm.build(scratch, root, expected={**expected, "unique_references": 7})
    assert not (root / "data" / "search" / "records_backward.csv").exists()  # nothing written on an error


def test_an_arm_record_that_collides_with_the_pool_raises(tmp_path):
    root, scratch, expected = _full(tmp_path)
    for field, value in (("key", "pmid:1"), ("pmid", "1"), ("doi", "10.1/B")):
        pool = pd.read_csv(root / "data" / "search" / "records.csv", dtype=str, keep_default_na=False)
        records = pd.DataFrame([{**dict.fromkeys(COLUMNS, ""), "key": "pmid:11", "pmid": "11", "doi": "10.9/new1",
                                 field: value, "sources": "backward"}])
        with pytest.raises(RuntimeError, match="registered pool"):
            arm.assert_disjoint(records, pool)


def test_rebuilding_keeps_metadata_already_filled_and_refuses_a_changed_arm(tmp_path):
    root, scratch, expected = _full(tmp_path)
    arm.build(scratch, root, expected=expected)
    path = root / "data" / "search" / "records_backward.csv"
    filled = pd.read_csv(path, dtype=str, keep_default_na=False)
    filled.loc[0, "journal"] = "J Filled"
    filled.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    arm.build(scratch, root, expected=expected)
    assert pd.read_csv(path, dtype=str, keep_default_na=False).loc[0, "journal"] == "J Filled"
    filled.loc[0, "title"] = "A different title"
    filled.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    with pytest.raises(RuntimeError, match="differs"):
        arm.build(scratch, root, expected=expected)


def test_the_script_needs_its_scratch_root_argument(tmp_path):
    with pytest.raises(SystemExit):
        arm.main([])


def _arm_overlapping_the_pool(root, scratch, field, value):
    """Make the screened arm record R0001 share `field` with the registered pool record (key pmid:1, PMID 1, DOI 10.1/a-or-b).
    The funnel is not touched, so only the disjointness guard in `build` can catch it."""
    path = scratch / "data" / "search" / "records.csv"
    records = pd.read_csv(path, dtype=str, keep_default_na=False)
    old_key = records.loc[0, "key"]
    records.loc[0, field] = value
    records.to_csv(path, index=False)
    if field == "key":  # the batch index must follow the key, or the union would not find the record
        index_path = scratch / "data" / "screening" / "batch_index.csv"
        index = pd.read_csv(index_path, dtype=str, keep_default_na=False)
        index.loc[index["key"] == old_key, "key"] = value
        index.to_csv(index_path, index=False)


@pytest.mark.parametrize("field,value", [("key", "pmid:1"), ("pmid", "1"), ("doi", "10.1/B"), ("doi", "10.1/a")])
def test_build_refuses_an_arm_record_that_is_in_the_registered_pool_and_writes_nothing(tmp_path, field, value):
    root, scratch, expected = _full(tmp_path)
    _arm_overlapping_the_pool(root, scratch, field, value)
    with pytest.raises(RuntimeError, match=rf"share a {field} with the registered pool"):
        arm.build(scratch, root, expected=expected)
    assert not (root / "data" / "search" / "records_backward.csv").exists()
    assert not (root / "outputs" / "backward_log.csv").exists()


def test_the_india_signal_rows_describe_the_new_references_and_a_wrong_figure_stops_the_build(tmp_path):
    root, scratch, expected = _full(tmp_path)
    # 2 + 1 + 0 = 3 = new_not_in_pool, not the 5 that passed the country filter (two of those were already in the pool)
    assert sum(expected[k] for k in ("new_not_in_pool_india_linked", "new_not_in_pool_no_affiliation",
                                     "new_not_in_pool_no_metadata")) == expected["new_not_in_pool"]
    with pytest.raises(RuntimeError, match=r"new_not_in_pool_no_affiliation.*\b1\b.*\b2\b"):
        arm.build(scratch, root, expected={**expected, "new_not_in_pool_no_affiliation": 2})
