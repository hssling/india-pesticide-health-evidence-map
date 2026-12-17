import json
import urllib.error

import fitz

from pem.fulltext import fetch, sections

JATS = """<article><front><article-meta><title-group><article-title>Kdr in An. culicifacies</article-title>
</title-group><abstract><p>We tested DDT.</p></abstract></article-meta></front><body>
<sec><title>Introduction</title><p>Malaria is old news.</p></sec>
<sec sec-type="methods"><title>Materials and methods</title><p>WHO tube tests with 4% DDT.</p></sec>
<sec><title>Results</title><p>Mortality was 42%.</p>
<table-wrap><caption><p>Table 1. Mortality by district</p></caption><table><tr><td>Koraput</td><td>42</td></tr></table>
</table-wrap><fig><caption><p>Figure 1. Map of sites</p></caption></fig></sec>
<sec><title>Discussion</title><p>Our results agree with others.</p></sec></body>
<back><ref-list><ref><mixed-citation>Smith 2001 Lancet</mixed-citation></ref></ref-list></back></article>"""


def test_sections_keep_methods_results_tables_drop_intro_discussion_refs():
    text = sections(JATS)
    for kept in ("Kdr in An. culicifacies", "We tested DDT", "WHO tube tests", "Mortality was 42%", "Koraput",
                 "Table 1. Mortality by district", "Figure 1. Map of sites"):
        assert kept in text
    for dropped in ("Malaria is old news", "agree with others", "Smith 2001"):
        assert dropped not in text


def test_a_404_gives_not_obtained(tmp_path):
    def get(url):
        raise urllib.error.HTTPError(url, 404, "not found", None, None)
    assert fetch(dict(key="pmid:1", pmcid="PMC123"), get, tmp_path) == (None, "not_obtained")
    assert fetch(dict(key="pmid:2", pmcid=""), get, tmp_path) == (None, "not_obtained")


def test_an_author_pdf_overrides_not_obtained(tmp_path):
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Results: mortality 91% with deltamethrin 0.05%")
    doc.save(tmp_path / "pmid_3.pdf")

    def get(url):
        raise urllib.error.HTTPError(url, 404, "not found", None, None)
    text, source = fetch(dict(key="pmid:3", pmcid=""), get, tmp_path)
    assert source == "author_pdf" and "mortality 91%" in text


def test_europepmc_xml_is_used_first(tmp_path):
    def get(url):
        assert "PMC123/fullTextXML" in url
        return JATS
    text, source = fetch(dict(key="pmid:4", pmcid="PMC123"), get, tmp_path)
    assert source == "epmc_oa" and "Mortality was 42%" in text


def _pdf_bytes(text):
    doc = fitz.open()
    page = doc.new_page()
    for i, line in enumerate(text.split("\n")):
        page.insert_text((72, 72 + 14 * i), line)
    return doc.tobytes()


def _no_xml(url):
    if "openalex" in url:
        return json.dumps({"locations": [
            {"is_oa": True, "pdf_url": "https://journal.example/x.pdf", "source": {"display_name": "J Vector Borne Dis"}},
            {"is_oa": False, "pdf_url": "https://paywall.example/y.pdf", "source": {"display_name": "Closed"}}]})
    raise urllib.error.HTTPError(url, 404, "not found", None, None)


BODY = "Methods: WHO tube tests\nResults: mortality 62% with malathion 5%\n" + "Mosquitoes were exposed for one hour in WHO tubes.\n" * 40


def test_openalex_open_access_pdf_is_used_after_pmc(tmp_path):
    asked = []

    def get_bytes(url):
        asked.append(url)
        return _pdf_bytes(BODY)
    text, source = fetch(dict(key="pmid:5", pmcid="", pmid="5", doi=""), _no_xml, tmp_path, get_bytes, tmp_path)
    assert source == "openalex_oa" and "mortality 62%" in text
    assert asked == ["https://journal.example/x.pdf"]  # never the closed copy
    assert (tmp_path / "pmid_5.pdf").exists()


def test_a_refusing_site_or_a_scanned_pdf_gives_not_obtained(tmp_path):
    def refuses(url):
        raise urllib.error.HTTPError(url, 403, "forbidden", None, None)

    def scanned(url):
        return _pdf_bytes("")

    def html(url):
        return b"<html>Please log in</html>"
    for get_bytes in (refuses, scanned, html):
        assert fetch(dict(key="pmid:6", pmcid="", pmid="6", doi=""), _no_xml, tmp_path, get_bytes,
                     tmp_path) == (None, "not_obtained")


def test_the_author_pdf_comes_first(tmp_path):
    (tmp_path / "pmid_7.pdf").write_bytes(_pdf_bytes("Results: mortality 91% with deltamethrin 0.05%"))

    def get(url):
        raise AssertionError("no network call when the author supplied the PDF")
    text, source = fetch(dict(key="pmid:7", pmcid="PMC9", pmid="7", doi=""), get, tmp_path, get, tmp_path)
    assert source == "author_pdf"


def test_openalex_is_asked_by_doi_when_there_is_no_pmid(tmp_path):
    seen = []

    def get(url):
        seen.append(url)
        return _no_xml(url)
    fetch(dict(key="doi:10.1/abc", pmcid="", pmid="", doi="10.1/abc"), get, tmp_path, lambda u: b"", tmp_path)
    assert any("api.openalex.org/works/doi:10.1/abc" in u for u in seen)


def test_only_web_links_are_downloaded(tmp_path):
    def get(url):
        if "openalex" in url:
            return json.dumps({"locations": [{"is_oa": True, "pdf_url": "file:///C:/secret.pdf"},
                                             {"is_oa": True, "pdf_url": "ftp://host/x.pdf"}]})
        raise urllib.error.HTTPError(url, 404, "not found", None, None)

    def get_bytes(url):
        raise AssertionError(f"must not open {url}")
    assert fetch(dict(key="pmid:8", pmcid="", pmid="8", doi=""), get, tmp_path, get_bytes, tmp_path) == (
        None, "not_obtained")
