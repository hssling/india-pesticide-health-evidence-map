"""Indirect-exposure sensitivity (Task 38, DEV-34): exploratory, post hoc, never the registered primary measure.

A pre-submission review found that the two tier 3 pesticides with an Indian main-layer study are linked through an INDIRECT exposure measure:
    carbendazim  the exposure measure is an anti-carbendazim antibody titre, not a dose (kind `antibody_titre`);
    glyphosate   the exposure measure is urinary aminomethylphosphonic acid (AMPA), a glyphosate breakdown product that need not come from glyphosate (kind `metabolite_not_specific`).
The registered rule counts both as a study naming the molecule (33 of 35 tier 3 pesticides without one). This module recomputes the primary measure with those records set aside, from the
committed records and the committed tier 3 list, in three scenarios:
    registered rule                       every main-layer, individual-level, molecule-level record counts                                    33 of 35
    excluding the metabolite linkage      the AMPA record (kind metabolite_not_specific) does not count                                        34 of 35
    excluding both indirect linkages      the AMPA record and the antibody-titre records (kind antibody_titre) do not count                    35 of 35
The curated list is `data/indirect_exposure_linkages.csv` (record_id, active, kind, what_was_measured, checked_against).
"""
import pandas as pd

from pem.linkage import no_study_share

LINKAGE_COLUMNS = ["record_id", "active", "kind", "what_was_measured", "checked_against"]
KINDS = ("antibody_titre", "metabolite_not_specific")
SENSITIVITY_COLUMNS = ["measure", "n", "of", "note"]
STATUS = "exploratory, post hoc (DEV-34): proposed by a pre-submission review and checked against the papers; the registered primary measure is unchanged"


def read_linkages(path) -> pd.DataFrame:
    """The curated linkage file as strings. ValueError for a missing column, a kind outside `KINDS` or a record listed twice."""
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    if list(table.columns) != LINKAGE_COLUMNS:
        raise ValueError(f"{path} must have the columns {LINKAGE_COLUMNS}, not {list(table.columns)}")
    bad = sorted(set(table["kind"]) - set(KINDS))
    if bad:
        raise ValueError(f"unknown kind {bad}; allowed: {list(KINDS)}")
    if table["record_id"].duplicated().any():
        raise ValueError("a record is listed twice in the linkage file")
    return table


def check_linkages(linkages: pd.DataFrame, records: pd.DataFrame) -> None:
    """ValueError unless every listed record exists in the records, is a main-layer record, and names the active the file says."""
    by_id = records.set_index("record_id")
    for row in linkages.itertuples(index=False):
        if row.record_id not in by_id.index:
            raise ValueError(f"{row.record_id} is not a record of records_combined.csv")
        rec = by_id.loc[row.record_id]
        if rec["layer"] != "main":
            raise ValueError(f"{row.record_id} is not a main-layer record")
        if rec["active"] != row.active:
            raise ValueError(f"{row.record_id}: the record names {rec['active']!r}, the linkage file {row.active!r}")


def scenarios(records: pd.DataFrame, targets: pd.DataFrame, linkages: pd.DataFrame) -> dict:
    """{scenario: (tier 3 pesticides with no study, tier 3 pesticides)} computed with `pem.linkage.no_study_share`. `records` carries record_id."""
    check_linkages(linkages, records)
    ids = lambda *kinds: set(linkages.loc[linkages["kind"].isin(kinds), "record_id"])  # noqa: E731
    drop = lambda s: records[~records["record_id"].isin(s)]  # noqa: E731
    return {"registered": no_study_share(records, targets, "3"),
            "without_metabolite": no_study_share(drop(ids("metabolite_not_specific")), targets, "3"),
            "without_both": no_study_share(drop(ids(*KINDS)), targets, "3")}


def sensitivity_table(records: pd.DataFrame, targets: pd.DataFrame, linkages: pd.DataFrame) -> pd.DataFrame:
    """The rows of outputs/indirect_exposure_sensitivity.csv (`SENSITIVITY_COLUMNS`)."""
    s = scenarios(records, targets, linkages)
    main = records[records["layer"].eq("main")]
    inverse = main[main["direction"].eq("inverse")]
    titre = set(linkages.loc[linkages["kind"].eq("antibody_titre"), "record_id"])
    papers = set(main.loc[main["record_id"].isin(titre), "primary_paper"])
    if len(papers) != 1:
        raise ValueError(f"the antibody-titre records come from {len(papers)} papers, expected one")
    paper = papers.pop()
    rows = [("tier3_no_study_registered_rule", *s["registered"], "the registered primary measure: no main-layer, individual-level, molecule-level study names the molecule (" + STATUS + ")"),
            ("tier3_no_study_excluding_metabolite_linkage", *s["without_metabolite"], "as above with the urinary AMPA record (mapped to glyphosate by the registered alias rule) set aside; exploratory, post hoc"),
            ("tier3_no_study_excluding_both_indirect_linkages", *s["without_both"], "as above with the AMPA record and the antibody-titre records (carbendazim) set aside; exploratory, post hoc"),
            ("inverse_main_layer_records_that_are_antibody_titres", int(inverse["record_id"].isin(titre).sum()), len(inverse),
             "main-layer records coded inverse that describe an antibody titre rather than an exposure level; the paper is the one named below"),
            ("main_layer_records_of_the_antibody_titre_paper", int(main["record_id"].isin(titre).sum()), len(main), f"main-layer records of {paper} (all are antibody-titre records) out of all main-layer records")]
    return pd.DataFrame(rows, columns=SENSITIVITY_COLUMNS)
