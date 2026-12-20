"""The PRISMA flow of the combined evidence set (Task 31, DEV-27): the registered round's flow, the citation-searching arm's flow, and the one included box.

Three parts, each a table of `pem.prisma.FLOW_COLUMNS` so that prisma.csv stays one table:

  the registered flow     `flow_all_studies`: `pem.prisma.flow` computed exactly as before, on the registered round's own files, except that included studies WITHOUT an
                          association record (the zero-row includes of DEV-22) are carried instead of refused (see `pem.combined`); it adds the lines `included_studies_no_record` and
                          `excluded_full_text_provisional`. Every other line is `pem.prisma.flow`'s own.
  the arm                 `arm_flow`: the lines of outputs/prisma_backward.csv (every number comes from that file; its `from` column goes into the `note`), the arm's two rounds
                          (`backward` and its top-up `backward_topup`) added, under the line name `arm_<line>`. `check_arm` holds the arm to the same arithmetic as the flow.
  the included box        `combined_lines`: the counts of data/extraction/reconcile_counts_combined.csv as lines `combined_<measure>`. `check_combined` holds the three parts to one another:
                          the papers sent to the readers, included, excluded and retracted of the two flows add up to the combined counts.

A flow that does not add up is an error, never a diagram.
"""
import pandas as pd

from pem.combined import zero_record_studies
from pem.eligibilityoverride import DECIDED_BY_PROVISIONAL
from pem.prisma import FLOW_COLUMNS, flow, stage_counts, stage_pool

ARM_SOURCES = ("backward", "backward_topup")                 # the arm's rounds, in the order outputs/prisma_backward.csv lists them
ARM_COLUMNS = ["section", "line", "source", "n", "from", "note"]
COMBINED_MEASURES = [("combined_sent_to_readers", "papers"), ("combined_excluded_full_text", "excluded"), ("combined_retracted", "retracted"),
                     ("combined_included_papers", "included_papers"), ("combined_included_studies", "studies"),
                     ("combined_included_records", "records"), ("combined_included_records_main_layer", "records_main_layer"),
                     ("combined_included_records_biomarker_layer", "records_biomarker_layer"),
                     ("combined_studies_with_papers_from_both_rounds", "studies_with_papers_from_both_rounds")]


def flow_all_studies(pool, ta_routes, fulltext, paper_status, records, retractions, search_log, handsearch_log) -> pd.DataFrame:
    """`pem.prisma.flow` on a round whose included studies may have no association record. The studies with no record are given a placeholder record in the main layer
    (so that the flow's own consistency checks can run over every included paper), the placeholder is then taken out of the main-layer line, and the line
    `included_studies_no_record` says how many there were; the identity `studies = main + biomarker - both + no record` is checked on the result."""
    zero = zero_record_studies(records, paper_status)
    cols = ["study_id", "layer", "primary_paper"]
    placeholders = pd.DataFrame([{"study_id": s, "layer": "main", "primary_paper": papers[0]} for s, papers in zero.items()], columns=cols)
    padded = pd.concat([records[cols], placeholders], ignore_index=True)
    table = flow(pool, ta_routes, fulltext, paper_status, padded, retractions, search_log, handsearch_log)
    sp = stage_pool(pool, ta_routes, fulltext, paper_status, padded, retractions)
    silent = {papers[0] for papers in zero.values()}
    sp["included_studies_main_layer"] &= ~sp["key"].isin(silent)
    sp["included_studies_no_record"] = sp["key"].isin(silent)
    provisional = set()
    if "decided_by" in paper_status.columns:
        provisional = set(paper_status.loc[paper_status["status"].eq("excluded") & paper_status["decided_by"].eq(DECIDED_BY_PROVISIONAL), "paper"])
    sp["excluded_full_text_provisional"] = sp["key"].isin(provisional)
    new = []
    for line, section, note in (("included_studies_no_record", "included", "included studies with no association record (zero-row includes, DEV-22): in the studies, in neither layer"),
                                ("excluded_full_text_provisional", "assessment", "of the excluded at full text: held for the author, excluded provisionally (DEV-22)")):
        new.append((line, {"section": section, "line": line, **stage_counts(sp, line), "note": note}))
    where = table.index[table["line"].eq("included_studies_main_layer")][0]
    table.loc[where, ["n", "non_english", "language_unknown"]] = list(stage_counts(sp, "included_studies_main_layer").values())
    rows = table.to_dict("records")
    rows.insert(max(i for i, r in enumerate(rows) if str(r["line"]).startswith("excluded:")) + 1, new[1][1])
    rows.append(new[0][1])
    out = pd.DataFrame(rows, columns=FLOW_COLUMNS)
    n = out.set_index("line")["n"]
    if n["included_studies"] != n["included_studies_main_layer"] + n["included_studies_biomarker_layer"] - n["included_studies_both_layers"] + n["included_studies_no_record"]:
        raise ValueError("the PRISMA flow does not add up: studies != main + biomarker - both + no record")
    return out


def arm_flow(prisma_backward: pd.DataFrame) -> pd.DataFrame:
    """The arm's lines (`FLOW_COLUMNS`), named `arm_<line>`, each the sum of the arm's rounds in outputs/prisma_backward.csv; `note` carries the file each figure comes from, the
    rounds' own numbers and the file's note. ValueError for a missing column, a round that is not a known one, a count that is not a whole number or a line given twice for one round."""
    missing = [c for c in ARM_COLUMNS if c not in prisma_backward.columns]
    if missing:
        raise ValueError(f"prisma_backward.csv lacks the columns {missing}")
    unknown = sorted(set(prisma_backward["source"]) - set(ARM_SOURCES))
    if unknown:
        raise ValueError(f"prisma_backward.csv holds rounds this reading does not know: {unknown}")
    if prisma_backward.duplicated(["line", "source"]).any():
        raise ValueError("prisma_backward.csv gives a line twice for one round")
    rows = []
    for line in dict.fromkeys(prisma_backward["line"]):
        part = prisma_backward[prisma_backward["line"].eq(line)]
        try:
            counts = {s: int(v) for s, v in zip(part["source"], part["n"])}
        except ValueError as err:
            raise ValueError(f"prisma_backward.csv: the count of {line} is not a whole number") from err
        files = list(dict.fromkeys(part["from"]))
        notes = [t for t in dict.fromkeys(part["note"]) if t]
        rows.append({"section": part["section"].iloc[0], "line": f"arm_{line}", "n": sum(counts.values()), "non_english": None, "language_unknown": None,
                     "note": "; ".join(["from " + " | ".join(files), "rounds: " + ", ".join(f"{s} {counts[s]}" for s in ARM_SOURCES if s in counts)] + notes)})
    table = pd.DataFrame(rows, columns=FLOW_COLUMNS)
    check_arm(table)
    return table


def check_arm(table: pd.DataFrame) -> None:
    """ValueError unless the arm's lines add up: identified - removed before screening = candidates; candidates - duplicates removed = screened (identification closes, final review
    I-1); screened = excluded at title and abstract + kept; kept = not obtained + abstract only + full text; assessed = abstract only + full text; assessed = excluded + retracted +
    included."""
    n = table.set_index("line")["n"]
    need = [f"arm_{x}" for x in ("references_identified", "removed_before_screening", "candidates", "duplicates_removed", "screened", "excluded_at_title_abstract", "kept",
                                 "fulltext_not_obtained", "fulltext_abstract_only", "fulltext_full", "assessed", "retracted", "included_papers")]
    absent = [x for x in need if x not in n.index]
    if absent:
        raise ValueError(f"the arm's flow has no line {absent}")
    removed = sum(v for k, v in n.items() if k.startswith("arm_removed:"))
    excluded = sum(v for k, v in n.items() if k.startswith("arm_excluded:"))
    problems = []
    for left, right, what in ((n["arm_references_identified"] - n["arm_removed_before_screening"], n["arm_candidates"], "identified - removed before screening = candidates"),
                              (removed, n["arm_removed_before_screening"], "the removal reasons add to removed before screening"),
                              (n["arm_candidates"] - n["arm_duplicates_removed"], n["arm_screened"], "candidates - duplicates removed = screened"),
                              (n["arm_screened"], n["arm_excluded_at_title_abstract"] + n["arm_kept"], "screened = excluded at title and abstract + kept"),
                              (n["arm_kept"], n["arm_fulltext_not_obtained"] + n["arm_fulltext_abstract_only"] + n["arm_fulltext_full"], "kept = not obtained + abstract only + full text"),
                              (n["arm_assessed"], n["arm_fulltext_abstract_only"] + n["arm_fulltext_full"], "assessed = abstract only + full text"),
                              (n["arm_assessed"], excluded + n["arm_retracted"] + n["arm_included_papers"], "assessed = excluded + retracted + included")):
        if left != right:
            problems.append(f"{what}: {left} != {right}")
    if problems:
        raise ValueError("the arm's flow does not add up: " + "; ".join(problems))


def read_counts(counts: pd.DataFrame) -> dict:
    """`reconcile_counts_combined.csv` (measure, value) as {measure: int}. ValueError for a missing column, a measure twice or a value that is not a whole number."""
    if not {"measure", "value"} <= set(counts.columns):
        raise ValueError("reconcile_counts_combined.csv lacks the columns measure, value")
    if counts["measure"].duplicated().any():
        raise ValueError("reconcile_counts_combined.csv gives a measure twice")
    try:
        return {m: int(v) for m, v in zip(counts["measure"], counts["value"])}
    except ValueError as err:
        raise ValueError("reconcile_counts_combined.csv holds a value that is not a whole number") from err


def combined_lines(counts: dict) -> pd.DataFrame:
    """The included box of the combined flow (lines `combined_*`), read from `counts` (`read_counts`); ValueError if a measure is missing."""
    absent = [m for _, m in COMBINED_MEASURES if m not in counts]
    if absent:
        raise ValueError(f"reconcile_counts_combined.csv has no measure {absent}")
    return pd.DataFrame([{"section": "included", "line": line, "n": counts[m], "non_english": None, "language_unknown": None,
                          "note": f"from data/extraction/reconcile_counts_combined.csv: {m}"} for line, m in COMBINED_MEASURES], columns=FLOW_COLUMNS)


def check_combined(registered: pd.DataFrame, arm: pd.DataFrame, counts: dict) -> None:
    """ValueError unless the registered flow, the arm's flow and the combined counts agree: papers sent to the readers, included, excluded at full text and retracted of the two
    streams add up to the combined counts, and the records of the two rounds add up to the records."""
    r, a = registered.set_index("line")["n"], arm.set_index("line")["n"]
    arm_excluded = sum(v for k, v in a.items() if k.startswith("arm_excluded:"))
    problems = []
    for left, right, what in ((r["sent_to_readers"], counts["papers_registered"], "registered papers sent to the readers"),
                              (a["arm_assessed"], counts["papers_backward"], "the arm's papers assessed"),
                              (r["included_papers"], counts["included_papers_registered"], "registered included papers"),
                              (a["arm_included_papers"], counts["included_papers_backward"], "the arm's included papers"),
                              (r["included_papers"] + a["arm_included_papers"], counts["included_papers"], "included papers of the two streams"),
                              (r["excluded_full_text"] + arm_excluded, counts["excluded"], "papers excluded at full text of the two streams"),
                              (r["retracted"] + a["arm_retracted"], counts["retracted"], "retracted papers of the two streams"),
                              (counts["papers_registered"] + counts["papers_backward"], counts["papers"], "papers of the two rounds"),
                              (counts["records_registered"] + counts["records_backward"], counts["records"], "records of the two rounds"),
                              (counts["records_main_layer"] + counts["records_biomarker_layer"], counts["records"], "records of the two layers")):
        if left != right:
            problems.append(f"{what}: {left} != {right}")
    if problems:
        raise ValueError("the combined flow does not add up: " + "; ".join(problems))


def combined_flow(registered: pd.DataFrame, prisma_backward: pd.DataFrame, counts_frame: pd.DataFrame) -> pd.DataFrame:
    """The registered flow, then the arm's, then the combined included box, as one table (checked)."""
    counts = read_counts(counts_frame)
    arm = arm_flow(prisma_backward)
    check_combined(registered, arm, counts)
    rows = registered.to_dict("records") + arm.to_dict("records") + combined_lines(counts).to_dict("records")
    return pd.DataFrame(rows, columns=FLOW_COLUMNS)
