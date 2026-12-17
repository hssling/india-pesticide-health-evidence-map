"""Run a search to the last record and check the count. get(url) -> response text is supplied by the runner."""
import json
import time
import urllib.error
import urllib.request
from urllib.parse import quote

from pem.search import parse_europepmc, parse_pubmed

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&resultType=core&pageSize=1000"
# EXERCISED LIVE ON 2026-12-17. The Europe PMC POST path (this endpoint and its form fields) was run against the live service
# on 2026-12-17 and returned the expected single record for `EXT_ID:1 AND SRC:MED`, so the transport is verified. Earlier the
# same day the service had been returning 503 and then 500 errors (an outage, not a fault in this code). The registered
# registered main and biomarker strings were then counted live, count only (1,796 and 1,142), after a first count of 74
# exposed unparenthesised `OR MESH:` terms; no record of either search has been retrieved. Because the service failed twice
# that day, Phase 2 runs `europepmc_preflight` (this smoke test and a count-only POST of the real main string) before any
# real search: Phase 2 does not start until both pass.
EPMC_POST = "https://www.ebi.ac.uk/europepmc/webservices/rest/searchPOST"
URL_LIMIT = 2000  # a longer request line is POSTed: the registered search strings run to several thousand characters
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
PUBMED_LIMIT, BATCH = 9999, 200


AGENT = {"User-Agent": "nexus-studies-search/1.0"}  # no contact details go to outside services


def http_get(url, opener=urllib.request.urlopen, sleep=time.sleep, tries=5, timeout=120, raw=False, data=None):
    """GET (POST when `data`, bytes, is given) with a pause between requests; a busy or failing server is retried, then
    the error is raised."""
    headers = AGENT if data is None else {**AGENT, "Content-Type": "application/x-www-form-urlencoded"}
    for attempt in range(1, tries + 1):
        sleep(0.4)
        try:
            with opener(urllib.request.Request(url, data=data, headers=headers), timeout=timeout) as reply:
                data = reply.read()
                return data if raw else data.decode("utf-8")
        except urllib.error.HTTPError as error:
            if attempt == tries or (error.code < 500 and error.code != 429):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == tries:
                raise
        sleep(2 * attempt)


def http_post(url, body, opener=urllib.request.urlopen, sleep=time.sleep, tries=5, timeout=120):
    """POST a form body (a str) with the same pause, retry and contact-free agent as `http_get`."""
    return http_get(url, opener, sleep, tries, timeout, data=body.encode("utf-8"))


def _need_post(post):
    if post is None:
        raise ValueError("this query is too long for a URL; pass post=pem.fetch.http_post so that it is sent in the body, "
                         "not truncated")


def _check(found, total):
    if found != total:
        raise RuntimeError(f"found {found} of {total} records")


def _europepmc_once(query, get, post=None):
    """All pages of one pass, each record once, with the count the database reported last."""
    records, seen, cursor, total = [], set(), "*", 0
    while True:
        url = f"{EPMC}&cursorMark={quote(cursor)}&query={quote(query)}"
        if len(url) <= URL_LIMIT:
            page = json.loads(get(url))
        else:
            _need_post(post)
            page = json.loads(post(EPMC_POST, f"format=json&resultType=core&pageSize=1000&cursorMark={quote(cursor)}"
                                              f"&query={quote(query)}"))
        total = page["hitCount"]
        batch = page["resultList"]["result"]
        for raw, record in zip(batch, parse_europepmc(page)):
            key = (raw.get("source"), raw.get("id") or raw.get("pmid") or raw.get("doi") or raw.get("title"))
            if key not in seen:
                seen.add(key)
                records.append(record)
        following = page.get("nextCursorMark")
        if not batch or not following or following == cursor:
            return records, total
        cursor = following


def search_europepmc(query, get, passes=3, post=None):
    """The index is updated while we page, so an unequal pass is repeated; a lasting mismatch stops the run."""
    for _ in range(passes):
        records, total = _europepmc_once(query, get, post)
        if len(records) == total:
            return records
    _check(len(records), total)


SMOKE_QUERY = "EXT_ID:1 AND SRC:MED"  # PMID 1 is one record, and a fixed one: the hit count must be exactly 1


def europepmc_post_smoke_test(post=http_post):
    """Send one trivial query through the Europe PMC POST path and check the reply. Returns the hit count (1) or raises.

    Phase 2 runs this before any real search and does not start until it passes. It is the only check that the POST
    endpoint, its form fields and the shape of its JSON reply are right; the unit tests use fakes. A reply that is not
    JSON, has no `hitCount`, or counts anything but one record raises, so a wrong parameter cannot pass as "no results".
    """
    reply = post(EPMC_POST, f"format=json&resultType=core&pageSize=1000&cursorMark=%2A&query={quote(SMOKE_QUERY)}")
    try:
        page = json.loads(reply)
        count = page["hitCount"]
        batch = page["resultList"]["result"]
    except (ValueError, KeyError, TypeError) as error:
        raise RuntimeError(f"Europe PMC POST smoke test: unexpected reply ({error!r}): {reply[:200]!r}") from error
    if count != 1 or len(batch) != 1:
        raise RuntimeError(f"Europe PMC POST smoke test: expected exactly 1 record for {SMOKE_QUERY!r}, got hitCount={count} "
                           f"and {len(batch)} results")
    return count


def europepmc_registered_count(query, post=http_post):
    """POST the real registered Europe PMC string count-only (`pageSize=1`) and return its integer `hitCount`, or raise.

    The smoke query proves the transport with a 20-character query; this proves that a registered string (thousands of
    characters) is accepted and counted. Phase 2 records the number as the Europe PMC count before any search runs. No
    record beyond the first is read; a non-integer, negative or missing `hitCount`, or a reply that is not JSON, raises.
    """
    reply = post(EPMC_POST, f"format=json&resultType=idlist&pageSize=1&cursorMark=%2A&query={quote(query)}")
    try:
        count = json.loads(reply)["hitCount"]
    except (ValueError, KeyError, TypeError) as error:
        raise RuntimeError(f"Europe PMC registered string: unexpected reply ({error!r}): {reply[:200]!r}") from error
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise RuntimeError(f"Europe PMC registered string: hitCount must be a non-negative integer, got {count!r}")
    return count


def europepmc_preflight(query, post=http_post):
    """Phase 2's precondition: the short smoke test and the count-only POST of the registered `main_europepmc` string, both
    against the live service. Returns {"smoke_hit_count": 1, "registered_hit_count": n}; record n before any search runs.
    Phase 2 does not start until both pass."""
    return {"smoke_hit_count": europepmc_post_smoke_test(post), "registered_hit_count": europepmc_registered_count(query, post)}


def search_pubmed(query, get, post=None):
    url = f"{EUTILS}esearch.fcgi?db=pubmed&retmode=json&retmax={PUBMED_LIMIT}&term={quote(query)}"
    if len(url) <= URL_LIMIT:
        found = json.loads(get(url))
    else:
        _need_post(post)
        found = json.loads(post(f"{EUTILS}esearch.fcgi", f"db=pubmed&retmode=json&retmax={PUBMED_LIMIT}&term={quote(query)}"))
    found = found["esearchresult"]
    total, ids = int(found["count"]), found["idlist"]
    if total > PUBMED_LIMIT:
        raise RuntimeError(f"{total} records exceed the {PUBMED_LIMIT} that one search returns; split the query by year")
    _check(len(ids), total)
    records = []
    for i in range(0, len(ids), BATCH):
        records += parse_pubmed(get(f"{EUTILS}efetch.fcgi?db=pubmed&retmode=xml&id={','.join(ids[i:i + BATCH])}"))
    _check(len(records), total)
    return records
