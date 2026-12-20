"""Task 31 (DEV-27): 11_tables.py and 12_figures.py over the COMBINED evidence set, on a scratch repository (the worked registered round of p12_fixtures plus a small arm)."""
import importlib
import json

import pandas as pd
import pytest
from combined_fixtures import (ARM_STATUS, counts_combined, paper_status_combined, prisma_backward, records_combined, write_combined)
from p12_fixtures import FULLTEXT, HANDSEARCH_LOG, PAPER_STATUS, POOL, RECORDS, RETRACTIONS, ROUTES, SEARCH_LOG
from test_tables_runner import _stub_hazard, make_root

from pem import combined as comb
from pem import prismacombined as pc

t11 = importlib.import_module("11_tables")
f12 = importlib.import_module("12_figures")


def root_of(tmp_path, **replace):
    return write_combined(make_root(tmp_path), **replace)


def lines(root):
    return pd.read_csv(root / "outputs" / "prisma.csv", dtype=str, keep_default_na=False).set_index("line")["n"].astype(int)


# ---- the tables and the headline over the union ------------------------------------------------------------------------

def test_the_default_reading_is_the_combined_tables_and_says_records_and_studies(tmp_path):
    root = root_of(tmp_path)
    h = t11.build(root, hazard=_stub_hazard)
    out = root / "outputs"
    assert h["n_records"] == 6 and h["n_records_main_layer"] == 4 and h["n_records_biomarker_layer"] == 2 and h["n_records_unresolved"] == 1
    t1 = pd.read_csv(out / "table1.csv", dtype=str, keep_default_na=False)
    assert "n_records" in t1.columns and "n_studies" not in t1.columns
    assert set(t1["study_id"]) == {"S1", "S2"} and t1.loc[t1["study_id"] == "S2", "journal"].iloc[0] == "J"          # primary paper k5 is the registered pool's
    t4 = pd.read_csv(out / "table4.csv", dtype=str, keep_default_na=False)
    assert len(t4) == 2 and set(t4["level"]) == {"molecule", "unresolved"}                                  # the unresolved record is a row of Table 4, not dropped
    assert t4.loc[t4["level"] == "unresolved", "pesticide_as_named"].iloc[0] == "Baytex-1000" and t4.loc[t4["level"] == "unresolved", "active"].iloc[0] == ""


def test_headline_keeps_every_key_and_adds_the_counts_by_source(tmp_path):
    root_c, root_r = root_of(tmp_path / "c"), make_root(tmp_path / "r")
    hc, hr = t11.build(root_c, hazard=_stub_hazard), t11.build(root_r, hazard=_stub_hazard, registered=True)
    assert set(hr) <= set(hc), "every key of the registered headline stays"
    assert hc["included_papers_by_source"] == {"registered": 2, "backward": 3} and hc["records_by_source"] == {"registered": 4, "backward": 2}
    assert hc["studies_by_source"] == {"registered_only": 1, "backward_only": 2, "both_rounds": 1, "all": 4} and hc["n_studies_with_papers_from_both_rounds"] == 1
    # abstract-only over the union: S2 (k5 + a1: both abstract only) is; S1 (k4 full), S4 (a2 full), S5 (a3 full) are not
    assert hc["abstract_only_union"]["n_abstract_only"] == 1 and hc["abstract_only_union"]["n_studies"] == 4 and hc["abstract_only_union"]["studies_share"] == [1, 4]
    assert hc["abstract_only_union"]["n_included_papers"] == 5 and hc["abstract_only_union"]["n_included_papers_abstract_only"] == 2
    assert hc["n_included_papers_abstract_only_by_source"] == {"registered": 1, "backward": 1}
    assert hc["n_studies_all"] == 4 and hc["n_studies_no_record"] == 1 and hc["n_studies"] == 2         # the pem keys count the studies with a resolved record


def test_the_headline_counts_agree_with_the_combined_counts_file(tmp_path):
    root = root_of(tmp_path)
    h = t11.build(root, hazard=_stub_hazard)
    counts = pc.read_counts(counts_combined())
    assert (h["n_records"], h["n_records_main_layer"], h["n_records_biomarker_layer"]) == (counts["records"], counts["records_main_layer"], counts["records_biomarker_layer"])
    assert sum(h["records_by_source"].values()) == counts["records"] and sum(h["included_papers_by_source"].values()) == counts["included_papers"]
    assert h["studies_by_source"]["all"] == counts["studies"] and h["n_studies_with_papers_from_both_rounds"] == counts["studies_with_papers_from_both_rounds"]
    assert h["studies_by_source"]["registered_only"] == counts["studies_registered_only"] and h["studies_by_source"]["backward_only"] == counts["studies_backward_only"]
    assert h["n_records_unresolved"] == counts["unresolved_records"]


def test_the_arm_abstract_only_report_makes_the_shared_study_abstract_only_in_table_1(tmp_path):
    root = root_of(tmp_path)
    t11.build(root, hazard=_stub_hazard)
    t1 = pd.read_csv(root / "outputs/table1.csv", dtype=str, keep_default_na=False)
    assert dict(zip(t1["study_id"], t1["abstract_only"])) == {"S1": "no", "S2": "yes"}


def test_a_retrieval_failed_in_the_arm_stops_the_run_and_writes_nothing(tmp_path):
    root = root_of(tmp_path, **{"data/fulltext/status_backward.csv": ARM_STATUS.assign(fulltext_status=["abstract_only", "full", "full", "abstract_only", "abstract_only", "retrieval_failed"])})
    with pytest.raises(RuntimeError, match="not finished"):
        t11.build(root, hazard=_stub_hazard)
    assert not (root / "outputs" / "headline.json").exists() and not (root / "outputs" / "prisma.csv").exists()


def test_an_unresolved_main_layer_record_is_refused_not_dropped():
    records = records_combined()
    records.loc[records["level"].eq("unresolved"), "layer"] = "main"
    with pytest.raises(ValueError, match="main-layer record has an unresolved"):
        comb.split_unresolved(records)


def test_registered_flag_keeps_the_registered_reading_and_needs_no_arm_files(tmp_path):
    root = make_root(tmp_path)
    h = t11.build(root, hazard=_stub_hazard, registered=True)
    assert h["n_records"] == 4 and "records_by_source" not in h
    assert not any(l.startswith(("arm_", "combined_")) for l in lines(root).index)


def test_a_missing_arm_file_is_named(tmp_path):
    root = root_of(tmp_path)
    (root / "outputs/prisma_backward.csv").unlink()
    with pytest.raises(ValueError, match="prisma_backward.csv is missing"):
        t11.build(root, hazard=_stub_hazard)


# ---- the PRISMA flow with its second branch ------------------------------------------------------------------------------

def test_prisma_csv_holds_the_registered_flow_the_arms_flow_and_the_included_box_and_they_match_the_counts_file(tmp_path):
    root = root_of(tmp_path)
    t11.build(root, hazard=_stub_hazard)
    n = lines(root)
    counts = pc.read_counts(counts_combined())
    # the registered lines are pem.prisma.flow's own
    assert n["sent_to_readers"] == 5 and n["included_papers"] == 2 and n["included_studies"] == 2
    # the arm's lines are the file's, the two rounds added
    assert n["arm_references_identified"] == 110 and n["arm_screened"] == 22 and n["arm_kept"] == 6 and n["arm_assessed"] == 5 and n["arm_included_papers"] == 3
    assert n["arm_excluded:insufficient_information"] == 1 and n["arm_excluded:not_india"] == 1
    # the included box IS reconcile_counts_combined.csv
    assert (n["combined_included_papers"], n["combined_included_studies"], n["combined_included_records"]) == (counts["included_papers"], counts["studies"], counts["records"])
    assert (n["combined_included_records_main_layer"], n["combined_included_records_biomarker_layer"]) == (counts["records_main_layer"], counts["records_biomarker_layer"])
    assert n["combined_included_papers"] == n["included_papers"] + n["arm_included_papers"]
    assert n["combined_excluded_full_text"] == n["excluded_full_text"] + sum(v for k, v in n.items() if k.startswith("arm_excluded:"))
    assert n["combined_retracted"] == n["retracted"] + n["arm_retracted"] and n["combined_sent_to_readers"] == n["sent_to_readers"] + n["arm_assessed"]


def test_every_arm_line_carries_its_from_file_and_each_rounds_own_number():
    arm = pc.arm_flow(prisma_backward()).set_index("line")
    note = arm.loc["arm_references_identified", "note"]
    assert "data/x.csv: references_identified" in note and "data/y.csv: references_identified" in note and "backward 100" in note and "backward_topup 10" in note
    assert "held for the author" in arm.loc["arm_excluded:insufficient_information", "note"]


@pytest.mark.parametrize("line, delta", [("screened", 1), ("kept", 1), ("fulltext_full", 1), ("assessed", 1), ("included_papers", 1), ("retracted", 1)])
def test_an_arm_that_does_not_add_up_is_refused(line, delta):
    table = prisma_backward()
    table.loc[(table["line"] == line) & (table["source"] == "backward"), "n"] += delta
    with pytest.raises(ValueError, match="arm's flow does not add up"):
        pc.arm_flow(table)


def test_an_arm_round_the_reading_does_not_know_is_refused_and_so_is_a_line_given_twice():
    table = prisma_backward()
    with pytest.raises(ValueError, match="does not know"):
        pc.arm_flow(table.assign(source=table["source"].replace("backward_topup", "backward_third")))
    with pytest.raises(ValueError, match="twice"):
        pc.arm_flow(pd.concat([table, table.iloc[:1]]))


@pytest.mark.parametrize("measure, delta", [("papers_registered", 1), ("papers_backward", 1), ("included_papers", 1), ("excluded", 1), ("retracted", 1), ("records", 1)])
def test_a_combined_count_that_disagrees_with_the_two_flows_stops_the_run(tmp_path, measure, delta):
    counts = counts_combined()
    counts.loc[counts["measure"] == measure, "value"] += delta
    root = root_of(tmp_path, **{"data/extraction/reconcile_counts_combined.csv": counts})
    with pytest.raises(ValueError, match="combined flow does not add up"):
        t11.build(root, hazard=_stub_hazard)
    assert not (root / "outputs" / "prisma.csv").exists()


# ---- studies with no record (the zero-row includes) are carried, not refused ---------------------------------------------

def test_the_registered_flow_carries_an_included_study_with_no_record():
    ps = PAPER_STATUS.copy()
    ps.loc[ps["paper"] == "k6", ["status", "reason", "study_id"]] = ["included", "include", "S9"]            # k6: full text, now a zero-row include
    table = pc.flow_all_studies(POOL, ROUTES, FULLTEXT, ps, RECORDS[["study_id", "layer", "primary_paper"]], RETRACTIONS, SEARCH_LOG, HANDSEARCH_LOG).set_index("line")["n"]
    assert (table["included_papers"], table["included_studies"], table["included_studies_no_record"]) == (3, 3, 1)
    assert (table["included_studies_main_layer"], table["included_studies_biomarker_layer"], table["included_studies_both_layers"]) == (2, 1, 1)
    assert table["included_studies"] == table["included_studies_main_layer"] + table["included_studies_biomarker_layer"] - table["included_studies_both_layers"] + table["included_studies_no_record"]


def test_the_flow_counts_the_provisional_exclusions():
    from pem.eligibilityoverride import DECIDED_BY_PROVISIONAL
    ps = PAPER_STATUS.copy()
    ps.loc[ps["paper"] == "k6", "decided_by"] = DECIDED_BY_PROVISIONAL
    table = pc.flow_all_studies(POOL, ROUTES, FULLTEXT, ps, RECORDS, RETRACTIONS, SEARCH_LOG, HANDSEARCH_LOG).set_index("line")["n"]
    assert table["excluded_full_text_provisional"] == 1 and table["included_studies_no_record"] == 0


def test_zero_record_studies_and_the_frame_the_abstract_only_definition_accepts():
    ps, records = paper_status_combined(), records_combined()
    assert comb.zero_record_studies(records, ps) == {"S4": ["a2"]}
    kept = comb.studies_with_records(ps, records)
    assert "a2" not in set(kept["paper"]) and len(kept) == len(ps) - 1
    ft = pd.concat([FULLTEXT, ARM_STATUS[["key", "fulltext_status"]]])
    assert comb.abstract_only_all_studies(ps, ft) == {"S2"}


def test_by_source_needs_the_combined_tables():
    with pytest.raises(ValueError, match="no source column"):
        comb.by_source(RECORDS, PAPER_STATUS)
    got = comb.by_source(records_combined(), paper_status_combined())
    assert got == {"included_papers": {"registered": 2, "backward": 3}, "records": {"registered": 4, "backward": 2},
                   "studies": {"registered_only": 1, "backward_only": 2, "both_rounds": 1, "all": 4}}


# ---- the figures ---------------------------------------------------------------------------------------------------------

def test_the_figures_script_draws_the_two_stream_fig1_from_the_combined_flow(tmp_path):
    root = root_of(tmp_path)
    paths = f12.build(root)
    assert [p.name for p in paths] == ["fig1_prisma.png", "fig2_evidence_map.png", "fig3_status_and_gap.png"] and all(p.stat().st_size > 10_000 for p in paths)
    registered = f12.build(root, out=tmp_path / "reg", registered=True)
    assert registered[0].stat().st_size != paths[0].stat().st_size


def test_fig1_combined_boxes_are_read_from_the_flow_and_the_final_box_is_the_combined_counts(tmp_path):
    from pem.figures_combined import fig1_combined_boxes
    flow = t11.flow_of(t11.load_inputs(root_of(tmp_path)))
    boxes = fig1_combined_boxes(flow)
    assert len(boxes["a"]) == 4 and len(boxes["b"]) == 4
    text = "\n".join(boxes["final"])
    assert "Included reports: 5 (2 from stream A, 3 from stream B)" in text and "Included studies: 4 (1 with reports from both streams)" in text
    assert "Association records: 6 (main layer 4; biomarker layer 2)" in text
    b = "\n".join(l for row in boxes["b"] for side in row for l in side)
    assert "Total: 110" in b and "References screened: 22" in b and "Excluded at title and abstract: 16" in b and "Assessed by two readers: 5" in b
    assert "insufficient information: 1 (held for the author, provisional)" in b and "not in India: 1" in b      # DEV-32 (21 Dec 2026): plain words for the reason codes
    assert "Removed before screening (PRISMA 2020): 86" in b and "country filter: 86" in b and "Duplicate references removed (key duplicates): 2" in b     # final review I-1
    assert "of which the retraction check could not reach a service (no identifier): 1 (not treated as retracted)" in b     # final review M-5
    # the numbers of the drawing are the flow's: change a flow line and the box follows
    changed = flow.assign(n=[9876 if l == "arm_screened" else 8765 if l == "combined_included_studies" else n for l, n in zip(flow["line"], flow["n"])])
    moved = fig1_combined_boxes(changed)
    assert "References screened: 9876" in "\n".join(l for row in moved["b"] for side in row for l in side)
    assert "Included studies: 8765" in "\n".join(moved["final"])


def test_the_drawn_fig1_has_both_streams_and_one_final_box_fed_from_each(tmp_path):
    from pem.figures_combined import _draw_fig1_combined
    flow = t11.flow_of(t11.load_inputs(root_of(tmp_path)))
    fig = _draw_fig1_combined(flow)
    ax = fig.axes[0]
    by = lambda gid: [a for a in ax.get_children() if a.get_gid() == gid]  # noqa: E731
    assert len(by("fig1-stream")) == 2 and len(by("fig1-box-final")) == 1
    assert len(by("fig1-box-left")) == 8 and len(by("fig1-box-right")) == 4 + 4        # stream B's identification row now carries the removed-before-screening box (final review I-1)
    assert len(by("fig1-arrow-final")) >= 4                                                # the arrow from B, and the elbow from A
    final = by("fig1-box-final")[0]
    left_bottoms = sorted(b.get_y() for b in by("fig1-box-left"))
    assert final.get_y() + final.get_height() < left_bottoms[0] + 1e-6                     # the final box is below every other box
    texts = {t.get_gid(): t.get_text() for t in ax.texts if t.get_gid() in ("fig1-text-final",)}
    assert "154" not in texts["fig1-text-final"] and "Association records: 6" in texts["fig1-text-final"]
    import matplotlib.pyplot as plt
    plt.close(fig)


def test_fig2_and_fig3_are_drawn_over_the_combined_records_without_the_unresolved_ones(tmp_path):
    from pem.figures import fig2_data
    root = root_of(tmp_path)
    records, unresolved = comb.split_unresolved(t11.load_inputs(root)["records"])
    assert len(unresolved) == 1 and len(records) == 5
    assert fig2_data(records)["n_records"] == 4 and set(unresolved["layer"]) == {"biomarker"}


# ---- nothing here writes source text or a tracked file ----------------------------------------------------------------------

def test_what_the_two_steps_write_holds_no_long_free_text(tmp_path):
    from test_committed_outputs_hold_no_source_text import LIMIT, too_long
    root = root_of(tmp_path)
    t11.build(root, hazard=_stub_hazard)
    for path in (root / "outputs").glob("*.csv"):
        assert too_long(path) == [], path.name
    written = json.loads((root / "outputs/headline.json").read_text())
    assert all(len(v) <= LIMIT for v in written.values() if isinstance(v, str))
