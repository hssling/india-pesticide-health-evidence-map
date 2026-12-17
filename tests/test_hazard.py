from pathlib import Path

import pandas as pd
import pytest

from pem.hazard import FLAGS, hazard_of, merge_values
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
def test_active_found_in_no_source_has_empty_flags():
    h = hazard_of("compound-not-in-any-source")
    assert h["tier"] is None and h["basis"] == "not tiered by study 25"
    assert all(h[f] == "" for f in FLAGS) and h["ache_inhibitor"] == ""


def test_merge_values_ignores_blanks_and_keeps_disagreement_visible():
    assert merge_values(["", "2A", ""]) == "2A" and merge_values([]) == ""
    assert merge_values(["2A", "2A"]) == "2A"
    assert merge_values(["2B", "1"]) == "1 | 2B"


def test_every_molecule_id_is_a_valid_cas_number_of_a_known_active():
    ids = pd.read_csv(DATA / "molecule_ids.csv", dtype=str, keep_default_na=False)
    assert ids["active"].is_unique
    assert all(cas_numbers(c) == (c,) for c in ids["cas"])
    assert all(class_of(a) for a in ids["active"])
