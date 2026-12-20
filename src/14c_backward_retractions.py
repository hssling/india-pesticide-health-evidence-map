"""Phase 2, Task 15, step 6: the retraction check on the backward arm.

Run: PYTHONPATH=src python src/14c_backward_retractions.py YYYY-MM-DD [--retry-unreachable]   (live: PubMed and Crossref; NOT
with -I, see import_guard). Reads data/search/records_backward.csv and writes
  outputs/retractions_backward.csv   key, pmid, doi, verdict, checked_on, source, signal, retry_round   (ids only)
and adds the counts to outputs/backward_log.csv (retraction_retracted, _not_retracted, _unreachable, and the
unreachable split into _no_identifier and _service_failed).

This is NOT a second implementation of the check. It stages the arm as the "kept records" of a throw-away root and runs
`05_retractions.run` on it, so the check, its required and supplementary queries (DEV-5: PubMed by PMID is required, Crossref by
DOI is required when there is no PMID and supplementary when there is), the one-block-per-date rule and `--retry-unreachable`
are exactly 05's. The registered pool's outputs/retractions.csv is never read or written here.

The verdict vocabulary is 05's and the deposited outputs/retractions.csv's: retracted, not_retracted, unreachable. A record with
no PMID and no DOI is `unreachable` with source `no_identifier` (nothing could be asked), exactly as there. `09_reconcile` and
`pem.prisma` count the unreachable line from verdict == "unreachable" alone, so a second word for this case would drop those
records from the PRISMA flow's unreachable line. `source` separates "nothing to ask" (`no_identifier`) from "the service did not
answer" (`failed:...`), and the log counts the two apart. A record in either state stays in the study (a missing identifier or a
failed service is not a retraction); a retry re-checks the `unreachable` rows, which for a `no_identifier` row asks nothing.
`--topup` (Task 27, DEV-23) checks the top-up's kept records (data/search/records_backward_topup_kept.csv) the same way, into
outputs/retractions_backward_topup.csv and the counts into outputs/backward_topup_log.csv (pem.arms names the files); the arm's are not touched.
"""
import importlib
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.arms import names
from pem.fetch import http_get
from pem.retraction import COLUMNS as RETRACTION_COLUMNS

ROOT = Path(__file__).resolve().parents[1]
OUT = Path("outputs") / "retractions_backward.csv"
VERDICTS = ("retracted", "not_retracted", "unreachable")  # 05's words


def _read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def run(get, today, root=ROOT, retry_unreachable=False, arm=True):
    """Check the arm through 05_retractions.run and write outputs/retractions_backward.csv. Returns the block that was checked
    (05's rows, unchanged), or None when 05 had nothing to do (the date already has a block, or
    a retry found no unreachable record); then nothing is written."""
    retractions = importlib.import_module("05_retractions")
    root = Path(root)
    files = names(arm)
    records = _read(root / files.records)
    target = root / files.retractions
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        (stage / "data" / "search").mkdir(parents=True)
        (stage / "data" / "screening").mkdir(parents=True)
        (stage / "outputs").mkdir()
        records.to_csv(stage / "data" / "search" / "records.csv", index=False)
        records[["key"]].to_csv(stage / "data" / "screening" / "ta_kept.csv", index=False)
        if target.exists():
            shutil.copyfile(target, stage / "outputs" / "retractions.csv")
        block = retractions.run(get, today, root=stage, retry_unreachable=retry_unreachable)
        if block is None:
            return None
        table = _read(stage / "outputs" / "retractions.csv")
    target.parent.mkdir(parents=True, exist_ok=True)
    table[RETRACTION_COLUMNS + ["retry_round"]].to_csv(target, index=False, encoding="utf-8", lineterminator="\n")
    latest = table[table["checked_on"] == max(table["checked_on"])]
    nothing_to_ask = (latest["verdict"] == "unreachable") & (latest["source"] == "no_identifier")
    counts = {f"retraction_{v}": int((latest["verdict"] == v).sum()) for v in VERDICTS}
    counts["retraction_unreachable_no_identifier"] = int(nothing_to_ask.sum())
    counts["retraction_unreachable_service_failed"] = int(((latest["verdict"] == "unreachable") & ~nothing_to_ask).sum())
    arm_module = importlib.import_module("14_backward_arm")
    if arm == "topup":
        arm_module.update_topup_log(root, counts, drop_prefix="retraction_")
    else:
        arm_module.update_log(root, {k: (v, None) for k, v in counts.items()}, drop_prefix="retraction_")
    return block


def main(argv):
    assert_pem_is_local()
    args = [a for a in argv if a not in ("--retry-unreachable", "--topup")]
    if len(args) != 1:
        sys.exit("usage: python src/14c_backward_retractions.py YYYY-MM-DD [--retry-unreachable] [--topup]")
    block = run(http_get, args[0], retry_unreachable="--retry-unreachable" in argv, arm="topup" if "--topup" in argv else True)
    if block is None:
        print("nothing to check or write for " + args[0])
        return
    for verdict, n in block["verdict"].value_counts().items():
        print(f"{n:5d}  {verdict}")


if __name__ == "__main__":
    main(sys.argv[1:])
