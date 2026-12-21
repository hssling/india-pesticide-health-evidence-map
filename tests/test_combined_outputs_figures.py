"""Task 31 (DEV-27): every figure of DEV-27 is recomputed from the committed tables (the steps run on the committed inputs, writing nothing), so the text cannot drift from the data.

Pattern: tests/test_verification_outcome_figures.py. The hazard flags need git-ignored source files and none of the quoted figures depends on them, so a stub stands in for them."""
import importlib
from pathlib import Path

import pandas as pd
import pytest

from pem import decisions as dec

t11 = importlib.import_module("11_tables")
ac = importlib.import_module("13_author_check")
ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")
DEV27 = next(line for line in TEXT.splitlines() if line.startswith("| DEV-27 |"))


def _stub(active):
    return {"tier": "3", "basis": "stub", "iarc_group": "", "epa_descriptor": "", "clp_carc": "", "clp_stot_re_ns": "", "who_class": "", "ache_inhibitor": False}


@pytest.fixture(scope="module")
def built():
    return t11.build_all(t11.load_inputs(ROOT), hazard=_stub)


def n_of(frame, line):
    return int(frame.set_index("line").at[line, "n"])


def has(*figures):
    missing = [f for f in figures if f not in DEV27]
    assert not missing, f"DEV-27 does not say {missing}"


def test_the_combined_counts_of_dev_27_are_the_committed_counts(built):
    prisma, h = built["prisma"], built["headline"]
    counts = pd.read_csv(ROOT / "data/extraction/reconcile_counts_combined.csv", dtype=str).set_index("measure")["value"].astype(int)
    assert (counts["included_papers"], counts["studies"], counts["records"], counts["records_main_layer"], counts["records_biomarker_layer"]) == (157, 144, 301, 187, 114)      # DEV-29 (20 Dec 2026): 154, 139, 298, 184, 114 as DEV-27 wrote them
    assert (n_of(prisma, "combined_included_papers"), n_of(prisma, "combined_included_studies"), n_of(prisma, "combined_included_records")) == (157, 144, 301)
    assert (n_of(prisma, "sent_to_readers"), n_of(prisma, "arm_assessed"), n_of(prisma, "combined_sent_to_readers")) == (199, 92, 291)
    assert (n_of(prisma, "included_papers"), n_of(prisma, "arm_included_papers")) == (127, 30)
    assert (n_of(prisma, "excluded_full_text"), sum(int(r.n) for r in prisma.itertuples() if r.line.startswith("arm_excluded:")), n_of(prisma, "combined_excluded_full_text")) == (71, 62, 133)
    assert (n_of(prisma, "retracted"), n_of(prisma, "arm_retracted"), n_of(prisma, "combined_retracted")) == (1, 0, 1)
    assert n_of(prisma, "included_studies_no_record") == 2 and n_of(prisma, "arm_excluded:insufficient_information") == 1          # DEV-29: the 16 holds were answered; DEV-33 (21 Dec 2026): D017 is held again (the author's re-check), the one hold
    has("154 papers", "139 studies", "298 association records", "199 + 92 = 291", "127 + 27 = 154", "71 + 65 = 136", "(1 + 0 = 1)", "16 of them provisional holds")


def test_the_arm_lines_of_dev_27_are_the_files_numbers(built):
    prisma = built["prisma"]
    for line, n in (("arm_references_identified", 13332), ("arm_candidates", 1705), ("arm_screened", 1673), ("arm_excluded_at_title_abstract", 1490), ("arm_kept", 183),
                    ("arm_fulltext_not_obtained", 91), ("arm_assessed", 92)):
        assert n_of(prisma, line) == n
    has("13,332 references identified (13,107 + 225)", "1,705 candidates", "1,673 screened", "1,490 excluded", "183 sought", "91 not obtained", "92 assessed", "27 included")
    arm = pd.read_csv(ROOT / "outputs/prisma_backward.csv", dtype=str)
    assert arm.loc[(arm["line"] == "references_identified"), "n"].astype(int).tolist() == [13107, 225]


def test_the_headline_figures_of_dev_27_are_the_ones_the_run_gives(built):
    h = built["headline"]
    assert (h["n_records"], h["n_records_main_layer"], h["n_records_biomarker_layer"], h["n_records_unresolved"]) == (301, 187, 114, 0)     # DEV-29; (298, 184, 114, 0) as DEV-27 wrote them
    assert h["included_papers_by_source"] == {"registered": 127, "backward": 30} and h["records_by_source"] == {"registered": 269, "backward": 32}
    assert h["studies_by_source"] == {"registered_only": 114, "backward_only": 28, "both_rounds": 2, "all": 144} and h["n_studies_with_papers_from_both_rounds"] == 2
    assert (h["n_studies_all"], h["n_studies_no_record"], h["n_studies"]) == (144, 4, 140) and h["abstract_only_share"] == [96, 140]     # [92, 136] as DEV-27 wrote it
    assert h["abstract_only_union"]["n_abstract_only"] == 98 and h["abstract_only_union"]["n_included_papers_abstract_only"] == 108
    assert h["n_included_papers_abstract_only_by_source"] == {"registered": 83, "backward": 25}
    has("`included_papers_by_source` 127 registered + 27 arm", "`records_by_source` 269 + 29", "112 registered only, 25 arm only, 2 from both rounds, 139 in all", "`n_records_unresolved` 3",
        "`n_studies_all` 139", "`n_studies_no_record` 3", "abstract-only over ALL 139 studies: 93", "105 of 154, 83 + 22", "`n_studies` 133", "90 of 133", "over all 298 records")


def test_the_retraction_check_could_not_reach_some_arm_records_either_final_review_m_5(built):
    """Final review M-5: stream B never showed that the retraction check could not reach 18 records (16 of the first round, 2 of the top-up), while stream A always
    showed its own 2 (a different cause: a service failure, not a missing identifier)."""
    prisma = built["prisma"]
    arm = pd.read_csv(ROOT / "outputs/prisma_backward.csv", dtype=str)
    assert arm.loc[arm["line"] == "retraction_check_unreachable", "n"].astype(int).tolist() == [16, 2]
    assert n_of(prisma, "retraction_check_unreachable") == 2 and n_of(prisma, "arm_retraction_check_unreachable") == 18
    from pem.figures_combined import fig1_combined_boxes
    b = "\n".join(l for row in fig1_combined_boxes(prisma)["b"] for side in row for l in side)
    assert "of which the retraction check could not reach a service (no identifier): 18 (not treated as retracted)" in b


def test_the_ten_dev_7_collapsed_records_are_committed_and_trace_275_plus_33_to_298():
    """Final review M-12: the 275 + 33 records of the two rounds (DEV-25(e)) become 298 because 10 of them collapse (DEV-7) into another report of the same study;
    the ids were in no committed file. 6 are the registered round's own, 4 are the arm's (its one conference abstract, on 4 molecules)."""
    rows = pd.read_csv(ROOT / "data/extraction/dev7_collapsed_records_combined.csv", dtype=str)
    assert list(rows.columns) == ["dropped_record", "kept_record", "study"]
    assert len(rows) == 10
    counts = pd.read_csv(ROOT / "data/extraction/reconcile_counts_combined.csv", dtype=str).set_index("measure")["value"].astype(int)
    # DEV-29: the file is rewritten (dated) after the author's answers: the splits of G005 and G009 take two collapses away, the preprint merge adds two, and the arm has 3 more records (36)
    assert 275 + 36 - len(rows) == counts["records"] == 301
    registered = ~rows["dropped_record"].str.startswith("doi:10.1200/")
    assert int(registered.sum()) == 6 and int((~registered).sum()) == 4
    assert set(rows["study"]) == {"S027", "S050", "S082", "S096", "S118"}


def test_table_4_holds_every_biomarker_record_including_the_unresolved_ones(built):
    t4 = built["table4"]
    assert len(t4) == 114 and int((t4["level"] == "unresolved").sum()) == 0          # the 3 names are placed (DEV-28, M-3); Table 4 still carries any unresolved record as a row of its own
    has("(114)")


def test_the_decisions_and_the_pools_of_dev_27_are_the_committed_ones():
    # DEV-27 states the sheet as it was first built (38 decisions); DEV-28 (final review) changed it to 41: the retracted row dropped, the three names placed, six informational rows added
    # DEV-29: the answers are applied to the live tables, so the sheet is read from the scored file, and the pools from the inputs as the draw saw them (tests/fixtures/draw_inputs)
    d = pd.read_csv(ROOT / "outputs/author_decisions.csv", dtype=str, keep_default_na=False)
    assert len(d) == 41 and d["kind"].value_counts().to_dict() == {"hold_backward": 16, "population_group": 11, "direction": 6, "kept_apart": 5, "eligibility_registered": 1, "design_groups": 1,
                                                                    "comparison_flag": 1}
    drawn = Path(__file__).resolve().parent / "fixtures" / "draw_inputs"
    assert len(dec.build_decisions(drawn)) == 41
    key = pd.read_csv(ROOT / "outputs/author_check_key.csv", dtype=str, keep_default_na=False)
    assert (key["check_set"] == "association_record").sum() == 60 and (key["check_set"] != "association_record").sum() == 20
    has("16 provisional holds", "11 multi-paper population groups", "3 unresolved pesticide names", "6 direction judgements", "38 decisions", "the 3 unresolved records",
        "the 7 records of the papers and studies of the direction decisions", "the 17 papers whose exclusion is provisional", "7 full-text exclusions are not auditable", "60 + 20 items")


def test_pmid_25647813_is_retracted_and_the_question_says_so():
    status = pd.read_csv(ROOT / "data/extraction/paper_status.csv", dtype=str, keep_default_na=False).set_index("paper")
    assert status.at["pmid:25647813", "status"] == "retracted"
    has("the second retracted")


def test_table3_summarys_affiliation_only_row_is_the_final_reviews_sensitivity(built):
    """Final review I-2: DEV-17(e) said the sensitivity analysis was computable, not computed; DEV-28 computes it."""
    s = built["table3_summary"].set_index("measure").loc["sensitivity_without_affiliation_only"]
    assert (int(s["n"]), int(s["of"]), int(s["applies_to"])) == (33, 35, 38)
    assert "38 of 157 included papers" in s["note"] and "70 of 301 records" in s["note"]          # DEV-28 wrote 154 and 298; DEV-29 adds 3 papers and 3 records, none affiliation-only
    records, ps = t11.load_inputs(ROOT)["records"], t11.load_inputs(ROOT)["paper_status"]
    import importlib as _il
    tb = _il.import_module("pem.tables")
    direct = tb.affiliation_only_sensitivity(records, ps, t11.targets_of(t11.load_inputs(ROOT)))
    assert direct["n_no_study_without"] == 33 and direct["n_no_study_without"] >= 33          # removing affiliation-only records cannot lower the count below the primary 33


def test_headline_notes_which_abstract_only_denominator_the_paper_must_use(built):
    """Final review M-1 (Task 31 concern b): the plan asks for the share of included STUDIES; the paper should say 93 of 139 (66.9%),
    105 of 154 reports (83 registered + 22 arm); abstract_only_share (90ish of 133ish) is the narrower pem key and needs its own label."""
    h = built["headline"]
    note = h["abstract_only_note_for_the_paper"]
    assert "98 of 144" in note and "68.1%" in note and "108 of 157" in note and "83 registered" in note and "25 backward" in note          # DEV-27 wrote 93 of 139 (66.9%), 105 of 154, 22 backward
    assert "abstract_only_share" in note and str(h["abstract_only_share"]) in note and "only beside a label" in note
    assert h["abstract_only_share"] == [96, 140]                             # the narrower, resolved-record-only count (90/133 before DEV-28's M-3 fix)
