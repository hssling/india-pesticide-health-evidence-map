"""Phase 2, step 6: full-text retrieval for the records that passed title and abstract screening.

Run: PYTHONPATH=src python src/06_fulltext.py   (live: Europe PMC, PMC, OpenAlex; NOT with -I, which ignores PYTHONPATH and
drops this folder from sys.path so that `import pem` fails). For each record of data/screening/ta_kept.csv it calls
`pem.fulltext.fetch` (a PDF the author put in data_raw/fulltext/author/, then Europe PMC XML, PMC, an open-access PDF listed
by OpenAlex) and writes
  data_raw/fulltext/text/<key>.txt   the kept sections of the text (git-ignored: third-party text; open PDFs go to
                                     data_raw/fulltext/oa_pdf/, also git-ignored)
  data/fulltext/status.csv           key, fulltext_status, source, path   (committed: no text)
`fulltext_status`: full (a text was obtained), abstract_only (no text, but the abstract is held), not_obtained_text (neither), and
retrieval_failed (see below). None of them removes a record from the study. An author PDF that is not the paper (no text layer
or under 1,000 characters, `source` author_pdf_no_text; or one that cannot be opened, author_pdf_unreadable) is discarded, its
text never kept or shown to a reader: the record is abstract_only if its abstract is held (it stays extractable; the protocol
treats abstract-only records as included, and not_obtained_text would shrink the included set towards the study's hypothesis)
and not_obtained_text if not, and `source` keeps the discard visible. A genuine very short letter under the floor is the
author's to resolve.
`fulltext_status` ALONE tells abstract_only from not_obtained_text: the `source` column is `not_obtained` for both (the
fetcher's word for "no text"), and `path` is empty for both, so a later count of abstract-only papers must read
`fulltext_status`, never infer the status from source or from a missing file.

AN OUTAGE IS NOT "NO OPEN COPY". `pem.fulltext.fetch` (frozen) swallows HTTP, URL and timeout errors and returns "not
obtained", so it cannot tell a service that is down from a paper that has no open copy. `fetch` takes the getter as an
argument, so this runner injects one that watches every request: a 404 (and other 4xx that say "no such document") is an
absence, but a 401, 403, 407, 408, 429 or 5xx, a timeout, a connection or URL error, any other exception, or a 200 whose body
does not parse as the format asked for (an HTML maintenance page where XML or JSON was expected) is a failure: a service that
refuses or breaks has told us nothing about the paper. The Crossref check in pem.retraction follows the same rule (only a
404 is an answer there; every other status, and any reply that does not parse, is `unreachable`). A record that came back without a
text AFTER such a failure is written as `retrieval_failed` (source `fetch_failed`), never as abstract_only or
not_obtained_text; the run prints it, and the script exits with status 1 until a re-run has settled every one. Failures of the
PDF downloads from publisher sites are not counted (a site that refuses is not retried by other means); those of the API
lookups (Europe PMC, PMC, OpenAlex) are.

A 5xx FOR ONE RECORD IS NOT A DOWN SERVICE. Europe PMC answers HTTP 500 (not 404) for a PMCID it does not hold, so treating
5xx as an outage would leave one stale identifier `retrieval_failed` for ever, and treating 5xx as absence would hide a real
outage. So a 5xx on a Europe PMC `fullTextXML` request or a PMC efetch request (after the retries inside `http_get`) triggers a
CONTROL REQUEST to the same service: a full-text request for a known-good PMCID (CONTROL_PMCIDS; the service is up if any one
answers 200 with parseable JATS XML that has a body). Control healthy: the fault belongs to the record, which is written as an
ABSENCE with its own source, `epmc_5xx_record_level` or `pmc_5xx_record_level`, so it is visible and countable and never merged
with an ordinary "no open copy" (`not_obtained`); its status is abstract_only or not_obtained_text as usual. Control failing: the
service is down, the record is `retrieval_failed`, and the exit status is 1. One control result (healthy or failing) is kept for
CONTROL_TTL seconds and serves every failing record in that window, so a run makes one control request per service per window,
not one per failure, and a service that goes down mid-run is caught when the window expires. No control is made unless a 5xx
occurred. The rule covers ONLY Europe PMC fullTextXML and PMC efetch; a 5xx from OpenAlex stays a failure (OpenAlex says 404
for a DOI it does not hold). A failure elsewhere in the same record (timeout, 403, unparseable 200) still makes it
retrieval_failed. The body of the error (a Spring-style JSON naming our path) is deliberately NOT used as a signal.

`require_pdf_reader()` stops a run even when no author PDF will be fetched: that is intended (open-access PDFs from OpenAlex
need the reader too, and finding the dependency missing once, up front, beats finding it record by record).

THE BACKWARD ARM (`--arm`, Task 16) is retrieved by the same code into its own files: data/fulltext/status_backward.csv (same
columns), data/fulltext/title_resolution_backward.csv (identifiers an exact title search found for the records that have none)
and texts under data_raw/fulltext/backward/. The registered data/fulltext/status.csv is a completed stage and is never written by
an arm run. The one wholly empty arm record (key `title::`) is refused by name before any service is asked.

RESUMABLE: a record whose text is already on disk is not fetched again; a re-run retries only the rest and reports both counts
(a record that failed before, or whose author PDF has since been supplied, is simply tried again). status.csv is rewritten
after every record, so a stop part-way loses nothing, and a failure on one record leaves that record without text and the run
going. The status of a record with a text on disk keeps the source it had in the earlier status.csv (`resumed` if the file
shows none).

THE TOP-UP (`--topup`, Task 27, DEV-23) is the records kept from the 21 later candidates (data/search/records_backward_topup_kept.csv), retrieved by the
same code into files of their own that share none with the arm's: data/fulltext/status_backward_topup.csv, title_resolution_backward_topup.csv,
epmc_control_backward_topup.csv, texts under data_raw/fulltext/backward_topup/, abstracts from data_raw/backward/abstracts_backward_topup.jsonl
(`pem.arms.names` is the one list of these paths). The 178-record arm's status file, texts and control record are never read or written by a top-up run,
so re-running it cannot change an arm record's status; the arm's own run likewise never reads the top-up's.
"""
import json
import logging
import re
import sys
import time
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.arms import names
from pem.backward import UnretrievableRecord, refuse_if_unretrievable
from pem.fetch import http_get
from pem.fulltext import EPMC_XML, PMC_XML, _file_name, fetch
from pem.titlelookup import resolve_by_title
from pem.titlelookup import resolve_by_title

ROOT = Path(__file__).resolve().parents[1]
LOG = logging.getLogger("pem.fulltext_runner")
COLUMNS = ["key", "fulltext_status", "source", "path"]


def status_of(record):
    """full if the record has a text, abstract_only if it has no text but an abstract, else not_obtained_text. `record` is a
    mapping with `text` (the retrieved text, or None/empty) and `abstract`."""
    if (record.get("text") or "").strip():
        return "full"
    if (record.get("abstract") or "").strip():
        return "abstract_only"
    return "not_obtained_text"


def load_kept(root, arm=False):
    """The kept records: key, pmid, doi, pmcid, title, year from the pool and the abstract from the git-ignored jsonl. A kept key
    missing from the pool raises RuntimeError. By default the registered ones (ta_kept.csv order, data/search/records.csv,
    data_raw/search/records.jsonl). With `arm=True`, the backward-citation arm: every row of data/search/records_backward.csv (all of
    them are kept by construction, so there is no ta_kept.csv) with the abstracts of data_raw/backward/abstracts.jsonl, which
    `14d_backward_abstracts.py` writes; a missing abstracts file raises RuntimeError rather than turning every record into
    not_obtained_text."""
    root = Path(root)
    if arm:
        files = names(arm)
        pool = pd.read_csv(root / files.records, dtype=str, keep_default_na=False)
        kept_keys, pool = list(pool["key"]), pool.set_index("key")
        abstract_file = root / files.abstracts
        if not abstract_file.exists():
            raise RuntimeError(f"{abstract_file} is missing: the arm's abstracts are not in the repository. Run "
                               f"`PYTHONPATH=src python src/14d_backward_abstracts.py <scratch root>{' --topup' if arm == 'topup' else ''}` "
                               "first. Nothing was run")
    else:
        kept = pd.read_csv(root / "data" / "screening" / "ta_kept.csv", dtype=str, keep_default_na=False)
        pool = pd.read_csv(root / "data" / "search" / "records.csv", dtype=str, keep_default_na=False).set_index("key")
        kept_keys = list(kept["key"])
        abstract_file = root / "data_raw" / "search" / "records.jsonl"
        missing = [k for k in kept_keys if k not in pool.index]
        if missing:
            raise RuntimeError(f"{len(missing)} kept records are not in data/search/records.csv, e.g. {missing[:3]}. Nothing was run")
    wanted, abstracts = set(kept_keys), {}
    with open(abstract_file, encoding="utf-8") as handle:
        for row in (json.loads(x) for x in handle if x.strip()):
            if row["key"] in wanted:
                abstracts[row["key"]] = row.get("abstract") or ""
    # title and year are carried so that `pem.backward.refuse_if_unretrievable` judges the record it is handed: without them every
    # record with no PMID and no DOI would look wholly empty
    return [{"key": k, "pmid": pool.at[k, "pmid"], "doi": pool.at[k, "doi"], "pmcid": pool.at[k, "pmcid"],
             "title": pool.at[k, "title"], "year": pool.at[k, "year"], "abstract": abstracts.get(k, "")} for k in kept_keys]


MIN_AUTHOR_PDF_CHARS = 1000  # fetch applies the same floor to open-access PDFs; a scan or a title page falls below it


BLOCKING = {401, 403, 407, 408, 429}  # refused or throttled: a block, not an answer about the paper


def is_transport_failure(error):
    """A 404 (or another 4xx that is not a block) is the service saying "no such document"; everything else that goes wrong
    while asking is a failure to look: a blocking status (401, 403, 407, 408, 429), 5xx, timeouts, connection and URL errors,
    any other exception."""
    if isinstance(error, urllib.error.HTTPError):
        return error.code in BLOCKING or not (400 <= error.code < 500)
    return True


def _parses(url, body):
    """Whether a 200 body is the format asked for: JSON from OpenAlex, XML from Europe PMC and PMC."""
    try:
        if "openalex" in url:
            json.loads(body)
        else:
            ET.fromstring(body)
    except (ValueError, ET.ParseError, TypeError):
        return False
    return True


CONTROL_PMCIDS = ("PMC2927996", "PMC6618179")  # old, stable, open-access records that answered 200 with full JATS on 2026-12-18
CONTROL_TTL = 120  # seconds one control result is reused


def _tag(element):
    return element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""


def has_jats_body(text):
    """True if `text` parses as XML and holds a JATS `<article>` ELEMENT with a `<body>` child: Europe PMC returns the `article`
    as the root, NCBI efetch (db=pmc) wraps it in `<pmc-articleset>`. Not a search for the characters "<body": an HTML error page
    contains them (Europe PMC's 500 page, about 19.6 kB, does), and a 200 page that happens to be well-formed XHTML has an `html`
    root and no `article` with a body. (The deposited `pem.fulltext.fetch` keeps the substring check; the arm path does not rely on
    it for any decision about a service.)"""
    try:
        root = ET.fromstring(text)
    except (ET.ParseError, ValueError, TypeError):
        return False
    return any(_tag(el) == "article" and any(_tag(child) == "body" for child in el) for el in root.iter())


class EpmcSkipped(urllib.error.URLError):
    """Europe PMC's full-text endpoint was not asked, because the control request at the start of the run failed."""


def _control_urls(service):
    return [EPMC_XML.format(c) for c in CONTROL_PMCIDS] if service == "epmc" else [PMC_XML.format(c.removeprefix("PMC"))
                                                                                   for c in CONTROL_PMCIDS]


def control_verdict(get, service, now=time.time):
    """One control round for `service` ('epmc' or 'pmc'): {"timestamp", "service", "pmcid", "http_status", "bytes", "healthy"} for the
    first control record that serves a JATS article with a body, else for the last one tried (status 0 for a timeout or a
    connection error). This is the evidence that a service was, or was not, answering at that moment."""
    verdict = {}
    for url, pmcid in zip(_control_urls(service), CONTROL_PMCIDS):
        verdict = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now())), "service": service, "pmcid": pmcid,
                   "http_status": 200, "bytes": 0, "healthy": False}
        try:
            body = get(url)
            verdict["bytes"], verdict["healthy"] = len(body.encode("utf-8")), has_jats_body(body)
        except urllib.error.HTTPError as error:
            verdict["http_status"] = error.code
            try:
                verdict["bytes"] = len(error.read())
            except Exception:  # noqa: BLE001 - the size of an error page is context, not evidence
                verdict["bytes"] = 0
        except Exception:  # noqa: BLE001 - a timeout or a refused connection is a failed control
            verdict["http_status"] = 0
        if verdict["healthy"]:
            break
    return verdict


def epmc_control(get=http_get, now=time.time):
    """The control at the start of an arm run: `control_verdict` for Europe PMC."""
    return control_verdict(get, "epmc", now)


OA_FTP = "https://ftp.ebi.ac.uk/pub/databases/pmc/oa/"  # the open-access subset's bulk mirror; its LISTING only is read here


def oa_subset(get=http_get):
    """A function pmcid -> bool: whether the PMCID falls inside one of the PMC{first}_PMC{last}.xml.gz range files the mirror lists,
    i.e. is in the open-access subset Europe PMC's full-text endpoint serves. Only the directory listing is fetched, never a range
    file (80-160 MB each; the controller's cap on bulk downloads is three files and no arm record needed fewer than six)."""
    ranges = [(int(a), int(b)) for a, b in re.findall(r"PMC(\d+)_PMC(\d+)\.xml\.gz", get(OA_FTP))]
    if not ranges:
        raise RuntimeError(f"{OA_FTP} listed no PMC range files; cannot tell which PMCIDs are in the open-access subset")
    return lambda pmcid: any(a <= int(str(pmcid).removeprefix("PMC")) <= b for a, b in ranges)


def _service_of(url):
    """'epmc' or 'pmc' for the two full-text URLs the 5xx rule covers, else None."""
    if url.startswith(EPMC_XML.split("{}")[0]) and url.endswith("/fullTextXML"):
        return "epmc"
    if url.startswith(PMC_XML.split("{}")[0]):
        return "pmc"
    return None


class Watcher:
    """The getter handed to `fetch`. It passes everything through unchanged, and records, for the record being fetched:
    `failures` (transport failures, including a 200 whose body does not parse, and a 5xx while the service's control fails)
    and `record_level` (a 5xx while the service's control request succeeds: the fault is the record's, not the service's)."""

    def __init__(self, get, clock=time.monotonic, ttl=CONTROL_TTL, sink=None):
        self.get, self.clock, self.ttl, self.controls, self.sink = get, clock, ttl, {}, sink  # sink(verdict) sees EVERY control
        self.failures, self.record_level = [], []

    def start_record(self):
        self.failures, self.record_level = [], []

    def _healthy(self, service):
        """Whether to believe a 5xx is the RECORD's. A healthy control is never reused: the 5xx under judgement is a request made
        now, a control that passed a minute ago says nothing about whether the service died since (it flapped during the Task 16
        live runs: 200 at the start of a run, failing part-way), so every 5xx gets a fresh control. A FAILING control is reused for
        `ttl` seconds, because a service known to be down need not be asked again for every record."""
        cached = self.controls.get(service)
        if cached is not None and not cached[1] and self.clock() - cached[0] < self.ttl:
            return False
        return self.control(service, "record_5xx")

    def control(self, service, stage="record_5xx"):
        """One fresh control round: True if the service served a known-good record (a JATS article with a body). The verdict, with
        the `stage` that asked for it, goes to `sink` if there is one: every control is evidence."""
        verdict = control_verdict(self.get, service)
        ok = verdict["healthy"]
        if self.sink is not None:
            self.sink({**verdict, "stage": stage})
        self.controls[service] = (self.clock(), ok)
        return ok

    def __call__(self, url):
        try:
            body = self.get(url)
        except Exception as error:
            service = _service_of(url)
            if isinstance(error, urllib.error.HTTPError) and error.code >= 500 and service is not None:
                if self._healthy(service):
                    self.record_level.append((service, url, error.code))
                else:
                    self.failures.append((url, f"HTTP {error.code}, control failed"))
            elif is_transport_failure(error):
                self.failures.append((url, type(error).__name__))
            raise
        if not _parses(url, body):
            self.failures.append((url, "unparseable 200 body"))
        return body


def require_pdf_reader():
    """Raise RuntimeError naming the package if PyMuPDF (`import fitz`) is missing. Called before any record is touched, so a
    missing dependency is found once, up front, and cannot turn author PDFs into `author_pdf_unreadable` one by one."""
    try:
        import fitz  # noqa: F401
    except ImportError as error:
        raise RuntimeError("PyMuPDF (import name `fitz`) is not installed, so no PDF can be read; install it "
                           "(`pip install pymupdf`) and run again. Nothing was written") from error


TITLE_COLUMNS = ["key", "pmid", "pmcid", "doi", "via"]


def run(get, get_bytes, root=ROOT, clock=time.monotonic, arm=False, epmc_available=True, in_oa_subset=None, control_sink=None):
    """Fetch what is not yet on disk. Returns {"already_on_disk", "fetched", "abstract_only", "not_obtained_text",
    "retrieval_failed"}: `already_on_disk` records were skipped, `fetched` got a text in this run, and the rest are the
    records still without one (retrieval_failed: a transport failure stopped the look, so the answer is not "no open copy").
    `get(url)` returns text and `get_bytes(url)` bytes; `clock` times the control results (tests inject one).

    `arm=True` retrieves the backward-citation arm instead (Task 16): the records of data/search/records_backward.csv, into
    data/fulltext/status_backward.csv, with texts, open-access PDFs and any hand-supplied author PDFs under
    data_raw/fulltext/backward/ (away from the registered pool's, whose sanitised file names could collide). The registered
    data/fulltext/status.csv is never written. The same fetch runs, with one addition: a record that has a title and no PMID, DOI
    or PMCID has its title searched (`pem.titlelookup`: Europe PMC, then OpenAlex, exact title only) to learn the identifiers,
    which are written to data/fulltext/title_resolution_backward.csv; the count is returned as `title_resolved`.

    `epmc_available=False` (arm runs only; `main` sets it when the control request fails at the start of the run) means Europe PMC's
    full-text endpoint is not asked at all. A record that then has no text from PubMed Central or OpenAlex is written with source
    `epmc_unavailable`, never `not_obtained`: the Europe PMC leg did not run, so the record has not been found to lack an open
    copy there. Such a record is retried by any later run (it has no text on disk), which is the top-up once the service is back.
    `in_oa_subset(pmcid) -> bool`, if given, narrows that: a record whose PMCID is in no open-access range file was never a
    Europe PMC full-text record, so it keeps source `not_obtained` (a plain absence) and owes no top-up."""
    require_pdf_reader()
    root = Path(root)
    records = load_kept(root, arm=arm)
    files = names(arm) if arm else None
    base = root / files.fulltext_base if arm else root / "data_raw" / "fulltext"
    text_dir, author_dir, oa_dir = base / "text", base / "author", base / "oa_pdf"
    status_path = root / files.status if arm else root / "data" / "fulltext" / "status.csv"
    title_path = root / (files.title_resolution if arm else "data/fulltext/title_resolution_backward.csv")
    text_dir.mkdir(parents=True, exist_ok=True)
    status_path.parent.mkdir(parents=True, exist_ok=True)
    before = {}
    if status_path.exists():
        before = pd.read_csv(status_path, dtype=str, keep_default_na=False).set_index("key").to_dict("index")
    wanted = {r["key"] for r in records}
    rows = {k: {"key": k, **v} for k, v in before.items() if k in wanted}  # a stop part-way keeps the earlier rows
    counts = {"already_on_disk": 0, "fetched": 0, "abstract_only": 0, "not_obtained_text": 0, "retrieval_failed": 0}
    resolved = {}  # key -> {pmid, pmcid, doi, via}: what a title search found (arm only)
    if arm:
        counts["title_resolved"] = 0
        counts["epmc_unavailable"] = 0
        if title_path.exists():
            resolved = pd.read_csv(title_path, dtype=str, keep_default_na=False).set_index("key").to_dict("index")
        resolved = {k: v for k, v in resolved.items() if k in wanted}

    def write():
        pd.DataFrame([rows[r["key"]] for r in records if r["key"] in rows], columns=COLUMNS, dtype=str).to_csv(
            status_path, index=False, encoding="utf-8", lineterminator="\n")
        if arm:
            pd.DataFrame([{"key": k, **resolved[k]} for k in resolved], columns=TITLE_COLUMNS, dtype=str).to_csv(
                title_path, index=False, encoding="utf-8", lineterminator="\n")

    watcher = Watcher(get, clock, sink=control_sink)
    # (key, service, settled source) of every record whose 5xx was believed to be its own. Such a row is written OWED
    # (`<service>_unavailable`) and promoted to its settled absence only after the end-of-run control passes, so that a run which dies
    # first (an interrupt, a crash, the service going down) leaves the safe state on disk, not an absence.
    record_level_keys = []
    try:
        for record in records:
            target = text_dir / f"{_file_name(record['key'])}.txt"
            relative = target.relative_to(root).as_posix()
            if target.exists() and target.stat().st_size > 0:
                counts["already_on_disk"] += 1
                source = (before.get(record["key"]) or {}).get("source") or ""
                rows[record["key"]] = {"key": record["key"], "fulltext_status": "full",
                                       "source": source if source not in ("", "not_obtained", "fetch_failed") else "resumed",
                                       "path": relative}
                write()
                continue
            try:
                refuse_if_unretrievable(record)  # a record with nothing to search or join on: refused by name, never searched
            except UnretrievableRecord as refusal:
                LOG.warning("%s", refusal)
                status = status_of({"text": None, "abstract": record["abstract"]})
                counts[status] += 1
                rows[record["key"]] = {"key": record["key"], "fulltext_status": status, "source": "refused_no_metadata", "path": ""}
                write()
                continue
            watcher.start_record()
            failures = watcher.failures
            skipped = []

            def getter(url, _watcher=watcher, _skipped=skipped):
                if not epmc_available and _service_of(url) == "epmc":
                    _skipped.append(url)
                    raise EpmcSkipped("Europe PMC full text unavailable in this run (control failed)")
                return _watcher(url)

            text, source, error_seen = None, "not_obtained", None
            try:
                searched = record
                has_author_pdf = (author_dir / f"{_file_name(record['key'])}.pdf").exists()
                if arm and not has_author_pdf and not any((record.get(f) or "").strip() for f in ("pmid", "doi", "pmcid")):
                    found, via = resolve_by_title(record, getter)  # the refusal above lets only a titled record reach here
                    if found:
                        searched = {**record, **{f: v for f, v in found.items() if v}}
                        resolved[record["key"]] = {"pmid": found["pmid"], "pmcid": found["pmcid"], "doi": found["doi"], "via": via}
                        counts["title_resolved"] += 1
                text, source = fetch(searched, getter, author_dir, get_bytes=get_bytes, oa_dir=oa_dir)
            except Exception as error:  # noqa: BLE001 - one record's failure must not stop the run or lose the others
                error_seen = error
                LOG.warning("%s: fetch raised (%s: %s)", record["key"], type(error).__name__, error)
            if error_seen is not None and (author_dir / f"{_file_name(record['key'])}.pdf").exists() and not failures:
                text, source = None, "author_pdf_unreadable"  # the author's file could not be opened: not the paper
            elif source == "author_pdf" and len((text or "").strip()) < MIN_AUTHOR_PDF_CHARS:
                text, source = None, "author_pdf_no_text"  # no text layer, or only a title page: not the paper
            elif text is None and (failures or error_seen is not None):
                LOG.warning("%s: no text after %d transport failure(s), e.g. %s; recorded as retrieval_failed", record["key"],
                            len(failures), failures[0] if failures else repr(error_seen))
                source = "fetch_failed"
            settled_source = None
            if source == "not_obtained" and text is None and skipped and (
                    in_oa_subset is None or in_oa_subset(searched["pmcid"])):
                # the Europe PMC leg did not run and nothing else served the record, even if another service answered 5xx for it:
                # the record might have had a full text, so it is owed
                source = "epmc_unavailable"
                counts["epmc_unavailable"] += 1
            elif source == "not_obtained" and text is None and watcher.record_level:
                settled_source = f"{watcher.record_level[0][0]}_5xx_record_level"  # an absence, once the end control passes
                source = f"{watcher.record_level[0][0]}_unavailable"  # ...and owed until then
            if source == "fetch_failed":
                status = "retrieval_failed"
            else:
                # text is None for a discarded author PDF, so status_of gives abstract_only when the abstract is held (the
                # record stays extractable, as the protocol treats abstract-only records) and not_obtained_text when it is
                # not; the stub or title-page text is never kept or shown to a reader, and `source` records the discard
                status = status_of({"text": text, "abstract": record["abstract"]})
            if status == "full":
                target.write_text(text, encoding="utf-8", newline="\n")
                counts["fetched"] += 1
            else:
                counts[status] += 1
            rows[record["key"]] = {"key": record["key"], "fulltext_status": status, "source": source,
                                   "path": relative if status == "full" else ""}
            if settled_source is not None:
                record_level_keys.append((record["key"], settled_source.split("_", 1)[0], settled_source))
            write()
        # THE END-OF-RUN CONTROL. A record-level 5xx was believed because a control passed when it happened; if the service is down
        # now, it may have been down then, and the record was never answered. Such a record stays `<service>_unavailable` (an owed
        # top-up); only if a fresh control passes is it promoted to its settled absence `<service>_5xx_record_level`.
        for service in sorted({service for _, service, _ in record_level_keys}):
            healthy = watcher.control(service, "end")
            for key, record_service, settled in record_level_keys:
                if record_service == service:
                    if healthy:
                        rows[key]["source"] = settled
                    else:
                        counts[f"{service}_unavailable"] = counts.get(f"{service}_unavailable", 0) + 1
            if not healthy:
                LOG.warning("%s control failed at the end of the run: its record-level 5xx answers stay %s_unavailable, not "
                            "absences; a top-up run is owed", service, service)
        write()
    finally:
        write()
    return counts


USAGE = ("usage: python src/06_fulltext.py [(--arm | --topup) [--epmc-down]]  (--topup: the top-up's kept records, into files of their own, "
         "otherwise as --arm; safe to re-run: texts already on disk are skipped; --arm retrieves "
         "the backward-citation arm into data/fulltext/status_backward.csv and leaves status.csv alone, and STOPS if the Europe PMC "
         "control request made at the start fails; --epmc-down declares Europe PMC's full-text endpoint down and runs the arm on "
         "PubMed Central and OpenAlex only, whatever the control says; the control verdict and the declaration are appended to "
         "data/fulltext/epmc_control_backward.csv)")


def _record_control(verdict, path):
    """Append the verdict to the control file (it is evidence: the outage's record is not overwritten by the top-up's)."""
    table = pd.DataFrame([verdict])
    if path.exists():
        table = pd.concat([pd.read_csv(path, dtype=str, keep_default_na=False), table.astype(str)], ignore_index=True)
    table.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


def main(argv):
    """Exit status: 0 settled; 1 a record is retrieval_failed; 2 (arm only) every look succeeded but a record is owed a top-up
    because a service leg did not run (`*_unavailable`); 1 also when `--arm` is given and the start control fails (nothing is run)."""
    assert_pem_is_local()
    if argv not in ([], ["--arm"], ["--arm", "--epmc-down"], ["--topup"], ["--topup", "--epmc-down"]):
        sys.exit(USAGE)
    extra = {}
    if argv:
        arm = "topup" if "--topup" in argv else True
        forced = "--epmc-down" in argv  # an operator's declaration that the endpoint is down, kept next to the evidence
        verdict = {**epmc_control(), "forced": forced, "stage": "start"}
        print(f"Europe PMC control: {verdict}")
        _record_control(verdict, ROOT / names(arm).epmc_control)
        if not verdict["healthy"] and not forced:
            sys.exit("STOPPED: the Europe PMC full-text control request failed, so the service is not known to be up and nothing "
                     "was run or written (apart from the control verdict). Run again when it answers, or declare it down with "
                     "`--arm --epmc-down` to retrieve from PubMed Central and OpenAlex only; records that need Europe PMC are then "
                     "written `epmc_unavailable` and a top-up run is owed.")
        epmc_available = not forced
        control_path = ROOT / names(arm).epmc_control
        extra = {"arm": arm, "epmc_available": epmc_available, "in_oa_subset": None if epmc_available else oa_subset(),
                 "control_sink": lambda v: _record_control(v, control_path)}  # every later control is appended too
    counts = run(http_get, lambda url: http_get(url, raw=True), **extra)
    owed = sum(n for name, n in counts.items() if name.endswith("_unavailable"))
    if argv:
        print(f"{owed:5d}  without text with a service leg not run (*_unavailable): a top-up run is owed")
        print(f"{counts['title_resolved']:5d}  identifiers found by an exact title search ({names(arm).title_resolution})")
    print(f"{counts['already_on_disk']:5d}  already on disk (skipped)")
    print(f"{counts['fetched']:5d}  fetched in this run")
    print(f"{counts['abstract_only']:5d}  still without text, abstract held (abstract_only)")
    print(f"{counts['not_obtained_text']:5d}  still without text or abstract, or the file is not the paper (not_obtained_text)")
    if counts["retrieval_failed"]:
        print(f"{counts['retrieval_failed']:5d}  RETRIEVAL FAILED (a service errored; NOT 'no open copy'): the status file "
              "is not final. Run again.")
        sys.exit(1)
    if owed:
        sys.exit(2)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    main(sys.argv[1:])
