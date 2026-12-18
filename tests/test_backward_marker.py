"""Phase 2, Task 15 fix round 1, finding 2: the one backward record with no title, year, PMID or DOI is marked in code, has its
own computed row in the log, and is refused by name at retrieval (a search or join on an empty title matches anything)."""
import importlib
import json

import pandas as pd
import pytest

from pem import backward

arm = importlib.import_module("14_backward_arm")
fulltext = importlib.import_module("06_fulltext")
test_arm = importlib.import_module("test_backward_arm")  # the tiny world of the arm tests


def test_only_a_record_with_no_title_year_pmid_or_doi_is_wholly_empty():
    empty = {"key": "title::", "pmid": "", "doi": "", "title": "", "year": ""}
    assert backward.has_no_metadata(empty)
    for given in ({"title": "A title"}, {"year": "1950"}, {"pmid": "1"}, {"doi": "10.1/x"}):
        assert not backward.has_no_metadata({**empty, **given})
    assert not backward.has_no_metadata({"key": "title:abc:1950", "pmid": "", "doi": "", "title": "Abc", "year": "1950"})


def test_an_untitled_title_key_is_recognised_from_the_key_alone():
    assert backward.is_untitled_key("title::") and backward.is_untitled_key("title::1950")
    assert not backward.is_untitled_key("title:abc:1950") and not backward.is_untitled_key("pmid:1")


def test_retrieval_refuses_the_empty_record_by_name_and_does_not_search_on_an_empty_title():
    with pytest.raises(backward.UnretrievableRecord, match="title::"):
        backward.refuse_if_unretrievable({"key": "title::", "pmid": "", "doi": "", "title": "", "year": ""})
    assert backward.refuse_if_unretrievable({"key": "title:abc:1950", "title": "Abc"}) is None
    for title in ("", "   ", None):
        with pytest.raises(backward.UnretrievableRecord, match="empty title"):
            backward.title_query({"key": "title:x:", "title": title})
    assert backward.title_query({"key": "title:x:", "title": "  A title "}) == "A title"


@pytest.mark.parametrize("empty,counts", [(True, ("1", "0")), (False, ("0", "1"))])
def test_the_log_splits_the_no_identifier_records_into_wholly_empty_and_title_only(tmp_path, empty, counts):
    root, scratch, expected = test_arm._full(tmp_path)
    # R0002 (no identifiers) is kept by pass 2 as well; it is either wholly empty or has a title
    path = scratch / "data_raw" / "screening" / "decisions" / "pass2" / "B01.csv"
    pd.DataFrame([["R0001", "exclude", "review"], ["R0002", "include", ""]], columns=["id", "decision", "reason"]).to_csv(path, index=False)
    if empty:
        records = pd.read_csv(scratch / "data" / "search" / "records.csv", dtype=str, keep_default_na=False)
        records.loc[1, ["key", "title", "year"]] = ["title::", "", ""]
        records.to_csv(scratch / "data" / "search" / "records.csv", index=False)
        index = pd.read_csv(scratch / "data" / "screening" / "batch_index.csv", dtype=str, keep_default_na=False)
        index.loc[index["key"] == "title:noids", "key"] = "title::"
        index.to_csv(scratch / "data" / "screening" / "batch_index.csv", index=False)
    expected = {**expected, "kept": 2, "kept_by_pass2_only": 1}
    arm.build(scratch, root, expected=expected)
    log = pd.read_csv(root / "outputs" / "backward_log.csv", dtype=str).set_index("stage")["count"].to_dict()
    assert (log["kept_without_any_metadata"], log["kept_no_identifier_with_title"]) == counts


def _repo_with_the_empty_record(tmp_path):
    for sub in ("data/screening", "data/search", "data_raw/search", "data_raw/fulltext/author"):
        (tmp_path / sub).mkdir(parents=True)
    pd.DataFrame({"key": ["title::"], "batch_id": ["R0001"], "route": "full_text"}).to_csv(
        tmp_path / "data/screening/ta_kept.csv", index=False)
    pd.DataFrame([{"key": "title::", "pmid": "", "doi": "", "pmcid": "", "title": "", "year": "", "journal": "", "language": "",
                   "pub_types": "", "sources": "backward"}]).to_csv(tmp_path / "data/search/records.csv", index=False)
    (tmp_path / "data_raw/search/records.jsonl").write_text(json.dumps({"key": "title::", "abstract": ""}) + "\n", encoding="utf-8")
    # a file an author might drop in under the name the key is sanitised to must not be taken for this record's paper
    (tmp_path / "data_raw/fulltext/author/title_.pdf").write_bytes(b"%PDF-not-this-paper")
    return tmp_path


def test_the_full_text_runner_refuses_the_empty_record_by_name_without_asking_any_service(tmp_path, caplog):
    root = _repo_with_the_empty_record(tmp_path)
    calls = []

    def get(url):
        calls.append(url)
        raise AssertionError("no service may be asked about a record with no title, year, PMID or DOI")

    counts = fulltext.run(get, lambda u: b"", root)
    assert calls == [] and counts["not_obtained_text"] == 1 and counts["retrieval_failed"] == 0
    row = pd.read_csv(root / "data/fulltext/status.csv", dtype=str, keep_default_na=False).iloc[0]
    assert (row["key"], row["fulltext_status"], row["source"]) == ("title::", "not_obtained_text", "refused_no_metadata")
