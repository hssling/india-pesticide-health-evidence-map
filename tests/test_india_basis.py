"""Task 20, Part A (DEV-17): the basis of the 34 empty `india` answers, resolved at read time (src/pem/indiabasis.py, data/extraction/india_basis.csv).

THREE LAYERS, because `data_raw/` is git-ignored and a test that skips on a clean checkout protects nothing:
  1. UNIT tests on synthetic rows: they run everywhere and pin the behaviour (word-boundary matching, the vocabulary, a reader's answer never overwritten,
     the seam in `09_reconcile`, the basis reaching records.csv).
  2. COMMITTED-FILE tests (a clean checkout runs them): data/extraction/india_basis.csv and outputs/india_basis_resolution.csv are compared with each other,
     with outputs/included_set.csv, with the extraction form and with the figures DEVIATIONS.md states, so that prose, code and data cannot drift apart.
  3. RAW-DATA tests (they SKIP on a clean checkout, with the reason): they recompute the 34, the 6/28 split from the PubMed record, and what the rule does,
     from the returned adjudication files. Layer 2 holds the figures they recompute.
"""
import importlib
import re
from pathlib import Path

import pandas as pd
import pytest

from pem import indiabasis
from pem.evidence import EXTRACT_COLUMNS, screen
from test_reconcile_runner import assoc_row, build_failure, frame, make_root, paper_row, pmap

rec = importlib.import_module("09_reconcile")
build17 = importlib.import_module("17_india_basis")

ROOT = Path(__file__).resolve().parents[1]
TERMS = indiabasis.load_terms(ROOT)
DOC = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")
TABLE_FILE = ROOT / "data" / "extraction" / "india_basis.csv"
RESOLUTION_FILE = ROOT / "outputs" / "india_basis_resolution.csv"
RAW = ROOT / "data_raw" / "extraction" / "adjudication" / "returned"
needs_raw = pytest.mark.skipif(not RAW.is_dir(), reason="needs the returned adjudication files under data_raw/ (git-ignored): skipped on a clean "
                                                       "checkout, where the committed-file tests above hold the same figures")


def table_of(*rows):
    return pd.DataFrame(rows, columns=indiabasis.TABLE_COLUMNS)


def entry(paper, basis, india=None, evidence=None, on="2026-12-19"):
    india = india if india is not None else ("yes" if basis in indiabasis.EVIDENCE_BASES else "unresolved")
    evidence = evidence if evidence is not None else {"nlm_mesh": "India", "affiliation_only": ""}.get(basis, "India")
    return {"paper": paper, "basis": basis, "india": india, "evidence": evidence, "checked_on": on}


# ---- layer 1: word-boundary matching ----------------------------------------------------------------------------------

@pytest.mark.parametrize("text", ["the goal of this study", "Indiana University", "an Assamese tribe", "biharmonic equation", "delhiver", "Indianapolis",
                                  "Goals", "Punjabi", "nothing at all"])
def test_an_india_term_inside_a_longer_word_is_not_a_match(text):
    assert indiabasis.matched_terms(text, TERMS) == []


@pytest.mark.parametrize("text,expected", [("pesticide sprayers in India.", ["India"]), ("an Indian cohort", ["Indian"]), ("in INDIA", ["India"]),
                                           ("Goa and Kerala", ["Goa", "Kerala"]), ("rural Tamil   Nadu", ["Tamil Nadu"]), ("India's farmers", ["India"]),
                                           ("(Delhi)", ["Delhi"]), ("West Bengal, Assam", ["Assam", "West Bengal"])])
def test_a_whole_word_india_term_is_a_match_and_is_reported_as_the_registered_spelling(text, expected):
    assert indiabasis.matched_terms(text, TERMS) == expected


def test_the_term_list_is_the_registered_one_and_holds_every_trap_word():
    assert len(TERMS) == 43 and {"Goa", "India", "Indian", "Assam", "Bihar", "Delhi"} <= set(TERMS)


# ---- layer 1: PubMed records and the basis ----------------------------------------------------------------------------

def pubmed_xml(*articles):
    body = "".join(
        f"<PubmedArticle><MedlineCitation><PMID>{pmid}</PMID><Article><ArticleTitle>{title}</ArticleTitle><Abstract><AbstractText>{abstract}</AbstractText>"
        f"</Abstract></Article><MeshHeadingList>{''.join(f'<MeshHeading><DescriptorName UI={chr(34)}{ui}{chr(34)}>{name}</DescriptorName></MeshHeading>' for ui, name in mesh)}"
        f"</MeshHeadingList></MedlineCitation></PubmedArticle>" for pmid, title, abstract, mesh in articles)
    return f"<PubmedArticleSet>{body}</PubmedArticleSet>".encode("utf-8")


def test_pubmed_records_reads_title_abstract_and_the_india_descriptor_by_name_and_ui():
    xml = pubmed_xml(("1", "A title", "An abstract.", [("D007194", "India"), ("D006801", "Humans")]),
                     ("2", "Another", "Text.", [("D006801", "Humans")]), ("3", "Odd", "Text.", [("D000000", "India")]))
    records = indiabasis.pubmed_records(xml)
    assert records["1"]["mesh_india"] is True and records["1"]["mesh"] == ["India", "Humans"] and records["1"]["title"] == "A title"
    assert records["2"]["mesh_india"] is False
    assert records["3"]["mesh_india"] is False          # the name alone is not the descriptor: the UI must be D007194 too


def test_derive_follows_the_order_paper_text_then_mesh_then_fulltext_then_affiliation_only():
    mesh = {"title": "x", "abstract": "y", "mesh": ["India"], "mesh_india": True}
    both = {"title": "Sprayers in Gujarat", "abstract": "y", "mesh": ["India"], "mesh_india": True}
    none = {"title": "A goal in Indiana", "abstract": "Assamese", "mesh": [], "mesh_india": False}
    assert indiabasis.derive(both, TERMS) == ("paper_text", "yes", "Gujarat")
    assert indiabasis.derive(mesh, TERMS) == ("nlm_mesh", "yes", "India")
    assert indiabasis.derive(none, TERMS) == ("affiliation_only", "unresolved", "")
    assert indiabasis.derive(none, TERMS, fulltext=None) == ("affiliation_only", "unresolved", "")
    assert indiabasis.derive(none, TERMS, fulltext="no place named here, a goal") == ("affiliation_only", "unresolved", "")
    assert indiabasis.derive(none, TERMS, fulltext="workers in Punjab and Delhi") == ("fulltext", "yes", "Delhi;Punjab")


def test_two_terms_in_one_paper_are_both_kept_as_evidence_in_a_fixed_order():
    record = {"title": "Delhi and India", "abstract": "", "mesh": [], "mesh_india": False}
    assert indiabasis.derive(record, TERMS)[2] == "Delhi;India"


# ---- layer 1: the table is strict --------------------------------------------------------------------------------------

def test_a_valid_table_has_no_problems():
    table = table_of(entry("pmid:1", "paper_text"), entry("pmid:2", "nlm_mesh"), entry("pmid:3", "fulltext", evidence="Delhi"), entry("pmid:4", "affiliation_only"))
    assert indiabasis.table_problems(table, TERMS) == []


@pytest.mark.parametrize("bad_basis", ["affiliation", "mesh", "paper-text", "PAPER_TEXT", "", "reader", "unclear"])
def test_a_basis_outside_the_vocabulary_is_refused(bad_basis):
    problems = indiabasis.table_problems(table_of(entry("pmid:1", "nlm_mesh"), {**entry("pmid:2", "nlm_mesh"), "basis": bad_basis}), TERMS)
    assert len(problems) == 1 and "pmid:2" in problems[0] and "is not one of" in problems[0]


def test_the_india_value_must_follow_from_the_basis():
    flipped = table_of({**entry("pmid:1", "nlm_mesh"), "india": "no"})
    assert any("gives india 'yes'" in p for p in indiabasis.table_problems(flipped, TERMS))
    promoted = table_of({**entry("pmid:2", "affiliation_only"), "india": "yes"})
    assert any("gives india 'unresolved'" in p for p in indiabasis.table_problems(promoted, TERMS))


def test_the_evidence_must_be_what_the_basis_says():
    assert any("descriptor" in p for p in indiabasis.table_problems(table_of(entry("pmid:1", "nlm_mesh", evidence="Delhi")), TERMS))
    assert any("no evidence" in p for p in indiabasis.table_problems(table_of(entry("pmid:1", "affiliation_only", evidence="India")), TERMS))
    assert any("not India terms" in p for p in indiabasis.table_problems(table_of(entry("pmid:1", "paper_text", evidence="a sentence from the paper")), TERMS))
    assert any("not India terms" in p for p in indiabasis.table_problems(table_of(entry("pmid:1", "fulltext", evidence="")), TERMS))
    assert any("not India terms" in p for p in indiabasis.table_problems(table_of(entry("pmid:1", "paper_text", evidence="India;Atlantis")), TERMS))


def test_a_repeated_paper_a_blank_key_and_a_bad_date_are_refused():
    assert any("more than one row" in p for p in indiabasis.table_problems(table_of(entry("pmid:1", "nlm_mesh"), entry("pmid:1", "nlm_mesh")), TERMS))
    assert any("no paper key" in p for p in indiabasis.table_problems(table_of(entry(" ", "nlm_mesh")), TERMS))
    assert any("ISO date" in p for p in indiabasis.table_problems(table_of(entry("pmid:1", "nlm_mesh", on="19 Dec 2026")), TERMS))
    assert indiabasis.table_problems(pd.DataFrame({"paper": ["x"]}), TERMS)[0].startswith("the columns are")


def test_read_table_raises_naming_the_file_and_every_problem(tmp_path):
    path = tmp_path / "india_basis.csv"
    table_of(entry("pmid:1", "nlm_mesh"), {**entry("pmid:2", "affiliation_only"), "basis": "address_only"}).to_csv(path, index=False)
    with pytest.raises(ValueError, match=r"india_basis\.csv: pmid:2: basis 'address_only'"):
        indiabasis.read_table(path, TERMS)


# ---- layer 1: a reader's answer always wins ---------------------------------------------------------------------------

def lookup_of(*rows):
    return indiabasis.as_lookup(table_of(*rows))


@pytest.mark.parametrize("reader", ["yes", "no", "Yes", " no "])
def test_a_reader_answer_is_never_overwritten_whatever_the_table_says(reader):
    lookup = lookup_of(entry("pmid:1", "nlm_mesh"))
    resolved, basis = indiabasis.resolve_row({"paper": "pmid:1", "india": reader}, lookup)
    assert resolved["india"] == reader and basis == indiabasis.READER
    contrary = lookup_of({**entry("pmid:1", "nlm_mesh"), "india": "no"})            # a hostile table: it must still not reach a reader's `yes`
    assert indiabasis.resolve_row({"paper": "pmid:1", "india": reader}, contrary)[0]["india"] == reader


@pytest.mark.parametrize("empty", ["", "   ", None, float("nan")])
def test_only_an_empty_cell_is_resolved(empty):
    lookup = lookup_of(entry("pmid:1", "affiliation_only"), entry("pmid:2", "nlm_mesh"))
    row = {"paper": "pmid:2", "india": empty, "population": "kept"}
    resolved, basis = indiabasis.resolve_row(row, lookup)
    assert resolved == {"paper": "pmid:2", "india": "yes", "population": "kept"} and basis == "nlm_mesh"
    assert row["india"] is empty and row["population"] == "kept"                  # the input is not changed
    assert indiabasis.resolve_row({"paper": "pmid:1", "india": empty}, lookup) == ({"paper": "pmid:1", "india": "yes"}, "affiliation_only")


@pytest.mark.parametrize("word", ["unclear", "none", "nan", "n/a"])
def test_a_word_that_is_an_answer_the_rule_refuses_is_not_resolved(word):
    lookup = lookup_of(entry("pmid:1", "nlm_mesh"))
    assert indiabasis.resolve_row({"paper": "pmid:1", "india": word}, lookup) == ({"paper": "pmid:1", "india": word}, indiabasis.READER)
    with pytest.raises(ValueError, match="india must be yes or no"):
        screen({**base_study(), "india": word})


def test_an_empty_cell_with_no_table_row_stays_empty_and_the_rule_still_refuses_it():
    assert indiabasis.resolve_row({"paper": "pmid:9", "india": ""}, lookup_of(entry("pmid:1", "nlm_mesh"))) == ({"paper": "pmid:9", "india": ""}, "")
    assert indiabasis.resolve_row({"paper": "pmid:9", "india": ""}, None) == ({"paper": "pmid:9", "india": ""}, "")


def test_india_for_rule_shows_unresolved_as_yes_and_refuses_anything_else():
    assert [indiabasis.india_for_rule(v) for v in ("yes", "no", "unresolved")] == ["yes", "no", "yes"]
    for bad in ("", "unclear", "Yes", None):
        with pytest.raises(ValueError):
            indiabasis.india_for_rule(bad)


def test_coverage_problems_name_an_uncovered_include_a_stale_row_and_a_stranger():
    papers = [{"paper": "a", "india": "", "eligibility": "include"}, {"paper": "b", "india": "yes", "eligibility": "include"},
              {"paper": "c", "india": "", "eligibility": "exclude"}, {"paper": "d", "india": "", "eligibility": "include"}]
    lookup = lookup_of(entry("a", "nlm_mesh"), entry("b", "nlm_mesh"), entry("z", "nlm_mesh"))
    problems = indiabasis.coverage_problems(papers, lookup)
    assert len(problems) == 3
    assert any(p.startswith("d:") and "no row" in p for p in problems)
    assert any(p.startswith("b:") and "stands" in p for p in problems)
    assert any(p.startswith("z:") and "not in the study" in p for p in problems)
    assert indiabasis.coverage_problems(papers[:1], lookup_of(entry("a", "nlm_mesh"))) == []


# ---- layer 1: the seam in 09_reconcile --------------------------------------------------------------------------------

def base_study(**values):
    return {"india": "yes", "design": "case_control", "comparison": "yes", "outcome": "leukaemia", "exposure": "sprayers", "review": "no", "human": "yes", **values}


def decisions_of(rows, lookup):
    problems = []
    out = rec.paper_decisions(frame(rows), set(), problems, lookup)
    return out.set_index("paper"), problems


def test_without_the_table_an_empty_india_is_refused_and_with_it_the_paper_is_decided():
    rows = [paper_row("P1", india=""), assoc_row("P1")]
    _, problems = decisions_of(rows, None)
    assert len(problems) == 1 and "india must be yes or no" in problems[0]
    decided, problems = decisions_of(rows, lookup_of(entry("P1", "nlm_mesh")))
    assert problems == [] and decided.at["P1", "status"] == "included" and decided.at["P1", "decided_by"] == "rule"


def test_an_affiliation_only_paper_is_included_and_a_table_no_excludes_it_as_not_india():
    rows = [paper_row("P1", india=""), assoc_row("P1")]
    decided, _ = decisions_of(rows, lookup_of(entry("P1", "affiliation_only")))
    assert decided.at["P1", "status"] == "included"
    flipped, problems = decisions_of(rows, lookup_of({**entry("P1", "nlm_mesh"), "india": "no"}))
    assert problems == [] and flipped.at["P1", "status"] == "excluded" and flipped.at["P1", "reason"] == "not_india"


def test_the_seam_never_overrides_a_reader_no_even_when_the_table_says_yes():
    rows = [paper_row("P1", india="no", eligibility="exclude", reason="not_india"), assoc_row("P1")]
    decided, problems = decisions_of(rows, lookup_of(entry("P1", "nlm_mesh")))
    assert problems == []
    assert decided.at["P1", "status"] == "excluded" and decided.at["P1", "reason"] == "not_india"


def test_the_included_count_changes_when_one_resolved_yes_becomes_no():
    rows = [r for n in range(1, 6) for r in (paper_row(f"P{n}", india=""), assoc_row(f"P{n}"))]
    table = [entry(f"P{n}", "nlm_mesh" if n % 2 else "affiliation_only") for n in range(1, 6)]
    full, _ = decisions_of(rows, lookup_of(*table))
    assert (full["status"] == "included").sum() == 5
    table[2] = {**table[2], "india": "no"}
    fewer, _ = decisions_of(rows, lookup_of(*table))
    assert (fewer["status"] == "included").sum() == 4 and fewer.at["P3", "reason"] == "not_india"


def test_routed_papers_sees_a_paper_the_table_unblocks():
    row = paper_row("P1", india="", multi_country="yes")                           # multi-country with no answer on separability: the rule routes it
    assert rec.routed_papers(frame([row]), None) == set()                         # the rule cannot run, so it routes nothing
    assert rec.routed_papers(frame([row]), lookup_of(entry("P1", "nlm_mesh"))) == {"P1"}


def test_the_basis_reaches_the_records_file_and_a_reader_answer_is_marked_reader(tmp_path):
    agreed = [paper_row("pmid:1"), assoc_row("pmid:1", "DDT"), paper_row("pmid:2", india=""), assoc_row("pmid:2", "endosulfan"),
              paper_row("pmid:3", india=""), assoc_row("pmid:3", "malathion", group="parkinson", outcome_text="PD")]
    root = make_root(tmp_path, agreed=agreed)
    table_of(entry("pmid:2", "nlm_mesh"), entry("pmid:3", "affiliation_only")).to_csv(root / "data" / "extraction" / "india_basis.csv", index=False)
    summary = rec.build(root)
    records = pd.read_csv(root / "data" / "extraction" / "records.csv", dtype=str, keep_default_na=False)
    assert "india_basis" in rec.RECORD_FILE_COLUMNS and "india_basis" in records.columns
    assert dict(zip(records["paper"], records["india_basis"])) == {"pmid:1": "reader", "pmid:2": "nlm_mesh", "pmid:3": "affiliation_only"}
    assert summary["records"] == 3 and summary["included_papers"] == 3
    without = records[records["india_basis"] != "affiliation_only"]                # what the sensitivity analysis needs to be able to do
    assert len(without) == 2


def test_build_refuses_an_uncovered_blank_a_stale_row_and_an_invalid_table(tmp_path):
    agreed = [paper_row("pmid:1"), assoc_row("pmid:1"), paper_row("pmid:2", india=""), assoc_row("pmid:2", "endosulfan")]
    root = make_root(tmp_path / "a", agreed=agreed)
    table_of(entry("pmid:1", "nlm_mesh")).to_csv(root / "data" / "extraction" / "india_basis.csv", index=False)
    message = build_failure(root)
    assert "pmid:2: coded include with an empty india" in message and "pmid:1: india_basis.csv has a row but the reader answered" in message
    assert not (root / "data" / "extraction" / "records.csv").exists()
    bad = make_root(tmp_path / "b", agreed=agreed)
    table_of(entry("pmid:2", "address")).to_csv(bad / "data" / "extraction" / "india_basis.csv", index=False)
    assert "india_basis: india_basis.csv: pmid:2: basis 'address'" in build_failure(bad)


def test_with_no_table_file_the_reconcile_step_behaves_as_before_and_marks_every_paper_reader(tmp_path):
    root = make_root(tmp_path, agreed=[paper_row("pmid:1"), assoc_row("pmid:1")])
    rec.build(root)
    records = pd.read_csv(root / "data" / "extraction" / "records.csv", dtype=str, keep_default_na=False)
    assert set(records["india_basis"]) == {"reader"}


# ---- layer 1: the build script ----------------------------------------------------------------------------------------

def test_the_two_full_text_papers_get_the_string_test_and_an_abstract_only_paper_never_does():
    blocked = pd.DataFrame([{"paper": "pmid:1", "fulltext_status": "full"}, {"paper": "pmid:2", "fulltext_status": "abstract_only"}])
    records = {"1": {"title": "t", "abstract": "a", "mesh": [], "mesh_india": False}, "2": {"title": "t", "abstract": "a", "mesh": [], "mesh_india": False}}
    seen = []

    def text_of(paper):
        seen.append(paper)
        return "pesticide workers in Kerala"

    table = build17.build_table(blocked, records, TERMS, text_of, "2026-12-19")
    assert seen == ["pmid:1"]
    assert table.set_index("paper")["basis"].to_dict() == {"pmid:1": "fulltext", "pmid:2": "affiliation_only"}
    with pytest.raises(ValueError, match="PubMed returned no record"):
        build17.build_table(blocked, {"1": records["1"]}, TERMS, text_of, "2026-12-19")


def test_blocked_papers_are_the_include_coded_papers_with_an_empty_india_and_no_others():
    rows = frame([paper_row("A", india=""), paper_row("B", india="", eligibility="exclude", reason="review"), paper_row("C", india="yes"),
                  paper_row("D", india="no", eligibility="exclude", reason="not_india"), paper_row("E", india=" "), assoc_row("A"), assoc_row("C")])
    assert list(build17.blocked_papers(rows)["paper"]) == ["A", "E"]


def test_the_resolution_refuses_a_blocked_paper_the_table_does_not_cover():
    rows = frame([paper_row("A", india=""), assoc_row("A"), paper_row("B", india=""), assoc_row("B")])
    table = table_of(entry("A", "nlm_mesh"))
    with pytest.raises(ValueError, match="the rule still cannot run on: B"):
        build17.resolution(rows, set(), {"A": "agreed", "B": "agreed"}, table)
    out = build17.resolution(rows, set(), {"A": "agreed", "B": "agreed"}, table_of(entry("A", "nlm_mesh"), entry("B", "affiliation_only")))
    assert out[["paper", "basis", "rule_india", "status"]].values.tolist() == [["A", "nlm_mesh", "yes", "included"], ["B", "affiliation_only", "yes", "included"]]
    rows3 = frame([paper_row("A", india=""), assoc_row("A"), paper_row("C", india=""), assoc_row("C")])
    no = build17.resolution(rows3, set(), {"A": "agreed", "C": "agreed"}, table_of(entry("A", "nlm_mesh"), {**entry("C", "nlm_mesh"), "india": "no"}))
    assert no[["paper", "table_india", "rule_india", "status", "reason"]].values.tolist() == [["A", "yes", "yes", "included", "include"], ["C", "no", "no", "excluded", "not_india"]]


def test_pubmed_is_asked_once_by_bare_pmid_with_the_contact_free_client_and_then_the_file_is_read(tmp_path, monkeypatch):
    calls = []

    def fake_get(url, raw=False, **kwargs):
        calls.append((url, raw))
        return b"<PubmedArticleSet/>"

    monkeypatch.setattr(build17, "http_get", fake_get)
    assert build17.pubmed_file(tmp_path, ["pmid:11", "pmid:22"]) == b"<PubmedArticleSet/>"
    assert len(calls) == 1 and calls[0][1] is True and calls[0][0].endswith("efetch.fcgi?db=pubmed&retmode=xml&id=11,22")
    assert build17.pubmed_file(tmp_path, ["pmid:11", "pmid:22"]) == b"<PubmedArticleSet/>" and len(calls) == 1        # the saved file is read, not asked for again
    assert len(list((tmp_path / "data_raw" / "india_basis").glob("pubmed_efetch_*.xml"))) == 1
    with pytest.raises(ValueError, match="no PMID"):
        build17.pubmed_file(tmp_path / "other", ["doi:10.1/x"])


def test_check_included_set_refuses_a_committed_file_that_disagrees_with_the_raw_rows(tmp_path):
    (tmp_path / "outputs").mkdir()
    rows = frame([paper_row("P1"), assoc_row("P1"), paper_row("P2", eligibility="exclude", reason="review")])
    pd.DataFrame({"paper": ["P1", "P2"], "eligibility": ["include", "exclude"]}).to_csv(tmp_path / "outputs" / "included_set.csv", index=False)
    build17.check_included_set(rows, tmp_path)
    pd.DataFrame({"paper": ["P1", "P2"], "eligibility": ["include", "include"]}).to_csv(tmp_path / "outputs" / "included_set.csv", index=False)
    with pytest.raises(ValueError, match="does not agree"):
        build17.check_included_set(rows, tmp_path)


# ---- layer 2: the committed files, on a clean checkout ----------------------------------------------------------------

def committed_table():
    return indiabasis.read_table(TABLE_FILE, TERMS)                                # strict: the vocabulary, india-from-basis and the evidence are all enforced


def resolution():
    return pd.read_csv(RESOLUTION_FILE, dtype=str, keep_default_na=False)


def included_set():
    return pd.read_csv(ROOT / "outputs" / "included_set.csv", dtype=str, keep_default_na=False)


def test_the_committed_table_is_valid_and_has_exactly_the_34_papers_split_6_and_28():
    table = committed_table()
    assert len(table) == 34 and table["paper"].is_unique
    assert table["basis"].value_counts().to_dict() == {"affiliation_only": 28, "nlm_mesh": 5, "paper_text": 1}
    assert (table["basis"].isin(indiabasis.EVIDENCE_BASES)).sum() == 6 and (table["basis"] == "affiliation_only").sum() == 28
    assert set(table["checked_on"]) == {"2026-12-19"}
    assert (table.loc[table["basis"] == "nlm_mesh", "evidence"] == "India").all() and table.loc[table["basis"] == "paper_text", "evidence"].tolist() == ["India"]


def test_the_two_papers_with_a_held_full_text_that_name_no_india_term_stay_affiliation_only():
    table = committed_table().set_index("paper")
    assert table.at["pmid:36584091", "basis"] == "affiliation_only" and table.at["pmid:29576811", "basis"] == "affiliation_only"
    assert table.at["pmid:29576811", "evidence"] == ""                              # `Goa` in "goal" is not an India mention
    assert table.at["pmid:25759745", "basis"] == "paper_text"
    assert sorted(table.index[table["basis"] == "nlm_mesh"]) == sorted(["pmid:1679651", "pmid:16887377", "pmid:17984143", "pmid:21787695", "pmid:7251184"])


def test_every_table_paper_is_an_included_paper_of_the_study_and_no_title_or_text_is_stored():
    included = set(included_set().loc[lambda t: t["eligibility"] == "include", "paper"])
    table = committed_table()
    assert set(table["paper"]) <= included and len(included) == 127          # 129 when the table was built; the targeted round (DEV-21) excluded two, neither in the table
    assert table.shape[1] == 5 and set(table["evidence"]) <= {"", "India"}          # a term or a descriptor name, never a sentence


def test_the_resolution_file_agrees_with_the_table_paper_by_paper():
    table, out = committed_table(), resolution()
    assert list(out.columns) == build17.RESOLUTION_COLUMNS and len(out) == 34
    assert list(out["paper"]) == list(table["paper"])
    assert list(out["basis"]) == list(table["basis"]) and list(out["table_india"]) == list(table["india"])
    assert list(out["rule_india"]) == [indiabasis.india_for_rule(v) for v in table["india"]]
    assert set(out["status"]) == {"included"} and set(out["reason"]) == {"include"} and set(out["decided_by"]) == {"rule", "adjudicator"}
    assert out["decided_by"].value_counts().to_dict() == {"rule": 31, "adjudicator": 3}


def test_the_resolution_file_holds_the_abstract_only_and_full_text_split_the_prose_states():
    out = resolution()
    split = out.groupby(["basis", "fulltext_status"]).size().to_dict()
    assert split == {("affiliation_only", "abstract_only"): 26, ("affiliation_only", "full"): 2, ("nlm_mesh", "abstract_only"): 5, ("paper_text", "full"): 1}
    assert out["fulltext_status"].value_counts().to_dict() == {"abstract_only": 31, "full": 3}
    assert set(out["route"]) == {"adjudicated"}


def test_the_figures_deviations_states_are_the_figures_of_the_committed_table():
    table, included = committed_table(), included_set()
    n_affiliation, n_included = int((table["basis"] == "affiliation_only").sum()), int((included["eligibility"] == "include").sum())
    row = next(line for line in DOC.splitlines() if line.startswith("| DEV-17 |"))
    assert re.search(r"the other 34 \((\d+) abstract-only, (\d+) full text\)", row).groups() == ("31", "3")
    assert "**6 of the 34 carry India in the paper's own words or in NLM's indexing**" in row and f"**{n_affiliation} rest on author affiliation alone**" in row
    figure = r"(\d+) of the (\d+) included papers rest on author affiliation alone"
    marker = "**20 December 2026 (DEV-22): the included set is now 127.**"
    head, *addenda = DOC.split(marker)
    assert len(addenda) == 4, "one addendum each in DEV-14, DEV-15, DEV-17 and DEV-19 (Task 26)"
    # the two papers the targeted round (DEV-21) excluded, neither in the table: the numerator stands and only the denominator moves (129 -> 127)
    left = ("pmid:23543683", "pmid:29450776")
    assert set(left) <= set(included.loc[included["eligibility"] == "exclude", "paper"]) and not set(left) & set(table["paper"])
    # every statement written on 18-19 December (DEV-14, DEV-15, DEV-17) is the table's count over the 129 included when it was made, and is left as written ...
    historical = [tuple(int(x) for x in m.groups()) for m in re.finditer(figure, head)]
    assert historical and set(historical) == {(n_affiliation, n_included + len(left))}
    # ... and each dated addendum states it over the 127 the included set now holds
    stated = [tuple(int(x) for x in m.groups()) for m in re.finditer(figure, "".join(addenda))]
    assert len(stated) >= 3 and set(stated) == {(n_affiliation, n_included)}
    assert "26 abstract-only, 2 full text" in row and "5 by the `India` MeSH descriptor" in row and "A first pass that matched the terms as substrings counted 7 and 27" in row


def test_deviations_states_the_direction_and_that_affiliation_only_papers_are_included_with_a_basis_flag():
    row = next(line for line in DOC.splitlines() if line.startswith("| DEV-17 |"))
    assert "ZERO included Indian studies, so a paper wrongly included LOWERS that count, which is the direction that favours the study's own hypothesis" in row
    assert "`affiliation_only` papers are INCLUDED in the primary analysis" in row and "`india_basis`" in row and "does not compute that sensitivity analysis" in row
    assert "A reader's own non-empty answer always wins and is never overwritten, a reader's `no` included" in row
    assert "`docs/EXTRACTION_FORM.md` gives `india` only" in row and "`comparison` an explicit `unclear`" in row


def test_the_extraction_form_is_unchanged_and_still_gives_india_only_yes_or_no():
    form = (ROOT / "docs" / "EXTRACTION_FORM.md").read_text(encoding="utf-8").splitlines()
    assert any("india" in line and "yes / no" in line for line in form) and any("comparison" in line and "unclear" in line for line in form)


# ---- layer 3: recomputed from the raw files (skipped on a clean checkout; layer 2 pins the same figures) -------------------

@needs_raw
def test_the_included_set_agrees_with_the_raw_files_over_both_routes_and_the_blocked_set_is_the_34():
    rows, adjudicated, route = build17.merged_rows(ROOT)
    build17.check_included_set(rows, ROOT)                                          # 127 includes (129 before DEV-21), paper by paper, from both routes
    papers = rows[rows["row_type"] == "paper"]
    assert len(papers) == 199 and int((papers["eligibility"].str.strip() == "include").sum()) == 127
    assert int(papers["india"].map(indiabasis.is_empty).sum()) == 72
    blocked = build17.blocked_papers(rows)
    assert list(blocked["paper"]) == list(committed_table()["paper"]) and len(blocked) == 34
    excluded_blank = papers[papers["india"].map(indiabasis.is_empty) & (papers["eligibility"].str.strip() == "exclude")]
    assert len(excluded_blank) == 38 and set(excluded_blank["reason"].str.strip()) <= set(rec.EXCLUSION_CODES)


@needs_raw
def test_the_rule_cannot_decide_the_34_without_the_table_and_includes_all_34_with_it():
    rows, adjudicated, route = build17.merged_rows(ROOT)
    table = committed_table()
    problems = []
    rec.paper_decisions(rows, adjudicated, problems, None)
    assert sum("india must be yes or no" in p for p in problems) == 34
    problems, lookup = [], indiabasis.as_lookup(table)
    decisions = rec.paper_decisions(rows, adjudicated, problems, lookup).set_index("paper")
    assert not any("india must be yes or no" in p for p in problems)
    assert (decisions.loc[list(table["paper"]), "status"] == "included").all()
    flipped = indiabasis.as_lookup(table.assign(india=["no" if p == "pmid:1679651" else v for p, v in zip(table["paper"], table["india"])]))
    after = rec.paper_decisions(rows, adjudicated, [], flipped).set_index("paper")
    assert (after.loc[list(table["paper"]), "status"] == "included").sum() == 33 and after.at["pmid:1679651", "reason"] == "not_india"


@needs_raw
def test_no_reader_answer_of_the_199_papers_is_changed_even_by_a_table_that_says_no_for_every_paper():
    rows, _, _ = build17.merged_rows(ROOT)
    hostile = indiabasis.as_lookup(pd.DataFrame([{**entry(p, "nlm_mesh"), "india": "no"} for p in rows["paper"].unique()]))
    papers = rows[rows["row_type"] == "paper"].to_dict("records")
    kept = [r for r in papers if not indiabasis.is_empty(r["india"])]
    assert len(kept) == 127
    for row in kept:
        assert indiabasis.resolve_row(row, hostile) == (row, indiabasis.READER)


@needs_raw
def test_the_committed_resolution_file_is_what_the_rule_does_now():
    rows, adjudicated, route = build17.merged_rows(ROOT)
    recomputed = build17.resolution(rows, adjudicated, route, committed_table())
    pd.testing.assert_frame_equal(recomputed.reset_index(drop=True), resolution(), check_dtype=False)


PUBMED = sorted((ROOT / "data_raw" / "india_basis").glob("pubmed_efetch_*.xml")) if (ROOT / "data_raw" / "india_basis").is_dir() else []


@needs_raw
@pytest.mark.skipif(not PUBMED, reason="needs the PubMed efetch file under data_raw/india_basis/ (git-ignored)")
def test_the_table_is_what_the_pubmed_record_and_the_stored_full_text_give():
    rows, _, _ = build17.merged_rows(ROOT)
    blocked = build17.blocked_papers(rows)
    records = indiabasis.pubmed_records(PUBMED[-1].read_bytes())
    rebuilt = build17.build_table(blocked, records, TERMS, lambda p: (ROOT / "data_raw" / "fulltext" / "text" / f"{p.replace(':', '_')}.txt").read_text(encoding="utf-8"),
                                  "2026-12-19")
    pd.testing.assert_frame_equal(rebuilt, committed_table(), check_dtype=False)


def scratch_root(tmp_path):
    """A throwaway root holding copies of what `build17.build` reads, so that a build writes ONLY under tmp_path. No test may write a tracked file under ROOT:
    a restore in `finally` does not run when a test run is killed, and it races any parallel run."""
    import shutil
    (tmp_path / "data_raw/extraction/reread_02").mkdir(parents=True)
    shutil.copy2(ROOT / "data_raw/extraction/reread_02/readers.json", tmp_path / "data_raw/extraction/reread_02/readers.json")      # a round is checked against its readers.json
    for rel in ("data_raw/extraction/adjudication/returned", "data_raw/extraction/reread/adjudication", "data_raw/extraction/reread_02/adjudication", "data_raw/india_basis", "data_raw/fulltext/text"):
        shutil.copytree(ROOT / rel, tmp_path / rel)
    for rel in ("data/extraction/agreed.csv", "data/search/evidence_map.yaml", "outputs/included_set.csv"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, tmp_path / rel)
    return tmp_path


def tracked_bytes():
    return {f: f.read_bytes() for f in (TABLE_FILE, RESOLUTION_FILE)}


@needs_raw
@pytest.mark.skipif(not PUBMED, reason="needs the PubMed efetch file under data_raw/india_basis/ (git-ignored)")
def test_rerunning_the_build_in_a_scratch_root_reproduces_both_committed_files_and_touches_no_tracked_file(tmp_path):
    before = tracked_bytes()
    root = scratch_root(tmp_path)
    build17.build(root, checked_on="2026-12-19")
    unix = lambda blob: blob.replace(b"\r\n", b"\n")      # a Windows checkout holds CRLF where the build writes LF: no other normalisation
    assert unix((root / indiabasis.TABLE_PATH).read_bytes()) == unix(before[TABLE_FILE])
    assert unix((root / build17.RESOLUTION).read_bytes()) == unix(before[RESOLUTION_FILE])
    assert tracked_bytes() == before


@needs_raw
@pytest.mark.skipif(not PUBMED, reason="needs the PubMed efetch file under data_raw/india_basis/ (git-ignored)")
def test_the_build_stamps_the_date_it_is_given_and_today_when_it_is_given_none(tmp_path):
    import datetime
    before = tracked_bytes()
    root = scratch_root(tmp_path)
    build17.build(root, checked_on="2020-01-02")
    given = set(pd.read_csv(root / indiabasis.TABLE_PATH, dtype=str)["checked_on"])
    build17.build(root)
    default = set(pd.read_csv(root / indiabasis.TABLE_PATH, dtype=str)["checked_on"])
    assert given == {"2020-01-02"} and default == {datetime.date.today().isoformat()}
    assert tracked_bytes() == before


def test_no_test_of_this_task_writes_a_tracked_file_under_root():
    """The guard for I-1, on every checkout: the test modules of Task 20 contain no write to TABLE_FILE, RESOLUTION_FILE or a path under ROOT, and no
    build called with the real root (a build writes the files under the root it is given)."""
    for name in ("test_india_basis.py", "test_licence_relabel.py"):
        text = (ROOT / "tests" / name).read_text(encoding="utf-8")
        assert "build17.build(" + "ROOT" not in text and "write_bytes(" + "data)" not in text, name
        assert not re.search(r"(TABLE_FILE|RESOLUTION_FILE|ROOT\s*/[^\n]*)\.(write_bytes|write_text|unlink)\(", text), name
        assert not re.search(r"\.to_csv\((TABLE_FILE|RESOLUTION_FILE|ROOT)", text), name


def test_the_country_paragraph_no_longer_says_the_per_paper_layer_is_a_later_task_without_saying_it_is_superseded():
    claim = "until it exists this number is stated here"
    assert DOC.count(claim) == 1
    at = DOC.index(claim)
    assert "Superseded 19 December 2026, Task 20, DEV-17" in DOC[at:at + 400]
