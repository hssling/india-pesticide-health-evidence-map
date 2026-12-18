"""Phase 2, Task 15, step 5: the arm's missing journal, language, pmcid and publication types are fetched, never guessed."""
import importlib
import io
import json
import urllib.error

import pandas as pd

meta = importlib.import_module("14b_backward_metadata")
COLUMNS = ["key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources"]


def _table(*rows):
    out = [{**dict.fromkeys(COLUMNS, ""), "sources": "backward", **r} for r in rows]
    return pd.DataFrame(out, columns=COLUMNS, dtype=str)


def _pubmed_article(pmid, journal="Ann Foo", language="eng", pmc="PMC123", types=("Journal Article", "Review")):
    pmc_xml = f'<ArticleId IdType="pmc">{pmc}</ArticleId>' if pmc else ""
    return (f"<PubmedArticle><MedlineCitation><PMID Version=\"1\">{pmid}</PMID><Article><Journal><ISOAbbreviation>{journal}"
            f"</ISOAbbreviation></Journal><ArticleTitle>T</ArticleTitle><Language>{language}</Language><PublicationTypeList>"
            + "".join(f"<PublicationType UI=\"D1\">{t}</PublicationType>" for t in types)
            + f"</PublicationTypeList></Article></MedlineCitation><PubmedData><ArticleIdList>{pmc_xml}</ArticleIdList>"
              "</PubmedData></PubmedArticle>")


def _crossref(doi, journal="Crossref J", language="en", kind="journal-article"):
    message = {"DOI": doi, "type": kind, "container-title": [journal] if journal else []}
    if language:
        message["language"] = language
    return json.dumps({"message": message})


def _http(code):
    return urllib.error.HTTPError("u", code, "m", {}, io.BytesIO())


def fake(pubmed=None, crossref=None, calls=None):
    """get(url): PubMed efetch returns the articles for the requested ids (in reverse order, missing ones absent); Crossref
    answers per DOI from `crossref` (a str reply, or an exception to raise)."""
    pubmed, crossref = pubmed or {}, crossref or {}

    def get(url):
        if calls is not None:
            calls.append(url)
        if "efetch" in url:
            ids = url.split("id=")[1].split(",")
            return "<PubmedArticleSet>" + "".join(pubmed[i] for i in reversed(ids) if i in pubmed) + "</PubmedArticleSet>"
        doi = url.split("/works/")[1].replace("%2F", "/")
        reply = crossref[doi]
        if isinstance(reply, Exception):
            raise reply
        return reply
    return get


def test_pubmed_fills_by_pmid_and_keeps_the_openalex_type_beside_the_pubmed_types():
    table = _table({"key": "pmid:1", "pmid": "1", "pub_types": "article"}, {"key": "pmid:2", "pmid": "2", "pub_types": "review"})
    out, stats = meta.fill(table, fake(pubmed={"1": _pubmed_article("1", journal="Ann One", pmc="PMC9"),
                                                "2": _pubmed_article("2", journal="Ann Two", language="fre", pmc="")}))
    one, two = out.set_index("key").loc["pmid:1"], out.set_index("key").loc["pmid:2"]
    assert (one.journal, one.language, one.pmcid) == ("Ann One", "eng", "PMC9")
    assert (two.journal, two.language, two.pmcid) == ("Ann Two", "fre", "")  # no PMC id: left empty, not invented
    assert one.pub_types == "article;Journal Article;Review" and stats["pubmed_answered"] == 2


def test_a_pmid_pubmed_does_not_return_is_left_empty():
    out, stats = meta.fill(_table({"key": "pmid:5", "pmid": "5"}), fake())
    assert out.loc[0, ["journal", "language", "pmcid"]].tolist() == ["", "", ""] and stats["pubmed_answered"] == 0


def test_crossref_fills_a_doi_only_record_and_never_guesses_otherwise():
    table = _table({"key": "doi:10.1/a", "doi": "10.1/a"}, {"key": "doi:10.1/b", "doi": "10.1/b"},
                   {"key": "doi:10.1/c", "doi": "10.1/c"}, {"key": "doi:10.1/d", "doi": "10.1/d"})
    out, stats = meta.fill(table, fake(crossref={
        "10.1/a": _crossref("10.1/a"), "10.1/b": _http(404), "10.1/c": _http(503),
        "10.1/d": _crossref("10.9/other")}))  # a reply about another DOI is not an answer
    got = out.set_index("key")
    assert got.loc["doi:10.1/a", ["journal", "language", "pub_types"]].tolist() == ["Crossref J", "eng", "crossref:journal-article"]
    for key in ("doi:10.1/b", "doi:10.1/c", "doi:10.1/d"):
        assert got.loc[key, ["journal", "language", "pmcid", "pub_types"]].tolist() == ["", "", "", ""]
    assert (stats["crossref_answered"], stats["crossref_not_held"], stats["crossref_failed"]) == (1, 1, 2)


def test_crossref_languages_are_mapped_to_pubmed_codes_and_an_unknown_one_is_left_empty():
    table = _table({"key": "doi:10.1/a", "doi": "10.1/a"}, {"key": "doi:10.1/b", "doi": "10.1/b"})
    out, _ = meta.fill(table, fake(crossref={"10.1/a": _crossref("10.1/a", language="de"),
                                             "10.1/b": _crossref("10.1/b", language="xx")}))
    assert out["language"].tolist() == ["ger", ""]  # 'xx' is not a code we can map, so it is not guessed


def test_pubmed_comes_first_and_crossref_only_fills_what_is_still_empty():
    table = _table({"key": "pmid:1", "pmid": "1", "doi": "10.1/a"})
    calls = []
    out, _ = meta.fill(table, fake(pubmed={"1": _pubmed_article("1", journal="Ann One")},
                                   crossref={"10.1/a": _crossref("10.1/a", journal="Other Name", language="fr")}, calls=calls))
    assert out.loc[0, "journal"] == "Ann One" and out.loc[0, "language"] == "eng"
    assert not any("/works/" in c for c in calls)  # PubMed answered everything fillable: Crossref is not asked


def test_a_record_with_neither_identifier_is_untouched_and_nothing_is_asked_for_it():
    calls = []
    table = _table({"key": "title:x", "title": "No ids", "pub_types": "article"})
    out, _ = meta.fill(table, fake(calls=calls))
    assert out.equals(table) and calls == []


def test_filling_twice_changes_nothing_and_asks_only_for_what_is_still_missing():
    table = _table({"key": "pmid:1", "pmid": "1", "pub_types": "article"}, {"key": "doi:10.1/a", "doi": "10.1/a"})
    get = fake(pubmed={"1": _pubmed_article("1")}, crossref={"10.1/a": _crossref("10.1/a")})
    once, _ = meta.fill(table, get)
    calls = []
    twice, _ = meta.fill(once, fake(pubmed={"1": _pubmed_article("1")}, crossref={"10.1/a": _crossref("10.1/a")}, calls=calls))
    assert twice.equals(once) and calls == []


def test_the_counts_are_taken_from_the_table():
    table = _table({"key": "pmid:1", "pmid": "1", "pub_types": "article"}, {"key": "doi:10.1/a", "doi": "10.1/a", "pub_types": "article"},
                   {"key": "title:x", "title": "x", "pub_types": "article"})
    out, _ = meta.fill(table, fake(pubmed={"1": _pubmed_article("1", pmc="")}, crossref={"10.1/a": _crossref("10.1/a", language="")}))
    assert meta.fill_counts(out) == {"journal": 2, "language": 1, "pmcid": 0, "pub_types": 2}
