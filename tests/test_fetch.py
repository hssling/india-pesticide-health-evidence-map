import io
import urllib.error

import pytest

from pem.fetch import http_get


class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def err(code):
    return urllib.error.HTTPError("u", code, "x", {}, None)


def opener(replies, seen):
    def open_(request, timeout):
        seen.append(request)
        item = replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return Reply(item)

    return open_


def test_busy_or_broken_server_is_retried_without_contact_details():
    seen, waits = [], []
    assert http_get("https://x", opener([err(500), err(429), b"ok"], seen), waits.append) == "ok"
    assert len(seen) == 3 and len([w for w in waits if w >= 2]) == 2
    assert "@" not in seen[0].headers["User-agent"]


def test_gives_up_loudly_and_does_not_retry_a_bad_request():
    seen = []
    with pytest.raises(urllib.error.HTTPError):
        http_get("https://x", opener([err(503)] * 9, seen), lambda s: None)
    assert len(seen) == 5
    seen = []
    with pytest.raises(urllib.error.HTTPError):
        http_get("https://x", opener([err(400)] * 9, seen), lambda s: None)
    assert len(seen) == 1


def test_textbook_chapters_returned_by_pubmed_are_read_too():
    from pem.search import parse_pubmed
    xml = ('<PubmedBookArticle><BookDocument><PMID Version="1">42</PMID><ArticleIdList>'
           '<ArticleId IdType="bookaccession">NBK1</ArticleId></ArticleIdList><Book><BookTitle>StatPearls</BookTitle>'
           '<PubDate><Year>2026</Year></PubDate></Book><ArticleTitle>Tinea</ArticleTitle><Abstract>'
           '<AbstractText>A.</AbstractText></Abstract></BookDocument></PubmedBookArticle>'
           '<PubmedArticle><PMID>7</PMID><ArticleTitle>x</ArticleTitle></PubmedArticle>')
    book, article = sorted(parse_pubmed(xml), key=lambda r: r.pmid != "42")
    assert (book.pmid, book.title, book.journal, book.year, book.abstract) == ("42", "Tinea", "StatPearls", "2026", "A.")
    assert article.pmid == "7"


def test_a_search_that_shifts_while_paging_is_run_again_and_repeats_are_not_counted_twice():
    import json
    from pem.fetch import search_europepmc
    row = lambda i: {"id": str(i), "source": "MED", "pmid": str(i), "title": f"t{i}"}  # noqa: E731
    first = {"hitCount": 2, "nextCursorMark": "*", "resultList": {"result": [row(1), row(2), row(3)]}}
    good = {"hitCount": 3, "nextCursorMark": "*", "resultList": {"result": [row(1), row(2), row(3), row(3)]}}
    replies = [first, good]
    assert [r.pmid for r in search_europepmc("q", lambda u: json.dumps(replies.pop(0)))] == ["1", "2", "3"]
    with pytest.raises(RuntimeError, match="found 3 of 2"):
        search_europepmc("q", lambda u: json.dumps(first))


def test_http_get_can_return_bytes_and_use_a_shorter_timeout():
    seen, used = [], []

    def open_(request, timeout):
        used.append(timeout)
        return Reply(b"%PDF-1.4 \xe2")
    assert http_get("https://x", open_, lambda s: None, raw=True, timeout=45) == b"%PDF-1.4 \xe2"
    assert used == [45]


# E-1: the registered strings are several thousand characters long, beyond what a GET request line carries, so a long
# query is POSTed (NCBI esearch and Europe PMC searchPOST both accept a form body) and a short one is still a GET.
def test_a_long_query_is_posted_and_a_short_one_is_a_get():
    import json
    from pem.fetch import EPMC_POST, EUTILS, URL_LIMIT, search_europepmc, search_pubmed
    long_q = "x" * (URL_LIMIT + 10)
    sent = []

    def get(url):
        sent.append(("GET", url))
        return json.dumps({"esearchresult": {"count": "0", "idlist": []}})

    def post(url, body):
        sent.append(("POST", url, body))
        return json.dumps({"esearchresult": {"count": "0", "idlist": []}})
    assert search_pubmed("short", get, post) == [] and sent[-1][0] == "GET"
    assert search_pubmed(long_q, get, post) == []
    assert sent[-1][0] == "POST" and sent[-1][1] == EUTILS + "esearch.fcgi" and long_q in sent[-1][2]
    with pytest.raises(ValueError, match="post"):
        search_pubmed(long_q, get)          # never truncated, never sent as a URL that the server would cut
    page = {"hitCount": 0, "resultList": {"result": []}}
    sent.clear()
    assert search_europepmc(long_q, lambda u: json.dumps(page), post=lambda u, b: sent.append((u, b)) or json.dumps(page)) == []
    assert sent and sent[0][0] == EPMC_POST and long_q in sent[0][1]


def test_http_post_sends_a_form_body_and_no_contact_details():
    from pem.fetch import http_post
    seen = []
    assert http_post("https://x", "a=1", opener([b"ok"], seen), lambda s: None) == "ok"
    assert seen[0].data == b"a=1" and seen[0].headers["Content-type"] == "application/x-www-form-urlencoded"
    assert "@" not in seen[0].headers["User-agent"]
