"""Identifiers for a record that has a title and nothing else: the title lookup of the backward arm's retrieval (Task 16).

The plan names three places to look for open full text (Europe PMC, PubMed Central, OpenAlex) and no fourth. A record with no PMID,
no DOI and no PMCID cannot be fetched from any of them by identifier, so its title is searched in two of those same services,
Europe PMC's search and OpenAlex's, to learn the identifiers; the full-text step then runs unchanged.

A title is a weak key, so a hit is taken only if its title is the record's title after case, punctuation and spacing are ignored,
its year (if both sides have one) is within one year, and exactly one paper matches. A near title is another paper, and a
wrong paper's full text is a worse result than none. An empty title is refused (`pem.backward.title_query`).
"""
import json
import re
import xml.etree.ElementTree as ET
from urllib.parse import quote

from pem.backward import title_query

EPMC_SEARCH = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query={}&format=xml&resultType=lite&pageSize=25"
OPENALEX_SEARCH = "https://api.openalex.org/works?search={}&per-page=10&select=id,title,publication_year,doi,ids"


def normalise(title):
    """Lower case, letters and digits only, single spaces."""
    return " ".join(re.sub(r"[\W_]+", " ", str(title or "").lower()).split())


def epmc_url(record):
    phrase = title_query(record).replace('"', " ").replace("\\", " ")
    return EPMC_SEARCH.format(quote(f'TITLE:"{phrase}"', safe=""))


def openalex_url(record):
    return OPENALEX_SEARCH.format(quote(title_query(record).replace('"', " "), safe=""))


def _year_ok(want, got):
    want, got = str(want or "").strip(), str(got or "").strip()
    if not (want.isdigit() and got.isdigit()):
        return True  # a side with no year cannot disagree
    return abs(int(want) - int(got)) <= 1


def _unique(candidates):
    """The one paper the candidates describe, or None if there are none or two different papers (differing DOIs, PMIDs or PMCIDs)."""
    if not candidates:
        return None
    for field in ("doi", "pmid", "pmcid"):
        if len({c[field].lower() for c in candidates if c[field]}) > 1:
            return None
    merged = {field: next((c[field] for c in candidates if c[field]), "") for field in ("pmid", "pmcid", "doi")}
    return merged if any(merged.values()) else None


def match_epmc(xml, record):
    """{pmid, pmcid, doi} of the single Europe PMC hit whose title equals the record's, else None."""
    want = normalise(record.get("title"))
    found = []
    for result in ET.fromstring(xml).iter("result"):
        text = {child.tag: " ".join("".join(child.itertext()).split()) for child in result}
        if normalise(text.get("title")) == want and _year_ok(record.get("year"), text.get("pubYear")):
            found.append({"pmid": text.get("pmid", ""), "pmcid": text.get("pmcid", ""), "doi": text.get("doi", "")})
    return _unique(found)


def match_openalex(body, record):
    """{pmid, pmcid, doi} of the single OpenAlex hit whose title equals the record's, else None."""
    want = normalise(record.get("title"))
    found = []
    for work in json.loads(body).get("results") or []:
        if normalise(work.get("title")) == want and _year_ok(record.get("year"), work.get("publication_year")):
            ids = work.get("ids") or {}
            doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", str(work.get("doi") or ""), flags=re.I)
            pmid = str(ids.get("pmid") or "").rstrip("/").rsplit("/", 1)[-1]
            found.append({"pmid": pmid, "pmcid": "", "doi": doi})
    return _unique(found)


def resolve_by_title(record, get):
    """(identifiers, via) for a record with a title and no identifier: Europe PMC's search first, then OpenAlex's; ({}, "") if neither
    holds exactly one paper with that title. `get(url)` is the runner's watched getter, so a failing service is a failure, not an
    absence; an error from it propagates."""
    found = match_epmc(get(epmc_url(record)), record)
    if found:
        return found, "europepmc"
    found = match_openalex(get(openalex_url(record)), record)
    return (found, "openalex") if found else ({}, "")
