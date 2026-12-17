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

RESUMABLE: a record whose text is already on disk is not fetched again; a re-run retries only the rest and reports both counts
(a record that failed before, or whose author PDF has since been supplied, is simply tried again). status.csv is rewritten
after every record, so a stop part-way loses nothing, and a failure on one record leaves that record without text and the run
going. The status of a record with a text on disk keeps the source it had in the earlier status.csv (`resumed` if the file
shows none).
"""
import json
import logging
import sys
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.fetch import http_get
from pem.fulltext import _file_name, fetch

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


def load_kept(root):
    """The kept records (ta_kept.csv order): key, pmid, doi, pmcid from the pool and the abstract from the git-ignored jsonl.
    A kept key missing from the pool raises RuntimeError."""
    kept = pd.read_csv(root / "data" / "screening" / "ta_kept.csv", dtype=str, keep_default_na=False)
    pool = pd.read_csv(root / "data" / "search" / "records.csv", dtype=str, keep_default_na=False).set_index("key")
    missing = [k for k in kept["key"] if k not in pool.index]
    if missing:
        raise RuntimeError(f"{len(missing)} kept records are not in data/search/records.csv, e.g. {missing[:3]}. Nothing was run")
    wanted, abstracts = set(kept["key"]), {}
    with open(root / "data_raw" / "search" / "records.jsonl", encoding="utf-8") as handle:
        for row in (json.loads(x) for x in handle if x.strip()):
            if row["key"] in wanted:
                abstracts[row["key"]] = row.get("abstract") or ""
    return [{"key": k, "pmid": pool.at[k, "pmid"], "doi": pool.at[k, "doi"], "pmcid": pool.at[k, "pmcid"],
             "abstract": abstracts.get(k, "")} for k in kept["key"]]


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


def watching(get, failures):
    """`get` that appends every transport failure to `failures` (including a 200 whose body does not parse) and otherwise
    passes everything through unchanged, so `fetch` behaves exactly as before."""
    def watched(url):
        try:
            body = get(url)
        except Exception as error:
            if is_transport_failure(error):
                failures.append((url, type(error).__name__))
            raise
        if not _parses(url, body):
            failures.append((url, "unparseable 200 body"))
        return body
    return watched


def require_pdf_reader():
    """Raise RuntimeError naming the package if PyMuPDF (`import fitz`) is missing. Called before any record is touched, so a
    missing dependency is found once, up front, and cannot turn author PDFs into `author_pdf_unreadable` one by one."""
    try:
        import fitz  # noqa: F401
    except ImportError as error:
        raise RuntimeError("PyMuPDF (import name `fitz`) is not installed, so no PDF can be read; install it "
                           "(`pip install pymupdf`) and run again. Nothing was written") from error


def run(get, get_bytes, root=ROOT):
    """Fetch what is not yet on disk. Returns {"already_on_disk", "fetched", "abstract_only", "not_obtained_text",
    "retrieval_failed"}: `already_on_disk` records were skipped, `fetched` got a text in this run, and the rest are the
    records still without one (retrieval_failed: a transport failure stopped the look, so the answer is not "no open copy").
    `get(url)` returns text and `get_bytes(url)` bytes."""
    require_pdf_reader()
    root = Path(root)
    records = load_kept(root)
    text_dir, status_path = root / "data_raw" / "fulltext" / "text", root / "data" / "fulltext" / "status.csv"
    author_dir = root / "data_raw" / "fulltext" / "author"
    text_dir.mkdir(parents=True, exist_ok=True)
    status_path.parent.mkdir(parents=True, exist_ok=True)
    before = {}
    if status_path.exists():
        before = pd.read_csv(status_path, dtype=str, keep_default_na=False).set_index("key").to_dict("index")
    wanted = {r["key"] for r in records}
    rows = {k: {"key": k, **v} for k, v in before.items() if k in wanted}  # a stop part-way keeps the earlier rows
    counts = {"already_on_disk": 0, "fetched": 0, "abstract_only": 0, "not_obtained_text": 0, "retrieval_failed": 0}

    def write():
        pd.DataFrame([rows[r["key"]] for r in records if r["key"] in rows], columns=COLUMNS, dtype=str).to_csv(
            status_path, index=False, encoding="utf-8", lineterminator="\n")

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
            failures = []
            text, source, error_seen = None, "not_obtained", None
            try:
                text, source = fetch(record, watching(get, failures), author_dir, get_bytes=get_bytes,
                                     oa_dir=root / "data_raw" / "fulltext" / "oa_pdf")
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
            write()
    finally:
        write()
    return counts


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: python src/06_fulltext.py  (no arguments; safe to re-run: texts already on disk are skipped)")
    counts = run(http_get, lambda url: http_get(url, raw=True))
    print(f"{counts['already_on_disk']:5d}  already on disk (skipped)")
    print(f"{counts['fetched']:5d}  fetched in this run")
    print(f"{counts['abstract_only']:5d}  still without text, abstract held (abstract_only)")
    print(f"{counts['not_obtained_text']:5d}  still without text or abstract, or the file is not the paper (not_obtained_text)")
    if counts["retrieval_failed"]:
        print(f"{counts['retrieval_failed']:5d}  RETRIEVAL FAILED (a service errored; NOT 'no open copy'): data/fulltext/status.csv "
              "is not final. Run again.")
        sys.exit(1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    main(sys.argv[1:])
