"""Task 28 (DEV-24): the backward arm and its top-up are reconciled to tables of their own (src/19_reconcile_backward.py, pem.armhold, pem.armbasis, pem.armflow).

THREE LAYERS, as in tests/test_zero_rows_and_provisional.py: unit tests on synthetic rows and a synthetic root (run everywhere); committed-file tests live in
tests/test_reconcile_backward_committed_figures.py (they run on a clean checkout); raw-data tests skip, with the reason, where data_raw/ is absent. No test writes under the repository
root: every build runs in a `tmp_path` root."""
import importlib
import json
from pathlib import Path

import pandas as pd
import pytest

from pem import armbasis, armflow, armhold, indiabasis
from pem.evidence import EXTRACT_COLUMNS
from test_reconcile_runner import LOG_HEADER, assoc_row, dispute, paper_row, write_csv

arm = importlib.import_module("19_reconcile_backward")
rec = importlib.import_module("09_reconcile")
eb = importlib.import_module("07_extract_batches")

ROOT = Path(__file__).resolve().parents[1]
TERMS = indiabasis.load_terms(ROOT)
CODES = rec.EXCLUSION_CODES


# ---- pem.armhold: the hold table ---------------------------------------------------------------------------------------

def held_row(paper="P1", **values):
    return {"paper": paper, "state": "included_without_india_basis", "decision": "exclude", "reason": "insufficient_information",
            "author_question": "Is it Indian?", "checked_on": "2026-12-20", **values}


def held_table(*rows):
    return pd.DataFrame(list(rows), columns=armhold.TABLE_COLUMNS)


def test_a_hold_is_provisionally_an_exclusion_and_never_an_inclusion():
    assert armhold.table_problems(held_table(held_row()), CODES) == []
    assert any("never provisionally included" in p for p in armhold.table_problems(held_table(held_row(decision="include")), CODES))
    assert any("reason" in p for p in armhold.table_problems(held_table(held_row(reason="whatever")), CODES))
    assert armhold.table_problems(held_table(held_row(reason="review")), CODES) == []              # a coded reason the rule or adjudicator gave is allowed
    assert any("author_question" in p for p in armhold.table_problems(held_table(held_row(author_question=" ")), CODES))
    assert any("state" in p for p in armhold.table_problems(held_table(held_row(state="maybe")), CODES))
    assert any("more than one" in p for p in armhold.table_problems(held_table(held_row(), held_row()), CODES))
    assert any("ISO" in p for p in armhold.table_problems(held_table(held_row(checked_on="yesterday")), CODES))
    assert "columns" in armhold.table_problems(pd.DataFrame({"paper": []}), CODES)[0]


def test_a_hold_is_marked_as_dev_22_marks_a_provisional_exclusion():
    from pem import eligibilityoverride as eo
    row = armhold.decision_row("P1", held_row())
    assert row["status"] == "excluded" and row["reason"] == "insufficient_information" and eo.is_provisional(row["decided_by"])


def prow(paper, india="", eligibility="include", reason="include"):
    return {"paper": paper, "india": india, "eligibility": eligibility, "reason": reason}


def lookup_of(*papers):
    return {p: {"paper": p} for p in papers}


def test_a_paper_with_an_empty_india_needs_a_basis_or_a_hold_and_nothing_else_does():
    rows = [prow("A"), prow("B", eligibility=""), prow("C", india="yes"), prow("D", eligibility="exclude", reason="review")]
    held = {"A": held_row("A"), "B": held_row("B", state="eligibility_blank_without_india_basis")}
    assert armhold.coverage_problems(rows, None, held, CODES) == []             # A and B held, C answered, D excluded on a coded reason: nothing is owed
    assert armhold.coverage_problems(rows, lookup_of("A", "B"), None, CODES) == []


def test_a_paper_that_needs_neither_is_not_asked_for_one_and_a_stale_hold_is_refused():
    rows = [prow("A"), prow("C", india="yes"), prow("D", eligibility="exclude", reason="review"), prow("F")]
    held = {"A": held_row("A"), "C": held_row("C"), "D": held_row("D"), "F": held_row("F"), "Z": held_row("Z")}
    got = " | ".join(armhold.coverage_problems(rows, lookup_of("F"), held, CODES))
    assert "C: provisional_backward.csv has a row but the paper needs no hold" in got and "D: provisional_backward.csv has a row but the paper needs no hold" in got
    assert "F: held and also has a basis row" in got and "Z: provisional_backward.csv has a row for a paper that is not in the study" in got
    assert "A:" not in got


def test_a_paper_that_needs_one_and_has_none_is_a_problem_and_a_wrong_state_is_refused():
    rows = [prow("A"), prow("B", eligibility="")]
    got = armhold.coverage_problems(rows, None, {"B": held_row("B")}, CODES)
    assert any(p.startswith("A: empty india") for p in got) and any("B: held as 'included_without_india_basis' but the paper row says" in p for p in got)


# ---- pem.armbasis: the basis of an empty india on an arm paper ------------------------------------------------------------

def xml_of(*articles):
    body = ""
    for pmid, title, abstract, mesh, affiliations in articles:
        heads = "".join(f'<MeshHeading><DescriptorName UI="{ui}">{name}</DescriptorName></MeshHeading>' for name, ui in mesh)
        affs = "".join(f"<Author><AffiliationInfo><Affiliation>{a}</Affiliation></AffiliationInfo></Author>" for a in affiliations)
        body += (f"<PubmedArticle><MedlineCitation><PMID>{pmid}</PMID><Article><ArticleTitle>{title}</ArticleTitle>"
                 f"<Abstract><AbstractText>{abstract}</AbstractText></Abstract><AuthorList>{affs}</AuthorList></Article>"
                 f"<MeshHeadingList>{heads}</MeshHeadingList></MedlineCitation></PubmedArticle>")
    return f"<PubmedArticleSet>{body}</PubmedArticleSet>".encode()


def test_the_three_evidence_bases_are_dev_17s_and_an_address_alone_is_a_basis_only_when_it_names_india():
    xml = xml_of(("1", "Serum levels in Punjab farmers", "x", [], []), ("2", "Levels", "x", [("India", "D007194")], []),
                 ("3", "Levels", "x", [], ["Dept of Medicine, AIIMS, New Delhi, India."]), ("4", "Levels", "x", [], ["Dept of Medicine, University of Indiana, USA."]),
                 ("5", "Levels", "x", [], []))
    records, hits = indiabasis.pubmed_records(xml), armbasis.affiliation_hits(xml, TERMS)
    got = {p: armbasis.derive_arm(records[p], TERMS, None, bool(hits[p])) for p in records}
    assert got["1"][0] == "paper_text" and "Punjab" in got["1"][2]
    assert got["2"] == ("nlm_mesh", "yes", "India")
    assert got["3"] == ("affiliation_only", "unresolved", "")
    assert got["4"] is None and got["5"] is None                      # Indiana is not India (whole words); no address: no basis, never affiliation_only by default


def test_an_indian_institution_recorded_by_openalex_is_an_address_too_and_nothing_else_is():
    record = armbasis.local_record("t", "a")
    assert armbasis.derive_arm(record, TERMS, None, indian_address=True) == ("affiliation_only", "unresolved", "")
    assert armbasis.derive_arm(record, TERMS, None, indian_address=False) is None
    candidates = pd.DataFrame([{"pmid": "11", "doi": "", "india_signal": "india"}, {"pmid": "", "doi": "https://doi.org/10.1/ABC", "india_signal": "no_affiliation"},
                               {"pmid": "13", "doi": "", "india_signal": "india"}, {"pmid": "13", "doi": "", "india_signal": "foreign"}])
    kept = pd.DataFrame([{"key": "pmid:11", "pmid": "11", "doi": ""}, {"key": "doi:10.1/abc", "pmid": "", "doi": "10.1/abc"}, {"key": "pmid:13", "pmid": "13", "doi": ""},
                         {"key": "title:x:2000", "pmid": "", "doi": ""}])
    assert armbasis.openalex_signals(candidates, kept) == {"pmid:11": "india", "doi:10.1/abc": "no_affiliation", "pmid:13": None, "title:x:2000": None}


def test_the_affiliation_text_is_never_returned_only_the_terms_it_names():
    hits = armbasis.affiliation_hits(xml_of(("3", "t", "a", [], ["Dept of Medicine, AIIMS, New Delhi, India."])), TERMS)
    assert hits == {"3": sorted(hits["3"])} and all(t in TERMS for t in hits["3"]) and "AIIMS" not in str(hits)


def test_a_paper_with_no_pmid_has_a_basis_only_from_its_own_text_a_stored_full_text_or_a_recorded_indian_address():
    local = armbasis.local_record("Pesticides in Kerala", "")
    assert armbasis.derive_arm(local, TERMS)[0] == "paper_text"
    assert armbasis.derive_arm(armbasis.local_record("Pesticides in farmers", "An abstract that names no place."), TERMS) is None
    assert armbasis.derive_arm(armbasis.local_record("t", "a"), TERMS, fulltext="in a district of Tamil Nadu")[0] == "fulltext"
    assert armbasis.derive_arm(armbasis.local_record("t", "a"), TERMS, fulltext="goal of the Indiana study") is None


# ---- pem.armflow: agreement and the PRISMA column ------------------------------------------------------------------------

def test_agreement_counts_a_blank_eligibility_as_a_category_and_reuses_the_registered_function_where_both_decided():
    p1 = {"a": "include", "b": "exclude", "c": "", "d": "include"}
    p2 = {"a": "include", "b": "include", "c": "", "d": ""}
    got = armflow.agreement3(p1, p2)
    assert got["n"] == 4 and got["agree"] == 2 and got["percent"] == 50.0
    both = armflow.both_decided(p1, p2)
    assert both["n"] == 2 and both["percent"] == 50.0
    assert armflow.both_decided({"a": ""}, {"a": "include"}) == {"n": 0, "percent": None, "kappa": None}
    with pytest.raises(ValueError):
        armflow.agreement3({"a": "include"}, {"b": "include"})
    with pytest.raises(ValueError):
        armflow.agreement3({"a": "maybe"}, {"a": "include"})


def flow_round(**over):
    log = pd.DataFrame({"stage": ["unique_references", "after_country_filter", "new_not_in_pool", "to_screen", "after_key_dedup", "kept", "fulltext_records",
                                  "fulltext_status_abstract_only", "fulltext_status_full", "fulltext_status_not_obtained_text"],
                        "count": ["100", "90", "80", "20", "18", "4", "4", "1", "1", "2"]})           # removed: country_filter 10, already_held 10, not_topical 60
    rnd = {"source": "backward", "log": armflow.log_figures(log), "kept": pd.DataFrame({"key": list("abcd")}),
           "status": pd.DataFrame({"key": list("abcd"), "fulltext_status": ["abstract_only", "full", "not_obtained_text", "not_obtained_text"]}),
           "not_obtained": pd.DataFrame({"key": ["c", "d"]}), "manifest": pd.DataFrame({"key": ["a", "b"]}),
           "paper_status": pd.DataFrame({"paper": ["a", "b"], "status": ["included", "excluded"], "reason": ["include", "review"], "decided_by": ["rule", "rule"]}),
           "records": pd.DataFrame({"paper": ["a"], "layer": ["main"]}),
           "files": {k: f"{k}.csv" for k in ("log", "kept", "status", "not_obtained", "manifest", "paper_status", "records")}}
    return {**rnd, **over}


def test_the_flow_is_computed_from_the_files_and_adds_up():
    table = armflow.flow([flow_round()])
    n = dict(zip(table["line"], table["n"]))
    assert n["references_identified"] == 100 and n["screened"] == 18 and n["excluded_at_title_abstract"] == 14 and n["kept"] == 4
    assert n["fulltext_not_obtained"] == 2 and n["assessed"] == 2 and n["excluded:review"] == 1 and n["included_papers"] == 1
    assert n["included_records_main_layer"] == 1 and n["included_records_biomarker_layer"] == 0 and set(table["source"]) == {"backward"}
    assert (table["from"] != "").all()


def test_a_flow_that_does_not_add_up_is_an_error_not_a_diagram():
    bad_log = armflow.log_figures(pd.DataFrame({"stage": ["unique_references", "after_country_filter", "new_not_in_pool", "to_screen", "after_key_dedup", "kept",
                                                           "fulltext_records", "fulltext_status_abstract_only", "fulltext_status_full", "fulltext_status_not_obtained_text"],
                                                "count": ["100", "90", "80", "20", "18", "5", "4", "1", "1", "2"]}))
    with pytest.raises(ValueError, match="log says kept 5"):
        armflow.flow([flow_round(log=bad_log)])
    with pytest.raises(ValueError, match="papers decided"):
        armflow.flow([flow_round(paper_status=pd.DataFrame({"paper": ["a", "b"], "status": ["included", "pending"], "reason": ["include"] * 2, "decided_by": ["rule"] * 2}))])
    with pytest.raises(ValueError, match="not included"):
        armflow.flow([flow_round(records=pd.DataFrame({"paper": ["b"], "layer": ["main"]}))])
    with pytest.raises(ValueError, match="not-obtained list"):
        armflow.flow([flow_round(not_obtained=pd.DataFrame({"key": ["c"]}))])


def test_the_top_up_is_shown_as_rows_of_its_own():
    log = armflow.log_figures(pd.DataFrame({"stage": ["unique_references", "country_foreign", "already_held_by_arm", "already_in_pool_or_arm", "drop_not_topical", "to_screen",
                                                       "screened", "kept_either", "fulltext_records", "fulltext_status_abstract_only", "fulltext_status_not_obtained_text"],
                                            "count": ["225", "106", "95", "3", "0", "21", "21", "2", "2", "1", "1"]}))
    top = flow_round(source="backward_topup", log=log, kept=pd.DataFrame({"key": ["x", "y"]}),
                     status=pd.DataFrame({"key": ["x", "y"], "fulltext_status": ["abstract_only", "not_obtained_text"]}), not_obtained=pd.DataFrame({"key": ["y"]}),
                     manifest=pd.DataFrame({"key": ["x"]}), paper_status=pd.DataFrame({"paper": ["x"], "status": ["excluded"], "reason": ["out_of_scope_outcome"], "decided_by": ["adjudicator"]}),
                     records=pd.DataFrame({"paper": [], "layer": []}))
    table = armflow.flow([flow_round(), top])
    assert set(table["source"]) == {"backward", "backward_topup"}
    both = table[table["line"] == "included_papers"].set_index("source")["n"]
    assert both["backward"] == 1 and both["backward_topup"] == 0


def test_a_round_with_a_retractions_frame_shows_what_the_retraction_check_could_not_reach_and_a_round_without_one_shows_nothing():
    """Final review M-5: stream B never showed that the retraction check could not reach some records, while stream A always has its own such line."""
    retractions = pd.DataFrame({"key": list("abcd"), "verdict": ["unreachable", "not_retracted", "unreachable", "not_retracted"]})
    with_retractions = armflow.flow([flow_round(retractions=retractions, files={**flow_round()["files"], "retractions": "retractions.csv"})])
    n = dict(zip(with_retractions["line"], with_retractions["n"]))
    assert n["retraction_check_unreachable"] == 2
    without = armflow.flow([flow_round()])
    assert "retraction_check_unreachable" not in set(without["line"])


# ---- the seams in 09_reconcile.py ---------------------------------------------------------------------------------------

def test_a_blank_eligibility_the_adjudicator_left_on_purpose_is_read_and_a_blank_that_contradicts_the_row_is_not():
    log = pd.DataFrame([{"key": "P1", "field": "eligibility", "pass1": "exclude", "pass2": "", "decision": "none", "reason": "left for the rule", "kind": "disagreement",
                         "treated": "none", "row_key": "P1"}])
    blank = pd.DataFrame([paper_row("P1", eligibility="", reason="")], columns=EXTRACT_COLUMNS).astype(str)
    assert rec.check_log_against_rows(log, blank) == []
    said_include = pd.DataFrame([paper_row("P1")], columns=EXTRACT_COLUMNS).astype(str)
    assert any("none" in p for p in rec.check_log_against_rows(log, said_include))             # the row says include, the log says none: a mismatch
    half = pd.DataFrame([paper_row("P1", eligibility="", reason="review")], columns=EXTRACT_COLUMNS).astype(str)
    assert rec.check_log_against_rows(log, half)                                                # a reason with no eligibility is not a deliberate blank


def test_the_arm_reads_with_no_reread_at_all_and_a_missing_returned_folder_is_still_refused(tmp_path):
    returned = tmp_path / "returned"
    write_csv(returned / "adj_x_rows.csv", [paper_row("P1"), assoc_row("P1")], EXTRACT_COLUMNS)
    write_csv(returned / "adj_x_log.csv", [], LOG_HEADER)
    rows, log, supersession = rec.read_adjudication({"returned": returned, "rounds": []})
    assert set(rows["paper"]) == {"P1"} and log.empty and supersession.empty
    with pytest.raises(ValueError, match="missing"):
        rec.read_adjudication({"returned": tmp_path / "nope", "rounds": []})
    with pytest.raises(ValueError, match="missing"):                      # the registered round still requires its re-read
        rec.read_adjudication({"returned": returned, "reread": tmp_path / "r.csv", "reread_log": tmp_path / "l.csv"})


# ---- a synthetic arm root, end to end ---------------------------------------------------------------------------------------

STATUS = {"pmid:1": "full", "pmid:2": "abstract_only", "pmid:3": "abstract_only", "pmid:4": "abstract_only", "pmid:5": "abstract_only", "pmid:6": "abstract_only"}


def _log(paper, field, decision, reason="r", pass1="", pass2=""):
    return {"key": paper, "field": field, "pass1": pass1, "pass2": pass2, "decision": decision, "reason": reason}


def arm_paper(paper, **values):
    """A paper row as the arm's readers were given the paper: its fulltext status is the manifest's."""
    return paper_row(paper, status=STATUS.get(paper, "abstract_only"), **values)


def _pass_rows(papers, eligibilities):
    rows = []
    for paper, elig in zip(papers, eligibilities):
        rows.append(arm_paper(paper, eligibility=elig, reason="include" if elig == "include" else ("review" if elig == "exclude" else "")))
    return rows


def make_arm_root(tmp_path, with_tables=True):
    """An arm root (and a top-up) in the real layout: six arm papers (included, included on a basis, held as an include, held as a blank, a zero-row include, excluded), one top-up
    paper, and every supporting file `19_reconcile_backward` reads."""
    ex = tmp_path / "data" / "extraction"
    papers = list(STATUS)
    adjudicated = [arm_paper("pmid:1"), assoc_row("pmid:1"),
                   arm_paper("pmid:2", india=""), assoc_row("pmid:2", "endosulfan", "parkinson", outcome_text="PD"),
                   arm_paper("pmid:3", india="", eligibility="", reason=""),
                   arm_paper("pmid:4", india=""),
                   arm_paper("pmid:5"),
                   arm_paper("pmid:6", india="", eligibility="exclude", reason="review")]
    disagreements = [dispute("pmid:1", "estimate", "DDT", "haem_cancer", "association"), dispute("pmid:2", "eligibility", p1="include", p2="exclude"),
                     dispute("pmid:3", "eligibility", p1="exclude", p2="include"), dispute("pmid:4", "eligibility", p1="include", p2="exclude"),
                     dispute("pmid:5", "eligibility", p1="include", p2="exclude"), dispute("pmid:6", "eligibility", p1="include", p2="exclude")]
    log = [_log("pmid:1 | DDT | haem_cancer", "estimate", "2.1"), _log("pmid:2", "eligibility", "include"), _log("pmid:3", "eligibility", "none"),
           _log("pmid:4", "eligibility", "include"), _log("pmid:5", "eligibility", "include"), _log("pmid:6", "eligibility", "exclude review"),
           _log("pmid:5", "rule_verdict", "none", "included with zero association rows (rule 14)")]
    write_csv(ex / "manifest_backward.csv", [{"key": k, "file": f"{k}.txt", "fulltext_status": s, "owed_top_up": "no"} for k, s in STATUS.items()],
              eb.ARM_MANIFEST_COLUMNS)
    write_csv(ex / "agreed_backward.csv", [], EXTRACT_COLUMNS)
    write_csv(ex / "disagreements_backward.csv", disagreements, eb.DISAGREEMENT_COLUMNS)
    write_csv(ex / "rule_unrunnable_backward.csv", [], eb.UNRUNNABLE_COLUMNS)
    returned = tmp_path / "data_raw" / "extraction" / "adjudication_backward" / "returned"
    write_csv(returned / "adj_t_rows.csv", adjudicated, EXTRACT_COLUMNS)
    write_csv(returned / "adj_t_log.csv", log, LOG_HEADER)
    write_csv(ex / "pass1_backward.csv", _pass_rows(papers, ["include", "include", "exclude", "include", "include", "include"]), EXTRACT_COLUMNS)
    write_csv(ex / "pass2_backward.csv", _pass_rows(papers, ["include", "include", "", "exclude", "include", "exclude"]), EXTRACT_COLUMNS)
    kept = papers + ["pmid:90", "pmid:91"]
    write_csv(tmp_path / "data" / "search" / "records_backward.csv", [{"key": k, "pmid": k[5:], "doi": "", "year": "2010", "title": "t"} for k in kept],
              ["key", "pmid", "doi", "year", "title"])
    write_csv(tmp_path / "data" / "fulltext" / "status_backward.csv", [{"key": k, "fulltext_status": STATUS.get(k, "not_obtained_text"), "source": "x", "path": ""} for k in kept],
              ["key", "fulltext_status", "source", "path"])
    write_csv(ex / "not_obtained_backward.csv", [{"key": k, "reason": "not_obtained_text", "owed_top_up": "no"} for k in ("pmid:90", "pmid:91")], ["key", "reason", "owed_top_up"])
    retraction = [{"key": k, "pmid": "", "doi": "", "verdict": "not_retracted", "checked_on": "2026-12-20", "source": "pubmed", "signal": "", "retry_round": "0"}
                  for k in papers]
    header = ["key", "pmid", "doi", "verdict", "checked_on", "source", "signal", "retry_round"]
    write_csv(tmp_path / "outputs" / "retractions_backward.csv", retraction, header)
    write_csv(tmp_path / "outputs" / "backward_log.csv",
              [{"stage": s, "count": str(c)} for s, c in (("unique_references", 100), ("after_country_filter", 40), ("new_not_in_pool", 30), ("to_screen", 20), ("after_key_dedup", 20),
                                                          ("kept", 8), ("fulltext_records", 8), ("fulltext_status_abstract_only", 5), ("fulltext_status_full", 1),
                                                          ("fulltext_status_not_obtained_text", 2))],
              ["stage", "count"])
    # the top-up: one paper, excluded
    top = [arm_paper("pmid:7", eligibility="exclude", reason="out_of_scope_outcome", outcome="serum lipid levels")]
    write_csv(ex / "manifest_backward_topup.csv", [{"key": "pmid:7", "file": "pmid:7.txt", "fulltext_status": "abstract_only", "owed_top_up": "no"}], eb.ARM_MANIFEST_COLUMNS)
    write_csv(ex / "agreed_backward_topup.csv", [], EXTRACT_COLUMNS)
    write_csv(ex / "disagreements_backward_topup.csv", [dispute("pmid:7", "eligibility", p1="include", p2="exclude")], eb.DISAGREEMENT_COLUMNS)
    write_csv(ex / "rule_unrunnable_backward_topup.csv", [], eb.UNRUNNABLE_COLUMNS)
    returned = tmp_path / "data_raw" / "extraction" / "adjudication_backward_topup" / "returned"
    write_csv(returned / "adj_u_rows.csv", top, EXTRACT_COLUMNS)
    write_csv(returned / "adj_u_log.csv", [_log("pmid:7", "eligibility", "exclude out_of_scope_outcome")], LOG_HEADER)
    write_csv(ex / "pass1_backward_topup.csv", top, EXTRACT_COLUMNS)
    write_csv(ex / "pass2_backward_topup.csv", top, EXTRACT_COLUMNS)
    write_csv(tmp_path / "data" / "search" / "records_backward_topup_kept.csv", [{"key": k, "pmid": k[5:], "doi": "", "year": "2010", "title": "t"} for k in ("pmid:7", "pmid:92")],
              ["key", "pmid", "doi", "year", "title"])
    write_csv(tmp_path / "data" / "fulltext" / "status_backward_topup.csv",
              [{"key": "pmid:7", "fulltext_status": "abstract_only", "source": "x", "path": ""}, {"key": "pmid:92", "fulltext_status": "not_obtained_text", "source": "x", "path": ""}],
              ["key", "fulltext_status", "source", "path"])
    write_csv(ex / "not_obtained_backward_topup.csv", [{"key": "pmid:92", "reason": "not_obtained_text", "owed_top_up": "no"}], ["key", "reason", "owed_top_up"])
    write_csv(tmp_path / "outputs" / "retractions_backward_topup.csv", [{**retraction[0], "key": "pmid:7"}], header)
    write_csv(tmp_path / "outputs" / "backward_topup_log.csv",
              [{"stage": s, "count": str(c)} for s, c in (("unique_references", 9), ("country_foreign", 4), ("already_held_by_arm", 1), ("already_in_pool_or_arm", 1),
                                                          ("drop_not_topical", 0), ("to_screen", 3), ("screened", 3), ("kept_either", 2), ("fulltext_records", 2),
                                                          ("fulltext_status_abstract_only", 1), ("fulltext_status_not_obtained_text", 1))], ["stage", "count"])
    if with_tables:
        write_csv(ex / "india_basis_backward.csv", [{"paper": "pmid:2", "basis": "paper_text", "india": "yes", "evidence": "Kerala", "checked_on": "2026-12-20"}],
                  indiabasis.TABLE_COLUMNS)
        write_csv(ex / "provisional_backward.csv", [held_row("pmid:3", state="eligibility_blank_without_india_basis"), held_row("pmid:4")], armhold.TABLE_COLUMNS)
        write_csv(ex / "zero_row_includes_backward.csv", [{"paper": "pmid:5", "evidence": "adj_t_log.csv:pmid:5/eligibility"}], ["paper", "evidence"])
    # a population map is NOT read: the arm is not grouped into studies here
    return tmp_path


def read(root, name):
    return pd.read_csv(Path(root) / name, dtype=str, keep_default_na=False)


def test_the_arm_reconciles_end_to_end_into_files_of_its_own(tmp_path):
    root = make_arm_root(tmp_path)
    counts = arm.build(root)
    status = read(root, "data/extraction/paper_status_backward.csv").set_index("paper")
    assert list(read(root, "data/extraction/paper_status_backward.csv").columns) == arm.STATUS_COLUMNS
    assert dict(status["status"]) == {"pmid:1": "included", "pmid:2": "included", "pmid:3": "excluded", "pmid:4": "excluded", "pmid:5": "included", "pmid:6": "excluded",
                                      "pmid:7": "excluded"}
    assert status.at["pmid:2", "india_basis"] == "paper_text" and status.at["pmid:1", "india_basis"] == "reader"
    assert status.at["pmid:3", "reason"] == "insufficient_information" and "PROVISIONAL" in status.at["pmid:3", "decided_by"] and "PROVISIONAL" in status.at["pmid:4", "decided_by"]
    assert status.at["pmid:6", "reason"] == "review" and status.at["pmid:7", "source"] == "backward_topup" and status.at["pmid:1", "source"] == "backward"
    records = read(root, "data/extraction/records_backward.csv")
    assert sorted(records["paper"]) == ["pmid:1", "pmid:2"] and "study_id" not in records.columns and set(records["source"]) == {"backward"}
    assert "paper_key_group" in records.columns and set(records["layer"]) == {"main"}
    exclusions = read(root, "data/extraction/exclusions_backward.csv")
    assert sorted(zip(exclusions["paper"], exclusions["reason"], exclusions["source"])) == [
        ("pmid:3", "insufficient_information", "backward"), ("pmid:4", "insufficient_information", "backward"), ("pmid:6", "review", "backward"),
        ("pmid:7", "out_of_scope_outcome", "backward_topup")]
    assert read(root, "data/extraction/unresolved_backward.csv").empty
    c = counts["backward"]
    assert (c["papers"], c["included_papers"], c["excluded"], c["records"], c["provisional_holds"], c["zero_row_included_papers"]) == (6, 3, 3, 2, 2, 1)
    assert counts["backward_topup"]["included_papers"] == 0 and counts["backward_topup"]["excluded"] == 1
    assert c["agreement_eligibility_n"] == 6 and c["agreement_both_decided_n"] == 5
    prisma = read(root, "outputs/prisma_backward.csv")
    assert set(prisma["source"]) == {"backward", "backward_topup"} and (prisma["from"] != "").all()
    n = {(r["source"], r["line"]): int(r["n"]) for r in prisma.to_dict("records")}
    assert n[("backward", "excluded:insufficient_information")] == 2 and n[("backward_topup", "excluded:out_of_scope_outcome")] == 1
    assert n[("backward", "fulltext_not_obtained")] == 2 and n[("backward_topup", "fulltext_not_obtained")] == 1
    # the registered round's files are never created in this root, and the adjudication log is written but is not a committed output
    for name in ("records", "paper_status", "exclusions", "unresolved", "reconcile_counts"):
        assert not (root / "data" / "extraction" / f"{name}.csv").exists()
    assert not (root / "outputs" / "log_normalisation.csv").exists() and (root / "data" / "extraction" / "adjudication_log_backward.csv").exists()


def test_a_paper_with_an_empty_india_and_no_basis_and_no_hold_stops_the_build_and_nothing_is_written(tmp_path):
    root = make_arm_root(tmp_path)
    write_held = read(root, "data/extraction/provisional_backward.csv")
    write_csv(root / "data" / "extraction" / "provisional_backward.csv", write_held[write_held["paper"] != "pmid:4"].to_dict("records"), armhold.TABLE_COLUMNS)
    with pytest.raises(ValueError, match="pmid:4"):
        arm.build(root)
    assert not (root / "data" / "extraction" / "paper_status_backward.csv").exists()


def test_the_included_paper_with_no_record_must_be_admitted_by_name(tmp_path):
    root = make_arm_root(tmp_path)
    (root / "data" / "extraction" / "zero_row_includes_backward.csv").unlink()
    with pytest.raises(ValueError, match="pmid:5: included but has no association row"):
        arm.build(root)


def test_the_zero_row_evidence_must_be_an_include_line_and_the_returned_rows_must_hold_no_association_row(tmp_path):
    root = make_arm_root(tmp_path)
    path = root / "data" / "extraction" / "zero_row_includes_backward.csv"
    write_csv(path, [{"paper": "pmid:5", "evidence": "adj_t_log.csv:pmid:5/rule_verdict"}], ["paper", "evidence"])
    with pytest.raises(ValueError, match="does not decide `include`"):
        arm.build(root)
    write_csv(path, [{"paper": "pmid:5", "evidence": "adj_t_log.csv:pmid:5/estimate"}], ["paper", "evidence"])
    with pytest.raises(ValueError, match="has no line with key"):
        arm.build(root)


def test_a_hold_for_a_paper_with_a_basis_is_stale(tmp_path):
    root = make_arm_root(tmp_path)
    held = read(root, "data/extraction/provisional_backward.csv").to_dict("records") + [held_row("pmid:2")]
    write_csv(root / "data" / "extraction" / "provisional_backward.csv", held, armhold.TABLE_COLUMNS)
    with pytest.raises(ValueError, match="held and also has a basis row"):
        arm.build(root)


def test_the_arms_basis_step_holds_a_paper_it_cannot_settle_and_asks_pubmed_once(tmp_path):
    root = make_arm_root(tmp_path, with_tables=False)
    (root / "data" / "search").mkdir(parents=True, exist_ok=True)
    yaml_text = (ROOT / "data" / "search" / "evidence_map.yaml").read_text(encoding="utf-8")
    (root / "data" / "search" / "evidence_map.yaml").write_text(yaml_text, encoding="utf-8")
    write_csv(root / "data_raw" / "backward" / "candidates.csv", [{"pmid": "4", "doi": "", "india_signal": "india"}], ["pmid", "doi", "india_signal"])
    folder = root / "data_raw" / "india_basis"
    folder.mkdir(parents=True)
    # pmid:2 names Kerala in its title; pmid:3 has an address that names nothing; pmid:4 has none (OpenAlex has one); no network is touched because the saved response is there
    (folder / "backward_pubmed_efetch_2026-12-20.xml").write_bytes(xml_of(("2", "Parkinson disease in Kerala farmers", "a", [], []), ("3", "t", "a", [], ["Dept, Somewhere, USA"]),
                                                                           ("4", "t", "a", [], [])))
    table, held = arm.write_basis(root, "2026-12-20")
    assert dict(zip(table["paper"], table["basis"])) == {"pmid:2": "paper_text", "pmid:4": "affiliation_only"}       # pmid:4: OpenAlex records an Indian institution
    assert list(held["paper"]) == ["pmid:3"] and set(held["reason"]) == {"insufficient_information"} and set(held["decision"]) == {"exclude"}
    assert dict(zip(held["paper"], held["state"])) == {"pmid:3": "eligibility_blank_without_india_basis"}
    assert (held["author_question"].str.len() > 40).all() and "Is this paper human research in India" in held.at[0, "author_question"]
    assert (root / "data" / "extraction" / "india_basis_backward.csv").exists()
    sources = pd.read_csv(root / "data" / "extraction" / "india_basis_backward_sources.csv", dtype=str, keep_default_na=False).set_index("paper")
    assert list(sources.columns) == ["id_kind", "pubmed_address", "openalex_address", "basis", "checked_on"] and set(sources.index) == {"pmid:2", "pmid:3", "pmid:4"}
    # where each address came from is a category: pmid:4 has an OpenAlex institution only, pmid:3 an address that names nothing, pmid:2 a basis from its text
    assert sources.loc["pmid:4", ["pubmed_address", "openalex_address", "basis"]].tolist() == ["no", "yes", "affiliation_only"]
    assert sources.loc["pmid:3", ["pubmed_address", "openalex_address", "basis"]].tolist() == ["no", "no", "none"]
    assert sources.loc["pmid:2", "basis"] == "paper_text" and set(sources["id_kind"]) == {"pmid"}
    counts = arm.source_counts(root, "_backward", table)
    assert (counts["india_needs_basis_papers"], counts["india_no_basis_papers"], counts["india_affiliation_only_pmid_openalex_only"]) == (3, 1, 1)
    assert (counts["literal_wording_pmid_papers_held_here"], counts["literal_wording_no_pmid_papers_given_a_basis_here_on_openalex"], counts["literal_wording_papers_held"]) == (1, 0, 0)
    bad = table.iloc[:1]                                                         # a basis table that disagrees with the sources table is an error, not a count
    with pytest.raises(ValueError, match="disagree"):
        arm.source_counts(root, "_backward", bad)


def test_the_pubmed_file_name_cannot_be_taken_for_the_registered_rounds():
    from fnmatch import fnmatch
    name = "backward_pubmed_efetch_2026-12-20.xml"
    assert fnmatch(name, arm.PUBMED_GLOB) and not fnmatch(name, "pubmed_efetch_*.xml")
    assert json.dumps(arm.LOG_FILES)                           # the two logs the flow reads


# ---- the arm's vocabulary is borrowed, never kept --------------------------------------------------------------------

def test_the_arms_extra_exclusion_code_is_in_force_only_inside_the_block_and_is_restored_on_error():
    before = rec.EXCLUSION_CODES
    assert "no_pesticide_exposure" not in before
    with arm.arm_vocabulary() as codes:
        assert "no_pesticide_exposure" in codes and "no_pesticide_exposure" in rec.EXCLUSION_CODES
    assert rec.EXCLUSION_CODES is before
    with pytest.raises(RuntimeError):
        with arm.arm_vocabulary():
            raise RuntimeError("boom")
    assert rec.EXCLUSION_CODES is before


# ---- raw-data layer: the committed arm tables are what the real inputs rebuild --------------------------------------------

RAW = ROOT / "data_raw"


@pytest.mark.skipif(not (RAW / "backward").exists(), reason="data_raw/ is not in this checkout (git-ignored); the committed-file tests cover the committed tables")
def test_the_reconcile_of_the_real_inputs_reproduces_the_committed_arm_tables_byte_for_byte(tmp_path):
    import shutil
    work = tmp_path / "root"
    shutil.copytree(ROOT / "data", work / "data", ignore=shutil.ignore_patterns("*.xlsx"))
    shutil.copytree(ROOT / "outputs", work / "outputs")
    shutil.copytree(ROOT / "docs", work / "docs")
    shutil.copytree(RAW, work / "data_raw")
    (work / "data" / "extraction" / "paper_status_backward.csv").unlink()
    arm.write_basis(work, "2026-12-20")                                     # the saved PubMed response is reused: no network
    # DEV-29 (20 Dec 2026): the author's answers are an overlay on the generated basis/hold tables, applied by step 14 (idempotent), exactly as in the committed flow
    import importlib
    changed = importlib.import_module("14_apply_decisions").build(work)
    assert changed, "the overlay found nothing to apply to a freshly generated hold table"
    for name in ("india_basis_backward.csv", "provisional_backward.csv", "india_basis_backward_sources.csv"):
        assert (work / "data" / "extraction" / name).read_bytes() == (ROOT / "data" / "extraction" / name).read_bytes().replace(b"\r\n", b"\n"), name
    arm.build(work)
    for name in ("paper_status_backward.csv", "records_backward.csv", "exclusions_backward.csv", "unresolved_backward.csv", "reconcile_counts_backward.csv"):
        assert (work / "data" / "extraction" / name).read_bytes() == (ROOT / "data" / "extraction" / name).read_bytes(), name
    for name in ("prisma_backward.csv", "log_normalisation_backward.csv"):
        assert (work / "outputs" / name).read_bytes() == (ROOT / "outputs" / name).read_bytes(), name


def test_an_unplaced_pesticide_name_stops_the_arm_as_it_stops_the_registered_round_and_nothing_is_written(tmp_path):
    """DEV-13's `check_names_placed` guard, which the arm skipped before DEV-28 (final review, M-3): an unresolved name would leave its molecule out of the map."""
    root = make_arm_root(tmp_path)
    rows = root / "data_raw" / "extraction" / "adjudication_backward" / "returned" / "adj_t_rows.csv"
    text = rows.read_text(encoding="utf-8")
    assert "endosulfan" in text
    rows.write_text(text.replace("endosulfan", "Zzyxq-9000"), encoding="utf-8")
    with pytest.raises(ValueError, match="resolve to 'unresolved'.*Zzyxq-9000"):
        arm.build(root)
    assert not (root / "data/extraction/records_backward.csv").exists() and not (root / "data/extraction/unresolved_backward.csv").exists()
