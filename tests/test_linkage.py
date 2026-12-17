from pathlib import Path

import pandas as pd
import pytest

from pem.linkage import gap_targets, register_to_studies, status_shares, studies_to_register

DATA = Path(__file__).resolve().parents[1] / "data"
COLS = ["study_id", "layer", "design_group", "level", "active", "cls", "outcome_group", "direction", "rob_tier"]


def _rec(study, level, active="", cls="", layer="main", design="cross_sectional", outcome="cancer", direction="positive"):
    return (study, layer, design, level, active, cls, outcome, direction, "moderate")


recs_fx = pd.DataFrame([
    # S1 names the class organochlorines and, separately, three members of it
    _rec("S1", "class", cls="organochlorine"), _rec("S1", "molecule", "ddt"), _rec("S1", "molecule", "hch"),
    _rec("S1", "molecule", "endosulfan", direction="null"),
    # S2: one molecule, three outcome groups
    _rec("S2", "molecule", "chlorpyrifos", design="cohort", outcome="parkinson"),
    _rec("S2", "molecule", "chlorpyrifos", design="cohort", outcome="dementia", direction="null"),
    _rec("S2", "molecule", "chlorpyrifos", design="cohort", outcome="als"),
    # S3 is ecological; S4 measures biomarkers of chlorpyrifos; S5 says only "pesticides"
    _rec("S3", "molecule", "endosulfan", design="ecological"),
    _rec("S4", "molecule", "chlorpyrifos", layer="biomarker"),
    _rec("S5", "unspecified"),
], columns=COLS)
targets_fx = pd.DataFrame({"active": ["ddt", "dicofol", "mancozeb", "chlorpyrifos"], "tier": ["3", "2", "3", "3"],
                           "n_food_pairs_no_mrl": [2, 1, 3, 3],
                           "cls": ["organochlorine", "organochlorine", "dithiocarbamate", "organophosphate"]})
hazard_fx = pd.DataFrame({"pesticide_key": ["mancozeb", "chlorpyrifos", "dicofol", "ddt", "carbofuran", "atrazine", "paraquat"],
                          "tier": ["3", "3", "2", "3", "1", "3", "data_poor"]})
census_fx = pd.DataFrame([
    ("mancozeb", "rice", "registered_no_mrl", "field_crop"), ("mancozeb", "tea", "registered_with_mrl", "field_crop"),
    ("chlorpyrifos", "sugarcane", "registered_no_mrl", "field_crop"),
    ("chlorpyrifos", "rice", "registered_with_mrl", "field_crop"),
    ("chlorpyrifos", "brinjal", "registered_with_mrl", "field_crop"),
    ("dicofol", "tomato", "registered_no_mrl", "field_crop"),
    ("ddt", "rice", "registered_with_mrl", "field_crop"),        # tier 3 but every food pair has a limit
    ("carbofuran", "rice", "registered_no_mrl", "field_crop"),   # a pair without a limit, but tier 1
    ("atrazine", "household", "registered_no_mrl", "non_food"),  # tier 3, but not a food pair
    ("paraquat", "rice", "registered_no_mrl", "field_crop"),     # no tier
], columns=["pesticide_key", "crop_key", "category", "stratum"])


def _stub_hazard(active):
    return {"tier": "3", "basis": "study 25 tier", "iarc_group": "2A", "epa_descriptor": "", "clp_carc": "", "clp_stot_re_ns": "",
            "who_class": "II", "ache_inhibitor": False}


def test_class_and_members_never_double_count():
    out = register_to_studies(recs_fx, targets_fx).set_index("active")
    assert out.loc["ddt", ["n_molecule_studies", "n_class_only_studies"]].tolist() == [1, 0]
    assert out.loc["dicofol", ["n_molecule_studies", "n_class_only_studies"]].tolist() == [0, 1]


def test_zero_rows_are_zero():
    out = register_to_studies(recs_fx, targets_fx).set_index("active")
    assert out.loc["mancozeb"].filter(like="n_").tolist() == [0, 0, 0]
    assert out[[c for c in out if c.startswith("n_")]].dtypes.map(pd.api.types.is_integer_dtype).all()


def test_ecological_and_biomarker_kept_apart():
    t2 = studies_to_register(recs_fx, census_fx, hazard=_stub_hazard).set_index("active")
    assert t2.loc["endosulfan", "n_studies"] == 1           # the ecological study is not counted
    out = register_to_studies(recs_fx, targets_fx).set_index("active")
    assert out.loc["chlorpyrifos", "n_biomarker_studies"] == 1
    assert out.loc["chlorpyrifos", "n_molecule_studies"] == 1   # the biomarker study is not a molecule study


def test_studies_not_records():
    # S2 reports chlorpyrifos with three outcome groups
    t2 = studies_to_register(recs_fx, census_fx, hazard=_stub_hazard).set_index("active")
    assert t2.loc["chlorpyrifos", ["n_studies", "n_records"]].tolist() == [1, 3]
    assert t2.loc["chlorpyrifos", "directions"] == "positive 2; null 1"


def test_studies_to_register_carries_status_crops_and_hazard():
    t2 = studies_to_register(recs_fx, census_fx, hazard=_stub_hazard).set_index("active")
    assert set(t2.index) == {"ddt", "hch", "endosulfan", "chlorpyrifos"}   # molecule level, main layer only
    assert t2.loc["chlorpyrifos", ["status", "n_food_crops", "n_food_pairs_no_mrl"]].tolist() == [
        "restricted_registered", 3, 1]
    assert "ber, citrus and tobacco" in t2.loc["chlorpyrifos", "use_note"]
    assert t2.loc["ddt", "use_note"].startswith("banned for agriculture")
    assert t2.loc["endosulfan", ["status", "n_food_crops", "n_food_pairs_no_mrl"]].tolist() == ["banned", 0, 0]
    assert t2.loc["ddt", ["hazard_basis", "iarc_group", "who_class"]].tolist() == ["study 25 tier", "2A", "II"]


def test_ecological_studies_are_excluded_from_molecule_and_class_only_counts():
    eco = pd.DataFrame([_rec("E1", "molecule", "mancozeb", design="ecological"),
                        _rec("E2", "class", cls="dithiocarbamate", design="ecological"),
                        _rec("E3", "class", cls="organochlorine", design="ecological"),
                        _rec("E3", "molecule", "ddt", design="ecological")], columns=COLS)
    out = register_to_studies(pd.concat([recs_fx, eco]), targets_fx).set_index("active")
    assert out.loc["mancozeb"].filter(like="n_").tolist() == [0, 0, 0]
    assert out.loc["ddt", ["n_molecule_studies", "n_class_only_studies"]].tolist() == [1, 0]  # S1 only
    assert out.loc["dicofol", "n_class_only_studies"] == 1                                   # S1 only, not E3
    t2 = studies_to_register(pd.concat([recs_fx, eco]), census_fx, hazard=_stub_hazard)
    assert "mancozeb" not in set(t2["active"]) and t2.set_index("active").loc["ddt", "n_studies"] == 1


def test_n_food_crops_counts_registered_food_pairs_only():
    census = pd.DataFrame([
        ("mancozeb", "rice", "registered_no_mrl", "field_crop"), ("mancozeb", "tea", "registered_with_mrl", "field_crop"),
        ("mancozeb", "tea", "registered_with_mrl", "field_crop"),      # the same crop twice counts once
        ("mancozeb", "wheat", "mrl_not_registered", "field_crop"),     # a limit exists but it is not registered on wheat
        ("mancozeb", "household", "", "non_food"), ("mancozeb", "milk", "", "animal_food"),
        ("mancozeb", "household", "registered_no_mrl", "non_food"),  # registered, no limit, but not a food pair
    ], columns=["pesticide_key", "crop_key", "category", "stratum"])
    recs = pd.DataFrame([_rec("S1", "molecule", "mancozeb")], columns=COLS)
    row = studies_to_register(recs, census, hazard=_stub_hazard).iloc[0]
    assert (row["n_food_crops"], row["n_food_pairs_no_mrl"]) == (2, 1)


def test_unspecified_never_counts_for_a_target():
    only = recs_fx[recs_fx["study_id"].isin(["S5"])]
    out = register_to_studies(only, targets_fx)
    assert out.filter(like="n_").sum().sum() == 0
    assert studies_to_register(only, census_fx, hazard=_stub_hazard).empty


def test_class_only_counts_a_study_once_however_many_class_records():
    recs = pd.DataFrame([_rec("S9", "class", cls="organochlorine", outcome="a"),
                         _rec("S9", "class", cls="organochlorine", outcome="b"),
                         _rec("S9", "class", cls="organophosphate")], columns=COLS)
    out = register_to_studies(recs, targets_fx).set_index("active")
    assert out.loc["ddt", "n_class_only_studies"] == 1 and out.loc["chlorpyrifos", "n_class_only_studies"] == 1
    assert out.loc["mancozeb", "n_class_only_studies"] == 0


def test_gap_targets_require_food_pair_without_limit():
    assert set(gap_targets(hazard_fx, census_fx).active) == {"mancozeb", "chlorpyrifos", "dicofol"}


def test_gap_targets_columns_and_order():
    out = gap_targets(hazard_fx, census_fx)
    assert out.columns.tolist() == ["active", "tier", "n_food_pairs_no_mrl", "cls"]
    assert out["active"].tolist() == ["chlorpyrifos", "mancozeb", "dicofol"]  # tier 3 first, then tier 2
    assert out.set_index("active").loc["mancozeb", ["tier", "n_food_pairs_no_mrl", "cls"]].tolist() == [
        "3", 1, "dithiocarbamate"]


def test_status_shares_count_each_study_once_per_group_and_keep_zeros():
    out = status_shares(recs_fx).set_index("fig3_group")["n_studies"]
    # S1: ddt is banned for agriculture, hch and endosulfan banned, plus the class -> banned_or_withdrawn + class_only.
    # S3 is ecological (endosulfan) and is not counted (D-7: the population of Fig. 3's no-study share).
    assert out.to_dict() == {"registered": 1, "banned_or_withdrawn": 1, "refused_or_never_registered": 0,
                             "class_only": 1, "unspecified": 1}


def test_malformed_records_are_refused():
    bad = recs_fx.copy()
    bad.loc[0, "direction"] = "protective"
    with pytest.raises(ValueError, match="direction"):
        register_to_studies(bad, targets_fx)
    with pytest.raises(ValueError, match="columns"):
        register_to_studies(recs_fx.drop(columns="rob_tier"), targets_fx)
    plural = recs_fx.copy()
    plural.loc[0, "cls"] = "organochlorines"
    with pytest.raises(ValueError, match="known class"):
        register_to_studies(plural, targets_fx)
    for missing in (None, "  "):
        nostudy = recs_fx.copy()
        nostudy.loc[2, "study_id"] = missing
        with pytest.raises(ValueError, match="study_id"):
            register_to_studies(nostudy, targets_fx)
    noname = recs_fx.copy()
    noname.loc[1, "active"] = ""
    with pytest.raises(ValueError, match="no active"):
        register_to_studies(noname, targets_fx)


def test_full_gap_targets_counts():
    """Register data only, no literature: the 35 tier 3 and 91 tier 2 disclosed in the design document."""
    hazard = pd.read_csv(DATA / "pinned/pesticide_hazard.csv", dtype=str, keep_default_na=False)
    census = pd.read_csv(DATA / "pinned/census_pairs.csv", dtype=str, keep_default_na=False)
    out = gap_targets(hazard, census)
    assert out["tier"].value_counts().to_dict() == {"3": 35, "2": 91}
    assert out["active"].is_unique and (out["n_food_pairs_no_mrl"] > 0).all()


# ---- headline, Fig. 3 share, ecological coverage, layer overlap (bundle C fix round) ----
from pem.linkage import REFUTED_AT, ecological_coverage, headline, layer_overlap, no_study_share  # noqa: E402


# real taxonomy actives: a molecule-level record whose active is not a taxonomy key is refused (E-6)
A = ["abamectin", "acephate", "acetamiprid", "aclonifen", "ametryn", "anilofos", "azinphos-ethyl", "bendiocarb", "bifenthrin",
     "bitertanol", "boscalid", "bromadiolone", "bupirimate", "captan", "carbaryl", "carbendazim", "carbosulfan", "chlorfenapyr",
     "chlorothalonil", "clomazone", "clothianidin", "cyanamide", "cyfluthrin", "cypermethrin", "dazomet", "diazinon", "dicamba",
     "dimethoate", "diquat", "disulfoton", "edifenphos", "endrin", "epn", "ethion", "fenazaquin", "fenpropathrin", "fipronil"]


def _targets(n_tier3, n_tier2=0):
    acts = [A[i] for i in range(n_tier3 + n_tier2)]
    return pd.DataFrame({"active": acts, "tier": ["3"] * n_tier3 + ["2"] * n_tier2, "n_food_pairs_no_mrl": 1,
                         "cls": ["organochlorine"] * (n_tier3 + n_tier2)})


def test_headline_counts_only_main_individual_molecule_studies_and_the_three_sensitivities_are_separate():
    t = _targets(4, 1)
    recs = pd.DataFrame([
        _rec("S1", "molecule", A[0]),                                   # counts for a0
        _rec("S2", "class", cls="organochlorine"),                      # class only: a1, a2, a3 (a0 is named)
        _rec("S3", "molecule", A[1], layer="biomarker"),                # biomarker: a1
        _rec("S4", "molecule", A[2], design="ecological"),              # ecological: a2
        _rec("S5", "unspecified"),
    ], columns=COLS)
    h = headline(recs, t)
    assert h == {"n_targets": 4, "n_no_study": 3, "n_with_study": 1, "sensitivity_class": 0,
                 "n_class_not_applicable": 0, "sensitivity_class_applies_to": 4, "sensitivity_biomarker": 2, "sensitivity_ecological": 2, "refuted": False}
    assert no_study_share(recs, t, "3") == (3, 4) and no_study_share(recs, t, "2") == (1, 1)
    assert ecological_coverage(recs, t).set_index("active")["n_ecological_studies"].to_dict() == {
        A[0]: 0, A[1]: 0, A[2]: 1, A[3]: 0, A[4]: 0}


def test_a_study_in_both_layers_counts_for_a_molecule_only_through_its_main_layer_records():
    t = _targets(3)
    recs = pd.DataFrame([
        _rec("S1", "molecule", A[0]),                                   # S1 names a0 in the main layer
        _rec("S1", "molecule", A[1], layer="biomarker"),                # ... and a1 only in a biomarker record
        _rec("S2", "molecule", A[2], layer="biomarker"),                # S2 is biomarker only
    ], columns=COLS)
    h = headline(recs, t)
    assert h["n_with_study"] == 1 and h["n_no_study"] == 2              # a1 and a2 have no main-layer study
    assert h["sensitivity_biomarker"] == 0                              # counting biomarker records reaches both
    assert layer_overlap(recs) == 1


def test_the_hypothesis_is_refuted_at_eighteen_of_thirty_five_and_not_at_seventeen():
    t = _targets(35)
    def with_studies(k):
        return pd.DataFrame([_rec(f"S{i}", "molecule", A[i]) for i in range(k)], columns=COLS)
    assert REFUTED_AT == 18
    assert headline(with_studies(17), t)["refuted"] is False and headline(with_studies(17), t)["n_no_study"] == 18
    assert headline(with_studies(18), t)["refuted"] is True and headline(with_studies(18), t)["n_no_study"] == 17
    assert headline(with_studies(0), t)["n_no_study"] == 35


def test_layer_overlap_counts_studies_with_records_in_both_layers():
    recs = pd.DataFrame([_rec("S1", "molecule", "ddt"), _rec("S1", "molecule", "ddt", layer="biomarker"),
                         _rec("S2", "molecule", "ddt"), _rec("S3", "molecule", "hch", layer="biomarker")], columns=COLS)
    assert layer_overlap(recs) == 1


# ---- bundle D (whole-branch review of the frozen surface) ----
from pem import linkage  # noqa: E402


def test_status_shares_uses_the_same_population_as_the_share_it_is_plotted_against():
    """D-7 (I-7): Fig. 3 puts status_shares beside no_study_share; ecological studies are in neither."""
    recs = pd.DataFrame([
        _rec("S1", "molecule", "chlorpyrifos", design="cohort"),
        _rec("S2", "molecule", "ddt", design="ecological"),             # ecological, organochlorine, banned for agriculture
        _rec("S3", "molecule", "endosulfan", design="ecological"),
        _rec("S3", "molecule", "chlorpyrifos", design="ecological"),
        _rec("S4", "molecule", "endosulfan", design="case_control"),
        _rec("S5", "molecule", "ddt", layer="biomarker"),               # biomarker layer: not in the main-layer shares
    ], columns=COLS)
    out = status_shares(recs).set_index("fig3_group")["n_studies"].to_dict()
    assert out == {"registered": 1, "banned_or_withdrawn": 1, "refused_or_never_registered": 0, "class_only": 0,
                   "unspecified": 0}


def _pinned():
    hazard = pd.read_csv(DATA / "pinned/pesticide_hazard.csv", dtype=str, keep_default_na=False)
    census = pd.read_csv(DATA / "pinned/census_pairs.csv", dtype=str, keep_default_na=False)
    return hazard, census


def test_the_class_column_is_not_applicable_where_the_class_cannot_host_a_study():
    """D-8 (I-8): `other` is a residual bucket no study is ever recorded under, so a 0 there is not a finding."""
    t = pd.DataFrame({"active": ["carbendazim", "ddt"], "tier": ["3", "3"], "n_food_pairs_no_mrl": [1, 1],
                      "cls": ["other", "organochlorine"]})
    recs = pd.DataFrame([_rec("S1", "class", cls="organochlorine")], columns=COLS)
    out = register_to_studies(recs, t).set_index("active")
    assert out.loc["carbendazim", "n_class_only_studies"] == "n/a"      # never 0
    assert out.loc["ddt", "n_class_only_studies"] == 1
    assert out.loc["carbendazim", "n_molecule_studies"] == 0            # the molecule count is a real zero


def test_a_class_level_record_cannot_be_filed_under_other():
    bad = pd.DataFrame([_rec("S1", "class", cls="other")], columns=COLS)
    with pytest.raises(ValueError, match="other"):
        register_to_studies(bad, targets_fx)


def test_headline_discloses_how_many_targets_the_class_sensitivity_cannot_differ_for():
    t = pd.DataFrame({"active": [A[0], A[1], A[2], A[3]], "tier": ["3"] * 4, "n_food_pairs_no_mrl": 1,
                      "cls": ["other", "other", "organochlorine", "organochlorine"]})
    recs = pd.DataFrame([_rec("S1", "class", cls="organochlorine")], columns=COLS)
    h = headline(recs, t)
    assert h["n_class_not_applicable"] == 2 and h["sensitivity_class_applies_to"] == 2
    assert h["n_no_study"] == 4 and h["sensitivity_class"] == 2        # the two `other` rows keep the primary value
    assert linkage.NOT_APPLICABLE == "n/a"


def test_how_many_pinned_targets_have_a_class_column_that_carries_no_information():
    """The plan discloses these counts (24 of 35 tier 3, 83 of 126); they are read from the pinned tables."""
    out = gap_targets(*_pinned())
    other = out["cls"].eq("other")
    assert (int(other[out["tier"].eq("3")].sum()), int(out["tier"].eq("3").sum())) == (24, 35)
    assert (int(other.sum()), len(out)) == (83, 126)
    table = register_to_studies(pd.DataFrame(columns=COLS), out)
    assert int(table["n_class_only_studies"].eq("n/a").sum()) == 83
    assert table.loc[~other.to_numpy(), "n_class_only_studies"].map(lambda v: isinstance(v, int)).all()


def test_the_915_depends_on_not_filtering_registered_pesticide_and_a_filter_would_give_908():
    """D-10: seven registered_no_mrl food rows carry registered_pesticide = False (ethaboxam x2, ipconazole x4,
    tolpyralate). `_food_pairs` deliberately does not filter on that column: including them reproduces study 24's published
    915; filtering would give 908. Both numbers are pinned here so a change cannot switch them silently."""
    _, census = _pinned()
    pairs = linkage._food_pairs(census)
    assert len(pairs) == 1689 and len(linkage._food_no_mrl(census)) == 915
    no_mrl = linkage._food_no_mrl(census)
    unregistered = no_mrl[no_mrl["registered_pesticide"].eq("False")]
    assert len(unregistered) == 7 and sorted(unregistered["pesticide_key"].unique()) == ["ethaboxam", "ipconazole", "tolpyralate"]
    assert len(no_mrl[no_mrl["registered_pesticide"].eq("True")]) == 908


def test_a_molecule_level_record_must_name_a_taxonomy_active():
    """E-6 (final review M-2): an unknown active would otherwise be silently uncounted (35 of 35 'no study')."""
    for bad_active in ("glyphosate-ammonium", "not-a-pesticide", "Glyphosate"):
        bad = pd.DataFrame([_rec("S1", "molecule", bad_active)], columns=COLS)
        with pytest.raises(ValueError, match="taxonomy"):
            headline(bad, _targets(3))
    ok = pd.DataFrame([_rec("S1", "molecule", "glyphosate")], columns=COLS)
    assert headline(ok, _targets(3))["n_no_study"] == 3
