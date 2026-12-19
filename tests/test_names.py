import csv
import re
from pathlib import Path

import pandas as pd
import pytest

from pem.names import class_of, fig3_group, resolve, status_today

needs_raw = pytest.mark.skipif(not (Path(__file__).resolve().parents[1] / "data_raw" / "sources" / "iarc_list.csv").exists(),
                               reason="raw sources not on this machine: studies_to_register reads the hazard sources under data_raw/")

DATA = Path(__file__).resolve().parents[1] / "data"
CLASSES = {"organochlorine", "organophosphate", "carbamate", "dithiocarbamate", "pyrethroid", "neonicotinoid", "azole",
           "phenoxy", "bipyridyl", "triazine", "other"}


def test_body_burden_names():
    assert resolve("p,p'-DDE").active == "ddt"
    assert resolve("beta-HCH").active == "hch" and resolve("Total HCH").active == "hch"
    assert resolve("gamma-HCH").active == "lindane" and resolve("Lindane").active == "lindane"
    assert resolve("Heptachlor epoxide").active == "heptachlor"


def test_class_and_unspecified():
    r = resolve("organochlorine pesticides")
    assert (r.level, r.active, r.cls) == ("class", None, "organochlorine")
    assert resolve("dialkyl phosphates").cls == "organophosphate"
    assert resolve("pesticides").level == "unspecified"
    assert resolve("agrochemical exposure").level == "unspecified"


def test_registered_spellings_reach_study24_keys():
    assert resolve("Chlorpyriphos").active == resolve("chlorpyrifos").active == "chlorpyrifos"
    assert resolve("Mancozeb").level == "molecule" and class_of("mancozeb") == "dithiocarbamate"


def test_ddt_split_status():
    status, note = status_today("ddt")
    assert status == "restricted_registered" and "public-health" in note
    assert fig3_group(status, "molecule", active="ddt") == "banned_or_withdrawn"


def test_fenitrothion_groups_with_ddt_and_names_its_remaining_use():
    status, note = status_today("fenitrothion")
    assert status == "restricted_registered" and "locust" in note and "public health" in note
    assert fig3_group(status, "molecule", active="fenitrothion") == "banned_or_withdrawn"


def test_ordinary_restricted_active_stays_registered():
    status, note = status_today("chlorpyrifos")  # banned on ber, citrus and tobacco only
    assert fig3_group(status, "molecule", active="chlorpyrifos") == "registered"


def test_the_flag_decides_the_group_for_every_restricted_active():
    rows = list(csv.DictReader(open(DATA / "restriction_notes.csv", encoding="utf-8")))
    for r in rows:
        expected = "banned_or_withdrawn" if r["agriculture_banned"] == "True" else "registered"
        assert fig3_group("restricted_registered", "molecule", active=r["active"]) == expected, r["active"]


def test_every_restriction_row_decides_agriculture_banned():
    rows = list(csv.DictReader(open(DATA / "restriction_notes.csv", encoding="utf-8")))
    assert len(rows) == 16 and all(r["agriculture_banned"] in ("True", "False") for r in rows)
    assert all(r["use_note"] for r in rows)
    assert {r["active"] for r in rows if r["agriculture_banned"] == "True"} == {"ddt", "fenitrothion"}


def test_fig3_groups():
    # `active` is required for a restricted active: the group depends on the agriculture_banned flag,
    # so there is no safe default. Amended 17 Dec 2026 (ruling: no silent wrong group).
    with pytest.raises(ValueError):
        fig3_group("restricted_registered", "molecule")
    assert fig3_group("restricted_registered", "molecule", active="chlorpyrifos") == "registered"
    assert fig3_group("restricted_registered", "molecule", active="fenitrothion") == "banned_or_withdrawn"
    with pytest.raises(KeyError):  # restricted, but no row in restriction_notes.csv
        fig3_group("restricted_registered", "molecule", active="not-a-listed-active")
    with pytest.raises(TypeError):  # active is keyword-only
        fig3_group("restricted_registered", "molecule", "", "ddt")
    assert fig3_group("registered_with_banned_formulation", "molecule") == "registered"
    assert fig3_group("refused", "molecule") == "refused_or_never_registered"
    assert fig3_group("", "class") == "class_only"


# D-3 (final review I-3, dated 17 Dec 2026): molecules the Indian literature names that India never registered. They are
# classified and may be recorded at molecule level (status "not_on_register", Fig. 3 group refused_or_never_registered).
# The list is closed: adding a name means editing this literal, in the same commit as the deviation that records it.
EXTRA_REGISTER = frozenset({"hexachlorobenzene", "methoxychlor", "mirex", "chlordecone", "rotenone", "diquat"})


def test_every_taxonomy_active_is_known():
    syn = pd.read_csv(DATA / "pinned/pesticide_synonyms.csv").dropna(subset=["iso_name"])
    haz = pd.read_csv(DATA / "pinned/pesticide_hazard.csv")
    known = set(syn["iso_name"].str.lower()) | set(syn["parent_for_mrl"].str.lower()) | set(haz["pesticide_key"])
    tax = pd.read_csv(DATA / "class_taxonomy.csv", keep_default_na=False)
    assert tax["active"].is_unique and set(tax["cls"]) <= CLASSES
    flagged = set(tax.loc[tax["register_flag"].eq("not_in_register"), "active"])
    assert set(tax["register_flag"]) <= {"", "not_in_register"}
    assert set(tax["active"]) - flagged == known  # every register-universe active is classified and nothing else is,
    assert flagged == EXTRA_REGISTER              # apart from the closed, enumerated literature-only list below
    assert not flagged & known                    # and an extra is never a register-universe active in disguise


def test_alias_file_is_consistent():
    rows = list(csv.DictReader(open(DATA / "literature_aliases.csv", encoding="utf-8")))
    tax = {r["active"] for r in csv.DictReader(open(DATA / "class_taxonomy.csv", encoding="utf-8"))}
    assert {r["level"] for r in rows} == {"molecule", "class", "unspecified"}
    assert all(r["active"] in tax for r in rows if r["level"] == "molecule")
    assert all(r["cls"] in CLASSES - {"other"} for r in rows if r["level"] == "class")
    assert all(not r["active"] and not r["cls"] for r in rows if r["level"] == "unspecified")
    keys = [re.sub(r"\s+", " ", r["as_printed"]).casefold() for r in rows]
    assert len(keys) == len(set(keys))


def test_tcpy_notes_the_shared_metabolite():
    r = resolve("TCPy")
    assert r.active == "chlorpyrifos" and r.note == "also a chlorpyrifos-methyl metabolite"


def test_typography_and_case_do_not_matter():
    assert resolve("p,p\u2019-DDE").active == "ddt"
    assert resolve("  \u03b2-HCH ").active == "hch"
    assert resolve("CHLORPYRIPHOS").active == "chlorpyrifos"


def test_salts_resolve_to_the_parent_key_used_by_the_census():
    assert resolve("Glyphosate Ammonium salt").active == "glyphosate"
    assert resolve("Paraquat dichloride").active == "paraquat" and class_of("paraquat") == "bipyridyl"
    assert resolve("2,4-D Sodium Salt").active == "2,4-d"


def test_unknown_name_is_unresolved_not_guessed():
    r = resolve("Compound X-4471")
    assert (r.level, r.active, r.cls) == ("unresolved", None, None)
    assert resolve("Indoor").level == "unresolved"  # a synonym-table row that is not a pesticide


def test_fssai_group_entries_are_not_a_molecule():
    r = resolve("Ethylene bis- dithiocarbamates")
    assert (r.level, r.active, r.cls) == ("class", None, "dithiocarbamate")


def test_status_of_parent_keys_and_unlisted_actives():
    assert status_today("glyphosate")[0] == "registered"
    assert status_today("endosulfan")[0] == "banned"
    assert status_today("maneb") == ("not_on_register", "")
    assert fig3_group("not_on_register", "molecule") == "refused_or_never_registered"
    assert fig3_group("banned", "molecule") == fig3_group("withdrawn", "molecule") == "banned_or_withdrawn"
    assert fig3_group("", "unspecified") == "unspecified"


def test_only_ddt_and_fenitrothion_are_banned_for_agriculture_among_restricted_actives():
    ban = pd.read_csv(DATA / "pinned/banned_pesticides.csv")
    restricted = {resolve(n).active for n in ban.loc[ban["category"] == "restricted", "name_raw"]}
    assert len(restricted) == 16
    groups = {}
    for a in restricted:
        status, note = status_today(a)
        assert status == "restricted_registered" and note, a  # every restricted active carries its restriction text
        groups[a] = fig3_group(status, "molecule", active=a)
    assert sorted(a for a, g in groups.items() if g == "banned_or_withdrawn") == ["ddt", "fenitrothion"]


def test_class_of_unknown_active_raises():
    with pytest.raises(KeyError):
        class_of("not-a-pesticide")


@needs_raw
def test_a_literature_molecule_india_never_registered_can_be_recorded_at_molecule_level():
    from pem.linkage import status_shares, studies_to_register
    for printed, active, cls in [("Hexachlorobenzene", "hexachlorobenzene", "organochlorine"), ("HCB", "hexachlorobenzene", "organochlorine"),
                                 ("Methoxychlor", "methoxychlor", "organochlorine"), ("Mirex", "mirex", "organochlorine"),
                                 ("Chlordecone", "chlordecone", "organochlorine"), ("Kepone", "chlordecone", "organochlorine"),
                                 ("Rotenone", "rotenone", "other"), ("Diquat", "diquat", "bipyridyl")]:
        r = resolve(printed)
        assert (r.level, r.active, r.cls) == ("molecule", active, cls), printed
        status, _ = status_today(active)
        assert status == "not_on_register" and fig3_group(status, "molecule", active=active) == "refused_or_never_registered"
    records = pd.DataFrame([dict(study_id="S1", layer="main", design_group="cohort", level="molecule",
                                 active="hexachlorobenzene", cls="organochlorine", outcome_group="breast_cancer",
                                 direction="positive", rob_tier="2")])
    shares = status_shares(records).set_index("fig3_group")["n_studies"]
    assert shares["refused_or_never_registered"] == 1
    census = pd.DataFrame(columns=["pesticide_key", "crop_key", "category", "stratum"])
    table = studies_to_register(records, census)
    assert list(table["active"]) == ["hexachlorobenzene"] and table.loc[0, "status"] == "not_on_register"


def test_the_extra_register_list_is_closed_and_each_extra_has_a_cas_number():
    ids = set(pd.read_csv(DATA / "molecule_ids.csv", dtype=str)["active"])
    assert EXTRA_REGISTER <= ids  # hazard flags are read for them like any other ungraded molecule


# D-2 (final review I-2): foreseeable printed names must resolve; an unresolved name forces a post-freeze amendment.
@pytest.mark.parametrize("printed,active", [
    ("Paraquat", "paraquat"), ("PARAQUAT", "paraquat"), ("Gramoxone", "paraquat"),
    ("Endosulphan", "endosulfan"), ("Endosulphan sulphate", "endosulfan"), ("alpha-endosulphan", "endosulfan"),
    ("2,4-D", "2,4-d"), ("2,4 D", "2,4-d"), ("2,4-dichlorophenoxyacetic acid", "2,4-d"), ("2,4-D acid", "2,4-d"),
    ("Toxaphene", "camphechlor"), ("DDVP", "dichlorvos"), ("Nuvan", "dichlorvos"),
    ("Hexachlorocyclohexane", "hch"), ("gamma-hexachlorocyclohexane", "lindane"), ("Gamma BHC", "lindane"),
    ("Chlorpyrifos methyl", "chlorpyrifos-methyl"), ("Chlorpyriphos-methyl", "chlorpyrifos-methyl"),
    ("Chlorobenzilate", "chlorbenzilate"), ("Quinalfos", "quinalphos"), ("Methylparathion", "parathion-methyl"),
    ("Parathion methyl", "parathion-methyl"), ("Aluminum phosphide", "aluminium phosphide"),
    ("Maneb", "maneb"), ("MCPA", "mcpa"), ("Methamidophos", "methamidophos"), ("Nicotine", "nicotine"),
    ("Esfenvalerate", "fenvalerate"), ("alpha-cypermethrin", "alpha-cypermethrin"), ("Roundup", "glyphosate"),
    ("Thiodan", "endosulfan"), ("Rogor", "dimethoate"), ("Furadan", "carbofuran"), ("Temik", "aldicarb"),
    ("Lorsban", "chlorpyrifos"), ("Dursban", "chlorpyrifos"), ("Sevin", "carbaryl"), ("Decis", "deltamethrin"),
    ("Confidor", "imidacloprid"), ("Dithane M-45", "mancozeb"), ("Aatrex", "atrazine"), ("Kelthane", "dicofol")])
def test_names_the_indian_literature_prints_resolve(printed, active):
    r = resolve(printed)
    assert (r.level, r.active) == ("molecule", active), printed


BIOLOGICALS = {"cymbopogon", "helicoverpa armigera nucleopolyhedrovirus", "spodoptera litura nucleopolyhedrovirus",
               "lecanicillium lecanii"}  # living agents and a botanical: no paper names them as an exposure molecule


def test_every_taxonomy_active_resolves_from_its_own_name():
    """A register-universe key that does not resolve would raise in Phase 2 and force an amendment after the freeze."""
    tax = list(csv.DictReader(open(DATA / "class_taxonomy.csv", encoding="utf-8")))
    syn = pd.read_csv(DATA / "pinned/pesticide_synonyms.csv").dropna(subset=["iso_name"])
    parent = dict(zip(syn["iso_name"].str.lower(), syn["parent_for_mrl"].str.lower()))
    unresolved = []
    for r in tax:
        a = r["active"]
        if a in BIOLOGICALS:
            continue
        got = resolve(a)
        # a salt or ester resolves to its parent key (the census keys on the parent), any other active to itself
        if got.level != "molecule" or got.active != parent.get(a, a):
            unresolved.append((a, got.level, got.active))
    assert not unresolved, unresolved


# E-3 (final review M-4): a gap-list target has a registered food pair, so it is on the register; four of them
# (ipconazole, ethaboxam, tolpyralate, carbon tetrachloride) were labelled "not on register" because the CIB&RC name
# match failed or the census row carries registered_pesticide = False (the same quirk as the 915 versus 908 in linkage).
def test_no_gap_list_target_is_labelled_not_on_register():
    from pem.linkage import gap_targets
    hazard = pd.read_csv(DATA / "pinned/pesticide_hazard.csv", dtype=str, keep_default_na=False)
    census = pd.read_csv(DATA / "pinned/census_pairs.csv", dtype=str, keep_default_na=False)
    targets = gap_targets(hazard, census)
    assert len(targets) == 126
    bad = [(a, status_today(a)[0]) for a in targets["active"] if status_today(a)[0] == "not_on_register"]
    assert not bad, bad
    for active in ("ipconazole", "ethaboxam", "tolpyralate", "carbon tetrachloride"):
        status, note = status_today(active)
        assert status == "registered" and "census" in note, active
        assert fig3_group(status, "molecule", active=active) == "registered"


def test_the_census_rule_does_not_register_a_molecule_the_register_never_held():
    for active in ("hexachlorobenzene", "methoxychlor", "mirex", "chlordecone", "rotenone", "diquat", "maneb"):
        assert status_today(active) == ("not_on_register", ""), active
    assert status_today("endosulfan")[0] == "banned" and status_today("dinocap")[0] == "banned"   # a banned status is kept


# F-1: every trade name carries the authority that says which active it is. A wrongly mapped trade name would silently
# attribute a study to the wrong molecule, so a name with no recorded source is not accepted.
def _alias_rows():
    return list(csv.DictReader(open(DATA / "literature_aliases.csv", encoding="utf-8")))


def test_every_trade_name_row_records_its_source():
    rows = _alias_rows()
    assert "source" in rows[0]
    trade = [r for r in rows if r["note"].startswith("trade name")]
    assert len(trade) >= 33
    for r in trade:
        assert len(r["source"]) >= 25, r["as_printed"]
        assert r["level"] == "molecule" and r["active"], r["as_printed"]
    assert all(not r["source"] for r in rows if not r["note"].startswith("trade name"))


# F-2: a trade name is matched whole. "Ripcord" is cypermethrin; "Ripcord Plus" is a different product that contains
# alpha-cypermethrin. The longer name has its own row and is never read as the shorter one.
def test_ripcord_plus_is_alpha_cypermethrin_and_ripcord_is_cypermethrin():
    assert resolve("Ripcord").active == "cypermethrin"
    assert resolve("Ripcord Plus").active == "alpha-cypermethrin"
    assert resolve("  ripcord  plus ").active == "alpha-cypermethrin"
    assert resolve("Ripcord Plus RTU").level == "unresolved"  # an unlisted variant goes to a human, not to Ripcord


def test_an_unlisted_variant_of_a_trade_name_is_never_read_as_the_base_name():
    rows = [r for r in _alias_rows() if r["note"].startswith("trade name")]
    listed = {re.sub(r"\s+", " ", r["as_printed"]).casefold() for r in _alias_rows()}
    for r in rows:
        for suffix in ("Plus", "Duo", "Super", "Energy", "Combi", "Gold", "Max", "Ultra", "Lawn Weed Killer", "Pro"):
            variant = f"{r['as_printed']} {suffix}"
            if variant.casefold() not in listed:
                assert resolve(variant).level == "unresolved", variant


def test_every_name_that_starts_with_another_name_of_a_different_active_is_listed_on_purpose():
    """The resolver matches the whole normalised name, never a prefix. Where one name begins with another and maps to a
    different active, both are rows of the alias table or of study 24's synonyms; the set is pinned so that a new
    collision (a base trade name and a differently composed longer one) is a decision, not an accident."""
    from pem import names
    known = {k: r["active"] for k, r in names._aliases().items() if r["level"] == "molecule"}
    for k, parent in names._synonym_lookup().items():
        known.setdefault(k, parent)
    found = {(a, b) for a in known for b in known if a != b and re.match(re.escape(a) + r"[ \-,]", b) and known[a] != known[b]}
    assert found == {
        ("acephate", "acephate (expressed as mixture of methamidophos and acephate)."),
        ("benalaxyl", "benalaxyl m"), ("benalaxyl", "benalaxyl-m"),
        ("chlorpyrifos", "chlorpyrifos methyl"), ("chlorpyrifos", "chlorpyrifos-methyl"),
        ("chlorpyriphos", "chlorpyriphos methyl"), ("chlorpyriphos", "chlorpyriphos-methyl"),
        ("copper sulfate", "copper sulfate tribasic"),
        ("ethylene dichloride", "ethylene dichloride and carbon tetrachloride mixture"),
        ("metalaxyl", "metalaxyl m"), ("metalaxyl", "metalaxyl-m"),
        ("parathion", "parathion methyl"), ("parathion", "parathion-methyl"),
        ("pyraclostrobin", "pyraclostrobin al"),
        ("ripcord", "ripcord plus"),
    }


# G-5: a row of the alias table either records a source or has one of the closed kinds of note below. A new trade name written
# with some other note can no longer escape the source test; a new kind of note is a decision, made here.
PLAIN_NOTES = {
    "", "metabolite of DDT", "HCH isomer or total HCH; the gamma isomer is lindane and is kept separate",
    "gamma-HCH is lindane (its own molecule)", "metabolite of heptachlor", "chlordane component or metabolite",
    "endosulfan isomer or total", "metabolite of endosulfan", "metabolite of endrin", "also a chlorpyrifos-methyl metabolite",
    "metabolite of chlorpyrifos", "metabolite of malathion", "urinary metabolite shared by organophosphate pesticides",
    "urinary metabolite shared by pyrethroid pesticides", "register key as printed",
    "register key as printed; a salt or ester resolves to its parent key", "unspecified amine salt of 2,4-D",
    "spelling used across the Indian literature", "common abbreviation", "the common name of camphechlor", "spelling",
    "S-isomer of fenvalerate", "not on India's register; recorded at molecule level", "the common name of the hydrochloride",
    "ethyl is the unqualified chlorpyrifos", "salt of paraquat",
    # DEV-13 (18 Dec 2026): the 43 names the adjudicated rows printed that no table placed
    "metabolite of phorate", "oxon metabolite of parathion-methyl", "metabolite of glyphosate (AMPA)",
    "methamidophos as measured; named with acephate, its parent, in parentheses",
    "pirimiphos without -methyl or -ethyl; the register holds only pirimiphos-methyl, so the class, not the molecule",
    "a dicarboximide fungicide on neither CIB&RC list and not one of the six literature molecules of the plan; no class of the taxonomy can hold it",
    "MIPC is an abbreviation of a carbamate insecticide; isoprocarb is not in the taxonomy, so the class, not a molecule",
    "brand name whose active is not verified for the Indian product and so placed at unspecified; the paper itself could not identify some of its brand names",
    "collective phrase naming no class or molecule", "spans organophosphates and carbamates: not one class",
    "names two classes: not one class", "total organochlorine pesticides: the class, never a molecule",
}


def test_every_alias_row_has_a_source_or_one_of_the_closed_plain_notes():
    for r in _alias_rows():
        if r["source"]:
            assert r["note"].startswith("trade name"), r["as_printed"]   # a source is only for a trade name
            assert len(r["source"]) >= 60, r["as_printed"]               # an authority, not a stub
        else:
            assert r["note"] in PLAIN_NOTES, (r["as_printed"], r["note"])  # anything else needs a source
            assert not r["note"].startswith("trade name"), r["as_printed"]


def test_the_spellings_added_after_the_independent_check_resolve():
    for spelling, active in {"copper sulphate": "copper sulfate", "epoxyconazole": "epoxiconazole", "profenophos": "profenofos",
                             "thiomethoxam": "thiamethoxam", "decamethrin": "deltamethrin", "BHC": "hch",
                             "benzene hexachloride": "hch"}.items():
        assert resolve(spelling).active == active, spelling
