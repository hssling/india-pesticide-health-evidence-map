"""Why each tier 3 pesticide is in tier 3 (Task 38, DEV-34): the criteria it meets, written out for Table 3's companion file.

The tier rule is study 25's (code/india-pesticide-mrl-priority, docs/ANALYSIS_PLAN.md "Hazard tier rule", `mgp.hazard.hazard_tier`; the plan and the manuscript's
Methods say the same): a pesticide is tier 3 if ANY of
    EU CLP carcinogenicity, mutagenicity or reproductive toxicity category 1A or 1B;
    IARC Group 1 or 2A;
    a US EPA descriptor "carcinogenic" or "likely to be carcinogenic" (or the older Group A or B);
    WHO acute hazard class Ia or Ib;
    EU identification as an endocrine disruptor.
`data/pinned/pesticide_hazard.csv` carries the inputs and study 25's own tier. This module re-reads the same inputs and names the criteria; it does not assign a tier, it explains the pinned one
(`tier3_criteria` returns an empty list for a pesticide that meets none, and the tests require none of the 35 to be empty).
"""
import re

CRITERIA_COLUMNS = ["active", "clp_carc", "clp_muta", "clp_repr", "eu_ed", "iarc_group", "epa_descriptor", "who_class", "tier3_criteria_met"]
_CATEGORY = re.compile(r"\b(?:1[AB]|1|2A|2B|2|II|IA|IB)\b", re.I)
_EPA_LIKELY = ("carcinogenic", "likely to be carcinogenic", "group a", "group b")
_YES = {"1", "true", "yes", "y", "identified", "positive"}


def _categories(value) -> set:
    return {m.upper().replace(" ", "") for m in _CATEGORY.findall(str(value or ""))}


def epa_is_carcinogenic_or_likely(descriptor) -> bool:
    """True for an EPA descriptor that starts "carcinogenic" or "likely to be carcinogenic" (any case), or the older Group A or B; "Not likely ...", "Suggestive ..." and Group C are not."""
    return " ".join(str(descriptor or "").casefold().split()).startswith(_EPA_LIKELY)


def tier3_criteria(row) -> list:
    """The tier 3 criteria one pesticide meets, as short plain strings in a fixed order (CLP, IARC, EPA, WHO, EU). `row` maps the hazard table's column names to strings."""
    get = lambda key: str(row.get(key, "") or "").strip()  # noqa: E731
    out = []
    for column, label in (("clp_carc", "CLP carcinogenicity"), ("clp_muta", "CLP mutagenicity"), ("clp_repr", "CLP reproductive toxicity")):
        for cat in sorted(_categories(get(column)) & {"1A", "1B"}):
            out.append(f"{label} {cat}")
    for cat in sorted(_categories(get("iarc_group")) & {"1", "2A"}):
        out.append(f"IARC Group {cat}")
    if epa_is_carcinogenic_or_likely(get("epa_descriptor")):
        out.append("US EPA carcinogenic or likely descriptor")
    for cat in sorted(_categories(get("who_class")) & {"IA", "IB"}):
        out.append(f"WHO class {cat[0] + cat[1:].lower()}")
    if get("eu_ed").casefold() in _YES:
        out.append("EU endocrine disruptor")
    return out


def tier3_basis(targets, hazard) -> "pd.DataFrame":  # noqa: F821
    """One row per tier 3 target, in the order of `targets` (Table 3's order): the pinned hazard inputs and the criteria met.

    `targets` has `active` and `tier`; `hazard` is the pinned hazard table (`pesticide_key`, the flag columns, `tier`). ValueError if a target is missing from the hazard table, if the pinned tier
    is not 3, or if no criterion is met (the rule written here would then disagree with study 25's tier)."""
    import pandas as pd
    by_key = hazard.set_index("pesticide_key")
    rows = []
    for active in targets.loc[targets["tier"].astype(str).eq("3"), "active"]:
        if active not in by_key.index:
            raise ValueError(f"{active} is not in the pinned hazard table")
        r = by_key.loc[active].to_dict()
        if str(r["tier"]) != "3":
            raise ValueError(f"{active}: the pinned tier is {r['tier']}, not 3")
        met = tier3_criteria(r)
        if not met:
            raise ValueError(f"{active} is tier 3 in the pinned table but meets none of the tier 3 criteria as written in pem.tier3")
        rows.append({"active": active, **{c: str(r[c]) for c in CRITERIA_COLUMNS[1:-1]}, "tier3_criteria_met": "; ".join(met)})
    return pd.DataFrame(rows, columns=CRITERIA_COLUMNS)
