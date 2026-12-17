"""Pesticide names as printed in papers: molecule, class or unspecified; chemical class; status on the CIB&RC lists today.

A name that no table knows is returned as level "unresolved" and never guessed. Status comes from the pinned study 24
lists (CIB&RC registered and banned lists, as on 31 Oct 2026), through the ported universe builder.
"""
import csv
import re
import unicodedata
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import pandas as pd

from pem.status import active_key, build_universe

DATA = Path(__file__).resolve().parents[2] / "data"
NO_OVERRIDES = pd.DataFrame(columns=["name_raw", "active_key", "reason"])
# When one parent key has several rows (salts, a restricted and a banned entry), the most registered status wins.
_STATUS_ORDER = ["restricted_registered", "registered_with_banned_formulation", "registered", "banned_formulation_only",
                 "withdrawn", "banned", "refused"]
_GROUPS = {"registered": "registered", "restricted_registered": "registered",
           "registered_with_banned_formulation": "registered", "banned": "banned_or_withdrawn",
           "withdrawn": "banned_or_withdrawn", "refused": "refused_or_never_registered",
           "banned_formulation_only": "refused_or_never_registered", "not_on_register": "refused_or_never_registered"}


@dataclass(frozen=True)
class Resolved:
    level: str  # molecule | class | unspecified | unresolved
    active: str | None
    cls: str | None
    note: str


def _norm(text: str) -> str:
    """Case, whitespace, apostrophe and dash typography; spaces around commas and hyphens are ignored."""
    text = unicodedata.normalize("NFKC", str(text)).casefold()
    text = re.sub(r"[‘’′ʼ`]", "'", text)
    text = re.sub(r"[‐-―−]", "-", text)
    return re.sub(r"\s*([,-])\s*", r"\1", " ".join(text.split()))


def _read(name: str) -> list[dict]:
    with open(DATA / name, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


@cache
def _taxonomy() -> dict[str, str]:
    return {r["active"]: r["cls"] for r in _read("class_taxonomy.csv")}


@cache
def _aliases() -> dict[str, dict]:
    return {_norm(r["as_printed"]): r for r in _read("literature_aliases.csv")}


@cache
def _synonyms() -> pd.DataFrame:
    """Study 24 synonym rows that name an active. Group entries of the FSSAI list name no single molecule, so they are
    left out: a paper that says "dithiocarbamates" means the class (see literature_aliases.csv)."""
    syn = pd.read_csv(DATA / "pinned/pesticide_synonyms.csv").dropna(subset=["iso_name"])
    group = syn["source"].str.contains("group name only|generic dithiocarbamate", case=False, na=False)
    return syn[~group].reset_index(drop=True)


@cache
def _synonym_lookup() -> dict[str, str]:
    syn = _synonyms()
    return {_norm(n): p.lower() for n, p in zip(syn["name_raw"], syn["parent_for_mrl"])}


@cache
def _children() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for iso, parent in zip(_synonyms()["iso_name"], _synonyms()["parent_for_mrl"]):
        out.setdefault(parent.lower(), set()).add(iso.lower())
    return out


@cache
def _universe() -> dict[str, str]:
    d = DATA / "pinned"
    universe = build_universe(pd.read_csv(d / "registered_pesticides.csv"), pd.read_csv(d / "banned_pesticides.csv"),
                              pd.read_csv(d / "pesticide_synonyms.csv"), NO_OVERRIDES)
    return dict(zip(universe["active_key"], universe["status"]))


@cache
def _census_registered() -> frozenset[str]:
    """Actives with at least one registered food-or-stored-product pair in the pinned study 24 census (category
    registered_with_mrl or registered_no_mrl)."""
    census = pd.read_csv(DATA / "pinned/census_pairs.csv", dtype=str, keep_default_na=False)
    return frozenset(census.loc[census["category"].isin(["registered_with_mrl", "registered_no_mrl"]), "pesticide_key"])


def _flag(value: str) -> bool:
    if value not in ("True", "False"):
        raise ValueError(f"agriculture_banned must be True or False, not {value!r}")
    return value == "True"


@cache
def _restrictions() -> dict[str, tuple[bool, str]]:
    """active -> (agriculture_banned, use note), from data/restriction_notes.csv (CIB&RC list of pesticides restricted
    for use). agriculture_banned is True where the whole agricultural sector is closed to the active apart from a narrow
    non-food exception (DDT: public-health vector control; fenitrothion: locust control in the scheduled desert area and
    public health); False where only named crops are closed and the active stays registered on food."""
    return {r["active"]: (_flag(r["agriculture_banned"]), r["use_note"]) for r in _read("restriction_notes.csv")}


def known_classes() -> frozenset[str]:
    """The chemical classes of data/class_taxonomy.csv."""
    return frozenset(_taxonomy().values())


def known_actives() -> frozenset[str]:
    """The keys a molecule-level record may name: the keys of data/class_taxonomy.csv except salts and esters, which
    `resolve` maps to their parent key (the census keys on the parent), so a record naming one has skipped `resolve`."""
    children = {iso.lower() for iso, parent in zip(_synonyms()["iso_name"], _synonyms()["parent_for_mrl"])
                if iso.lower() != parent.lower()}
    return frozenset(_taxonomy()) - children


def class_can_host_a_study(cls: str) -> bool:
    """True for a chemical class; False for the residual bucket `other`, under which no study is ever recorded (an alias
    may not map there, `tests/test_names.py`), so a class-only count for it is structurally empty, not a finding."""
    return cls in known_classes() and cls != "other"


def class_of(active: str) -> str:
    """Chemical class of an active (a key of data/class_taxonomy.csv). Raises KeyError for an unclassified name."""
    return _taxonomy()[active]


def resolve(name_raw: str) -> Resolved:
    """Alias table first (metabolites, isomers, class and unspecified phrases), then the study 24 synonyms."""
    alias = _aliases().get(_norm(name_raw))
    if alias:
        if alias["level"] == "molecule":
            return Resolved("molecule", alias["active"], class_of(alias["active"]), alias["note"])
        return Resolved(alias["level"], None, alias["cls"] or None, alias["note"])
    syn = _synonyms()
    iso = active_key(name_raw, syn, NO_OVERRIDES)
    parent = _synonym_lookup().get(_norm(name_raw))
    if iso is not None and parent is None:  # exact printed name that is not typographically normalised
        parent = syn.loc[syn["iso_name"].str.lower() == iso, "parent_for_mrl"].iloc[0].lower()
    if parent is None:
        return Resolved("unresolved", None, None, "")
    return Resolved("molecule", parent, class_of(parent), "")


def status_today(active: str) -> tuple[str, str]:
    """(study 30 status, use note) of an active on the two CIB&RC lists; ("not_on_register", "") if it is on neither and
    study 24's census holds no registered pair for it (if it holds one, the status is "registered").

    A parent key such as glyphosate takes the most registered status among its salts and esters.
    """
    status = _universe()
    found = [status[k] for k in {active} | _children().get(active, set()) if k in status]
    if not found:
        if active in _census_registered():
            # Study 24's census holds a registered pair for it, and a gap-list target is on the register by definition. The
            # name match to the CIB&RC lists missed it, or its census rows carry registered_pesticide = False (the quirk
            # behind 915 versus 908 in `pem.linkage._food_pairs`). Never "not on register" while it has a registered pair.
            return "registered", "registered food pair in the study 24 census (not matched by name on the CIB&RC lists)"
        return "not_on_register", ""
    best = min(found, key=_STATUS_ORDER.index)
    return best, _restrictions().get(active, (False, ""))[1]


def fig3_group(study30_status: str, level: str, *, active: str = "") -> str:
    """Group for the register-status shares: registered | banned_or_withdrawn | refused_or_never_registered |
    class_only | unspecified.

    A restricted active maps to banned_or_withdrawn when data/restriction_notes.csv flags it agriculture_banned (DDT,
    fenitrothion), otherwise to registered. The group therefore depends on the active, so `active` is required for a
    restricted status (ValueError if empty) and the active must have a row in that file (KeyError if not): a new CIB&RC
    restriction is never filed under "registered" unnoticed.
    """
    if level == "class":
        return "class_only"
    if level == "unspecified":
        return "unspecified"
    if study30_status == "restricted_registered":
        if not active:
            raise ValueError("fig3_group needs `active` for a restricted active: its group depends on agriculture_banned")
        if _restrictions()[active][0]:
            return "banned_or_withdrawn"
    return _GROUPS[study30_status]  # an unknown status is an error, not a default
