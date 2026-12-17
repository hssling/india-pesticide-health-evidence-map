from pathlib import Path

import pandas as pd
import pytest

from pem.hazard import FLAGS, NOT_MATCHED, hazard_of, merge_values
from pem.hazard_sources import cas_numbers
from pem.names import class_of

DATA = Path(__file__).resolve().parents[1] / "data"
PINNED = pd.read_csv(DATA / "pinned/pesticide_hazard.csv", dtype=str, keep_default_na=False).set_index("pesticide_key")
UNGRADED = ["ddt", "endosulfan", "hch", "lindane", "aldrin", "dieldrin", "malathion", "monocrotophos", "atrazine",
            "2,4-d", "carbaryl", "maneb"]
KEYS = {"tier", "iarc_group", "epa_descriptor", "clp_carc", "clp_stot_re_ns", "who_class", "ache_inhibitor", "basis"}
needs_raw = pytest.mark.skipif(not (DATA.parent / "data_raw/sources/iarc_list.csv").exists(),
                               reason="raw sources not on this machine")


def test_graded_active_carries_the_study_25_tier():
    h = hazard_of("chlorpyrifos")
    assert set(h) == KEYS and h["basis"] == "study 25 tier" and h["tier"] == PINNED.loc["chlorpyrifos", "tier"]
    assert h["ache_inhibitor"] is True
    assert hazard_of("glyphosate")["tier"] == PINNED.loc["glyphosate", "tier"]


def test_graded_flags_are_the_pinned_ones_and_never_nan():
    for key in ("abamectin", "1-methylcyclopropene"):
        h = hazard_of(key)
        assert all(h[f] == PINNED.loc[key, f] for f in FLAGS) and all(isinstance(h[f], str) for f in FLAGS)


def test_ache_flag_from_class_agrees_with_study_25_on_every_graded_active():
    pinned_yes = {k for k, v in PINNED["ache_inhibitor"].items() if v == "yes"}
    from_class = {k for k in PINNED.index if class_of(k) in ("organophosphate", "carbamate")}
    assert pinned_yes == from_class


def test_twelve_named_molecules_are_ungraded_in_study_25():
    assert not set(UNGRADED) & set(PINNED.index)


@needs_raw
def test_ddt_is_read_from_published_classifications_not_tiered():
    h = hazard_of("ddt")
    assert h["basis"] == "not tiered by study 25" and h["tier"] is None
    assert h["iarc_group"] == "2A" and h["clp_carc"] == "2" and h["who_class"] == "II"


@needs_raw
def test_malathion_is_an_ache_inhibitor():
    assert hazard_of("malathion")["ache_inhibitor"] is True
    assert hazard_of("atrazine")["ache_inhibitor"] is False


@needs_raw
@pytest.mark.parametrize("active", UNGRADED)
def test_ungraded_molecules_never_get_a_tier(active):
    h = hazard_of(active)
    assert h["tier"] is None and h["basis"] == "not tiered by study 25" and set(h) == KEYS
    assert all(isinstance(h[f], str) for f in FLAGS)
    assert any(h[f] for f in FLAGS), "a published flag exists for every named molecule"


@needs_raw
def test_pointer_rows_do_not_hide_a_classification():
    # IARC lists aldrin as "see dieldrin" with no group; the group sits on the combined dieldrin entry
    assert hazard_of("aldrin")["iarc_group"] == hazard_of("dieldrin")["iarc_group"] == "2A"
    assert hazard_of("hch")["iarc_group"] == "2B" and hazard_of("lindane")["iarc_group"] == "1"


@needs_raw
def test_active_that_cannot_be_searched_is_marked_not_matched_not_blank():
    h = hazard_of("compound-not-in-any-source")
    assert h["tier"] is None and h["basis"] == "not tiered by study 25"
    assert all(h[f] == NOT_MATCHED for f in FLAGS) and h["ache_inhibitor"] == ""


@needs_raw
def test_blank_means_searched_and_not_classified_not_matched_means_not_searched():
    assert NOT_MATCHED == "not matched"          # pinned to the literal, so reverting the constant to "" fails
    searched = hazard_of("ddt")                 # has a CAS number; the EPA cancer report does not list DDT
    unsearched = hazard_of("pentachlorophenol")  # in the taxonomy and ungraded, but no CAS number in molecule_ids.csv
    assert "pentachlorophenol" not in PINNED.index
    assert searched["epa_descriptor"] == "" and unsearched["epa_descriptor"] == NOT_MATCHED
    assert searched["clp_stot_re_ns"] == ""  # ECHA lists DDT, with no nervous-system STOT RE flag


@needs_raw
def test_chlorbenzilate_and_245t_are_matched_by_cas():
    assert hazard_of("chlorbenzilate")["iarc_group"] != NOT_MATCHED
    h = hazard_of("2,4,5-t")
    assert h["who_class"] != NOT_MATCHED and h["clp_carc"] != NOT_MATCHED


@needs_raw
def test_every_cas_in_molecule_ids_is_found_in_a_source_under_a_matching_name():
    from pem.hazard import _SOURCES, _source
    ids = pd.read_csv(DATA / "molecule_ids.csv", dtype=str, keep_default_na=False)
    records = [r for sid in _SOURCES for r in _source(sid)]
    missing = [a for a, c in zip(ids["active"], ids["cas"]) if not any(c in r.cas for r in records)]
    assert not missing, f"CAS number found in no archived source (check for a typo): {missing}"


def test_molecule_ids_cover_the_organochlorine_and_organophosphate_taxonomy_that_study_25_did_not_grade():
    ids = set(pd.read_csv(DATA / "molecule_ids.csv", dtype=str)["active"])
    tax = pd.read_csv(DATA / "class_taxonomy.csv", keep_default_na=False)
    wanted = {a for a, c in zip(tax["active"], tax["cls"])
              if c in ("organochlorine", "organophosphate") and a not in PINNED.index}
    assert wanted <= ids, sorted(wanted - ids)


def test_merge_values_ignores_blanks_and_keeps_disagreement_visible():
    assert merge_values(["", "2A", ""]) == "2A" and merge_values([]) == ""
    assert merge_values(["2A", "2A"]) == "2A"
    assert merge_values(["2B", "1"]) == "1 | 2B"


def test_every_molecule_id_is_a_valid_cas_number_of_a_known_active():
    ids = pd.read_csv(DATA / "molecule_ids.csv", dtype=str, keep_default_na=False)
    assert ids["active"].is_unique
    assert all(cas_numbers(c) == (c,) for c in ids["cas"])
    assert all(class_of(a) for a in ids["active"])
