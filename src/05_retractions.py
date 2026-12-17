"""Phase 2, step 5: the retraction check over every record that passed title and abstract screening.

Run: PYTHONPATH=src python src/05_retractions.py YYYY-MM-DD [--retry-unreachable]   (live: PubMed and Crossref; NOT with -I,
which ignores PYTHONPATH and drops this folder from sys.path so that `import pem` fails). Reads data/screening/ta_kept.csv
(the records that go on) and the pool data/search/records.csv, asks PubMed (by PMID) and Crossref (by DOI) about each, and
APPENDS a dated block to
  outputs/retractions.csv   key, pmid, doi, verdict, checked_on, source, signal, retry_round   (committed: ids only)
`verdict` is retracted, not_retracted or unreachable; `source` says which services answered or failed and `signal` names the
retraction signal(s) that fired, so a retracted paper and a notice are told apart (`pem.retraction` documents the signals and
the formats). A record is `not_retracted` only if every REQUIRED query answered (PubMed for a record with a PMID, Crossref for
one with a DOI and no PMID); the extra Crossref query for a PMID record is supplementary: it can add a retraction but its
failure does not stop a clean PubMed answer from clearing the record (DEV-5). An `unreachable` record is NOT removed from the study: a network failure is not a retraction, and a record with
no PMID and no DOI cannot be cleared either. Run the script again on the day the tables are fixed; each run adds a block for its
own date, and earlier blocks are never rewritten. Running it a second time on a date that already has a block does nothing, so
one date is one block, never two; a run for a date earlier than the last block is refused, so the file stays in date order.
Nothing is written unless every record was looked at. Texts and abstracts are never read here.

`--retry-unreachable` (the date must already have a block) re-checks ONLY the records of that date's block whose verdict is
`unreachable`, and updates those rows in place; a `retracted` or `not_retracted` row is neither re-checked nor altered, and
other dates' blocks are untouched. `retry_round` is 0 for a record's first check and n for a record re-checked in the n-th
retry round of that date (set whether or not the retry resolved it), so the highest value in a block is the number of retry
rounds that have run and the history stays visible. With nothing unreachable it makes no calls and writes nothing.
"""
import importlib
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.fetch import http_get
from pem.retraction import COLUMNS, check_all

ROOT = Path(__file__).resolve().parents[1]
_iso_date = importlib.import_module("02_search")._iso_date  # one date validator for the runners


def kept_records(root):
    """The kept records (ta_kept.csv order) as dicts with key, pmid and doi from the pool. A kept key that is not in the pool
    raises RuntimeError: a record cannot be checked, or silently skipped, if it cannot be found."""
    kept = pd.read_csv(root / "data" / "screening" / "ta_kept.csv", dtype=str, keep_default_na=False)
    pool = pd.read_csv(root / "data" / "search" / "records.csv", dtype=str, keep_default_na=False).set_index("key")
    missing = [k for k in kept["key"] if k not in pool.index]
    if missing:
        raise RuntimeError(f"{len(missing)} kept records are not in data/search/records.csv, e.g. {missing[:3]}. Nothing was written")
    return [{"key": k, "pmid": pool.at[k, "pmid"], "doi": pool.at[k, "doi"]} for k in kept["key"]]


def _read(path):
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    for column, default in (("signal", ""), ("retry_round", "0")):
        if column not in table.columns:
            table[column] = default
    return table


def run(get, today, root=ROOT, retry_unreachable=False):
    """Check every kept record on `today` and append the block to outputs/retractions.csv. Returns the new block as a
    DataFrame, or None when `today` already has a block (nothing is called and nothing is written).

    With `retry_unreachable=True` the date must already have a block: only its `unreachable` rows are re-checked and updated
    in place (retry_round raised by one for them); the re-checked rows are returned, or None when there are none (no calls,
    nothing written)."""
    if not isinstance(today, str) or _iso_date(today) is None:
        raise ValueError(f"today must be an ISO date YYYY-MM-DD, got {today!r}")
    root = Path(root)
    path = root / "outputs" / "retractions.csv"
    existing = _read(path) if path.exists() else None
    dates = set() if existing is None else set(existing["checked_on"])
    if retry_unreachable:
        if today not in dates:
            raise RuntimeError(f"outputs/retractions.csv has no block dated {today}; run the check for that date first "
                               "(without --retry-unreachable). Nothing was written")
        mask = (existing["checked_on"] == today) & (existing["verdict"] == "unreachable")
        if not mask.any():
            return None
        records = existing.loc[mask, ["key", "pmid", "doi"]].to_dict("records")
        rounds = int(existing.loc[existing["checked_on"] == today, "retry_round"].astype(int).max()) + 1
        fresh = check_all(records, get, today)
        fresh["retry_round"] = str(rounds)
        for row in fresh.to_dict("records"):  # only today's row of each key: other dates' rows share the key
            existing.loc[(existing["checked_on"] == today) & (existing["key"] == row["key"]), list(row)] = list(row.values())
        existing[COLUMNS + ["retry_round"]].to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
        return fresh
    if today in dates:
        return None
    if dates and today < max(dates):
        raise RuntimeError(f"outputs/retractions.csv already has a block dated {max(dates)}, later than {today}; blocks are "
                           "appended in date order. Nothing was written")
    table = check_all(kept_records(root), get, today)
    table["retry_round"] = "0"
    path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(path, mode="a", header=not path.exists(), index=False, encoding="utf-8", lineterminator="\n")
    return table


def main(argv):
    assert_pem_is_local()
    args = [a for a in argv if a != "--retry-unreachable"]
    retry = "--retry-unreachable" in argv
    if len(args) != 1:
        sys.exit("usage: python src/05_retractions.py YYYY-MM-DD [--retry-unreachable]  (the date of this check; a date that "
                 "already has a block is left alone; the flag re-checks only that block's unreachable records)")
    table = run(http_get, args[0], retry_unreachable=retry)
    if table is None:
        print("no unreachable record in the block for " + args[0] + "; nothing was checked or written" if retry else
              f"outputs/retractions.csv already has a block for {args[0]}; nothing was checked or written")
        return
    for verdict, n in table["verdict"].value_counts().items():
        print(f"{n:5d}  {verdict}")
    print("unreachable records stay in the study; run again to retry them" if (table["verdict"] == "unreachable").any() else "")


if __name__ == "__main__":
    main(sys.argv[1:])
