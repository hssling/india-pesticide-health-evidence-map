"""Phase 2, Task 15, step 6: the retraction check on the backward arm, through the code path 05_retractions.py uses.
A record with neither a PMID nor a DOI cannot be checked: it is `not_checked`, listed and counted, never `not_retracted`."""
import importlib
import json
import urllib.error

import pandas as pd

check = importlib.import_module("14c_backward_retractions")
COLUMNS = ["key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources"]
TODAY = "2026-12-19"


def _world(tmp_path):
    rows = [{"key": "pmid:1", "pmid": "1", "doi": ""}, {"key": "pmid:2", "pmid": "2", "doi": ""},
            {"key": "doi:10.1/c", "pmid": "", "doi": "10.1/c"}, {"key": "doi:10.1/d", "pmid": "", "doi": "10.1/d"},
            {"key": "title:x", "pmid": "", "doi": ""}, {"key": "title::", "pmid": "", "doi": ""}]
    table = pd.DataFrame([{**dict.fromkeys(COLUMNS, ""), "sources": "backward", **r} for r in rows], columns=COLUMNS)
    (tmp_path / "data" / "search").mkdir(parents=True)
    table.to_csv(tmp_path / "data" / "search" / "records_backward.csv", index=False)
    return tmp_path


def _pubmed(pmid, retracted=False):
    kinds = "<PublicationType UI=\"D1\">Journal Article</PublicationType>"
    if retracted:
        kinds += "<PublicationType UI=\"D016441\">Retracted Publication</PublicationType>"
    return (f"<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID Version=\"1\">{pmid}</PMID><Article><PublicationTypeList>"
            f"{kinds}</PublicationTypeList></Article></MedlineCitation></PubmedArticle></PubmedArticleSet>")


def get_factory(down=()):
    def get(url):
        if "efetch" in url:
            pmid = url.split("id=")[1]
            if pmid in down:
                raise TimeoutError("down")
            return _pubmed(pmid, retracted=pmid == "2")
        doi = url.split("/works/")[1].replace("%2F", "/")
        if doi in down:
            raise urllib.error.HTTPError(url, 503, "busy", None, None)
        return json.dumps({"message": {"DOI": doi, "type": "journal-article"}})
    return get


def _out(root):
    return pd.read_csv(root / "outputs" / "retractions_backward.csv", dtype=str, keep_default_na=False).set_index("key")


def test_records_with_neither_identifier_are_not_checked_and_never_not_retracted(tmp_path):
    root = _world(tmp_path)
    table = check.run(get_factory(), TODAY, root)
    out = _out(root)
    assert out.loc["pmid:1", "verdict"] == "not_retracted" and out.loc["pmid:2", "verdict"] == "retracted"
    assert out.loc["doi:10.1/c", "verdict"] == "not_retracted"
    for key in ("title:x", "title::"):
        assert out.loc[key, "verdict"] == "not_checked" and out.loc[key, "source"] == "no_identifier"
    assert list(table["key"]) == list(out.index)  # every record has a row, in the arm's order


def test_an_unreachable_service_is_unreachable_not_clean_and_a_retry_resolves_only_it(tmp_path):
    root = _world(tmp_path)
    check.run(get_factory(down=("1", "10.1/d")), TODAY, root)
    out = _out(root)
    assert out.loc["pmid:1", "verdict"] == out.loc["doi:10.1/d", "verdict"] == "unreachable"
    check.run(get_factory(), TODAY, root, retry_unreachable=True)
    out = _out(root)
    assert out.loc["pmid:1", "verdict"] == out.loc["doi:10.1/d", "verdict"] == "not_retracted"
    assert out.loc["title:x", "verdict"] == "not_checked" and out.loc["pmid:2", "verdict"] == "retracted"
    assert out.loc["pmid:1", "retry_round"] == "1" and out.loc["pmid:2", "retry_round"] == "0"


def test_the_counts_go_into_the_log_with_the_not_checked_records_counted(tmp_path):
    root = _world(tmp_path)
    check.run(get_factory(), TODAY, root)
    log = pd.read_csv(root / "outputs" / "backward_log.csv", dtype=str).set_index("stage")["count"].to_dict()
    assert log == {"retraction_retracted": "1", "retraction_not_retracted": "3", "retraction_unreachable": "0",
                   "retraction_not_checked": "2"}


def test_the_registered_pools_retraction_file_is_never_touched_and_a_second_run_does_nothing(tmp_path):
    root = _world(tmp_path)
    (root / "outputs").mkdir()
    pool = root / "outputs" / "retractions.csv"
    pool.write_bytes(b"key,verdict\npmid:9,not_retracted\n")
    check.run(get_factory(), TODAY, root)
    assert pool.read_bytes() == b"key,verdict\npmid:9,not_retracted\n"
    before = (root / "outputs" / "retractions_backward.csv").read_bytes()
    assert check.run(get_factory(down=("1",)), TODAY, root) is None  # one date is one block
    assert (root / "outputs" / "retractions_backward.csv").read_bytes() == before
