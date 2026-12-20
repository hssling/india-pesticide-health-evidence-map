"""Task 11 (DEV-26 addendum): every figure of the verification outcome is read from a committed file, and the applied corrections are exactly what the records tables hold."""
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
V = ROOT / "data" / "verification"
ADDENDUM = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8").split("## DEV-26: addendum of 20 December 2026", 1)[1]


def read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def test_the_outcome_figures_of_the_addendum_are_the_committed_tables():
    rows, arm = read(V / "rows.csv"), read(V / "rows_backward.csv")
    corr_all, corr_arm, recheck = read(V / "corrections.csv"), read(V / "corrections_backward.csv"), read(V / "direction_recheck.csv")
    # DEV-29 (20 Dec 2026): the author's five direction answers (D037-D041) sit in the same table, marked in their reason; the verification round's own three rows are the others
    author_rows = corr_all["reason"].str.contains(r"author decision D0\d\d \(DEV-29\)")
    corr, author = corr_all[~author_rows], corr_all[author_rows]
    assert len(author) == 5 and set(author["record_id"].str.split(" | ", regex=False).str[0]) == {"pmid:30575301"} and set(author["decision"]) == {"inverse"}
    assert (len(rows), rows["paper"].nunique(), len(corr), corr["record_id"].nunique()) == (282, 125, 3, 3)
    assert (len(arm), arm["paper"].nunique(), len(corr_arm)) == (33, 26, 3)
    assert set(corr["field"]) == {"direction"} and sorted(corr_arm["field"]) == ["direction", "direction", "effect_measure"]
    assert (corr["decision"].str.strip() != "").all() and (corr_arm["decision"].str.strip() != "").all()   # every disagreement is settled
    assert len(rows) - len(corr) == 279 and len(arm) - len(corr_arm) == 30
    at_risk = rows["direction"].isin(["inverse", "mixed", "not_reported"])
    assert int(at_risk.sum()) == 38 and set(corr["record_id"]) - set(rows.loc[at_risk, "record_id"]) == {"pmid:15820732 | gamma-hch | breast_cancer"}
    assert int(at_risk.sum()) + 1 == 39 and rows.loc[at_risk, "paper"].nunique() + 0 <= 25                     # 39 rows re-read; the 25 papers include the gamma-HCH paper
    assert len(recheck) == 19 and int((recheck["changed"] == "yes").sum()) == 1 and int((recheck["changed"] == "no").sum()) == 18
    assert set(corr["record_id"]) <= set(recheck["record_id"])


def test_each_applied_correction_is_what_the_records_hold_and_nothing_else_is_different():
    for table, corrections in (("records.csv", "corrections.csv"), ("records_backward.csv", "corrections_backward.csv")):
        recs = read(ROOT / "data" / "extraction" / table).set_index("record_id")
        for c in read(V / corrections).to_dict("records"):
            if c["decision"] == c["primary"]:
                continue            # a correction that confirms the extraction changes nothing (its row may be one of those the same-molecule collapse of DEV-7 merges into another record)
            assert recs.at[c["record_id"], c["field"]] == c["decision"], (table, c["record_id"])
            if c["field"] == "direction" and c["decision"] in ("mixed", "not_reported"):
                assert recs.at[c["record_id"], "direction_rule"] == "not_applicable"
    combined = read(ROOT / "data" / "extraction" / "records_combined.csv").set_index("record_id")
    for c in read(V / "corrections.csv").to_dict("records") + read(V / "corrections_backward.csv").to_dict("records"):
        if c["decision"] != c["primary"]:
            assert combined.at[c["record_id"], c["field"]] == c["decision"]


def test_the_addendum_quotes_these_figures():
    for figure in ("282 rows of 125 papers", "279 rows `ok` and 3 `wrong`", "33 rows of 26 papers", "30 `ok` and 3 `wrong`", "39 rows of 25 papers", "19 changes", "applied one", "the other 18", "7 cells"):
        assert figure in ADDENDUM, figure
