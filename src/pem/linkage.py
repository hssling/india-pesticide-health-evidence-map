"""Linkage between the studies and the pesticide register, in both directions.

Association records have one row per study, exposure, outcome group: study_id, layer (main | biomarker), design_group
(cohort | case_control | cross_sectional | ecological), level (molecule | class | unspecified), active, cls,
outcome_group, direction (positive | null | inverse | mixed | not_reported) and rob_tier.

Counting rules, which keep the two tables consistent with each other:
- a study counts once per molecule it names, however many outcome groups or records it has;
- a study that names a class and some of its members counts once for each named member and as class-only for the other
  members of that class, never twice for the same molecule;
- "unspecified" records never count for any molecule or class;
- ecological studies are left out of the molecule and class counts, and biomarker studies are a separate count.
"""
import pandas as pd

from pem.hazard import hazard_of
from pem.names import class_can_host_a_study, class_of, fig3_group, known_actives, known_classes, status_today

RECORD_COLUMNS = ["study_id", "layer", "design_group", "level", "active", "cls", "outcome_group", "direction", "rob_tier"]
TARGET_TIERS = ("3", "2")  # the gap list: tier 3 is the main list, tier 2 the supplement
FIG3_GROUPS = ["registered", "banned_or_withdrawn", "refused_or_never_registered", "class_only", "unspecified"]
_ALLOWED = {"layer": {"main", "biomarker"}, "level": {"molecule", "class", "unspecified"},
            "design_group": {"cohort", "case_control", "cross_sectional", "ecological"},
            "direction": {"positive", "null", "inverse", "mixed", "not_reported"}}
_DIRECTION_ORDER = ["positive", "null", "inverse", "mixed", "not_reported"]
NOT_APPLICABLE = "n/a"  # printed in Table 3's class column where the class cannot host a study; never 0
_HAZARD_COLUMNS = ["tier", "basis", "iarc_group", "epa_descriptor", "clp_carc", "clp_stot_re_ns", "who_class",
                   "ache_inhibitor"]


def _records(records: pd.DataFrame) -> pd.DataFrame:
    """The records, checked: required columns, allowed values, and a name wherever the level needs one."""
    missing = [c for c in RECORD_COLUMNS if c not in records.columns]
    if missing:
        raise ValueError(f"association records lack columns {missing}")
    out = records[RECORD_COLUMNS].copy()
    if out["study_id"].isna().any() or out["study_id"].astype(str).str.strip().eq("").any():
        raise ValueError("a record has no study_id")
    for col in ("active", "cls"):
        out[col] = out[col].fillna("").astype(str)
    for col, allowed in _ALLOWED.items():
        bad = set(out[col]) - allowed
        if bad:
            raise ValueError(f"{col} has values outside {sorted(allowed)}: {sorted(map(str, bad))}")
    unknown = set(out["cls"]) - {""} - known_classes()
    if unknown:
        raise ValueError(f"cls is not a known class: {sorted(unknown)}")
    if (out["level"].eq("molecule") & out["active"].eq("")).any():
        raise ValueError("a molecule-level record has no active")
    unknown_active = set(out.loc[out["level"].eq("molecule"), "active"]) - known_actives()
    if unknown_active:  # else the record would match no target and be silently uncounted
        raise ValueError(f"a molecule-level record names an active that is not a key of the class taxonomy: "
                         f"{sorted(unknown_active)}; resolve it with pem.names.resolve first")
    if (out["level"].eq("class") & out["cls"].eq("")).any():
        raise ValueError("a class-level record has no class")
    if (out["level"].eq("class") & ~out["cls"].map(lambda c: c == "" or class_can_host_a_study(c))).any():
        # `other` is the residual bucket, not a chemical class: Table 3 prints n/a, not 0, in the class column for the
        # targets in it, which holds only if no class-level record can ever be filed there (and so silently go uncounted)
        raise ValueError("a class-level record cannot be filed under class 'other'; use level unspecified")
    return out


def _main_individual(records: pd.DataFrame) -> pd.DataFrame:
    return records[records["layer"].eq("main") & ~records["design_group"].eq("ecological")]


def _food_pairs(census: pd.DataFrame) -> pd.DataFrame:
    """Study 24's food pairs: a registered pesticide-crop pair assessed for a residue limit (with or without one).

    This does NOT filter on `registered_pesticide == True`, on purpose. Seven `registered_no_mrl` food rows carry
    `registered_pesticide = False` (ethaboxam x2, ipconazole x4, tolpyralate); study 24 counts them among its published 915
    pairs without a limit, so including them is what reproduces that number (1,689 food pairs, 915 without a limit).
    Filtering would give 908. `tests/test_linkage.py` pins both numbers so that a change cannot switch them silently."""
    return census[census["category"].isin(["registered_with_mrl", "registered_no_mrl"])
                  & ~census["stratum"].eq("non_food")]


def _food_no_mrl(census: pd.DataFrame) -> pd.DataFrame:
    return _food_pairs(census)[lambda t: t["category"].eq("registered_no_mrl")]


def gap_targets(hazard: pd.DataFrame, census: pd.DataFrame) -> pd.DataFrame:
    """Tier 3 and tier 2 pesticides with at least one food pair that is registered but has no residue limit."""
    pairs = _food_no_mrl(census).groupby("pesticide_key").size().rename("n_food_pairs_no_mrl")
    table = hazard[["pesticide_key", "tier"]].assign(tier=lambda t: t["tier"].astype(str))
    table = table[table["tier"].isin(TARGET_TIERS)].join(pairs, on="pesticide_key", how="inner")
    table = table.rename(columns={"pesticide_key": "active"})
    table["cls"] = table["active"].map(class_of)
    return table.sort_values(["tier", "active"], ascending=[False, True], ignore_index=True)[
        ["active", "tier", "n_food_pairs_no_mrl", "cls"]]


def studies_to_register(records: pd.DataFrame, census: pd.DataFrame, hazard=hazard_of) -> pd.DataFrame:
    """One row per molecule studied (main layer, individual-level designs): its register status, hazard and counts."""
    molecule = _main_individual(_records(records)).query("level == 'molecule'")
    n_crops = _food_pairs(census).groupby("pesticide_key")["crop_key"].nunique()
    n_pairs = _food_no_mrl(census).groupby("pesticide_key").size()
    rows = []
    for active, group in molecule.groupby("active"):
        status, note = status_today(active)
        h = hazard(active)
        counts = group["direction"].value_counts()
        rows.append({
            "active": active, "cls": class_of(active), "status": status, "use_note": note,
            "n_food_crops": int(n_crops.get(active, 0)), "n_food_pairs_no_mrl": int(n_pairs.get(active, 0)),
            **{("hazard_basis" if c == "basis" else c): h[c] for c in _HAZARD_COLUMNS},
            "n_studies": group["study_id"].nunique(), "n_records": len(group),
            "directions": "; ".join(f"{d} {counts[d]}" for d in _DIRECTION_ORDER if d in counts)})
    columns = ["active", "cls", "status", "use_note", "n_food_crops", "n_food_pairs_no_mrl", "tier", "hazard_basis",
               "iarc_group", "epa_descriptor", "clp_carc", "clp_stot_re_ns", "who_class", "ache_inhibitor",
               "n_studies", "n_records", "directions"]
    table = pd.DataFrame(rows, columns=columns)
    return table.sort_values(["n_studies", "active"], ascending=[False, True], ignore_index=True)


def register_to_studies(records: pd.DataFrame, targets: pd.DataFrame) -> pd.DataFrame:
    """For each gap-list pesticide: studies of that molecule, class-only studies and biomarker studies.

    A zero is a 0, except in the class column of a target whose class is `other` (24 of the 35 tier 3 targets, 83 of the
    126 on the gap list): no study can be recorded under that residual bucket, so its class-only count is not a finding,
    and the column holds "n/a" (`NOT_APPLICABLE`). The molecule count is a real zero for every target."""
    recs = _records(records)
    individual = _main_individual(recs)
    by_molecule = individual[individual["level"].eq("molecule")].groupby("active")["study_id"].agg(set)
    by_class = individual[individual["level"].eq("class")].groupby("cls")["study_id"].agg(set)
    biomarker = recs[recs["layer"].eq("biomarker") & recs["level"].eq("molecule")].groupby("active")["study_id"].agg(set)
    rows = []
    for t in targets.itertuples(index=False):
        named = by_molecule.get(t.active, set())
        class_only = len(by_class.get(t.cls, set()) - named) if class_can_host_a_study(t.cls) else NOT_APPLICABLE
        rows.append({"active": t.active, "tier": t.tier, "cls": t.cls, "n_molecule_studies": len(named),
                     "n_class_only_studies": class_only,
                     "n_biomarker_studies": len(biomarker.get(t.active, set()))})
    return pd.DataFrame(rows, columns=["active", "tier", "cls", "n_molecule_studies", "n_class_only_studies",
                                       "n_biomarker_studies"])


def status_shares(records: pd.DataFrame) -> pd.DataFrame:
    """Studies by register status of what they studied (main layer, individual-level designs: the population of
    `no_study_share`, which Fig. 3 plots beside it, so ecological studies are in neither). A study counts once in each
    group it falls in, so the five groups can sum to more than the number of studies and must not be divided by a total;
    all five groups are always present, with 0 where no study falls."""
    main = _main_individual(_records(records))
    groups = []
    for r in main.itertuples(index=False):
        status = status_today(r.active)[0] if r.level == "molecule" else ""
        groups.append(fig3_group(status, r.level, active=r.active))
    counts = main.assign(group=groups).groupby("group")["study_id"].nunique()
    return pd.DataFrame({"fig3_group": FIG3_GROUPS, "n_studies": [int(counts.get(g, 0)) for g in FIG3_GROUPS]})


# The headline (analysis plan, "Primary measure"): of the 35 tier 3 pesticides, how many have no included main-layer,
# individual-level, molecule-level Indian study. The hypothesis is "most of the 35 have none"; 18 or more of the 35 with
# at least one such study refutes it.
HEADLINE_TIER = "3"
REFUTED_AT = 18


def ecological_coverage(records: pd.DataFrame, targets: pd.DataFrame) -> pd.DataFrame:
    """For each target, the ecological studies (main layer) that name the molecule. A supplementary column only: they
    are never counted as association evidence in Table 3 or in the headline."""
    recs = _records(records)
    eco = recs[recs["layer"].eq("main") & recs["design_group"].eq("ecological") & recs["level"].eq("molecule")]
    named = eco.groupby("active")["study_id"].agg(set)
    return pd.DataFrame({"active": targets["active"].tolist(),
                         "n_ecological_studies": [len(named.get(a, set())) for a in targets["active"]]})


def no_study_share(records: pd.DataFrame, targets: pd.DataFrame, tier: str) -> tuple[int, int]:
    """(number with no study, number of targets) for one tier of the gap list. "No study" means no included main-layer,
    individual-level (not ecological), molecule-level study; class-only, biomarker and ecological studies do not count.
    This is the Fig. 3 share and the headline for tier 3."""
    picked = targets[targets["tier"].astype(str).eq(tier)]
    table = register_to_studies(records, picked)
    return int(table["n_molecule_studies"].eq(0).sum()), len(picked)


def headline(records: pd.DataFrame, targets: pd.DataFrame) -> dict:
    """The primary measure for the tier 3 targets and its three pre-specified sensitivity analyses, each a number out of
    the targets: (a) class-only studies counted as evidence, (b) biomarker-layer studies counted, (c) ecological studies
    counted. `refuted` is True when REFUTED_AT or more of the targets have at least one study (the primary measure)."""
    picked = targets[targets["tier"].astype(str).eq(HEADLINE_TIER)]
    table = register_to_studies(records, picked)
    eco = ecological_coverage(records, picked)["n_ecological_studies"].to_numpy()
    n, mol = len(picked), table["n_molecule_studies"].to_numpy()
    zero = lambda extra: int(((mol + extra) == 0).sum())  # noqa: E731
    primary = zero(0)
    # a target whose class cannot host a study (`other`) has no class-only count; it keeps its primary value here, and
    # the two counts below say how many targets the class arm could differ for at all
    class_only = pd.to_numeric(table["n_class_only_studies"], errors="coerce").fillna(0).to_numpy()
    not_applicable = int(table["n_class_only_studies"].eq(NOT_APPLICABLE).sum())
    return {"n_targets": n, "n_no_study": primary, "n_with_study": n - primary,
            "sensitivity_class": zero(class_only),
            "n_class_not_applicable": not_applicable, "sensitivity_class_applies_to": n - not_applicable,
            "sensitivity_biomarker": zero(table["n_biomarker_studies"].to_numpy()),
            "sensitivity_ecological": zero(eco), "refuted": (n - primary) >= REFUTED_AT}


def layer_overlap(records: pd.DataFrame) -> int:
    """Studies that have records in both layers (a disease or function outcome and a biomarker outcome). Such a study
    sits in the main layer for Table 1 and Fig. 2 and its biomarker records are counted in Table 4; the plan reports this
    number so that nobody mistakes the two layers for disjoint sets of studies."""
    recs = _records(records)
    layers = recs.groupby("study_id")["layer"].agg(set)
    return int(sum({"main", "biomarker"} <= v for v in layers))
