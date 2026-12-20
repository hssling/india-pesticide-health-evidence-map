"""Phase 2, Task 29 (DEV-25): the two rounds' included papers grouped into ONE set of study populations, and the combined evidence tables.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/20_combine.py

READS the union population map (data/extraction/population_map_union.csv, `08_population_map.py collect --union`), with the author's answers laid over it at read time (data/extraction/population_overrides.csv,
`pem.popoverride`, Task 32, DEV-29: the splits, the merge and the papers the grouper never saw; the map file itself is never edited), the registered round's rows and the arm's rows through the reading
code both rounds already use (`09_reconcile.load_inputs` / `build_tables`, `19_reconcile_backward.round_tables`: the arm without the provisional holds and without the correction notice),
and the two rounds' committed paper-status and exclusion tables (checked against the code: the included papers must be the same set). It writes, and never overwrites either round's own file:
  data/extraction/records_combined.csv            every registered and arm record: `09_reconcile.RECORD_FILE_COLUMNS` + `source` (registered / backward); study_id and population_id from the UNION map
  data/extraction/paper_status_combined.csv       both rounds' paper status (the arm's top-up under `backward` too), STATUS_COLUMNS + `source` + `sub_reason`, study_id from the union map
  data/extraction/exclusions_combined.csv         both rounds' exclusions, EXCLUSION_COLUMNS + `source` + `sub_reason`
  data/extraction/reconcile_counts_combined.csv   measure,value

NO SECOND LINKER. The studies come from `pem.evidence.link_reports` run on the union's paper rows with the union population ids, and the records from `09_reconcile._records` on both rounds'
association rows: the DEV-7 collapse (rows of one study that resolve to the same level, molecule or class, and outcome group are kept once, from the best report) is therefore computed over the
union, exactly as 09 computes it within the registered round, and a registered paper's record can now be collapsed into another registered or arm report of the same study. `key_group` and
`key_group_size` are the union's.

ONE REASON VOCABULARY (ruling R3). The arm's adjudicators used the tenth exclusion word `no_pesticide_exposure` for four papers. The registered convention (DEV-4, `04_ta_batches.REASON_ALIASES`)
carries it as `out_of_scope_outcome` with the word kept visible, and so does this step: `reason` is `out_of_scope_outcome` and `sub_reason` is `no_pesticide_exposure`. The one word beyond the
frozen codes that remains is `insufficient_information`, the arm's provisional holds (DEV-24), which are the author's to answer.
"""
import importlib
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem import linkage, popoverride, robredo
from pem.evidence import link_reports

rec = importlib.import_module("09_reconcile")
pm = importlib.import_module("08_population_map")
arm_mod = importlib.import_module("19_reconcile_backward")

ROOT = Path(__file__).resolve().parents[1]
OUT = Path("data") / "extraction"
FILES = {"records": OUT / "records_combined.csv", "status": OUT / "paper_status_combined.csv", "exclusions": OUT / "exclusions_combined.csv",
         "counts": OUT / "reconcile_counts_combined.csv"}
RECORD_COLUMNS = rec.RECORD_FILE_COLUMNS + ["source"]
STATUS_COLUMNS = rec.STATUS_COLUMNS + ["source", "sub_reason"]
EXCLUSION_COLUMNS = rec.EXCLUSION_COLUMNS + ["source", "sub_reason"]
CARRIED = {"no_pesticide_exposure": "out_of_scope_outcome"}           # DEV-4 / `04_ta_batches.REASON_ALIASES`: the word and the frozen code that carries it
_n = pm._n


def link_union(paper_rows, population_map) -> pd.DataFrame:
    """`paper_rows` (the included papers of both rounds, with a `source` column) linked into studies on the union map: `population_id`, `study_id`, `primary`, `linked_reports`, indexed by paper.
    ValueError for a label the map does not hold. This is `09_reconcile.build_tables`' own step."""
    pop = {_n(a): b for a, b in zip(population_map["label"], population_map["population_id"])}
    absent = sorted({p for p in paper_rows["population"] if _n(p) not in pop})
    if absent:
        raise ValueError(f"population labels not in population_map_union.csv (run 08_population_map.py --union again): {absent}")
    paper_rows = paper_rows.reset_index(drop=True)
    paper_rows["population_id"] = [pop[_n(p)] for p in paper_rows["population"]]
    linked = link_reports(paper_rows.assign(paper_id=paper_rows["paper"]).assign(population_label=paper_rows["population"]).assign(population=paper_rows["population_id"]))
    linked["population"] = linked["population_label"]
    return linked.set_index("paper")


def combined_records(assoc, linked, rob=None) -> tuple:
    """(records with a `source` column, the number of records that share a key with another record from the same paper) over BOTH rounds' association rows. `rob` is the risk-of-bias redo's
    lookup (`pem.robredo.read_lookup`, Task 33, DEV-30), laid over the papers' key-item ratings before the tiers are computed; None changes nothing."""
    problems = []
    records, shared = rec._records(assoc, linked, problems, rob=rob)
    if problems:
        raise ValueError("; ".join(problems))
    rec.check_records(records)
    resolved = records[records["level"] != rec.UNRESOLVED]
    linkage._records(resolved)                       # the linkage code's own checks, as 09 runs them
    source = linked["source"]
    return records.assign(source=records["paper"].map(source))[RECORD_COLUMNS], shared


def carry_reason(table) -> pd.DataFrame:
    """`reason` with ruling R3 applied: an aliased exclusion word becomes the frozen code that carries it, the word kept in `sub_reason` (blank for every other row)."""
    table = table.copy()
    table["sub_reason"] = [r if r in CARRIED else "" for r in table["reason"]]
    table["reason"] = [CARRIED.get(r, r) for r in table["reason"]]
    return table


def round_inputs(root):
    """(registered tables, [arm tables of the two rounds]) from the reading code."""
    kwargs, _ = rec.load_inputs(root, need_map=False)
    registered = rec.build_tables(**kwargs)
    arms = []
    for source, arm in arm_mod.ROUNDS:
        with arm_mod.arm_vocabulary():
            arms.append(arm_mod.round_tables(root, arm)[0])
    return registered, arms


def read_committed(root, name):
    return pd.read_csv(Path(root) / OUT / name, dtype=str, keep_default_na=False, encoding="utf-8")


def arm_round(table) -> pd.DataFrame:
    """The arm's committed table with its two rounds (`backward`, `backward_topup`) under the one `source` the combined tables use: `backward`."""
    return table.assign(source="backward")


def combined_inputs(root) -> tuple:
    """(papers, association rows, linked) of the two rounds together, before any record is built: the step `build` and the risk-of-bias redo (`21_rob_redo.py`) share. ValueError on a problem."""
    root = Path(root)
    registered, arms = round_inputs(root)
    papers = pd.concat([registered.included_papers.assign(source="registered")] + [t.included_papers.assign(source="backward") for t in arms], ignore_index=True)
    assoc = pd.concat([registered.assoc_rows] + [t.assoc_rows for t in arms], ignore_index=True)
    if not papers["paper"].is_unique:
        raise ValueError(f"a paper is included in both rounds: {sorted(papers.loc[papers['paper'].duplicated(), 'paper'])}")
    union_map = popoverride.apply(read_committed(root, "population_map_union.csv"), papers[["paper", "population"]], popoverride.read_table(root))      # the author's answers (DEV-29), over the grouper's own map
    return papers, assoc, link_union(papers, union_map)


def build(root=None) -> dict:
    """Write the combined tables and return the counts. ValueError, nothing written, on any problem."""
    root = Path(ROOT if root is None else root)
    papers, assoc, linked = combined_inputs(root)
    rob = robredo.read_lookup(root)                  # data/extraction/rob_redo_items.csv (Task 33, DEV-30); absent: nothing is redone
    gone = robredo.stale(rob, papers["paper"])
    if gone:
        raise ValueError(f"rob_redo_items.csv holds papers that are not included papers of the combined set: {gone[:5]}")
    records, shared = combined_records(assoc, linked, rob=rob)
    status = pd.concat([read_committed(root, "paper_status.csv").assign(source="registered"),
                        arm_round(read_committed(root, "paper_status_backward.csv")).assign(study_id="")], ignore_index=True)
    included = set(status.loc[status["status"] == "included", "paper"])
    if included != set(papers["paper"]):
        raise ValueError(f"the committed paper-status tables and the reading code disagree about the included papers: {sorted(included ^ set(papers['paper']))[:5]}")
    status["study_id"] = [linked["study_id"].get(p, "") if s == "included" else "" for p, s in zip(status["paper"], status["status"])]
    status = carry_reason(status.reindex(columns=rec.STATUS_COLUMNS + ["source"]))[STATUS_COLUMNS]
    exclusions = carry_reason(pd.concat([read_committed(root, "exclusions.csv").assign(source="registered"), arm_round(read_committed(root, "exclusions_backward.csv"))], ignore_index=True))[EXCLUSION_COLUMNS]
    listed = pm.list_union(root)
    if set(listed["paper"]) != included:
        raise ValueError("the union listing and the included papers differ: the union map is stale")
    study_rounds = linked.groupby("study_id")["source"].agg(lambda s: frozenset(s))
    arm_papers = linked[linked["source"] == "backward"]
    joined = arm_papers["study_id"].map(lambda s: "registered" in study_rounds[s])
    changed = pd.read_csv(root / "outputs" / "population_union_vs_registered.csv", dtype=str, keep_default_na=False)
    counts = {"papers": len(status), "papers_registered": int((status["source"] == "registered").sum()), "papers_backward": int((status["source"] == "backward").sum()),
              "included_papers": len(included), "included_papers_registered": int((linked["source"] == "registered").sum()), "included_papers_backward": len(arm_papers),
              "excluded": int((status["status"] == "excluded").sum()), "retracted": int((status["status"] == "retracted").sum()),
              "studies": int(linked["study_id"].nunique()), "studies_registered_only": int(sum(r == {"registered"} for r in study_rounds)),
              "studies_with_papers_from_both_rounds": int(sum(len(r) == 2 for r in study_rounds)), "studies_backward_only": int(sum(r == {"backward"} for r in study_rounds)),
              "arm_papers_joining_a_registered_population": int(joined.sum()), "arm_papers_forming_new_populations": int((~joined).sum()),
              "r1_registered_pairs_grouped_differently": len(changed),
              "records": len(records), "records_main_layer": int((records["layer"] == "main").sum()), "records_biomarker_layer": int((records["layer"] == "biomarker").sum()),
              "records_registered": int((records["source"] == "registered").sum()), "records_backward": int((records["source"] == "backward").sum()),
              "records_sharing_a_key": shared, "unresolved_records": int((records["level"] == rec.UNRESOLVED).sum()),
              "r3_no_pesticide_exposure_carried": int((exclusions["sub_reason"] == "no_pesticide_exposure").sum()),
              "insufficient_information_provisional_holds": int((exclusions["reason"] == "insufficient_information").sum())}
    out = {"records": records, "status": status, "exclusions": exclusions, "counts": pd.DataFrame(list(counts.items()), columns=["measure", "value"])}
    for key, frame in out.items():
        path = root / FILES[key]
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    return counts


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/20_combine.py")
    try:
        counts = build(ROOT)
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")
    print(", ".join(f"{k} {v}" for k, v in counts.items()))


if __name__ == "__main__":
    main(sys.argv[1:])
