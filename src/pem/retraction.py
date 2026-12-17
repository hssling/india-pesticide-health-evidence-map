"""Retraction check for the records that passed title and abstract screening (Phase 2, Task 6).

`check_pmid` reads the PubMed record's publication types and links; `check_doi` reads Crossref. Each returns one of three words:

  retracted      the record is a retracted paper or a retraction notice (a notice is not a study either);
  not_retracted  the service answered about THIS record and nothing in it says retracted;
  unreachable    anything else: a timeout, an error status, a refused or empty or unreadable reply, a reply about a different
                 record. `unreachable` is NOT evidence either way, so the record STAYS IN THE STUDY and is checked again.

Signals (any one is enough, which makes the check sensitive on purpose: its failure mode is citing a retracted paper as
evidence). The strings below were read from live PubMed XML on 2026-12-17 (PMID 9500320, a retracted paper, and PMID 20137807,
a retraction notice); the `signal` column of outputs/retractions.csv names the ones that fired.
  retracted paper   pubmed_type:Retracted Publication      (publication type, UI D016441)
                    pubmed_link:RetractionIn               (CommentsCorrections RefType: this record HAS been retracted)
                    crossref_updated-by:retraction         (an `updated-by` entry of type retraction: this work was retracted)
  retraction notice pubmed_type:Retraction Notice          (D016440, PubMed's current label; the protocol's older label
                    pubmed_type:Retraction of Publication   is accepted too)
                    pubmed_link:RetractionOf               (RefType: this record IS the notice of another paper's retraction)
                    crossref_update-to:retraction          (an `update-to` entry of type retraction: this work is a notice)
                    crossref_type:retraction               (Crossref's own type for a notice)
Withdrawals and removals are not counted. Both kinds leave the study (the protocol: a retraction notice is not a study) but the
signal tells a retracted paper from a notice.

Required and supplementary queries. The protocol asks PubMed for a record with a PMID, and Crossref only for a record with no
PMID. Those are the REQUIRED queries. The extra Crossref query for a record that already has a PMID is SUPPLEMENTARY: it can
only add detection. A record is `not_retracted` only if every required query answered and none said retracted. A required query
that failed makes it `unreachable`, even when another service answered clean. A supplementary query that failed is written to
`source` as `failed:crossref(supplementary)` and does not change the verdict; one that FINDS a retraction always stands.
`source` lists the services that answered (those that said retracted, if any), then each failure: `pubmed;failed:crossref(supplementary)`
(PubMed answered, the extra query failed), `failed:pubmed` (the required query failed), `crossref(not_held)` (Crossref
answered 404: it does not hold the DOI, which is an answer, not a transport failure), `no_identifier` (nothing to ask).

A reply must also be about the record asked for: the returned PMID or DOI must equal the requested one, and an empty reply is
not an answer. The rule that matters: any exception from the fetcher, and any reply that cannot be read as that record, is
`unreachable` (except Crossref's 404). A network failure must never be able to remove a paper, and a missing identifier is not
evidence of absence of a retraction. The requests carry no contact detail.
"""
import json
import re
import urllib.error
from urllib.parse import quote, unquote

import pandas as pd

PUBMED = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&retmode=xml&id={}"
CROSSREF = "https://api.crossref.org/works/{}"
# PubMed publication types that mean the record is retracted or is a notice (lower case, single spaced)
PUBMED_TYPES = {"retracted publication": "Retracted Publication", "retraction notice": "Retraction Notice",
                "retraction of publication": "Retraction of Publication"}
PUBMED_LINKS = ("RetractionIn", "RetractionOf")
COLUMNS = ["key", "pmid", "doi", "verdict", "checked_on", "source", "signal"]

_TYPE = re.compile(r"<PublicationType(?:\s[^>]*)?>(.*?)</PublicationType>", re.S)  # NOT <PublicationTypeList>: a bare
#                                                                                  `<PublicationType[^>]*>` matched it and lost the first type
_LINK = re.compile(r"<CommentsCorrections\s[^>]*RefType\s*=\s*[\"'](" + "|".join(PUBMED_LINKS) + r")[\"']")
_PMID = re.compile(r"<PMID(?:\s[^>]*)?>\s*(\d+)\s*</PMID>")


def _own_article(xml):
    """The article's own PubmedArticle text, without its ReferenceList (cited papers carry their own tags), or None."""
    match = re.search(r"<Pubmed(?:Book)?Article>.*?</Pubmed(?:Book)?Article>", xml, re.S)
    return None if match is None else re.sub(r"<ReferenceList>.*?</ReferenceList>", "", match.group(0), flags=re.S)


def _pubmed(pmid, get):
    """(verdict, signals) for one PMID."""
    try:
        article = _own_article(get(PUBMED.format(quote(str(pmid).strip()))))
        if article is None:
            return "unreachable", ()
        first = _PMID.search(article)  # the article's own PMID is the first one; later ones sit in its comment links
        if first is None or first.group(1).lstrip("0") != str(pmid).strip().lstrip("0"):
            return "unreachable", ()  # a reply about another record is not an answer about this one
        signals = []
        for kind in _TYPE.findall(article):
            label = PUBMED_TYPES.get(re.sub(r"\s+", " ", kind).strip().lower())
            if label:
                signals.append(f"pubmed_type:{label}")
        signals += [f"pubmed_link:{link}" for link in dict.fromkeys(_LINK.findall(article))]
        return ("retracted" if signals else "not_retracted"), tuple(dict.fromkeys(signals))
    except Exception:  # noqa: BLE001 - whatever went wrong, a failure to look is never a retraction
        return "unreachable", ()


def _crossref(doi, get):
    """(verdict, signals, note) for one DOI; note is `not_held` when Crossref answered 404."""
    try:
        message = json.loads(get(CROSSREF.format(quote(str(doi).strip(), safe="/"))))["message"]
        if not isinstance(message, dict) or not message:
            return "unreachable", (), ""  # an empty message is not an answer
        if str(message.get("DOI") or "").strip().lower() != unquote(str(doi)).strip().lower():
            return "unreachable", (), ""  # missing or about another record
        signals = []
        if str(message.get("type") or "").lower() == "retraction":
            signals.append("crossref_type:retraction")
        for key in ("updated-by", "update-to"):
            if any(str(u.get("type") or "").lower() == "retraction" for u in (message.get(key) or [])):
                signals.append(f"crossref_{key}:retraction")
        return ("retracted" if signals else "not_retracted"), tuple(signals), ""
    except urllib.error.HTTPError as error:
        # 404 = Crossref does not hold this DOI: a definite answer; every other status (403 and 401 included: a block is not an
        # answer; 06_fulltext.py's rule is the same) and any reply that does not parse is a failure to look
        return ("not_retracted", (), "not_held") if error.code == 404 else ("unreachable", (), "")
    except Exception:  # noqa: BLE001 - as above
        return "unreachable", (), ""


def check_pmid(pmid, get):
    """'retracted', 'not_retracted' or 'unreachable' from the PubMed record of `pmid`; `get(url)` returns the reply text."""
    return _pubmed(pmid, get)[0]


def check_doi(doi, get):
    """'retracted', 'not_retracted' or 'unreachable' from Crossref's record of `doi` (a 404 is not_retracted: Crossref does
    not hold the DOI, which `check_all` records as `crossref(not_held)`)."""
    return _crossref(doi, get)[0]


def _clean(value):
    return "" if value is None else str(value).strip()


def check_all(records, get, today):
    """One row per record, in order: key, pmid, doi, verdict, checked_on, source, signal. A record with a PMID is looked up in
    PubMed (required) and, if it has a DOI, also in Crossref (supplementary); one with only a DOI, in Crossref (required).
    `retracted` from any query stands; `not_retracted` only if every required query answered; anything else is `unreachable`
    (see the module docstring for `source` and `signal`). Every record is kept."""
    rows = []
    for record in records:
        pmid, doi = _clean(record.get("pmid")), _clean(record.get("doi"))
        asked = []  # (service, required, verdict, signals, note)
        if pmid:
            asked.append(("pubmed", True) + _pubmed(pmid, get) + ("",))
        if doi:
            asked.append(("crossref", not pmid) + _crossref(doi, get))
        found = [a for a in asked if a[2] == "retracted"]
        answered = [a for a in asked if a[2] != "unreachable"]
        failed = [a for a in asked if a[2] == "unreachable"]
        if found:
            verdict = "retracted"
        elif asked and all(a[2] != "unreachable" for a in asked if a[1]):
            verdict = "not_retracted"
        else:
            verdict = "unreachable"
        label = lambda a: a[0] + (f"({a[4]})" if a[4] else "")  # noqa: E731
        parts = [label(a) for a in (found or answered)] + [f"failed:{a[0]}" + ("" if a[1] else "(supplementary)") for a in failed]
        rows.append({"key": record["key"], "pmid": pmid, "doi": doi, "verdict": verdict, "checked_on": today,
                     "source": ";".join(parts) if asked else "no_identifier",
                     "signal": ";".join(dict.fromkeys(s for a in found for s in a[3]))})
    return pd.DataFrame(rows, columns=COLUMNS, dtype=str)
