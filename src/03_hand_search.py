"""Phase 2, step 2: the hand search of five Indian journals (DEV-1 and DEV-2 in docs/DEVIATIONS.md).

Run: python src/03_hand_search.py YYYY-MM-DD (live; PubMed). For each journal in `handsearch_targets` of
data/search/evidence_map.yaml it lists the items matching the pesticide block of the registered main_pubmed search, by the
journal's ISSNs, and merges them into the pool the registered searches wrote. Writes
  data/search/records.csv        the pool, with the hand-search records added under the source `handsearch` (committed)
  data_raw/search/records.jsonl  the same records plus abstract (git-ignored: abstracts are third-party text)
  outputs/handsearch_log.csv     one row per journal, volume and issue: source, date_listed, n_items (committed)

The pool layout is `02_search.records_table` and the jsonl row is `02_search.raw_row`: this script reuses both, so there is
one layout. It reads the existing pool if there is one and starts a new one if there is none, so it can be run before or
after `02_search.py` during development. For the final pool run `02_search.py` FIRST and this script second: a later run of
`02_search.py` rewrites the pool from the four registered searches alone and drops the hand-search records.

If one of the two pool files exists without the other, or they list different records, the run stops: the abstracts live
only in the git-ignored jsonl, and a pool rewritten without them would be screened on titles alone without anyone noticing.

There is deliberately no layer column: a record's layer comes from its outcome group at extraction, never from which search
found it. Read the committed table with pd.read_csv(path, dtype=str, keep_default_na=False).
"""
import datetime
import importlib
import json
import logging
import sys
from pathlib import Path

import pandas as pd

from pem.fetch import http_get, http_post
from pem.handsearch import SOURCE_LABEL, log_table, pesticide_block, search_journal
from pem.queries import build_queries
from pem.search import Record, dedupe

ROOT = Path(__file__).resolve().parents[1]
search = importlib.import_module("02_search")  # Task 1's module: its pool layout is reused, not copied
LOG = logging.getLogger("pem.hand_search")
# DEV-1: the pesticide-block listing held 347 PubMed records on 17 December 2026 (IJOEM 27, IJMR 238, IJCM 10, APJCP 58,
# Neurology India 14). A count far from it means the string or the service is not what DEV-1 measured.
DEV1_COUNT, DEV1_TOLERANCE = 347, 0.05


def _iso_date(text):
    try:
        date = datetime.date.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return date if date.isoformat() == text else None  # fromisoformat also accepts 20261218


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


def run(get, post, today, root=ROOT):
    """List the five journals on one date and merge the records into the pool. `get(url)` and `post(url, body)` are the
    transports; `today` is the ISO date the listing is made (anything else raises ValueError before any call); `root` is
    the repository root, overridden only by tests. Nothing is written unless every journal completed."""
    if not isinstance(today, str) or _iso_date(today) is None:
        raise ValueError(f"today must be an ISO date YYYY-MM-DD, got {today!r}")
    root = Path(root)
    existing = load_pool(root)
    queries = build_queries(root / "data" / "search" / "evidence_map.yaml")
    block = pesticide_block(queries["main_pubmed"])
    found, rows, per_journal = [], [], {}
    for target in queries["handsearch_targets"]:
        records, issues = search_journal(target, block, get, post=post)
        found += records
        rows += issues
        per_journal[target["journal"]] = len(records)
    total = sum(per_journal.values())
    if abs(total - DEV1_COUNT) > DEV1_COUNT * DEV1_TOLERANCE:
        LOG.warning("hand search returned %d records, outside the %d measured for DEV-1 (+/-%.0f%%): %s", total, DEV1_COUNT,
                    DEV1_TOLERANCE * 100, per_journal)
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


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    if len(sys.argv) != 2:
        sys.exit("usage: python src/03_hand_search.py YYYY-MM-DD  (the one search date; run 02_search.py first)")
    for journal, n in run(http_get, http_post, sys.argv[1]).items():
        print(f"{n:5d}  {journal}")
