"""Ported from study 30 v1.0.0 (hhp.status).

The universe of actives and their status on the two CIB&RC lists (spec 6.2).

A name that the study 24 synonym table does not know is never guessed; it is returned as None.
"""
import pandas as pd

OVERRIDE_COLUMNS = ["name_raw", "active_key", "reason"]
_NOT_REGISTERED_ORDER = ["banned", "withdrawn", "refused"]


def active_key(name_raw, synonyms, overrides):
    """ISO name for a printed name: a manual override first, then the study 24 synonym table; else None."""
    name = str(name_raw).strip().casefold()
    hit = overrides[overrides["name_raw"].str.strip().str.casefold() == name]
    if len(hit):
        return str(hit.iloc[0]["active_key"]).lower()
    hit = synonyms[synonyms["name_raw"].str.strip().str.casefold() == name]
    return str(hit.iloc[0]["iso_name"]).lower() if len(hit) else None


def _kind(key, synonyms):
    kinds = synonyms.loc[synonyms["iso_name"].str.lower() == key, "kind"]
    return "active" if (kinds == "active").any() or not len(kinds) else kinds.iloc[0]


def _status(registered, cats):
    if registered:
        if "restricted" in cats:
            return "restricted_registered"
        return "registered_with_banned_formulation" if "banned_formulation" in cats else "registered"
    for c in _NOT_REGISTERED_ORDER:
        if c in cats:
            return c
    return "restricted_registered" if "restricted" in cats else "banned_formulation_only"


def build_universe(registered, banned, synonyms, overrides):
    """One row per active: on_registered, banned_category (categories joined by ;), kind and status."""
    reg = {active_key(n, synonyms, overrides) for n in registered["name_raw"]}
    cats = {}
    for category, name in zip(banned["category"], banned["name_raw"]):
        cats.setdefault(active_key(name, synonyms, overrides), set()).add(category)
    rows = []
    for key in sorted(k for k in reg | set(cats) if k is not None):
        c = cats.get(key, set())
        rows.append({"active_key": key, "on_registered": key in reg, "banned_category": ";".join(sorted(c)),
                     "kind": _kind(key, synonyms), "status": _status(key in reg, c)})
    return pd.DataFrame(rows, columns=["active_key", "on_registered", "banned_category", "kind", "status"])
