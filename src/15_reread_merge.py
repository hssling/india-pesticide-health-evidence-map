"""Phase 2, Task 17: merge the re-read of the four repaired full texts into the adjudicated rows, at READ time, and recount the included set.

Run: PYTHONPATH=src python src/15_reread_merge.py   (NOT with -I: isolated mode ignores PYTHONPATH)

READS   data_raw/extraction/adjudication/returned/*_rows.csv        the returned adjudication (the audit record; never edited, rule 23)
        data_raw/extraction/reread/adjudication/reread_adj_rows.csv the re-read of the four repaired texts (DEV-11)
WRITES  outputs/reread_supersession_log.csv   one row per superseded paper: original file, original and re-read row counts and verdicts
        outputs/included_set.csv              the study's included set from now on: paper, eligibility, reason, source of its rows
PRINTS  the counts before and after (papers, rows, eligibility include and exclude)

The SHA-256 of every file in both source folders is taken before the read and again after the write; any difference stops the run, because a
returned file that changed would no longer be the record of what was decided.
"""
import hashlib
import sys
from pathlib import Path

from import_guard import assert_pem_is_local
from pem import rereadmerge

ROOT = Path(__file__).resolve().parents[1]
RETURNED = Path("data_raw") / "extraction" / "adjudication" / "returned"
REREAD = Path("data_raw") / "extraction" / "reread" / "adjudication" / "reread_adj_rows.csv"


def hashes(*folders):
    """{relative path: SHA-256} of every file in the folders."""
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for f in folders for p in sorted(Path(f).rglob("*")) if p.is_file()}


def build(root=ROOT):
    """Merge, write the two outputs, and return (counts before, counts after, the log). RuntimeError if any source file changed."""
    root = Path(root)
    returned, reread = root / RETURNED, root / REREAD
    before_hashes = hashes(returned, reread.parent)
    original = rereadmerge.read_returned(returned)
    rows, log = rereadmerge.merge_reread(returned, reread)
    papers = rows[rows["row_type"] == "paper"][["paper", "eligibility", "reason", "source"]].sort_values("paper")
    out = root / "outputs"
    out.mkdir(parents=True, exist_ok=True)
    log.to_csv(out / "reread_supersession_log.csv", index=False, encoding="utf-8", lineterminator="\n")
    papers.to_csv(out / "included_set.csv", index=False, encoding="utf-8", lineterminator="\n")
    if hashes(returned, reread.parent) != before_hashes:
        raise RuntimeError("a returned or re-read adjudication file changed during the merge: the audit record is broken")
    return rereadmerge.counts(original), rereadmerge.counts(rows), log


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/15_reread_merge.py")
    before, after, log = build()
    print("before:", before)
    print("after: ", after)
    print(log.to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1:])
