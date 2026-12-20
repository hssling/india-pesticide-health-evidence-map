"""Correction and erratum notices among the included papers (Task 29, DEV-25). A NEW module: nothing deposited is changed.

THE PROBLEM. `docs/ANALYSIS_PLAN.md` L211: "a retraction or correction notice is not a study". The retraction check (`pem.retraction`) looks for retractions only, and a correction
notice can carry the full text and the tables of the work it corrects (a PLOS ONE annotation notice did): the readers then code it as the study. This module is the check for a notice
that is NOT a retraction, and the table that excludes one.

THE CHECK (`pubmed_notices`, `crossref_notice`, `check_rows`). A paper with a PMID is looked up in PubMed (ONE efetch request for all of them): the publication type `Published Erratum`
makes it a notice, and its `ErratumFor` link names the corrected work. A paper with no PMID but a DOI is looked up in Crossref (`works/<doi>`): an `update-to` entry of type correction,
erratum or corrigendum makes it a notice and names the corrected DOI; so does a title that begins `Correction:`, `Erratum` or `Corrigendum` (the title is read to test it and is never
stored). A paper with neither (a title-only record) cannot be looked up and is `unchecked`, said so in the table and never counted as clear. An answer that does not come is an error,
never a "no".

THE TABLE (`data/extraction/correction_notices_backward.csv`, TABLE_COLUMNS) holds, for each included paper that is a notice, the exclusion it gets (`duplicate_text`: it is a report
of a work the study already holds), the work it corrects, the evidence in a word and the date it was looked up: ids and codes, never a title or a sentence of a paper. It is read strictly
at read time by `09_reconcile.paper_decisions(notices=)`, which turns an included paper into an exclusion ONLY for a paper the readers or the rule included, and refuses a row for any
other paper as stale. The registered round passes no table, so its outputs are what they were.
"""
import datetime
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote

import pandas as pd

TABLE_PATH = Path("data") / "extraction" / "correction_notices_backward.csv"
TABLE_COLUMNS = ["paper", "decision", "reason", "corrected_work", "evidence", "checked_on"]
CHECK_PATH = Path("outputs") / "correction_notice_check.csv"
CHECK_COLUMNS = ["paper", "source", "id_kind", "notice", "corrected_work", "checked_on", "basis"]
DECISION, REASON = "exclude", "duplicate_text"
DECIDED_BY = "correction notice (DEV-25)"
EVIDENCE = ("pubmed_published_erratum", "crossref_update_to_correction", "crossref_title_correction")
BASES = ("pubmed", "crossref", "crossref_not_held", "unchecked")
CROSSREF = "https://api.crossref.org/works/{}"
PUBMED = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&retmode=xml&id={}"
PUBMED_TYPE = "published erratum"
NOTICE_TYPES = ("correction", "erratum", "corrigendum")
_TITLE = re.compile(r"^\s*(?:correction|erratum|errata|corrigendum)\b", re.IGNORECASE)
_PAPER_ID = re.compile(r"^(?:pmid:\d+|doi:\S+)$")


def id_kind(paper) -> str:
    """`pmid`, `doi` or `title`: what a paper's key is made of (the key is `<kind>:<value>`)."""
    kind = str(paper).split(":", 1)[0]
    if kind not in ("pmid", "doi", "title"):
        raise ValueError(f"{paper!r} is not a pmid:, doi: or title: key")
    return kind


def pubmed_notices(xml) -> dict:
    """{pmid: corrected_work} for every PubmedArticle in an efetch reply that has the publication type `Published Erratum`; corrected_work is `pmid:<n>` from its `ErratumFor`
    link, or '' when it names none. `answered(xml)` lists the PMIDs the reply is about."""
    out = {}
    for article in ET.fromstring(xml).iter("PubmedArticle"):
        pmid = (article.findtext("MedlineCitation/PMID") or "").strip()
        types = {re.sub(r"\s+", " ", (t.text or "")).strip().lower() for t in article.iter("PublicationType")}
        if PUBMED_TYPE in types:
            links = [(c.findtext("PMID") or "").strip() for c in article.iterfind("MedlineCitation/CommentsCorrectionsList/CommentsCorrections")
                     if c.get("RefType") == "ErratumFor"]
            out[pmid] = f"pmid:{links[0]}" if links and links[0] else ""
    return out


def answered(xml) -> set:
    """The PMIDs a PubMed efetch reply holds an article for."""
    return {(a.findtext("MedlineCitation/PMID") or "").strip() for a in ET.fromstring(xml).iter("PubmedArticle")}


def crossref_notice(doi, text) -> tuple:
    """(notice, corrected_work, evidence) from Crossref's reply for `doi`. ValueError when the reply is not about this DOI."""
    message = json.loads(text)["message"]
    if not isinstance(message, dict) or str(message.get("DOI") or "").strip().lower() != unquote(str(doi)).strip().lower():
        raise ValueError(f"Crossref's reply is not about {doi}")
    for update in message.get("update-to") or []:
        if str(update.get("type") or "").lower() in NOTICE_TYPES:
            target = str(update.get("DOI") or "").strip().lower()
            return True, f"doi:{target}" if target else "", "crossref_update_to_correction"
    titles = message.get("title") or []
    if any(_TITLE.match(str(t)) for t in titles):
        return True, "", "crossref_title_correction"
    return False, "", ""


def check_rows(papers, pubmed_xml, crossref_text, today) -> pd.DataFrame:
    """One row (CHECK_COLUMNS) per `(paper, source)` of `papers`, in the order given. `pubmed_xml` is the efetch reply for every PMID paper (None when there is none) and
    `crossref_text(doi)` the Crossref reply text for a DOI paper, or None for a 404 (Crossref does not hold the DOI). ValueError when PubMed gave no article for a PMID asked about."""
    pmids = [p.split(":", 1)[1] for p, _ in papers if id_kind(p) == "pmid"]
    notices, held = (pubmed_notices(pubmed_xml), answered(pubmed_xml)) if pubmed_xml else ({}, set())
    absent = sorted(set(pmids) - held)
    if absent:
        raise ValueError(f"PubMed returned no article for {len(absent)} PMIDs, for example {absent[:5]}: a missing answer is not a clear one")
    rows = []
    for paper, source in papers:
        kind, value = id_kind(paper), paper.split(":", 1)[1]
        notice, corrected, evidence, basis = False, "", "", "unchecked"
        if kind == "pmid":
            basis, notice = "pubmed", value in notices
            corrected = notices.get(value, "")
        elif kind == "doi":
            text = crossref_text(value)
            if text is None:
                basis = "crossref_not_held"
            else:
                basis = "crossref"
                notice, corrected, evidence = crossref_notice(value, text)
        rows.append({"paper": paper, "source": source, "id_kind": kind, "notice": "yes" if notice else ("no" if basis != "unchecked" else "unchecked"),
                     "corrected_work": corrected, "checked_on": today, "basis": basis})
    return pd.DataFrame(rows, columns=CHECK_COLUMNS)


def table_problems(table) -> list:
    """Every problem with a loaded notice table: wrong columns, a repeated or blank paper, a decision that is not `exclude`, a reason that is not `duplicate_text`, a
    `corrected_work` that is not a `pmid:` or `doi:` key (the notice must name what it corrects), an `evidence` outside EVIDENCE, a `checked_on` that is not an ISO date."""
    if list(table.columns) != TABLE_COLUMNS:
        return [f"the columns are {list(table.columns)}, not {TABLE_COLUMNS}"]
    problems = []
    for paper in sorted(table.loc[table["paper"].duplicated(), "paper"].unique()):
        problems.append(f"{paper}: more than one row")
    for row in table.to_dict("records"):
        paper = row["paper"]
        if not paper.strip():
            problems.append("a row has no paper key")
        if row["decision"] != DECISION:
            problems.append(f"{paper}: decision {row['decision']!r} is not {DECISION!r}: this table can only exclude")
        if row["reason"] != REASON:
            problems.append(f"{paper}: reason {row['reason']!r} is not {REASON!r}")
        if not _PAPER_ID.match(row["corrected_work"]):
            problems.append(f"{paper}: corrected_work {row['corrected_work']!r} is not a pmid: or doi: key: the table names the work the notice corrects")
        if row["evidence"] not in EVIDENCE:
            problems.append(f"{paper}: evidence {row['evidence']!r} is not one of {EVIDENCE}")
        try:
            datetime.date.fromisoformat(row["checked_on"])
        except ValueError:
            problems.append(f"{paper}: checked_on {row['checked_on']!r} is not an ISO date")
    return problems


def read_table(path) -> pd.DataFrame:
    """The committed table, strictly: ValueError naming every problem of `table_problems`."""
    table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    problems = table_problems(table)
    if problems:
        raise ValueError(f"{Path(path).name}: " + "; ".join(problems))
    return table


def as_lookup(table) -> dict | None:
    """{paper: row as a dict}; None stays None (no table: nothing is a notice)."""
    return None if table is None else {r["paper"]: r for r in table.to_dict("records")}


def read_optional(root) -> dict | None:
    """The lookup of the arm's notice table under `root`, or None where the file does not exist."""
    path = Path(root) / TABLE_PATH
    return as_lookup(read_table(path)) if path.exists() else None
