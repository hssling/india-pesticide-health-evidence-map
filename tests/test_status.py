import pandas as pd

from pem.status import active_key, build_universe

SYN = pd.DataFrame([
    ("Alpha", "alpha", "alpha", "active", ""), ("Alpha 10% EC", "alpha", "alpha", "active", ""),
    ("X", "x", "x", "active", ""), ("Refused X", "refused_x", "refused_x", "active", ""),
    ("Restricted Y", "restricted_y", "restricted_y", "active", ""), ("Old Z", "old_z", "old_z", "active", ""),
    ("Bio B", "bio_b", "bio_b", "biological", ""), ("Gone W", "gone_w", "gone_w", "active", ""),
    ("Form Only", "form_only", "form_only", "active", ""),
], columns=["name_raw", "iso_name", "parent_for_mrl", "kind", "source"])
OVR = pd.DataFrame(columns=["name_raw", "active_key", "reason"])
REG = pd.DataFrame({"sl_no": [1, 2, 3, 4], "name_raw": ["Alpha", "X", "Restricted Y", "Bio B"], "pdf_page": 1})
BAN = pd.DataFrame({"category": ["banned", "banned_formulation", "refused", "restricted", "banned", "withdrawn",
                                 "banned_formulation"],
                    "name_raw": ["Alpha 10% EC", "X", "Refused X", "Restricted Y", "Old Z", "Gone W", "Form Only"],
                    "order_ref": "", "pdf_page": 1})


def _u():
    return build_universe(REG, BAN, SYN, OVR).set_index("active_key")


def test_active_on_both_lists_counted_once():
    u = build_universe(REG, BAN, SYN, OVR)
    assert u["active_key"].is_unique
    assert _u().loc["alpha", "on_registered"] and _u().loc["alpha", "banned_category"] == "banned"


def test_banned_formulation_only_keeps_registered_status():
    assert _u().loc["x", "status"] == "registered_with_banned_formulation"
    assert _u().loc["form_only", "status"] == "banned_formulation_only"


def test_refused_is_never_registered_and_restricted_is_registered():
    assert _u().loc["refused_x", "status"] == "refused"
    assert _u().loc["restricted_y", "status"] == "restricted_registered"
    assert _u().loc["old_z", "status"] == "banned" and _u().loc["gone_w", "status"] == "withdrawn"


def test_biological_is_kept_and_flagged():
    assert _u().loc["bio_b", "kind"] == "biological"


def test_unmatched_name_is_not_guessed():
    assert active_key("Unlisted Compound 5% EC", SYN, OVR) is None


def test_override_beats_synonym_table():
    ovr = pd.DataFrame([("Alpha", "alpha_fixed", "typo")], columns=["name_raw", "active_key", "reason"])
    assert active_key("Alpha", SYN, ovr) == "alpha_fixed"


def test_every_printed_name_in_the_real_lists_resolves():
    from pathlib import Path
    d = Path(__file__).resolve().parents[1] / "data"
    reg, ban = pd.read_csv(d / "pinned/registered_pesticides.csv"), pd.read_csv(d / "pinned/banned_pesticides.csv")
    syn = pd.read_csv(d / "pinned/pesticide_synonyms.csv")
    names = list(reg["name_raw"]) + list(ban["name_raw"])
    assert all(active_key(n, syn, OVR) is not None for n in names)
    u = build_universe(reg, ban, syn, OVR)
    assert u["active_key"].is_unique and len(u) > 300


def test_kind_prefers_active_when_a_misspelling_is_tagged_garbled():
    syn = pd.concat([pd.DataFrame([("Alpa", "alpha", "alpha", "garbled", "")], columns=SYN.columns), SYN])
    assert build_universe(REG, BAN, syn, OVR).set_index("active_key").loc["alpha", "kind"] == "active"


def test_match_ignores_case_and_returns_lowercase_override():
    assert active_key("ALPHA", SYN, OVR) == "alpha"
    ovr = pd.DataFrame([("Zed", "Zed_Fixed", "typo")], columns=["name_raw", "active_key", "reason"])
    assert active_key("zed", SYN, ovr) == "zed_fixed"
