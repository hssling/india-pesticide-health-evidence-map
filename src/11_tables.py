"""Phase 2, step 11: the PRISMA flow, Tables 1 to 4 and the headline record: every number the paper quotes, from the record table.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/11_tables.py              the COMBINED evidence set (DEV-25, DEV-27): the registered round and the citation-searching arm
  PYTHONPATH=src python src/11_tables.py --registered the registered round alone (the reading of Task 12)

INPUTS (committed values, no source text):
  data/search/records.csv, outputs/search_log.csv, outputs/handsearch_log.csv    the pool and where it came from
  data/screening/ta_routes.csv                                                    the title-and-abstract routes
  data/fulltext/status.csv, outputs/retractions.csv                               retrieval status and the retraction check
  data/extraction/records.csv, paper_status.csv                                   09_reconcile.py's tables (the registered round)
  data/pinned/pesticide_hazard.csv, census_pairs.csv                              study 25 and study 24, for the gap list
  COMBINED reading, in addition (20_combine.py, 14_backward_arm.py and its steps):
  data/extraction/records_combined.csv, paper_status_combined.csv, reconcile_counts_combined.csv     the tables the paper reports (154 papers, 139 studies, 298 records)
  outputs/prisma_backward.csv                                                      the arm's flow, every figure with its `from` file
  data/search/records_backward.csv, records_backward_topup_kept.csv                the arm's papers (Table 1's journal, year, title)
  data/fulltext/status_backward.csv, status_backward_topup.csv                     the arm's retrieval status
  outputs/retractions_backward.csv, retractions_backward_topup.csv                 the arm's retraction check

THE COMBINED READING (DEV-27). Tables 1 to 4, Fig. 2, Fig. 3 and headline.json read records_combined.csv and paper_status_combined.csv, so a table of records says "records" and of
studies "studies" over the union of the two rounds (DEV-7). `pem.*` is not changed: the frames are adapted (`pem.combined`): the 3 unresolved records (biomarker layer) are
kept out of the linkage code and added back to Table 4 as rows of their own, and the 3 included studies with no association record are carried (they are in the abstract-only counts
over all studies, `abstract_only_union`). prisma.csv holds three parts (`pem.prismacombined`): the registered flow as `pem.prisma.flow` computes it, the arm's flow (`arm_*` lines,
read from outputs/prisma_backward.csv) and the included box (`combined_*` lines, read from reconcile_counts_combined.csv); they are checked against one another.

WRITES (outputs/): prisma.csv, table1.csv, table2.csv, table3.csv (the 35 tier 3 pesticides), table3_summary.csv (the primary measure
and its three sensitivity analyses, each out of the targets, plus a fifth row for the affiliation-only sensitivity, final review
I-2: `pem.tables.affiliation_only_sensitivity`), table3_tier2.csv (the supplement, with the ecological column), table4.csv
and headline.json. Nothing is written unless every input is consistent and every table can be built.

NOT READY WHILE RETRIEVAL IS UNFINISHED: a record whose full-text status is `retrieval_failed` (a service failed, not "no open copy")
stops the run, because the abstract-only share and every molecule count depend on it.

headline.json holds every key `pem.linkage.headline` returns and adds what it does not: `layer_overlap`, the abstract-only counts that
sit beside the headline (`n_abstract_only` of `n_studies`; the number of tier 3 pesticides whose only studies are abstract-only), the
tier shares as [number, of] pairs, the dates of the retraction checks and counts of records and studies. A molecule count from
abstract-only studies is a lower bound (`abstract_only_note`). Tables of records say "records", never "studies" (DEV-7).
"""
import json
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.combined import (abstract_only_all_studies, by_source, split_unresolved, studies_with_records, table4_with_unresolved,
                          zero_record_studies)
from pem.hazard import hazard_of
from pem.linkage import gap_targets
from pem.prismacombined import combined_flow, flow_all_studies
from pem.tables import abstract_only_studies, headline_record, table1, table2, table3, table3_summary, table4

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_TARGETS = {"3": 35, "2": 91}      # the gap list the plan fixes before any search (study 25 tiers at the pinned version)


def _read(path):
    path = Path(path)
    if not path.exists():
        raise ValueError(f"{path} is missing")
    return pd.read_csv(path, dtype=str, keep_default_na=False)


REGISTERED_FILES = {"pool": "data/search/records.csv", "search_log": "outputs/search_log.csv", "handsearch_log": "outputs/handsearch_log.csv",
                    "ta_routes": "data/screening/ta_routes.csv", "fulltext": "data/fulltext/status.csv", "retractions": "outputs/retractions.csv",
                    "records": "data/extraction/records.csv", "paper_status": "data/extraction/paper_status.csv",
                    "hazard": "data/pinned/pesticide_hazard.csv", "census": "data/pinned/census_pairs.csv"}
COMBINED_FILES = {"records": "data/extraction/records_combined.csv", "paper_status": "data/extraction/paper_status_combined.csv",
                  "counts_combined": "data/extraction/reconcile_counts_combined.csv", "prisma_backward": "outputs/prisma_backward.csv",
                  "pool_backward": "data/search/records_backward.csv", "pool_backward_topup": "data/search/records_backward_topup_kept.csv",
                  "fulltext_backward": "data/fulltext/status_backward.csv", "fulltext_backward_topup": "data/fulltext/status_backward_topup.csv",
                  "retractions_backward": "outputs/retractions_backward.csv", "retractions_backward_topup": "outputs/retractions_backward_topup.csv"}


def load_inputs(root=None, registered=False) -> dict:
    """Every input as a frame of strings. ValueError, naming the file, if one is missing.

    The registered round's files are always read under their own names (`pool`, `fulltext`, `retractions`, `records_registered`, `paper_status_registered`: the flow of the registered round
    is computed on them). With `registered=False` (the default) `records` and `paper_status` are the COMBINED tables and `pool_all`, `fulltext_all` and `retractions_all` the union of the two
    rounds' files; with `registered=True` they are the registered round's own and the `*_all` frames are the same frames."""
    root = Path(ROOT if root is None else root)
    inputs = {name: _read(root / rel) for name, rel in REGISTERED_FILES.items()}
    inputs["records_registered"], inputs["paper_status_registered"] = inputs["records"], inputs["paper_status"]
    inputs["combined"] = not registered
    if registered:
        inputs.update(pool_all=inputs["pool"], fulltext_all=inputs["fulltext"], retractions_all=inputs["retractions"])
        return inputs
    inputs.update({name: _read(root / rel) for name, rel in COMBINED_FILES.items()})
    inputs["pool_all"] = pd.concat([inputs["pool"], inputs["pool_backward"], inputs["pool_backward_topup"]], ignore_index=True)
    inputs["fulltext_all"] = pd.concat([inputs["fulltext"], inputs["fulltext_backward"], inputs["fulltext_backward_topup"]], ignore_index=True)
    inputs["retractions_all"] = pd.concat([inputs["retractions"], inputs["retractions_backward"], inputs["retractions_backward_topup"]], ignore_index=True)
    return inputs


def check_ready(inputs: dict) -> None:
    """RuntimeError unless full-text retrieval has finished in EVERY round read (no `retrieval_failed`, the arm's included) and there is something to tabulate."""
    failed = inputs["fulltext_all"].loc[inputs["fulltext_all"]["fulltext_status"] == "retrieval_failed", "key"]
    if len(failed):
        raise RuntimeError(f"full-text retrieval is not finished: {len(failed)} records are retrieval_failed, for example "
                           f"{sorted(failed)[:5]}. Re-run 06_fulltext.py (or the arm's retrieval) until none is; every abstract-only number depends on it")
    if inputs["records"].empty:
        raise RuntimeError("the association-record table has no records: nothing to tabulate")


def flow_of(inputs: dict) -> pd.DataFrame:
    """The registered round's flow as `pem.prisma.flow` computes it (studies with no record carried, `pem.prismacombined.flow_all_studies`); in the combined reading the arm's
    flow and the combined included box follow in the same table, checked against one another."""
    registered = flow_all_studies(inputs["pool"], inputs["ta_routes"], inputs["fulltext"], inputs["paper_status_registered"], inputs["records_registered"],
                                  inputs["retractions"], inputs["search_log"], inputs["handsearch_log"])
    if not inputs["combined"]:
        return registered
    return combined_flow(registered, inputs["prisma_backward"], inputs["counts_combined"])


def targets_of(inputs: dict) -> pd.DataFrame:
    """The gap list (`pem.linkage.gap_targets`) and a check that it is the list the plan fixed (35 tier 3, 91 tier 2)."""
    targets = gap_targets(inputs["hazard"], inputs["census"])
    found = targets["tier"].astype(str).value_counts().to_dict()
    if {k: found.get(k, 0) for k in EXPECTED_TARGETS} != EXPECTED_TARGETS:
        raise ValueError(f"the gap list is not the registered one: {found}, expected {EXPECTED_TARGETS}; the pinned inputs changed")
    return targets


def headline_of(inputs: dict, targets: pd.DataFrame) -> dict:
    """headline.json: every key `pem.tables.headline_record` returns (on the records the linkage code can read), then what the combined reading adds. The record counts are over ALL
    records (the unresolved ones too: `n_records_unresolved` of them); the study counts of the pem keys are over the studies with a resolved record, and `n_studies_all`,
    `abstract_only_union` and `studies_by_source` are over every included study."""
    records_all, paper_status, fulltext = inputs["records"], inputs["paper_status"], inputs["fulltext_all"]
    records, unresolved = split_unresolved(records_all)
    ps = studies_with_records(paper_status, records)
    headline = headline_record(records, targets, ps, fulltext)
    headline["n_records"] = len(records_all)
    headline["n_records_main_layer"] = int(records_all["layer"].eq("main").sum())
    headline["n_records_biomarker_layer"] = int(records_all["layer"].eq("biomarker").sum())
    headline["n_records_in_a_shared_key_group"] = int((pd.to_numeric(records_all["key_group_size"]) > 1).sum())
    headline["n_records_unresolved"] = len(unresolved)
    rt = inputs["retractions_all"]
    headline["retraction_check_dates"] = sorted(set(rt["checked_on"]))
    headline["n_retractions_found"] = int(rt.loc[rt["verdict"] == "retracted", "key"].nunique())
    included = paper_status[paper_status["status"].eq("included")]
    silent = zero_record_studies(records_all, paper_status)
    abstract_all = abstract_only_all_studies(paper_status, fulltext)
    status = fulltext.set_index("key")["fulltext_status"]
    only = included[[status[p] == "abstract_only" for p in included["paper"]]]
    headline["n_studies_all"] = int(included["study_id"].nunique())
    headline["n_studies_no_record"] = len(silent)
    headline["abstract_only_union"] = {"n_studies": int(included["study_id"].nunique()), "n_abstract_only": len(abstract_all),
                                      "n_abstract_only_no_record_studies": len(abstract_all & set(silent)),
                                      "n_included_papers": len(included), "n_included_papers_abstract_only": len(only),
                                      "studies_share": [len(abstract_all), int(included["study_id"].nunique())]}
    if inputs["combined"]:
        counts = by_source(records_all, paper_status)
        headline["included_papers_by_source"] = counts["included_papers"]
        headline["records_by_source"] = counts["records"]
        headline["studies_by_source"] = counts["studies"]
        headline["n_studies_with_papers_from_both_rounds"] = counts["studies"]["both_rounds"]
        headline["n_included_papers_abstract_only_by_source"] = {r: int(only["source"].eq(r).sum()) for r in counts["included_papers"]}
    # final review M-1: the plan (L202) asks for the share of INCLUDED STUDIES that are abstract-only, which is `abstract_only_union` (over every
    # included study), never `abstract_only_share` (the pem key, over only the studies with a resolved record: `n_studies` below that). Use
    # `abstract_only_share` only beside a label that says so ("of the studies with a resolved record", as beside "molecule counts are lower bounds").
    u = headline["abstract_only_union"]
    by_source_text = (f" ({', '.join(f'{v} {k}' for k, v in headline['n_included_papers_abstract_only_by_source'].items())})"
                      if "n_included_papers_abstract_only_by_source" in headline else "")
    headline["abstract_only_note_for_the_paper"] = (
        f"The paper's share of abstract-only INCLUDED STUDIES is {u['n_abstract_only']} of {u['n_studies']} "
        f"({100 * u['n_abstract_only'] / u['n_studies']:.1f}%); of REPORTS, {u['n_included_papers_abstract_only']} of {u['n_included_papers']}{by_source_text}. "
        f"`abstract_only_share` ({headline['abstract_only_share']}) is the narrower pem key, over the {headline['abstract_only_share'][1]} "
        "studies that have a resolved record (n_studies_all minus n_studies_no_record minus the studies whose only record is unresolved): use it "
        "only beside a label that says so.")
    return headline


def build_all(inputs: dict, hazard=hazard_of) -> dict:
    """Name -> frame (or dict for headline). Nothing is written here."""
    check_ready(inputs)
    records, unresolved = split_unresolved(inputs["records"])
    targets = targets_of(inputs)
    headline = headline_of(inputs, targets)
    ps = studies_with_records(inputs["paper_status"], records)
    ao = abstract_only_studies(records, ps, inputs["fulltext_all"])      # the one study-level definition, used everywhere
    return {"prisma": flow_of(inputs), "table1": table1(records, inputs["pool_all"], abstract_only_studies=ao),
            "table2": table2(records, inputs["census"], abstract_only_studies=ao, hazard=hazard),
            "table3": table3(records, targets, "3", abstract_only_studies=ao, hazard=hazard),
            "table3_summary": table3_summary(records, targets, paper_status=inputs["paper_status"]),  # final review I-2: the affiliation-only sensitivity row
            "table3_tier2": table3(records, targets, "2", abstract_only_studies=ao, hazard=hazard),
            "table4": table4_with_unresolved(table4(records), unresolved, records), "headline": headline}


def build(root=None, out=None, hazard=hazard_of, registered=False) -> dict:
    """Build every table and write them to `out` (default <root>/outputs). Returns the headline record."""
    root = Path(ROOT if root is None else root)
    out = Path(out) if out is not None else root / "outputs"
    built = build_all(load_inputs(root, registered=registered), hazard=hazard)
    out.mkdir(parents=True, exist_ok=True)
    for name, frame in built.items():
        if name == "headline":
            (out / "headline.json").write_text(json.dumps(frame, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        else:
            frame.to_csv(out / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")
    return built["headline"]


def main(argv):
    assert_pem_is_local()
    if argv not in ([], ["--registered"]):
        sys.exit("usage: PYTHONPATH=src python src/11_tables.py [--registered]")
    try:
        h = build(ROOT, registered=bool(argv))
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")
    print(f"primary measure: {h['n_no_study']} of {h['n_targets']} tier 3 pesticides have no study (refuted: {h['refuted']}); "
          f"abstract-only studies: {h['n_abstract_only']} of {h['n_studies']}; layer overlap {h['layer_overlap']}; "
          f"{h['n_records']} records ({h['n_records_main_layer']} main, {h['n_records_biomarker_layer']} biomarker, {h['n_records_unresolved']} unresolved); "
          f"all studies {h['n_studies_all']} ({h['n_studies_no_record']} with no record), abstract-only over all studies {h['abstract_only_union']['n_abstract_only']}")


if __name__ == "__main__":
    main(sys.argv[1:])
