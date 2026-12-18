"""Phase 2, Task 16: full-text retrieval for the backward-citation arm (src/06_fulltext.py with arm=True).

The arm is its own table (data/search/records_backward.csv), retrieved into its own status file, with a title lookup for the records
that have no identifier. The registered status file is a completed stage and must stay byte-identical."""
import hashlib
import importlib
import json
import urllib.error
from urllib.parse import unquote

import pandas as pd
import pytest

from pem import titlelookup

fulltext = importlib.import_module("06_fulltext")
absbuild = importlib.import_module("14d_backward_abstracts")

BODY = "Mortality was 42 percent in the exposed group. " * 12
JATS = ("<article><front><article-meta><title-group><article-title>A study</article-title></title-group>"
        f"<abstract><p>Short.</p></abstract></article-meta></front><body><sec><title>Results</title><p>{BODY}</p></sec></body></article>")
TITLE = "Pesticide exposure and leukaemia in Punjab"
EPMC_HIT = ("<responseWrapper><hitCount>1</hitCount><resultList><result><id>9</id><source>MED</source><pmid>9</pmid>"
            f"<pmcid>PMC99</pmcid><doi>10.9/x</doi><title>{TITLE}.</title><pubYear>1999</pubYear></result></resultList></responseWrapper>")
EPMC_NONE = "<responseWrapper><hitCount>0</hitCount><resultList/></responseWrapper>"
OA_NONE = json.dumps({"results": []})
COLS = ["key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources"]


def make_arm(tmp_path, rows):
    """rows: (key, pmid, doi, title, year, pmcid, abstract). Writes the arm table and its abstracts, plus a registered
    status file and a registered pool the arm must not touch."""
    for sub in ("data/search", "data/fulltext", "data_raw/backward", "data_raw/fulltext/backward/author"):
        (tmp_path / sub).mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"key": k, "pmid": p, "doi": d, "title": t, "year": y, "journal": "", "language": "", "pmcid": c, "pub_types": "",
                   "sources": "backward"} for k, p, d, t, y, c, _ in rows], columns=COLS).to_csv(
        tmp_path / "data/search/records_backward.csv", index=False)
    with open(tmp_path / "data_raw/backward/abstracts.jsonl", "w", encoding="utf-8") as handle:
        for k, *_, a in rows:
            handle.write(json.dumps({"key": k, "abstract": a}) + "\n")
    (tmp_path / "data/fulltext/status.csv").write_text("key,fulltext_status,source,path\npmid:1,full,epmc_oa,x\n", encoding="utf-8")
    return tmp_path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_arm_status(root):
    return pd.read_csv(root / "data/fulltext/status_backward.csv", dtype=str, keep_default_na=False)


def not_found(url):
    raise urllib.error.HTTPError(url, 404, "not found", None, None)


def test_the_empty_record_is_refused_by_name_end_to_end(tmp_path, caplog):
    root = make_arm(tmp_path, [("title::", "", "", "", "", "", ""), ("pmid:5", "5", "", "Five", "2001", "", "An abstract.")])
    # a file dropped in under the name the empty key is sanitised to must not be taken for its paper
    (root / "data_raw/fulltext/backward/author/title_.pdf").write_bytes(b"%PDF-not-this-paper")
    calls = []

    def get(url):
        calls.append(url)
        not_found(url)

    counts = fulltext.run(get, lambda u: b"", root, arm=True)
    table = read_arm_status(root).set_index("key")
    assert (table.at["title::", "fulltext_status"], table.at["title::", "source"]) == ("not_obtained_text", "refused_no_metadata")
    assert "title::" in caplog.text  # refused by name
    assert counts["retrieval_failed"] == 0
    # the fake transport asked about pmid:5 only: not one call can belong to the empty record (a title search on '' would show here)
    assert calls and all("title::" not in unquote(u) and "TITLE" not in u for u in calls)
    only_empty = make_arm(tmp_path / "again", [("title::", "", "", "", "", "", "")])
    calls.clear()
    fulltext.run(get, lambda u: b"", only_empty, arm=True)
    assert calls == []


def test_a_title_only_arm_record_is_searched_by_title(tmp_path):
    root = make_arm(tmp_path, [("title:x:1999", "", "", TITLE, "1999", "", "An abstract.")])
    calls = []

    def get(url):
        calls.append(url)
        if "search?" in url:
            return EPMC_HIT
        if "PMC99" in url:
            return JATS
        not_found(url)

    counts = fulltext.run(get, lambda u: b"", root, arm=True)
    searches = [unquote(u) for u in calls if "search?" in u]
    assert len(searches) == 1 and TITLE in searches[0]
    row = read_arm_status(root).iloc[0]
    assert (row["fulltext_status"], row["source"]) == ("full", "epmc_oa") and counts["fetched"] == 1 and counts["title_resolved"] == 1
    resolved = pd.read_csv(root / "data/fulltext/title_resolution_backward.csv", dtype=str, keep_default_na=False).iloc[0]
    assert (resolved["key"], resolved["pmid"], resolved["pmcid"], resolved["doi"]) == ("title:x:1999", "9", "PMC99", "10.9/x")


def test_the_registered_status_file_is_not_written_by_the_arm_runner(tmp_path):
    root = make_arm(tmp_path, [("pmid:5", "5", "", "Five", "2001", "PMC5", "An abstract."), ("title::", "", "", "", "", "", "")])
    registered = root / "data/fulltext/status.csv"
    before, stamp = sha(registered), registered.stat().st_mtime_ns
    fulltext.run(lambda u: JATS, lambda u: b"", root, arm=True)
    assert sha(registered) == before and registered.stat().st_mtime_ns == stamp
    assert (root / "data/fulltext/status_backward.csv").exists()
    assert list(read_arm_status(root).columns) == fulltext.COLUMNS == list(pd.read_csv(registered).columns)
    assert not (root / "data_raw/fulltext/text").exists()  # the arm's texts have their own folder, away from the pool's


def test_a_title_that_does_not_match_exactly_is_never_taken(tmp_path):
    other = EPMC_HIT.replace(TITLE, "Pesticide exposure and lymphoma in Punjab")
    root = make_arm(tmp_path, [("title:x:1999", "", "", TITLE, "1999", "", "An abstract.")])
    calls = []

    def get(url):
        calls.append(url)
        return other if "europepmc" in url else OA_NONE

    fulltext.run(get, lambda u: b"", root, arm=True)
    row = read_arm_status(root).iloc[0]
    assert (row["fulltext_status"], row["source"]) == ("abstract_only", "not_obtained")
    assert not any("PMC99" in u for u in calls)  # a near title is another paper
    assert any("openalex" in u for u in calls)  # the second of the three sources was asked


def test_two_different_papers_with_the_title_are_ambiguous_and_neither_is_taken():
    twin = EPMC_HIT.replace("</resultList>", EPMC_HIT.split("<resultList>")[1].split("</resultList>")[0]
                            .replace("<doi>10.9/x", "<doi>10.9/y").replace("PMC99", "PMC98") + "</resultList>")
    assert titlelookup.match_epmc(twin, {"title": TITLE, "year": "1999"}) is None


def test_the_year_must_agree_within_one(tmp_path):
    assert titlelookup.match_epmc(EPMC_HIT, {"title": TITLE, "year": "2000"})["pmid"] == "9"
    assert titlelookup.match_epmc(EPMC_HIT, {"title": TITLE, "year": "2010"}) is None
    assert titlelookup.match_epmc(EPMC_HIT, {"title": TITLE, "year": ""})["pmcid"] == "PMC99"


def test_openalex_is_asked_when_europe_pmc_has_no_match_and_its_doi_goes_to_fetch(tmp_path):
    work = json.dumps({"results": [{"title": TITLE, "publication_year": 1999, "doi": "https://doi.org/10.9/X",
                                    "ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/9"}}]})
    root = make_arm(tmp_path, [("title:x:1999", "", "", TITLE, "1999", "", "An abstract.")])
    calls = []

    def get(url):
        calls.append(url)
        if "europepmc" in url:
            return EPMC_NONE
        if "api.openalex.org/works?" in url:
            return work
        return json.dumps({"locations": []})

    fulltext.run(get, lambda u: b"", root, arm=True)
    assert any("api.openalex.org/works/pmid:9" in u for u in calls)  # fetch then used the identifier the title found
    resolved = pd.read_csv(root / "data/fulltext/title_resolution_backward.csv", dtype=str, keep_default_na=False).iloc[0]
    assert (resolved["pmid"], resolved["doi"]) == ("9", "10.9/X") and resolved["via"] == "openalex"


def test_a_failing_title_search_is_retrieval_failed_not_an_absence(tmp_path):
    root = make_arm(tmp_path, [("title:x:1999", "", "", TITLE, "1999", "", "An abstract.")])

    def get(url):
        raise urllib.error.HTTPError(url, 503, "down", None, None)

    counts = fulltext.run(get, lambda u: b"", root, arm=True)
    row = read_arm_status(root).iloc[0]
    assert (row["fulltext_status"], row["source"]) == ("retrieval_failed", "fetch_failed") and counts["retrieval_failed"] == 1


def test_a_record_with_an_identifier_is_not_searched_by_title_and_the_default_runner_never_is(tmp_path):
    root = make_arm(tmp_path, [("pmid:5", "5", "", TITLE, "1999", "", "An abstract.")])
    calls = []

    def get(url):
        calls.append(url)
        not_found(url)

    fulltext.run(get, lambda u: b"", root, arm=True)
    assert not any("search?" in u for u in calls)


def test_the_default_loader_still_reads_the_registered_kept_list(tmp_path):
    with pytest.raises(FileNotFoundError):
        fulltext.load_kept(tmp_path)  # no ta_kept.csv here: the default is the registered source, not the arm
    root = make_arm(tmp_path, [("pmid:5", "5", "", "Five", "2001", "", "An abstract.")])
    records = fulltext.load_kept(root, arm=True)
    assert [r["key"] for r in records] == ["pmid:5"]
    assert set(records[0]) == {"key", "pmid", "doi", "pmcid", "title", "year", "abstract"}  # every field has_no_metadata reads


def test_the_arm_needs_its_abstracts_file_and_says_how_to_make_it(tmp_path):
    root = make_arm(tmp_path, [("pmid:5", "5", "", "Five", "2001", "", "An abstract.")])
    (root / "data_raw/backward/abstracts.jsonl").unlink()
    with pytest.raises(RuntimeError, match="14d_backward_abstracts"):
        fulltext.load_kept(root, arm=True)


def test_the_abstract_builder_reads_the_screening_batches_through_the_index(tmp_path):
    scratch, root = tmp_path / "scratch", tmp_path / "repo"
    (scratch / "data/screening").mkdir(parents=True)
    (scratch / "data_raw/screening/batches/pass1").mkdir(parents=True)
    pd.DataFrame({"batch_id": ["R0001", "R0002", "R0003"], "key": ["pmid:1", "pmid:2", "pmid:3"], "batch_file": "B01.txt",
                  "pass": 1}).to_csv(scratch / "data/screening/batch_index.csv", index=False)
    (scratch / "data_raw/screening/batches/pass1/B01.txt").write_text(
        "### R0001\nT: One\nA: First abstract.\n\n### R0002\nT: Two\nA: (no abstract)\n\n### R0003\nT: Three\nA: Third.\n", encoding="utf-8")
    (root / "data/search").mkdir(parents=True)
    pd.DataFrame([{c: ("pmid:1" if c == "key" else "") for c in COLS}, {c: ("pmid:2" if c == "key" else "") for c in COLS}]).to_csv(
        root / "data/search/records_backward.csv", index=False)
    absbuild.build(scratch, root)
    rows = [json.loads(x) for x in (root / "data_raw/backward/abstracts.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows == [{"key": "pmid:1", "abstract": "First abstract."}, {"key": "pmid:2", "abstract": ""}]
    (scratch / "data_raw/screening/batches/pass1/B01.txt").write_text("### R0001\nT: One\nA: x\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="pmid:2"):
        absbuild.build(scratch, root)


def test_the_log_rows_are_computed_from_the_status_file_and_refuse_an_unsettled_one(tmp_path):
    log = importlib.import_module("14e_backward_fulltext_log")
    root = make_arm(tmp_path, [("pmid:5", "5", "", "Five", "2001", "", "a"), ("title::", "", "", "", "", "", ""),
                               ("pmid:6", "6", "", "Six", "2002", "", "")])
    pd.DataFrame({"key": ["pmid:5"], "fulltext_status": ["full"], "source": ["epmc_oa"], "path": ["x"]}).to_csv(
        root / "data/fulltext/status_backward.csv", index=False)
    with pytest.raises(RuntimeError, match="1 rows, not the arm's 3"):
        log.counts(root)  # a run that stopped part-way is refused by count
    pd.DataFrame({"key": ["pmid:5", "title::", "pmid:6"], "fulltext_status": ["abstract_only", "not_obtained_text", "full"],
                  "source": ["not_obtained", "refused_no_metadata", "epmc_oa"], "path": ["", "", "x"]}).to_csv(
        root / "data/fulltext/status_backward.csv", index=False)
    rows = log.counts(root)
    assert rows["fulltext_records"][0] == 3 and rows["fulltext_status_full"][0] == 1
    assert rows["fulltext_source_refused_no_metadata"][0] == 1 and rows["fulltext_title_resolved"][0] == 0
    pd.DataFrame({"key": ["pmid:5", "title::", "pmid:6"], "fulltext_status": ["retrieval_failed", "not_obtained_text", "full"],
                  "source": ["fetch_failed", "refused_no_metadata", "epmc_oa"], "path": ["", "", "x"]}).to_csv(
        root / "data/fulltext/status_backward.csv", index=False)
    with pytest.raises(RuntimeError, match="retrieval_failed"):
        log.counts(root)


# ---- Europe PMC unavailable for a run (18-19 December 2026: fullTextXML answered 500 with an HTML page that contains "<body") --------

HTML_500 = "<html><head><title>500</title></head><body><h1>Internal Server Error</h1></body></html>"


def test_an_html_error_page_is_not_a_jats_body_even_though_it_contains_the_characters():
    assert "<body" in HTML_500 and not fulltext.has_jats_body(HTML_500)
    assert not fulltext.has_jats_body("<html><body>ok</body></html>")  # well-formed, but not a JATS article
    assert not fulltext.has_jats_body("<article><front/></article>")  # an article with no body element
    assert fulltext.has_jats_body(JATS)


def test_the_control_reports_status_size_and_time_once_and_is_healthy_only_on_a_jats_body():
    def down(url):
        raise urllib.error.HTTPError(url, 500, "err", None, __import__("io").BytesIO(HTML_500.encode()))

    verdict = fulltext.epmc_control(down)
    assert (verdict["healthy"], verdict["http_status"], verdict["bytes"]) == (False, 500, len(HTML_500)) and verdict["timestamp"]
    assert fulltext.epmc_control(lambda url: HTML_500)["healthy"] is False  # a 200 outage page is not health
    assert fulltext.epmc_control(lambda url: JATS)["healthy"] is True


def test_with_europe_pmc_unavailable_it_is_never_asked_and_no_absence_is_recorded_on_its_word(tmp_path):
    root = make_arm(tmp_path, [("pmid:5", "5", "10.5/x", "Five", "2001", "PMC5", "An abstract."),
                               ("pmid:6", "6", "", "Six", "2002", "", "An abstract.")])
    calls = []

    def get(url):
        calls.append(url)
        not_found(url)  # PubMed Central and OpenAlex answer: no such document

    counts = fulltext.run(get, lambda u: b"", root, arm=True, epmc_available=False)
    assert not any("europepmc" in u and "fullTextXML" in u for u in calls)
    assert any("eutils" in u for u in calls) and any("openalex" in u for u in calls)  # the other two sources were asked
    table = read_arm_status(root).set_index("key")
    assert (table.at["pmid:5", "fulltext_status"], table.at["pmid:5", "source"]) == ("abstract_only", "epmc_unavailable")
    assert table.at["pmid:6", "source"] == "not_obtained"  # no PMCID: Europe PMC's full text was never a route for it
    assert counts["epmc_unavailable"] == 1 and counts["retrieval_failed"] == 0


def test_an_unavailable_europe_pmc_does_not_stop_pubmed_central_from_serving_the_text(tmp_path):
    root = make_arm(tmp_path, [("pmid:5", "5", "", "Five", "2001", "PMC5", "An abstract.")])

    def get(url):
        if "eutils" in url:
            return JATS
        not_found(url)

    fulltext.run(get, lambda u: b"", root, arm=True, epmc_available=False)
    row = read_arm_status(root).iloc[0]
    assert (row["fulltext_status"], row["source"]) == ("full", "pmc")


def test_a_later_run_with_europe_pmc_back_retries_the_record_the_first_run_could_not_ask(tmp_path):
    root = make_arm(tmp_path, [("pmid:5", "5", "", "Five", "2001", "PMC5", "An abstract.")])
    fulltext.run(lambda u: not_found(u), lambda u: b"", root, arm=True, epmc_available=False)
    fulltext.run(lambda u: JATS if "europepmc" in u else not_found(u), lambda u: b"", root, arm=True)
    row = read_arm_status(root).iloc[0]
    assert (row["fulltext_status"], row["source"]) == ("full", "epmc_oa")


LISTING = ('<a href="PMC13900_PMC17829.xml.gz">x</a><a href="PMC2360001_PMC2368765.xml.gz">y</a>'
           '<a href="PMC7680004_PMC7690000.xml.gz">z</a><a href="oa_comm/">oa_comm/</a>')


def test_the_oa_subset_is_read_from_the_listing_alone_and_never_downloads_a_range_file():
    asked = []

    def get(url):
        asked.append(url)
        return LISTING

    inside = fulltext.oa_subset(get)
    assert asked == [fulltext.OA_FTP]  # one request, the directory listing
    assert inside("PMC2366574") and inside("PMC7682268") and inside("PMC13900")
    assert not inside("PMC2070023") and not inside("PMC1009649")
    with pytest.raises(RuntimeError, match="no PMC range files"):
        fulltext.oa_subset(lambda url: "<html></html>")


def test_a_pmcid_outside_the_open_access_subset_is_a_plain_absence_not_an_owed_top_up(tmp_path):
    root = make_arm(tmp_path, [("pmid:5", "5", "", "Five", "2001", "PMC2366574", "An abstract."),
                               ("pmid:6", "6", "", "Six", "2002", "PMC2070023", "An abstract.")])
    inside = fulltext.oa_subset(lambda url: LISTING)
    counts = fulltext.run(lambda u: not_found(u), lambda u: b"", root, arm=True, epmc_available=False, in_oa_subset=inside)
    table = read_arm_status(root).set_index("key")
    assert table.at["pmid:5", "source"] == "epmc_unavailable" and table.at["pmid:6", "source"] == "not_obtained"
    assert counts["epmc_unavailable"] == 1


# ---- fix round 1, I-3: NCBI efetch wraps the article in <pmc-articleset> --------------------------------------------------------
# A structural copy of a real efetch reply for PMC2927996 (HTTP 200, root `pmc-articleset`, `.//article/body` present, `root.find('body')`
# None; saved 19 December 2026): the DOCTYPE and nesting are the real ones, the text is a stub (third-party text is not committed).
EFETCH_WRAPPED = ('<?xml version="1.0"  ?><!DOCTYPE pmc-articleset PUBLIC "-//NLM//DTD ARTICLE SET 2.0//EN" '
                  '"https://dtd.nlm.nih.gov/ncbi/pmc/articleset/nlm-articleset-2.0.dtd"><pmc-articleset>'
                  '<article article-type="research-article" xml:lang="en" dtd-version="1.4"><front><article-meta/></front>'
                  '<body><sec><title>Results</title><p>stub</p></sec></body></article></pmc-articleset>')


def test_an_efetch_reply_wrapped_in_pmc_articleset_is_a_jats_body_and_a_bodyless_one_is_not():
    assert fulltext.has_jats_body(EFETCH_WRAPPED)
    restricted = EFETCH_WRAPPED.replace("<body><sec><title>Results</title><p>stub</p></sec></body>", "")
    assert not fulltext.has_jats_body(restricted)  # a publisher-restricted reply has the front matter and no body
    assert not fulltext.has_jats_body("<pmc-articleset><body/></pmc-articleset>")  # a body that is not inside an article


def test_a_pmc_5xx_is_judged_by_a_control_that_accepts_the_wrapped_reply():
    def get(url):
        if "eutils" in url and "id=2927996" in url:
            return EFETCH_WRAPPED  # the control answers
        raise urllib.error.HTTPError(url, 500, "err", None, None)  # the record's own request

    watcher = fulltext.Watcher(get)
    with pytest.raises(urllib.error.HTTPError):
        watcher(fulltext.PMC_XML.format("1234"))
    assert watcher.failures == [] and [r[0] for r in watcher.record_level] == ["pmc"]  # a record-level fault, not a failed control


# ---- fix round 1, I-1: the Watcher's control (the mid-run choice between "this record" and "the service") -------------------------
# Europe PMC's real outage page: HTTP 500, an HTML page of about 19.6 kB that CONTAINS the characters "<body". Built here to that size
# in two forms: well-formed XHTML (what a 200 maintenance page can be) and ordinary non-XML HTML.
_FILLER = "<p>The service is temporarily unavailable. Please try again later.</p>" * 280
OUTAGE_XHTML = f"<html><head><title>Error</title></head><body><h1>Internal Server Error</h1>{_FILLER}</body></html>"
OUTAGE_HTML = f"<!DOCTYPE html><html><head><title>Error</title></head><body><h1>Internal Server Error</h1><br>{_FILLER}</body></html>"


def _record_5xx_then(control_reply):
    """A getter: the record's own full-text request fails with 500; every control request gets `control_reply` (a body, or an
    exception to raise)."""
    def get(url):
        if "PMC2927996" in url or "PMC6618179" in url or "id=2927996" in url or "id=6618179" in url:
            if isinstance(control_reply, Exception):
                raise control_reply
            return control_reply
        raise urllib.error.HTTPError(url, 500, "err", None, None)
    return get


@pytest.mark.parametrize("name,reply", [pytest.param(n, r, id=n) for n, r in [
    ("well-formed XHTML outage page, 200", OUTAGE_XHTML),
    ("non-XML HTML outage page, 200", OUTAGE_HTML),
    ("an XML page that is not an article", "<error><message>Service unavailable</message></error>"),
    ("a JATS article with no body", "<article><front><article-meta/></front></article>"),
    ("a 500 whose page contains the characters", urllib.error.HTTPError("u", 500, "err", None, None)),
]])
def test_the_watchers_control_does_not_take_an_outage_page_for_a_healthy_service(name, reply):
    assert len(OUTAGE_XHTML) > 19000 and "<body" in OUTAGE_XHTML and "<body" in OUTAGE_HTML  # the real page's size and its trap
    watcher = fulltext.Watcher(_record_5xx_then(reply))
    with pytest.raises(urllib.error.HTTPError):
        watcher(fulltext.EPMC_XML.format("PMC1234"))
    assert watcher.record_level == [], name  # NOT a record-level fault: the control did not prove the service up
    assert [f[1] for f in watcher.failures] == ["HTTP 500, control failed"]


def test_the_watchers_control_accepts_a_real_jats_article():
    watcher = fulltext.Watcher(_record_5xx_then(JATS))
    with pytest.raises(urllib.error.HTTPError):
        watcher(fulltext.EPMC_XML.format("PMC1234"))
    assert watcher.failures == [] and [r[0] for r in watcher.record_level] == ["epmc"]


# ---- fix round 1, I-2: a control that passed is not trusted after the service dies; the run ends with a control ---------------------

def _flapping_world(good_controls):
    """Europe PMC: every record's full-text request answers 500 (a PMCID it does not hold, or an outage). The first `good_controls`
    control requests answer JATS; every later one answers 500: the service died after that many controls had passed."""
    state = {"controls": 0}

    def get(url):
        control = "PMC2927996" in url or "PMC6618179" in url
        if "europepmc" in url and url.endswith("/fullTextXML"):
            if control:
                state["controls"] += 1
                if state["controls"] > good_controls:
                    raise urllib.error.HTTPError(url, 500, "down", None, None)
                return JATS
            raise urllib.error.HTTPError(url, 500, "err", None, None)
        not_found(url)
    return get


def test_a_service_that_dies_inside_the_control_window_does_not_turn_its_5xx_into_absences(tmp_path):
    """The review's scenario S3: record 1 gets a 5xx and the control passes; the service then goes down; record 2 gets a 5xx 30 seconds
    later, inside the old 120-second window. Both used to be `epmc_5xx_record_level` (an absence, no top-up flagged)."""
    root = make_arm(tmp_path, [("pmid:1", "1", "", "One", "2001", "PMC11", "An abstract."),
                               ("pmid:4", "4", "", "Four", "2002", "PMC44", "An abstract.")])
    now = [0.0]
    counts = fulltext.run(_flapping_world(good_controls=1), lambda u: b"", root, arm=True,
                          clock=lambda: now.__setitem__(0, now[0] + 30) or now[0])
    table = read_arm_status(root).set_index("key")
    assert table.at["pmid:4", "fulltext_status"] == "retrieval_failed"  # its 5xx met a fresh, failing control: not an answer
    assert table.at["pmid:1", "source"] == "epmc_unavailable"  # believed at the time; the end-of-run control says the service is down
    assert "epmc_5xx_record_level" not in set(table["source"]) and counts["epmc_unavailable"] == 1


def test_the_end_of_run_control_relabels_every_record_level_5xx_when_the_service_is_down_at_the_end(tmp_path):
    root = make_arm(tmp_path, [("pmid:1", "1", "", "One", "2001", "PMC11", "An abstract.")])
    counts = fulltext.run(_flapping_world(good_controls=1), lambda u: b"", root, arm=True)
    row = read_arm_status(root).iloc[0]
    assert (row["fulltext_status"], row["source"]) == ("abstract_only", "epmc_unavailable") and counts["epmc_unavailable"] == 1


def test_with_a_service_that_stays_up_a_record_level_5xx_is_still_an_absence_with_its_own_source(tmp_path):
    root = make_arm(tmp_path, [("pmid:1", "1", "", "One", "2001", "PMC11", "An abstract.")])
    fulltext.run(_flapping_world(good_controls=10**6), lambda u: b"", root, arm=True)
    assert read_arm_status(root).iloc[0]["source"] == "epmc_5xx_record_level"


# ---- fix round 1, I-4: a stage that reads the arm's status must not take an owed record for a settled absence --------------------

def _status(root, rows):
    pd.DataFrame(rows, columns=["key", "fulltext_status", "source", "path"]).to_csv(root / "data/fulltext/status_backward.csv", index=False)


def test_the_arm_gate_refuses_while_a_record_is_owed_a_top_up_and_names_it(tmp_path):
    from pem import armgate
    root = make_arm(tmp_path, [("pmid:1", "1", "", "One", "2001", "", "a")])
    _status(root, [["pmid:1", "abstract_only", "epmc_unavailable", ""], ["pmid:2", "abstract_only", "not_obtained", ""]])
    with pytest.raises(armgate.ArmRetrievalOwed, match="pmid:1"):
        armgate.read_arm_status(root)
    table = armgate.read_arm_status(root, carry_forward=True)  # the explicit alternative: the flag travels with the data
    assert dict(zip(table["key"], table["owed_top_up"])) == {"pmid:1": True, "pmid:2": False}


@pytest.mark.parametrize("row", [["pmid:1", "retrieval_failed", "fetch_failed", ""], ["pmid:1", "abstract_only", "pmc_unavailable", ""]])
def test_a_failed_look_and_any_unavailable_service_are_owed_too(tmp_path, row):
    from pem import armgate
    root = make_arm(tmp_path, [("pmid:1", "1", "", "One", "2001", "", "a")])
    _status(root, [row])
    with pytest.raises(armgate.ArmRetrievalOwed):
        armgate.read_arm_status(root)


def test_the_arm_gate_lets_a_settled_table_through_unflagged(tmp_path):
    from pem import armgate
    root = make_arm(tmp_path, [("pmid:1", "1", "", "One", "2001", "", "a")])
    _status(root, [["pmid:1", "abstract_only", "not_obtained", ""], ["pmid:2", "full", "pmc", "x"], ["title::", "not_obtained_text", "refused_no_metadata", ""]])
    assert not armgate.read_arm_status(root)["owed_top_up"].any()


def test_the_log_carries_the_owed_count_forward(tmp_path):
    log = importlib.import_module("14e_backward_fulltext_log")
    root = make_arm(tmp_path, [("pmid:1", "1", "", "One", "2001", "", "a"), ("pmid:2", "2", "", "Two", "2002", "", "")])
    _status(root, [["pmid:1", "abstract_only", "epmc_unavailable", ""], ["pmid:2", "not_obtained_text", "not_obtained", ""]])
    assert log.counts(root)["fulltext_owed_top_up"][0] == 1


# ---- fix round 1, I-5: the --arm / --epmc-down wiring of main -------------------------------------------------------------------

class _Main:
    """main() with the network replaced: records what `run` was called with and what the control said."""

    def __init__(self, monkeypatch, tmp_path, healthy, counts=None):
        self.calls, self.listing_asked = [], []
        (tmp_path / "data/fulltext").mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(fulltext, "ROOT", tmp_path)
        monkeypatch.setattr(fulltext, "assert_pem_is_local", lambda: None)
        monkeypatch.setattr(fulltext, "epmc_control", lambda: {"timestamp": "t", "pmcid": "PMC2927996", "http_status": 200 if healthy else 500,
                                                               "bytes": 9, "healthy": healthy})
        monkeypatch.setattr(fulltext, "oa_subset", lambda: self.listing_asked.append(1) or (lambda pmcid: True))
        base = {"already_on_disk": 0, "fetched": 0, "abstract_only": 0, "not_obtained_text": 0, "retrieval_failed": 0,
                "title_resolved": 0, "epmc_unavailable": 0}
        monkeypatch.setattr(fulltext, "run", lambda get, get_bytes, **kw: self.calls.append(kw) or {**base, **(counts or {})})
        self.path = tmp_path / "data/fulltext/epmc_control_backward.csv"


def test_arm_alone_with_a_healthy_control_asks_europe_pmc_and_fetches_no_listing(monkeypatch, tmp_path):
    m = _Main(monkeypatch, tmp_path, healthy=True)
    fulltext.main(["--arm"])
    assert len(m.calls) == 1 and callable(m.calls[0].pop("control_sink"))  # every later control is persisted through the sink
    assert m.calls == [{"arm": True, "epmc_available": True, "in_oa_subset": None}] and m.listing_asked == []


def test_arm_alone_with_a_failing_control_stops_and_says_so_and_runs_nothing(monkeypatch, tmp_path):
    m = _Main(monkeypatch, tmp_path, healthy=False)
    with pytest.raises(SystemExit) as stop:
        fulltext.main(["--arm"])
    assert "STOPPED" in str(stop.value) and "--epmc-down" in str(stop.value) and m.calls == []
    assert pd.read_csv(m.path).iloc[-1]["healthy"] == False  # noqa: E712 - the failing verdict is on file even though nothing ran


def test_epmc_down_declares_the_endpoint_down_whatever_the_control_says_and_records_it(monkeypatch, tmp_path):
    for healthy in (True, False):
        m = _Main(monkeypatch, tmp_path, healthy=healthy)
        fulltext.main(["--arm", "--epmc-down"])
        assert m.calls[0]["arm"] is True and m.calls[0]["epmc_available"] is False and callable(m.calls[0]["in_oa_subset"])
        assert m.listing_asked == [1]
        assert str(pd.read_csv(m.path).iloc[-1]["forced"]) == "True"


def test_the_control_file_is_appended_to_not_overwritten(monkeypatch, tmp_path):
    m = _Main(monkeypatch, tmp_path, healthy=True)
    fulltext.main(["--arm"])
    fulltext.main(["--arm", "--epmc-down"])
    assert len(pd.read_csv(m.path)) == 2


def test_no_flag_runs_the_registered_pool_with_no_arm_arguments_and_no_control(monkeypatch, tmp_path):
    m = _Main(monkeypatch, tmp_path, healthy=False)
    fulltext.main([])
    assert m.calls == [{}] and not m.path.exists()


@pytest.mark.parametrize("argv", [["--epmc-down"], ["--arm", "--other"], ["x"]])
def test_other_arguments_are_refused(monkeypatch, tmp_path, argv):
    m = _Main(monkeypatch, tmp_path, healthy=True)
    with pytest.raises(SystemExit):
        fulltext.main(argv)
    assert m.calls == []


def test_the_exit_status_is_1_for_a_failed_look_and_2_when_a_top_up_is_owed(monkeypatch, tmp_path):
    _Main(monkeypatch, tmp_path, healthy=True, counts={"retrieval_failed": 1, "epmc_unavailable": 3})
    with pytest.raises(SystemExit) as stop:
        fulltext.main(["--arm"])
    assert stop.value.code == 1
    _Main(monkeypatch, tmp_path, healthy=True, counts={"epmc_unavailable": 3})
    with pytest.raises(SystemExit) as stop:
        fulltext.main(["--arm"])
    assert stop.value.code == 2
    _Main(monkeypatch, tmp_path, healthy=True)
    fulltext.main(["--arm"])  # settled: returns normally, exit status 0


# ---- fix round 2 -------------------------------------------------------------------------------------------------------------------

def _first_control_passes_then(second):
    """Every record's full-text request answers 500; the first control answers JATS; the next control does `second()`."""
    state = {"controls": 0}

    def get(url):
        if "europepmc" in url and url.endswith("/fullTextXML"):
            if "PMC2927996" in url or "PMC6618179" in url:
                state["controls"] += 1
                return JATS if state["controls"] == 1 else second(url)
            raise urllib.error.HTTPError(url, 500, "err", None, None)
        not_found(url)
    return get


def _interrupt(url):
    raise KeyboardInterrupt


def test_n1_a_run_interrupted_before_the_end_control_leaves_the_record_owed_not_settled(tmp_path):
    """The reviewer's scenario: a record-level 5xx is believed (control passed), then the run is interrupted during the end control. The
    row on disk must be the safe state, owed, and the gate and the log must see it."""
    from pem import armgate
    log = importlib.import_module("14e_backward_fulltext_log")
    root = make_arm(tmp_path, [("pmid:1", "1", "", "One", "2001", "PMC11", "An abstract.")])
    with pytest.raises(KeyboardInterrupt):
        fulltext.run(_first_control_passes_then(_interrupt), lambda u: b"", root, arm=True)
    row = read_arm_status(root).iloc[0]
    assert (row["fulltext_status"], row["source"]) == ("abstract_only", "epmc_unavailable")  # owed, not epmc_5xx_record_level
    with pytest.raises(armgate.ArmRetrievalOwed, match="pmid:1"):
        armgate.read_arm_status(root)
    assert log.counts(root)["fulltext_owed_top_up"][0] == 1


def test_n1_the_row_is_promoted_to_a_settled_absence_only_after_the_end_control_passes(tmp_path):
    root = make_arm(tmp_path, [("pmid:1", "1", "", "One", "2001", "PMC11", "An abstract.")])
    fulltext.run(_first_control_passes_then(lambda url: JATS), lambda u: b"", root, arm=True)
    assert read_arm_status(root).iloc[0]["source"] == "epmc_5xx_record_level"


def _pmc_5xx_world():
    """No Europe PMC (never asked), PubMed Central answers 500 for the record and 200 JATS for its controls."""
    def get(url):
        if "eutils" in url:
            if "id=2927996" in url or "id=6618179" in url:
                return JATS
            raise urllib.error.HTTPError(url, 500, "err", None, None)
        not_found(url)
    return get


def test_n2_a_pmc_5xx_while_europe_pmc_was_skipped_is_owed(tmp_path):
    from pem import armgate
    root = make_arm(tmp_path, [("pmid:5", "5", "", "Five", "2001", "PMC2366574", "An abstract.")])
    inside = fulltext.oa_subset(lambda url: LISTING)
    counts = fulltext.run(_pmc_5xx_world(), lambda u: b"", root, arm=True, epmc_available=False, in_oa_subset=inside)
    row = read_arm_status(root).iloc[0]
    assert (row["fulltext_status"], row["source"]) == ("abstract_only", "epmc_unavailable") and counts["epmc_unavailable"] == 1
    with pytest.raises(armgate.ArmRetrievalOwed):
        armgate.read_arm_status(root)


def test_n2_a_pmcid_outside_the_open_access_subset_keeps_its_settled_pmc_absence(tmp_path):
    root = make_arm(tmp_path, [("pmid:6", "6", "", "Six", "2002", "PMC2070023", "An abstract.")])
    inside = fulltext.oa_subset(lambda url: LISTING)
    fulltext.run(_pmc_5xx_world(), lambda u: b"", root, arm=True, epmc_available=False, in_oa_subset=inside)
    assert read_arm_status(root).iloc[0]["source"] == "pmc_5xx_record_level"  # Europe PMC was never a route for it


def test_n3_every_control_verdict_is_persisted_with_timestamp_status_bytes_and_the_stage_that_asked(tmp_path):
    root = make_arm(tmp_path, [("pmid:1", "1", "", "One", "2001", "PMC11", "An abstract.")])
    path = root / "data/fulltext/epmc_control_backward.csv"
    fulltext._record_control({"timestamp": "t0", "service": "epmc", "pmcid": "PMC2927996", "http_status": 200, "bytes": 5, "healthy": True,
                              "forced": False, "stage": "start"}, path)
    down = lambda url: (_ for _ in ()).throw(urllib.error.HTTPError(url, 500, "down", None, __import__("io").BytesIO(b"x" * 19600)))  # noqa: E731
    fulltext.run(_first_control_passes_then(down), lambda u: b"", root, arm=True,
                 control_sink=lambda v: fulltext._record_control(v, path))
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    assert list(table["stage"]) == ["start", "record_5xx", "end"]
    assert list(table["http_status"]) == ["200", "200", "500"] and list(table["bytes"])[2] == "19600"
    assert list(table["healthy"]) == ["True", "True", "False"] and all(table["timestamp"])
