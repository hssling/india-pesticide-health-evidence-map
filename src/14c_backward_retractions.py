"""Phase 2, Task 15, step 6: the retraction check on the backward arm.

Run: PYTHONPATH=src python src/14c_backward_retractions.py YYYY-MM-DD [--retry-unreachable]   (live: PubMed and Crossref; NOT
with -I, see import_guard). Reads data/search/records_backward.csv and writes
  outputs/retractions_backward.csv   key, pmid, doi, verdict, checked_on, source, signal, retry_round   (ids only)
and adds the counts to outputs/backward_log.csv (retraction_retracted, _not_retracted, _unreachable, _not_checked).

This is NOT a second implementation of the check. It stages the arm as the "kept records" of a throw-away root and runs
`05_retractions.run` on it, so the check, its required and supplementary queries (DEV-5: PubMed by PMID is required, Crossref by
DOI is required when there is no PMID and supplementary when there is), the one-block-per-date rule and `--retry-unreachable`
are exactly 05's. The registered pool's outputs/retractions.csv is never read or written here.

The one difference is a word. 05 gives a record with no identifier `unreachable` (a service could not be asked); for the arm
such a record is `not_checked` instead: there is nothing to ask a service about, it is listed here with source `no_identifier`,
and it is counted in the log. It is never `not_retracted`, and it is not removed from the study either (a missing identifier is
not a retraction). `unreachable` keeps its meaning of a service that failed, and only those rows are re-checked on a retry.
"""
import importlib
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.fetch import http_get
from pem.retraction import COLUMNS as RETRACTION_COLUMNS

ROOT = Path(__file__).resolve().parents[1]
OUT = Path("outputs") / "retractions_backward.csv"
VERDICTS = ("retracted", "not_retracted", "unreachable", "not_checked")


def _read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def run(get, today, root=ROOT, retry_unreachable=False):
    """Check the arm through 05_retractions.run and write outputs/retractions_backward.csv. Returns the block that was checked
    (05's rows, with no-identifier records as `not_checked`), or None when 05 had nothing to do (the date already has a block, or
    a retry found no unreachable record); then nothing is written."""
    retractions = importlib.import_module("05_retractions")
    root = Path(root)
    arm = _read(root / "data" / "search" / "records_backward.csv")
    target = root / OUT
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        (stage / "data" / "search").mkdir(parents=True)
        (stage / "data" / "screening").mkdir(parents=True)
        (stage / "outputs").mkdir()
        arm.to_csv(stage / "data" / "search" / "records.csv", index=False)
        arm[["key"]].to_csv(stage / "data" / "screening" / "ta_kept.csv", index=False)
        if target.exists():
            shutil.copyfile(target, stage / "outputs" / "retractions.csv")
        block = retractions.run(get, today, root=stage, retry_unreachable=retry_unreachable)
        if block is None:
            return None
        table = _read(stage / "outputs" / "retractions.csv")
    table.loc[(table["source"] == "no_identifier") & (table["verdict"] == "unreachable"), "verdict"] = "not_checked"
    block = block.copy()
    block.loc[(block["source"] == "no_identifier") & (block["verdict"] == "unreachable"), "verdict"] = "not_checked"
    target.parent.mkdir(parents=True, exist_ok=True)
    table[RETRACTION_COLUMNS + ["retry_round"]].to_csv(target, index=False, encoding="utf-8", lineterminator="\n")
    latest = table[table["checked_on"] == max(table["checked_on"])]
    importlib.import_module("14_backward_arm").update_log(
        root, {f"retraction_{v}": (int((latest["verdict"] == v).sum()), None) for v in VERDICTS})
    return block


def main(argv):
    assert_pem_is_local()
    args = [a for a in argv if a != "--retry-unreachable"]
    if len(args) != 1:
        sys.exit("usage: python src/14c_backward_retractions.py YYYY-MM-DD [--retry-unreachable]")
    block = run(http_get, args[0], retry_unreachable="--retry-unreachable" in argv)
    if block is None:
        print("nothing to check or write for " + args[0])
        return
    for verdict, n in block["verdict"].value_counts().items():
        print(f"{n:5d}  {verdict}")


if __name__ == "__main__":
    main(sys.argv[1:])
