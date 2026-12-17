from pem.search import Record, dedupe, parse_europepmc, parse_pubmed

XML = """<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID Version="1">11</PMID><Article>
<Journal><ISOAbbreviation>Mycoses</ISOAbbreviation><JournalIssue><PubDate><Year>2020</Year></PubDate></JournalIssue></Journal>
<ArticleTitle>Azole <i>resistance</i> in India.</ArticleTitle><Abstract><AbstractText>One.</AbstractText>
<AbstractText>Two.</AbstractText></Abstract></Article></MedlineCitation><PubmedData><ArticleIdList>
<ArticleId IdType="doi">10.1/ABC</ArticleId></ArticleIdList></PubmedData></PubmedArticle></PubmedArticleSet>"""


def test_parsers_and_merge_on_pmid_doi_or_title_and_year():
    pm = parse_pubmed(XML)
    assert (pm[0].pmid, pm[0].doi, pm[0].year, pm[0].title, pm[0].abstract) == (
        "11", "10.1/abc", "2020", "Azole resistance in India.", "One. Two.")
    epmc = parse_europepmc({"resultList": {"result": [
        {"pmid": "11", "title": "Azole resistance in India", "pubYear": "2020"},
        {"id": "PPR9", "doi": "10.1/XYZ", "title": "Other", "pubYear": "2021"},
        {"id": "PPR10", "title": "Azole resistance in INDIA!", "pubYear": "2020"}]}})
    out = dedupe(pm + epmc + [Record("", "", "10.1/xyz", "Another title", "2021", "", "", {"hand"})])
    assert len(out) == 2
    assert out[0].sources == {"pubmed", "europepmc"} and out[1].sources == {"europepmc", "hand"}


# D-5 (final review I-5): language, pmcid and publication type are in the payloads the parsers already receive; the
# protocol needs them (a non-English count at each PRISMA stage, full-text retrieval by PMCID, the retraction check).
XML_FULL = """<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID Version="1">22</PMID><Article>
<Journal><ISOAbbreviation>Indian J Med Res</ISOAbbreviation><JournalIssue><PubDate><Year>2019</Year></PubDate></JournalIssue></Journal>
<ArticleTitle>Pesticides and cancer.</ArticleTitle><Abstract><AbstractText>Text.</AbstractText></Abstract>
<Language>hin</Language><Language>eng</Language>
<PublicationTypeList><PublicationType UI="D016428">Journal Article</PublicationType>
<PublicationType UI="D016441">Retracted Publication</PublicationType></PublicationTypeList></Article></MedlineCitation>
<PubmedData><ArticleIdList><ArticleId IdType="pubmed">22</ArticleId><ArticleId IdType="doi">10.2/DEF</ArticleId>
<ArticleId IdType="pmc">PMC123456</ArticleId></ArticleIdList>
<ReferenceList><Reference><ArticleIdList><ArticleId IdType="pmc">PMC999999</ArticleId></ArticleIdList></Reference></ReferenceList>
</PubmedData></PubmedArticle></PubmedArticleSet>"""


def test_pubmed_xml_carries_language_pmcid_and_publication_types():
    (r,) = parse_pubmed(XML_FULL)
    assert r.language == "hin;eng" and r.pmcid == "PMC123456"    # not the cited paper's PMC id
    assert r.pub_types == ("Journal Article", "Retracted Publication")


def test_pubmed_xml_without_the_fields_gives_empty_values_not_an_error():
    (r,) = parse_pubmed(XML)
    assert (r.language, r.pmcid, r.pub_types) == ("", "", ())


def test_europepmc_core_json_carries_language_pmcid_and_publication_types():
    (r,) = parse_europepmc({"resultList": {"result": [
        {"pmid": "5", "title": "T", "pubYear": "2020", "language": "spa", "pmcid": "PMC77",
         "pubTypeList": {"pubType": ["research-article", "Retraction of Publication"]}}]}})
    assert (r.language, r.pmcid) == ("spa", "PMC77") and r.pub_types == ("research-article", "Retraction of Publication")
    (bare,) = parse_europepmc({"resultList": {"result": [{"id": "PPR1", "title": "T", "pubYear": "2020"}]}})
    assert (bare.language, bare.pmcid, bare.pub_types) == ("", "", ())


def test_dedupe_keeps_whichever_copy_has_the_fields_and_unions_the_publication_types():
    pm = Record("", "7", "10.3/x", "A title", "2020", "J", "abs", {"pubmed"}, language="eng", pub_types=("Journal Article",))
    ep = Record("", "7", "", "A title", "2020", "J", "", {"europepmc"}, pmcid="PMC5", language="",
                pub_types=("Retracted Publication", "Journal Article"))
    (one,) = dedupe([pm, ep])
    assert (one.language, one.pmcid) == ("eng", "PMC5")
    assert set(one.pub_types) == {"Journal Article", "Retracted Publication"}
    (rev,) = dedupe([ep, pm])
    assert (rev.language, rev.pmcid) == ("eng", "PMC5")


def test_a_search_record_reaches_full_text_retrieval_by_its_pmcid(tmp_path):
    from dataclasses import asdict
    from pem.fulltext import fetch
    (r,) = parse_pubmed(XML_FULL)
    body = "<article><body>" + "<sec><title>Methods</title><p>" + "word " * 100 + "</p></sec>" + "</body></article>"
    seen = []

    def get(url):
        seen.append(url)
        return body
    text, source = fetch({**asdict(r), "key": "pmid:22"}, get, tmp_path)
    assert source == "epmc_oa" and "PMC123456" in seen[0]


# E-6 (final review M-6): the stage-wise non-English count needs a definition for a multi-language and an empty field.
def test_non_english_is_defined_for_multiple_and_for_empty_language_fields():
    from pem.search import is_non_english
    assert is_non_english("eng") is False and is_non_english("hin;eng") is False and is_non_english("ENG ") is False
    assert is_non_english("hin") is True and is_non_english("spa;fre") is True
    assert is_non_english("") is None and is_non_english(None) is None       # unknown: reported apart, never English
    assert is_non_english("und") is None                                       # PubMed's code for "undetermined"
