"""Phase 2, step 11: the PRISMA flow, Tables 1 to 4 and the headline record: every number the paper quotes, from the record table.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/11_tables.py

INPUTS (committed values, no source text):
  data/search/records.csv, outputs/search_log.csv, outputs/handsearch_log.csv    the pool and where it came from
  data/screening/ta_routes.csv                                                    the title-and-abstract routes
  data/fulltext/status.csv, outputs/retractions.csv                               retrieval status and the retraction check
  data/extraction/records.csv, paper_status.csv                                   09_reconcile.py's tables
  data/pinned/pesticide_hazard.csv, census_pairs.csv                              study 25 and study 24, for the gap list

WRITES (outputs/): prisma.csv, table1.csv, table2.csv, table3.csv (the 35 tier 3 pesticides), table3_summary.csv (the primary measure
and its three sensitivity analyses, each out of the targets), table3_tier2.csv (the supplement, with the ecological column), table4.csv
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
from pem.hazard import hazard_of
from pem.linkage import gap_targets
from pem.prisma import flow
from pem.tables import abstract_only_studies, headline_record, table1, table2, table3, table3_summary, table4

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_TARGETS = {"3": 35, "2": 91}      # the gap list the plan fixes before any search (study 25 tiers at the pinned version)


def _read(path):
    path = Path(path)
    if not path.exists():
        raise ValueError(f"{path} is missing")
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def load_inputs(root=None) -> dict:
    """Every input as a frame of strings. ValueError, naming the file, if one is missing."""
    root = Path(ROOT if root is None else root)
    p = {"pool": "data/search/records.csv", "search_log": "outputs/search_log.csv", "handsearch_log": "outputs/handsearch_log.csv",
         "ta_routes": "data/screening/ta_routes.csv", "fulltext": "data/fulltext/status.csv", "retractions": "outputs/retractions.csv",
         "records": "data/extraction/records.csv", "paper_status": "data/extraction/paper_status.csv",
         "hazard": "data/pinned/pesticide_hazard.csv", "census": "data/pinned/census_pairs.csv"}
    return {name: _read(root / rel) for name, rel in p.items()}


def check_ready(inputs: dict) -> None:
    """RuntimeError unless full-text retrieval has finished (no `retrieval_failed`) and there is something to tabulate."""
    failed = inputs["fulltext"].loc[inputs["fulltext"]["fulltext_status"] == "retrieval_failed", "key"]
    if len(failed):
        raise RuntimeError(f"full-text retrieval is not finished: {len(failed)} records are retrieval_failed, for example "
                           f"{sorted(failed)[:5]}. Re-run 06_fulltext.py until none is; every abstract-only number depends on it")
    if inputs["records"].empty:
        raise RuntimeError("data/extraction/records.csv has no records: nothing to tabulate")


def flow_of(inputs: dict) -> pd.DataFrame:
    return flow(inputs["pool"], inputs["ta_routes"], inputs["fulltext"], inputs["paper_status"], inputs["records"],
                inputs["retractions"], inputs["search_log"], inputs["handsearch_log"])


def targets_of(inputs: dict) -> pd.DataFrame:
    """The gap list (`pem.linkage.gap_targets`) and a check that it is the list the plan fixed (35 tier 3, 91 tier 2)."""
    targets = gap_targets(inputs["hazard"], inputs["census"])
    found = targets["tier"].astype(str).value_counts().to_dict()
    if {k: found.get(k, 0) for k in EXPECTED_TARGETS} != EXPECTED_TARGETS:
        raise ValueError(f"the gap list is not the registered one: {found}, expected {EXPECTED_TARGETS}; the pinned inputs changed")
    return targets


def build_all(inputs: dict, hazard=hazard_of) -> dict:
    """Name -> frame (or dict for headline). Nothing is written here."""
    check_ready(inputs)
    records, targets = inputs["records"], targets_of(inputs)
    headline = headline_record(records, targets, inputs["paper_status"], inputs["fulltext"])
    rt = inputs["retractions"]
    headline["retraction_check_dates"] = sorted(set(rt["checked_on"]))
    headline["n_retractions_found"] = int(rt.loc[rt["verdict"] == "retracted", "key"].nunique())
    ao = abstract_only_studies(records, inputs["paper_status"], inputs["fulltext"])      # the one study-level definition, used everywhere
    return {"prisma": flow_of(inputs), "table1": table1(records, inputs["pool"], abstract_only_studies=ao),
            "table2": table2(records, inputs["census"], abstract_only_studies=ao, hazard=hazard),
            "table3": table3(records, targets, "3", abstract_only_studies=ao, hazard=hazard),
            "table3_summary": table3_summary(records, targets),
            "table3_tier2": table3(records, targets, "2", abstract_only_studies=ao, hazard=hazard),
            "table4": table4(records), "headline": headline}


def build(root=None, out=None, hazard=hazard_of) -> dict:
    """Build every table and write them to `out` (default <root>/outputs). Returns the headline record."""
    root = Path(ROOT if root is None else root)
    out = Path(out) if out is not None else root / "outputs"
    built = build_all(load_inputs(root), hazard=hazard)
    out.mkdir(parents=True, exist_ok=True)
    for name, frame in built.items():
        if name == "headline":
            (out / "headline.json").write_text(json.dumps(frame, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        else:
            frame.to_csv(out / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")
    return built["headline"]


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/11_tables.py")
    try:
        h = build(ROOT)
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")
    print(f"primary measure: {h['n_no_study']} of {h['n_targets']} tier 3 pesticides have no study (refuted: {h['refuted']}); "
          f"abstract-only studies: {h['n_abstract_only']} of {h['n_studies']}; layer overlap {h['layer_overlap']}")


if __name__ == "__main__":
    main(sys.argv[1:])
