"""The combined reading (Task 31, DEV-27): what the registered round's tables and figures need to read the COMBINED evidence set.

The frozen modules (`pem.prisma`, `pem.tables`, `pem.linkage`, `pem.figures`) were written for one round whose every included study has an association record
and whose every record names a resolved pesticide. The combined set (`data/extraction/*_combined.csv`, DEV-25) has neither property:

  * 3 included studies have NO association record (the zero-row includes of DEV-22 and DEV-24), so `records` and `paper_status` name different studies;
  * 3 records of the arm name a pesticide that could not be placed (`level == unresolved`), which `pem.linkage._records` refuses.

This module adapts the FRAMES, never the frozen code: `split_unresolved` takes the unresolved records out of what the linkage code is given (and says
how many), `studies_with_records` drops the included papers of the zero-record studies from the paper-status table the abstract-only definition is
given, `abstract_only_all_studies` counts the abstract-only studies over ALL included studies (the zero-record ones too), and `by_source` counts papers,
studies and records by round. Every function here is a counting or splitting step on committed tables; none changes a value.
"""
import pandas as pd

UNRESOLVED = "unresolved"
ROUNDS = ("registered", "backward")


def split_unresolved(records: pd.DataFrame) -> tuple:
    """(records the linkage code can read, the unresolved records). ValueError if an unresolved record is in the MAIN layer: the main layer's tables
    count molecules, and a record with no molecule would be dropped from them without a word. (The 3 unresolved records of the data are biomarker records.)"""
    if "level" not in records.columns:
        raise ValueError("the records have no level column")
    bad = records["level"].eq(UNRESOLVED)
    if (bad & records["layer"].eq("main")).any():
        raise ValueError("a main-layer record has an unresolved pesticide: it cannot be left out of the main-layer tables silently")
    return records[~bad].reset_index(drop=True), records[bad].reset_index(drop=True)


def zero_record_studies(records: pd.DataFrame, paper_status: pd.DataFrame) -> dict:
    """{study_id: sorted included papers} for the included studies with no association record. ValueError for a record whose study has no included paper."""
    included = paper_status[paper_status["status"].eq("included")]
    stray = sorted(set(records["study_id"]) - set(included["study_id"]))
    if stray:
        raise ValueError(f"the records name studies that have no included paper: {stray[:5]}")
    silent = included[~included["study_id"].isin(set(records["study_id"]))]
    return {s: sorted(part["paper"]) for s, part in silent.groupby("study_id")}


def studies_with_records(paper_status: pd.DataFrame, records: pd.DataFrame) -> pd.DataFrame:
    """`paper_status` without the included papers of the studies that have no record: the frame `pem.tables.abstract_only_studies` accepts (it requires the records
    and the status table to name the same studies)."""
    silent = zero_record_studies(records, paper_status)
    drop = paper_status["status"].eq("included") & paper_status["study_id"].isin(set(silent))
    return paper_status[~drop].reset_index(drop=True)


def abstract_only_all_studies(paper_status: pd.DataFrame, fulltext: pd.DataFrame) -> set:
    """The abstract-only studies over ALL included studies (`pem.tables.abstract_only_studies`' rule, without its demand that every study has a record):
    a study none of whose included reports has open full text. ValueError if an included paper has no retrieval status."""
    included = paper_status[paper_status["status"].eq("included")]
    status = fulltext.set_index("key")["fulltext_status"]
    absent = sorted(set(included["paper"]) - set(status.index))
    if absent:
        raise ValueError(f"included papers with no full-text status: {absent[:5]}")
    has_full = included.assign(_f=[status[p] == "full" for p in included["paper"]]).groupby("study_id")["_f"].any()
    return set(has_full.index[~has_full])


def by_source(records: pd.DataFrame, paper_status: pd.DataFrame) -> dict:
    """Papers, studies and records by round, from the combined tables (their `source` column):
    included papers and records per round; studies with papers from the registered round only, the arm only, or both; studies in all."""
    for name, frame in (("records", records), ("paper_status", paper_status)):
        if "source" not in frame.columns:
            raise ValueError(f"{name} has no source column: these are not the combined tables")
    included = paper_status[paper_status["status"].eq("included")]
    unknown = sorted((set(included["source"]) | set(records["source"])) - set(ROUNDS))
    if unknown:
        raise ValueError(f"unknown sources {unknown}")
    rounds = included.groupby("study_id")["source"].agg(frozenset)
    return {"included_papers": {r: int(included["source"].eq(r).sum()) for r in ROUNDS},
            "records": {r: int(records["source"].eq(r).sum()) for r in ROUNDS},
            "studies": {"registered_only": int(sum(s == {"registered"} for s in rounds)), "backward_only": int(sum(s == {"backward"} for s in rounds)),
                        "both_rounds": int(sum(len(s) == 2 for s in rounds)), "all": len(rounds)}}


def table4_with_unresolved(table4_frame: pd.DataFrame, unresolved: pd.DataFrame, records: pd.DataFrame) -> pd.DataFrame:
    """Table 4 (`pem.tables.table4`, built on the resolved records) with the unresolved biomarker records added as rows of their own, so that every biomarker
    record of the combined set is in the table: the pesticide is shown as printed, `active` and `cls` stay blank, `level` says it is unresolved. The sort is the
    table's own (marker family, study, molecule, record)."""
    if unresolved.empty:
        return table4_frame
    in_main = set(records.loc[records["layer"].eq("main"), "study_id"])
    add = unresolved[unresolved["layer"].eq("biomarker")].copy()
    add["marker_family"] = add["outcome_group"]
    add["also_in_main_layer"] = ["yes" if s in in_main else "no" for s in add["study_id"]]
    out = pd.concat([table4_frame, add[table4_frame.columns]], ignore_index=True)
    families = ["genotoxicity", "cholinesterase"]                         # pem.tables._MARKER_ORDER
    order = {g: families.index(g) if g in families else 99 for g in out["marker_family"].unique()}
    return out.assign(_o=out["marker_family"].map(order)).sort_values(["_o", "study_id", "active", "record_id"], kind="stable").drop(columns="_o").reset_index(drop=True)
