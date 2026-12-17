"""Run a search to the last record and check the count. get(url) -> response text is supplied by the runner."""
import json
import time
import urllib.error
import urllib.request
from urllib.parse import quote

from pem.search import parse_europepmc, parse_pubmed

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&resultType=core&pageSize=1000"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
PUBMED_LIMIT, BATCH = 9999, 200


AGENT = {"User-Agent": "nexus-studies-search/1.0"}  # no contact details go to outside services


def http_get(url, opener=urllib.request.urlopen, sleep=time.sleep, tries=5, timeout=120, raw=False):
    """GET with a pause between requests; a busy or failing server is retried, then the error is raised."""
    for attempt in range(1, tries + 1):
        sleep(0.4)
        try:
            with opener(urllib.request.Request(url, headers=AGENT), timeout=timeout) as reply:
                data = reply.read()
                return data if raw else data.decode("utf-8")
        except urllib.error.HTTPError as error:
            if attempt == tries or (error.code < 500 and error.code != 429):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == tries:
                raise
        sleep(2 * attempt)


def _check(found, total):
    if found != total:
        raise RuntimeError(f"found {found} of {total} records")


def _europepmc_once(query, get):
    """All pages of one pass, each record once, with the count the database reported last."""
    records, seen, cursor, total = [], set(), "*", 0
    while True:
        page = json.loads(get(f"{EPMC}&cursorMark={quote(cursor)}&query={quote(query)}"))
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


def search_europepmc(query, get, passes=3):
    """The index is updated while we page, so an unequal pass is repeated; a lasting mismatch stops the run."""
    for _ in range(passes):
        records, total = _europepmc_once(query, get)
        if len(records) == total:
            return records
    _check(len(records), total)


def search_pubmed(query, get):
    found = json.loads(get(f"{EUTILS}esearch.fcgi?db=pubmed&retmode=json&retmax={PUBMED_LIMIT}&term={quote(query)}"))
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
