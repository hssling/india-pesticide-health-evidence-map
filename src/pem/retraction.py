"""Retraction check for the records that passed title and abstract screening (Phase 2, Task 6).

`check_pmid` reads the PubMed record's publication types; `check_doi` reads Crossref. Each returns one of three words:

  retracted      the record is a retracted paper or a retraction notice (the notice is also a retraction signal);
  not_retracted  the service answered with a record and nothing in it says retracted;
  unreachable    anything else: a timeout, an error status, a refused or empty or unreadable reply, a reply that is not
                 the record. `unreachable` is NOT evidence either way, so the record STAYS IN THE STUDY and is checked again.

What counts as retracted (four signals; any one is enough, which makes the check sensitive on purpose, since its failure
mode is citing a retracted paper as evidence):
  1. PubMed publication type "Retracted Publication" on the record itself (the ReferenceList is ignored);
  2. PubMed publication type "Retraction of Publication" (the notice is also a retraction signal);
  3. a PubMed `CommentsCorrections` link of type RetractionIn (the record names its own retraction);
  4. Crossref: `type` "retraction", or an `update-to` (this work is a notice) or `updated-by` (this work was retracted)
     entry of type retraction. Withdrawals and removals are not counted.

A record is `not_retracted` only if EVERY service it can be asked about answered and none said retracted. If a service
failed and none said retracted, the verdict is `unreachable`, even when the other service answered clean: a table that said
"not_retracted" for a record one service was never successfully asked about would make "all records were checked" false.
`retracted` from either service always stands. The `source` column lists the services that answered (those that said
retracted, if any), then `failed:<service>` for each that did not, so "nobody answered" (`failed:pubmed;failed:crossref`) and
"one answered clean, one failed" (`pubmed;failed:crossref`) can be told apart; `no_identifier` means there was nothing to ask.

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
    PubMed and, if it has a DOI, in Crossref too; one with only a DOI, in Crossref. `retracted` from either stands;
    `not_retracted` only if every service asked answered; anything else is `unreachable` (see the module docstring for the
    `source` format). Every record is kept."""
    rows = []
    for record in records:
        pmid, doi = _clean(record.get("pmid")), _clean(record.get("doi"))
        answers = {}
        if pmid:
            answers["pubmed"] = check_pmid(pmid, get)
        if doi:
            answers["crossref"] = check_doi(doi, get)
        answered = [name for name, word in answers.items() if word != "unreachable"]
        failed = [f"failed:{name}" for name, word in answers.items() if word == "unreachable"]
        found = [name for name, word in answers.items() if word == "retracted"]
        if found:
            verdict = "retracted"
        elif answers and not failed:
            verdict = "not_retracted"
        else:
            verdict = "unreachable"
        source = ";".join((found or answered) + failed) if answers else "no_identifier"
        rows.append({"key": record["key"], "pmid": pmid, "doi": doi, "verdict": verdict, "checked_on": today,
                     "source": source})
    return pd.DataFrame(rows, columns=COLUMNS, dtype=str)
