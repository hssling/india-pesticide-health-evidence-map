"""Phase 2, step 6b: repair full texts that parsed but lost their tables (DEV-11).

Run: PYTHONPATH=src python src/06b_fulltext_repair.py   (live: NCBI PMC only; NOT with -I, see 06_fulltext.py).

`pem.fulltext.fetch` stops at the first source that returns a document which parses, and a Europe PMC copy can parse and still
carry none of its table bodies. For every record of data/fulltext/status.csv with `fulltext_status` full, a `source` of epmc_oa
or pmc and a PMCID in data/search/records.csv, this fetches the NCBI PMC copy and measures what share of the numbers in its
`<table>` bodies appear in the stored text (`pem.completeness`). Where that share is strictly below 10% the stored text is
replaced by `pem.completeness.repair_text`: what `pem.fulltext.sections` extracts from the NCBI copy (the project's extractor,
called, not copied) plus the tables and figures of the copy's `<floats-group>`. `sections` reads `<body>` only, so a file whose
tables sit in `<floats-group>` loses all of them whichever service supplied it: that is the cause of the defect, and
`pem/fulltext.py` is deposited and is not edited.

  data_raw/fulltext/text_superseded/<same name>   the text the first pass of readers saw, moved here before the new one is
                                                  written (git-ignored with the rest of data_raw/; part of the audit record).
                                                  A superseded file that already exists is never overwritten: the record is
                                                  refused and named.
  outputs/fulltext_completeness.csv               one row per record checked, with the denominator of the check:
                                                  key, pmcid, source, tokens_total, tokens_present, share (all BEFORE any repair),
                                                  share_after (of a repaired text), image_tables (see below), action.
`action`: ok (tables present); repaired; image_tables_unreadable (no `<table>` holds a numeric token and the copy has tables kept
as images, `<table-wrap>` with no `<table>`: their numbers are in no text we can make, the loss is NOT repaired and is named in
DEV-11); inapplicable_no_table (no `<table>` and no image table); inapplicable_no_numbers (`<table>`s exist, none with a numeric
token); or fetch_failed (no verdict: the NCBI request failed, the copy has no body, or the replacement would hold under 90% of
the table numbers or 200 characters or fewer; nothing was changed). `image_tables` counts the image tables of every record,
including `ok` ones. The check covers the XML-derived texts only (epmc_oa, pmc); texts from PDFs cannot be tested this way.
`source` is the source the record had when it was checked; status.csv is not edited, so a repaired record keeps its earlier
source there and the report is where the repair is recorded.

Requests to NCBI: one a second at most, User-Agent nexus-studies-search/1.0, no contact details. The script exits 1, naming
the records, if any fetch failed, so a partial run can never read as a clean one. Re-running is safe: a repaired text is
complete, so the second pass finds it `ok`, and the report then keeps the earlier `repaired` row (the counts found BEFORE the
repair and the source it had) instead of overwriting the record of what was done.
"""
import logging
import shutil
import sys
import time
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.completeness import coverage, image_tables, is_incomplete, repair_text, table_bodies
from pem.fetch import http_get
from pem.fulltext import PMC_XML

ROOT = Path(__file__).resolve().parents[1]
LOG = logging.getLogger("pem.fulltext_repair")
SOURCES = ("epmc_oa", "pmc")
COLUMNS = ["key", "pmcid", "source", "tokens_total", "tokens_present", "share", "share_after", "image_tables", "action"]
ACCEPT = 0.90  # a replacement must hold at least this share of the table numbers (the four real repairs reached 100%)
MIN_CHARS = 200  # a replacement of this length or less is not a paper
MIN_INTERVAL = 1.0  # seconds between requests to NCBI


def candidates(root):
    """(key, pmcid, source, text path) for every record the check applies to, in status.csv order."""
    status = pd.read_csv(root / "data" / "fulltext" / "status.csv", dtype=str, keep_default_na=False)
    pool = pd.read_csv(root / "data" / "search" / "records.csv", dtype=str, keep_default_na=False).set_index("key")
    out = []
    for row in status.itertuples():
        if row.fulltext_status != "full" or row.source not in SOURCES or row.key not in pool.index:
            continue
        pmcid = pool.at[row.key, "pmcid"].strip()
        if pmcid:
            out.append((row.key, pmcid, row.source, root / row.path))
    return out


def check(row, key, path, xml, superseded, threshold, was_repaired):
    """Fill `row` for one record from the NCBI copy `xml` and repair its text if it is incomplete. Raises on any failure, with
    the stored text and the superseded folder untouched."""
    if b"<body" not in xml:
        raise ValueError("the NCBI copy has no body")
    stored = path.read_text(encoding="utf-8")
    present, total = coverage(stored, xml)
    images = image_tables(xml)
    row.update(tokens_total=total, tokens_present=present, share=f"{present / total:.4f}" if total else "",
               image_tables=images)
    if not is_incomplete(stored, xml, threshold):
        if total:
            row["action"] = "ok"
            row["share_after"] = row["share"] if was_repaired else ""  # measured now, on the repaired text
        else:
            row["action"] = "image_tables_unreadable" if images else (
                "inapplicable_no_numbers" if table_bodies(xml) else "inapplicable_no_table")
        return
    text = repair_text(xml)
    if len(text) <= MIN_CHARS:
        raise ValueError(f"the text extracted from the NCBI copy is {MIN_CHARS} characters or fewer")
    after, after_total = coverage(text, xml)
    if is_incomplete(text, xml, ACCEPT):
        raise ValueError(f"the replacement text would hold only {after} of {after_total} table numbers (under {ACCEPT:.0%})")
    target = superseded / path.name
    if target.exists():
        raise FileExistsError(f"{target} already exists; a superseded text is never overwritten")
    superseded.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target)
    path.write_text(text, encoding="utf-8", newline="\n")
    row["share_after"] = f"{after / after_total:.4f}"
    row["action"] = "repaired"


def run(get, root=ROOT, sleep=time.sleep, clock=time.monotonic, threshold=0.10):
    """Check every candidate and repair the incomplete ones. `get(url)` returns the NCBI reply as bytes. Returns
    (rows, failed): the report rows and the keys that got no verdict. Writes the report even when some fetches failed."""
    root = Path(root)
    superseded = root / "data_raw" / "fulltext" / "text_superseded"
    report = root / "outputs" / "fulltext_completeness.csv"
    repaired_before = {}  # a re-run finds a repaired text complete; the report keeps what the repair found and did
    if report.exists():
        earlier = pd.read_csv(report, dtype=str, keep_default_na=False)
        repaired_before = {r["key"]: r for r in earlier.to_dict("records") if r["action"] == "repaired"}
    rows, failed, last = [], [], None
    for key, pmcid, source, path in candidates(root):
        row = {"key": key, "pmcid": pmcid, "source": source, "tokens_total": "", "tokens_present": "", "share": "",
               "share_after": "", "image_tables": "", "action": "fetch_failed"}
        rows.append(row)
        if last is not None and clock() - last < MIN_INTERVAL:
            sleep(MIN_INTERVAL - (clock() - last))
        last = clock()
        try:
            check(row, key, path, get(PMC_XML.format(pmcid.removeprefix("PMC"))), superseded, threshold, key in repaired_before)
        except Exception as error:  # noqa: BLE001 - one record's failure must not stop the others; it is named at the end
            LOG.warning("%s (%s): %s: %s", key, pmcid, type(error).__name__, error)
            row["action"] = "fetch_failed"
            failed.append(key)
        if key in repaired_before and row["action"] != "repaired":
            # keep what the repair found and did; a failure this time is still named and still makes the run exit 1
            earlier_row = {k: v for k, v in repaired_before[key].items() if k in COLUMNS}
            measured = {k: row[k] for k in ("share_after", "image_tables") if row[k] != ""}
            row.update(earlier_row)
            row.update(measured)
    report.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=COLUMNS, dtype=str).to_csv(report, index=False, encoding="utf-8", lineterminator="\n")
    return rows, failed


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: python src/06b_fulltext_repair.py  (no arguments; safe to re-run)")
    rows, failed = run(lambda url: http_get(url, raw=True))
    for action in ("ok", "repaired", "image_tables_unreadable", "inapplicable_no_table", "inapplicable_no_numbers", "fetch_failed"):
        print(f"{sum(r['action'] == action for r in rows):5d}  {action}")
    for r in rows:
        if r["action"] == "repaired":
            print(f"        repaired {r['key']} ({r['pmcid']}): {r['tokens_present']} of {r['tokens_total']} table numbers were present")
    if failed:
        sys.exit(f"{len(failed)} record(s) got no verdict, so this run is not complete: {', '.join(failed)}. Run again.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    main(sys.argv[1:])
