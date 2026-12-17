"""Phase 2, step 2: the hand search of five Indian journals (DEV-1 and DEV-2 in docs/DEVIATIONS.md).

Run: python src/03_hand_search.py YYYY-MM-DD (live; PubMed). Do NOT run it with -I: isolated mode ignores PYTHONPATH and
drops this folder from sys.path, so `import pem` fails (use `PYTHONPATH=src python src/03_hand_search.py ...`). For each journal in `handsearch_targets` of
data/search/evidence_map.yaml it lists the items matching the pesticide block of the registered main_pubmed search, by the
journal's ISSNs, and merges them into the pool the registered searches wrote. Writes
  data/search/records.csv        the pool, with the hand-search records added under the source `handsearch` (committed)
  data_raw/search/records.jsonl  the same records plus abstract (git-ignored: abstracts are third-party text)
  outputs/handsearch_log.csv     one row per journal, volume and issue: source, date_listed, n_items (committed)

The pool layout is `02_search.records_table` and the jsonl row is `02_search.raw_row`: this script reuses both, so there is
one layout. It reads the existing pool if there is one and starts a new one if there is none, so it can be run before or
after `02_search.py` during development. For the final pool run `02_search.py` FIRST and this script second. A later run
of `02_search.py` over a pool holding hand-search records is refused unless it is given `--rebuild` (which discards them).

The search date must be the one `02_search.py` recorded in outputs/search_log.csv (the plan allows one date for all five
sources), and each journal's count must be within the larger of 5% and two records of its DEV-1 count; both are refused with
an error, not a warning (`--allow-count-drift` is the explicit opt-out for the counts and needs a dated DEVIATIONS entry).

If one of the two pool files exists without the other, or they list different records, the run stops: the abstracts live
only in the git-ignored jsonl, and a pool rewritten without them would be screened on titles alone without anyone noticing.

There is deliberately no layer column: a record's layer comes from its outcome group at extraction, never from which search
found it. Read the committed table with pd.read_csv(path, dtype=str, keep_default_na=False).
"""
import importlib
import json
import logging
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.fetch import http_get, http_post
from pem.handsearch import SOURCE_LABEL, log_table, pesticide_block, search_journal
from pem.queries import build_queries
from pem.search import Record, dedupe

ROOT = Path(__file__).resolve().parents[1]
search = importlib.import_module("02_search")  # Task 1's module: its pool layout is reused, not copied
LOG = logging.getLogger("pem.hand_search")
# DEV-1: the pesticide-block listing held 347 PubMed records on 17 December 2026, by journal as below. A journal far from its
# count means the string, the ISSNs or the service is not what DEV-1 measured; a guard on the total alone would let one
# small journal fall to zero while the total stayed in band.
EXPECTED_COUNTS = {"Indian Journal of Occupational and Environmental Medicine": 27, "Indian Journal of Medical Research": 238,
                   "Indian Journal of Community Medicine": 10, "Asian Pacific Journal of Cancer Prevention": 58,
                   "Neurology India": 14}
COUNT_TOLERANCE = 0.05  # each journal's band is the larger of this share and MIN_BAND records
MIN_BAND = 2  # a 5% band is under one record for IJOEM (27), IJCM (10) and Neurology India (14): one new legitimate paper
#               must not stop the run, so the band is never narrower than two records
_iso_date = search._iso_date  # one validator for the two scripts


def within_band(count, expected):
    """Whether `count` is within the larger of 5% and two records of `expected`."""
    return abs(count - expected) <= max(expected * COUNT_TOLERANCE, MIN_BAND)


def check_search_date(root, today):
    """The plan allows ONE search date for the four database searches and the hand-search listing. If `outputs/search_log.csv`
    (written by 02_search.py) exists, `today` must be the date it recorded; if the log has more than one date, or one that
    differs, RuntimeError. An absent log is tolerated, since the scripts can be run in either order during development."""
    path = root / "outputs" / "search_log.csv"
    if not path.exists():
        return
    dates = set(pd.read_csv(path, dtype=str, keep_default_na=False)["search_date"])
    if len(dates) > 1:
        raise RuntimeError(f"outputs/search_log.csv records more than one search date ({sorted(dates)}); the plan allows one")
    if dates != {today}:
        raise RuntimeError(f"the hand-search date {today} differs from the date 02_search.py recorded in "
                           f"outputs/search_log.csv ({', '.join(sorted(dates))}); the plan allows ONE search date for the four "
                           "database searches and the hand-search listing. Nothing was written")


def load_pool(root):
    """The existing pool as Records, abstracts restored from the jsonl; [] if there is no pool. Raises RuntimeError if only
    one of the two files exists or they do not list the same records."""
    table_path, raw_path = root / "data" / "search" / "records.csv", root / "data_raw" / "search" / "records.jsonl"
    if not table_path.exists() and not raw_path.exists():
        return []
    for have, missing in ((table_path, raw_path), (raw_path, table_path)):
        if have.exists() and not missing.exists():
            raise RuntimeError(f"{have.name} exists but {missing.name} does not ({missing}); the abstracts are only in "
                               "records.jsonl, so run 02_search.py first to rebuild the pool. Nothing was written")
    table = pd.read_csv(table_path, dtype=str, keep_default_na=False)  # text, so "007" stays "007"
    with open(raw_path, encoding="utf-8") as handle:
        abstracts = {row["key"]: row["abstract"] for row in map(json.loads, (x for x in handle if x.strip()))}
    if set(table["key"]) != set(abstracts):
        raise RuntimeError(f"records.csv and records.jsonl disagree: {len(set(table['key']) ^ set(abstracts))} keys are in "
                           "only one of them. Nothing was written; run 02_search.py to rebuild the pool")
    split = lambda text: [x for x in text.split(";") if x]  # noqa: E731
    return [Record(r["key"], r["pmid"], r["doi"], r["title"], r["year"], r["journal"], abstracts[r["key"]],
                   set(split(r["sources"])), r["language"], r["pmcid"], tuple(split(r["pub_types"])))
            for r in table.to_dict("records")]


def _check_count(journal, count, allow_count_drift):
    """One journal's count outside its band: raise, or (the explicit opt-out) log a loud warning and go on."""
    expected = EXPECTED_COUNTS.get(journal)
    if expected is None:
        raise RuntimeError(f"{journal}: no DEV-1 count is recorded for this journal, so its listing cannot be checked")
    if within_band(count, expected):
        return
    band = max(expected * COUNT_TOLERANCE, MIN_BAND)
    message = (f"{journal}: the pesticide-block listing returned {count} records, outside the {expected} measured for DEV-1 "
               f"(+/-{band:.1f}, {expected - band:.1f} to {expected + band:.1f})")
    if not allow_count_drift:
        raise RuntimeError(message + "; the search string, the ISSNs or the service is not what DEV-1 measured. Nothing was written")
    LOG.warning("COUNT OUT OF BAND, CONTINUING (allow_count_drift): %s", message)


def run(get, post, today, root=ROOT, allow_count_drift=False):
    """List the five journals on one date and merge the records into the pool. `get(url)` and `post(url, body)` are the
    transports; `today` is the ISO date the listing is made (anything else raises ValueError before any call); `root` is
    the repository root, overridden only by tests. Nothing is written unless every journal completed.

    `today` must equal the one date in `outputs/search_log.csv` when that file exists (one search date for the plan's five
    sources). Each journal's count must lie within the larger of 5% and two records of its DEV-1 count (`EXPECTED_COUNTS`),
    else RuntimeError naming the journal, the expected and the returned count. `allow_count_drift=True` is the one explicit
    opt-out (a loud logged warning instead). USING IT REQUIRES A DATED ENTRY IN `docs/DEVIATIONS.md` BEFORE THE RUN."""
    if not isinstance(today, str) or _iso_date(today) is None:
        raise ValueError(f"today must be an ISO date YYYY-MM-DD, got {today!r}")
    root = Path(root)
    check_search_date(root, today)
    existing = load_pool(root)
    queries = build_queries(root / "data" / "search" / "evidence_map.yaml")
    block = pesticide_block(queries["main_pubmed"])
    found, rows, per_journal = [], [], {}
    for target in queries["handsearch_targets"]:
        records, issues = search_journal(target, block, get, post=post)
        _check_count(target["journal"], len(records), allow_count_drift)
        found += records
        rows += issues
        per_journal[target["journal"]] = len(records)
    pool = dedupe(existing + found)
    table_path, raw_path, log_path = (root / "data" / "search" / "records.csv", root / "data_raw" / "search" / "records.jsonl",
                                      root / "outputs" / "handsearch_log.csv")
    for path in (table_path, raw_path, log_path):
        path.parent.mkdir(parents=True, exist_ok=True)
    search.records_table(pool).to_csv(table_path, index=False, encoding="utf-8", lineterminator="\n")
    with open(raw_path, "w", encoding="utf-8", newline="\n") as handle:
        for record in pool:
            handle.write(json.dumps(search.raw_row(record), ensure_ascii=False) + "\n")
    log_table(rows, SOURCE_LABEL, today).to_csv(log_path, index=False, encoding="utf-8", lineterminator="\n")
    return per_journal


def main(argv):
    assert_pem_is_local()
    args = [a for a in argv if a != "--allow-count-drift"]
    if len(args) != 1:
        sys.exit("usage: python src/03_hand_search.py YYYY-MM-DD [--allow-count-drift]  (the date 02_search.py recorded; run "
                 "02_search.py first; the flag needs a dated entry in docs/DEVIATIONS.md first)")
    for journal, n in run(http_get, http_post, args[0], allow_count_drift="--allow-count-drift" in argv).items():
        print(f"{n:5d}  {journal}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    main(sys.argv[1:])
