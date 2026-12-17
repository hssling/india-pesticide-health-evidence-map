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


# F-3: the Europe PMC POST path was verified live on 2026-12-17 (after a same-day outage). Phase 2 must still run the
# smoke test below against the live service and see it pass before any real search. It is skipped unless PEM_LIVE=1, so
# the suite stays offline; a unit test checks the smoke test itself with fakes.
def test_the_europepmc_post_path_is_marked_as_exercised_live_and_the_smoke_test_is_the_gate():
    import inspect
    import pem.fetch as fetch
    source = inspect.getsource(fetch)
    assert "EXERCISED LIVE ON 2026-12-17" in source and "NOT YET EXERCISED" not in source
    assert "503 and then 500 errors" in source and "after a first count of 74" in source and "no record of either search has been retrieved" in source
    assert "Phase 2 does not start until both pass" in source
    assert callable(fetch.europepmc_post_smoke_test)


def test_the_smoke_test_posts_one_trivial_query_and_demands_exactly_one_record():
    import json
    from pem.fetch import EPMC_POST, europepmc_post_smoke_test
    sent = []
    good = json.dumps({"hitCount": 1, "resultList": {"result": [{"source": "MED", "id": "1"}]}})
    assert europepmc_post_smoke_test(lambda u, b: sent.append((u, b)) or good) == 1
    assert sent[0][0] == EPMC_POST and "EXT_ID%3A1" in sent[0][1] and sent[0][1].startswith("format=json")
    for bad in (json.dumps({"hitCount": 0, "resultList": {"result": []}}),          # a wrong parameter reads as "no results"
                json.dumps({"hitCount": 7, "resultList": {"result": [{}]}}),
                json.dumps({"errCode": 400, "errMsg": "bad request"}),
                "<html>500 Internal Server Error</html>"):
        with pytest.raises(RuntimeError, match="smoke test"):
            europepmc_post_smoke_test(lambda u, b, bad=bad: bad)


@pytest.mark.skipif(__import__("os").environ.get("PEM_LIVE") != "1", reason="live network test; Phase 2 runs it with PEM_LIVE=1")
def test_LIVE_europepmc_post_smoke_test_passes_against_the_real_service():
    from pem.fetch import europepmc_post_smoke_test
    assert europepmc_post_smoke_test() == 1


# G-1 (independent check): the short smoke query proves the transport but not that the registered strings (8.9k and 10.2k
# characters) can be sent. Phase 2's precondition also POSTs the real `main_europepmc` string count-only (pageSize=1) and
# requires an integer hitCount, which is recorded as the Europe PMC count before any search runs.
def test_the_registered_europepmc_string_is_counted_by_post_with_page_size_one_and_an_integer_is_required():
    import json
    from pem.fetch import EPMC_POST, europepmc_registered_count
    long_q = "x" * 9000
    sent = []

    def post(url, body):
        sent.append((url, body))
        return json.dumps({"hitCount": 1234, "resultList": {"result": [{"id": "1"}]}})
    assert europepmc_registered_count(long_q, post) == 1234
    assert sent[0][0] == EPMC_POST and "pageSize=1&" in sent[0][1] and long_q in sent[0][1]
    for bad in (json.dumps({"hitCount": "12", "resultList": {"result": []}}),   # a string is not a count
                json.dumps({"hitCount": True, "resultList": {"result": []}}),
                json.dumps({"hitCount": -1}),
                json.dumps({"errCode": 500, "errMsg": "Internal Server Error"}),
                "<html>504 Gateway Time-out</html>"):
        with pytest.raises(RuntimeError, match="registered string"):
            europepmc_registered_count(long_q, lambda u, b, bad=bad: bad)


def test_the_preflight_runs_both_checks_and_returns_the_count_to_record():
    import json
    from pem.fetch import europepmc_preflight
    replies = iter([json.dumps({"hitCount": 1, "resultList": {"result": [{"id": "1"}]}}),
                    json.dumps({"hitCount": 77, "resultList": {"result": []}})])
    out = europepmc_preflight("q " * 5000, lambda u, b: next(replies))
    assert out == {"smoke_hit_count": 1, "registered_hit_count": 77}


@pytest.mark.skipif(__import__("os").environ.get("PEM_LIVE") != "1", reason="live network test; Phase 2 runs it with PEM_LIVE=1")
def test_LIVE_europepmc_registered_main_string_posts_and_returns_an_integer_count():
    from pathlib import Path
    from pem.fetch import europepmc_preflight
    from pem.queries import build_queries
    query = build_queries(Path(__file__).resolve().parents[1] / "data/search/evidence_map.yaml")["main_europepmc"]
    out = europepmc_preflight(query)
    print("Europe PMC registered main string hitCount:", out)
    assert out["smoke_hit_count"] == 1 and isinstance(out["registered_hit_count"], int)


@pytest.mark.skipif(__import__("os").environ.get("PEM_LIVE") != "1", reason="live network test; run with PEM_LIVE=1")
def test_LIVE_a_bare_mesh_term_discards_the_chain_before_it_and_a_parenthesised_one_does_not():
    """17 Dec 2026: bare 4,561,780 with and without glioma*; parenthesised 3,017,038 then 3,089,629 (counts drift slightly)."""
    from pem.fetch import europepmc_registered_count as count
    base = count('TITLE_ABS:cancer* OR MESH:"Neoplasms"')
    assert abs(count('TITLE_ABS:cancer* OR TITLE_ABS:glioma* OR MESH:"Neoplasms"') - base) <= 50   # the added term changes nothing
    paren = count('TITLE_ABS:cancer* OR (MESH:"Neoplasms")')
    assert count('TITLE_ABS:cancer* OR TITLE_ABS:glioma* OR (MESH:"Neoplasms")') - paren > 10_000   # here it counts
    assert base > paren   # in isolation the bare form widens
