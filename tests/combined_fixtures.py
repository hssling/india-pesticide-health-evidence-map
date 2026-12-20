"""Shared test material for Task 31: the worked pipeline state of `p12_fixtures` (the registered round) plus a citation-searching arm, as the combined tables hold them.

Registered round (p12_fixtures): k4 (S1) and k5 (S2) included, k6 and k9 excluded, k7 retracted, k8 not obtained.
Arm (six candidates a1..a6, one round with an empty top-up):
  a1 abstract only, included, joins the registered study S2 (a main-layer record of its own)          -> a study with papers from both rounds
  a2 full text, included, NO association record (a zero-row include)                                  -> study S4
  a3 full text, included, its one record names a pesticide that could not be placed (biomarker layer) -> study S5
  a4 abstract only, excluded `insufficient_information`, PROVISIONAL (held for the author)
  a5 abstract only, excluded `not_india`
  a6 full text not obtained
The combined tables: 5 included papers (2 registered + 3 arm); 4 studies (S1, S2, S4, S5); 6 records (4 registered + 2 arm; 4 main, 2 biomarker; 1 unresolved).
"""
import pandas as pd
from p12_fixtures import (FULLTEXT, HANDSEARCH_LOG, PAPER_STATUS, POOL, RECORDS, RETRACTIONS, ROUTES, SEARCH_LOG, rec,
                          records_frame)

from pem.eligibilityoverride import DECIDED_BY_PROVISIONAL

ARM_POOL = pd.DataFrame({"key": [f"a{i}" for i in range(1, 7)], "pmid": "", "doi": "", "title": [f"arm title {i}" for i in range(1, 7)], "year": "2005",
                         "journal": "J Arm", "language": "eng", "pmcid": "", "pub_types": "", "sources": "backward"})
ARM_POOL_KEPT = ARM_POOL
TOPUP_EMPTY = ARM_POOL.iloc[0:0]
ARM_STATUS = pd.DataFrame({"key": [f"a{i}" for i in range(1, 7)], "fulltext_status": ["abstract_only", "full", "full", "abstract_only", "abstract_only", "not_obtained_text"],
                           "source": "x", "path": ""})
TOPUP_STATUS = ARM_STATUS.iloc[0:0]
ARM_RETRACTIONS = pd.DataFrame({"key": [f"a{i}" for i in range(1, 7)], "pmid": "", "doi": "", "verdict": "not_retracted", "checked_on": "2026-12-19", "source": "pubmed",
                                "signal": "", "retry_round": "0"})
TOPUP_RETRACTIONS = ARM_RETRACTIONS.iloc[0:0]


def prisma_backward() -> pd.DataFrame:
    """outputs/prisma_backward.csv as the arm writes it: one block per round, the top-up block of zeros (with its own lines)."""
    first = [("identification", "references_identified", 100), ("identification", "removed:country_filter", 78), ("identification", "removed_before_screening", 78),
             ("identification", "candidates", 22), ("identification", "duplicates_removed", 2), ("screening", "screened", 20),
             ("screening", "excluded_at_title_abstract", 14), ("screening", "kept", 6), ("retrieval", "fulltext_not_obtained", 1),
             ("retrieval", "fulltext_abstract_only", 3), ("retrieval", "fulltext_full", 2), ("retrieval", "retraction_check_unreachable", 1), ("assessment", "assessed", 5),
             ("assessment", "excluded:insufficient_information", 1), ("assessment", "excluded:not_india", 1), ("assessment", "retracted", 0),
             ("included", "included_papers", 3), ("included", "included_papers_main_layer", 1), ("included", "included_papers_biomarker_layer", 1),
             ("included", "included_papers_no_records", 1), ("included", "included_records_main_layer", 1), ("included", "included_records_biomarker_layer", 1)]
    topup = [("identification", "references_identified", 10), ("identification", "removed:country_filter", 8), ("identification", "removed_before_screening", 8),
             ("identification", "candidates", 2), ("identification", "duplicates_removed", 0), ("screening", "screened", 2),
             ("screening", "excluded_at_title_abstract", 2), ("screening", "kept", 0), ("retrieval", "fulltext_not_obtained", 0),
             ("retrieval", "fulltext_abstract_only", 0), ("retrieval", "fulltext_full", 0), ("assessment", "assessed", 0),
             ("assessment", "retracted", 0), ("included", "included_papers", 0)]
    rows = [{"section": s, "line": line, "source": "backward", "n": n, "from": f"data/x.csv: {line}",
             "note": "1 of them provisional, held for the author" if line == "excluded:insufficient_information" else ""} for s, line, n in first]
    rows += [{"section": s, "line": line, "source": "backward_topup", "n": n, "from": f"data/y.csv: {line}", "note": ""} for s, line, n in topup]
    return pd.DataFrame(rows)


def counts_combined() -> pd.DataFrame:
    values = {"papers": 10, "papers_registered": 5, "papers_backward": 5, "included_papers": 5, "included_papers_registered": 2, "included_papers_backward": 3,
              "excluded": 4, "retracted": 1, "studies": 4, "studies_registered_only": 1, "studies_with_papers_from_both_rounds": 1, "studies_backward_only": 2,
              "records": 6, "records_main_layer": 4, "records_biomarker_layer": 2, "records_registered": 4, "records_backward": 2, "unresolved_records": 1}
    return pd.DataFrame(list(values.items()), columns=["measure", "value"])


def _source(frame, source):
    return frame.assign(source=source)


def records_combined() -> pd.DataFrame:
    registered = RECORDS.copy()
    arm = records_frame([rec("S2", "a1", "molecule", "malathion", group="parkinson", fulltext="abstract_only", rob="not_assessable", primary_paper="k5"),
                         rec("S5", "a3", "unresolved", group="cholinesterase", name="Baytex-1000")])
    arm.loc[arm["level"].eq("unresolved"), ["active", "cls"]] = ""
    return pd.concat([_source(registered, "registered"), _source(arm, "backward")], ignore_index=True)


def paper_status_combined() -> pd.DataFrame:
    base = PAPER_STATUS.copy()
    base["rule_unrunnable"], base["retraction_signal"], base["india_basis"] = "no", "", "reader"
    arm = pd.DataFrame({"paper": ["a1", "a2", "a3", "a4", "a5"], "status": ["included"] * 3 + ["excluded"] * 2,
                        "reason": ["include", "include", "include", "insufficient_information", "not_india"],
                        "decided_by": ["rule", "rule", "rule", DECIDED_BY_PROVISIONAL, "rule"], "matched_phrase": "",
                        "study_id": ["S2", "S4", "S5", "", ""], "rule_unrunnable": "no", "retraction_signal": "", "india_basis": "reader"})
    out = pd.concat([_source(base, "registered"), _source(arm, "backward")], ignore_index=True)
    out["sub_reason"] = ""
    return out


def write_combined(root, **replace):
    """The combined files (and the arm's) into a repository `make_root` already filled with the registered files."""
    files = {"data/extraction/records_combined.csv": records_combined(), "data/extraction/paper_status_combined.csv": paper_status_combined(),
             "data/extraction/reconcile_counts_combined.csv": counts_combined(), "outputs/prisma_backward.csv": prisma_backward(),
             "data/search/records_backward.csv": ARM_POOL, "data/search/records_backward_topup_kept.csv": TOPUP_EMPTY,
             "data/fulltext/status_backward.csv": ARM_STATUS, "data/fulltext/status_backward_topup.csv": TOPUP_STATUS,
             "outputs/retractions_backward.csv": ARM_RETRACTIONS, "outputs/retractions_backward_topup.csv": TOPUP_RETRACTIONS}
    files.update(replace)
    for rel, frame in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(path, index=False, lineterminator="\n")
    return root
