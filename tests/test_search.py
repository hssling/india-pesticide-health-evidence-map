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
