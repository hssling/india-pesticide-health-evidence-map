"""The full-text runner (src/06_fulltext.py) and the retraction runner (src/05_retractions.py), against fakes and a scratch repo."""
import importlib
import json
import urllib.error

import pandas as pd
import pytest

from test_retraction import CLEAN as retr_get  # the live-shaped fakes of the retraction tests, echoing the id asked for

fulltext = importlib.import_module("06_fulltext")
retractions = importlib.import_module("05_retractions")
status_of, run = fulltext.status_of, fulltext.run

BODY = "Mortality was 42 percent in the exposed group. " * 12
JATS = ("<article><front><article-meta><title-group><article-title>A study</article-title></title-group>"
        f"<abstract><p>Short.</p></abstract></article-meta></front><body><sec><title>Results</title><p>{BODY}</p></sec></body></article>")
POOL = [("pmid:1", "1", "10.1/a", "PMC11", "Abstract one."), ("pmid:007", "007", "", "", "Abstract two."),
        ("doi:10.2/b", "", "10.2/b", "", ""), ("pmid:4", "4", "10.1/d", "PMC44", "Abstract four.")]


def make_repo(tmp_path, kept=("pmid:1", "pmid:007", "doi:10.2/b", "pmid:4")):
    for sub in ("data/screening", "data/search", "data_raw/search"):
        (tmp_path / sub).mkdir(parents=True)
    pd.DataFrame({"key": list(kept), "batch_id": [f"R{i:04d}" for i in range(len(kept))], "route": "full_text"}).to_csv(
        tmp_path / "data/screening/ta_kept.csv", index=False)
    pd.DataFrame([{"key": k, "pmid": p, "doi": d, "pmcid": c, "title": "T", "year": "2020", "journal": "J", "language": "eng",
                   "pub_types": "", "sources": "pubmed"} for k, p, d, c, _ in POOL]).to_csv(tmp_path / "data/search/records.csv", index=False)
    with open(tmp_path / "data_raw/search/records.jsonl", "w", encoding="utf-8") as handle:
        for k, p, d, c, a in POOL:
            handle.write(json.dumps({"key": k, "pmid": p, "doi": d, "pmcid": c, "abstract": a}) + "\n")
    return tmp_path


def read_status(root):
    return pd.read_csv(root / "data/fulltext/status.csv", dtype=str, keep_default_na=False)


# ---- status_of ----------------------------------------------------------------------------------------------------

def test_a_record_with_no_open_copy_is_abstract_only():
    assert status_of({"text": None, "abstract": "We tested DDT."}) == "abstract_only"
    assert status_of({"text": "", "abstract": "We tested DDT."}) == "abstract_only"


def test_the_three_statuses():
    assert status_of({"text": "x" * 500, "abstract": ""}) == "full"
    assert status_of({"text": "x", "abstract": "a"}) == "full"
    assert status_of({"text": None, "abstract": "  "}) == "not_obtained_text"
    assert status_of({}) == "not_obtained_text"


# ---- the runner ----------------------------------------------------------------------------------------------------

def not_found(url):
    raise urllib.error.HTTPError(url, 404, "not found", None, None)


def epmc_only(url):
    if "europepmc" in url and "PMC11" in url:
        return JATS
    not_found(url)  # a 404 is "no open copy", an answer; a timeout would be an outage


def test_the_runner_writes_texts_outside_git_and_a_status_table(tmp_path):
    root = make_repo(tmp_path)
    counts = run(epmc_only, lambda u: b"", root)
    assert counts == {"already_on_disk": 0, "fetched": 1, "abstract_only": 2, "not_obtained_text": 1, "retrieval_failed": 0}
    table = read_status(root)
    assert list(table.columns) == ["key", "fulltext_status", "source", "path"]
    assert list(table["key"]) == ["pmid:1", "pmid:007", "doi:10.2/b", "pmid:4"]  # ids stay text: "007" is not 7
    assert list(table["fulltext_status"]) == ["full", "abstract_only", "not_obtained_text", "abstract_only"]
    assert list(table["source"]) == ["epmc_oa", "not_obtained", "not_obtained", "not_obtained"]
    path = root / table.iloc[0]["path"]
    assert table.iloc[0]["path"].startswith("data_raw/fulltext/") and "Mortality was 42" in path.read_text(encoding="utf-8")
    assert list(table["path"][1:]) == ["", "", ""]


def test_a_rerun_skips_texts_on_disk_retries_the_rest_and_reports_both(tmp_path):
    root = make_repo(tmp_path)
    run(epmc_only, lambda u: b"", root)
    calls = []

    def now_pmc44_works(url):
        calls.append(url)
        if "europepmc" in url and "PMC44" in url:
            return JATS
        not_found(url)

    counts = run(now_pmc44_works, lambda u: b"", root)
    assert counts == {"already_on_disk": 1, "fetched": 1, "abstract_only": 1, "not_obtained_text": 1, "retrieval_failed": 0}
    assert not any("PMC11" in u for u in calls)  # the text already on disk was not asked for again
    table = read_status(root)
    assert list(table["fulltext_status"]) == ["full", "abstract_only", "not_obtained_text", "full"]
    assert list(table["source"])[0] == "epmc_oa"  # kept from the first run


def test_one_records_exception_does_not_stop_the_run_or_lose_the_rest(tmp_path):
    root = make_repo(tmp_path)

    def get(url):
        if "PMC11" in url:
            raise RuntimeError("unexpected")
        if "PMC44" in url:
            return JATS
        not_found(url)

    counts = run(get, lambda u: b"", root)
    assert counts["fetched"] == 1 and counts["retrieval_failed"] == 1 and counts["abstract_only"] == 1
    assert list(read_status(root)["fulltext_status"]) == ["retrieval_failed", "abstract_only", "not_obtained_text", "full"]


def test_a_stop_part_way_keeps_the_status_of_records_already_done(tmp_path):
    root = make_repo(tmp_path)

    def get(url):
        if "PMC44" in url:
            raise KeyboardInterrupt
        if "PMC11" in url:
            return JATS
        not_found(url)

    with pytest.raises(KeyboardInterrupt):
        run(get, lambda u: b"", root)
    table = read_status(root)
    assert list(table["key"]) == ["pmid:1", "pmid:007", "doi:10.2/b"] and table.iloc[0]["fulltext_status"] == "full"


def test_a_kept_record_missing_from_the_pool_stops_the_run(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:1", "pmid:999"))
    with pytest.raises(RuntimeError, match="pmid:999"):
        run(epmc_only, lambda u: b"", root)


def test_the_author_pdf_folder_is_read_before_the_network(tmp_path):
    import fitz
    root = make_repo(tmp_path, kept=("pmid:007",))
    doc = fitz.open()
    doc.new_page().insert_textbox(fitz.Rect(40, 40, 550, 800), "Author supplied results text. " * 80)
    folder = root / "data_raw" / "fulltext" / "author"
    folder.mkdir(parents=True)
    (folder / "pmid_007.pdf").write_bytes(doc.tobytes())
    counts = run(lambda u: pytest.fail("network used"), lambda u: b"", root)
    assert counts["fetched"] == 1 and read_status(root).iloc[0]["source"] == "author_pdf"


# ---- the retraction runner ------------------------------------------------------------------------------------------

def test_the_retraction_runner_appends_a_dated_block_and_never_overwrites(tmp_path):
    root = make_repo(tmp_path)
    first = retractions.run(retr_get, "2026-12-18", root)
    assert list(first["verdict"]) == ["not_retracted", "not_retracted", "not_retracted", "not_retracted"]
    body_one = (root / "outputs/retractions.csv").read_bytes()
    retractions.run(lambda u: (_ for _ in ()).throw(TimeoutError("down")), "2026-12-31", root)
    table = pd.read_csv(root / "outputs/retractions.csv", dtype=str, keep_default_na=False)
    assert (root / "outputs/retractions.csv").read_bytes().startswith(body_one)  # the first block is untouched
    assert list(table["checked_on"]) == ["2026-12-18"] * 4 + ["2026-12-31"] * 4
    assert list(table["verdict"][4:]) == ["unreachable"] * 4 and list(table["pmid"][:4]) == ["1", "007", "", "4"]
    assert list(table.columns) == ["key", "pmid", "doi", "verdict", "checked_on", "source", "signal", "retry_round"]


def test_running_the_same_date_twice_writes_one_block_and_makes_no_calls(tmp_path):
    root = make_repo(tmp_path)
    retractions.run(retr_get, "2026-12-18", root)
    before = (root / "outputs/retractions.csv").read_bytes()
    assert retractions.run(lambda u: pytest.fail("called again"), "2026-12-18", root) is None
    assert (root / "outputs/retractions.csv").read_bytes() == before


def test_an_earlier_date_than_the_last_block_and_a_bad_date_are_refused(tmp_path):
    root = make_repo(tmp_path)
    retractions.run(retr_get, "2026-12-18", root)
    with pytest.raises(RuntimeError, match="date order"):
        retractions.run(retr_get, "2026-12-01", root)
    for bad in ("20261219", "2026-13-01", None):
        with pytest.raises(ValueError):
            retractions.run(retr_get, bad, root)


def test_the_retraction_runner_checks_every_kept_record_and_only_those(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:4", "doi:10.2/b"))
    table = retractions.run(retr_get, "2026-12-18", root)
    assert list(table["key"]) == ["pmid:4", "doi:10.2/b"]


def test_an_interrupted_rerun_keeps_the_rows_of_the_earlier_run(tmp_path):
    root = make_repo(tmp_path)
    run(epmc_only, lambda u: b"", root)

    def get(url):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run(get, lambda u: b"", root)
    assert list(read_status(root)["key"]) == ["pmid:1", "pmid:007", "doi:10.2/b", "pmid:4"]


def test_abstract_only_and_not_obtained_text_are_told_apart_by_fulltext_status_alone(tmp_path):
    root = make_repo(tmp_path)
    run(epmc_only, lambda u: b"", root)
    table = read_status(root).set_index("key")
    assert list(table["source"][["pmid:007", "doi:10.2/b"]]) == ["not_obtained", "not_obtained"]  # source cannot tell them apart
    assert table.at["pmid:007", "fulltext_status"] == "abstract_only"  # the abstract is held
    assert table.at["doi:10.2/b", "fulltext_status"] == "not_obtained_text"  # nothing is held


# ---- --retry-unreachable --------------------------------------------------------------------------------------------

def down(url):
    raise TimeoutError("down")


def test_retry_rechecks_only_unreachable_records_in_place_and_counts_the_round(tmp_path):
    root = make_repo(tmp_path)
    retractions.run(down, "2026-12-18", root)  # every record unreachable
    asked = []

    def now_up(url):
        asked.append(url)
        return retr_get(url)

    out = retractions.run(now_up, "2026-12-18", root, retry_unreachable=True)
    table = pd.read_csv(root / "outputs/retractions.csv", dtype=str, keep_default_na=False)
    assert len(table) == 4 and list(table["checked_on"]) == ["2026-12-18"] * 4  # updated in place, not appended
    # pmid:1 and pmid:4 have a pmid; pmid:007 too; doi:10.2/b has a doi only; all four have an identifier
    assert list(table["verdict"]) == ["not_retracted"] * 4 and list(table["retry_round"]) == ["1"] * 4
    assert len(out) == 4 and asked


def test_retry_never_touches_a_resolved_record_and_makes_no_call_for_it(tmp_path):
    root = make_repo(tmp_path)

    def partly_down(url):
        if "id=4" in url or "id=1" in url and "crossref" not in url:
            raise TimeoutError("down")
        return retr_get(url)

    retractions.run(partly_down, "2026-12-18", root)
    first = pd.read_csv(root / "outputs/retractions.csv", dtype=str, keep_default_na=False)
    unresolved = set(first.loc[first["verdict"] == "unreachable", "key"])
    assert unresolved and unresolved != set(first["key"])
    asked = []
    retractions.run(lambda u: asked.append(u) or retr_get(u), "2026-12-18", root, retry_unreachable=True)
    after = pd.read_csv(root / "outputs/retractions.csv", dtype=str, keep_default_na=False)
    for key in set(first["key"]) - unresolved:
        assert after.set_index("key").loc[key].to_dict() == first.set_index("key").loc[key].to_dict()  # untouched, round 0
    assert unresolved == {"pmid:1", "pmid:4"} and not any("id=007" in u or "10.2/b" in u for u in asked)
    assert set(after.loc[after["retry_round"] == "1", "key"]) == unresolved


def test_retry_with_nothing_unreachable_makes_no_calls_and_writes_nothing(tmp_path):
    root = make_repo(tmp_path)
    retractions.run(retr_get, "2026-12-18", root)
    before = (root / "outputs/retractions.csv").read_bytes()
    assert retractions.run(lambda u: pytest.fail("called"), "2026-12-18", root, retry_unreachable=True) is None
    assert (root / "outputs/retractions.csv").read_bytes() == before


def test_a_second_retry_round_is_counted_and_earlier_blocks_are_untouched(tmp_path):
    root = make_repo(tmp_path)
    retractions.run(retr_get, "2026-12-10", root)
    retractions.run(down, "2026-12-18", root)
    retractions.run(down, "2026-12-18", root, retry_unreachable=True)  # round 1: still down
    table = pd.read_csv(root / "outputs/retractions.csv", dtype=str, keep_default_na=False)
    assert list(table["retry_round"][4:]) == ["1"] * 4 and list(table["verdict"][4:]) == ["unreachable"] * 4
    retractions.run(retr_get, "2026-12-18", root, retry_unreachable=True)  # round 2: up
    table = pd.read_csv(root / "outputs/retractions.csv", dtype=str, keep_default_na=False)
    assert list(table["retry_round"][4:]) == ["2"] * 4 and list(table["verdict"][4:]) == ["not_retracted"] * 4
    assert list(table["retry_round"][:4]) == ["0"] * 4 and list(table["checked_on"][:4]) == ["2026-12-10"] * 4


def test_retry_without_a_block_for_that_date_is_refused(tmp_path):
    root = make_repo(tmp_path)
    retractions.run(down, "2026-12-18", root)
    with pytest.raises(RuntimeError, match="no block"):
        retractions.run(retr_get, "2026-12-19", root, retry_unreachable=True)


# ---- I3: an outage is not "no open copy" -----------------------------------------------------------------------------------

def test_i3_a_service_outage_is_retrieval_failed_never_abstract_only(tmp_path):
    root = make_repo(tmp_path)
    counts = run(down, lambda u: b"", root)  # Europe PMC, PMC and OpenAlex all time out
    assert counts == {"already_on_disk": 0, "fetched": 0, "abstract_only": 0, "not_obtained_text": 0, "retrieval_failed": 4} \
        or counts["retrieval_failed"] == 3  # the record with no pmcid and no ids is only asked of OpenAlex
    table = read_status(root)
    assert "abstract_only" not in set(table["fulltext_status"]) and "not_obtained_text" not in set(table["fulltext_status"])
    assert set(table["fulltext_status"]) == {"retrieval_failed"} and set(table["source"]) == {"fetch_failed"}


@pytest.mark.parametrize("error", [urllib.error.HTTPError("u", 503, "busy", None, None),
                                   urllib.error.HTTPError("u", 429, "slow down", None, None), urllib.error.URLError("dns"),
                                   ConnectionError("reset"), OSError("socket")])
def test_i3_every_kind_of_transport_failure_counts(tmp_path, error):
    root = make_repo(tmp_path, kept=("pmid:4",))

    def get(url):
        raise error

    assert run(get, lambda u: b"", root)["retrieval_failed"] == 1


@pytest.mark.parametrize("code", [400, 404, 410])
def test_i3_a_4xx_that_says_no_such_document_is_an_absence_not_a_failure(tmp_path, code):
    root = make_repo(tmp_path, kept=("pmid:4",))

    def get(url):
        raise urllib.error.HTTPError(url, code, "status", None, None)

    counts = run(get, lambda u: b"", root)
    assert counts["retrieval_failed"] == 0 and counts["abstract_only"] == 1


@pytest.mark.parametrize("code", [401, 403, 407, 408, 429, 500])
def test_p2_a_blocking_status_is_a_failure_not_an_absence(tmp_path, code):
    """A service that refuses us (403, 401, proxy 407, 408, 429, 5xx) has told us nothing about the paper."""
    root = make_repo(tmp_path)

    def get(url):
        raise urllib.error.HTTPError(url, code, "refused", None, None)

    counts = run(get, lambda u: b"", root)
    assert counts["abstract_only"] == 0 and counts["not_obtained_text"] == 0 and counts["retrieval_failed"] == 4
    assert set(read_status(root)["fulltext_status"]) == {"retrieval_failed"}


@pytest.mark.parametrize("code", [401, 403, 408, 429, 500])
def test_p2_a_blocking_status_does_not_read_as_absence_on_the_retraction_path_either(tmp_path, code):
    from pem.retraction import check_all, check_doi, check_pmid

    def get(url):
        raise urllib.error.HTTPError(url, code, "refused", None, None)

    assert check_pmid("1", get) == "unreachable" and check_doi("10.1/x", get) == "unreachable"
    assert list(check_all([{"key": "k", "pmid": "", "doi": "10.1/x"}], get, "d")["verdict"]) == ["unreachable"]  # Crossref 403
    assert list(check_all([{"key": "k", "pmid": "1", "doi": ""}], get, "d")["verdict"]) == ["unreachable"]  # PubMed 403


HTML_PAGE = "<html><head><title>Service temporarily unavailable</title></head><body><p>Maintenance</p></body>"


def test_p1_a_200_html_body_instead_of_xml_is_a_failure_not_abstract_only(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:4",))  # has a PMCID, so Europe PMC then PMC are asked
    counts = run(lambda url: HTML_PAGE, lambda u: b"", root)
    row = read_status(root).iloc[0]
    assert counts["retrieval_failed"] == 1 and counts["abstract_only"] == 0
    assert row["fulltext_status"] == "retrieval_failed" and row["source"] == "fetch_failed"


def test_p1_a_200_that_is_not_json_from_openalex_is_a_failure_too(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:007",))  # no PMCID: only the OpenAlex lookup is made
    counts = run(lambda url: HTML_PAGE, lambda u: b"", root)
    assert counts["retrieval_failed"] == 1 and counts["abstract_only"] == 0


def test_p1_a_well_formed_reply_with_no_full_text_is_still_an_absence(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:4",))
    empty = lambda url: json.dumps({"locations": []}) if "openalex" in url else "<article><front><article-meta/></front></article>"  # noqa: E731
    counts = run(empty, lambda u: b"", root)
    assert counts["retrieval_failed"] == 0 and counts["abstract_only"] == 1
    root2 = make_repo(tmp_path / "b", kept=("pmid:007",))
    assert run(lambda url: json.dumps({"locations": []}), lambda u: b"", root2)["abstract_only"] == 1


def test_p1_a_200_with_an_html_body_is_unreachable_on_both_retraction_paths():
    from pem.retraction import check_all
    for pmid, doi in (("1", ""), ("", "10.1/x")):
        row = check_all([{"key": "k", "pmid": pmid, "doi": doi}], lambda url: HTML_PAGE, "d").iloc[0]
        assert row["verdict"] == "unreachable", (pmid, doi)


def test_p3_a_missing_fitz_stops_the_run_naming_the_package_and_writes_no_status(tmp_path, monkeypatch):
    import sys
    root = make_repo(tmp_path)
    put_author_pdf(root, "pmid_007", text="Author supplied results text. " * 80)  # would be read by fitz
    monkeypatch.setitem(sys.modules, "fitz", None)  # `import fitz` now raises ImportError
    with pytest.raises(RuntimeError, match="PyMuPDF") as stop:
        run(epmc_only, lambda u: b"", root)
    assert "fitz" in str(stop.value)
    assert not (root / "data" / "fulltext" / "status.csv").exists()  # no record was given a status


def test_i3_a_failed_source_followed_by_a_working_one_still_gives_the_text(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:1",))

    def get(url):
        if "europepmc" in url:
            raise TimeoutError("down")
        return JATS

    assert run(get, lambda u: b"", root)["fetched"] == 1


def test_i3_a_rerun_retries_retrieval_failed_records_and_settles_them(tmp_path):
    root = make_repo(tmp_path)
    run(down, lambda u: b"", root)
    counts = run(epmc_only, lambda u: b"", root)
    assert counts["retrieval_failed"] == 0 and counts["fetched"] == 1
    assert list(read_status(root)["fulltext_status"]) == ["full", "abstract_only", "not_obtained_text", "abstract_only"]


def test_i3_the_script_exits_non_zero_while_any_record_is_retrieval_failed(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.setattr(fulltext, "ROOT", root)
    monkeypatch.setattr(fulltext, "http_get", down)
    monkeypatch.setattr(fulltext, "assert_pem_is_local", lambda: None)
    monkeypatch.setattr(fulltext, "run", lambda get, get_bytes: run(get, get_bytes, root))
    with pytest.raises(SystemExit) as stop:
        fulltext.main([])
    assert stop.value.code == 1 and "RETRIEVAL FAILED" in capsys.readouterr().out


# ---- M4: a PDF that is not the paper --------------------------------------------------------------------------------------

def put_author_pdf(root, key, text=None, raw=None):
    import fitz
    folder = root / "data_raw" / "fulltext" / "author"
    folder.mkdir(parents=True, exist_ok=True)
    if raw is None:
        doc = fitz.open()
        page = doc.new_page()
        if text:
            page.insert_textbox(fitz.Rect(40, 40, 550, 800), text)
        raw = doc.tobytes()
    (folder / f"{key}.pdf").write_bytes(raw)


def test_m4_an_author_pdf_with_no_text_layer_and_an_abstract_held_is_abstract_only_with_the_discard_recorded(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:007",))  # this record HOLDS an abstract
    put_author_pdf(root, "pmid_007")  # a blank page: a scan without a text layer
    counts = run(lambda u: pytest.fail("network used"), lambda u: b"", root)
    row = read_status(root).iloc[0]
    assert counts["abstract_only"] == 1 and counts["not_obtained_text"] == 0 and counts["fetched"] == 0
    assert row["fulltext_status"] == "abstract_only" and row["source"] == "author_pdf_no_text" and row["path"] == ""
    assert not (root / "data_raw/fulltext/text/pmid_007.txt").exists()  # the stub text is never kept for a reader


def test_m4_an_author_pdf_with_no_text_layer_and_no_abstract_is_not_obtained_text(tmp_path):
    root = make_repo(tmp_path, kept=("doi:10.2/b",))  # this record has NO abstract
    put_author_pdf(root, "doi_10.2_b")
    counts = run(lambda u: pytest.fail("network used"), lambda u: b"", root)
    row = read_status(root).iloc[0]
    assert counts["not_obtained_text"] == 1 and counts["abstract_only"] == 0
    assert row["fulltext_status"] == "not_obtained_text" and row["source"] == "author_pdf_no_text" and row["path"] == ""


def test_m4_an_author_pdf_that_is_only_a_title_page_is_not_the_paper_but_the_abstract_stays(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:007",))
    put_author_pdf(root, "pmid_007", text="Title page. Journal of Things. Volume 3.")
    assert run(lambda u: pytest.fail("network used"), lambda u: b"", root)["abstract_only"] == 1
    assert not (root / "data_raw/fulltext/text/pmid_007.txt").exists()


def test_m4_an_unreadable_author_pdf_with_an_abstract_is_abstract_only_and_not_a_retryable_failure(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:007",))
    put_author_pdf(root, "pmid_007", raw=b"this is not a pdf")
    counts = run(lambda u: pytest.fail("network used"), lambda u: b"", root)
    assert counts["abstract_only"] == 1 and counts["retrieval_failed"] == 0
    row = read_status(root).iloc[0]
    assert row["fulltext_status"] == "abstract_only" and row["source"] == "author_pdf_unreadable"


def test_m4_an_unreadable_author_pdf_with_no_abstract_is_not_obtained_text(tmp_path):
    root = make_repo(tmp_path, kept=("doi:10.2/b",))
    put_author_pdf(root, "doi_10.2_b", raw=b"this is not a pdf")
    row = (run(lambda u: pytest.fail("network used"), lambda u: b"", root), read_status(root).iloc[0])[1]
    assert row["fulltext_status"] == "not_obtained_text" and row["source"] == "author_pdf_unreadable"


def test_m4_a_real_author_pdf_is_still_full(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:007",))
    put_author_pdf(root, "pmid_007", text="Author supplied results text. " * 80)
    assert run(lambda u: pytest.fail("network used"), lambda u: b"", root)["fetched"] == 1


# ---- R1: Europe PMC answers 500 for a PMCID it does not hold; a control request tells record from service -----------------

def http500(url):
    raise urllib.error.HTTPError(url, 500, "Internal Server Error", None, None)


def epmc_world(record_500=(), control_ok=True, log=None, others=not_found):
    """Europe PMC: the PMCIDs in `record_500` answer 500 (the live behaviour for a PMCID it does not hold); the control PMCIDs
    answer 200 JATS if `control_ok`, else 500; anything else is `others` (404 by default)."""
    def get(url):
        if log is not None:
            log.append(url)
        if "PMC2927996" in url or "PMC6618179" in url or "id=2927996" in url or "id=6618179" in url:
            return JATS if control_ok else http500(url)
        if any(p in url for p in record_500):
            return http500(url)
        return others(url)
    return get


def is_control(url):
    return any(c in url for c in ("PMC2927996", "PMC6618179", "id=2927996", "id=6618179"))


def test_r1_a_5xx_for_one_record_with_a_healthy_control_is_an_absence_with_its_own_source(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:4",))  # PMC44, abstract held
    counts = run(epmc_world(record_500=("PMC44",)), lambda u: b"", root)
    row = read_status(root).iloc[0]
    assert counts["retrieval_failed"] == 0 and counts["abstract_only"] == 1
    assert row["fulltext_status"] == "abstract_only" and row["source"] == "epmc_5xx_record_level"


def test_r1_the_record_level_source_is_distinguishable_from_an_ordinary_no_open_copy(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:1", "pmid:4"))  # PMC11 is simply not open (404); PMC44 answers 500
    run(epmc_world(record_500=("PMC44",)), lambda u: b"", root)
    table = read_status(root).set_index("key")
    assert table.at["pmid:1", "source"] == "not_obtained" and table.at["pmid:4", "source"] == "epmc_5xx_record_level"
    assert table.at["pmid:1", "fulltext_status"] == table.at["pmid:4", "fulltext_status"] == "abstract_only"  # same status, told apart by source


def test_r1_a_5xx_with_a_failing_control_is_retrieval_failed_never_an_absence(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:4",))
    counts = run(epmc_world(record_500=("PMC44",), control_ok=False), lambda u: b"", root)
    row = read_status(root).iloc[0]
    assert counts["retrieval_failed"] == 1 and counts["abstract_only"] == 0
    assert row["fulltext_status"] == "retrieval_failed" and row["source"] == "fetch_failed"


def test_r1_a_control_that_answers_200_with_a_non_xml_page_is_not_a_healthy_service(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:4",))

    def get(url):
        if is_control(url):
            return HTML_PAGE
        if "PMC44" in url:
            return http500(url)
        return not_found(url)

    assert run(get, lambda u: b"", root)["retrieval_failed"] == 1


def test_r1_a_200_behaves_as_before_and_no_control_is_called(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:1", "pmid:007"))
    log = []
    counts = run(epmc_world(log=log), lambda u: b"", root)  # PMC11 404 -> absence; 007 has no PMCID
    assert counts["abstract_only"] == 2 and counts["retrieval_failed"] == 0
    assert not any(is_control(u) for u in log)


def test_r1_a_200_with_text_gives_full_and_no_control_is_called(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:1",))
    log = []

    def get(url):
        log.append(url)
        return JATS

    assert run(get, lambda u: b"", root)["fetched"] == 1 and not any(is_control(u) for u in log)


def test_r1_no_control_is_called_when_nothing_5xxed_even_with_404s_and_403s(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:1", "pmid:4"))
    log = []
    run(epmc_world(log=log, others=lambda u: (_ for _ in ()).throw(urllib.error.HTTPError(u, 403, "x", None, None))),
        lambda u: b"", root)
    assert not any(is_control(u) for u in log)


def test_r1_a_healthy_control_is_never_reused_each_5xx_gets_a_fresh_one_and_the_run_ends_with_one(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:1", "pmid:4"))
    log = []
    counts = run(epmc_world(record_500=("PMC11", "PMC44"), log=log), lambda u: b"", root)
    assert counts["retrieval_failed"] == 0
    # two 5xx records, a control for each (a pass a minute ago says nothing about now), and the end-of-run control
    assert sum("europepmc" in u and is_control(u) for u in log) == 3
    assert list(read_status(root)["source"]) == ["epmc_5xx_record_level"] * 2


def test_r1_a_failing_control_is_reused_within_the_window_and_not_for_ever(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:1", "pmid:4"))
    log = []
    run(epmc_world(record_500=("PMC11", "PMC44"), control_ok=False, log=log), lambda u: b"", root)
    # one control round = both control PMCIDs tried: a service known to be down is not asked again for every record
    assert sum("europepmc" in u and is_control(u) for u in log) == 2
    root2 = make_repo(tmp_path / "b", kept=("pmid:1", "pmid:4"))
    log, now = [], [0.0]
    run(epmc_world(record_500=("PMC11", "PMC44"), control_ok=False, log=log), lambda u: b"", root2,
        clock=lambda: now.__setitem__(0, now[0] + 500) or now[0])
    assert sum("europepmc" in u and is_control(u) for u in log) == 4  # the clock jumps 500 s per reading: the result expired, two rounds


def test_r1_a_service_that_goes_down_after_a_good_control_is_caught_by_the_next_control(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:1", "pmid:4"))
    state = {"down": False}
    now = [0.0]

    def get(url):
        if is_control(url):
            if state["down"]:
                return http500(url)
            return JATS
        if "PMC11" in url:
            return http500(url)
        if "PMC44" in url:
            state["down"] = True  # the outage begins here
            return http500(url)
        return not_found(url)

    def clock():
        now[0] += 500
        return now[0]

    run(get, lambda u: b"", root, clock=clock)
    assert list(read_status(root)["fulltext_status"]) == ["abstract_only", "retrieval_failed"]


def test_r1_the_rule_also_covers_the_pmc_efetch_path(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:4",))

    def get(url):
        if is_control(url):
            return JATS
        if "efetch" in url and "id=44" in url:
            return http500(url)
        return not_found(url)  # Europe PMC 404 first, then PMC efetch answers 5xx for this record

    row = (run(get, lambda u: b"", root), read_status(root).iloc[0])[1]
    assert row["source"] == "pmc_5xx_record_level" and row["fulltext_status"] == "abstract_only"


def test_r1_a_5xx_from_openalex_is_still_a_failure_the_rule_does_not_cover_it(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:007",))  # no PMCID: OpenAlex only
    log = []
    counts = run(epmc_world(record_500=("openalex",), log=log), lambda u: b"", root)
    assert counts["retrieval_failed"] == 1 and not any(is_control(u) for u in log)


def test_r1_a_failure_elsewhere_in_the_same_record_outweighs_a_record_level_5xx(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:4",))

    def get(url):
        if is_control(url):
            return JATS
        if "europepmc" in url:
            return http500(url)  # record-level (control healthy)
        raise TimeoutError("PMC efetch times out: a real failure")

    assert run(get, lambda u: b"", root)["retrieval_failed"] == 1
