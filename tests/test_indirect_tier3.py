"""Task 38 (DEV-34): the exploratory indirect-exposure sensitivity and the tier 3 basis of Table 3, two new committed outputs.

  outputs/indirect_exposure_sensitivity.csv   the primary measure (33 of 35 tier 3 pesticides with no study) recomputed with the indirect linkages set aside: 34 without the AMPA record, 35 without
                                              it and the antibody-titre records; exploratory and post hoc, the registered measure is unchanged
  outputs/table3_tier3_basis.csv              the tier 3 criteria each of the 35 meets (carbendazim: CLP mutagenicity 1B and reproductive toxicity 1B)
"""
import importlib
from pathlib import Path

import pandas as pd
import pytest

from pem.indirect import KINDS, LINKAGE_COLUMNS, check_linkages, read_linkages, scenarios, sensitivity_table
from pem.tier3 import epa_is_carcinogenic_or_likely, tier3_basis, tier3_criteria

ROOT = Path(__file__).resolve().parents[1]
step = importlib.import_module("25_indirect_tier3_basis")
t11 = importlib.import_module("11_tables")


def read(rel):
    return pd.read_csv(ROOT / rel, dtype=str, keep_default_na=False)


@pytest.fixture(scope="module")
def inputs():
    return t11.load_inputs(ROOT)


# ---- the curated linkage file -----------------------------------------------------------------------------------------------

def test_every_linked_record_exists_in_the_combined_records_and_is_a_main_layer_record():
    linkages = read_linkages(ROOT / "data/indirect_exposure_linkages.csv")
    records = read("data/extraction/records_combined.csv")
    check_linkages(linkages, records)                      # raises if a record is missing, not main layer, or names another active
    assert list(linkages.columns) == LINKAGE_COLUMNS and set(linkages["kind"]) == set(KINDS)
    main = records[records["layer"].eq("main")].set_index("record_id")
    assert all(main.loc[r, "layer"] == "main" for r in linkages["record_id"])


def test_the_file_lists_the_five_antibody_titre_records_and_the_one_ampa_record():
    linkages = read_linkages(ROOT / "data/indirect_exposure_linkages.csv")
    titre = linkages[linkages["kind"].eq("antibody_titre")]
    assert len(titre) == 5 and set(titre["record_id"].str.split(" | ", regex=False).str[0]) == {"pmid:30575301"}
    assert sorted(set(titre["active"])) == ["atrazine", "carbendazim", "diuron"]
    metabolite = linkages[linkages["kind"].eq("metabolite_not_specific")]
    assert list(metabolite["record_id"]) == ["pmid:41459846 | aminomethyl phosphonic acid | other_solid_cancer"] and list(metabolite["active"]) == ["glyphosate"]
    assert (linkages["what_was_measured"].str.len() > 20).all() and (linkages["checked_against"].str.len() > 10).all()


def test_the_checker_refuses_a_missing_record_a_biomarker_record_and_a_wrong_active():
    records = read("data/extraction/records_combined.csv")
    good = read_linkages(ROOT / "data/indirect_exposure_linkages.csv")
    with pytest.raises(ValueError, match="not a record"):
        check_linkages(good.assign(record_id=["pmid:0 | x | y"] + list(good["record_id"][1:])), records)
    biomarker = records[records["layer"].eq("biomarker")].iloc[0]
    with pytest.raises(ValueError, match="not a main-layer"):
        check_linkages(good.iloc[:1].assign(record_id=biomarker["record_id"], active=biomarker["active"]), records)
    with pytest.raises(ValueError, match="names"):
        check_linkages(good.iloc[:1].assign(active="glyphosate"), records)


def test_the_reader_refuses_an_unknown_kind_and_a_record_listed_twice(tmp_path):
    good = read("data/indirect_exposure_linkages.csv")
    good.assign(kind="other").to_csv(tmp_path / "a.csv", index=False)
    with pytest.raises(ValueError, match="unknown kind"):
        read_linkages(tmp_path / "a.csv")
    pd.concat([good, good.iloc[:1]]).to_csv(tmp_path / "b.csv", index=False)
    with pytest.raises(ValueError, match="twice"):
        read_linkages(tmp_path / "b.csv")


# ---- the sensitivity --------------------------------------------------------------------------------------------------------

def test_the_three_scenarios_are_33_34_and_35_of_35_computed_from_the_records(inputs):
    from pem.combined import split_unresolved
    records, _ = split_unresolved(inputs["records"])
    s = scenarios(records, t11.targets_of(inputs), read_linkages(ROOT / "data/indirect_exposure_linkages.csv"))
    assert s == {"registered": (33, 35), "without_metabolite": (34, 35), "without_both": (35, 35)}


def test_the_registered_scenario_is_the_registered_primary_measure():
    import json
    headline = json.loads((ROOT / "outputs/headline.json").read_text())
    table = read("outputs/indirect_exposure_sensitivity.csv").set_index("measure")
    assert int(table.loc["tier3_no_study_registered_rule", "n"]) == headline["n_no_study"] == 33
    assert int(table.loc["tier3_no_study_registered_rule", "of"]) == headline["n_targets"] == 35


def test_the_committed_sensitivity_file_holds_the_documented_values():
    t = read("outputs/indirect_exposure_sensitivity.csv")
    assert list(t.columns) == ["measure", "n", "of", "note"]
    v = {r.measure: (int(r.n), int(r.of)) for r in t.itertuples()}
    assert v == {"tier3_no_study_registered_rule": (33, 35), "tier3_no_study_excluding_metabolite_linkage": (34, 35),
                 "tier3_no_study_excluding_both_indirect_linkages": (35, 35),
                 "inverse_main_layer_records_that_are_antibody_titres": (5, 9), "main_layer_records_of_the_antibody_titre_paper": (5, 187)}
    assert all("exploratory" in n for n in t["note"][:3])


def test_the_nine_inverse_main_layer_records_include_exactly_the_five_titre_records():
    records = read("data/extraction/records_combined.csv")
    inverse = records[records["layer"].eq("main") & records["direction"].eq("inverse")]
    assert len(inverse) == 9 and int((inverse["primary_paper"] == "pmid:30575301").sum()) == 5


def test_the_files_are_what_the_step_computes(tmp_path):
    built = step.build(ROOT, tmp_path)
    assert set(built) == {"indirect_exposure_sensitivity", "table3_tier3_basis"}
    for name in built:
        assert (tmp_path / f"{name}.csv").read_bytes().replace(b"\r\n", b"\n") == (ROOT / f"outputs/{name}.csv").read_bytes().replace(b"\r\n", b"\n")


def test_the_sensitivity_changes_when_a_record_is_set_aside(inputs):
    """Dropping carbendazim's titre record from the linkage file alone cannot move the count past 34: the file, not a constant, decides."""
    from pem.combined import split_unresolved
    records, _ = split_unresolved(inputs["records"])
    linkages = read_linkages(ROOT / "data/indirect_exposure_linkages.csv")
    fewer = linkages[~linkages["record_id"].str.contains("carbendazim")]
    t = sensitivity_table(records, t11.targets_of(inputs), fewer).set_index("measure")
    assert int(t.loc["tier3_no_study_excluding_both_indirect_linkages", "n"]) == 34


# ---- the tier 3 basis -------------------------------------------------------------------------------------------------------

def test_the_basis_has_the_35_tier_3_pesticides_in_table_3s_order():
    basis, table3 = read("outputs/table3_tier3_basis.csv"), read("outputs/table3.csv")
    assert list(basis.columns) == ["active", "clp_carc", "clp_muta", "clp_repr", "eu_ed", "iarc_group", "epa_descriptor", "who_class", "tier3_criteria_met"]
    assert len(basis) == 35 and list(basis["active"]) == list(table3["active"])


def test_every_one_of_the_35_meets_at_least_one_tier_3_criterion_and_the_inputs_are_the_pinned_ones():
    basis = read("outputs/table3_tier3_basis.csv")
    pinned = read("data/pinned/pesticide_hazard.csv").set_index("pesticide_key")
    assert (basis["tier3_criteria_met"].str.len() > 0).all()
    for row in basis.itertuples():
        p = pinned.loc[row.active]
        assert p["tier"] == "3"
        assert (row.clp_carc, row.clp_muta, row.clp_repr, row.eu_ed, row.iarc_group, row.epa_descriptor, row.who_class) == \
               (p["clp_carc"], p["clp_muta"], p["clp_repr"], p["eu_ed"], p["iarc_group"], p["epa_descriptor"], p["who_class"])
        assert tier3_criteria(p.to_dict()), row.active


def test_the_rule_meets_no_criterion_for_any_pesticide_study_25_did_not_put_in_tier_3():
    pinned = read("data/pinned/pesticide_hazard.csv")
    other = pinned[~pinned["tier"].eq("3")]
    assert len(other) == 191 and not [k for k, r in zip(other["pesticide_key"], other.to_dict("records")) if tier3_criteria(r)]


def test_carbendazim_is_tier_3_through_mutagenicity_and_reproductive_toxicity_1b():
    basis = read("outputs/table3_tier3_basis.csv").set_index("active")
    text = basis.loc["carbendazim", "tier3_criteria_met"]
    assert "mutagenicity 1B" in text and "reproductive toxicity 1B" in text
    assert basis.loc["glyphosate", "tier3_criteria_met"] == "IARC Group 2A"


def test_the_criteria_function_on_hand_written_rows():
    assert tier3_criteria({"clp_carc": "1A"}) == ["CLP carcinogenicity 1A"]
    assert tier3_criteria({"clp_carc": "2", "clp_repr": "2", "iarc_group": "2B", "who_class": "II", "epa_descriptor": "Suggestive Evidence Of Carcinogenic Potential."}) == []
    assert tier3_criteria({"iarc_group": "1"}) == ["IARC Group 1"] and tier3_criteria({"who_class": "Ia"}) == ["WHO class Ia"]
    assert tier3_criteria({"eu_ed": "yes"}) == ["EU endocrine disruptor"] and tier3_criteria({"eu_ed": "no"}) == []
    assert epa_is_carcinogenic_or_likely("Likely to Be Carcinogenic to Humans.") and epa_is_carcinogenic_or_likely("Group B--Probable Human Carcinogen.")
    assert not epa_is_carcinogenic_or_likely("Not Likely To Be Carcinogenic To Humans.") and not epa_is_carcinogenic_or_likely("Group C--Possible Human Carcinogen.")


def test_a_tier_3_pesticide_that_meets_no_criterion_stops_the_build():
    hazard = read("data/pinned/pesticide_hazard.csv")
    broken = hazard.assign(clp_muta=["" if k == "carbendazim" else m for k, m in zip(hazard["pesticide_key"], hazard["clp_muta"])],
                           clp_repr=["" if k == "carbendazim" else m for k, m in zip(hazard["pesticide_key"], hazard["clp_repr"])])
    targets = pd.DataFrame({"active": ["carbendazim"], "tier": ["3"]})
    with pytest.raises(ValueError, match="meets none"):
        tier3_basis(targets, broken)
