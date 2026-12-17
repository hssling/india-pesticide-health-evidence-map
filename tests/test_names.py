import csv
import re
from pathlib import Path

import pandas as pd
import pytest

from pem.names import class_of, fig3_group, resolve, status_today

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


def test_every_taxonomy_active_is_known():
    syn = pd.read_csv(DATA / "pinned/pesticide_synonyms.csv").dropna(subset=["iso_name"])
    haz = pd.read_csv(DATA / "pinned/pesticide_hazard.csv")
    known = set(syn["iso_name"].str.lower()) | set(syn["parent_for_mrl"].str.lower()) | set(haz["pesticide_key"])
    tax = pd.read_csv(DATA / "class_taxonomy.csv", keep_default_na=False)
    assert tax["active"].is_unique and set(tax["cls"]) <= CLASSES
    assert set(tax["active"]) == known  # every known active is classified and nothing else is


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
