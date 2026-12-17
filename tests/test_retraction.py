"""The retraction check: a service that cannot be reached must never remove a paper, and a clean verdict must be about the
record asked for. The PubMed fixtures follow the live XML read on 2026-12-17 (PMID 9500320, retracted; PMID 20137807, notice)."""
import json
import re
import socket
import urllib.error
from urllib.parse import unquote

import pytest

from pem.retraction import check_all, check_doi, check_pmid


def raises_timeout(url):
    raise TimeoutError("timed out")


def http_error(code):
    def get(url):
        raise urllib.error.HTTPError(url, code, "status", None, None)
    return get


def pubmed(*types, pmid="1", links=(), body_extra=""):
    """A live-shaped PubmedArticleSet: types in the order given, double-quoted attributes, the article's own PMID first and
    the PMIDs of linked papers nested in CommentsCorrections, and a cited paper in the ReferenceList."""
    kinds = "".join(f'<PublicationType UI="D0">{t}</PublicationType>' for t in types)
    comments = "".join(f'<CommentsCorrections RefType="{r}"><RefSource>J</RefSource><PMID Version="1">99</PMID>'
                       "</CommentsCorrections>" for r in links)
    return ('<?xml version="1.0"?><PubmedArticleSet><PubmedArticle><MedlineCitation Status="MEDLINE">'
            f'<PMID Version="1">{pmid}</PMID><Article><PublicationTypeList>{kinds}</PublicationTypeList></Article>'
            f"<CommentsCorrectionsList>{comments}</CommentsCorrectionsList>{body_extra}</MedlineCitation>"
            '<PubmedData><ReferenceList><Reference><Citation>A cited paper</Citation></Reference></ReferenceList>'
            "</PubmedData></PubmedArticle></PubmedArticleSet>")


XML_RETRACTED = pubmed("Journal Article", "Retracted Publication")
XML_RETRACTION_OF = pubmed("Journal Article", "Retraction of Publication")
XML_CLEAN = pubmed("Journal Article")
# the retraction signal FIRST, and ALONE (the shapes the first version of the parser missed: it swallowed the first type)
XML_RETRACTED_FIRST = pubmed("Retracted Publication", "Journal Article")
XML_RETRACTED_ONLY = pubmed("Retracted Publication")
XML_NOTICE_ONLY = pubmed("Retraction Notice", links=("RetractionOf",))  # PMID 20137807 as PubMed serves it


def crossref(doi="10.1/x", kind="journal-article", **relations):
    return json.dumps({"status": "ok", "message": {"DOI": doi, "type": kind, **relations}})


CROSSREF_CLEAN = crossref()
CROSSREF_RETRACTED = crossref(**{"updated-by": [{"type": "retraction", "DOI": "10.1/n"}]})
CROSSREF_NOTICE = crossref(**{"update-to": [{"type": "retraction", "DOI": "10.1/x0"}]})


def echo(pubmed_reply=None, crossref_reply=None, crossref_error=None, pubmed_error=None):
    """A fake service that answers about whichever id it is asked for (so a record's own id is always echoed back)."""
    def get(url):
        if "crossref" in url:
            if crossref_error:
                raise crossref_error
            return crossref_reply(unquote(url.split("/works/")[1]))
        if pubmed_error:
            raise pubmed_error
        return pubmed_reply(re.search(r"id=(\d+)", url).group(1))
    return get


CLEAN = echo(lambda p: pubmed("Journal Article", pmid=p), lambda d: crossref(d))


# ---- the rule that matters most: a failure is never a retraction ---------------------------------------------------

def test_a_service_that_cannot_be_reached_is_never_a_retraction():
    assert check_pmid("1", raises_timeout) == "unreachable"
    assert check_doi("10.1/x", raises_timeout) == "unreachable"


@pytest.mark.parametrize("error", [TimeoutError("t"), ConnectionError("c"), OSError("o"), socket.timeout("s"),
                                   urllib.error.URLError("down"), urllib.error.HTTPError("u", 503, "busy", None, None),
                                   urllib.error.HTTPError("u", 403, "no", None, None), RuntimeError("boom"),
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
    assert calls == []  # nothing to ask


# ---- C1: the retraction type FIRST or ALONE must be seen ------------------------------------------------------------

def test_c1_a_retraction_type_listed_first_is_retracted():
    assert check_pmid("1", lambda u: XML_RETRACTED_FIRST) == "retracted"


def test_c1_a_retraction_type_that_is_the_only_type_is_retracted():
    assert check_pmid("1", lambda u: XML_RETRACTED_ONLY) == "retracted"


def test_c1_the_live_notice_shape_is_caught_by_its_only_type_and_by_its_link():
    assert check_pmid("1", lambda u: XML_NOTICE_ONLY) == "retracted"
    only_link = pubmed("Journal Article", links=("RetractionOf",))
    assert check_pmid("1", lambda u: only_link) == "retracted"


def test_c1_the_type_list_tag_is_not_a_type():
    assert check_pmid("1", lambda u: pubmed()) == "not_retracted"  # an empty list: nothing, and not a swallowed first type


# ---- the positive and negative readings ----------------------------------------------------------------------------

def test_a_pubmed_record_typed_retracted_publication_is_retracted():
    assert check_pmid("1", lambda u: XML_RETRACTED) == "retracted"


def test_a_retraction_notice_is_also_caught_under_the_old_and_the_live_label():
    assert check_pmid("1", lambda u: XML_RETRACTION_OF) == "retracted"
    assert check_pmid("1", lambda u: pubmed("Journal Article", "Retraction Notice")) == "retracted"


def test_a_retraction_in_link_is_caught():
    xml = pubmed("Journal Article", links=("RetractionIn",))
    assert check_pmid("1", lambda u: xml) == "retracted"


def test_other_comment_links_are_not_retractions():
    xml = pubmed("Journal Article", links=("CommentIn", "ExpressionOfConcernIn", "ErratumIn"))
    assert check_pmid("1", lambda u: xml) == "not_retracted"


def test_a_clean_pubmed_record_is_not_retracted():
    assert check_pmid("1", lambda u: XML_CLEAN) == "not_retracted"


def test_a_retraction_word_in_the_reference_list_does_not_count():
    xml = pubmed("Journal Article").replace("A cited paper", "<PublicationType>Retracted Publication</PublicationType>")
    assert check_pmid("1", lambda u: xml) == "not_retracted"


def test_the_pubmed_request_names_the_pmid_and_carries_no_contact_detail():
    urls = []
    check_pmid("12345", lambda u: urls.append(u) or pubmed("Journal Article", pmid="12345"))
    assert "id=12345" in urls[0] and "@" not in urls[0] and "email" not in urls[0] and "tool=" not in urls[0]


def test_a_record_with_no_pmid_is_checked_by_doi_against_crossref():
    assert check_doi("10.1/x", lambda u: CROSSREF_RETRACTED) == "retracted"


def test_a_crossref_retraction_notice_is_caught():
    assert check_doi("10.1/x", lambda u: CROSSREF_NOTICE) == "retracted"
    assert check_doi("10.1/x", lambda u: crossref(kind="retraction")) == "retracted"


def test_a_crossref_correction_is_not_a_retraction():
    reply = crossref(**{"updated-by": [{"type": "correction", "DOI": "10.1/c"}]})
    assert check_doi("10.1/x", lambda u: reply) == "not_retracted"
    assert check_doi("10.1/x", lambda u: CROSSREF_CLEAN) == "not_retracted"


def test_the_crossref_request_quotes_the_doi_and_carries_no_contact_detail():
    urls = []
    check_doi("10.1002/(SICI)1097 x<y>", lambda u: urls.append(u) or CROSSREF_CLEAN)
    assert urls[0].startswith("https://api.crossref.org/works/10.1002") and " " not in urls[0]
    assert "mailto" not in urls[0] and "<" not in urls[0]


# ---- M1: an empty answer is not an answer ----------------------------------------------------------------------------

@pytest.mark.parametrize("reply", ['{"status":"ok","message":{}}', '{"status":"ok"}', '{"message":null}', '{"message":[]}',
                                   '{"message":{"type":"journal-article"}}'])
def test_m1_a_crossref_reply_with_an_empty_or_missing_message_is_unreachable(reply):
    assert check_doi("10.1/x", lambda u: reply) == "unreachable"


# ---- M2: the answer must be about the record asked for ----------------------------------------------------------------

def test_m2_a_pubmed_reply_about_another_pmid_is_unreachable_not_clean():
    assert check_pmid("1", lambda u: pubmed("Journal Article", pmid="2")) == "unreachable"
    assert check_pmid("1", lambda u: pubmed("Retracted Publication", pmid="2")) == "unreachable"  # nor retracted: not ours


def test_m2_the_comment_link_pmid_is_not_mistaken_for_the_articles_own():
    # the nested link carries PMID 99; the request is for 99 but the article's own PMID is 1: still a mismatch
    assert check_pmid("99", lambda u: pubmed("Journal Article", pmid="1", links=("CommentIn",))) == "unreachable"


def test_m2_a_leading_zero_pmid_matches():
    assert check_pmid("007", lambda u: pubmed("Journal Article", pmid="7")) == "not_retracted"


def test_m2_a_crossref_reply_about_another_doi_is_unreachable_not_clean():
    assert check_doi("10.1/x", lambda u: crossref("10.9/other")) == "unreachable"


def test_m2_doi_case_is_ignored():
    assert check_doi("10.1/ABC", lambda u: crossref("10.1/abc")) == "not_retracted"


# ---- M3: Crossref 404 is an answer: it does not hold the DOI ---------------------------------------------------------

def test_m3_a_crossref_404_is_an_answer_not_a_failure():
    assert check_doi("10.1/x", http_error(404)) == "not_retracted"
    row = check_all([{"key": "k", "pmid": "", "doi": "10.1/x"}], http_error(404), "2026-12-18").iloc[0]
    assert row["verdict"] == "not_retracted" and row["source"] == "crossref(not_held)"


@pytest.mark.parametrize("code", [403, 429, 500, 503])
def test_m3_every_other_status_stays_a_failure(code):
    assert check_doi("10.1/x", http_error(code)) == "unreachable"


def test_m3_a_pubmed_404_is_still_a_failure():
    assert check_pmid("1", http_error(404)) == "unreachable"


# ---- check_all: required and supplementary queries ----------------------------------------------------------------------

def test_check_all_records_the_date_columns_and_the_signal_that_fired():
    table = check_all([{"key": "k", "pmid": "1", "doi": ""}], echo(lambda p: pubmed("Retracted Publication", pmid=p)), "2026-12-18")
    assert list(table.columns) == ["key", "pmid", "doi", "verdict", "checked_on", "source", "signal"]
    assert table.iloc[0].to_dict() == {"key": "k", "pmid": "1", "doi": "", "verdict": "retracted", "checked_on": "2026-12-18",
                                       "source": "pubmed", "signal": "pubmed_type:Retracted Publication"}


def test_a_retracted_paper_and_a_notice_are_told_apart_by_the_signal():
    paper = check_all([{"key": "k", "pmid": "1", "doi": ""}], echo(lambda p: pubmed("Retracted Publication", pmid=p, links=("RetractionIn",))), "d").iloc[0]
    notice = check_all([{"key": "k", "pmid": "1", "doi": ""}], echo(lambda p: pubmed("Retraction Notice", pmid=p, links=("RetractionOf",))), "d").iloc[0]
    assert paper["signal"] == "pubmed_type:Retracted Publication;pubmed_link:RetractionIn"
    assert notice["signal"] == "pubmed_type:Retraction Notice;pubmed_link:RetractionOf"
    crossref_row = check_all([{"key": "k", "pmid": "", "doi": "10.1/x"}], echo(crossref_reply=lambda d: CROSSREF_NOTICE), "d").iloc[0]
    assert crossref_row["signal"] == "crossref_update-to:retraction"


def test_a_supplementary_crossref_query_that_finds_a_retraction_stands():
    get = echo(lambda p: pubmed("Journal Article", pmid=p), lambda d: crossref(d, **{"updated-by": [{"type": "retraction"}]}))
    row = check_all([{"key": "k", "pmid": "1", "doi": "10.1/x"}], get, "2026-12-18").iloc[0]
    assert row["verdict"] == "retracted" and row["source"] == "crossref" and row["signal"] == "crossref_updated-by:retraction"


def test_i2_a_failed_supplementary_crossref_does_not_block_a_clean_pubmed_answer():
    get = echo(lambda p: pubmed("Journal Article", pmid=p), crossref_error=TimeoutError("down"))
    row = check_all([{"key": "k", "pmid": "1", "doi": "10.1/x"}], get, "2026-12-18").iloc[0]
    assert row["verdict"] == "not_retracted" and row["source"] == "pubmed;failed:crossref(supplementary)"


def test_i2_a_failed_required_pubmed_query_is_unreachable_even_if_crossref_is_clean():
    get = echo(crossref_reply=lambda d: crossref(d), pubmed_error=TimeoutError("down"))
    row = check_all([{"key": "k", "pmid": "1", "doi": "10.1/x"}], get, "2026-12-18").iloc[0]
    assert row["verdict"] == "unreachable" and row["source"] == "crossref;failed:pubmed"


def test_i2_a_doi_only_record_requires_crossref():
    row = check_all([{"key": "k", "pmid": "", "doi": "10.1/x"}], raises_timeout, "2026-12-18").iloc[0]
    assert row["verdict"] == "unreachable" and row["source"] == "failed:crossref"


def test_both_services_down_is_unreachable_and_the_source_names_both_failures():
    row = check_all([{"key": "k", "pmid": "1", "doi": "10.1/x"}], raises_timeout, "2026-12-18").iloc[0]
    assert row["verdict"] == "unreachable" and row["source"] == "failed:pubmed;failed:crossref(supplementary)"


def test_both_services_clean_is_not_retracted_and_the_source_names_both():
    row = check_all([{"key": "k", "pmid": "1", "doi": "10.1/x"}], CLEAN, "2026-12-18").iloc[0]
    assert row["verdict"] == "not_retracted" and row["source"] == "pubmed;crossref" and row["signal"] == ""


def test_a_retraction_found_by_one_service_stands_even_if_the_other_is_down():
    get = echo(lambda p: pubmed("Retracted Publication", pmid=p), crossref_error=TimeoutError("down"))
    row = check_all([{"key": "k", "pmid": "1", "doi": "10.1/x"}], get, "2026-12-18").iloc[0]
    assert row["verdict"] == "retracted" and row["source"] == "pubmed;failed:crossref(supplementary)"


def test_a_record_with_no_identifier_says_so_in_the_source():
    row = check_all([{"key": "k", "pmid": "", "doi": ""}], raises_timeout, "2026-12-18").iloc[0]
    assert row["verdict"] == "unreachable" and row["source"] == "no_identifier"


def test_check_all_keeps_every_record_in_order_and_reads_ids_as_text():
    records = [{"key": "a", "pmid": "007", "doi": ""}, {"key": "b", "pmid": "", "doi": "10.1/x"}, {"key": "c", "pmid": "", "doi": ""}]
    table = check_all(records, CLEAN, "2026-12-18")
    assert list(table["key"]) == ["a", "b", "c"] and list(table["pmid"]) == ["007", "", ""]
    assert list(table["verdict"]) == ["not_retracted", "not_retracted", "unreachable"]


def test_dev_5_logs_the_wider_retraction_check_with_its_direction():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith("| DEV-5 |"))
    assert "17 December 2026" in row and "| no (" in row and "MORE retractions" in row
    for fact in ("RetractionIn", "RetractionOf", "Retraction Notice", "updated-by", "update-to", "supplementary", "required"):
        assert fact in row, fact
    assert "## DEV-5 in full" in text
