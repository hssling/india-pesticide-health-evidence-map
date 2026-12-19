"""Phase 2, Task 17: merge the re-read of the four repaired full texts into the adjudicated rows, at READ time, and recount the included set.

Run: PYTHONPATH=src python src/15_reread_merge.py   (NOT with -I: isolated mode ignores PYTHONPATH)

READS   data_raw/extraction/adjudication/returned/*_rows.csv        the returned adjudication (the audit record; never edited, rule 23)
        data_raw/extraction/reread/adjudication/reread_adj_rows.csv the re-read of the four repaired texts (DEV-11)
        data_raw/extraction/reread_02/adjudication/reread_adj_rows.csv  the targeted second re-read (Task 24, DEV-21), read only once its adjudicator
                                                                    has returned rows AND log (neither: the round has not run, skipped; one: refused)
        data/extraction/agreed.csv, manifest.csv                    the OTHER route: papers both readers agreed on never go to adjudication
WRITES  outputs/reread_supersession_log.csv   one row per superseded paper: original file, original and re-read row counts and verdicts (and, once a
                                              second re-read has superseded a paper, a `reread` column naming the round that replaced it)
        outputs/included_set.csv              every paper of the study, with its eligibility, reason, ROUTE (adjudicated | agreed) and source
PRINTS  the counts before and after (papers, eligibility include and exclude, and the includes of each route)

THE INCLUDED SET IS READ FROM BOTH ROUTES. The returned adjudication holds 190 of the 199 papers sent to the readers; the other 9 were agreed and are
in agreed.csv only. Counting the adjudication files alone gives 121 includes before the merge and 122 after, each 7 short of the study's 128 and 129.

The SHA-256 of every file in the source folders is taken before the read and again after the write; any difference stops the run, because a
returned file that changed would no longer be the record of what was decided.
"""
import hashlib
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem import rereadmerge

ROOT = Path(__file__).resolve().parents[1]
RETURNED = Path("data_raw") / "extraction" / "adjudication" / "returned"
AGREED = Path("data") / "extraction" / "agreed.csv"
MANIFEST = Path("data") / "extraction" / "manifest.csv"
REREAD = Path("data_raw") / "extraction" / "reread" / "adjudication" / "reread_adj_rows.csv"


def hashes(*folders):
    """{relative path: SHA-256} of every file in the folders."""
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for f in folders for p in sorted(Path(f).rglob("*")) if p.is_file()}


def build(root=ROOT):
    """Merge, write the two outputs, and return (counts before, counts after, the log), the counts of both routes together (`study_counts`).
    RuntimeError if any source file changed."""
    root = Path(root)
    returned = root / RETURNED
    rounds = rereadmerge.present_rereads(root)          # the first re-read, plus any later round whose adjudicator has returned (DEV-21)
    folders = [returned] + [rows.parent for _, rows, _ in rounds]
    before_hashes = hashes(*folders)
    original = rereadmerge.read_returned(returned)
    agreed = rereadmerge.read_agreed(root / AGREED)
    manifest = pd.read_csv(root / MANIFEST, dtype=str, keep_default_na=False)["key"]
    rows, log = rereadmerge.merge_reread(returned, [(name, path) for name, path, _ in rounds])
    india_basis = rereadmerge.load_india_basis(root)    # the rule needs it to decide which agreed papers it routes (a routed one that is adjudicated is counted once)
    before = rereadmerge.study_papers(original, agreed, manifest, india_basis)
    papers = rereadmerge.study_papers(rows, agreed, manifest, india_basis)
    out = root / "outputs"
    out.mkdir(parents=True, exist_ok=True)
    rereadmerge.committed_log(log).to_csv(out / "reread_supersession_log.csv", index=False, encoding="utf-8", lineterminator="\n")
    papers.to_csv(out / "included_set.csv", index=False, encoding="utf-8", lineterminator="\n")
    if hashes(*folders) != before_hashes:
        raise RuntimeError("a returned or re-read adjudication file changed during the merge: the audit record is broken")
    return rereadmerge.study_counts(before), rereadmerge.study_counts(papers), log


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/15_reread_merge.py")
    before, after, log = build()
    print("before:", before)
    print("after: ", after)
    print(rereadmerge.committed_log(log).to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1:])
