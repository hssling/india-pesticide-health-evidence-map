"""Phase 2, Task 36 (DEV-32): two small outputs the manuscript quotes, written to committed files instead of being computed on the fly or kept in a note.

Run (NOT with -I): PYTHONPATH=src python src/24_agreement_affiliation.py

WRITES (outputs/; nothing registered is touched):
  agreement_fulltext_eligibility.csv   stage, round, n, n_agree, percent, kappa, basis
        full_text_eligibility / registered     the two readers' include-or-exclude codes on the papers BOTH decided (data/extraction/pass1.csv, pass2.csv; `pem.armflow.both_decided`)
        full_text_eligibility / citation_arm   the same for the citation arm's first round (pass1_backward.csv, pass2_backward.csv): the figure the paper quotes
        full_text_eligibility / citation_arm_topup, citation_arm_both_rounds   the top-up round (one paper) and the two rounds together
        title_abstract_screen / citation_arm   the arm's title and abstract screen, from the 2x2 counts DEV-14 recorded (111 kept by both, 20 by pass 1 alone, 47 by pass 2 alone, of
                                               1,652 screened). The record-level passes of that screen are NOT committed, so this row is computed from those four counts, not from data.
  affiliation_only_sensitivity.csv     measure, n, of, note
        the counts that were only in the note text of table3_summary.csv (`pem.tables.affiliation_only_sensitivity`): included papers and association records whose Indian basis rests
        on the author affiliation alone, and the tier 3 pesticides with no study with and without them.
"""
import importlib
import math
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.armflow import both_decided, eligibility_of
from pem.tables import affiliation_only_sensitivity

ROOT = Path(__file__).resolve().parents[1]
DEV14_TA_COUNTS = {"both_keep": 111, "pass1_only": 20, "pass2_only": 47, "screened": 1652}      # DEV-14(f): the arm's title and abstract screen, recorded in prose only
AGREEMENT_COLUMNS = ["stage", "round", "n", "n_agree", "percent", "kappa", "basis"]


def kappa_2x2(both_yes: int, yes_no: int, no_yes: int, both_no: int) -> float:
    """Cohen's kappa of two readers' two-category decisions from the 2x2 counts; NaN where chance agreement is 1 (a single category used throughout)."""
    n = both_yes + yes_no + no_yes + both_no
    observed = (both_yes + both_no) / n
    p1, p2 = (both_yes + yes_no) / n, (both_yes + no_yes) / n
    chance = p1 * p2 + (1 - p1) * (1 - p2)
    return float("nan") if chance == 1 else (observed - chance) / (1 - chance)


def _read(root, rel):
    path = Path(root) / rel
    if not path.exists():
        raise ValueError(f"{path} is missing")
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _decisions(root, name) -> dict:
    return eligibility_of(_read(root, f"data/extraction/{name}"))


def _row(stage, rnd, result, basis) -> dict:
    n = result["n"]
    kappa = result["kappa"]
    agree = round(result["percent"] * n / 100) if result["percent"] is not None else 0
    return {"stage": stage, "round": rnd, "n": n, "n_agree": agree, "percent": "" if result["percent"] is None else f"{result['percent']:.4f}",
            "kappa": "" if kappa is None or (isinstance(kappa, float) and math.isnan(kappa)) else f"{kappa:.4f}", "basis": basis}


def agreement_table(root) -> pd.DataFrame:
    """The agreement table (see the module docstring); ValueError if an input is missing or the two passes of a round do not cover the same papers."""
    rows = []
    reg = both_decided(_decisions(root, "pass1.csv"), _decisions(root, "pass2.csv"))
    rows.append(_row("full_text_eligibility", "registered", reg, "include or exclude as coded by both readers: data/extraction/pass1.csv and pass2.csv (pem.armflow.both_decided)"))
    p1, p2 = _decisions(root, "pass1_backward.csv"), _decisions(root, "pass2_backward.csv")
    t1, t2 = _decisions(root, "pass1_backward_topup.csv"), _decisions(root, "pass2_backward_topup.csv")
    rows.append(_row("full_text_eligibility", "citation_arm", both_decided(p1, p2),
                     "as above, the arm's first round: data/extraction/pass1_backward.csv and pass2_backward.csv (the figure the paper quotes; reconcile_counts_backward.csv agrees)"))
    rows.append(_row("full_text_eligibility", "citation_arm_topup", both_decided(t1, t2), "the top-up round: pass1_backward_topup.csv and pass2_backward_topup.csv (one paper decided by both; kappa has no value)"))
    rows.append(_row("full_text_eligibility", "citation_arm_both_rounds", both_decided({**p1, **t1}, {**p2, **t2}), "the two rounds of the arm together"))
    c = DEV14_TA_COUNTS
    n = c["screened"]
    both_no = n - c["both_keep"] - c["pass1_only"] - c["pass2_only"]
    ta = {"n": n, "percent": 100 * (c["both_keep"] + both_no) / n, "kappa": kappa_2x2(c["both_keep"], c["pass1_only"], c["pass2_only"], both_no)}
    rows.append(_row("title_abstract_screen", "citation_arm", ta, "from the 2x2 counts DEV-14(f) recorded (111 kept by both, 20 by pass 1 alone, 47 by pass 2 alone, 1,652 screened); "
                                                                   "the record-level passes of this screen are not committed, so this row is computed from those counts"))
    return pd.DataFrame(rows, columns=AGREEMENT_COLUMNS)


def affiliation_table(root) -> pd.DataFrame:
    """The affiliation-only sensitivity (see the module docstring), from the committed inputs of the registered tables, read and not rewritten."""
    tables = importlib.import_module("11_tables")
    inputs = tables.load_inputs(Path(root))
    tables.check_ready(inputs)
    from pem.combined import split_unresolved
    records, _ = split_unresolved(inputs["records"])
    targets = tables.targets_of(inputs)
    s = affiliation_only_sensitivity(records, inputs["paper_status"], targets)
    primary = tables.headline_of(inputs, targets)["n_no_study"]
    note = "an included paper or an association record whose India basis rests on the author's recorded address alone (pem.indiabasis, DEV-17)"
    rows = [("included_papers_affiliation_only", s["n_papers"], s["n_included_papers"], note),
            ("association_records_affiliation_only", s["n_records"], s["n_total_records"], note),
            ("tier3_no_study_primary", primary, s["n_targets"], "the primary measure: tier 3 pesticides with no included study (table3_summary.csv, primary)"),
            ("tier3_no_study_without_affiliation_only", s["n_no_study_without"], s["n_targets"], "the primary measure with every affiliation-only record removed (table3_summary.csv, sensitivity_without_affiliation_only)")]
    return pd.DataFrame(rows, columns=["measure", "n", "of", "note"])


def build(root=None, out=None) -> dict:
    """Write the two files to `out` (default <root>/outputs); returns {name: frame}. Nothing is written if a table cannot be built."""
    root = Path(ROOT if root is None else root)
    out = Path(out) if out is not None else root / "outputs"
    built = {"agreement_fulltext_eligibility": agreement_table(root), "affiliation_only_sensitivity": affiliation_table(root)}
    out.mkdir(parents=True, exist_ok=True)
    for name, frame in built.items():
        frame.to_csv(out / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")
    return built


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/24_agreement_affiliation.py")
    try:
        built = build(ROOT)
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")
    for name, frame in built.items():
        print(name)
        print(frame.drop(columns=["basis", "note"], errors="ignore").to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1:])
