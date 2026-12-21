"""Task 29 (DEV-25): the union grouping and the combined evidence tables (src/08_population_map.py --union, src/20_combine.py).

THREE LAYERS, as in tests/test_reconcile_backward.py: unit tests on synthetic rows (run everywhere); committed-file tests that recount every figure of DEV-25 from the committed tables
(run on a clean checkout); one raw-data test that skips, with the reason, where data_raw/ is absent. No test writes under the repository root."""
import importlib
from pathlib import Path

import pandas as pd
import pytest

from test_reconcile_runner import assoc_row, frame, paper_row

comb = importlib.import_module("20_combine")
pm = importlib.import_module("08_population_map")
rec = importlib.import_module("09_reconcile")

ROOT = Path(__file__).resolve().parents[1]
EXTRACTION = ROOT / "data" / "extraction"
OUTPUTS = ROOT / "outputs"
DOC = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")


def table(name, folder=EXTRACTION):
    return pd.read_csv(folder / name, dtype=str, keep_default_na=False)


def dev25():
    return next(line for line in DOC.splitlines() if line.startswith("| DEV-25 |"))


def counts():
    frame_ = table("reconcile_counts_combined.csv")
    assert frame_["measure"].is_unique
    return dict(zip(frame_["measure"], frame_["value"]))


def n(measure):
    return int(counts()[measure])


# ---- unit tests ---------------------------------------------------------------------------------------------------

def papers_of(*specs):
    """specs: (paper, population label, source, report_type): included-paper rows with the columns `link_reports` and `_records` read."""
    rows = []
    for paper, label, source, report_type in specs:
        rows.append({**paper_row(paper, population=label, report_type=report_type), "india_basis": "reader", "source": source, "year": "2010"})
    return pd.DataFrame(rows).drop(columns=["row_type"])


def umap(**labels):
    return pd.DataFrame({"label": list(labels), "population_id": list(labels.values()), "reason": ""})


def test_papers_of_both_rounds_with_one_population_id_are_one_study_and_the_primary_is_the_fullest_report():
    papers = papers_of(("P1", "A", "registered", "full_paper"), ("P2", "B", "backward", "conference_abstract"), ("P3", "C", "backward", "full_paper"))
    linked = comb.link_union(papers, umap(A="G1", B="G1", C="G2"))
    assert linked["study_id"]["P1"] == linked["study_id"]["P2"] != linked["study_id"]["P3"]
    assert linked.loc["P1", "primary"] and not linked.loc["P2", "primary"] and linked.loc["P2", "linked_reports"] == "P1"
    with pytest.raises(ValueError, match="not in population_map_union"):
        comb.link_union(papers, umap(A="G1", B="G1"))


def test_the_key_group_collapse_runs_over_the_union_and_keeps_the_better_report():
    papers = papers_of(("P1", "A", "registered", "full_paper"), ("P2", "B", "backward", "conference_abstract"))
    assoc = pd.concat([frame([assoc_row("P1", "DDT"), assoc_row("P1", "endosulfan", "parkinson"), assoc_row("P2", "DDT"), assoc_row("P2", "malathion", "parkinson")])]).assign(
        row_id=lambda t: [rec.row_id(p, a, g) for p, a, g in zip(t["paper"], t["pesticide_as_named"], t["outcome_group"])],
        active=lambda t: t["pesticide_as_named"].str.lower(), cls="", level="molecule", settled_to="")
    assoc["cls"] = ["organochlorine", "organochlorine", "organochlorine", "organophosphate"]
    linked = comb.link_union(papers, umap(A="G1", B="G1"))
    records, _ = comb.combined_records(assoc, linked)
    by = {(r.active, r.outcome_group): (r.paper, r.source) for r in records.itertuples()}
    assert by[("ddt", "haem_cancer")] == ("P1", "registered") and by[("malathion", "parkinson")] == ("P2", "backward")     # the abstract's DDT is collapsed into the full paper's
    assert len(records) == 3 and set(records["study_id"]) == {linked["study_id"]["P1"]}


def test_the_aliased_exclusion_word_is_carried_as_the_frozen_code_with_the_word_kept():
    out = comb.carry_reason(pd.DataFrame({"paper": ["a", "b", "c"], "reason": ["no_pesticide_exposure", "review", "insufficient_information"]}))
    assert list(out["reason"]) == ["out_of_scope_outcome", "review", "insufficient_information"] and list(out["sub_reason"]) == ["no_pesticide_exposure", "", ""]


def test_combined_files_are_not_either_rounds_files():
    names = {p.name for p in comb.FILES.values()}
    assert names == {"records_combined.csv", "paper_status_combined.csv", "exclusions_combined.csv", "reconcile_counts_combined.csv"}
    assert not names & {"records.csv", "records_backward.csv", "paper_status.csv", "paper_status_backward.csv", "reconcile_counts.csv"}


def test_the_author_check_table_says_what_it_says_for_each_group():
    listed = pd.DataFrame([{"paper": p, "label": p, "first_author": "", "state": "", "period": "", "n": nn, "report_type": "full_paper", "source": s}
                           for p, nn, s in [("a", "10", "registered"), ("b", "12", "registered"), ("c", "", "registered"), ("d", "", "backward"), ("e", "5", "backward"), ("f", "5", "registered")]])
    union = {"a": "G1", "b": "G1", "c": "G2", "d": "G2", "e": "G3", "f": "G3"}
    registered = {"a": "R1", "b": "R2", "c": "R3", "f": "R4"}
    run1 = {"a": "X1", "b": "X1", "c": "X2", "d": "X3", "e": "X4", "f": "X4"}
    t = pm.author_check_table(listed, union, registered, run1).set_index("group")
    assert list(t.columns) == pm.AUTHOR_CHECK_COLUMNS[1:] and set(t["author_decision"]) == {""}
    assert t.loc["G1", ["n_values", "n_differ", "registered_map_kept_apart", "run1_kept_apart"]].tolist() == ["a=10; b=12", "yes", "yes", "no"]
    assert t.loc["G2", ["n_values", "n_differ", "registered_map_kept_apart", "run1_kept_apart", "rounds"]].tolist() == ["c=not stated; d=not stated", "no", "n/a", "yes", "registered 1, backward 1"]
    assert t.loc["G3", "run1_kept_apart"] == "no" and pm.author_check_table(listed, union, registered, None)["run1_kept_apart"].eq("not run").all()
    assert len(pm.author_check_table(listed, {"a": "G1", "b": "G2"}, {}, None)) == 0


# ---- committed files: every figure of DEV-25, recounted --------------------------------------------------------------

def test_the_union_map_and_the_two_runs_are_what_dev_25_says():
    umap_, run1, reg = table("population_map_union.csv"), table("population_union_run1.csv"), table("population_map.csv")
    assert (len(umap_), umap_["population_id"].nunique()) == (151, 139)         # labels, populations (a population can hold several labels)
    status = table("paper_status_combined.csv")
    studies = status[status["status"] == "included"].groupby("study_id")["paper"].agg(list)
    # DEV-29 (author's answers, 20 Dec 2026): the grouper's map is unchanged (139 populations, 11 with more than one paper); over it the author added 3 papers the grouper never saw,
    # split G005 (3 reports) and G009 (2 reports) into one study each (+3) and merged the preprint twin into its journal article (-1): 144 studies, 10 with more than one paper
    assert len(studies) == 144 == umap_["population_id"].nunique() + 3 + 3 - 1 and int((studies.map(len) > 1).sum()) == 10
    assert (len(run1), run1["group"].nunique(), int((run1["group"].value_counts() > 1).sum())) == (155, 143, 9)
    assert (len(reg), reg["population_id"].nunique()) == (124, 119)
    row = dev25()
    for text in ("154 papers, 139 populations, 11 of them holding more than one paper", "(155 papers, including the correction notice of the DEV-24 addendum; 143 populations, 9 holding more than one paper)",
                 "(151 labels, **139 populations, 11 holding more than one paper**)", "(124 labels, 119 populations)", "27, after the correction notice"):
        assert text in row


def test_the_study_partition_of_the_combined_status_is_the_union_grouping_and_the_comparison_tables_are_its_recount():
    status = table("paper_status_combined.csv")
    inc = status[status["status"] == "included"].set_index("paper")
    reg_status = table("paper_status.csv").set_index("paper")
    run1 = dict(zip(*[table("population_union_run1.csv")[c] for c in ("paper", "group")]))
    registered = sorted(p for p in inc.index if inc.at[p, "source"] == "registered")
    assert len(registered) == 127 and set(registered) == set(reg_status.index[reg_status["status"] == "included"])
    union = inc["study_id"].to_dict()
    old = reg_status["study_id"].to_dict()
    vs_reg = pm.pair_changes(old, union, registered, "registered", "union")
    # the committed comparison files are the GROUPER's (DEV-25: 6 and 5 pairs); the final partition is the grouper's with the author's answers over it (DEV-29): the splits of G005 and G009 take
    # 4 of the 6 registered pairs apart again, the preprint merge adds one pair, and run 1 had G009 together
    committed_reg, committed_run1 = table("population_union_vs_registered.csv", OUTPUTS), table("population_union_vs_run1.csv", OUTPUTS)
    assert len(committed_reg) == 6 and set(committed_reg["together_registered"]) == {"no"}
    assert sorted(zip(vs_reg["paper_a"], vs_reg["paper_b"])) == [("doi:10.21203/rs.3.rs-1341633/v1", "pmid:37322018"), ("pmid:12621077", "pmid:16887377"), ("pmid:21461159", "pmid:21584215")]
    assert set(vs_reg["together_union"]) == {"yes"} and set(vs_reg["together_registered"]) == {"no"}
    both = sorted(set(run1) & set(inc.index))
    vs_run1 = pm.pair_changes(run1, union, both, "run1", "union")
    assert len(committed_run1) == 5 and set(committed_run1["together_run1"]) == {"no"} and len(both) == 154
    assert sorted(zip(vs_run1["paper_a"], vs_run1["paper_b"], vs_run1["together_union"])) == [("doi:10.21203/rs.3.rs-1341633/v1", "pmid:37322018", "yes"), ("pmid:21461159", "pmid:21584215", "yes"),
                                                                                              ("pmid:21787695", "pmid:23424210", "no"), ("pmid:2739682", "pmid:2911275", "yes")]
    row = dev25()
    assert "**5 pairs** are together in the second run and apart in the first" in row and "**6 pairs** are together in the union map" in row
    for a, b in zip(committed_run1["paper_a"], committed_run1["paper_b"]):
        assert a in row and b in row
    assert n("r1_registered_pairs_grouped_differently") == len(committed_reg)


def test_the_author_check_lists_every_multi_paper_group_and_leaves_the_decision_empty():
    check = table("population_union_author_check.csv", OUTPUTS)
    status = table("paper_status_combined.csv")
    inc = status[status["status"] == "included"]
    multi = inc.groupby("study_id")["paper"].agg(sorted)
    multi = multi[multi.map(len) > 1]
    # the sheet is the grouper's 11 groups (the author's answers are in population_overrides.csv, DEV-29, not in this file); the final partition has 10 multi-paper studies:
    # G005 and G009 are split, the preprint twin and its journal article are merged
    assert list(check.columns) == pm.AUTHOR_CHECK_COLUMNS and len(check) == 11 and len(multi) == 10
    assert set("; ".join(v) for v in multi) == (set(check["papers"]) - {"pmid:21545194; pmid:23621236; pmid:24289558", "pmid:21787695; pmid:23424210"}) | {"doi:10.21203/rs.3.rs-1341633/v1; pmid:37322018"}
    assert set(check["author_decision"]) == {""}
    assert check["n_differ"].value_counts().to_dict() == {"no": 9, "yes": 2}
    assert set(check.loc[check["n_differ"] == "yes", "papers"]) == {"pmid:21461159; pmid:21584215", "pmid:21545194; pmid:23621236; pmid:24289558"}
    assert check["registered_map_kept_apart"].value_counts().to_dict() == {"no": 5, "yes": 4, "n/a": 2}
    assert int((check["registered_map_kept_apart"] == "yes").sum()) == 4 and int((check["run1_kept_apart"] == "yes").sum()) == 3
    assert set(check["run1_kept_apart"]) <= {"yes", "no", "n/a"} and "(2 groups do, the two above)" in dev25()


def test_the_combined_tables_are_recounted_to_the_counts_file_and_the_entry():
    records, status, exclusions, said = table("records_combined.csv"), table("paper_status_combined.csv"), table("exclusions_combined.csv"), counts()
    assert list(records.columns) == comb.RECORD_COLUMNS and list(status.columns) == comb.STATUS_COLUMNS and list(exclusions.columns) == comb.EXCLUSION_COLUMNS
    assert records["record_id"].is_unique and set(records["source"]) == {"registered", "backward"} and set(status["source"]) == {"registered", "backward"}
    inc = status[status["status"] == "included"]
    assert n("papers") == len(status) == 291 and n("included_papers") == len(inc) == 157 and n("excluded") == int((status["status"] == "excluded").sum()) == 133      # DEV-29: 3 held papers included
    assert n("retracted") == int((status["status"] == "retracted").sum()) == 1
    assert (n("papers_registered"), n("papers_backward")) == (199, 92) == tuple(int((status["source"] == s).sum()) for s in ("registered", "backward"))
    assert (n("included_papers_registered"), n("included_papers_backward")) == (127, 30) == tuple(int((inc["source"] == s).sum()) for s in ("registered", "backward"))
    assert n("studies") == inc["study_id"].nunique() == 144 and records["study_id"].nunique() == 140          # four studies are the zero-row includes (DEV-22, DEV-24, and DEV-29's D016) and have no record
    assert n("records") == len(records) == 301 and n("records_main_layer") == int((records["layer"] == "main").sum()) == 187
    assert n("records_biomarker_layer") == int((records["layer"] == "biomarker").sum()) == 114
    assert (n("records_registered"), n("records_backward")) == (269, 32) == tuple(int((records["source"] == s).sum()) for s in ("registered", "backward"))
    assert n("records_sharing_a_key") == int((records["key_group_size"].astype(int) > 1).sum()) == 58 and n("unresolved_records") == int((records["level"] == "unresolved").sum()) == 0          # DEV-28 (M-3): the three names are placed by DEV-13's rules; DEV-25 below says 3 as it was written
    rounds = inc.groupby("study_id")["source"].agg(lambda s: set(s))
    assert n("studies_registered_only") == int((rounds == {"registered"}).sum()) == 114 and n("studies_backward_only") == int((rounds == {"backward"}).sum()) == 28
    assert n("studies_with_papers_from_both_rounds") == int(rounds.map(len).eq(2).sum()) == 2
    arm = inc[inc["source"] == "backward"]
    joined = arm["study_id"].map(lambda s: "registered" in rounds[s])
    assert n("arm_papers_joining_a_registered_population") == int(joined.sum()) == 2 and n("arm_papers_forming_new_populations") == int((~joined).sum()) == 28
    assert set(records["paper"]) <= set(inc["paper"]) and set(records["study_id"]) <= set(inc["study_id"])
    assert (records.groupby("study_id")["primary_paper"].nunique() == 1).all()
    row = dev25()
    for text in ("combined: 154 included papers, 139 studies, 298 association records (184 main layer, 114 biomarker layer).**", "**298 records** = 269 registered + 29 arm, from 275 + 33",
                 "58 of them sharing a key", "3 unresolved names", "**139 studies**: 112 with registered papers only, 25 with arm papers only, 2 with papers from both rounds",
                 "(2 arm papers join a registered population, 25 arm papers form new ones), 136 of them with at least one record (the other 3 are the zero-row includes of DEV-22 and DEV-24)", "291 papers (199 registered, 92 arm), 154 included, 136 excluded, 1 retracted"):
        assert text in row


def test_the_records_are_the_two_rounds_records_less_what_the_union_collapses():
    comb_records, reg, arm = table("records_combined.csv"), table("records.csv"), table("records_backward.csv")
    got_reg, got_arm = set(comb_records.loc[comb_records["source"] == "registered", "record_id"]), set(comb_records.loc[comb_records["source"] == "backward", "record_id"])
    assert got_reg <= set(reg["record_id"]) and got_arm <= set(arm["record_id"])
    assert (len(reg), len(reg) - len(got_reg), len(arm), len(arm) - len(got_arm)) == (275, 6, 36, 4)        # DEV-29: the arm has 3 more records (D004, D014); of the registered, 2 un-collapse (splits) and 2 collapse (the preprint merge)
    assert n("records_registered") + n("records_backward") == n("records") and "from 275 + 33 (6 registered records and 4 arm records collapse" in dev25()
    # a record that survives is the round's own row but for what the union sets (study, population, key group)
    keep = ["record_id", "paper", "estimate", "ci_low", "ci_high", "direction", "outcome_group", "active", "cls", "layer", "rob_tier"]
    merged = comb_records.loc[comb_records["source"] == "registered", keep].merge(reg[keep], on="record_id", suffixes=("_c", "_r"))
    assert len(merged) == len(got_reg) and all((merged[c + "_c"] == merged[c + "_r"]).all() for c in keep[1:])


def test_one_reason_vocabulary_and_the_registered_round_is_untouched():
    status, exclusions = table("paper_status_combined.csv"), table("exclusions_combined.csv")
    carried = status[status["sub_reason"] != ""]
    assert len(carried) == n("r3_no_pesticide_exposure_carried") == int((exclusions["sub_reason"] != "").sum()) == 4
    assert set(carried["reason"]) == {"out_of_scope_outcome"} and set(carried["sub_reason"]) == {"no_pesticide_exposure"} and "no_pesticide_exposure" not in set(status["reason"])
    assert set(carried["source"]) == {"backward"}
    assert n("insufficient_information_provisional_holds") == int((exclusions["reason"] == "insufficient_information").sum()) == 1          # DEV-29: the 16 holds were answered (0); DEV-33 (21 Dec 2026): D017 is held again, the one provisional hold
    assert set(status["reason"]) - set(rec.EXCLUSION_CODES) == {"include", "retracted", "insufficient_information"}          # DEV-33: the one held paper (D017) carries the non-frozen word of a provisional hold
    assert "`reason` `out_of_scope_outcome`, the word kept in `sub_reason` (4)" in dev25() and "(4 papers)" in dev25()
    reg = table("paper_status.csv")
    assert len(reg) == 199 and int((reg["status"] == "included").sum()) == 127 and reg["study_id"].replace("", pd.NA).nunique() == 119       # DEV-1..24's registered figures
    assert len(table("records.csv")) == 275 and table("records.csv")["study_id"].nunique() == 117


# ---- raw data ----------------------------------------------------------------------------------------------------

@pytest.mark.skipif(not (ROOT / "data_raw" / "extraction" / "adjudication_backward").exists(),
                    reason="data_raw/ is not in this checkout (git-ignored); the registered rows are read from the adjudicators' files")
def test_the_union_machinery_on_the_registered_map_alone_reproduces_the_registered_records():
    registered, _ = comb.round_inputs(ROOT)
    papers = registered.included_papers.assign(source="registered")
    linked = comb.link_union(papers, table("population_map.csv"))
    records, shared = comb.combined_records(registered.assoc_rows, linked)
    committed = table("records.csv")
    assert len(records) == len(committed) == 275
    assert records.drop(columns="source").astype(str).reset_index(drop=True).equals(committed.reset_index(drop=True))
