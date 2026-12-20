"""Phase 2, Task 10: the study-level record table (src/09_reconcile.py) and the population map (src/08_population_map.py)."""
import csv
import importlib
from pathlib import Path

import pandas as pd
import pytest

from pem import eligibilityoverride as eo
from pem.check import AUTHOR_FIELD_COLUMNS, author_key
from pem.evidence import EXTRACT_COLUMNS
from pem.linkage import RECORD_COLUMNS, register_to_studies

rec = importlib.import_module("09_reconcile")
pm_mod = importlib.import_module("08_population_map")
eb = importlib.import_module("07_extract_batches")


# ---- test material ---------------------------------------------------------------------------------------------------

def make_row(**values):
    return {c: values.get(c, "") for c in EXTRACT_COLUMNS}


def paper_row(paper, status="full", **values):
    defaults = dict(language="English", report_type="full_paper", fulltext_status=status, population=f"Pop {paper}", india="yes",
                    diaspora="no", human="yes", review="no", multi_country="no", design="case-control",
                    design_group="case_control", comparison="yes", state="Kerala", period="2008", n_total="200",
                    exposure="sprayers", exposure_route="occupational", exposure_method="questionnaire", outcome="leukaemia",
                    layer="main", eligibility="include", reason="include", rob_confounding="probably_low",
                    rob_exposure="probably_low", rob_outcome="probably_low")
    if status == "abstract_only":
        defaults.update(rob_confounding="", rob_exposure="", rob_outcome="")
    return make_row(paper=paper, row_type="paper", **{**defaults, **values})


def assoc_row(paper, pesticide="DDT", group="haem_cancer", **values):
    defaults = dict(level="molecule", outcome_text="leukaemia", effect_measure="OR", estimate="2.1", ci_low="1.1", ci_high="3.4",
                    direction="positive", direction_rule="interval")
    return make_row(paper=paper, row_type="association", pesticide_as_named=pesticide, outcome_group=group,
                    **{**defaults, **values})


def frame(rows):
    return pd.DataFrame(rows, columns=EXTRACT_COLUMNS).astype(str)


def pmap(*labels):
    """A population map in which each label is its own population."""
    return pd.DataFrame({"label": list(labels), "population_id": list(labels), "reason": ""})


def one_study(rows, *labels, **kwargs):
    labels = labels or tuple(dict.fromkeys(r["population"] for r in rows if r["row_type"] == "paper"))
    return rec.reconcile_studies(frame(rows), pmap(*labels), **kwargs)


def problems_of(rows, population_map=None, **kwargs):
    labels = tuple(dict.fromkeys(r["population"] for r in rows if r["row_type"] == "paper"))
    with pytest.raises(ValueError) as err:
        rec.reconcile_studies(frame(rows), population_map if population_map is not None else pmap(*labels), **kwargs)
    return str(err.value)


# ---- the brief's tests -----------------------------------------------------------------------------------------------

def test_link_reports_runs_on_the_reconciled_labels_not_the_raw_ones():
    # two papers whose labels differ in wording but share a population_id are one study
    rows = [paper_row("P001", population="Panda Kerala 2008"), assoc_row("P001"),
            paper_row("P002", population="Panda et al. Kerala, 2008-10", report_type="short_report"),
            assoc_row("P002", "endosulfan", "parkinson", outcome_text="PD")]
    shared = pd.DataFrame({"label": ["Panda Kerala 2008", "Panda et al. Kerala, 2008-10"], "population_id": ["G1", "G1"],
                           "reason": ["same cohort", "same cohort"]})
    assert rec.reconcile_studies(frame(rows), shared)["study_id"].nunique() == 1
    apart = pd.DataFrame({"label": shared["label"], "population_id": ["G1", "G2"], "reason": ""})
    assert rec.reconcile_studies(frame(rows), apart)["study_id"].nunique() == 2


def test_a_molecule_named_only_in_a_non_primary_report_still_counts_for_the_study():
    rows = [paper_row("P001", population="A"), assoc_row("P001", "endosulfan"),
            paper_row("P002", population="B", report_type="short_report"), assoc_row("P002", "DDT")]
    shared = pd.DataFrame({"label": ["A", "B"], "population_id": ["G1", "G1"], "reason": ["x", "x"]})
    records = rec.reconcile_studies(frame(rows), shared)
    assert "ddt" in set(records["active"]) and "endosulfan" in set(records["active"])
    assert records["study_id"].nunique() == 1
    assert records.set_index("active").loc["ddt", "paper"] == "P002"      # the record keeps the report it came from


def test_the_code_overwrites_whatever_level_the_reader_wrote():
    records = one_study([paper_row("P001"), assoc_row("P001", "DDT", level="class")])
    assert records.loc[0, "level"] == "molecule" and records.loc[0, "active"] == "ddt" and records.loc[0, "cls"] == "organochlorine"
    records = one_study([paper_row("P001"), assoc_row("P001", "organochlorines", level="molecule")])
    assert records.loc[0, "level"] == "class" and records.loc[0, "active"] == "" and records.loc[0, "cls"] == "organochlorine"
    records = one_study([paper_row("P001"), assoc_row("P001", "pesticides", level="molecule")])
    assert records.loc[0, "level"] == "unspecified"


def test_an_unresolved_name_is_left_for_adjudication_and_never_guessed():
    records = one_study([paper_row("P001"), assoc_row("P001", "Fictional Trade Name XZ-9", level="molecule")])
    assert records.loc[0, "active"] == "unresolved"
    assert records.loc[0, "level"] == "unresolved" and records.loc[0, "cls"] == ""


# ---- an unresolved record is never a molecule-level study ------------------------------------------------------------

def test_an_unresolved_record_never_reaches_the_molecule_level_counts():
    records = one_study([paper_row("P001"), assoc_row("P001", "Fictional Trade Name XZ-9"), assoc_row("P001", "DDT", "parkinson")])
    # the linkage code refuses a frame that still holds an unresolved row: it cannot be counted until adjudication has placed it
    with pytest.raises(ValueError, match="level"):
        register_to_studies(records, pd.DataFrame({"active": ["ddt"], "tier": ["3"], "cls": ["organochlorine"]}))
    # and once it is set aside, only the resolved record counts, for ddt and for nobody else
    resolved = records[records["level"] != "unresolved"]
    table = register_to_studies(resolved, pd.DataFrame({"active": ["ddt"], "tier": ["3"], "cls": ["organochlorine"]}))
    assert table.loc[0, "n_molecule_studies"] == 1


def test_the_record_check_refuses_a_molecule_level_record_with_no_real_active():
    good = one_study([paper_row("P001"), assoc_row("P001", "DDT")])
    rec.check_records(good)                                              # a good frame passes
    for bad_active in ("unresolved", ""):
        bad = good.assign(active=bad_active)
        with pytest.raises(ValueError, match="molecule-level"):
            rec.check_records(bad)
    unresolved = one_study([paper_row("P001"), assoc_row("P001", "Fictional Trade Name XZ-9")])
    rec.check_records(unresolved)
    with pytest.raises(ValueError, match="unresolved"):
        rec.check_records(unresolved.assign(active=""))                  # an unresolved row must say so in `active`
    with pytest.raises(ValueError, match="unresolved"):
        rec.check_records(unresolved.assign(level="molecule"))           # and may not be called a molecule


def test_the_unresolved_rows_are_listed_for_the_adjudicator():
    rows = [paper_row("P001"), assoc_row("P001", "Fictional Trade Name XZ-9"), assoc_row("P001", "DDT", "parkinson")]
    tables = rec.build_tables(frame(rows), pmap("Pop P001"))
    assert list(tables.unresolved["pesticide_as_named"]) == ["Fictional Trade Name XZ-9"]
    assert tables.counts["unresolved_rows"] == 1


def test_an_adjudicated_unresolved_name_ends_at_class_or_unspecified_and_is_counted():
    rows = [paper_row("P001"), assoc_row("P001", "Fictional Trade Name XZ-9"), assoc_row("P001", "Other Brand 7", "parkinson")]
    settle = pd.DataFrame({"paper": ["P001", "P001"], "pesticide_as_named": ["Fictional Trade Name XZ-9", "Other Brand 7"],
                           "level": ["class", "unspecified"], "cls": ["organophosphate", ""], "reason": ["label says OP", "not stated"]})
    tables = rec.build_tables(frame(rows), pmap("Pop P001"), settlements=settle)
    by = tables.records.set_index("pesticide_as_named")
    assert (by.loc["Fictional Trade Name XZ-9", "level"], by.loc["Fictional Trade Name XZ-9", "cls"]) == ("class", "organophosphate")
    assert by.loc["Other Brand 7", "level"] == "unspecified" and by.loc["Other Brand 7", "active"] == ""
    assert (tables.counts["settled_to_class"], tables.counts["settled_to_unspecified"], tables.counts["unresolved_rows"]) == (1, 1, 0)


def test_a_settlement_may_not_override_a_name_the_tables_resolve_nor_name_a_row_that_is_not_there():
    rows = [paper_row("P001"), assoc_row("P001", "DDT")]
    over = pd.DataFrame({"paper": ["P001"], "pesticide_as_named": ["DDT"], "level": ["class"], "cls": ["organophosphate"], "reason": "x"})
    assert "resolves" in problems_of(rows, settlements=over)
    ghost = pd.DataFrame({"paper": ["P001"], "pesticide_as_named": ["No Such Row"], "level": ["unspecified"], "cls": [""], "reason": "x"})
    assert "no such" in problems_of(rows, settlements=ghost).lower()
    other = pd.DataFrame({"paper": ["P001"], "pesticide_as_named": ["DDT"], "level": ["molecule"], "cls": [""], "reason": "x"})
    rows2 = [paper_row("P001"), assoc_row("P001", "Fictional Trade Name XZ-9")]
    bad = other.assign(pesticide_as_named="Fictional Trade Name XZ-9")
    assert "alias" in problems_of(rows2, settlements=bad)                 # a molecule is settled by an alias, with a deviation entry
    hosted = bad.assign(level="class", cls="other")
    assert "other" in problems_of(rows2, settlements=hosted)


# ---- one record per study x pesticide x outcome group ----------------------------------------------------------------

def test_the_same_record_in_two_reports_is_one_record_taken_from_the_primary_report():
    rows = [paper_row("P001", population="A", report_type="conference_abstract", fulltext_status="abstract_only"),
            assoc_row("P001", "DDT", estimate="9.9", ci_low="", ci_high="", direction_rule="authors"),
            paper_row("P002", population="B"), assoc_row("P002", "DDT", estimate="2.1")]
    shared = pd.DataFrame({"label": ["A", "B"], "population_id": ["G1", "G1"], "reason": "x"})
    records = rec.reconcile_studies(frame(rows), shared)
    assert len(records) == 1 and records.loc[0, "paper"] == "P002" and records.loc[0, "estimate"] == "2.1"
    assert records.loc[0, "primary_paper"] == "P002"


def test_rows_of_one_paper_that_resolve_to_one_molecule_are_all_kept_and_counted():
    # p,p'-DDE and p,p'-DDT are two printed names for ddt: two estimates, neither of which may be dropped silently
    rows = [paper_row("P001"), assoc_row("P001", "p,p'-DDE", estimate="1.5"), assoc_row("P001", "p,p'-DDT", estimate="2.5")]
    tables = rec.build_tables(frame(rows), pmap("Pop P001"))
    assert len(tables.records) == 2 and tables.records["record_id"].is_unique
    assert tables.counts["records_sharing_a_key"] == 2
    assert tables.records["study_id"].nunique() == 1


def test_the_layer_split_of_the_records_is_counted_and_sums_to_the_records():
    # one study with a cancer record and two biomarker records (genotoxicity, cholinesterase): 1 main + 2 biomarker
    rows = [paper_row("P001"), assoc_row("P001", "DDT"), assoc_row("P001", "DDT", group="genotoxicity", outcome_text="comet assay"),
            assoc_row("P001", "malathion", group="cholinesterase", outcome_text="cholinesterase")]
    tables = rec.build_tables(frame(rows), pmap("Pop P001"))
    assert tables.counts["records"] == 3 and tables.counts["records_main_layer"] == 1 and tables.counts["records_biomarker_layer"] == 2
    assert tables.counts["records_main_layer"] + tables.counts["records_biomarker_layer"] == tables.counts["records"]


def test_the_report_that_supplies_a_record_is_the_best_ranked_one_that_has_it():
    rows = [paper_row("P001", population="A", report_type="conference_abstract", fulltext_status="abstract_only"),
            assoc_row("P001", "DDT", ci_low="", ci_high="", direction_rule="authors", estimate="", effect_measure="none"),
            paper_row("P002", population="B", report_type="short_report"), assoc_row("P002", "DDT", estimate="3.0"),
            paper_row("P003", population="C", report_type="full_paper"), assoc_row("P003", "DDT", "parkinson", estimate="4.0")]
    shared = pd.DataFrame({"label": ["A", "B", "C"], "population_id": ["G1"] * 3, "reason": "x"})
    records = rec.reconcile_studies(frame(rows), shared).set_index("outcome_group")
    assert records.loc["haem_cancer", "paper"] == "P002"                  # the short report outranks the conference abstract
    assert records.loc["parkinson", "paper"] == "P003"


# ---- the three layers' risk of bias, and the fields later tasks read -------------------------------------------------

def test_the_risk_of_bias_tier_follows_the_report_and_the_layer_of_the_record():
    rows = [paper_row("P001"), assoc_row("P001", "DDT"),
            assoc_row("P001", "DDT", "genotoxicity", outcome_text="micronuclei"),
            paper_row("P002", status="abstract_only"), assoc_row("P002", "endosulfan"),
            paper_row("P003", rob_confounding="definitely_high"), assoc_row("P003", "malathion"),
            paper_row("P004", rob_exposure="probably_high"), assoc_row("P004", "chlorpyrifos")]
    records = one_study(rows).set_index(["paper", "outcome_group"])
    assert records.loc[("P001", "haem_cancer"), "rob_tier"] == "1"
    assert records.loc[("P001", "genotoxicity"), "layer"] == "biomarker" and records.loc[("P001", "genotoxicity"), "rob_tier"] == "checklist"
    assert records.loc[("P002", "haem_cancer"), "rob_tier"] == "not_assessable"
    assert records.loc[("P003", "haem_cancer"), "rob_tier"] == "3"          # one definitely-high key domain
    assert records.loc[("P004", "haem_cancer"), "rob_tier"] == "2"          # one probably-high key domain


def test_a_full_text_main_layer_paper_without_ratings_is_refused_not_rated():
    text = problems_of([paper_row("P001", rob_outcome=""), assoc_row("P001")])
    assert "P001" in text and "rob" in text.lower()


def test_records_carry_the_fields_the_table_and_the_author_check_read():
    rows = [paper_row("P001", state="Kerala; Karnataka", n_total="312", language="Hindi"), assoc_row("P001", "DDT")]
    records = one_study(rows)
    assert list(records.columns[:len(RECORD_COLUMNS)]) == RECORD_COLUMNS
    for column in ("record_id", "paper", "state", "period", "exposure_route", "exposure_method", "n_participants", "population",
                   "fulltext_status", "language", "direction_rule", *AUTHOR_FIELD_COLUMNS.values()):
        assert column in records.columns, column
    assert records.loc[0, "n_participants"] == "312" and records.loc[0, "state"] == "Kerala; Karnataka"
    assert records.loc[0, "population"] == "Pop P001"          # the reader's label; population_id carries the reconciled one
    assert len(author_key(records)) == 1                        # Task 13 builds its key from this very frame


# ---- which papers are studies ----------------------------------------------------------------------------------------

def test_the_rule_decides_and_a_paper_it_excludes_has_no_records_and_is_listed_as_an_exclusion():
    rows = [paper_row("P001", human="no", eligibility="include"), assoc_row("P001"),
            paper_row("P002"), assoc_row("P002", "endosulfan")]
    tables = rec.build_tables(frame(rows), pmap("Pop P001", "Pop P002"))
    assert list(tables.records["paper"]) == ["P002"]
    status = tables.status.set_index("paper")
    assert (status.loc["P001", "status"], status.loc["P001", "reason"]) == ("excluded", "animal_or_in_vitro")
    assert list(tables.exclusions["paper"]) == ["P001"] and set(tables.exclusions["stage"]) == {"full_text"}
    assert list(tables.exclusions.columns) == ["paper", "stage", "reason", "matched_phrase"]


def test_a_reader_text_code_stands_without_the_rule():
    rows = [paper_row("P001", eligibility="exclude", reason="duplicate_text", human="yes"), paper_row("P002"), assoc_row("P002")]
    tables = rec.build_tables(frame(rows), pmap("Pop P002"))
    assert tables.status.set_index("paper").loc["P001", "reason"] == "duplicate_text"
    assert "P001" in set(tables.exclusions["paper"])


def test_a_paper_the_rule_routes_has_no_study_until_it_is_adjudicated():
    rows = [paper_row("P001", exposure="chronic pesticide poisoning in sprayers"), assoc_row("P001")]
    text = problems_of(rows)
    assert "P001" in text and "poisoning_to_adjudicate" in text
    tables = rec.build_tables(frame(rows), pmap("Pop P001"), adjudicated={"P001"})      # the adjudicator wrote `include`
    assert list(tables.records["paper"]) == ["P001"]
    assert tables.status.set_index("paper").loc["P001", "decided_by"] == "adjudicator"


def test_an_adjudicator_exclusion_of_a_routed_paper_needs_a_valid_code_and_keeps_the_matched_phrase():
    rows = [paper_row("P001", exposure="acute poisoning cases", eligibility="exclude", reason="acute_poisoning"), assoc_row("P001")]
    tables = rec.build_tables(frame(rows[:1]), pmap(), adjudicated={"P001"})
    assert tables.records.empty
    assert tables.exclusions.loc[0, "reason"] == "acute_poisoning" and "poisoning" in tables.exclusions.loc[0, "matched_phrase"]
    bad = [paper_row("P001", exposure="acute poisoning cases", eligibility="exclude", reason="because")]
    assert "P001" in problems_of(bad, adjudicated={"P001"})


def test_a_paper_the_rule_cannot_run_on_is_excluded_on_the_readers_coded_reason_or_refused():
    both_excluded = paper_row("P001", design_group="", eligibility="exclude", reason="not_india")
    tables = rec.build_tables(frame([both_excluded]), pmap())
    assert tables.status.set_index("paper").loc["P001", "reason"] == "not_india"
    included = paper_row("P002", design_group="", eligibility="include")
    text = problems_of([included, assoc_row("P002")])
    assert "P002" in text and "cannot run" in text
    unreasoned = paper_row("P003", design_group="", eligibility="exclude", reason="")
    assert "P003" in problems_of([unreasoned])


def test_a_paper_the_rule_keeps_but_the_readers_excluded_is_a_conflict_not_a_study():
    text = problems_of([paper_row("P001", eligibility="exclude", reason="no_comparison")])
    assert "P001" in text and "exclude" in text


def test_an_included_paper_with_no_association_row_is_refused():
    assert "P001" in problems_of([paper_row("P001")])


def test_an_outcome_group_outside_the_twelve_is_refused_not_filed_in_the_main_layer():
    text = problems_of([paper_row("P001"), assoc_row("P001", "DDT", "leukemia")])
    assert "leukemia" in text


def test_a_direction_rule_that_does_not_fit_the_row_is_refused():
    text = problems_of([paper_row("P001"), assoc_row("P001", "DDT", direction_rule="authors")])    # an interval is printed
    assert "P001" in text and "interval" in text


def test_a_retracted_paper_is_no_study_and_no_full_text_exclusion():
    rows = [paper_row("P001"), assoc_row("P001"), paper_row("P002"), assoc_row("P002", "endosulfan")]
    tables = rec.build_tables(frame(rows), pmap("Pop P001", "Pop P002"), retracted={"P001": "pubmed_type:Retracted Publication"})
    assert list(tables.records["paper"]) == ["P002"]
    status = tables.status.set_index("paper")
    assert status.loc["P001", "status"] == "retracted" and status.loc["P001", "retraction_signal"].startswith("pubmed_type")
    assert tables.exclusions.empty and tables.counts["retracted"] == 1


def test_a_label_missing_from_the_population_map_is_refused_never_linked_on_its_raw_wording():
    text = problems_of([paper_row("P001"), assoc_row("P001")], population_map=pmap("Some other label"))
    assert "Pop P001" in text and "population_map" in text


def test_reports_that_disagree_on_the_design_group_are_counted_for_the_summary():
    rows = [paper_row("P001", population="A"), assoc_row("P001"),
            paper_row("P002", population="B", design_group="cohort", design="cohort", report_type="short_report"),
            assoc_row("P002", "endosulfan")]
    shared = pd.DataFrame({"label": ["A", "B"], "population_id": ["G1", "G1"], "reason": "x"})
    tables = rec.build_tables(frame(rows), shared)
    assert tables.counts["studies_with_conflicting_design_group"] == 1


# ---- the verification corrections ------------------------------------------------------------------------------------

def correction(record_id, field, primary, decision, verifier="9.9", reason="Table 2"):
    return {"record_id": record_id, "field": field, "primary": primary, "verifier": verifier, "decision": decision, "reason": reason}


RID = "P001 | ddt | haem_cancer"


def test_a_settled_correction_replaces_the_value_and_the_interval_rule_is_checked_afterwards():
    rows = [paper_row("P001"), assoc_row("P001", "DDT")]
    fixed = pd.DataFrame([correction(RID, "estimate", "2.1", "2.4")])
    assert one_study(rows, corrections=fixed).loc[0, "estimate"] == "2.4"
    cleared = pd.DataFrame([correction(RID, "ci_low", "1.1", "none"), correction(RID, "ci_high", "3.4", "none")])
    text = problems_of(rows, corrections=cleared)          # both ends gone: `interval` is no longer right, and the code says so
    assert "interval" in text


def test_a_correction_decision_none_blanks_a_number_but_is_the_value_of_effect_measure_and_no_value_of_direction():
    # `none` is "the paper prints no value" for the numbers, and the controlled value of a paper that reports no measure (extract.md)
    rows = [paper_row("P001"), assoc_row("P001", "DDT", direction="not_reported", direction_rule="not_applicable", ci_low="", ci_high="")]
    blanked = one_study(rows, corrections=pd.DataFrame([correction(RID, "estimate", "2.1", "none")]))
    assert blanked.loc[0, "estimate"] == ""
    kept = one_study(rows, corrections=pd.DataFrame([correction(RID, "effect_measure", "OR", "None")]))
    assert kept.loc[0, "effect_measure"] == "none"                      # kept as the value, not blanked
    assert one_study(rows, corrections=pd.DataFrame([correction(RID, "effect_measure", "OR", "RR")])).loc[0, "effect_measure"] == "RR"
    text = problems_of(rows, corrections=pd.DataFrame([correction(RID, "direction", "not_reported", "none")]))
    assert "direction" in text and "none" in text


def test_a_correction_with_no_decision_is_refused_and_so_is_a_stale_or_unknown_one():
    rows = [paper_row("P001"), assoc_row("P001", "DDT")]
    rid = RID
    assert "decision" in problems_of(rows, corrections=pd.DataFrame([correction(rid, "estimate", "2.1", "")]))
    assert "stale" in problems_of(rows, corrections=pd.DataFrame([correction(rid, "estimate", "1.9", "2.4")]))
    assert "no such" in problems_of(rows, corrections=pd.DataFrame([correction("P009 | ddt | haem_cancer", "estimate", "2.1", "2.4")])).lower()
    twice = pd.DataFrame([correction(rid, "estimate", "2.1", "2.4"), correction(rid, "estimate", "2.1", "2.5")])
    assert "twice" in problems_of(rows, corrections=twice)


def test_a_correction_whose_primary_differs_only_in_printing_is_not_stale():
    rows = [paper_row("P001"), assoc_row("P001", "DDT", estimate="2.10")]
    fixed = pd.DataFrame([correction(RID, "estimate", "2.1", "2.4")])
    assert one_study(rows, corrections=fixed).loc[0, "estimate"] == "2.4"


def test_a_correction_may_only_touch_a_verified_field():
    rows = [paper_row("P001"), assoc_row("P001", "DDT")]
    text = problems_of(rows, corrections=pd.DataFrame([correction(RID, "outcome_group", "haem_cancer", "parkinson")]))
    assert "outcome_group" in text


# ---- the files: what is read, what is checked, what is written ------------------------------------------------------

def write_csv(path, rows, header):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)


LOG_HEADER = ["key", "field", "pass1", "pass2", "decision", "reason"]
RETURNED = ("data_raw", "extraction", "adjudication", "returned")
REREAD = ("data_raw", "extraction", "reread", "adjudication")


def make_root(tmp_path, agreed=(), adjudicated=(), disagreements=(), unrunnable=(), log=(), retractions=None, pmap_rows=None,
              corrections=None, settlements=None, manifest_extra=(), reread=(), reread_log=(), overrides=None):
    """A repository root holding what Tasks 6, 8 and 9 leave behind, in the layout of the real study: the adjudication is the returned files of
    data_raw/extraction/adjudication/returned (rows and log) and the re-read beside them, and the papers both readers agreed on are in agreed.csv only.
    `agreed`, `adjudicated` and `reread` are lists of extraction rows (`reread` supersedes the same papers of `adjudicated`); `log` and `reread_log` are log lines;
    the manifest lists every paper in either, plus `manifest_extra`; `overrides` (rows of the eligibility-override table) is written only when given."""
    ex = tmp_path / "data" / "extraction"
    papers = {}
    for r in list(agreed) + list(adjudicated):
        if r["row_type"] == "paper":
            papers[r["paper"]] = r["fulltext_status"]
    for key, status in manifest_extra:
        papers[key] = status
    write_csv(ex / "manifest.csv", [{"key": k, "file": f"{k}.txt", "fulltext_status": s} for k, s in papers.items()], eb.MANIFEST_COLUMNS)
    write_csv(ex / "agreed.csv", list(agreed), EXTRACT_COLUMNS)
    write_csv(ex / "disagreements.csv", list(disagreements), eb.DISAGREEMENT_COLUMNS)
    write_csv(ex / "rule_unrunnable.csv", list(unrunnable), eb.UNRUNNABLE_COLUMNS)
    returned = tmp_path.joinpath(*RETURNED)
    write_csv(returned / "adj_test_rows.csv", list(adjudicated), EXTRACT_COLUMNS)      # a header-only file when nothing was adjudicated
    if log:
        write_csv(returned / "adj_test_log.csv", list(log), LOG_HEADER)
    write_csv(tmp_path.joinpath(*REREAD) / "reread_adj_rows.csv", list(reread), EXTRACT_COLUMNS)
    write_csv(tmp_path.joinpath(*REREAD) / "reread_adj_log.csv", list(reread_log), LOG_HEADER)
    if overrides is not None:
        write_csv(ex / "eligibility_overrides.csv", list(overrides), eo.TABLE_COLUMNS)
    labels = list(dict.fromkeys(r["population"] for r in list(agreed) + list(adjudicated) if r["row_type"] == "paper"))
    write_csv(ex / "population_map.csv", pmap_rows if pmap_rows is not None else
              [{"label": label, "population_id": label, "reason": ""} for label in labels], ["label", "population_id", "reason"])
    write_csv(tmp_path / "data" / "search" / "records.csv", [{"key": k, "year": "2010"} for k in papers], ["key", "year"])
    write_csv(tmp_path / "outputs" / "retractions.csv", retractions if retractions is not None else
              [{"key": k, "pmid": "", "doi": "", "verdict": "not_retracted", "checked_on": "2026-12-20", "source": "pubmed",
                "signal": "", "retry_round": "0"} for k in papers],
              ["key", "pmid", "doi", "verdict", "checked_on", "source", "signal", "retry_round"])
    if corrections is not None:
        write_csv(tmp_path / "data" / "verification" / "corrections.csv", corrections,
                  ["record_id", "field", "primary", "verifier", "decision", "reason"])
    if settlements is not None:
        write_csv(ex / "name_settlements.csv", settlements, ["paper", "pesticide_as_named", "level", "cls", "reason"])
    return tmp_path


def dispute(paper, field="estimate", pesticide="", group="", row_type="paper", p1="1", p2="2"):
    key = " | ".join(p for p in (paper, pesticide, group) if p)
    return {"key": key, "paper": paper, "pesticide_as_named": pesticide, "outcome_group": group, "row_type": row_type,
            "field": field, "pass1": p1, "pass2": p2}


def build_failure(root):
    with pytest.raises(ValueError) as err:
        rec.build(root)
    return str(err.value)


def test_the_files_are_read_the_tables_are_written_and_the_unit_of_a_record_is_the_extracted_row(tmp_path):
    agreed = [paper_row("pmid:1"), assoc_row("pmid:1", "DDT"), paper_row("pmid:2", exposure_route="residential"), assoc_row("pmid:2", "endosulfan")]
    root = make_root(tmp_path, agreed=agreed)
    summary = rec.build(root)
    ex = root / "data" / "extraction"
    records = pd.read_csv(ex / "records.csv", dtype=str, keep_default_na=False)
    assert list(records.columns[:len(RECORD_COLUMNS)]) == RECORD_COLUMNS
    assert set(records["record_id"]) == {"pmid:1 | ddt | haem_cancer", "pmid:2 | endosulfan | haem_cancer"}
    assert summary["records"] == 2 and summary["studies"] == 2
    status = pd.read_csv(ex / "paper_status.csv", dtype=str, keep_default_na=False)
    assert set(status["paper"]) == {"pmid:1", "pmid:2"} and set(status["status"]) == {"included"}
    assert list(pd.read_csv(ex / "exclusions.csv", dtype=str).columns) == ["paper", "stage", "reason", "matched_phrase"]
    assert (ex / "unresolved.csv").exists()


def test_every_manifest_paper_must_be_in_the_agreed_rows_or_the_adjudicated_rows(tmp_path):
    root = make_root(tmp_path, agreed=[paper_row("pmid:1"), assoc_row("pmid:1")], manifest_extra=[("pmid:2", "full")])
    assert "pmid:2" in build_failure(root)
    assert not (root / "data" / "extraction" / "records.csv").exists()          # nothing is written


def test_a_paper_in_the_agreed_rows_that_is_not_in_the_manifest_is_refused(tmp_path):
    root = make_root(tmp_path, agreed=[paper_row("pmid:1"), assoc_row("pmid:1"), paper_row("pmid:9"), assoc_row("pmid:9")])
    manifest = pd.read_csv(root / "data" / "extraction" / "manifest.csv", dtype=str)
    manifest[manifest["key"] != "pmid:9"].to_csv(root / "data" / "extraction" / "manifest.csv", index=False)
    assert "pmid:9" in build_failure(root)


def test_a_disputed_paper_cannot_also_be_in_the_agreed_rows(tmp_path):
    root = make_root(tmp_path, agreed=[paper_row("pmid:1"), assoc_row("pmid:1")], adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1")],
                     disagreements=[dispute("pmid:1")])
    text = build_failure(root)
    assert "pmid:1" in text and "agreed" in text


def test_a_disputed_paper_with_no_adjudicated_rows_is_refused(tmp_path):
    root = make_root(tmp_path, agreed=[paper_row("pmid:2"), assoc_row("pmid:2")], disagreements=[dispute("pmid:1")],
                     manifest_extra=[("pmid:1", "full")])
    assert "pmid:1" in build_failure(root)


def test_adjudicated_rows_for_a_paper_nobody_routed_would_silently_replace_an_agreed_reading_and_are_refused(tmp_path):
    root = make_root(tmp_path, agreed=[paper_row("pmid:1"), assoc_row("pmid:1", estimate="2.1")],
                     adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1", estimate="9.9")])
    text = build_failure(root)
    assert "pmid:1" in text


def test_a_paper_the_rule_routed_may_be_in_both_and_the_adjudicated_rows_win(tmp_path):
    routed = dict(exposure="chronic pesticide poisoning in sprayers")
    root = make_root(tmp_path, agreed=[paper_row("pmid:1", **routed), assoc_row("pmid:1", estimate="2.1")],
                     adjudicated=[paper_row("pmid:1", **routed), assoc_row("pmid:1", estimate="2.7")],
                     log=[{"key": "pmid:1 | DDT | haem_cancer", "field": "agreed:estimate", "pass1": "2.1", "pass2": "2.1", "decision": "2.7",
                           "reason": "Table 2"}])               # the change to an agreed value is in the log (fix round 2, F2)
    rec.build(root)
    records = pd.read_csv(root / "data" / "extraction" / "records.csv", dtype=str, keep_default_na=False)
    assert list(records["estimate"]) == ["2.7"]


def test_a_duplicate_text_paper_is_never_sent_to_the_adjudicator_even_if_its_wording_would_route_it(tmp_path):
    # the text is not the paper, so the rule is never consulted and routes nothing, whatever the exposure column says
    agreed = [paper_row("pmid:1", eligibility="exclude", reason="duplicate_text", exposure="acute pesticide poisoning")]
    root = make_root(tmp_path, agreed=agreed)
    rec.build(root)
    status = pd.read_csv(root / "data" / "extraction" / "paper_status.csv", dtype=str, keep_default_na=False)
    assert list(status["reason"]) == ["duplicate_text"] and list(status["status"]) == ["excluded"]
    other = make_root(tmp_path / "other", agreed=[paper_row("pmid:1", eligibility="exclude", reason="acute_poisoning", exposure="acute pesticide poisoning")])
    assert "pmid:1" in build_failure(other)          # a coded poisoning exclusion is NOT final without the adjudicator


def test_a_duplicate_text_paper_is_not_demanded_of_the_adjudicator_when_others_are_adjudicated(tmp_path):
    dup = paper_row("pmid:9", eligibility="exclude", reason="duplicate_text", exposure="acute pesticide poisoning")
    disputes = [dispute("pmid:1", "report_type", p1="full_paper", p2="short_report")]
    log = [{"key": "pmid:1", "field": "report_type", "pass1": "x", "pass2": "y", "decision": "full_paper", "reason": "r"}]
    root = make_root(tmp_path, agreed=[dup], adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1")], disagreements=disputes, log=log)
    rec.build(root)                      # the adjudicated folder exists, and holds nothing for pmid:9, which nobody needs to read again


def test_an_adjudicated_paper_replaces_all_its_agreed_rows_and_an_agreed_row_the_adjudicator_dropped_stays_dropped(tmp_path):
    routed = dict(exposure="chronic pesticide poisoning in sprayers")
    agreed = [paper_row("pmid:1", **routed), assoc_row("pmid:1", "DDT"), assoc_row("pmid:1", "endosulfan", "parkinson"),
              assoc_row("pmid:1", "malathion", "haem_cancer")]
    adjudicated = [paper_row("pmid:1", **routed), assoc_row("pmid:1", "DDT")]            # the adjudicator kept one row of three
    root = make_root(tmp_path, agreed=agreed, adjudicated=adjudicated)
    rec.build(root)
    records = pd.read_csv(root / "data" / "extraction" / "records.csv", dtype=str, keep_default_na=False)
    assert list(records["active"]) == ["ddt"]                                              # the adjudicated count, not the union


def test_rows_that_share_a_study_a_resolved_molecule_and_an_outcome_group_are_marked_so_they_cannot_be_double_counted():
    rows = [paper_row("P001"), assoc_row("P001", "p,p'-DDE", estimate="1.5"), assoc_row("P001", "p,p'-DDT", estimate="2.5"),
            assoc_row("P001", "endosulfan"), assoc_row("P001", "DDT", "parkinson")]
    records = one_study(rows).set_index("pesticide_as_named")
    assert records.loc["p,p'-DDE", "key_group"] == records.loc["p,p'-DDT", "key_group"]
    assert list(records.loc[["p,p'-DDE", "p,p'-DDT"], "key_group_size"]) == ["2", "2"]
    assert records.loc["endosulfan", "key_group_size"] == "1" and records.loc["DDT", "key_group_size"] == "1"   # another outcome group
    assert records["key_group"].nunique() == 3
    # collapsing on the marker leaves one row per key group
    assert len(records.drop_duplicates("key_group")) == 3


def test_what_the_extra_records_change_and_what_they_do_not():
    """DEV-7, checked: rows of one paper that resolve to one molecule or class change the counts of RECORDS and nothing counted as studies.

    Five kinds of twin, each in its own paper so that every arm of the linkage code is exercised: main-layer molecule twin (p,p'-DDE and
    p,p'-DDT), a twin whose two rows differ in direction (lindane positive, gamma-HCH null), a class twin (organochlorines and OCPs), a
    biomarker twin (chlorpyrifos and its metabolite TCPy on genotoxicity) and an ecological twin (TCPy and chlorpyriphos, a design the
    main counts leave out)."""
    twin = [paper_row("P001"), assoc_row("P001", "p,p'-DDE", estimate="1.5"), assoc_row("P001", "p,p'-DDT", estimate="2.5"),
            paper_row("P002", exposure_route="residential"), assoc_row("P002", "chlorpyrifos", "genotoxicity", outcome_text="micronuclei"),
            assoc_row("P002", "TCPy", "genotoxicity", outcome_text="comet assay"),
            paper_row("P003", design_group="ecological", design="ecological", comparison="yes"),
            assoc_row("P003", "TCPy", "parkinson", outcome_text="PD"), assoc_row("P003", "chlorpyriphos", "parkinson", outcome_text="PD"),
            paper_row("P004", design_group="cohort", design="cohort"),
            assoc_row("P004", "lindane", "parkinson", outcome_text="PD"),
            assoc_row("P004", "gamma-HCH", "parkinson", outcome_text="PD", estimate="1.0", ci_low="0.8", ci_high="1.3", direction="null"),
            paper_row("P005", design_group="cross_sectional", design="cross-sectional"),
            assoc_row("P005", "organochlorines", "breast_cancer", outcome_text="breast"), assoc_row("P005", "OCPs", "breast_cancer", outcome_text="breast")]
    second_of_each_twin = {("P001", "p,p'-DDE"), ("P002", "TCPy"), ("P003", "chlorpyriphos"), ("P004", "gamma-HCH"), ("P005", "OCPs")}
    one = [r for r in twin if (r["paper"], r["pesticide_as_named"]) not in second_of_each_twin]
    with_twin, collapsed = one_study(twin), one_study(one)
    assert len(with_twin) == len(collapsed) + len(second_of_each_twin)          # every twin really is an extra record
    assert set(with_twin["key_group_size"]) == {"2"} and set(collapsed["key_group_size"]) == {"1"}
    targets = pd.DataFrame({"active": ["ddt", "chlorpyrifos", "malathion", "lindane"], "tier": ["3", "3", "3", "3"],
                            "cls": ["organochlorine", "organophosphate", "organophosphate", "organochlorine"]})
    from pem import linkage
    # the fixture is not vacuous on the ecological, biomarker and class arms: each arm sees a study the others do not
    eco = linkage.ecological_coverage(with_twin, targets).set_index("active")["n_ecological_studies"]
    assert eco["chlorpyrifos"] == 1 and eco.sum() == 1                               # one ecological study, two rows for it
    head = linkage.headline(with_twin, targets)
    assert head["sensitivity_ecological"] < head["n_no_study"] and head["sensitivity_biomarker"] < head["n_no_study"]
    assert linkage.layer_overlap(with_twin) == 0 and linkage.status_shares(with_twin).shape[0] > 0
    for name in ("register_to_studies", "ecological_coverage"):
        pd.testing.assert_frame_equal(getattr(linkage, name)(with_twin, targets), getattr(linkage, name)(collapsed, targets))
    pd.testing.assert_frame_equal(linkage.status_shares(with_twin), linkage.status_shares(collapsed))
    assert linkage.headline(with_twin, targets) == linkage.headline(collapsed, targets)           # the primary measure and its three sensitivity analyses
    assert linkage.no_study_share(with_twin, targets, "3") == linkage.no_study_share(collapsed, targets, "3")
    assert linkage.layer_overlap(with_twin) == linkage.layer_overlap(collapsed)
    assert with_twin["study_id"].nunique() == collapsed["study_id"].nunique()
    census = pd.DataFrame([("ddt", "rice", "registered_with_mrl", "field_crop"), ("lindane", "rice", "registered_with_mrl", "field_crop")],
                          columns=["pesticide_key", "crop_key", "category", "stratum"])
    stub = lambda active: {"tier": "3", "basis": "x", "iarc_group": "", "epa_descriptor": "", "clp_carc": "", "clp_stot_re_ns": "",  # noqa: E731
                           "who_class": "", "ache_inhibitor": False}
    a = linkage.studies_to_register(with_twin, census, hazard=stub).set_index("active")
    b = linkage.studies_to_register(collapsed, census, hazard=stub).set_index("active")
    assert a.loc["ddt", "n_studies"] == b.loc["ddt", "n_studies"] == 1
    assert a.loc["lindane", "n_studies"] == b.loc["lindane", "n_studies"] == 1
    assert (a.loc["ddt", "n_records"], b.loc["ddt", "n_records"]) == (2, 1)                       # what changes: records, and the direction tallies
    assert a.loc["ddt", "directions"] == "positive 2" and b.loc["ddt", "directions"] == "positive 1"
    assert a.loc["lindane", "directions"] == "positive 1; null 1"                                  # a twin that differs in direction shows in the tally
    assert b.loc["lindane", "directions"] == "positive 1"


def test_the_unrunnable_list_must_agree_with_where_the_paper_went(tmp_path):
    bad = {"paper": "pmid:1", "pass1_error": "ValueError: x", "pass2_error": "ValueError: x", "eligibility1": "exclude", "reason1": "not_india",
           "eligibility2": "exclude", "reason2": "not_india", "routed": "yes"}
    root = make_root(tmp_path, agreed=[paper_row("pmid:1", design_group="", eligibility="exclude", reason="not_india")], unrunnable=[bad])
    assert "pmid:1" in build_failure(root) and "routed" in build_failure(root)
    ok = make_root(tmp_path / "ok", agreed=[paper_row("pmid:1", design_group="", eligibility="exclude", reason="not_india")],
                   unrunnable=[{**bad, "routed": "no"}])
    rec.build(ok)
    status = pd.read_csv(ok / "data" / "extraction" / "paper_status.csv", dtype=str, keep_default_na=False).set_index("paper")
    assert status.loc["pmid:1", "rule_unrunnable"] == "yes" and status.loc["pmid:1", "status"] == "excluded"


def test_the_adjudication_log_is_filtered_to_real_columns_and_the_rule_lines_are_dropped(tmp_path):
    paper = paper_row("pmid:1")
    disputes = [dispute("pmid:1", "report_type", p1="full_paper", p2="short_report"),
                dispute("pmid:1", "rule_verdict", p1="keep=True", p2="keep=False"), dispute("pmid:1", "rule:keep", p1="True", p2="False"),
                dispute("pmid:1", "rule:reason", p1="include", p2="out_of_scope_outcome")]
    log = [{"key": "pmid:1", "field": "report_type", "pass1": "full_paper", "pass2": "short_report", "decision": "full_paper", "reason": "p1"},
           {"key": "pmid:1", "field": "rule_verdict", "pass1": "a", "pass2": "b", "decision": "include", "reason": "copied"},
           {"key": "pmid:1", "field": "rule:keep", "pass1": "True", "pass2": "False", "decision": "True", "reason": "copied"},
           {"key": "pmid:1", "field": "rule:reason", "pass1": "include", "pass2": "x", "decision": "include", "reason": "copied"}]
    root = make_root(tmp_path, adjudicated=[paper, assoc_row("pmid:1")], disagreements=disputes, log=log)
    rec.build(root)
    kept = pd.read_csv(root / "data" / "extraction" / "adjudication_log.csv", dtype=str, keep_default_na=False)
    assert list(kept["field"]) == ["report_type"]
    assert set(kept["field"]) <= set(EXTRACT_COLUMNS)


def test_every_genuine_disagreement_needs_a_log_row_with_a_decision(tmp_path):
    paper = paper_row("pmid:1")
    disputes = [dispute("pmid:1", "report_type", p1="full_paper", p2="short_report")]
    root = make_root(tmp_path, adjudicated=[paper, assoc_row("pmid:1")], disagreements=disputes)
    assert "report_type" in build_failure(root)
    blank = [{"key": "pmid:1", "field": "report_type", "pass1": "x", "pass2": "y", "decision": "", "reason": "r"}]
    root2 = make_root(tmp_path / "b", adjudicated=[paper, assoc_row("pmid:1")], disagreements=disputes, log=blank)
    assert "decision" in build_failure(root2)


def test_a_log_row_for_a_field_that_is_not_an_extraction_column_is_refused(tmp_path):
    paper = paper_row("pmid:1")
    disputes = [dispute("pmid:1", "report_type", p1="full_paper", p2="short_report")]
    log = [{"key": "pmid:1", "field": "report_type", "pass1": "x", "pass2": "y", "decision": "full_paper", "reason": "r"},
           {"key": "pmid:1", "field": "mood", "pass1": "x", "pass2": "y", "decision": "z", "reason": "r"}]
    root = make_root(tmp_path, adjudicated=[paper, assoc_row("pmid:1")], disagreements=disputes, log=log)
    assert "mood" in build_failure(root)


def test_the_two_documented_extra_log_fields_are_kept_and_counted(tmp_path):
    paper = paper_row("pmid:1")
    disputes = [dispute("pmid:1", "report_type", p1="full_paper", p2="short_report")]
    log = [{"key": "pmid:1", "field": "report_type", "pass1": "x", "pass2": "y", "decision": "full_paper", "reason": "r"},
           {"key": "pmid:1 | Brand | haem_cancer", "field": "pesticide_as_named_alias", "pass1": "", "pass2": "", "decision": "endosulfan", "reason": "label"},
           {"key": "pmid:1 | DDT | haem_cancer", "field": "agreed:estimate", "pass1": "2.1", "pass2": "2.1", "decision": "2.4", "reason": "Table 2"}]
    root = make_root(tmp_path, adjudicated=[paper, assoc_row("pmid:1", estimate="2.4")], disagreements=disputes, log=log)   # the row carries the change the log records
    rec.build(root)
    kept = pd.read_csv(root / "data" / "extraction" / "adjudication_log.csv", dtype=str, keep_default_na=False)
    assert set(kept["kind"]) == {"disagreement", "alias", "agreed_changed"}


def test_the_retraction_file_must_cover_every_manifest_paper_and_a_retraction_removes_the_paper(tmp_path):
    agreed = [paper_row("pmid:1"), assoc_row("pmid:1"), paper_row("pmid:2"), assoc_row("pmid:2", "endosulfan")]
    short = [{"key": "pmid:1", "pmid": "", "doi": "", "verdict": "not_retracted", "checked_on": "2026-12-20", "source": "pubmed",
              "signal": "", "retry_round": "0"}]
    assert "pmid:2" in build_failure(make_root(tmp_path, agreed=agreed, retractions=short))
    rows = [{"key": k, "pmid": "", "doi": "", "verdict": v, "checked_on": "2026-12-20", "source": "pubmed",
             "signal": s, "retry_round": "0"} for k, v, s in (("pmid:1", "retracted", "pubmed_link:RetractionIn"), ("pmid:2", "unreachable", ""))]
    root = make_root(tmp_path / "ok", agreed=agreed, retractions=rows)
    summary = rec.build(root)
    status = pd.read_csv(root / "data" / "extraction" / "paper_status.csv", dtype=str, keep_default_na=False).set_index("paper")
    assert status.loc["pmid:1", "status"] == "retracted" and status.loc["pmid:2", "status"] == "included"
    assert summary["retracted"] == 1 and summary["retraction_unreachable"] == 1


def test_a_retraction_in_an_earlier_block_stands_after_a_later_clean_one(tmp_path):
    agreed = [paper_row("pmid:1"), assoc_row("pmid:1")]
    rows = [{"key": "pmid:1", "pmid": "", "doi": "", "verdict": v, "checked_on": d, "source": "pubmed", "signal": "pubmed_link:RetractionIn" if v == "retracted" else "",
             "retry_round": "0"} for v, d in (("retracted", "2026-12-18"), ("not_retracted", "2026-12-20"))]
    root = make_root(tmp_path, agreed=agreed, retractions=rows)
    rec.build(root)
    status = pd.read_csv(root / "data" / "extraction" / "paper_status.csv", dtype=str, keep_default_na=False)
    assert status.loc[0, "status"] == "retracted"


def test_build_applies_a_corrections_file_and_a_settlements_file(tmp_path):
    agreed = [paper_row("pmid:1"), assoc_row("pmid:1", "DDT"), assoc_row("pmid:1", "Brand Z", "parkinson")]
    root = make_root(tmp_path, agreed=agreed,
                     corrections=[correction("pmid:1 | ddt | haem_cancer", "estimate", "2.1", "2.4")],
                     settlements=[{"paper": "pmid:1", "pesticide_as_named": "Brand Z", "level": "unspecified", "cls": "", "reason": "not stated"}])
    summary = rec.build(root)
    records = pd.read_csv(root / "data" / "extraction" / "records.csv", dtype=str, keep_default_na=False).set_index("pesticide_as_named")
    assert records.loc["DDT", "estimate"] == "2.4" and records.loc["Brand Z", "level"] == "unspecified"
    assert summary["settled_to_unspecified"] == 1


def test_the_year_for_ranking_comes_from_the_search_pool(tmp_path):
    agreed = [paper_row("pmid:1", population="A", report_type="short_report"), assoc_row("pmid:1"),
              paper_row("pmid:2", population="B", report_type="short_report"), assoc_row("pmid:2")]
    root = make_root(tmp_path, agreed=agreed, pmap_rows=[{"label": "A", "population_id": "G", "reason": "x"}, {"label": "B", "population_id": "G", "reason": "x"}])
    pool = root / "data" / "search" / "records.csv"
    write_csv(pool, [{"key": "pmid:1", "year": "2011"}, {"key": "pmid:2", "year": "2019"}], ["key", "year"])
    rec.build(root)
    records = pd.read_csv(root / "data" / "extraction" / "records.csv", dtype=str, keep_default_na=False)
    assert list(records["paper"]) == ["pmid:2"]                       # the later report is the primary, so it supplies the record


def test_main_turns_a_failure_into_a_clear_exit_and_writes_nothing(tmp_path, monkeypatch, capsys):
    root = make_root(tmp_path, agreed=[paper_row("pmid:1")])            # an included paper with no association row
    monkeypatch.setattr(rec, "ROOT", root)
    with pytest.raises(SystemExit) as err:
        rec.main([])
    assert "stopped, nothing was written" in str(err.value) and "pmid:1" in str(err.value)
    assert not (root / "data" / "extraction" / "records.csv").exists()


# ---- the population map (08) -----------------------------------------------------------------------------------------

def papers_frame(*rows):
    return frame(list(rows))


def test_the_labels_are_listed_with_first_author_state_period_and_sample_size():
    rows = papers_frame(paper_row("P001", population="Panda Kerala sprayers 2008-2010", state="Kerala", period="2008", n_total="150"),
                        paper_row("P002", population="Rao Punjab farmers 2012", state="Punjab", period="2012", n_total="400",
                                  report_type="short_report"))
    listed = pm_mod.population_rows(rows)
    assert list(listed[["label", "first_author", "state", "period", "n"]].iloc[0]) == ["Panda Kerala sprayers 2008-2010", "Panda", "Kerala", "2008", "150"]
    assert list(listed["first_author"]) == ["Panda", "Rao"] and list(listed["paper"]) == ["P001", "P002"]


def returned(rows):
    return pd.DataFrame(rows, columns=["paper", "population", "group", "reason"])


def test_the_returned_grouping_becomes_a_map_of_labels_to_population_ids():
    listed = pm_mod.population_rows(papers_frame(paper_row("P001", population="A 2008"), paper_row("P002", population="A et al 2008-10"),
                                                 paper_row("P003", population="B 2015")))
    out = pm_mod.read_grouping(returned([["P001", "A 2008", "G1", "same place and years"], ["P002", "A et al 2008-10", "G1", "same cohort"],
                                         ["P003", "B 2015", "G2", ""]]), listed)
    assert list(out.columns) == ["label", "population_id", "reason"]
    assert dict(zip(out["label"], out["population_id"])) == {"A 2008": "G1", "A et al 2008-10": "G1", "B 2015": "G2"}


def test_a_grouping_that_misses_a_paper_adds_one_or_splits_one_label_is_refused():
    listed = pm_mod.population_rows(papers_frame(paper_row("P001", population="A"), paper_row("P002", population="A"),
                                                 paper_row("P003", population="B")))
    ok = [["P001", "A", "G1", "same"], ["P002", "A", "G1", "same"], ["P003", "B", "G2", ""]]
    pm_mod.read_grouping(returned(ok), listed)
    with pytest.raises(ValueError, match="P003"):
        pm_mod.read_grouping(returned(ok[:2]), listed)
    with pytest.raises(ValueError, match="P009"):
        pm_mod.read_grouping(returned(ok + [["P009", "C", "G3", ""]]), listed)
    with pytest.raises(ValueError, match="P001"):
        pm_mod.read_grouping(returned(ok + [ok[0]]), listed)
    split = [["P001", "A", "G1", ""], ["P002", "A", "G2", ""], ["P003", "B", "G3", ""]]
    with pytest.raises(ValueError, match="same label"):
        pm_mod.read_grouping(returned(split), listed)
    with pytest.raises(ValueError, match="group"):
        pm_mod.read_grouping(returned([["P001", "A", "", "x"], ["P002", "A", "", "x"], ["P003", "B", "G2", ""]]), listed)
    with pytest.raises(ValueError, match="reason"):
        pm_mod.read_grouping(returned([["P001", "A", "G1", ""], ["P002", "A", "G1", ""], ["P003", "B", "G2", ""]]), listed)
    with pytest.raises(ValueError, match="label"):
        pm_mod.read_grouping(returned([["P001", "Z", "G1", "x"], ["P002", "A", "G1", "x"], ["P003", "B", "G2", ""]]), listed)


def test_the_grouping_prompt_is_the_frozen_prompt_and_the_table_in_the_prompts_columns(tmp_path):
    listed = pm_mod.population_rows(papers_frame(paper_row("P001", population="A 2008", n_total="150")))
    text = pm_mod.grouping_prompt(listed)
    assert (Path(pm_mod.ROOT) / "docs" / "prompts" / "population_group.md").read_text(encoding="utf-8").strip() in text
    assert "paper,population,first_author,state,period,n_total,report_type" in text and "P001,A 2008,A," in text


def test_the_map_run_lists_the_included_papers_only_and_the_second_run_writes_the_map(tmp_path):
    agreed = [paper_row("pmid:1", population="A"), assoc_row("pmid:1"), paper_row("pmid:2", human="no", population="Z"),
              paper_row("pmid:3", population="A 2"), assoc_row("pmid:3", "endosulfan")]
    root = make_root(tmp_path, agreed=agreed)
    listed = pm_mod.list_labels(root)
    assert list(listed["paper"]) == ["pmid:1", "pmid:3"]                # the excluded paper's label never reaches the grouper
    out = root / "data_raw" / "extraction" / "population" / "returned"
    out.mkdir(parents=True)
    write_csv(out / "g.csv", [{"paper": "pmid:1", "population": "A", "group": "G1", "reason": "same"},
                              {"paper": "pmid:3", "population": "A 2", "group": "G1", "reason": "same"}], ["paper", "population", "group", "reason"])
    table = pm_mod.collect(root)
    written = pd.read_csv(root / "data" / "extraction" / "population_map.csv", dtype=str, keep_default_na=False)
    assert list(written.columns) == ["label", "population_id", "reason"] and set(written["population_id"]) == {"G1"}
    assert len(table) == 2


# ---- the adjudication log is compared with the rows that are analysed (fix round 1, I1) -------------------------------

ROUTED = dict(exposure="chronic pesticide poisoning in sprayers")      # the rule routes this paper to the adjudicator


def log_row(key, field, decision, reason="Table 2"):
    return {"key": key, "field": field, "pass1": "x", "pass2": "y", "decision": decision, "reason": reason}


def routed_root(tmp_path, log, adjudicated):
    """A routed paper that is in agreed.csv and in the adjudicator's rows, with the given log."""
    return make_root(tmp_path, agreed=[paper_row("pmid:1", **ROUTED), assoc_row("pmid:1")], adjudicated=adjudicated, log=log)


def test_a_log_that_excludes_a_routed_paper_the_rows_include_stops_the_run_and_names_both_values(tmp_path):
    root = routed_root(tmp_path, [log_row("pmid:1", "eligibility", "exclude acute_poisoning")],
                       [paper_row("pmid:1", **ROUTED, eligibility="include", reason="include"), assoc_row("pmid:1")])
    text = build_failure(root)
    assert "pmid:1" in text and "eligibility" in text and "exclude acute_poisoning" in text and "include" in text
    assert not (root / "data" / "extraction" / "records.csv").exists()


def test_a_log_that_includes_a_routed_paper_the_rows_exclude_stops_the_run(tmp_path):
    root = routed_root(tmp_path, [log_row("pmid:1", "eligibility", "include")],
                       [paper_row("pmid:1", **ROUTED, eligibility="exclude", reason="acute_poisoning"), assoc_row("pmid:1")])
    text = build_failure(root)
    assert "pmid:1" in text and "eligibility" in text


def test_a_log_that_names_one_exclusion_code_the_rows_give_another_stops_the_run(tmp_path):
    root = routed_root(tmp_path, [log_row("pmid:1", "eligibility", "exclude acute_poisoning")],
                       [paper_row("pmid:1", **ROUTED, eligibility="exclude", reason="poisoning_sequelae"), assoc_row("pmid:1")])
    text = build_failure(root)
    assert "acute_poisoning" in text and "poisoning_sequelae" in text


def test_a_log_and_rows_that_agree_on_a_routed_paper_build(tmp_path):
    excluded = routed_root(tmp_path / "x", [log_row("pmid:1", "eligibility", "exclude acute_poisoning")],
                           [paper_row("pmid:1", **ROUTED, eligibility="exclude", reason="acute_poisoning"), assoc_row("pmid:1")])
    rec.build(excluded)
    status = pd.read_csv(excluded / "data" / "extraction" / "paper_status.csv", dtype=str, keep_default_na=False)
    assert list(status["status"]) == ["excluded"]
    included = routed_root(tmp_path / "i", [log_row("pmid:1", "eligibility", "Include")],
                           [paper_row("pmid:1", **ROUTED), assoc_row("pmid:1")])
    rec.build(included)


def test_a_log_decision_that_is_not_include_or_exclude_with_a_code_is_refused_for_eligibility(tmp_path):
    # each decision is malformed on its own: the rows say what the decision nearly says, so only the form of the decision is wrong
    excluded = paper_row("pmid:1", **ROUTED, eligibility="exclude", reason="acute_poisoning")
    included = paper_row("pmid:1", **ROUTED)
    cases = {"because": ("exclude acute_poisoning because it is acute", excluded), "keep": ("keep", included),
             "madeup": ("exclude made_up_code", paper_row("pmid:1", **ROUTED, eligibility="exclude", reason="made_up_code")),
             "none": ("none", included), "inccode": ("include acute_poisoning", included),
             # a bare `exclude` on a row with NO code is still refused; where the row has a code it is read as that code (Task 23, N3: tests/test_log_normalisation.py)
             "bare": ("exclude", paper_row("pmid:1", **ROUTED, eligibility="exclude", reason=""))}
    for name, (bad, row) in cases.items():
        root = routed_root(tmp_path / name, [log_row("pmid:1", "eligibility", bad)], [row, assoc_row("pmid:1")])
        text = build_failure(root)
        assert "eligibility" in text and "is not `include` or `exclude`" in text, (bad, text)


def test_a_log_estimate_that_differs_from_the_adjudicated_row_stops_the_run_and_names_both(tmp_path):
    key = "pmid:1 | DDT | haem_cancer"
    root = make_root(tmp_path, adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1", "DDT", estimate="2.1")],
                     disagreements=[dispute("pmid:1", "estimate", "DDT", "haem_cancer", "association", "1.8", "2.1")],
                     log=[log_row(key, "estimate", "1.8")])
    text = build_failure(root)
    assert key in text and "estimate" in text and "'1.8'" in text and "'2.1'" in text
    assert not (root / "data" / "extraction" / "records.csv").exists()


def test_log_numbers_are_compared_as_printed_numbers_1_8_is_1_80_and_not_1_83(tmp_path):
    key = "pmid:1 | DDT | haem_cancer"
    disputes = [dispute("pmid:1", "estimate", "DDT", "haem_cancer", "association", "1.8", "1.83")]
    same = make_root(tmp_path / "same", adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1", "DDT", estimate="1.80")],
                     disagreements=disputes, log=[log_row(key, "estimate", "1.8")])
    rec.build(same)
    close = make_root(tmp_path / "close", adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1", "DDT", estimate="1.83")],
                      disagreements=disputes, log=[log_row(key, "estimate", "1.8")])
    assert "1.83" in build_failure(close)


def test_an_agreed_changed_log_row_is_compared_with_the_row_it_says_it_changed(tmp_path):
    key = "pmid:1 | DDT | haem_cancer"
    disputes = [dispute("pmid:1", "report_type", p1="full_paper", p2="short_report")]
    base = [log_row("pmid:1", "report_type", "full_paper"), log_row(key, "agreed:estimate", "2.4")]
    ok = make_root(tmp_path / "ok", adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1", "DDT", estimate="2.4")], disagreements=disputes, log=base)
    rec.build(ok)
    stale = make_root(tmp_path / "stale", adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1", "DDT", estimate="2.1")], disagreements=disputes, log=base)
    text = build_failure(stale)
    assert "agreed:estimate" in text and "'2.4'" in text and "'2.1'" in text


def test_a_decision_none_means_a_blank_row_except_for_effect_measure_where_none_is_a_value(tmp_path):
    key = "pmid:1 | DDT | haem_cancer"
    disputes = [dispute("pmid:1", "ci_low", "DDT", "haem_cancer", "association", "1.1", ""),
                dispute("pmid:1", "ci_high", "DDT", "haem_cancer", "association", "3.4", "")]
    log = [log_row(key, "ci_low", "none"), log_row(key, "ci_high", "none")]
    blank = assoc_row("pmid:1", "DDT", ci_low="", ci_high="", direction_rule="authors")
    rec.build(make_root(tmp_path / "a", adjudicated=[paper_row("pmid:1"), blank], disagreements=disputes, log=log))
    text = build_failure(make_root(tmp_path / "b", adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1", "DDT")], disagreements=disputes, log=log))
    assert "ci_low" in text and "ci_high" in text                      # the log says no interval, the row still prints one
    em = [dispute("pmid:1", "effect_measure", "DDT", "haem_cancer", "association", "OR", "none")]
    em_log = [log_row(key, "effect_measure", "none")]
    none_row = assoc_row("pmid:1", "DDT", effect_measure="none", estimate="", ci_low="", ci_high="", direction="not_reported", direction_rule="not_applicable")
    rec.build(make_root(tmp_path / "c", adjudicated=[paper_row("pmid:1"), none_row], disagreements=em, log=em_log))
    blank_em = assoc_row("pmid:1", "DDT", effect_measure="", estimate="", ci_low="", ci_high="", direction="not_reported", direction_rule="not_applicable")
    assert "effect_measure" in build_failure(make_root(tmp_path / "d", adjudicated=[paper_row("pmid:1"), blank_em], disagreements=em, log=em_log))


def test_log_text_is_compared_without_case_or_spacing_as_verify_compare_does(tmp_path):
    key = "pmid:1 | DDT | haem_cancer"
    disputes = [dispute("pmid:1", "effect_measure", "DDT", "haem_cancer", "association", "OR", "RR")]
    rec.build(make_root(tmp_path, adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1", "DDT", effect_measure="OR")], disagreements=disputes,
                        log=[log_row(key, "effect_measure", " or ")]))


def test_a_state_list_in_the_log_is_compared_without_order_and_a_paper_field_by_the_paper_row(tmp_path):
    disputes = [dispute("pmid:1", "state", p1="Kerala; Punjab", p2="Kerala")]
    ok = make_root(tmp_path / "ok", adjudicated=[paper_row("pmid:1", state="Punjab, Kerala"), assoc_row("pmid:1")], disagreements=disputes,
                   log=[log_row("pmid:1", "state", "Kerala; Punjab")])
    rec.build(ok)
    off = make_root(tmp_path / "off", adjudicated=[paper_row("pmid:1", state="Kerala"), assoc_row("pmid:1")], disagreements=disputes,
                    log=[log_row("pmid:1", "state", "Kerala; Punjab")])
    assert "state" in build_failure(off)


def test_a_disagreement_on_a_row_the_adjudicator_dropped_is_not_a_mismatch_but_an_agreed_change_to_one_is(tmp_path):
    key = "pmid:1 | endosulfan | parkinson"
    disputes = [dispute("pmid:1", "estimate", "endosulfan", "parkinson", "association", "1.8", "2.1")]
    rows = [paper_row("pmid:1"), assoc_row("pmid:1", "DDT")]            # the adjudicator wrote no endosulfan row: the rows settle it
    rec.build(make_root(tmp_path / "a", adjudicated=rows, disagreements=disputes, log=[log_row(key, "estimate", "1.8")]))
    text = build_failure(make_root(tmp_path / "b", adjudicated=rows, disagreements=[dispute("pmid:1", "report_type", p1="a", p2="b")],
                                   log=[log_row("pmid:1", "report_type", "full_paper"), log_row(key, "agreed:estimate", "1.8")]))
    assert key in text and "agreed:estimate" in text


def test_a_log_row_for_an_association_column_needs_a_key_that_names_the_row(tmp_path):
    disputes = [dispute("pmid:1", "report_type", p1="full_paper", p2="short_report")]
    log = [log_row("pmid:1", "report_type", "full_paper"), log_row("pmid:1", "agreed:estimate", "2.1")]
    text = build_failure(make_root(tmp_path, adjudicated=[paper_row("pmid:1"), assoc_row("pmid:1")], disagreements=disputes, log=log))
    assert "agreed:estimate" in text and "key must be" in text


# ---- guards on the records path whose removal used to leave the suite green (fix round 1, I3) --------------------------

def test_the_linkage_codes_own_checks_run_on_the_resolved_records_at_build_time():
    # `increased` is not a direction; nothing else in 09 reads the value, so only linkage._records can refuse it here
    rows = [paper_row("P001"), assoc_row("P001", "DDT", direction="increased", direction_rule="interval")]
    text = problems_of(rows)
    assert "direction" in text and "increased" in text


def test_an_unresolved_record_that_holds_a_class_is_refused_by_the_record_check():
    unresolved = one_study([paper_row("P001"), assoc_row("P001", "Fictional Trade Name XZ-9")])
    rec.check_records(unresolved)
    with pytest.raises(ValueError, match="unresolved"):
        rec.check_records(unresolved.assign(cls="organophosphate"))      # unresolved means no class yet: a class here would be a guess


def test_a_retraction_removes_a_paper_the_rule_had_already_excluded_and_it_is_then_not_a_full_text_exclusion():
    rows = [paper_row("P001", human="no", eligibility="include"), assoc_row("P001"), paper_row("P002"), assoc_row("P002", "endosulfan")]
    tables = rec.build_tables(frame(rows), pmap("Pop P001", "Pop P002"), retracted={"P001": "pubmed_type:Retracted Publication"})
    status = tables.status.set_index("paper")
    assert status.loc["P001", "status"] == "retracted"                  # its own PRISMA line, not `excluded` for animal_or_in_vitro
    assert tables.exclusions.empty
    assert (tables.counts["retracted"], tables.counts["excluded"]) == (1, 0)


def test_an_unresolved_name_named_in_two_reports_of_one_study_is_one_record_and_two_different_ones_are_two():
    unresolved = "Fictional Trade Name XZ-9"
    rows = [paper_row("P001", population="A"), assoc_row("P001", unresolved, estimate="2.1"),
            paper_row("P002", population="B", report_type="short_report"), assoc_row("P002", unresolved, estimate="9.9")]
    shared = pd.DataFrame({"label": ["A", "B"], "population_id": ["G1", "G1"], "reason": "x"})
    records = rec.reconcile_studies(frame(rows), shared)
    assert len(records) == 1 and records.loc[0, "paper"] == "P001" and records.loc[0, "estimate"] == "2.1"   # the same name: the primary's record
    # two different unresolved names in two reports of one study are two records: the key holds the name as printed
    rows[3] = assoc_row("P002", "Other Brand 7", estimate="9.9")
    both = rec.reconcile_studies(frame(rows), shared)
    assert set(both["record_id"]) == {f"P001 | {unresolved.lower()} | haem_cancer", "P002 | other brand 7 | haem_cancer"}


def test_the_later_report_supplies_a_record_when_non_primary_reports_tie_on_type_and_text():
    rows = frame([paper_row("P001", population="A"), assoc_row("P001", "DDT"),
                  paper_row("P002", population="B", report_type="short_report"), assoc_row("P002", "endosulfan", estimate="3.0"),
                  paper_row("P003", population="C", report_type="short_report"), assoc_row("P003", "endosulfan", estimate="4.0")])
    rows["year"] = [{"P001": "2010", "P002": "2012", "P003": "2018"}[p] if t == "paper" else "" for p, t in zip(rows["paper"], rows["row_type"])]
    shared = pd.DataFrame({"label": ["A", "B", "C"], "population_id": ["G1"] * 3, "reason": "x"})
    records = rec.reconcile_studies(rows, shared).set_index("active")
    assert records.loc["endosulfan", "paper"] == "P003"                  # the 2018 short report, not the 2012 one


def test_an_eligibility_log_row_for_a_paper_nobody_routed_is_refused(tmp_path):
    agreed = [paper_row("pmid:2"), assoc_row("pmid:2")]
    root = make_root(tmp_path, agreed=agreed, log=[log_row("pmid:2", "eligibility", "include")])
    text = build_failure(root)
    assert "pmid:2" in text and "eligibility" in text and "routed paper's eligibility" in text


# ---- the other direction, and what the first direction still missed (fix round 2) ------------------------------------------

KEY = "pmid:1 | DDT | haem_cancer"


def agreed_changed(key, column, decision):
    return log_row(key, f"agreed:{column}", decision)


def test_a_value_the_adjudicator_changed_on_an_agreed_paper_stops_the_run_unless_the_log_says_so(tmp_path):
    # F2 / probe P2: agreed 2.1, adjudicated 9.9, and the log said nothing
    rows = [paper_row("pmid:1", **ROUTED), assoc_row("pmid:1", estimate="9.9")]
    text = build_failure(routed_root(tmp_path / "silent", [], rows))
    assert "pmid:1" in text and "estimate" in text and "'2.1'" in text and "'9.9'" in text and "no `agreed:estimate` line" in text
    assert not (tmp_path / "silent" / "data" / "extraction" / "records.csv").exists()
    rec.build(routed_root(tmp_path / "logged", [agreed_changed(KEY, "estimate", "9.9")], rows))
    wrong = build_failure(routed_root(tmp_path / "wrong", [agreed_changed(KEY, "estimate", "1.8")], rows))     # logged, but not what the row says
    assert "'1.8'" in wrong and "'9.9'" in wrong
    other = build_failure(routed_root(tmp_path / "other", [agreed_changed(KEY, "ci_low", "1.1")], rows))     # a line for another column does not cover it
    assert "estimate" in other and "no `agreed:estimate` line" in other


def test_a_changed_paper_field_or_eligibility_needs_its_own_line_and_one_routing_line_settles_eligibility_and_reason(tmp_path):
    base = dict(ROUTED)
    state = [paper_row("pmid:1", **base, state="Punjab"), assoc_row("pmid:1")]
    assert "no `agreed:state` line" in build_failure(routed_root(tmp_path / "s0", [], state))
    rec.build(routed_root(tmp_path / "s1", [agreed_changed("pmid:1", "state", "Punjab")], state))
    rec.build(routed_root(tmp_path / "s2", [agreed_changed(KEY, "state", "Punjab")], state))      # a paper column is found by the paper, as in the other direction
    excl = [paper_row("pmid:1", **base, eligibility="exclude", reason="acute_poisoning"), assoc_row("pmid:1")]
    text = build_failure(routed_root(tmp_path / "e0", [], excl))
    assert "eligibility" in text and "routing" in text and "'include'" in text and "'exclude'" in text
    rec.build(routed_root(tmp_path / "e1", [log_row("pmid:1", "eligibility", "exclude acute_poisoning")], excl))
    agreed_excl = [paper_row("pmid:1", **base, eligibility="exclude", reason="acute_poisoning"), assoc_row("pmid:1")]
    reason_only = [paper_row("pmid:1", **base, eligibility="exclude", reason="poisoning_sequelae"), assoc_row("pmid:1")]
    silent = make_root(tmp_path / "r0", agreed=agreed_excl, adjudicated=reason_only)
    assert "reason" in build_failure(silent)             # the verb is the same, only the code changed: still a change to say so
    rec.build(make_root(tmp_path / "r1", agreed=agreed_excl, adjudicated=reason_only,
                        log=[log_row("pmid:1", "eligibility", "exclude poisoning_sequelae")]))


def test_a_value_that_is_only_printed_differently_or_free_text_or_a_dropped_row_is_not_an_unlogged_change(tmp_path):
    agreed = [paper_row("pmid:1", **ROUTED, state="Kerala; Punjab", n_total="1,200"),
              assoc_row("pmid:1", estimate="2.1", notes="pass 1 wording", outcome_text="blood cancer"),
              assoc_row("pmid:1", "endosulfan", "parkinson")]
    adjudicated = [paper_row("pmid:1", **ROUTED, state="punjab, kerala", n_total="1200"),
                   assoc_row("pmid:1", estimate="2.10", notes="adjudicator wording", outcome_text="leukaemia")]
    root = make_root(tmp_path, agreed=agreed, adjudicated=adjudicated)         # no log at all
    rec.build(root)


def test_a_renamed_or_added_row_on_an_agreed_paper_stops_the_run_unless_the_log_names_the_new_row(tmp_path):
    # F2 / probe P6: the log says 1.8 about DDT, the adjudicator's row is called p,p'-DDT and says 9.9
    renamed = [paper_row("pmid:1", **ROUTED), assoc_row("pmid:1", "p,p'-DDT", estimate="9.9")]
    old_name = build_failure(routed_root(tmp_path / "a", [agreed_changed(KEY, "estimate", "1.8")], renamed))
    assert "p,p'-DDT" in old_name and "added" in old_name and "no such row" in old_name        # both the new row and the stale log line
    silent = build_failure(routed_root(tmp_path / "b", [], renamed))
    assert "p,p'-DDT" in silent and "added" in silent
    new_key = "pmid:1 | p,p'-DDT | haem_cancer"
    rec.build(routed_root(tmp_path / "c", [agreed_changed(new_key, c, v) for c, v in {**NUMBERS, "estimate": "9.9"}.items()], renamed))   # logged
    extra = [paper_row("pmid:1", **ROUTED), assoc_row("pmid:1"), assoc_row("pmid:1", "endosulfan", "parkinson")]
    assert "endosulfan" in build_failure(routed_root(tmp_path / "d", [], extra))                         # a plain addition is the same


def test_a_log_state_list_in_another_order_and_a_number_with_a_thousands_comma_are_the_same_value_as_the_row(tmp_path):
    # F3 / probes P12, P13: the log side is put in canonical form too, or a legitimate log would be refused
    disputes = [dispute("pmid:1", "state", p1="Kerala; Punjab", p2="Kerala"),
                dispute("pmid:1", "estimate", "DDT", "haem_cancer", "association", "1800", "1900")]
    log = [log_row("pmid:1", "state", "Punjab; Kerala"), log_row(KEY, "estimate", "1,800")]
    rows = [paper_row("pmid:1", state="Kerala; Punjab"), assoc_row("pmid:1", "DDT", estimate="1800", ci_low="1100", ci_high="3400")]
    rec.build(make_root(tmp_path, adjudicated=rows, disagreements=disputes, log=log))


def test_a_paper_column_log_row_is_compared_with_the_row_of_the_paper_it_names_and_not_the_first_paper(tmp_path):
    # F3: one paper in every earlier log fixture, so a lookup that took the first paper passed them all
    disputes = [dispute("pmid:1", "state", p1="Kerala", p2="Goa"), dispute("pmid:2", "state", p1="Punjab", p2="Goa")]
    rows = [paper_row("pmid:1", state="Kerala"), assoc_row("pmid:1"), paper_row("pmid:2", state="Punjab"), assoc_row("pmid:2")]
    right = [log_row("pmid:1", "state", "Kerala"), log_row("pmid:2", "state", "Punjab")]
    rec.build(make_root(tmp_path / "right", adjudicated=rows, disagreements=disputes, log=right))
    wrong = [log_row("pmid:1", "state", "Kerala"), log_row("pmid:2", "state", "Kerala")]          # pmid:1's State, logged for pmid:2
    text = build_failure(make_root(tmp_path / "wrong", adjudicated=rows, disagreements=disputes, log=wrong))
    assert "pmid:2" in text and "'Punjab'" in text


# ---- fix round 3: the new row's own numbers need their own lines (F5), and the reverse loop sees every routed paper (F6) -----

U1, U2 = "Fictional Trade Name XZ-9", "Fictional Trade Name QQ-1"      # names the code cannot place: the case `adjudicate.md` offers an alias for
NUMBERS = dict(effect_measure="OR", estimate="2.1", ci_low="1.1", ci_high="3.4", direction="positive", direction_rule="interval")


def unresolved_root(tmp_path, agreed, adjudicated, log):
    """A routed paper whose agreed rows are `agreed` and whose adjudicated rows are `adjudicated` (association rows only)."""
    return make_root(tmp_path, agreed=[paper_row("pmid:1", **ROUTED)] + agreed, adjudicated=[paper_row("pmid:1", **ROUTED)] + adjudicated, log=log)


def alias(name, group="haem_cancer", decision="chlorpyrifos"):
    return log_row(f"pmid:1 | {name} | {group}", "pesticide_as_named_alias", decision)


def own_lines(name, group="haem_cancer", **columns):
    return [agreed_changed(f"pmid:1 | {name} | {group}", c, v) for c, v in columns.items()]


def test_an_added_or_renamed_row_needs_a_line_for_each_number_it_carries_and_a_line_for_direction_does_not_cover_the_estimate(tmp_path):
    from pem.names import resolve
    assert resolve(U1).level == "unresolved" and resolve(U2).level == "unresolved" and resolve("DDT").level == "molecule"     # the premise
    # F5 / probe A: DDT renamed p,p'-DDT, estimate 2.1 -> 9.9, and the only line is `agreed:direction` for the new key
    new_key = "pmid:1 | p,p'-DDT | haem_cancer"
    renamed = [paper_row("pmid:1", **ROUTED), assoc_row("pmid:1", "p,p'-DDT", estimate="9.9")]
    probe = build_failure(routed_root(tmp_path / "a", [agreed_changed(new_key, "direction", "positive")], renamed))
    assert "p,p'-DDT" in probe and "estimate" in probe and "'9.9'" in probe and "no `agreed:estimate` line for the new row" in probe
    assert not (tmp_path / "a" / "data" / "extraction" / "records.csv").exists()
    # an unresolved name renamed to its active ingredient carries its own numbers over and needs only the alias line that names it ...
    legit = unresolved_root(tmp_path / "b", [assoc_row("pmid:1", U1)], [assoc_row("pmid:1", "chlorpyrifos")], [alias("chlorpyrifos")])
    rec.build(legit)
    records = pd.read_csv(legit / "data" / "extraction" / "records.csv", dtype=str, keep_default_na=False)
    assert list(records["estimate"]) == ["2.1"] and list(records["pesticide_as_named"]) == ["chlorpyrifos"]
    # ... and without that line it is refused, with every number it carries named
    no_line = build_failure(unresolved_root(tmp_path / "c", [assoc_row("pmid:1", U1)], [assoc_row("pmid:1", "chlorpyrifos")], []))
    assert "no `agreed:<column>` or alias line naming it" in no_line
    # a number it does not carry over needs its own line, and a line for another column does not cover it
    moved = [assoc_row("pmid:1", "chlorpyrifos", ci_high="9.9")]
    other = build_failure(unresolved_root(tmp_path / "e", [assoc_row("pmid:1", U1)], moved,
                                          [alias("chlorpyrifos")] + own_lines("chlorpyrifos", estimate="2.1")))
    assert "ci_high" in other and "'9.9'" in other and "no `agreed:ci_high` line for the new row" in other
    rec.build(unresolved_root(tmp_path / "f", [assoc_row("pmid:1", U1)], moved, [alias("chlorpyrifos")] + own_lines("chlorpyrifos", ci_high="9.9")))
    # a plain addition in another outcome group has nothing to carry over: every populated number needs a line
    added = [paper_row("pmid:1", **ROUTED), assoc_row("pmid:1"), assoc_row("pmid:1", "endosulfan", "parkinson", estimate="3.3")]
    text = build_failure(routed_root(tmp_path / "g", [agreed_changed("pmid:1 | endosulfan | parkinson", "estimate", "3.3")], added))
    assert "endosulfan" in text and "ci_low" in text and "ci_high" in text and "direction" in text
    assert "no `agreed:estimate` line" not in text                                        # the one number it did log is not refused
    every = own_lines("endosulfan", "parkinson", **{**NUMBERS, "estimate": "3.3"})
    rec.build(routed_root(tmp_path / "h", every, added))
    # numbers of a dropped row of ANOTHER outcome group are not carried over: the same estimate under a new group needs its line
    regrouped = unresolved_root(tmp_path / "i", [assoc_row("pmid:1", U1)], [assoc_row("pmid:1", "chlorpyrifos", "parkinson")],
                                [alias("chlorpyrifos", "parkinson")])
    text = build_failure(regrouped)
    assert "parkinson" in text and "no `agreed:estimate` line for the new row" in text
    # with two dropped rows in the group the source is whichever one the new row's numbers all come from, the second as well as the first
    two = [assoc_row("pmid:1", U1), assoc_row("pmid:1", U2, estimate="3.3", ci_low="2.0", ci_high="5.0")]
    second = [assoc_row("pmid:1", "chlorpyrifos", estimate="3.3", ci_low="2.0", ci_high="5.0")]
    rec.build(unresolved_root(tmp_path / "j", two, second, [alias("chlorpyrifos")]))
    # a number carried over is the same number however it is printed (2.10 is 2.1), and a value the new row leaves blank is nothing to account for
    printed = [assoc_row("pmid:1", "chlorpyrifos", estimate="2.10", ci_low="", ci_high="", direction_rule="authors")]
    rec.build(unresolved_root(tmp_path / "k", [assoc_row("pmid:1", U1)], printed,
                              [alias("chlorpyrifos")] + own_lines("chlorpyrifos", direction_rule="authors")))


def test_a_rename_carries_the_numbers_of_one_dropped_row_and_only_of_an_unresolved_one_F7(tmp_path):
    # F7: `any()` per column across the dropped rows let a rename take a column from here and a column from there, and an alias line
    # licensed the rename of a molecule the code had already placed. Setups of the re-review's Q1-Q3, with the controls beside them.
    two_unresolved = [assoc_row("pmid:1", U1, estimate="2.1", ci_low="1.1", ci_high="3.4"),
                      assoc_row("pmid:1", U2, estimate="9.9", ci_low="5.0", ci_high="12.0")]
    # Q1: estimate 9.9 (the second row's) with the first row's interval 1.1-3.4
    q1 = [assoc_row("pmid:1", "chlorpyrifos", estimate="9.9", ci_low="1.1", ci_high="3.4")]
    text = build_failure(unresolved_root(tmp_path / "q1", two_unresolved, q1, [alias("chlorpyrifos")]))
    assert "pmid:1 | chlorpyrifos | haem_cancer" in text and "/ estimate" in text and "'9.9'" in text
    # Q3: the numbers mixed the other way, as much from each row, still refused
    q3 = [assoc_row("pmid:1", "chlorpyrifos", estimate="2.1", ci_low="5.0", ci_high="12.0")]
    text = build_failure(unresolved_root(tmp_path / "q3", two_unresolved, q3, [alias("chlorpyrifos")]))
    assert "pmid:1 | chlorpyrifos | haem_cancer" in text and ("/ ci_low" in text or "/ estimate" in text)
    # controls: all of one row's numbers builds (either row); an estimate no dropped row holds is refused
    rec.build(unresolved_root(tmp_path / "ok1", two_unresolved, [assoc_row("pmid:1", "chlorpyrifos", estimate="2.1", ci_low="1.1", ci_high="3.4")],
                              [alias("chlorpyrifos")]))
    rec.build(unresolved_root(tmp_path / "ok2", two_unresolved, [assoc_row("pmid:1", "chlorpyrifos", estimate="9.9", ci_low="5.0", ci_high="12.0")],
                              [alias("chlorpyrifos")]))
    seven = [assoc_row("pmid:1", "chlorpyrifos", estimate="7.7", ci_low="1.1", ci_high="3.4")]
    assert "/ estimate" in build_failure(unresolved_root(tmp_path / "c7", two_unresolved, seven, [alias("chlorpyrifos")]))
    # Q2: DDT and lindane are placed by the code, so neither can be what an alias renames: all of lindane's numbers under another name is refused
    placed = [assoc_row("pmid:1", "DDT"), assoc_row("pmid:1", "lindane", estimate="9.9", ci_low="5.0", ci_high="12.0")]
    q2 = [assoc_row("pmid:1", "p,p'-DDT", estimate="9.9", ci_low="5.0", ci_high="12.0")]
    text = build_failure(unresolved_root(tmp_path / "q2", placed, q2, [alias("p,p'-DDT", decision="DDT")]))
    assert "pmid:1 | p,p'-DDT | haem_cancer" in text and "/ estimate" in text and "/ ci_low" in text
    assert "no `agreed:estimate` line for the new row" in text
    # an `agreed:` line names the new row but is not the alias line that licenses a carry-over: an unresolved row's numbers do not follow it
    unaliased = build_failure(unresolved_root(tmp_path / "noalias", [assoc_row("pmid:1", U1)], [assoc_row("pmid:1", "chlorpyrifos")],
                                              own_lines("chlorpyrifos", direction="positive")))
    assert "pmid:1 | chlorpyrifos | haem_cancer" in unaliased and "/ estimate" in unaliased and "/ direction:" not in unaliased
    # ... unless every number is logged on its own
    rec.build(unresolved_root(tmp_path / "q2ok", placed, q2, [alias("p,p'-DDT", decision="DDT")] + own_lines(
        "p,p'-DDT", **{**NUMBERS, "estimate": "9.9", "ci_low": "5.0", "ci_high": "12.0"})))


def test_a_row_the_adjudicator_kept_is_not_a_source_and_a_line_for_another_row_of_the_paper_does_not_name_a_new_one(tmp_path):
    # X1: the readers' unresolved row stays; a new row with its numbers is not a rename of it
    kept = [assoc_row("pmid:1", U1), assoc_row("pmid:1", "chlorpyrifos")]
    text = build_failure(unresolved_root(tmp_path / "x1", [assoc_row("pmid:1", U1)], kept, [alias("chlorpyrifos")]))
    assert "pmid:1 | chlorpyrifos | haem_cancer" in text and "/ estimate" in text
    rec.build(unresolved_root(tmp_path / "x1ok", [assoc_row("pmid:1", U1)], [assoc_row("pmid:1", "chlorpyrifos")], [alias("chlorpyrifos")]))
    # X3: the log has lines for the paper (a paper column, and another row's estimate) but none for the new row
    agreed = [assoc_row("pmid:1", "DDT")]
    adjudicated = [paper_row("pmid:1", **ROUTED, state="Punjab"), assoc_row("pmid:1", "DDT", estimate="9.9"), assoc_row("pmid:1", "endosulfan", "parkinson")]
    log = [agreed_changed("pmid:1", "state", "Punjab"), agreed_changed(KEY, "estimate", "9.9")]
    root = make_root(tmp_path / "x3", agreed=[paper_row("pmid:1", **ROUTED)] + agreed, adjudicated=adjudicated, log=log)
    text = build_failure(root)
    assert "pmid:1 | endosulfan | parkinson" in text and "no `agreed:<column>` or alias line naming it" in text
    assert "pmid:1 | DDT | haem_cancer" not in text


def routed_pair(tmp_path, log, adjudicated):
    """Two routed papers that are each in agreed.csv and in the adjudicator's rows."""
    agreed = [paper_row("pmid:1", **ROUTED), assoc_row("pmid:1"), paper_row("pmid:2", **ROUTED), assoc_row("pmid:2")]
    return make_root(tmp_path, agreed=agreed, adjudicated=adjudicated, log=log)


def test_the_reverse_check_looks_at_every_routed_paper_and_not_only_the_first(tmp_path):
    # F6: every earlier reverse-check fixture had one routed paper, so a loop over the first one passed them all
    clean = [paper_row("pmid:1", **ROUTED), assoc_row("pmid:1"), paper_row("pmid:2", **ROUTED), assoc_row("pmid:2")]
    rec.build(routed_pair(tmp_path / "clean", [], clean))
    changed_second = clean[:3] + [assoc_row("pmid:2", estimate="9.9")]
    text = build_failure(routed_pair(tmp_path / "second", [], changed_second))
    assert "pmid:2" in text and "'9.9'" in text and "no `agreed:estimate` line" in text and "pmid:1" not in text
    renamed_second = clean[:3] + [assoc_row("pmid:2", "p,p'-DDT")]
    assert "p,p'-DDT" in build_failure(routed_pair(tmp_path / "renamed", [], renamed_second))
    both = [paper_row("pmid:1", **ROUTED), assoc_row("pmid:1", estimate="8.8"), paper_row("pmid:2", **ROUTED), assoc_row("pmid:2", estimate="9.9")]
    text = build_failure(routed_pair(tmp_path / "both", [], both))
    assert "pmid:1" in text and "pmid:2" in text and "'8.8'" in text and "'9.9'" in text                  # one run names both
    rec.build(routed_pair(tmp_path / "logged", [agreed_changed("pmid:1 | DDT | haem_cancer", "estimate", "8.8"),
                                                 agreed_changed("pmid:2 | DDT | haem_cancer", "estimate", "9.9")], both))
