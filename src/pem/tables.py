"""Tables 1 to 4 and the headline record, computed from the record table (`data/extraction/records.csv`).

UNITS. Table 1 has one row per STUDY and outcome group (a study with records in three outcome groups has three rows, so the
rows are not a count of studies). Tables 2 and 3 count studies and say so; every count of association records is called
`n_records`, never studies (DEV-7: rows of one paper that resolve to one molecule and outcome group stay separate records, so a
record count is not a study count). Table 4 has one row per biomarker RECORD.

ABSTRACT-ONLY has ONE definition, at STUDY level (`abstract_only_studies`): a study is abstract-only when none of its included
reports has open full text (read from the retrieval table for every included paper, not from the records). Every abstract-only
number is that one set counted in a different place: `abstract_only` of Table 1, the `n_studies_abstract_only_for_molecule`
columns of Tables 2 and 3 (of the studies with a record on this molecule, how many are in the set), and `abstract_only_share`,
`n_abstract_only`, `n_abstract_only_naming_*` and `n_with_study_only_via_abstract_only` of headline.json. So the tables and the
headline cannot disagree: the targets Table 3 shows with every study abstract-only are the headline's
`n_with_study_only_via_abstract_only` (a test holds them equal). The Table 1 mark and the two columns are the study's, not the record's.

The linkage counts themselves (`pem.linkage`) are not recomputed here: this module adds what the plan's display items show
beside them (hazard flags, the outcome-group split, abstract-only marks) and writes the numbers the paper quotes.
"""
import pandas as pd

from pem.evidence import OUTCOME_GROUPS
from pem.hazard import hazard_of
from pem.linkage import (HEADLINE_TIER, REFUTED_AT, _records, ecological_coverage, headline, layer_overlap,
                         no_study_share, register_to_studies, studies_to_register)

PAPER_LEVEL = ["design_group", "state", "period", "n_participants", "exposure_route", "exposure_method", "rob_tier"]
TABLE1_COLUMNS = (["outcome_group", "study_id", "primary_paper", "year", "journal", "title"] + PAPER_LEVEL
                  + ["abstract_only", "pesticides", "outcome_detail", "n_records"])
TABLE3_HAZARD = ["iarc_group", "epa_descriptor", "clp_carc", "clp_stot_re_ns", "who_class", "ache_inhibitor"]
TABLE4_COLUMNS = ["marker_family", "study_id", "paper", "year", "state", "n_participants", "level", "active", "cls",
                  "pesticide_as_named", "outcome_text", "direction", "effect_measure", "estimate", "ci_low", "ci_high",
                  "bm_comparison", "bm_lab_blinded", "bm_n_adequate", "bm_smoking_age", "also_in_main_layer", "fulltext_status",
                  "record_id"]
_MARKER_ORDER = ["genotoxicity", "cholinesterase"]
ABSTRACT_ONLY_MOLECULE_COLUMN = "n_studies_abstract_only_for_molecule"      # of the studies with a record on the molecule; study level
ABSTRACT_ONLY_NOTE = ("Molecule counts from abstract-only studies are lower bounds: a molecule panel that sits in a full text that is "
                      "not open is not seen in the abstract, so abstract-only extraction can only lower the number of molecules named.")


def _distinct(values) -> str:
    seen = []
    for v in values:
        v = "" if pd.isna(v) else str(v).strip()
        if v and v not in seen:
            seen.append(v)
    return " | ".join(seen)


def _pesticide_label(row) -> str:
    if row.level == "molecule":
        return row.active
    if row.level == "class":
        return f"{row.cls} (class only)"
    return "pesticides, unspecified"


def table1(records: pd.DataFrame, papers: pd.DataFrame, *, abstract_only_studies: set) -> pd.DataFrame:
    """Characteristics of the included studies by outcome group (main layer): one row per study and outcome group.

    `papers` is the pool (`key`, `title`, `year`, `journal`), joined on each study's primary paper; `abstract_only_studies` is the
    study-level set (`abstract_only_studies`) that its `abstract_only` mark reads. Ecological studies are in
    the table with their design group shown. A field that differs across the reports of a study is listed with every value
    (" | "), primary report first. `outcome_detail` lists the outcome text as the paper printed it (the cognitive test names
    are there so that the grouping of adult cognitive tests under dementia_cognitive can be seen, plan "Deviations")."""
    recs = records.copy()
    missing = [c for c in ("paper", "primary_paper", "outcome_text", "pesticide_as_named", "fulltext_status") if c not in recs.columns]
    if missing:
        raise ValueError(f"the records lack columns {missing}")
    _records(records)                                      # the linkage checks: allowed values, a name wherever the level needs one
    main = recs[recs["layer"].eq("main")]
    info = papers.drop_duplicates("key").set_index("key")
    absent = sorted(set(main["primary_paper"]) - set(info.index))
    if absent:
        raise ValueError(f"primary papers not in papers: {absent[:5]}")
    order = {g: i for i, g in enumerate(OUTCOME_GROUPS)}
    unknown = sorted(set(main["outcome_group"]) - set(order))
    if unknown:
        raise ValueError(f"main-layer outcome groups outside {OUTCOME_GROUPS}: {unknown}")
    rows = []
    for (group, study), part in main.groupby(["outcome_group", "study_id"], sort=False):
        primary_first = part.assign(_p=part["paper"].ne(part["primary_paper"])).sort_values("_p", kind="stable")
        primary = primary_first["primary_paper"].iloc[0]
        row = {"outcome_group": group, "study_id": study, "primary_paper": primary,
               "year": info.at[primary, "year"], "journal": info.at[primary, "journal"], "title": info.at[primary, "title"]}
        for column in PAPER_LEVEL:
            row[column] = _distinct(primary_first[column])
        row["abstract_only"] = "yes" if study in abstract_only_studies else "no"
        row["pesticides"] = "; ".join(sorted({_pesticide_label(r) for r in part.itertuples()}))
        row["outcome_detail"] = "; ".join(_distinct(primary_first["outcome_text"]).split(" | "))
        row["n_records"] = len(part)
        rows.append(row)
    table = pd.DataFrame(rows, columns=TABLE1_COLUMNS)
    table["_o"] = table["outcome_group"].map(order)
    return table.sort_values(["_o", "year", "study_id"], kind="stable").drop(columns="_o").reset_index(drop=True)


def _main_individual_molecule(records: pd.DataFrame) -> pd.DataFrame:
    """The main-layer, individual-level, molecule-level records, with every column (the population of the primary measure)."""
    records = records.reset_index(drop=True)          # a frame built by concat can repeat index labels; select by mask, not by label
    _records(records)                                  # the linkage checks
    return records[records["layer"].eq("main") & ~records["design_group"].eq("ecological") & records["level"].eq("molecule")]


def abstract_only_studies(records: pd.DataFrame, paper_status: pd.DataFrame, fulltext: pd.DataFrame) -> set:
    """The included studies that are abstract-only: none of their included reports has open full text (the one definition, see the
    module docstring). A full-text report whose rows all duplicated another report's has no record of its own and still gives the
    study a full text, so the status is read from the retrieval table for every included paper. ValueError if an included paper has
    no retrieval status, or if `records` and `paper_status` name different studies."""
    included = paper_status[paper_status["status"].eq("included")]
    status = fulltext.set_index("key")["fulltext_status"]
    absent = sorted(set(included["paper"]) - set(status.index))
    if absent:
        raise ValueError(f"included papers with no full-text status: {absent[:5]}")
    has_full = included.assign(_f=[status[p] == "full" for p in included["paper"]]).groupby("study_id")["_f"].any()
    if set(has_full.index) != set(records["study_id"]):
        raise ValueError("the records and paper_status name different studies")
    return set(has_full.index[~has_full])


def _with_abstract_only(frame, records, key, name, abstract_only):
    """Adds `name`: for each molecule in `frame[key]`, how many of its main-layer individual-level studies are abstract-only (the
    study-level set `abstract_only`)."""
    molecule = _main_individual_molecule(records)
    counts = {a: len(set(g["study_id"]) & abstract_only) for a, g in molecule.groupby("active")}
    frame = frame.copy()
    frame[name] = [counts.get(a, 0) for a in frame[key]]
    return frame


def table2(records: pd.DataFrame, census: pd.DataFrame, *, abstract_only_studies: set, hazard=hazard_of) -> pd.DataFrame:
    """Studies to register (`pem.linkage.studies_to_register`) with the outcome-group split and the abstract-only count added.
    `n_records` counts association records, `n_studies` studies; `outcome_groups` reads "group: studies (records)"."""
    base = studies_to_register(records, census, hazard=hazard)
    molecule = _main_individual_molecule(records)
    split = {a: "; ".join(f"{g}: {p['study_id'].nunique()} studies ({len(p)} records)" for g, p in sorted(
        part.groupby("outcome_group"), key=lambda kv: OUTCOME_GROUPS.index(kv[0]) if kv[0] in OUTCOME_GROUPS else 99))
        for a, part in molecule.groupby("active")}
    base["outcome_groups"] = base["active"].map(split)
    return _with_abstract_only(base, records, "active", ABSTRACT_ONLY_MOLECULE_COLUMN, abstract_only_studies)


def table3(records: pd.DataFrame, targets: pd.DataFrame, tier: str = "3", *, abstract_only_studies: set, hazard=hazard_of) -> pd.DataFrame:
    """Register to studies for one tier of the gap list: the study counts and the hazard classification side by side, and how many
    of the molecule-level studies are abstract-only (study level: lower bounds). The tier 2 supplement (`tier="2"`) adds the ecological
    column, which is never association evidence. A target in class `other` has n/a, never 0, in the class column."""
    picked = targets[targets["tier"].astype(str).eq(tier)]
    table = register_to_studies(records, picked)
    flags = pd.DataFrame([{c: hazard(a)[c] for c in TABLE3_HAZARD} for a in table["active"]], index=table.index, columns=TABLE3_HAZARD)
    table = pd.concat([table, flags], axis=1).merge(picked[["active", "n_food_pairs_no_mrl"]], on="active", how="left")
    table = _with_abstract_only(table, records, "active", ABSTRACT_ONLY_MOLECULE_COLUMN, abstract_only_studies)
    if tier != HEADLINE_TIER:
        eco = ecological_coverage(records, picked)
        table = table.merge(eco, on="active", how="left")
    return table


def affiliation_only_sensitivity(records: pd.DataFrame, paper_status: pd.DataFrame, targets: pd.DataFrame) -> dict:
    """Final review I-2: the DEV-17 sensitivity analysis, computed (DEV-17(e) said it was "computable, not computed"). An `affiliation_only`
    paper or record is one whose Indian basis rests on the author's recorded address alone (`pem.indiabasis`), not on the paper's own
    words, NLM's indexing, or a reader's recorded answer. `n_papers` and `n_records` count those among the INCLUDED papers and the
    association records; `n_no_study_without` is the primary measure (`pem.linkage.no_study_share`, tier 3) recomputed with every
    affiliation_only record removed: because removing a record can only take a tier-3 molecule from "has a study" to "has none", never the
    other way, `n_no_study_without` is always `n_no_study` or more. ValueError if either frame has no `india_basis` column."""
    for frame, name in ((records, "records"), (paper_status, "paper_status")):
        if "india_basis" not in frame.columns:
            raise ValueError(f"{name} has no india_basis column: DEV-17's basis table has not been read into it")
    if "status" not in paper_status.columns:
        raise ValueError("paper_status has no status column")
    n_papers = int((paper_status["status"].eq("included") & paper_status["india_basis"].eq("affiliation_only")).sum())
    n_records = int(records["india_basis"].eq("affiliation_only").sum())
    without = records[~records["india_basis"].eq("affiliation_only")]
    n_no_study_without, n_targets = no_study_share(without, targets, HEADLINE_TIER)
    return {"n_papers": n_papers, "n_included_papers": int(paper_status["status"].eq("included").sum()), "n_records": n_records,
            "n_total_records": len(records), "n_no_study_without": n_no_study_without, "n_targets": n_targets}


def table3_summary(records: pd.DataFrame, targets: pd.DataFrame, paper_status: pd.DataFrame | None = None) -> pd.DataFrame:
    """The primary measure (the number of the 35 tier 3 pesticides with no study) and its three sensitivity analyses, each out of
    the targets, with the tier 2 primary measure beside them. `applies_to` is what the class analysis can differ for. When `paper_status`
    is given AND both frames carry `india_basis` (final review I-2; older fixture tables may not), a fifth row adds the affiliation-only
    sensitivity (`affiliation_only_sensitivity`); otherwise the five original rows are unchanged."""
    h = headline(records, targets)
    n2, of2 = no_study_share(records, targets, "2")
    rows = [("primary", h["n_no_study"], h["n_targets"], "", f"hypothesis refuted if {REFUTED_AT} or more have a study"),
            ("sensitivity_class", h["sensitivity_class"], h["n_targets"], h["sensitivity_class_applies_to"],
             f"class-only studies counted; can differ only for {h['sensitivity_class_applies_to']} targets whose class is a chemical class"),
            ("sensitivity_biomarker", h["sensitivity_biomarker"], h["n_targets"], "", "biomarker-layer studies counted"),
            ("sensitivity_ecological", h["sensitivity_ecological"], h["n_targets"], "", "ecological studies counted"),
            ("tier2_primary", n2, of2, "", "tier 2 supplement, no hypothesis")]
    if paper_status is not None and "india_basis" in records.columns and "india_basis" in paper_status.columns:
        s = affiliation_only_sensitivity(records, paper_status, targets)
        rows.append(("sensitivity_without_affiliation_only", s["n_no_study_without"], s["n_targets"], s["n_papers"],
                    f"affiliation_only papers and records removed (final review I-2): {s['n_papers']} of {s['n_included_papers']} included papers, "
                    f"{s['n_records']} of {s['n_total_records']} records rest on author affiliation alone"))
    return pd.DataFrame(rows, columns=["measure", "n", "of", "applies_to", "note"])


def table4(records: pd.DataFrame) -> pd.DataFrame:
    """The biomarker layer: one row per biomarker RECORD (genotoxicity or cholinesterase), with the four-item checklist as
    extracted and never combined into a tier. `also_in_main_layer` marks the records of studies that are also in the main layer."""
    _records(records)
    recs = records.copy()
    in_main = set(recs.loc[recs["layer"].eq("main"), "study_id"])
    bm = recs[recs["layer"].eq("biomarker")].copy()
    bm["marker_family"] = bm["outcome_group"]
    bm["also_in_main_layer"] = ["yes" if s in in_main else "no" for s in bm["study_id"]]
    order = {g: i for i, g in enumerate(_MARKER_ORDER)}
    unknown = sorted(set(bm["marker_family"]) - set(order))
    if unknown:
        raise ValueError(f"biomarker records with a marker family outside {_MARKER_ORDER}: {unknown}")
    bm = bm.assign(_o=bm["marker_family"].map(order)).sort_values(["_o", "study_id", "active", "record_id"], kind="stable")
    return bm[TABLE4_COLUMNS].reset_index(drop=True)


def abstract_only_counts(records: pd.DataFrame, paper_status: pd.DataFrame, fulltext: pd.DataFrame, targets: pd.DataFrame) -> dict:
    """The included studies that are abstract-only, how many of them name a gap-list molecule, and how many tier 3 targets rest only on them.

    A study is abstract-only by `abstract_only_studies` (the one definition). "Names a gap-list molecule" uses the primary measure's own population: a main-layer,
    individual-level, molecule-level record of a tier 3 target (or of any gap target, tier 2 included).

    `n_with_study_only_via_abstract_only` (of `..._of`) is on the SAME study-level rule: of the tier 3 targets that have a study at
    all, the number whose every study is abstract-only. So it can never exceed what `n_abstract_only` allows: no abstract-only
    study, no such target."""
    abstract_only = abstract_only_studies(records, paper_status, fulltext)
    studies = set(records["study_id"])
    molecule = _main_individual_molecule(records)
    tier3 = set(targets.loc[targets["tier"].astype(str).eq(HEADLINE_TIER), "active"])
    gap = set(targets["active"])
    naming3 = {s for s, a in zip(molecule["study_id"], molecule["active"]) if a in tier3}
    naming_gap = {s for s, a in zip(molecule["study_id"], molecule["active"]) if a in gap}
    studied = {a: set(part["study_id"]) for a, part in molecule[molecule["active"].isin(tier3)].groupby("active")}
    return {"n_studies": len(studies), "n_abstract_only": len(abstract_only),
            "n_abstract_only_naming_tier3_target": len(abstract_only & naming3),
            "n_abstract_only_naming_gap_target": len(abstract_only & naming_gap),
            "n_with_study_only_via_abstract_only": sum(ids <= abstract_only for ids in studied.values()),
            "n_with_study_only_via_abstract_only_of": len(studied), "abstract_only_note": ABSTRACT_ONLY_NOTE}


def headline_record(records: pd.DataFrame, targets: pd.DataFrame, paper_status: pd.DataFrame, fulltext: pd.DataFrame) -> dict:
    """What `headline.json` holds: every key `pem.linkage.headline` returns, plus the keys it does not (layer overlap, the abstract-only
    counts that sit beside the headline), the tier shares as (number, of) pairs, and counts of records and studies."""
    out = dict(headline(records, targets))
    out["refuted_at"] = REFUTED_AT
    out["layer_overlap"] = layer_overlap(records)
    out.update(abstract_only_counts(records, paper_status, fulltext, targets))
    # the share that sits beside the headline, as (number, of) with its denominator; the part of the headline that rests on it
    # (`n_with_study_only_via_abstract_only`) was set by `abstract_only_counts` on the same study-level rule
    out["abstract_only_share"] = [out["n_abstract_only"], out["n_studies"]]
    for tier in ("3", "2"):
        k, n = no_study_share(records, targets, tier)
        out[f"no_study_tier{tier}"] = [k, n]
    out["n_records"] = len(records)
    out["n_records_main_layer"] = int(records["layer"].eq("main").sum())
    out["n_records_biomarker_layer"] = int(records["layer"].eq("biomarker").sum())
    out["n_records_in_a_shared_key_group"] = int((pd.to_numeric(records["key_group_size"]) > 1).sum())
    return out
