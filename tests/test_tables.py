"""Phase 2, Task 12: Tables 1 to 4 and the headline record."""
import json

import pandas as pd
import pytest
from p12_fixtures import FULLTEXT, PAPER_STATUS, POOL, RECORDS, rec, records_frame

from pem.linkage import REFUTED_AT, headline, layer_overlap
from pem.tables import abstract_only_counts, headline_record, table1, table2, table3, table3_summary, table4

TARGETS = pd.DataFrame({"active": ["ddt", "chlorpyrifos", "mancozeb", "dicofol"], "tier": ["3", "3", "3", "2"],
                        "n_food_pairs_no_mrl": [2, 3, 3, 1],
                        "cls": ["organochlorine", "organophosphate", "dithiocarbamate", "organochlorine"]})


def _stub_hazard(active):
    return {"tier": "3", "basis": "study 25 tier", "iarc_group": "2A", "epa_descriptor": "", "clp_carc": "", "clp_stot_re_ns": "",
            "who_class": "II", "ache_inhibitor": False}


def test_table1_shows_the_cognitive_test_names_so_the_grouping_can_be_seen():
    t = table1(RECORDS, POOL).set_index("outcome_group")
    assert "MMSE" in t.loc["dementia_cognitive", "outcome_detail"] and "MoCA" in t.loc["dementia_cognitive", "outcome_detail"]


def test_table1_has_one_row_per_study_and_outcome_group_in_the_main_layer_only():
    t = table1(RECORDS, POOL)
    assert sorted(t[["study_id", "outcome_group"]].apply(tuple, axis=1)) == sorted(
        [("S1", "haem_cancer"), ("S2", "parkinson"), ("S1", "dementia_cognitive")])
    assert "genotoxicity" not in set(t["outcome_group"])          # the biomarker layer is Table 4
    assert t["outcome_group"].tolist() == ["haem_cancer", "parkinson", "dementia_cognitive"]   # protocol order: cancers, then neurology


def test_table1_counts_records_not_studies_and_marks_abstract_only():
    two = records_frame([rec("S1", "k4", "molecule", "ddt"), rec("S1", "k4", "molecule", "ddt", name="p,p'-DDE", estimate="1.2"),
                         rec("S2", "k5", "molecule", "ddt", fulltext="abstract_only", rob="not_assessable")])
    t = table1(two, POOL)
    assert "n_records" in t.columns and "n_studies" not in t.columns
    assert t.set_index("study_id").loc["S1", "n_records"] == 2
    assert t.set_index("study_id").loc["S2", "abstract_only"] == "yes" and t.set_index("study_id").loc["S1", "abstract_only"] == "no"


def test_table1_joins_the_bibliographic_fields_and_refuses_a_missing_paper():
    assert table1(RECORDS, POOL).set_index("study_id").loc["S1", "title"].iloc[0] == "title 4"
    with pytest.raises(ValueError, match="not in papers"):
        table1(RECORDS, POOL[POOL["key"] != "k4"])


def test_table1_lists_every_distinct_value_of_a_paper_level_field_across_reports():
    two_reports = records_frame([rec("S1", "k4", "molecule", "ddt", n_participants="200"),
                                 rec("S1", "k6", "molecule", "ddt", name="ddt report 2", n_participants="350", primary_paper="k4")])
    row = table1(two_reports, POOL).iloc[0]
    assert row["n_participants"] == "200 | 350"


def test_table1_includes_ecological_studies_with_their_design_group_shown():
    eco = records_frame([rec("S1", "k4", "molecule", "ddt", design="ecological")])
    assert table1(eco, POOL).iloc[0]["design_group"] == "ecological"


def test_table3_has_the_counts_the_hazard_and_the_abstract_only_column():
    t = table3(RECORDS, TARGETS, hazard=_stub_hazard).set_index("active")
    assert set(t.index) == {"ddt", "chlorpyrifos", "mancozeb"}                  # tier 3 only
    assert t.loc["ddt", ["n_molecule_studies", "n_class_only_studies", "n_biomarker_studies"]].tolist() == [1, 1, 1]
    assert t.loc["mancozeb", ["n_molecule_studies", "n_class_only_studies", "n_biomarker_studies"]].tolist() == [0, 0, 0]
    assert t.loc["ddt", "iarc_group"] == "2A" and "who_class" in t.columns
    assert "n_ecological_studies" not in t.columns                               # the supplement's column, not the main table's
    assert t["n_studies_abstract_only_for_molecule"].tolist() == [0, 0, 0]


def test_table3_supplement_for_tier_2_carries_the_ecological_column():
    eco = pd.concat([RECORDS, records_frame([rec("E1", "k4", "molecule", "dicofol", design="ecological")])])
    t = table3(eco, TARGETS, tier="2", hazard=_stub_hazard).set_index("active")
    assert t.index.tolist() == ["dicofol"] and t.loc["dicofol", "n_ecological_studies"] == 1
    assert t.loc["dicofol", "n_molecule_studies"] == 0                          # an ecological study is never association evidence


def test_table3_abstract_only_column_counts_studies_whose_only_reports_are_abstracts():
    r = pd.concat([RECORDS, records_frame([rec("S2", "k5", "molecule", "mancozeb", fulltext="abstract_only", rob="not_assessable")])])
    t = table3(r, TARGETS, hazard=_stub_hazard).set_index("active")
    assert t.loc["mancozeb", ["n_molecule_studies", "n_studies_abstract_only_for_molecule"]].tolist() == [1, 1]
    assert t.loc["ddt", "n_studies_abstract_only_for_molecule"] == 0


def test_table3_summary_is_the_primary_measure_and_its_three_sensitivity_analyses_out_of_n():
    s = table3_summary(RECORDS, TARGETS).set_index("measure")
    h = headline(RECORDS, TARGETS)
    assert s.loc["primary", ["n", "of"]].tolist() == [h["n_no_study"], h["n_targets"]]
    for name, key in (("sensitivity_class", "sensitivity_class"), ("sensitivity_biomarker", "sensitivity_biomarker"),
                      ("sensitivity_ecological", "sensitivity_ecological")):
        assert s.loc[name, "n"] == h[key] and s.loc[name, "of"] == h["n_targets"]
    assert s.loc["sensitivity_class", "applies_to"] == h["sensitivity_class_applies_to"]
    assert s.loc["tier2_primary", "of"] == 1


def test_table4_is_the_biomarker_layer_records_including_those_of_main_layer_studies():
    t = table4(RECORDS)
    assert len(t) == 1 and t.iloc[0]["study_id"] == "S1" and t.iloc[0]["marker_family"] == "genotoxicity"
    assert t.iloc[0]["also_in_main_layer"] == "yes"
    assert {"bm_comparison", "bm_lab_blinded", "bm_n_adequate", "bm_smoking_age", "direction", "outcome_text"} <= set(t.columns)
    assert "n_studies" not in t.columns and "rob_tier" not in t.columns            # records, and the checklist is never a tier


def test_table4_a_biomarker_only_study_is_not_in_the_main_layer():
    only = records_frame([rec("B1", "k6", "molecule", "ddt", group="cholinesterase")])
    assert table4(only).iloc[0]["also_in_main_layer"] == "no"


def test_headline_record_adds_what_headline_does_not_return():
    written = headline_record(RECORDS, TARGETS, PAPER_STATUS, FULLTEXT)
    assert {"n_targets", "n_no_study", "refuted", "sensitivity_class", "sensitivity_biomarker", "sensitivity_ecological",
            "layer_overlap", "n_abstract_only"} <= set(written)
    assert set(headline(RECORDS, TARGETS)) <= set(written)                          # every key of headline(), not a subset
    assert written["layer_overlap"] == layer_overlap(RECORDS) == 1
    assert written["refuted_at"] == REFUTED_AT == 18
    json.dumps(written)                                                             # serialisable as it stands


def test_headline_record_keeps_the_tier_shares_as_numerator_and_denominator():
    written = headline_record(RECORDS, TARGETS, PAPER_STATUS, FULLTEXT)
    assert written["no_study_tier3"] == [1, 3] and written["no_study_tier2"] == [1, 1]


def test_abstract_only_counts_use_every_report_of_the_study():
    # S2 has one report (k5, abstract only). A study with an abstract-only primary and a full-text second report is not abstract-only.
    n = abstract_only_counts(RECORDS, PAPER_STATUS, FULLTEXT, TARGETS)
    assert n["n_abstract_only"] == 1 and n["n_studies"] == 2
    ps = pd.concat([PAPER_STATUS, pd.DataFrame({"paper": ["k8"], "status": ["included"], "reason": ["include"], "decided_by": ["rule"],
                                                "matched_phrase": [""], "study_id": ["S2"]})])
    ft = FULLTEXT.assign(fulltext_status=["full", "abstract_only", "full", "abstract_only", "full", "full"])
    assert abstract_only_counts(RECORDS, ps, ft, TARGETS)["n_abstract_only"] == 0


def test_abstract_only_studies_that_name_a_gap_molecule_are_counted_apart():
    r = pd.concat([RECORDS, records_frame([rec("S2", "k5", "molecule", "mancozeb", fulltext="abstract_only", rob="not_assessable"),
                                           rec("S2", "k5", "molecule", "dicofol", fulltext="abstract_only", rob="not_assessable")])])
    n = abstract_only_counts(r, PAPER_STATUS, FULLTEXT, TARGETS)
    assert n["n_abstract_only_naming_tier3_target"] == 1 and n["n_abstract_only_naming_gap_target"] == 1
    only2 = records_frame([rec("S1", "k4", "molecule", "ddt"),
                           rec("S2", "k5", "molecule", "dicofol", fulltext="abstract_only", rob="not_assessable")])
    n2 = abstract_only_counts(only2, PAPER_STATUS, FULLTEXT, TARGETS)
    assert (n2["n_abstract_only_naming_tier3_target"], n2["n_abstract_only_naming_gap_target"]) == (0, 1)


def test_abstract_only_counts_refuse_a_paper_missing_from_the_retrieval_table():
    with pytest.raises(ValueError, match="no full-text status"):
        abstract_only_counts(RECORDS, PAPER_STATUS, FULLTEXT[FULLTEXT["key"] != "k5"], TARGETS)


def test_table2_splits_studies_and_records_by_outcome_group_and_marks_abstract_only():
    census = pd.DataFrame([("chlorpyrifos", "rice", "registered_no_mrl", "field_crop"), ("ddt", "rice", "registered_with_mrl", "field_crop")],
                          columns=["pesticide_key", "crop_key", "category", "stratum"])
    r = pd.concat([RECORDS, records_frame([rec("S2", "k5", "molecule", "ddt", group="parkinson", fulltext="abstract_only", rob="not_assessable")])])
    t = table2(r, census, hazard=_stub_hazard).set_index("active")
    assert t.loc["ddt", "outcome_groups"] == "haem_cancer: 1 studies (1 records); parkinson: 1 studies (1 records)"
    assert t.loc["ddt", ["n_studies", "n_records", "n_studies_abstract_only_for_molecule"]].tolist() == [2, 2, 1]
    assert t.loc["chlorpyrifos", "n_studies_abstract_only_for_molecule"] == 0


def test_headline_record_puts_the_abstract_only_share_beside_the_headline_with_its_denominator():
    r = pd.concat([RECORDS, records_frame([rec("S2", "k5", "molecule", "mancozeb", fulltext="abstract_only", rob="not_assessable")])],
                  ignore_index=True)
    w = headline_record(r, TARGETS, PAPER_STATUS, FULLTEXT)
    assert w["abstract_only_share"] == [1, 2]                                    # one of two studies; not a ratio
    # of the 3 tier 3 targets, ddt and chlorpyrifos (S1, full text) and mancozeb (S2, abstract only) have a study; mancozeb's rests on an abstract
    assert (w["n_with_study_only_via_abstract_only"], w["n_with_study_only_via_abstract_only_of"]) == (1, 3)
    assert "lower bound" in w["abstract_only_note"]


def test_table1_refuses_an_outcome_group_outside_the_protocol_groups():
    bad = records_frame([rec("S1", "k4", "molecule", "ddt", group="psychiatric")])
    with pytest.raises(ValueError, match="outside"):
        table1(bad, POOL)


def test_table4_refuses_an_unknown_marker_family_and_abstract_only_counts_refuse_study_mismatch():
    bad = RECORDS.copy()
    bad.loc[bad["outcome_group"] == "genotoxicity", "outcome_group"] = "other_marker"
    with pytest.raises(ValueError):
        table4(bad)
    with pytest.raises(ValueError, match="different studies"):
        abstract_only_counts(RECORDS[RECORDS["study_id"] != "S2"], PAPER_STATUS, FULLTEXT, TARGETS)


# ---- I3: one definition of abstract-only across headline.json ---------------------------------------------------------------

def _mixed_study_case():
    """Study S2 has an abstract-only report (k5, names mancozeb) AND a full-text report (k8, no rows of its own): at study level it is
    not abstract-only, and at record level its only mancozeb record is from an abstract."""
    r = pd.concat([RECORDS, records_frame([rec("S2", "k5", "molecule", "mancozeb", fulltext="abstract_only", rob="not_assessable")])],
                  ignore_index=True)
    ps = pd.concat([PAPER_STATUS, pd.DataFrame({"paper": ["k8"], "status": ["included"], "reason": ["include"], "decided_by": ["rule"],
                                                "matched_phrase": [""], "study_id": ["S2"]})])
    ft = FULLTEXT.assign(fulltext_status=["full", "abstract_only", "full", "abstract_only", "full", "full"])
    return r, ps, ft


def test_headline_json_uses_one_rule_for_abstract_only_a_study_with_a_full_text_report_is_not_abstract_only_anywhere():
    r, ps, ft = _mixed_study_case()
    w = headline_record(r, TARGETS, ps, ft)
    assert w["abstract_only_share"] == [0, 2] and w["n_abstract_only"] == 0
    assert (w["n_with_study_only_via_abstract_only"], w["n_with_study_only_via_abstract_only_of"]) == (0, 3)   # was 1 under the record rule
    assert w["n_abstract_only_naming_tier3_target"] == 0


@pytest.mark.parametrize("case", ["mixed", "abstract_only_study", "two_studies_one_full", "two_abstract_only_studies"])
def test_a_target_rests_only_on_abstract_only_studies_when_every_study_of_it_is_one_and_never_otherwise(case):
    r, ps, ft = _mixed_study_case()
    if case == "abstract_only_study":
        r, ps, ft = RECORDS, PAPER_STATUS, FULLTEXT
        r = pd.concat([r, records_frame([rec("S2", "k5", "molecule", "mancozeb", fulltext="abstract_only", rob="not_assessable")])], ignore_index=True)
    if case == "two_studies_one_full":      # mancozeb is studied by S1 (full text) and by S2 (abstract only): not only via abstracts
        r = pd.concat([RECORDS, records_frame([rec("S1", "k4", "molecule", "mancozeb"),
                                               rec("S2", "k5", "molecule", "mancozeb", fulltext="abstract_only", rob="not_assessable")])], ignore_index=True)
        ps, ft = PAPER_STATUS, FULLTEXT
    if case == "two_abstract_only_studies":
        r = pd.concat([RECORDS, records_frame([rec("S2", "k5", "molecule", "mancozeb", fulltext="abstract_only", rob="not_assessable"),
                                               rec("S2", "k5", "molecule", "ddt", fulltext="abstract_only", rob="not_assessable")])], ignore_index=True)
        ps, ft = PAPER_STATUS, FULLTEXT
    w = headline_record(r, TARGETS, ps, ft)
    n, of = w["abstract_only_share"]
    if n == 0:
        assert w["n_with_study_only_via_abstract_only"] == 0 and w["n_abstract_only_naming_tier3_target"] == 0
    expected = {"mixed": 0, "abstract_only_study": 1, "two_studies_one_full": 0, "two_abstract_only_studies": 1}[case]
    assert w["n_with_study_only_via_abstract_only"] == expected


def test_the_table_columns_name_their_own_unit_so_they_are_not_read_as_the_headline_share():
    r, ps, ft = _mixed_study_case()
    t = table3(r, TARGETS, hazard=_stub_hazard).set_index("active")
    assert "n_studies_abstract_only_for_molecule" in t.columns and "n_molecule_studies_abstract_only" not in t.columns
    assert t.loc["mancozeb", "n_studies_abstract_only_for_molecule"] == 1      # record level: its only mancozeb record is from an abstract
    assert headline_record(r, TARGETS, ps, ft)["abstract_only_share"] == [0, 2]  # study level: S2 has a full-text report


# ---- I5: ecological studies are not in any abstract-only count ---------------------------------------------------------------

def _eco_abstract_only_case():
    eco = [rec("E1", "k8", "molecule", "mancozeb", design="ecological", fulltext="abstract_only", rob="not_assessable"),
           rec("E1", "k8", "molecule", "ddt", design="ecological", fulltext="abstract_only", rob="not_assessable")]
    r = pd.concat([RECORDS, records_frame(eco)], ignore_index=True)
    ps = pd.concat([PAPER_STATUS, pd.DataFrame({"paper": ["k8"], "status": ["included"], "reason": ["include"], "decided_by": ["rule"],
                                                "matched_phrase": [""], "study_id": ["E1"]})])
    ft = FULLTEXT.assign(fulltext_status=["full", "abstract_only", "full", "abstract_only", "abstract_only", "full"])
    return r, ps, ft


def test_an_ecological_abstract_only_study_is_counted_as_a_study_but_never_as_naming_a_molecule():
    r, ps, ft = _eco_abstract_only_case()
    w = headline_record(r, TARGETS, ps, ft)
    assert w["abstract_only_share"] == [2, 3]                                  # S2 and E1 are abstract-only studies; there are three studies
    assert w["n_abstract_only_naming_tier3_target"] == 0 and w["n_abstract_only_naming_gap_target"] == 0
    assert (w["n_with_study_only_via_abstract_only"], w["n_with_study_only_via_abstract_only_of"]) == (0, 2)   # ddt and chlorpyrifos; not mancozeb


def test_an_ecological_abstract_only_study_is_not_in_a_table_s_abstract_only_column():
    r, _, _ = _eco_abstract_only_case()
    t3 = table3(r, TARGETS, hazard=_stub_hazard).set_index("active")
    assert t3["n_studies_abstract_only_for_molecule"].tolist() == [0, 0, 0]
    census = pd.DataFrame([("ddt", "rice", "registered_no_mrl", "field_crop")], columns=["pesticide_key", "crop_key", "category", "stratum"])
    assert table2(r, census, hazard=_stub_hazard).set_index("active").loc["ddt", "n_studies_abstract_only_for_molecule"] == 0


def test_the_molecule_column_needs_every_record_of_the_study_on_the_molecule_to_be_abstract_only():
    # S2 names mancozeb in an abstract-only report and again, as a separate record, in a full-text report: not abstract-only for mancozeb
    both = pd.concat([RECORDS, records_frame([rec("S2", "k5", "molecule", "mancozeb", fulltext="abstract_only", rob="not_assessable"),
                                              rec("S2", "k8", "molecule", "mancozeb", fulltext="full", name="mancozeb (full text)",
                                                  primary_paper="k5")])], ignore_index=True)
    t = table3(both, TARGETS, hazard=_stub_hazard).set_index("active")
    assert t.loc["mancozeb", ["n_molecule_studies", "n_studies_abstract_only_for_molecule"]].tolist() == [1, 0]
