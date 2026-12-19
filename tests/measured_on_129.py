"""The two papers that left the included set between the measurements of DEV-14, DEV-15 and DEV-17 (made on 129 included papers) and Task 25 (127), Task 25.

The targeted round (DEV-21) adjudicated pmid:23543683 and pmid:29450776 a second time and EXCLUDED both (`out_of_scope_outcome`), so outputs/included_set.csv holds
127 `include`. The committed measurements that DEV-14, DEV-15 and DEV-17 report and pin (outputs/included_country_check.csv, outputs/backward_topical_ablation.csv,
outputs/backward_log.csv, the "28 of the 129" figure) were made on the 129 and are NOT re-made here: re-making them is a correction of those entries, which the controller
decides (Task 25 report, "stale figures"). A test that compares such a file with the included set therefore allows EXACTLY these two papers, and `check` proves they are
what they are said to be, so the allowance cannot widen silently.
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LEFT = ("pmid:23543683", "pmid:29450776")
ROUTE = "adjudicated"


def check():
    """AssertionError unless the committed included set holds both papers as `exclude` with `out_of_scope_outcome`, on the adjudicated route."""
    included = pd.read_csv(ROOT / "outputs" / "included_set.csv", dtype=str, keep_default_na=False).set_index("paper")
    for paper in LEFT:
        row = included.loc[paper]
        assert (row["eligibility"], row["reason"], row["route"]) == ("exclude", "out_of_scope_outcome", ROUTE), (paper, row.to_dict())


def with_left(papers):
    """`papers` (keys of the 127) plus the two, sorted: the 129 the committed measurements were made on."""
    check()
    return sorted(set(papers) | set(LEFT))
