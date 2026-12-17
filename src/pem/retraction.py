"""Retraction check for the records that passed title and abstract screening (Phase 2, Task 6).

`check_pmid` reads the PubMed record's publication types; `check_doi` reads Crossref. Each returns one of three words:

  retracted      the record is a retracted paper or a retraction notice (the notice is also a retraction signal);
  not_retracted  the service answered with a record and nothing in it says retracted;
  unreachable    anything else: a timeout, an error status, a refused or empty or unreadable reply, a reply that is not
                 the record. `unreachable` is NOT evidence either way, so the record STAYS IN THE STUDY and is checked again.

The rule that matters: any exception from the fetcher, and any reply that cannot be read as a record, is `unreachable`. A
network failure must never be able to remove a paper, and a missing identifier is not evidence of absence of a retraction
(a record with neither PMID nor DOI is `unreachable`, not `not_retracted`). The requests carry no contact detail.
"""
import json
import re
from urllib.parse import quote

import pandas as pd

PUBMED = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&retmode=xml&id={}"
CROSSREF = "https://api.crossref.org/works/{}"
RETRACTED_TYPES = {"retracted publication", "retraction of publication"}
COLUMNS = ["key", "pmid", "doi", "verdict", "checked_on", "source"]


def _own_article(xml):
    """The article's own PubmedArticle text, without its ReferenceList (cited papers carry their own tags), or None."""
    match = re.search(r"<Pubmed(?:Book)?Article>.*?</Pubmed(?:Book)?Article>", xml, re.S)
    return None if match is None else re.sub(r"<ReferenceList>.*?</ReferenceList>", "", match.group(0), flags=re.S)


def check_pmid(pmid, get):
    """'retracted', 'not_retracted' or 'unreachable' from the PubMed record of `pmid`; `get(url)` returns the reply text."""
    try:
        article = _own_article(get(PUBMED.format(quote(str(pmid).strip()))))
        if article is None:
            return "unreachable"
        types = {re.sub(r"\s+", " ", t).strip().lower() for t in re.findall(r"<PublicationType[^>]*>(.*?)</PublicationType>",
                                                                          article, re.S)}
        linked = re.search(r"<CommentsCorrections[^>]*RefType=[\"']RetractionIn[\"']", article)
        return "retracted" if types & RETRACTED_TYPES or linked else "not_retracted"
    except Exception:  # noqa: BLE001 - whatever went wrong, a failure to look is never a retraction
        return "unreachable"


def check_doi(doi, get):
    """'retracted', 'not_retracted' or 'unreachable' from Crossref's record of `doi`: its `type`, and the `update-to` (this
    work is a notice) and `updated-by` (this work has been retracted) relations of type retraction."""
    try:
        message = json.loads(get(CROSSREF.format(quote(str(doi).strip(), safe="/"))))["message"]
        if not isinstance(message, dict):
            return "unreachable"
        updates = [u for key in ("update-to", "updated-by") for u in (message.get(key) or [])]
        kinds = {str(message.get("type") or "").lower()} | {str(u.get("type") or "").lower() for u in updates}
        return "retracted" if "retraction" in kinds else "not_retracted"
    except Exception:  # noqa: BLE001 - as above
        return "unreachable"


def _clean(value):
    return "" if value is None else str(value).strip()


def check_all(records, get, today):
    """One row per record, in order: key, pmid, doi, verdict, checked_on, source. A record with a PMID is looked up in
    PubMed and, if it has a DOI, in Crossref too; one with only a DOI, in Crossref. `retracted` from either stands; else
    `not_retracted` if at least one answered; else `unreachable`. `source` names the services that gave the verdict (those
    that said retracted, or else those that answered; empty when none did). Every record is kept."""
    rows = []
    for record in records:
        pmid, doi = _clean(record.get("pmid")), _clean(record.get("doi"))
        answers = {}
        if pmid:
            answers["pubmed"] = check_pmid(pmid, get)
        if doi:
            answers["crossref"] = check_doi(doi, get)
        found = [name for name, word in answers.items() if word == "retracted"]
        clean = [name for name, word in answers.items() if word == "not_retracted"]
        verdict = "retracted" if found else "not_retracted" if clean else "unreachable"
        rows.append({"key": record["key"], "pmid": pmid, "doi": doi, "verdict": verdict, "checked_on": today,
                     "source": ";".join(found or clean)})
    return pd.DataFrame(rows, columns=COLUMNS, dtype=str)
