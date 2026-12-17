"""The retraction check: a service that cannot be reached must never remove a paper."""
import json
import socket
import urllib.error

import pytest

from pem.retraction import check_all, check_doi, check_pmid


def raises_timeout(url):
    raise TimeoutError("timed out")


def pubmed(*types, extra=""):
    kinds = "".join(f"<PublicationType UI='D0'>{t}</PublicationType>" for t in types)
    return ("<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID Version='1'>1</PMID><Article>"
            f"<PublicationTypeList>{kinds}</PublicationTypeList></Article>{extra}</MedlineCitation>"
            "<PubmedData><ReferenceList><Reference><Citation>A cited paper</Citation></Reference></ReferenceList></PubmedData>"
            "</PubmedArticle></PubmedArticleSet>")


XML_RETRACTED = pubmed("Journal Article", "Retracted Publication")
XML_RETRACTION_OF = pubmed("Journal Article", "Retraction of Publication")
XML_CLEAN = pubmed("Journal Article")


def crossref(kind="journal-article", **relations):
    return json.dumps({"status": "ok", "message": {"DOI": "10.1/x", "type": kind, **relations}})


CROSSREF_CLEAN = crossref()
CROSSREF_RETRACTED = crossref(**{"updated-by": [{"type": "retraction", "DOI": "10.1/n"}]})
CROSSREF_NOTICE = crossref(**{"update-to": [{"type": "retraction", "DOI": "10.1/x0"}]})


# ---- the rule that matters most: a failure is never a retraction ---------------------------------------------------

def test_a_service_that_cannot_be_reached_is_never_a_retraction():
    assert check_pmid("1", raises_timeout) == "unreachable"
    assert check_doi("10.1/x", raises_timeout) == "unreachable"


@pytest.mark.parametrize("error", [TimeoutError("t"), ConnectionError("c"), OSError("o"), socket.timeout("s"),
                                   urllib.error.URLError("down"), urllib.error.HTTPError("u", 503, "busy", None, None),
                                   urllib.error.HTTPError("u", 404, "no", None, None), RuntimeError("boom"),
                                   ValueError("v"), KeyError("k")])
def test_any_exception_from_the_fetcher_is_unreachable(error):
    def get(url):
        raise error
    assert check_pmid("1", get) == "unreachable"
    assert check_doi("10.1/x", get) == "unreachable"


@pytest.mark.parametrize("reply", ["", "not xml at all <<<", "<html>Service Unavailable</html>", "{}", "[]", "null",
                                   "<PubmedArticleSet></PubmedArticleSet>"])
def test_a_reply_that_is_not_a_record_is_unreachable_not_clean(reply):
    assert check_pmid("1", lambda u: reply) == "unreachable"
    assert check_doi("10.1/x", lambda u: reply) == "unreachable"


def test_an_unreachable_record_stays_in_the_study_and_is_not_marked_retracted():
    table = check_all([{"key": "k", "pmid": "1", "doi": "10.1/x"}], raises_timeout, "2026-12-18")
    assert list(table["verdict"]) == ["unreachable"]


def test_a_record_with_no_pmid_and_no_doi_is_unreachable_not_clean():
    calls = []
    table = check_all([{"key": "k", "pmid": "", "doi": ""}], lambda u: calls.append(u) or "", "2026-12-18")
    assert list(table["verdict"]) == ["unreachable"] and list(table["checked_on"]) == ["2026-12-18"]
    assert calls == []  # nothing to ask about


# ---- the positive and negative readings ----------------------------------------------------------------------------

def test_a_pubmed_record_typed_retracted_publication_is_retracted():
    assert check_pmid("1", lambda u: XML_RETRACTED) == "retracted"


def test_a_retraction_notice_is_also_caught():
    assert check_pmid("1", lambda u: XML_RETRACTION_OF) == "retracted"


def test_a_retraction_in_link_is_caught():
    xml = pubmed("Journal Article", extra="<CommentsCorrectionsList><CommentsCorrections RefType='RetractionIn'>"
                                          "<PMID>9</PMID></CommentsCorrections></CommentsCorrectionsList>")
    assert check_pmid("1", lambda u: xml) == "retracted"


def test_a_clean_pubmed_record_is_not_retracted():
    assert check_pmid("1", lambda u: XML_CLEAN) == "not_retracted"


def test_a_retraction_word_in_the_reference_list_does_not_count():
    xml = pubmed("Journal Article").replace("A cited paper", "<PublicationType>Retracted Publication</PublicationType>")
    assert check_pmid("1", lambda u: xml) == "not_retracted"


def test_the_pubmed_request_names_the_pmid_and_carries_no_contact_detail():
    urls = []
    check_pmid("12345", lambda u: urls.append(u) or XML_CLEAN)
    assert "id=12345" in urls[0] and "@" not in urls[0] and "email" not in urls[0] and "tool=" not in urls[0]


def test_a_record_with_no_pmid_is_checked_by_doi_against_crossref():
    assert check_doi("10.1/x", lambda u: CROSSREF_RETRACTED) == "retracted"


def test_a_crossref_retraction_notice_is_caught():
    assert check_doi("10.1/x", lambda u: CROSSREF_NOTICE) == "retracted"
    assert check_doi("10.1/x", lambda u: crossref("retraction")) == "retracted"


def test_a_crossref_correction_is_not_a_retraction():
    reply = crossref(**{"updated-by": [{"type": "correction", "DOI": "10.1/c"}]})
    assert check_doi("10.1/x", lambda u: reply) == "not_retracted"
    assert check_doi("10.1/x", lambda u: CROSSREF_CLEAN) == "not_retracted"


def test_the_crossref_request_quotes_the_doi_and_carries_no_contact_detail():
    urls = []
    check_doi("10.1002/(SICI)1097 x<y>", lambda u: urls.append(u) or CROSSREF_CLEAN)
    assert urls[0].startswith("https://api.crossref.org/works/10.1002") and " " not in urls[0]
    assert "mailto" not in urls[0] and "<" not in urls[0]


# ---- check_all -----------------------------------------------------------------------------------------------------

def test_check_all_records_the_date_and_columns():
    table = check_all([{"key": "k", "pmid": "1", "doi": ""}], lambda u: XML_RETRACTED, "2026-12-18")
    assert list(table.columns) == ["key", "pmid", "doi", "verdict", "checked_on", "source"]
    assert table.iloc[0].to_dict() == {"key": "k", "pmid": "1", "doi": "", "verdict": "retracted",
                                       "checked_on": "2026-12-18", "source": "pubmed"}


def test_a_pubmed_record_is_also_checked_against_crossref_and_either_can_retract():
    def get(url):
        return CROSSREF_RETRACTED if "crossref" in url else XML_CLEAN
    row = check_all([{"key": "k", "pmid": "1", "doi": "10.1/x"}], get, "2026-12-18").iloc[0]
    assert row["verdict"] == "retracted" and row["source"] == "crossref"


def test_a_record_is_not_cleared_by_one_service_when_the_other_failed_crossref_down():
    def get(url):
        if "crossref" in url:
            raise TimeoutError("down")
        return XML_CLEAN
    row = check_all([{"key": "k", "pmid": "1", "doi": "10.1/x"}], get, "2026-12-18").iloc[0]
    assert row["verdict"] == "unreachable"
    assert row["source"] == "pubmed;failed:crossref"  # answered clean, one failed: told apart from "nobody answered"


def test_a_record_is_not_cleared_by_one_service_when_the_other_failed_pubmed_down():
    def get(url):
        if "crossref" not in url:
            raise TimeoutError("down")
        return CROSSREF_CLEAN
    row = check_all([{"key": "k", "pmid": "1", "doi": "10.1/x"}], get, "2026-12-18").iloc[0]
    assert row["verdict"] == "unreachable" and row["source"] == "crossref;failed:pubmed"


def test_both_services_down_is_unreachable_and_the_source_names_both_failures():
    row = check_all([{"key": "k", "pmid": "1", "doi": "10.1/x"}], raises_timeout, "2026-12-18").iloc[0]
    assert row["verdict"] == "unreachable" and row["source"] == "failed:pubmed;failed:crossref"


def test_both_services_clean_is_not_retracted_and_the_source_names_both():
    row = check_all([{"key": "k", "pmid": "1", "doi": "10.1/x"}],
                    lambda u: CROSSREF_CLEAN if "crossref" in u else XML_CLEAN, "2026-12-18").iloc[0]
    assert row["verdict"] == "not_retracted" and row["source"] == "pubmed;crossref"


def test_a_retraction_found_by_one_service_stands_even_if_the_other_is_down():
    def get(url):
        if "crossref" in url:
            raise TimeoutError("down")
        return XML_RETRACTED
    row = check_all([{"key": "k", "pmid": "1", "doi": "10.1/x"}], get, "2026-12-18").iloc[0]
    assert row["verdict"] == "retracted" and row["source"] == "pubmed;failed:crossref"


def test_a_record_with_no_identifier_says_so_in_the_source():
    row = check_all([{"key": "k", "pmid": "", "doi": ""}], raises_timeout, "2026-12-18").iloc[0]
    assert row["verdict"] == "unreachable" and row["source"] == "no_identifier"


def test_check_all_keeps_every_record_in_order_and_reads_ids_as_text():
    records = [{"key": "a", "pmid": "007", "doi": ""}, {"key": "b", "pmid": "", "doi": "10.1/x"}, {"key": "c", "pmid": "", "doi": ""}]
    table = check_all(records, lambda u: CROSSREF_CLEAN if "crossref" in u else XML_CLEAN, "2026-12-18")
    assert list(table["key"]) == ["a", "b", "c"] and list(table["pmid"]) == ["007", "", ""]
    assert list(table["verdict"]) == ["not_retracted", "not_retracted", "unreachable"]
