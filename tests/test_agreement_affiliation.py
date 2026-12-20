"""Task 36 (DEV-32): two small committed outputs that carry numbers the manuscript had only computed on the fly or quoted from a note.

  outputs/agreement_fulltext_eligibility.csv   the two readers' agreement on the full-text include/exclude decision (registered round and citation arm), and the citation arm's title and
                                               abstract screen, from the 2x2 counts DEV-14 recorded (the record-level passes of that screen are not committed)
  outputs/affiliation_only_sensitivity.csv     the counts that were only in the note text of table3_summary.csv (papers and records resting on author affiliation alone; tier 3 pesticides
                                               with no study, with and without them)

Both are READ-ONLY views of committed data: the step writes only these two files and every number is recomputed from the committed inputs.
"""
import importlib
import math
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
step = importlib.import_module("24_agreement_affiliation")


def read(name):
    return pd.read_csv(ROOT / "outputs" / name, dtype=str, keep_default_na=False)


# ---- the statistic ----------------------------------------------------------------------------------------------------------

def test_kappa_from_a_two_by_two_by_hand():
    # 20 both-yes, 5 yes/no, 10 no/yes, 15 no/no: observed 35/50 = 0.7; chance 0.5*0.6 + 0.5*0.4 = 0.5; kappa 0.4
    assert step.kappa_2x2(20, 5, 10, 15) == pytest.approx(0.4)
    assert step.kappa_2x2(5, 0, 0, 5) == pytest.approx(1.0)
    assert math.isnan(step.kappa_2x2(5, 0, 0, 0))            # one category only: kappa has no value


# ---- the agreement table ----------------------------------------------------------------------------------------------------

def test_the_committed_agreement_table_holds_the_numbers_the_manuscript_quotes():
    t = read("agreement_fulltext_eligibility.csv")
    assert list(t.columns) == ["stage", "round", "n", "n_agree", "percent", "kappa", "basis"]
    r = t.set_index(["stage", "round"])
    reg = r.loc[("full_text_eligibility", "registered")]
    assert (reg["n"], f"{float(reg['percent']):.1f}", f"{float(reg['kappa']):.2f}") == ("198", "96.0", "0.91")
    arm = r.loc[("full_text_eligibility", "citation_arm")]
    assert (arm["n"], f"{float(arm['percent']):.1f}", f"{float(arm['kappa']):.2f}") == ("72", "86.1", "0.69")
    ta = r.loc[("title_abstract_screen", "citation_arm")]
    assert (ta["n"], ta["n_agree"], f"{float(ta['percent']):.2f}", f"{float(ta['kappa']):.3f}") == ("1652", "1585", "95.94", "0.746")
    assert "DEV-14" in ta["basis"] and "not committed" in ta["basis"]
    assert "pass1.csv" in reg["basis"] and "pass1_backward.csv" in arm["basis"]


def test_the_table_is_what_the_step_computes_from_the_committed_passes(tmp_path):
    out = step.build(ROOT, tmp_path)
    assert (tmp_path / "agreement_fulltext_eligibility.csv").read_bytes().replace(b"\r\n", b"\n") == (ROOT / "outputs/agreement_fulltext_eligibility.csv").read_bytes().replace(b"\r\n", b"\n")
    assert (tmp_path / "affiliation_only_sensitivity.csv").read_bytes().replace(b"\r\n", b"\n") == (ROOT / "outputs/affiliation_only_sensitivity.csv").read_bytes().replace(b"\r\n", b"\n")
    assert set(out) == {"agreement_fulltext_eligibility", "affiliation_only_sensitivity"}


def test_the_arm_numbers_agree_with_the_reconcile_counts_the_manuscript_reads():
    counts = pd.read_csv(ROOT / "data/extraction/reconcile_counts_backward.csv", dtype=str, keep_default_na=False)
    b = counts[counts["source"] == "backward"].set_index("measure")["value"]
    arm = read("agreement_fulltext_eligibility.csv").set_index(["stage", "round"]).loc[("full_text_eligibility", "citation_arm")]
    assert arm["n"] == b["agreement_both_decided_n"] and f"{float(arm['percent']):.1f}" == b["agreement_both_decided_percent"] and f"{float(arm['kappa']):.2f}" == b["agreement_both_decided_kappa"]


def test_the_dev14_screen_counts_add_up_to_committed_figures():
    """The 2x2 of DEV-14 is not data in a file, but its margins are: 178 kept (records_backward.csv) of 1,652 screened (prisma_backward.csv)."""
    kept = len(pd.read_csv(ROOT / "data/search/records_backward.csv", dtype=str, keep_default_na=False))
    pb = read("prisma_backward.csv")
    screened = int(pb[(pb["line"] == "screened") & (pb["source"] == "backward")]["n"].iloc[0])
    both, only1, only2 = step.DEV14_TA_COUNTS["both_keep"], step.DEV14_TA_COUNTS["pass1_only"], step.DEV14_TA_COUNTS["pass2_only"]
    assert both + only1 + only2 == kept == 178 and screened == 1652


# ---- the affiliation-only sensitivity ----------------------------------------------------------------------------------------

def test_the_committed_affiliation_table_holds_the_counts_of_the_note():
    t = read("affiliation_only_sensitivity.csv").set_index("measure")
    assert list(read("affiliation_only_sensitivity.csv").columns) == ["measure", "n", "of", "note"]
    assert (t.loc["included_papers_affiliation_only", "n"], t.loc["included_papers_affiliation_only", "of"]) == ("38", "157")
    assert (t.loc["association_records_affiliation_only", "n"], t.loc["association_records_affiliation_only", "of"]) == ("70", "301")
    assert (t.loc["tier3_no_study_primary", "n"], t.loc["tier3_no_study_primary", "of"]) == ("33", "35")
    assert (t.loc["tier3_no_study_without_affiliation_only", "n"], t.loc["tier3_no_study_without_affiliation_only", "of"]) == ("33", "35")


def test_the_affiliation_counts_are_the_ones_in_table3_summarys_note():
    s = read("table3_summary.csv").set_index("measure").loc["sensitivity_without_affiliation_only"]
    t = read("affiliation_only_sensitivity.csv").set_index("measure")
    assert f"{t.loc['included_papers_affiliation_only', 'n']} of {t.loc['included_papers_affiliation_only', 'of']} included papers" in s["note"]
    assert f"{t.loc['association_records_affiliation_only', 'n']} of {t.loc['association_records_affiliation_only', 'of']} records" in s["note"]
    assert s["n"] == t.loc["tier3_no_study_without_affiliation_only", "n"] and s["of"] == t.loc["tier3_no_study_without_affiliation_only", "of"]


def test_the_step_leaves_the_registered_files_alone(tmp_path):
    step.build(ROOT, tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["affiliation_only_sensitivity.csv", "agreement_fulltext_eligibility.csv"]
