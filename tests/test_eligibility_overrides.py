"""Task 22 (DEV-19): papers the registered protocol excludes and the deposited eligibility rule keeps, settled by a committed table at read time
(src/pem/eligibilityoverride.py, data/extraction/eligibility_overrides.csv), and the input path of src/09_reconcile.py (the returned adjudication, the re-read
and the agreed papers, read through `pem.rereadmerge`).

THREE LAYERS, because `data_raw/` is git-ignored and a test that skips on a clean checkout protects nothing:
  1. UNIT tests on synthetic rows and synthetic roots (they run everywhere): the one state an override applies in, the states it is refused in, what it may not
     change, the strictness of the table, the input path, the two routes, the counts file and the `india_basis` column of paper_status.csv.
  2. COMMITTED-FILE tests (a clean checkout runs them): the table against the plan's own lines, against outputs/included_set.csv and against DEVIATIONS.md.
  3. RAW-DATA tests (they SKIP on a clean checkout, with the reason): the real adjudicated rows, the problems `paper_decisions` reports on them, and the included set
     reconcile reads against outputs/included_set.csv.
No test writes under the repository root: every build runs in a `tmp_path` root.
"""
import importlib
import re
from pathlib import Path

import pandas as pd
import pytest

from pem import eligibilityoverride as eo
from pem import indiabasis, rereadmerge
from pem.evidence import EXTRACT_COLUMNS
from test_reconcile_runner import assoc_row, build_failure, dispute, frame, make_root, paper_row, write_csv

rec = importlib.import_module("09_reconcile")
build15 = importlib.import_module("15_reread_merge")

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")
PLAN = (ROOT / "docs" / "ANALYSIS_PLAN.md").read_text(encoding="utf-8").splitlines()
TABLE_FILE = ROOT / "data" / "extraction" / "eligibility_overrides.csv"
INCLUDED_FILE = ROOT / "outputs" / "included_set.csv"
RAW = ROOT / "data_raw" / "extraction" / "adjudication" / "returned"
needs_raw = pytest.mark.skipif(not RAW.is_dir(), reason="needs the returned adjudication files under data_raw/ (git-ignored): skipped on a clean checkout, "
                                                       "where the committed-file tests above hold the same figures")

SIX = ["pmid:22016051", "pmid:34155869", "pmid:34748567", "pmid:39367924", "pmid:39882387", "pmid:41252497"]
# what `paper_decisions` still reports on the real rows with the six-row table alone, after the targeted round settled pmid:38449835, 23543683 and 29450776 (DEV-21): the two
# judgement calls (the provisional table, DEV-22) and the two zero-row includes (zero_row_includes.csv, DEV-22)
UNRESOLVED_ON_REAL_DATA = {"pmid:33090952", "pmid:35050157", "pmid:25647813", "pmid:20565773"}
OUTCOME = "serum enzyme activity in cancer patients"      # the rule reads `cancer`: other_solid_cancer, a main-layer outcome the paper does not study


def entry(paper="P1", **values):
    row = {"paper": paper, "decision": "exclude", "reason": "out_of_scope_outcome", "protocol_basis": "docs/ANALYSIS_PLAN.md L73-74",
           "rule_group": "other_solid_cancer", "rule_matched_phrase": "cancer", "checked_on": "2026-12-19"}
    return {**row, **values}


def lookup(*entries):
    return eo.as_lookup(pd.DataFrame(list(entries), columns=eo.TABLE_COLUMNS))


def conflict(paper="P1", **values):
    """A paper the readers excluded and the rule keeps."""
    return paper_row(paper, outcome=OUTCOME, eligibility="exclude", reason="out_of_scope_outcome", **values)


def decide(rows, overrides=None, adjudicated=()):
    problems = []
    decisions = rec.paper_decisions(frame(rows), set(adjudicated), problems, None, overrides)
    return decisions.set_index("paper"), problems


# ---- layer 1: the one state an override applies in -------------------------------------------------------------------

def test_without_a_table_row_the_conflict_is_refused_and_with_one_the_paper_is_excluded_and_traceable():
    rows = [conflict()]
    _, problems = decide(rows)
    assert len(problems) == 1 and "the readers coded it exclude ('out_of_scope_outcome') but the rule keeps it" in problems[0]
    decisions, problems = decide(rows, lookup(entry()))
    assert problems == []
    assert decisions.loc["P1"].to_dict() == {"status": "excluded", "reason": "out_of_scope_outcome", "decided_by": eo.DECIDED_BY, "matched_phrase": "cancer"}
    assert eo.DECIDED_BY == "eligibility override (DEV-19)"


def test_removing_the_row_of_one_paper_brings_that_paper_back_as_an_undecided_problem_and_no_other():
    rows = [conflict("P1"), conflict("P2")]
    _, problems = decide(rows, lookup(entry("P1"), entry("P2")))
    assert problems == []
    decisions, problems = decide(rows, lookup(entry("P2")))
    assert len(problems) == 1 and problems[0].startswith("P1: the readers coded it exclude")
    assert list(decisions.index) == ["P2"]


def test_an_override_never_turns_a_paper_the_readers_included_into_an_exclusion():
    rows = [paper_row("P1", outcome=OUTCOME), assoc_row("P1", group="other_solid_cancer", outcome_text="cancer")]          # coded include; the rule keeps it too
    decisions, problems = decide(rows, lookup(entry()))
    assert decisions.at["P1", "status"] == "included" and decisions.at["P1", "decided_by"] == "rule"
    assert len(problems) == 1 and "P1: eligibility_overrides.csv has a row but the paper is not in the conflict it settles" in problems[0]
    assert "the readers coded 'include'" in problems[0]


def test_a_row_for_a_paper_in_any_other_state_is_refused_as_stale_and_a_paper_outside_the_table_is_never_touched():
    ruled_out = paper_row("P3", india="no", eligibility="exclude", reason="not_india")                  # the rule excludes it: no conflict
    routed = paper_row("P2", outcome="serum markers", eligibility="exclude", reason="out_of_scope_outcome")    # the rule cannot place the outcome: routed, adjudicated
    rows = [routed, ruled_out, conflict("P1")]
    decisions, problems = decide(rows, lookup(entry("P2"), entry("P3"), entry("P9")), adjudicated={"P2"})
    assert len(problems) == 4                                                                           # P1 is a conflict with no row; P2, P3 and P9 have rows and no conflict
    assert any(p.startswith("P1: the readers coded it exclude") for p in problems)
    stale = {p.split(":")[0]: p for p in problems if "eligibility_overrides.csv has a row" in p}
    assert set(stale) == {"P2", "P3", "P9"} and "is not in the study" in stale["P9"] and "is not in the conflict it settles" in stale["P3"]
    assert decisions.at["P3", "decided_by"] == "rule" and decisions.at["P2", "decided_by"] == "adjudicator"     # their own deciders stand
    assert "P1" not in decisions.index


def test_the_table_does_not_re_code_a_reader_who_used_a_frozen_code_but_carries_one_who_did_not():
    _, problems = decide([conflict()], lookup(entry(reason="no_comparison")))
    assert len(problems) == 1 and "the table does not re-code a reader" in problems[0]
    carried = paper_row("P1", outcome=OUTCOME, eligibility="exclude", reason="no_pesticide_exposure")      # not a frozen code (DEV-4, DEV-14)
    decisions, problems = decide([carried], lookup(entry()))
    assert problems == [] and decisions.at["P1", "reason"] == "out_of_scope_outcome"


@pytest.mark.parametrize("change", [{"rule_group": "parkinson"}, {"rule_group": "biomarker"}, {"rule_matched_phrase": "tumour"}, {"rule_matched_phrase": "Cancer"},
                                    {"rule_matched_phrase": "cancer; child"}])
def test_a_row_must_say_what_the_rule_did_with_the_paper_it_is_applied_to(change):
    decisions, problems = decide([conflict()], lookup(entry(**change)))
    assert len(problems) == 1 and "cannot be applied" in problems[0] and "the rule gives 'other_solid_cancer' by 'cancer'" in problems[0]
    assert "P1" not in decisions.index


@pytest.mark.parametrize("outcome,group,phrase", [
    ("serum enzyme activity in cancer patients", "other_solid_cancer", "cancer"),
    ("breast cancer", "breast_cancer", "cancer"),
    ("leukaemia in children", "childhood_cancer", "leukaemia; child"),
    ("lymphoma", "haem_cancer", "lymphoma; lymphoma"),
    ("Parkinson's disease susceptibility", "parkinson", "Parkinson"),
    ("acute neurological symptoms", "adult_function", "neurological symptom"),
    ("Planned: child cognitive development", "neurodevelopment", "child; cognit"),
    ("autism spectrum disorder", "neurodevelopment", "autis"),
    ("peripheral neuropathy", "neuropathy", "neuropath"),
    ("allele frequencies; no DNA damage measured", "biomarker", "DNA damage"),
    ("plasma cholinesterase", "biomarker", "cholinesterase"),
    ("semen quality", None, ""),
    ("", None, "")])
def test_the_trace_finds_the_group_and_the_words_the_rule_used(outcome, group, phrase):
    assert eo.trace_phrase(outcome) == (group, phrase)


def test_a_trace_that_disagrees_with_the_deposited_function_is_an_error_not_a_guess(monkeypatch):
    monkeypatch.setattr(eo, "outcome_group", lambda text: "dementia_cognitive")      # the deposited function would say a group no regular expression here can explain
    with pytest.raises(ValueError, match="could not be traced"):
        eo.trace("a sentence that no word of the rule matches")


# ---- layer 1: the strictness of the table ----------------------------------------------------------------------------

def table_of(*rows):
    return pd.DataFrame(list(rows), columns=eo.TABLE_COLUMNS)


@pytest.mark.parametrize("change,message", [
    ({"decision": "include"}, "decision 'include' is not 'exclude'"),
    ({"reason": "no_pesticide_exposure"}, "reason 'no_pesticide_exposure' is not one of the exclusion codes"),
    ({"reason": "include"}, "is not one of the exclusion codes"),
    ({"protocol_basis": ""}, "does not cite the plan"),
    ({"protocol_basis": "the protocol"}, "does not cite the plan"),
    ({"protocol_basis": "docs/ANALYSIS_PLAN.md L73-74; the protocol"}, "does not cite the plan"),
    ({"rule_group": "genotoxicity"}, "rule_group 'genotoxicity' is not one of"),
    ({"rule_matched_phrase": "  "}, "no rule_matched_phrase"),
    ({"checked_on": "19 December 2026"}, "checked_on '19 December 2026' is not an ISO date"),
    ({"paper": " "}, "a row has no paper key")])
def test_the_table_is_read_strictly(change, message, tmp_path):
    path = tmp_path / "eligibility_overrides.csv"
    table_of(entry(**change)).to_csv(path, index=False)
    with pytest.raises(ValueError, match="eligibility_overrides.csv: ") as err:
        eo.read_table(path, rec.EXCLUSION_CODES)
    assert message in str(err.value)


def test_a_repeated_paper_and_the_wrong_columns_are_refused(tmp_path):
    path = tmp_path / "t.csv"
    table_of(entry(), entry()).to_csv(path, index=False)
    with pytest.raises(ValueError, match="P1: more than one row"):
        eo.read_table(path, rec.EXCLUSION_CODES)
    table_of(entry())[["paper", "decision"]].to_csv(path, index=False)
    with pytest.raises(ValueError, match="the columns are"):
        eo.read_table(path, rec.EXCLUSION_CODES)


def test_a_valid_row_is_read_and_none_is_no_lookup(tmp_path):
    path = tmp_path / "t.csv"
    table_of(entry(), entry("P2", rule_group="biomarker", rule_matched_phrase="DNA damage", protocol_basis="docs/ANALYSIS_PLAN.md L73-74; "
                                                                                                        "docs/ANALYSIS_PLAN.md L226-227")).to_csv(path, index=False)
    assert set(eo.as_lookup(eo.read_table(path, rec.EXCLUSION_CODES))) == {"P1", "P2"} and eo.as_lookup(None) is None


# ---- layer 1: the build, in a scratch root ---------------------------------------------------------------------------

def agreed_with_conflict():
    """pmid:1 is coded include and counts; pmid:2 both readers excluded and the rule keeps it; pmid:3 the readers excluded and the rule agrees."""
    return [paper_row("pmid:1"), assoc_row("pmid:1"), conflict("pmid:2"), paper_row("pmid:3", india="no", eligibility="exclude", reason="not_india")]


def test_the_build_applies_the_table_names_it_in_the_status_and_counts_it(tmp_path):
    root = make_root(tmp_path, agreed=agreed_with_conflict(), overrides=[entry("pmid:2")])
    summary = rec.build(root)
    ex = root / "data" / "extraction"
    status = pd.read_csv(ex / "paper_status.csv", dtype=str, keep_default_na=False).set_index("paper")
    assert status.at["pmid:2", "status"] == "excluded" and status.at["pmid:2", "decided_by"] == eo.DECIDED_BY
    assert status.at["pmid:2", "matched_phrase"] == "cancer" and status.at["pmid:3", "decided_by"] == "rule" and status.at["pmid:1", "decided_by"] == "rule"
    assert "pmid:2" in set(pd.read_csv(ex / "exclusions.csv", dtype=str)["paper"])
    assert summary["eligibility_overrides_applied"] == 1 and summary["included_papers"] == 1 and summary["excluded"] == 2


def test_the_build_refuses_the_conflict_without_a_row_and_a_stale_row_and_writes_nothing(tmp_path):
    root = make_root(tmp_path / "a", agreed=agreed_with_conflict())
    assert "pmid:2: the readers coded it exclude" in build_failure(root)
    stale = make_root(tmp_path / "b", agreed=agreed_with_conflict(), overrides=[entry("pmid:2"), entry("pmid:1")])
    assert "pmid:1: eligibility_overrides.csv has a row but the paper is not in the conflict" in build_failure(stale)
    for scratch in (root, stale):
        assert not (scratch / "data" / "extraction" / "records.csv").exists()
    bad = make_root(tmp_path / "c", agreed=agreed_with_conflict(), overrides=[entry("pmid:2", decision="include")])
    assert "eligibility_overrides: eligibility_overrides.csv: pmid:2: decision 'include' is not 'exclude'" in build_failure(bad)


def test_the_build_counts_what_it_counts_as_included_in_a_named_file_apart_from_the_raw_coded_count(tmp_path):
    rows = [paper_row("pmid:1"), assoc_row("pmid:1"), paper_row("pmid:2", india="no"), paper_row("pmid:3"), assoc_row("pmid:3", "endosulfan")]   # pmid:2 coded include, the rule says not_india
    root = make_root(tmp_path, agreed=rows)
    summary = rec.build(root)
    counts = pd.read_csv(root / "data" / "extraction" / "reconcile_counts.csv", dtype=str, keep_default_na=False)
    assert list(counts.columns) == ["measure", "value"]
    named = dict(zip(counts["measure"], counts["value"]))
    assert named["included_papers"] == "2" and named["coded_include_papers"] == "3"
    assert named == {k: str(v) for k, v in summary.items()}


def test_india_basis_reaches_paper_status_as_well_as_records_and_a_reader_answer_stands(tmp_path):
    agreed = [paper_row("pmid:1"), assoc_row("pmid:1"), paper_row("pmid:2", india=""), assoc_row("pmid:2", "endosulfan"),
              paper_row("pmid:3", india=""), assoc_row("pmid:3", "malathion", group="parkinson", outcome_text="PD"),
              paper_row("pmid:4", india="", eligibility="exclude", reason="review")]                   # an empty india on an exclusion the rule is never run on
    root = make_root(tmp_path, agreed=agreed)
    pd.DataFrame([{"paper": "pmid:2", "basis": "nlm_mesh", "india": "yes", "evidence": "India", "checked_on": "2026-12-19"},
                  {"paper": "pmid:3", "basis": "affiliation_only", "india": "unresolved", "evidence": "", "checked_on": "2026-12-19"}],
                 columns=indiabasis.TABLE_COLUMNS).to_csv(root / "data" / "extraction" / "india_basis.csv", index=False)
    rec.build(root)
    ex = root / "data" / "extraction"
    status = pd.read_csv(ex / "paper_status.csv", dtype=str, keep_default_na=False)
    records = pd.read_csv(ex / "records.csv", dtype=str, keep_default_na=False)
    assert "india_basis" in rec.STATUS_COLUMNS and "india_basis" in status.columns
    assert dict(zip(status["paper"], status["india_basis"])) == {"pmid:1": "reader", "pmid:2": "nlm_mesh", "pmid:3": "affiliation_only", "pmid:4": ""}
    included = status[status["status"] == "included"]
    assert set(included["paper"]) == set(records["paper"])
    assert dict(zip(included["paper"], included["india_basis"])) == dict(zip(records["paper"], records["india_basis"]))      # the two files say the same
    assert (included["india_basis"] == "affiliation_only").sum() == 1                  # what the sensitivity analysis filters on


# ---- layer 1: the input path ------------------------------------------------------------------------------------------

def adjudicated_world():
    """pmid:1 agreed; pmid:2 and pmid:3 disputed and adjudicated; the re-read supersedes pmid:2 (its state changes)."""
    agreed = [paper_row("pmid:1"), assoc_row("pmid:1")]
    first = [paper_row("pmid:2", state="Kerala"), assoc_row("pmid:2", "endosulfan"), paper_row("pmid:3"), assoc_row("pmid:3", "malathion", group="parkinson", outcome_text="PD")]
    again = [paper_row("pmid:2", state="Goa"), assoc_row("pmid:2", "endosulfan")]
    disputes = [dispute("pmid:2", field="state", p1="Kerala", p2="Goa"), dispute("pmid:3", field="state", p1="Kerala", p2="Goa")]
    log = [{"key": "pmid:2", "field": "state", "pass1": "Kerala", "pass2": "Goa", "decision": "Kerala", "reason": "Table 1"},
           {"key": "pmid:3", "field": "state", "pass1": "Kerala", "pass2": "Goa", "decision": "Kerala", "reason": "Table 1"}]
    reread_log = [{"key": "pmid:2|paper", "field": "state", "pass1": "Kerala", "pass2": "Goa", "decision": "Goa", "reason": "Table 1, again"}]
    return dict(agreed=agreed, adjudicated=first, disagreements=disputes, log=log, reread=again, reread_log=reread_log)


def test_the_adjudication_is_read_from_the_returned_files_with_the_reread_superseding_rows_and_log_alike(tmp_path):
    root = make_root(tmp_path, **adjudicated_world())
    rec.build(root)
    ex = root / "data" / "extraction"
    records = pd.read_csv(ex / "records.csv", dtype=str, keep_default_na=False).set_index("paper")
    assert records.at["pmid:2", "state"] == "Goa" and records.at["pmid:3", "state"] == "Kerala" and records.at["pmid:1", "state"] == "Kerala"
    log = pd.read_csv(ex / "adjudication_log.csv", dtype=str, keep_default_na=False)
    pmid2 = log[log["key"] == "pmid:2"]
    assert list(pmid2["decision"]) == ["Goa"]                                          # the first-reading line is dropped, the re-read's own is in the same key form
    assert set(log["key"]) == {"pmid:2", "pmid:3"}


def test_a_superseded_papers_disputes_need_no_line_once_the_reread_rows_settle_them_but_another_papers_do(tmp_path):
    """Task 23, N6 (DEV-20): the first reading of a re-read paper is dropped from the log, and its disagreements are settled by the re-read rows, so a re-read
    log with no line for one is not an 'unlogged' dispute (Task 22 refused it). A paper that was NOT re-read still needs its line."""
    world = adjudicated_world()
    world["reread_log"] = []
    root = make_root(tmp_path / "a", **world)
    rec.build(root)                                                                       # pmid:2 was re-read: its state dispute is settled by the re-read row
    table = pd.read_csv(root / "outputs" / "log_normalisation.csv", dtype=str, keep_default_na=False)
    assert table[["rule", "key", "field"]].values.tolist() == [["N6", "pmid:2", "state"]]
    world["log"] = world["log"][:1]                                                       # now pmid:3's line is missing too, and pmid:3 was not re-read
    assert "1 disagreements have no row in adjudication.csv" in build_failure(make_root(tmp_path / "b", **world))


def test_rows_in_the_old_folder_are_not_read(tmp_path):
    world = adjudicated_world()
    old = world["adjudicated"]
    root = make_root(tmp_path, **{**world, "adjudicated": [], "reread": [], "reread_log": [], "log": []}, manifest_extra=[("pmid:2", "full"), ("pmid:3", "full")])
    write_csv(root / "data" / "extraction" / "adjudicated" / "rows.csv", old, EXTRACT_COLUMNS)           # where the code used to look
    assert "2 disputed papers have no adjudicated rows" in build_failure(root)


@pytest.mark.parametrize("missing", [("data_raw", "extraction", "adjudication", "returned"), ("data_raw", "extraction", "reread", "adjudication", "reread_adj_rows.csv"),
                                     ("data_raw", "extraction", "reread", "adjudication", "reread_adj_log.csv")])
def test_a_missing_returned_folder_or_reread_is_refused_not_read_as_nothing(missing, tmp_path):
    import shutil
    root = make_root(tmp_path, **adjudicated_world())
    target = root.joinpath(*missing)
    shutil.rmtree(target) if target.is_dir() else target.unlink()
    assert "is missing" in build_failure(root) and missing[-1] in build_failure(root)


def test_a_paper_on_both_routes_is_refused_unless_the_rule_routes_it_and_a_paper_on_neither_is_refused(tmp_path):
    world = adjudicated_world()
    both = [paper_row("pmid:4"), assoc_row("pmid:4", "endosulfan")]                          # on both routes, never disputed, not routed by the rule
    world["agreed"], world["adjudicated"] = world["agreed"] + both, world["adjudicated"] + both
    assert "adjudicated rows for papers that are neither disputed nor routed by the rule" in build_failure(make_root(tmp_path / "both", **world))
    message = build_failure(make_root(tmp_path / "neither", **adjudicated_world(), manifest_extra=[("pmid:99", "full")]))
    assert "1 manifest papers are in neither the agreed rows nor the adjudicated rows" in message and "pmid:99" in message


def test_the_study_routes_reconcile_reads_are_the_table_behind_included_set_csv(tmp_path):
    root = make_root(tmp_path, **adjudicated_world())
    _, notes = rec.load_inputs(root)
    build15.build(root)                                                                 # writes outputs/included_set.csv under the SCRATCH root only
    committed = pd.read_csv(root / "outputs" / "included_set.csv", dtype=str, keep_default_na=False)
    pd.testing.assert_frame_equal(notes["routes"], committed)
    assert dict(zip(committed["paper"], committed["route"])) == {"pmid:1": "agreed", "pmid:2": "adjudicated", "pmid:3": "adjudicated"}


# ---- layer 2: the committed files -------------------------------------------------------------------------------------

def committed_table():
    return eo.read_table(TABLE_FILE, rec.EXCLUSION_CODES)


AUTHOR_ROW = "pmid:20565773"     # DEV-29 (20 Dec 2026): the author kept this paper excluded (D001); it moved from the provisional table into this one


def six_table():
    """The committed table without the author's DEV-29 row: the six rows DEV-19 wrote on 19 December."""
    table = committed_table()
    return table[table["paper"] != AUTHOR_ROW].reset_index(drop=True)


def test_the_committed_table_holds_the_six_papers_of_dev_19_and_the_author_row_of_dev_29_and_reads_strictly():
    table = committed_table()
    assert sorted(table["paper"]) == sorted(SIX + [AUTHOR_ROW]) and set(table["decision"]) == {"exclude"}
    assert set(six_table()["checked_on"]) == {"2026-12-19"} and table.set_index("paper").at[AUTHOR_ROW, "checked_on"] == "2026-12-20"


def cited_lines(basis):
    for part in basis.split("; "):
        first, _, last = part.rsplit(" L", 1)[1].partition("-")
        yield part, " ".join(PLAN[int(first) - 1:int(last or first)])


WORDS = {"73-74": ("Genotoxicity", "cholinesterase"), "226-227": ("an outcome in one of the ten main groups",), "232": ("`out_of_scope_outcome`",),
         "220-223": ("a chronic or repeated pesticide exposure",), "230": ("`acute_poisoning`",), "243-244": ("an acute episode",), "68-72": ("Diagnosed disease",)}


def test_every_line_the_table_cites_says_what_the_row_relies_on():
    for row in committed_table().to_dict("records"):
        for part, text in cited_lines(row["protocol_basis"]):
            span = part.rsplit(" L", 1)[1]
            assert span in WORDS, f"{row['paper']} cites L{span}, which this test does not know what to look for"
            assert all(word in text for word in WORDS[span]), (row["paper"], span, text[:120])


def test_each_paper_of_the_table_is_a_reader_exclusion_in_the_included_set_and_the_code_is_the_readers_or_the_carried_one():
    included = pd.read_csv(INCLUDED_FILE, dtype=str, keep_default_na=False).set_index("paper")
    for row in six_table().to_dict("records"):
        coded = included.loc[row["paper"]]
        assert coded["eligibility"] == "exclude", f"{row['paper']}: the readers did not exclude it, so the table has no business with it"
        assert coded["reason"] == row["reason"] or coded["reason"] not in rec.EXCLUSION_CODES, row["paper"]
    assert included.at["pmid:22016051", "reason"] == "no_pesticide_exposure" and included.at["pmid:39882387", "reason"] == "review"


def test_the_included_set_holds_127_include_and_72_exclude_which_the_table_does_not_change():
    """129 and 70 when DEV-19 was written; the targeted round (DEV-21) excluded pmid:23543683 and pmid:29450776, so 127 and 72."""
    included = pd.read_csv(INCLUDED_FILE, dtype=str, keep_default_na=False)
    assert len(included) == 199 and (included["eligibility"] == "include").sum() == 127 and (included["eligibility"] == "exclude").sum() == 72


def dev19():
    rows = [line for line in DOC.splitlines() if line.startswith("| DEV-19 |")]
    assert len(rows) == 1
    return rows[0]


def test_deviation_19_names_each_paper_with_the_words_the_rule_matched_and_the_one_it_left_open():
    row = dev19()
    for entry_ in six_table().to_dict("records"):
        assert entry_["paper"] in row and f"`{entry_['rule_matched_phrase']}`" in row, entry_["paper"]
        assert all(part.replace("docs/ANALYSIS_PLAN.md ", "") in row for part in entry_["protocol_basis"].split("; ")), entry_["paper"]
    assert "pmid:38449835" in row and "NOT resolved" in row and "out of the table" in row
    for paper in ("pmid:25647813", "pmid:20565773", "pmid:23543683", "pmid:29450776", "pmid:33090952", "pmid:35050157"):
        assert paper in row
    assert "125" in row and "129" in row and "reconcile_counts.csv" in row


def _pmid(text):
    text = text.strip()
    return text if text.startswith("pmid:") else f"pmid:{text}"      # DEV-19 writes the second and later ids bare


def test_deviation_19_splits_the_six_papers_the_same_way_in_every_sentence_and_the_module_docstring():
    row = dev19()
    said = row.split("**Said exactly:**", 1)[1].split("In all six", 1)[0]
    over = re.search(r"in three of the six \(([^)]*)\) the rule over-matches", said)
    silent = re.search(r"in three \(([^)]*)\) the phrase it matched is right", said)
    assert over and silent, said
    assert {_pmid(p) for p in over.group(1).split(",")} == {"pmid:39367924", "pmid:41252497", "pmid:34155869"}
    assert {_pmid(p) for p in silent.group(1).split(",")} == {"pmid:22016051", "pmid:34748567", "pmid:39882387"}
    assert "four of the six" not in row and "in two (" not in row
    assert "a study protocol with no results" in row and "a study protocol with no results" in eo.__doc__
    assert "a planned outcome" not in eo.__doc__


# ---- layer 3: the real data -------------------------------------------------------------------------------------------

def real_rows():
    paths = rec._paths(ROOT)
    adjudicated, _, _ = rec.read_adjudication(paths)
    agreed = rec._read(paths["agreed"])
    rows = pd.concat([agreed[~agreed["paper"].isin(set(adjudicated["paper"]))][rec.EXTRACT_COLUMNS], adjudicated[rec.EXTRACT_COLUMNS]], ignore_index=True)
    return paths, adjudicated, rows.astype(str).reset_index(drop=True)


@needs_raw
def test_on_the_real_rows_paper_decisions_reports_the_four_the_six_row_table_cannot_decide_and_the_two_new_tables_settle_them():
    paths, adjudicated, rows = real_rows()
    india = indiabasis.as_lookup(indiabasis.read_table(paths["india_basis"]))
    table = eo.as_lookup(six_table())
    problems = []
    decisions = rec.paper_decisions(rows, set(adjudicated["paper"]), problems, india, table)
    assert {p.split(": ")[0] for p in problems} == UNRESOLVED_ON_REAL_DATA and len(problems) == 4
    applied = decisions[decisions["decided_by"] == eo.DECIDED_BY]
    assert sorted(applied["paper"]) == SIX and set(applied["status"]) == {"excluded"}
    assert (decisions["status"] == "included").sum() == 125
    before = []
    rec.paper_decisions(rows, set(adjudicated["paper"]), before, india, None)
    assert len(before) == 10                                                              # the six are what the table settles; the four are the two provisional and the two zero-row papers (DEV-22)
    from pem import zerorowinclude
    both, rest = rec.paper_decisions, []
    merged = eo.merge_lookups(eo.as_lookup(committed_table()), eo.as_lookup(eo.read_table(ROOT / eo.PROVISIONAL_PATH, rec.EXCLUSION_CODES, provisional=True), provisional=True))
    zero = zerorowinclude.as_lookup(zerorowinclude.read_table(ROOT / zerorowinclude.TABLE_PATH))
    done = both(rows, set(adjudicated["paper"]), rest, india, merged, zero)
    assert rest == [] and (done["status"] == "included").sum() == 127


@needs_raw
def test_every_row_of_the_table_is_what_the_rule_does_with_the_real_outcome_text():
    _, _, rows = real_rows()
    outcomes = dict(zip(rows[rows["row_type"] == "paper"]["paper"], rows[rows["row_type"] == "paper"]["outcome"]))
    for row in committed_table().to_dict("records"):
        assert eo.trace_problem(row, outcomes[row["paper"]]) is None, row["paper"]


@needs_raw
def test_the_included_set_reconcile_reads_is_outputs_included_set_csv_127_include_72_exclude_over_199_papers():
    paths, adjudicated, _ = real_rows()
    manifest = rec._read(paths["manifest"])
    routed = rec.routed_papers(rec._read(paths["agreed"]), indiabasis.as_lookup(indiabasis.read_table(paths["india_basis"])))
    routes = rec.study_routes(paths, manifest, adjudicated, routed)
    committed = pd.read_csv(INCLUDED_FILE, dtype=str, keep_default_na=False)
    pd.testing.assert_frame_equal(routes, committed)
    assert len(routes) == 199 and (routes["eligibility"] == "include").sum() == 127 and (routes["eligibility"] == "exclude").sum() == 72
    assert rereadmerge.study_counts(routes) == {"papers": 199, "include": 127, "exclude": 72, "include_adjudicated": 120, "include_agreed": 7}
