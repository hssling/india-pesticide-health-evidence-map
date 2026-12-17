"""Phase 2, step 1: run the four registered searches and write the record pool.

Run: python src/02_search.py YYYY-MM-DD (live; Europe PMC and PubMed). Do NOT run it with -I: isolated mode ignores
PYTHONPATH and drops this folder from sys.path, so `import pem` fails (use `PYTHONPATH=src python src/02_search.py ...`).
Writes
  data/search/records.csv       the de-duplicated pool, no abstracts (committed)
  data_raw/search/records.jsonl the same records plus abstract (git-ignored: abstracts are third-party text)
  outputs/search_log.csv        one row per search: source, query_key, search_date, hit_count, retrieved,
                                count_provenance (committed)

This script REFUSES to overwrite a pool that holds any record whose sources include `handsearch` (added by
`03_hand_search.py`): it rewrites the pool from the four registered searches alone, which would silently delete the
hand-search-only records, strip the `handsearch` tag from records found by both, leave `outputs/handsearch_log.csv` describing
records that are gone and orphan anything screened in between. `--rebuild` discards them (and that log) on purpose; the
final pool is built by running this script first and `03_hand_search.py` second.

Importable (the file name starts with a digit, so use importlib: `importlib.import_module("02_search")` with src/ on the
path, or `importlib.util.spec_from_file_location`). `records_table` is a pure function of its argument and keeps no module
state, so `03_hand_search.py` can reuse it to append its own records to the same table.

There is deliberately no layer column. A record's layer (main or biomarker) comes from its outcome group at extraction,
never from which query returned it: a record found only by the biomarker search can be a main-layer study.

Reading the committed table back: use pd.read_csv(path, dtype=str, keep_default_na=False). A default read turns a PMID
such as "007" into 7 and every empty field into NaN, which would silently break the retraction check and full-text
retrieval.
"""
import datetime
import json
import logging
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.fetch import europepmc_preflight, http_get, http_post, search_europepmc, search_pubmed
from pem.queries import build_queries
from pem.search import dedupe

ROOT = Path(__file__).resolve().parents[1]
# The four registered searches, in the order they run: (query key, source).
SEARCHES = (("main_pubmed", "pubmed"), ("main_europepmc", "europepmc"),
            ("biomarker_pubmed", "pubmed"), ("biomarker_europepmc", "europepmc"))
TABLE_COLUMNS = ["key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources"]
LOG_COLUMNS = ["source", "query_key", "search_date", "hit_count", "retrieved", "count_provenance"]
# The three counts recorded in the Zenodo deposit (doi 10.5281/zenodo.25323584): docs/ANALYSIS_PLAN.md line 558 gives
# 1,810 (PubMed main) and line 579 gives 1,796 and 1,142 (Europe PMC main and biomarker), each counted live on 17 December
# 2026. These are the registered counts. They guard against a silently narrow search: in Phase 1 the Europe PMC main string
# once returned 74 records instead of 1,796, and the fetcher's own check compares the service only with itself.
REGISTERED_COUNTS = {"main_pubmed": 1810, "main_europepmc": 1796, "biomarker_europepmc": 1142}
# The deposit holds NO PubMed biomarker count. 1,230 is a Phase 2 baseline, counted live on 17 December 2026 (count only; 1,224
# had been seen during the Phase 1 build): it is not part of the deposit and was never registered. It is recorded as DEV-3
# in docs/DEVIATIONS.md, and the search log marks it count_provenance = "phase2_baseline".
PHASE2_BASELINE_COUNTS = {"biomarker_pubmed": 1230}
COUNT_TOLERANCE = 0.05  # counts "drift by a handful of records between runs" (the plan), so a band, not equality
LOG = logging.getLogger("pem.search_runner")


def expected_count(query_key):
    """The count a search is expected to return: its deposited (registered) count, or for the PubMed biomarker search
    only, the Phase 2 baseline."""
    return {**PHASE2_BASELINE_COUNTS, **REGISTERED_COUNTS}[query_key]


def count_provenance(query_key):
    """`registered` for a count in the deposit, `phase2_baseline` for one counted at the start of Phase 2 (DEV-3)."""
    return "registered" if query_key in REGISTERED_COUNTS else "phase2_baseline"


def within_band(count, expected, tolerance=None):
    """Whether `count` is within the tolerance (default `COUNT_TOLERANCE`, 5%) either side of the `expected` count."""
    return abs(count - expected) <= expected * (COUNT_TOLERANCE if tolerance is None else tolerance)


def _row(record):
    """One record as a flat dict; sources and publication types are sorted/ordered and ';'-joined."""
    return {"key": record.key, "pmid": record.pmid, "doi": record.doi, "title": record.title, "year": record.year,
            "journal": record.journal, "language": record.language, "pmcid": record.pmcid,
            "pub_types": ";".join(record.pub_types), "sources": ";".join(sorted(record.sources))}


def raw_row(record):
    """One record as a row of `data_raw/search/records.jsonl`: the committed table's fields plus the abstract. The
    hand search (`03_hand_search.py`) writes its records through this too, so the two serialisations cannot diverge."""
    return {**_row(record), "abstract": record.abstract}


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


def _band_failure(query_key, count, allow_count_drift):
    """A count outside its band: raise, or (the explicit opt-out) log a loud warning and go on."""
    expected = expected_count(query_key)
    kind = "registered" if count_provenance(query_key) == "registered" else "Phase 2 baseline (not registered)"
    message = (f"{query_key}: the service reports {count} records, outside the {kind} {expected} "
               f"(+/-{COUNT_TOLERANCE:.0%}, {expected * (1 - COUNT_TOLERANCE):.0f} to {expected * (1 + COUNT_TOLERANCE):.0f})")
    if not allow_count_drift:
        raise RuntimeError(message + "; the search string is not the registered string or the service is faulty. Nothing was written")
    LOG.warning("COUNT OUT OF BAND, CONTINUING (allow_count_drift): %s", message)


def _checked_preflight(preflight, query, post, allow_count_drift=False):
    """The hard gate: the preflight must run and return a mapping whose `registered_hit_count` is a positive int (not a
    bool) inside the band of the registered `main_europepmc` count. A Europe PMC query fault once returned 74 records
    instead of 1,796 and went unnoticed; a gate that only proved some integer came back would have passed it."""
    try:
        reply = preflight(query, post)
    except Exception as error:
        raise RuntimeError(f"Europe PMC preflight failed, no search was run: {error!r}") from error
    count = reply.get("registered_hit_count") if isinstance(reply, dict) else None
    if isinstance(count, bool) or not isinstance(count, int):
        raise RuntimeError(f"Europe PMC preflight did not return an integer registered_hit_count (got {reply!r}), "
                           "no search was run")
    if count <= 0:
        raise RuntimeError(f"Europe PMC preflight returned registered_hit_count {count}, which is not a positive count; "
                           "no search was run")
    if not within_band(count, expected_count("main_europepmc")):
        _band_failure("main_europepmc", count, allow_count_drift)
    return count


REBUILD_HELP = ("--rebuild: overwrite a pool that already holds hand-search records (source `handsearch`, added by "
                "03_hand_search.py). It discards every hand-search record, the `handsearch` tag on records the searches also "
                "found, and outputs/handsearch_log.csv; run 03_hand_search.py again afterwards")


def _has_handsearch_records(root):
    """Whether the pool on disk (the committed table or the jsonl, whichever exist) holds a record sourced from `handsearch`."""
    table_path, raw_path = root / "data" / "search" / "records.csv", root / "data_raw" / "search" / "records.jsonl"
    if table_path.exists():
        table = pd.read_csv(table_path, dtype=str, keep_default_na=False)  # text: no PMID mangled, no NaN
        if any("handsearch" in str(s).split(";") for s in table.get("sources", [])):
            return True
    if raw_path.exists():
        with open(raw_path, encoding="utf-8") as handle:
            return any("handsearch" in str(json.loads(line).get("sources", "")).split(";") for line in handle if line.strip())
    return False


def run(preflight, get, post, today, root=ROOT, allow_count_drift=False, rebuild=False):
    """Preflight, then the four registered searches on one search date, de-duplicated, then the three files. Nothing is
    written unless all four searches complete. `preflight(query, post)` is `pem.fetch.europepmc_preflight`;
    `get(url)` and `post(url, body)` are the transports; `today` is the ISO search date (YYYY-MM-DD, one for all four
    searches; anything else raises ValueError before any call); `root` is the repository root (default: this repository),
    overridden only by tests.

    Counts are guarded: the preflight's `registered_hit_count` and each search's `hit_count` (what the service said, not
    what came back) must lie within `COUNT_TOLERANCE` of its expected count (`REGISTERED_COUNTS`, the deposit's three, or for the PubMed
    biomarker search `PHASE2_BASELINE_COUNTS`, which is not registered; the log's `count_provenance` says which), else RuntimeError naming the query, the
    expected count and the count returned. `allow_count_drift=True` is the one explicit opt-out: it turns that raise into a
    loud logged warning. USING IT REQUIRES A DATED ENTRY IN `docs/DEVIATIONS.md` BEFORE THE RUN (the change to the
    registered search or the reason the counts moved, and that no results had been seen). It does not excuse a missing,
    non-integer or non-positive preflight count, which always raises.

    A pool on disk that holds any record whose sources include `handsearch` is NOT overwritten: RuntimeError, before any
    request, unless `rebuild=True` (the `--rebuild` flag), which discards those records and `outputs/handsearch_log.csv`."""
    if not isinstance(today, str) or _iso_date(today) is None:
        raise ValueError(f"today must be an ISO date YYYY-MM-DD, got {today!r}")
    root = Path(root)
    discard_handsearch = _has_handsearch_records(root)
    if discard_handsearch and not rebuild:
        raise RuntimeError("the pool already holds hand-search records (source `handsearch`, from 03_hand_search.py); running "
                           "the four registered searches over it would delete them, strip the tag from records found by both, "
                           "and leave outputs/handsearch_log.csv describing records that are gone. Nothing was written. Pass "
                           "--rebuild to discard them on purpose, then run 03_hand_search.py again")
    queries = build_queries(root / "data" / "search" / "evidence_map.yaml")
    _checked_preflight(preflight, queries["main_europepmc"], post, allow_count_drift)
    log, found = [], []
    for query_key, source in SEARCHES:
        transport = _Counted(get, post)
        fetch = search_pubmed if source == "pubmed" else search_europepmc
        records = fetch(queries[query_key], transport.get, post=transport.post)
        if transport.hit_count is None:
            raise RuntimeError(f"{query_key}: the service reported no hit count")
        if not within_band(transport.hit_count, expected_count(query_key)):
            _band_failure(query_key, transport.hit_count, allow_count_drift)
        for record in records:
            record.sources.add(source)
        log.append({"source": source, "query_key": query_key, "search_date": today,
                    "hit_count": transport.hit_count, "retrieved": len(records),
                    "count_provenance": count_provenance(query_key)})
        found += records
    pool = dedupe(found)
    table_path, raw_path, log_path = (root / "data" / "search" / "records.csv", root / "data_raw" / "search" / "records.jsonl",
                                      root / "outputs" / "search_log.csv")
    for path in (table_path, raw_path, log_path):
        path.parent.mkdir(parents=True, exist_ok=True)
    records_table(pool).to_csv(table_path, index=False, encoding="utf-8", lineterminator="\n")
    with open(raw_path, "w", encoding="utf-8", newline="\n") as handle:
        for record in pool:
            handle.write(json.dumps(raw_row(record), ensure_ascii=False) + "\n")
    pd.DataFrame(log, columns=LOG_COLUMNS).to_csv(log_path, index=False, encoding="utf-8", lineterminator="\n")
    if discard_handsearch:  # the hand-search log described records that were just discarded
        (root / "outputs" / "handsearch_log.csv").unlink(missing_ok=True)


def _iso_date(text):
    try:
        date = datetime.date.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return date if date.isoformat() == text else None  # fromisoformat also accepts 20261218


def main(argv):
    assert_pem_is_local()
    flags = {"--allow-count-drift", "--rebuild"}
    args = [a for a in argv if a not in flags]
    if len(args) != 1:
        sys.exit("usage: python src/02_search.py YYYY-MM-DD [--allow-count-drift] [--rebuild]  (the one search date for all "
                 "four searches; --allow-count-drift needs a dated entry in docs/DEVIATIONS.md first; " + REBUILD_HELP + ")")
    run(europepmc_preflight, http_get, http_post, args[0], allow_count_drift="--allow-count-drift" in argv,
        rebuild="--rebuild" in argv)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    main(sys.argv[1:])
