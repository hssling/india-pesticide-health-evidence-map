"""Phase 2, step 1: run the four registered searches and write the record pool.

Run: python src/02_search.py (live; Europe PMC and PubMed). Writes
  data/search/records.csv       the de-duplicated pool, no abstracts (committed)
  data_raw/search/records.jsonl the same records plus abstract (git-ignored: abstracts are third-party text)
  outputs/search_log.csv        one row per search: source, query_key, search_date, hit_count, retrieved (committed)

Importable (the file name starts with a digit, so use importlib: `importlib.import_module("02_search")` with src/ on the
path, or `importlib.util.spec_from_file_location`). `records_table` is a pure function of its argument and keeps no module
state, so `03_hand_search.py` can reuse it to append its own records to the same table.

There is deliberately no layer column. A record's layer (main or biomarker) comes from its outcome group at extraction,
never from which query returned it: a record found only by the biomarker search can be a main-layer study.
"""
import json
import sys
from pathlib import Path

import pandas as pd

from pem.fetch import europepmc_preflight, http_get, http_post, search_europepmc, search_pubmed
from pem.queries import build_queries
from pem.search import dedupe

ROOT = Path(__file__).resolve().parents[1]
# The four registered searches, in the order they run: (query key, source).
SEARCHES = (("main_pubmed", "pubmed"), ("main_europepmc", "europepmc"),
            ("biomarker_pubmed", "pubmed"), ("biomarker_europepmc", "europepmc"))
TABLE_COLUMNS = ["key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources"]
LOG_COLUMNS = ["source", "query_key", "search_date", "hit_count", "retrieved"]


def _row(record):
    """One record as a flat dict; sources and publication types are sorted/ordered and ';'-joined."""
    return {"key": record.key, "pmid": record.pmid, "doi": record.doi, "title": record.title, "year": record.year,
            "journal": record.journal, "language": record.language, "pmcid": record.pmcid,
            "pub_types": ";".join(record.pub_types), "sources": ";".join(sorted(record.sources))}


def records_table(records):
    """The pool as a DataFrame: key, pmid, doi, title, year, journal, language, pmcid, pub_types, sources. No layer column
    and no abstract (the committed table never carries third-party abstract text)."""
    return pd.DataFrame([_row(r) for r in records], columns=TABLE_COLUMNS)


class _Counted:
    """Wrap the transports to read the count the service itself reported: PubMed's esearch `count` and Europe PMC's
    `hitCount` (the last page of the pass that returned). The fetchers return records only, and `hit_count` (what the
    service said it held) must be logged apart from `retrieved` (what came back), never derived from it."""

    def __init__(self, get, post):
        self.get, self.post, self.hit_count = self._wrap(get), self._wrap(post) if post else None, None

    def _wrap(self, call):
        def counted(*args):
            reply = call(*args)
            try:
                page = json.loads(reply)
            except (TypeError, ValueError):
                return reply  # efetch XML
            if isinstance(page, dict):
                if "hitCount" in page:
                    self.hit_count = page["hitCount"]
                elif isinstance(page.get("esearchresult"), dict) and "count" in page["esearchresult"]:
                    self.hit_count = int(page["esearchresult"]["count"])
            return reply
        return counted


def _checked_preflight(preflight, query, post):
    """The hard gate: the preflight must run and return a mapping whose `registered_hit_count` is an int. A Europe PMC
    query fault once returned 74 records instead of 1,796 and went unnoticed."""
    try:
        reply = preflight(query, post)
    except Exception as error:
        raise RuntimeError(f"Europe PMC preflight failed, no search was run: {error!r}") from error
    count = reply.get("registered_hit_count") if isinstance(reply, dict) else None
    if isinstance(count, bool) or not isinstance(count, int):
        raise RuntimeError(f"Europe PMC preflight did not return an integer registered_hit_count (got {reply!r}), "
                           "no search was run")
    return count


def run(preflight, get, post, today, root=ROOT):
    """Preflight, then the four registered searches on one search date, de-duplicated, then the three files. Nothing is
    written unless all four searches complete. `preflight(query, post)` is `pem.fetch.europepmc_preflight`;
    `get(url)` and `post(url, body)` are the transports; `today` is the ISO search date (one for all four searches);
    `root` is the repository root (default: this repository), overridden only by tests."""
    root = Path(root)
    queries = build_queries(root / "data" / "search" / "evidence_map.yaml")
    _checked_preflight(preflight, queries["main_europepmc"], post)
    log, found = [], []
    for query_key, source in SEARCHES:
        transport = _Counted(get, post)
        fetch = search_pubmed if source == "pubmed" else search_europepmc
        records = fetch(queries[query_key], transport.get, post=transport.post)
        if transport.hit_count is None:
            raise RuntimeError(f"{query_key}: the service reported no hit count")
        for record in records:
            record.sources.add(source)
        log.append({"source": source, "query_key": query_key, "search_date": today,
                    "hit_count": transport.hit_count, "retrieved": len(records)})
        found += records
    pool = dedupe(found)
    table_path, raw_path, log_path = (root / "data" / "search" / "records.csv", root / "data_raw" / "search" / "records.jsonl",
                                      root / "outputs" / "search_log.csv")
    for path in (table_path, raw_path, log_path):
        path.parent.mkdir(parents=True, exist_ok=True)
    records_table(pool).to_csv(table_path, index=False, encoding="utf-8", lineterminator="\n")
    with open(raw_path, "w", encoding="utf-8", newline="\n") as handle:
        for record in pool:
            handle.write(json.dumps({**_row(record), "abstract": record.abstract}, ensure_ascii=False) + "\n")
    pd.DataFrame(log, columns=LOG_COLUMNS).to_csv(log_path, index=False, encoding="utf-8", lineterminator="\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python src/02_search.py YYYY-MM-DD  (the one search date for all four searches)")
    run(europepmc_preflight, http_get, http_post, sys.argv[1])
