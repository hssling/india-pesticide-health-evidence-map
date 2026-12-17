"""Phase 2, step 6: full-text retrieval for the records that passed title and abstract screening.

Run: PYTHONPATH=src python src/06_fulltext.py   (live: Europe PMC, PMC, OpenAlex; NOT with -I, which ignores PYTHONPATH and
drops this folder from sys.path so that `import pem` fails). For each record of data/screening/ta_kept.csv it calls
`pem.fulltext.fetch` (a PDF the author put in data_raw/fulltext/author/, then Europe PMC XML, PMC, an open-access PDF listed
by OpenAlex) and writes
  data_raw/fulltext/text/<key>.txt   the kept sections of the text (git-ignored: third-party text; open PDFs go to
                                     data_raw/fulltext/oa_pdf/, also git-ignored)
  data/fulltext/status.csv           key, fulltext_status, source, path   (committed: no text)
`fulltext_status` (`status_of`): full (a text was obtained), abstract_only (no text, but the abstract is held), or
not_obtained_text (neither). Neither of the last two removes a record from the study; they are counted in the report.
`fulltext_status` ALONE tells abstract_only from not_obtained_text: the `source` column is `not_obtained` for both (it is the
fetcher's word for "no text"), and `path` is empty for both, so a later count of abstract-only papers must read
`fulltext_status`, never infer the status from source or from a missing file.

RESUMABLE: a record whose text is already on disk is not fetched again; a re-run retries only the rest and reports both counts
(a record that failed before, or whose author PDF has since been supplied, is simply tried again). status.csv is rewritten
after every record, so a stop part-way loses nothing, and a failure on one record (any exception from the fetcher) leaves that
record without text and the run going. The status of a record with a text on disk keeps the source it had in the earlier
status.csv (`resumed` if the file shows none).
"""
import json
import logging
import sys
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


def run(get, get_bytes, root=ROOT):
    """Fetch what is not yet on disk. Returns {"already_on_disk", "fetched", "abstract_only", "not_obtained_text"} where
    `already_on_disk` records were skipped, `fetched` got a text in this run, and the last two are the records still without
    one. `get(url)` returns text and `get_bytes(url)` bytes."""
    root = Path(root)
    records = load_kept(root)
    text_dir, status_path = root / "data_raw" / "fulltext" / "text", root / "data" / "fulltext" / "status.csv"
    text_dir.mkdir(parents=True, exist_ok=True)
    status_path.parent.mkdir(parents=True, exist_ok=True)
    before = {}
    if status_path.exists():
        before = pd.read_csv(status_path, dtype=str, keep_default_na=False).set_index("key").to_dict("index")
    wanted = {r["key"] for r in records}
    rows = {k: {"key": k, **v} for k, v in before.items() if k in wanted}  # a stop part-way keeps the earlier rows
    counts = {"already_on_disk": 0, "fetched": 0, "abstract_only": 0, "not_obtained_text": 0}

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
                                       "source": source if source not in ("", "not_obtained") else "resumed", "path": relative}
                write()
                continue
            try:
                text, source = fetch(record, get, root / "data_raw" / "fulltext" / "author", get_bytes=get_bytes,
                                     oa_dir=root / "data_raw" / "fulltext" / "oa_pdf")
            except Exception as error:  # noqa: BLE001 - one record's failure must not stop the run or lose the others
                LOG.warning("%s: fetch failed (%s: %s); left without text, retried on the next run", record["key"],
                            type(error).__name__, error)
                text, source = None, "not_obtained"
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
    print(f"{counts['not_obtained_text']:5d}  still without text or abstract (not_obtained_text)")


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    main(sys.argv[1:])
