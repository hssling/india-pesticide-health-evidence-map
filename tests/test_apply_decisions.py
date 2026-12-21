"""Task 32 (DEV-29): the author's scored decisions, applied (src/pem/authorapply.py, src/pem/popoverride.py, src/14_apply_decisions.py and the three readers of their rows).

THREE LAYERS, as in tests/test_reconcile_backward.py: unit tests on synthetic rows and a synthetic arm root (run everywhere, in `tmp_path`); committed-file tests (run on a clean checkout); and the
raw-data test that reruns the whole step on a COPY of the repository and checks that a second run changes nothing (skipped, with the reason, where data_raw/ is absent). No test writes under the
repository root.
"""
import importlib
import shutil
from pathlib import Path

import pandas as pd
import pytest

from pem import armhold, authorapply, decisions as dec, eligibilityoverride, indiabasis, popoverride
from pem.evidence import EXTRACT_COLUMNS
from test_reconcile_backward import held_row, make_arm_root, read
from test_reconcile_runner import assoc_row, paper_row, write_csv

arm = importlib.import_module("19_reconcile_backward")
rec = importlib.import_module("09_reconcile")
comb = importlib.import_module("20_combine")
apply_step = importlib.import_module("14_apply_decisions")

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data_raw" / "extraction"
needs_raw = pytest.mark.skipif(not (RAW / "adjudication_backward").is_dir(), reason="needs the returned adjudication files under data_raw/ (git-ignored): skipped on a clean checkout")
TERMS = indiabasis.load_terms(ROOT)
CODES = rec.EXCLUSION_CODES + ("no_pesticide_exposure",)


def decision_rows(*rows):
    base = {"decision_id": "D001", "record": "pmid:1", "kind": "hold_backward", "answer": "exclude_not_india", "note": "", "status": "answered"}
    return pd.DataFrame([{**base, **r} for r in rows], columns=authorapply.COLUMNS)


def put_decisions(root, *rows):
    path = Path(root) / authorapply.DECISIONS_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    decision_rows(*rows).to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


# ---- reading the scored decisions: nothing is defaulted ---------------------------------------------------------------------

def test_an_unanswered_decision_is_an_error_and_is_never_defaulted(tmp_path):
    for kind in ("eligibility_registered", "population_group", "kept_apart", "design_groups", "comparison_flag", "direction", "unresolved_name"):      # every kind but a hold
        put_decisions(tmp_path, {"kind": kind, "status": "missing", "answer": ""})
        with pytest.raises(ValueError, match="D001: status 'missing' is not answered or not_applicable"):
            authorapply.read_decisions(tmp_path)


def test_a_blank_answer_to_a_hold_leaves_the_paper_held_and_is_not_an_error(tmp_path):
    """Task 37 (DEV-33): the sheet says a blank leaves a hold held, provisionally excluded as insufficient_information. Nothing else may be blank."""
    put_decisions(tmp_path, {"status": "missing", "answer": ""}, {"decision_id": "D002", "record": "pmid:2", "answer": "exclude_not_india"})
    d = authorapply.read_decisions(tmp_path)
    assert authorapply.hold_held(d) == {"pmid:1": "D001"}
    assert authorapply.hold_exclusions(d) == {"pmid:2": "not_india"} and authorapply.hold_includes(d) == {}      # the held paper is neither excluded nor included
    put_decisions(tmp_path, {"status": "missing", "answer": "include", "note": "x"})                            # a blank hold carries no answer
    with pytest.raises(ValueError, match="D001: status 'missing' is not answered or not_applicable"):
        authorapply.read_decisions(tmp_path)
    put_decisions(tmp_path, {"status": "answered", "answer": ""})                                               # "answered" with no answer stays an error
    with pytest.raises(ValueError, match="D001: answered but no answer"):
        authorapply.read_decisions(tmp_path)


def test_an_answer_outside_the_kinds_list_or_one_this_step_cannot_apply_is_refused(tmp_path):
    put_decisions(tmp_path, {"answer": "exclude_nonsense"})
    with pytest.raises(ValueError, match="D001 .hold_backward.: 'exclude_nonsense' is not an answer this step applies"):
        authorapply.read_decisions(tmp_path)
    put_decisions(tmp_path, {"kind": "eligibility_registered", "answer": "include"})          # an include on a registered provisional row needs its own recorded step
    with pytest.raises(ValueError, match="needs its own recorded step"):
        authorapply.read_decisions(tmp_path)
    put_decisions(tmp_path, {"kind": "design_groups", "answer": "veto"})
    with pytest.raises(ValueError, match="veto"):
        authorapply.read_decisions(tmp_path)


def test_an_include_hold_needs_the_authors_note_and_not_applicable_is_only_for_a_direction_question(tmp_path):
    put_decisions(tmp_path, {"answer": "include", "note": " "})
    with pytest.raises(ValueError, match="needs the author's note"):
        authorapply.read_decisions(tmp_path)
    put_decisions(tmp_path, {"status": "not_applicable", "answer": ""})
    with pytest.raises(ValueError, match="only a direction question can be not_applicable"):
        authorapply.read_decisions(tmp_path)
    put_decisions(tmp_path, {"kind": "direction", "record": "pmid:2 | x | y", "status": "not_applicable", "answer": ""}, {"decision_id": "D002", "answer": "include", "note": "Delhi, India"})
    assert len(authorapply.read_decisions(tmp_path)) == 2


# ---- an exclusion carries a frozen code; an include is read again by the rule -----------------------------------------------

def test_an_exclusion_reason_is_a_frozen_code_with_a_plan_basis_and_the_rules_own_reading_of_the_outcome():
    row = authorapply.exclusion_row("pmid:1", "not_india", "chromosome aberrations in lymphocytes")
    assert list(row) == eligibilityoverride.TABLE_COLUMNS and row["decision"] == "exclude" and row["reason"] == "not_india" and row["rule_group"] == "biomarker"
    assert eligibilityoverride.table_problems(pd.DataFrame([row]), CODES) == []
    with pytest.raises(ValueError, match="no plan basis"):
        authorapply.exclusion_row("pmid:1", "insufficient_information", "cancer")               # the arm's non-frozen word is never a final reason
    with pytest.raises(ValueError, match="gives no group"):
        authorapply.exclusion_row("pmid:1", "not_india", "self-reported morbidity symptoms (not specified)")
    put = decision_rows({"answer": "exclude_made_up"})
    with pytest.raises(ValueError, match="does not freeze"):
        authorapply.hold_exclusions(put)
    assert set(dec.HOLD_REASONS) >= {"not_india", "no_comparison"}


def test_the_authors_basis_names_the_india_term_of_the_note_and_is_a_valid_table_row():
    row = authorapply.basis_row("pmid:1", "Methods, p. 2. The 93 women lived in or around New Delhi, India.", TERMS)
    assert row["basis"] == "author" and row["india"] == "yes" and "India" in row["evidence"].split(";")
    assert indiabasis.table_problems(pd.DataFrame([row]), TERMS) == []
    assert "author" not in indiabasis.BASES                                                   # the registered and arm readers' vocabulary is unchanged
    with pytest.raises(ValueError, match="names no India term"):
        authorapply.basis_row("pmid:1", "the women lived near a hospital", TERMS)
    assert any("not one of" in p for p in indiabasis.table_problems(pd.DataFrame([{**row, "basis": "guess"}]), TERMS))


def test_an_include_hold_is_returned_to_the_rule_read_and_a_paper_with_no_basis_is_still_refused():
    rows = pd.DataFrame([paper_row("pmid:1", india=""), assoc_row("pmid:1")], columns=EXTRACT_COLUMNS).astype(str)
    problems = []
    rec.paper_decisions(rows, set(), problems, None)
    assert any("the eligibility rule cannot run" in p for p in problems)                       # before the answer: the hold's own reason
    basis = indiabasis.as_lookup(pd.DataFrame([authorapply.basis_row("pmid:1", "lived in Kerala, India", TERMS)]))
    problems = []
    out = rec.paper_decisions(rows, set(), problems, basis)
    assert problems == [] and out.loc[0, "status"] == "included" and out.loc[0, "decided_by"] == "rule"     # after: the rule decides, the paper is not simply admitted


# ---- the population answers: split makes N studies, merge makes one ---------------------------------------------------------

def population_papers(*labels):
    return pd.DataFrame({"paper": [f"pmid:{i}" for i, _ in enumerate(labels, 1)], "population": list(labels), "report_type": "full_paper", "fulltext_status": "full", "year": "2010"})


def studies(papers, label_map, table):
    linked = comb.link_union(papers.assign(source="registered"), popoverride.apply(label_map, papers[["paper", "population"]], table))
    return linked["study_id"].nunique()


def map_of(*pairs):
    return pd.DataFrame([{"label": a, "population_id": b, "reason": ""} for a, b in pairs], columns=popoverride.MAP_COLUMNS)


def test_a_split_makes_one_study_per_report_and_a_merge_makes_one_study():
    papers = population_papers("A one", "A two", "A three", "B one", "B two")
    label_map = map_of(("A one", "G1"), ("A two", "G1"), ("A three", "G1"), ("B one", "S1"), ("B two", "S2"))
    none = pd.DataFrame(columns=popoverride.COLUMNS)
    assert studies(papers, label_map, none) == 3                                              # the grouper: G1, S1, S2
    split = pd.DataFrame([["D1", "split", f"pmid:{i}", f"G1{c}"] for i, c in zip((1, 2, 3), "abc")], columns=popoverride.COLUMNS)
    assert studies(papers, label_map, split) == 5                                             # three reports of one group are three studies
    merge = pd.DataFrame([["D2", "merge", "pmid:4", "S1"], ["D2", "merge", "pmid:5", "S1"]], columns=popoverride.COLUMNS)
    assert studies(papers, label_map, merge) == 2                                             # two populations are one
    assert studies(papers, label_map, pd.concat([split, merge], ignore_index=True)) == 4


def test_a_population_answer_that_does_not_fit_the_map_is_refused_loudly():
    papers = population_papers("A one", "A two", "A three", "B one", "B two")
    label_map = map_of(("A one", "G1"), ("A two", "G1"), ("A three", "G1"), ("B one", "S1"), ("B two", "S2"))

    def fails(rows, match):
        with pytest.raises(ValueError, match=match):
            popoverride.apply(label_map, papers[["paper", "population"]], pd.DataFrame(rows, columns=popoverride.COLUMNS))
    fails([["D1", "split", "pmid:1", "G1a"], ["D1", "split", "pmid:2", "G1b"]], "must name every report")                       # a split that leaves a report out
    fails([["D1", "split", "pmid:1", "G1a"], ["D1", "split", "pmid:2", "G1a"], ["D1", "split", "pmid:3", "G1c"]], "an id of its own")
    fails([["D1", "split", "pmid:1", "S1"], ["D1", "split", "pmid:2", "G1b"], ["D1", "split", "pmid:3", "G1c"]], "an id of its own")      # an id some population already has
    fails([["D2", "merge", "pmid:1", "G1"], ["D2", "merge", "pmid:2", "G1"]], "joins two or more populations")                   # already one
    fails([["D2", "merge", "pmid:4", "S9"], ["D2", "merge", "pmid:5", "S9"]], "the id one of them has now")
    fails([["D3", "add", "pmid:4", "A001"]], "never saw")                                                                       # an add for a label the map holds
    fails([["D4", "split", "pmid:9", "X"]], "not included papers")
    fails([["D4", "teleport", "pmid:1", "X"]], "action")
    same = population_papers("A one", "A one")                                                                                  # two reports with one label cannot be separated by a label-keyed map
    with pytest.raises(ValueError, match="one label cannot go to different populations"):
        popoverride.apply(map_of(("A one", "G1")), same[["paper", "population"]],
                          pd.DataFrame([["D1", "split", "pmid:1", "G1a"], ["D1", "split", "pmid:2", "G1b"]], columns=popoverride.COLUMNS))


def test_a_paper_the_grouper_never_saw_is_added_as_a_population_of_its_own_and_the_map_is_not_edited():
    papers = population_papers("A one", "New paper")
    label_map = map_of(("A one", "S1"))
    before = label_map.copy()
    out = popoverride.apply(label_map, papers[["paper", "population"]], pd.DataFrame([["D5", "add", "pmid:2", "A001"]], columns=popoverride.COLUMNS))
    assert dict(zip(out["label"], out["population_id"])) == {"A one": "S1", "New paper": "A001"} and label_map.equals(before)
    assert studies(papers, label_map, pd.DataFrame([["D5", "add", "pmid:2", "A001"]], columns=popoverride.COLUMNS)) == 2


# ---- the arm: a synthetic root --------------------------------------------------------------------------------------------

def arm_with_decisions(tmp_path):
    """make_arm_root plus the scored decisions file the three holds' answers need: pmid:3 (held, blank) answered exclude_not_india, pmid:4 (held, include) answered include."""
    root = make_arm_root(tmp_path)
    put_decisions(root, {"decision_id": "D002", "record": "pmid:3", "answer": "exclude_not_india"},
                  {"decision_id": "D003", "record": "pmid:4", "answer": "include", "note": "The workers lived in Kerala, India."})
    return root


def held_without(root, *papers):
    held = read(root, "data/extraction/provisional_backward.csv")
    write_csv(root / "data" / "extraction" / "provisional_backward.csv", held[~held["paper"].isin(papers)].to_dict("records"), armhold.TABLE_COLUMNS)


def add_rows(root, rows):
    path = root / "data_raw" / "extraction" / "adjudication_backward" / "returned" / "adj_t_rows.csv"
    frame = pd.concat([pd.read_csv(path, dtype=str, keep_default_na=False), pd.DataFrame(rows, columns=EXTRACT_COLUMNS).astype(str)], ignore_index=True)
    frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


def test_an_exclude_answer_to_a_hold_is_a_final_exclusion_under_the_authors_frozen_code(tmp_path):
    root = arm_with_decisions(tmp_path)
    held_without(root, "pmid:3")
    ex = root / "data" / "extraction"
    row = authorapply.exclusion_row("pmid:3", "not_india", "Parkinson disease")
    write_csv(ex / "eligibility_overrides_backward.csv", [row], eligibilityoverride.TABLE_COLUMNS)
    counts = arm.build(root)["backward"]
    status = read(root, "data/extraction/paper_status_backward.csv").set_index("paper")
    assert status.at["pmid:3", "status"] == "excluded" and status.at["pmid:3", "reason"] == "not_india" and status.at["pmid:3", "decided_by"] == authorapply.DECIDED_BY
    assert "PROVISIONAL" in status.at["pmid:4", "decided_by"]                                   # the other hold is still the hold
    assert counts["provisional_holds"] == 1 and counts["author_exclusions"] == 1 and counts["coded_blank_excluded_by_author"] == 1 and counts["coded_blank_excluded_by_rule"] == 0
    assert "insufficient_information" not in set(read(root, "data/extraction/exclusions_backward.csv").query("paper == 'pmid:3'")["reason"])
    # the same file with no decision to back it is a stale conflict row, not an exclusion the table may make on its own
    (root / authorapply.DECISIONS_PATH).unlink()
    with pytest.raises(ValueError, match="pmid:3"):
        arm.build(root)


def test_an_override_row_that_disagrees_with_the_decision_or_names_a_paper_the_readers_excluded_is_refused(tmp_path):
    root = arm_with_decisions(tmp_path)
    held_without(root, "pmid:3")
    ex = root / "data" / "extraction"
    write_csv(ex / "eligibility_overrides_backward.csv", [authorapply.exclusion_row("pmid:3", "no_comparison", "Parkinson disease")], eligibilityoverride.TABLE_COLUMNS)
    with pytest.raises(ValueError, match="the override row says 'no_comparison', the author's decision 'not_india'"):
        arm.build(root)


def test_an_include_answer_returns_the_paper_to_the_rule_which_keeps_it_with_its_records(tmp_path):
    root = arm_with_decisions(tmp_path)
    held_without(root, "pmid:4")
    add_rows(root, [assoc_row("pmid:4", "DDT", "haem_cancer")])
    ex = root / "data" / "extraction"
    table = read(root, "data/extraction/india_basis_backward.csv").to_dict("records") + [authorapply.basis_row("pmid:4", "The workers lived in Kerala, India.", TERMS)]
    write_csv(ex / "india_basis_backward.csv", table, indiabasis.TABLE_COLUMNS)
    counts = arm.build(root)["backward"]
    status = read(root, "data/extraction/paper_status_backward.csv").set_index("paper")
    assert status.at["pmid:4", "status"] == "included" and status.at["pmid:4", "decided_by"] == "rule" and status.at["pmid:4", "india_basis"] == "author"
    assert "pmid:4" in set(read(root, "data/extraction/records_backward.csv")["paper"]) and counts["india_basis_author"] == 1 and counts["provisional_holds"] == 1


def test_an_include_the_rule_cannot_decide_stands_in_for_the_adjudicators_missing_decision_and_the_paper_is_a_zero_row_include(tmp_path):
    root = arm_with_decisions(tmp_path)
    put_decisions(root, {"decision_id": "D002", "record": "pmid:3", "answer": "include", "note": "The workers lived in Kerala, India."})
    held_without(root, "pmid:3")
    path = root / "data_raw" / "extraction" / "adjudication_backward" / "returned" / "adj_t_rows.csv"
    rows = pd.read_csv(path, dtype=str, keep_default_na=False)
    rows.loc[(rows["paper"] == "pmid:3") & (rows["row_type"] == "paper"), "outcome"] = "self-reported morbidity symptoms (not specified)"      # the rule routes it
    rows.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    ex = root / "data" / "extraction"
    basis = read(root, "data/extraction/india_basis_backward.csv").to_dict("records") + [authorapply.basis_row("pmid:3", "The workers lived in Kerala, India.", TERMS)]
    write_csv(ex / "india_basis_backward.csv", basis, indiabasis.TABLE_COLUMNS)
    with pytest.raises(ValueError, match="adjudicator's eligibility '' and reason ''"):        # with the basis alone the rule routes the paper and nobody has decided it
        arm.build(root)
    write_csv(ex / "author_includes_backward.csv", [{"paper": "pmid:3", "decision_id": "D002", "ground": "outcome_unclassified", "checked_on": "2026-12-20"}], authorapply.INCLUDES_COLUMNS)
    counts = arm.build(root)["backward"]
    status = read(root, "data/extraction/paper_status_backward.csv").set_index("paper")
    assert status.at["pmid:3", "status"] == "included" and status.at["pmid:3", "decided_by"] == authorapply.DECIDED_BY
    assert "pmid:3" not in set(read(root, "data/extraction/records_backward.csv")["paper"]) and counts["zero_row_included_papers"] == 2
    assert counts["coded_blank_included_by_author"] == 1 and counts["coded_blank_included_by_rule"] == 0
    # an include row for another decision, or for a paper the readers did not leave blank, is refused
    write_csv(ex / "author_includes_backward.csv", [{"paper": "pmid:3", "decision_id": "D009", "ground": "x", "checked_on": "2026-12-20"}], authorapply.INCLUDES_COLUMNS)
    with pytest.raises(ValueError, match="is not the author's include for it"):
        arm.build(root)


def test_the_hold_table_still_resolves_to_a_hold_when_there_are_no_decisions(tmp_path):
    root = make_arm_root(tmp_path)                                 # no decisions file: nothing of this task is read
    counts = arm.build(root)["backward"]
    assert counts["provisional_holds"] == 2 and counts["author_exclusions"] == 0 and counts["author_includes"] == 0


# ---- direction answers move direction_rule with them ---------------------------------------------------------------------

def test_a_direction_answer_is_a_correction_row_and_direction_rule_follows_it():
    rows = pd.DataFrame([paper_row("P1"), assoc_row("P1", "atrazine", "other_solid_cancer", direction="not_reported", direction_rule="not_applicable", estimate="", ci_low="", ci_high="",
                                                    effect_measure="none")], columns=EXTRACT_COLUMNS).astype(str)
    record = "P1 | atrazine | other_solid_cancer"
    row = authorapply.correction_row(record, "not_reported", "inverse", "inverse", "D038")
    assert list(row) == ["record_id", "field", "primary", "verifier", "decision", "reason"] and "D038" in row["reason"] and len(row["reason"].split()) < 15 + 8
    got = rec.build_tables(rows, corrections=pd.DataFrame([row]), population_map=pd.DataFrame({"label": ["Pop P1"], "population_id": ["S1"], "reason": [""]}))
    assoc = got.assoc_rows.iloc[0]
    assert assoc["direction"] == "inverse" and assoc["direction_rule"] == "authors" and rec.direction_rule_problem(assoc.to_dict()) is None
    stale = pd.DataFrame([{**row, "primary": "positive"}])
    with pytest.raises(ValueError, match="is stale"):
        rec.build_tables(rows, corrections=stale, population_map=pd.DataFrame({"label": ["Pop P1"], "population_id": ["S1"], "reason": [""]}))


# ---- the committed files ---------------------------------------------------------------------------------------------------

def test_the_committed_decisions_are_41_rows_39_answered_and_every_answer_is_applied():
    """DEV-33 (21 Dec 2026): D017 is blank (the author's re-check), so it is a held decision, not an exclusion: 39 answered, 1 held (blank), 1 not applicable."""
    d = authorapply.read_decisions(ROOT)
    assert len(d) == 41 and d["status"].value_counts().to_dict() == {"answered": 39, "missing": 1, "not_applicable": 1}
    assert authorapply.hold_held(d) == {"pmid:40271925": "D017"}
    excl, inc = authorapply.hold_exclusions(d), authorapply.hold_includes(d)
    assert len(excl) == 12 and set(excl.values()) == {"not_india"} and "pmid:40271925" not in excl and sorted(inc) == ["doi:10.4172/2157-7609.1000156", "pmid:33103993",
                                                                                                            "title:epidemiologicalstudiesofpesticideexposedindividualsandtheirc:2007"]
    held = read(ROOT, "data/extraction/provisional_backward.csv")
    assert set(held["paper"]).isdisjoint(set(excl) | set(inc))                                        # every hold the author answered is resolved
    assert list(held["paper"]) == ["pmid:40271925"]                                                    # the one hold left blank keeps its row (DEV-33): provisionally excluded
    assert held.iloc[0]["state"] == "eligibility_blank_rule_cannot_decide" and held.iloc[0]["decision"] == "exclude" and held.iloc[0]["reason"] == "insufficient_information"
    over = read(ROOT, "data/extraction/eligibility_overrides_backward.csv").set_index("paper")
    assert "pmid:40271925" not in over.index                                                           # D017 has no final override row
    assert {p: over.at[p, "reason"] for p in excl} == excl and eligibilityoverride.table_problems(over.reset_index(), CODES) == []
    basis = read(ROOT, "data/extraction/india_basis_backward.csv").set_index("paper")
    assert set(inc) <= set(basis.index) and (basis.loc[sorted(inc), "india"] == "yes").all()
    final = read(ROOT, "data/extraction/eligibility_overrides.csv")
    assert "pmid:20565773" in set(final["paper"]) and "pmid:20565773" not in set(read(ROOT, "data/extraction/eligibility_overrides_provisional.csv")["paper"])
    corrections = read(ROOT, "data/verification/corrections.csv")
    answers = authorapply.direction_answers(d)
    assert len(answers) == 5 and all(corrections[corrections["record_id"] == r].iloc[0]["decision"] == a for r, (_, a) in answers.items())
    table = popoverride.read_table(ROOT)
    assert dict(table.groupby("action")["paper"].count()) == {"add": 3, "merge": 2, "split": 5} and set(table["decision_id"]) >= {"D022", "D026", "D029"}


def test_the_held_paper_is_published_as_a_provisional_insufficient_information_exclusion_and_counted_as_a_hold():
    status = read(ROOT, "data/extraction/paper_status_backward.csv").set_index("paper")
    assert status.at["pmid:40271925", "status"] == "excluded" and status.at["pmid:40271925", "reason"] == "insufficient_information"
    assert "PROVISIONAL" in status.at["pmid:40271925", "decided_by"]
    counts = read(ROOT, "data/extraction/reconcile_counts_combined.csv").set_index("measure")["value"]
    assert counts["insufficient_information_provisional_holds"] == "1"
    arm_counts = read(ROOT, "data/extraction/reconcile_counts_backward.csv")
    got = {r["measure"]: r["value"] for r in arm_counts.to_dict("records") if r["source"] == "backward"}
    assert got["provisional_holds"] == "1" and got["author_exclusions"] == "12" and got["included_papers"] == "30" and got["excluded"] == "61"


def test_the_committed_combined_tables_carry_the_authors_population_answers():
    status = read(ROOT, "data/extraction/paper_status_combined.csv").set_index("paper")
    study = status["study_id"]
    for group in (("pmid:21545194", "pmid:23621236", "pmid:24289558"), ("pmid:21787695", "pmid:23424210")):          # G005 and G009 split: no two reports share a study
        assert len({study[p] for p in group}) == len(group)
    assert study["doi:10.21203/rs.3.rs-1341633/v1"] == study["pmid:37322018"] != ""                                    # the preprint and its journal article are one study
    for p in ("doi:10.4172/2157-7609.1000156", "pmid:33103993", "title:epidemiologicalstudiesofpesticideexposedindividualsandtheirc:2007"):
        assert status.at[p, "status"] == "included" and status.at[p, "study_id"] != ""
    kept = ["pmid:20565773"]
    assert (status.loc[kept, "status"] == "excluded").all()


# ---- the whole step, twice, on a copy of the repository ---------------------------------------------------------------------

def copy_of_repository(tmp_path) -> Path:
    root = tmp_path / "repo"
    for rel in ("data", "outputs", "docs"):
        shutil.copytree(ROOT / rel, root / rel, ignore=shutil.ignore_patterns("figures"))
    for name in ("adjudication", "adjudication_backward", "adjudication_backward_topup", "reread", "reread_02"):
        shutil.copytree(RAW / name, root / "data_raw" / "extraction" / name)
    return root


@needs_raw
def test_a_second_run_of_the_step_changes_nothing_and_its_rows_are_what_the_committed_files_hold(tmp_path):
    root = copy_of_repository(tmp_path)
    before = {p.relative_to(root).as_posix(): p.read_bytes() for p in (root / "data").rglob("*") if p.is_file()}
    assert apply_step.build(root) == []                                                         # the live tree already holds every row
    after = {p.relative_to(root).as_posix(): p.read_bytes() for p in (root / "data").rglob("*") if p.is_file()}
    assert after == before
    # take one of the exclusion rows away and the step puts it back, byte for byte, and changes nothing else
    path = root / "data" / "extraction" / "eligibility_overrides_backward.csv"
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    gone = table.iloc[-1]["paper"]
    assert gone in authorapply.hold_exclusions(authorapply.read_decisions(root))
    table.iloc[:-1].to_csv(path, index=False, lineterminator="\n")
    changed = apply_step.build(root)
    assert [apply_step.FILES[k].as_posix() for k in changed] == ["data/extraction/eligibility_overrides_backward.csv"]
    assert path.read_bytes() == before["data/extraction/eligibility_overrides_backward.csv"]
    assert apply_step.build(root) == []
