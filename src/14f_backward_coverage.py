"""Phase 2, Task 17, step 5: which included studies had their reference list read, and why not for the rest. Corrects DEV-14's coverage claim.

Run: PYTHONPATH=src python src/14f_backward_coverage.py   (NOT with -I; needs network for the lookups)

The included set is outputs/included_set.csv (BOTH routes, the re-read merged at read time, src/15_reread_merge.py), the papers whose OpenAlex
reference list was fetched are the `source_key`s of data_raw/backward/refs_included.csv. The backward arm was built from the ADJUDICATED includes
only, so the papers both readers agreed on (route `agreed`) were never in its source list: they are counted and logged `not_attempted_agreed_route`
and NOT looked up here (whether to fetch them is the controller's scope decision). Every other included paper without a fetched list is looked up
now, by what it has: PMID (OpenAlex), DOI (OpenAlex and Crossref), or, with neither, the PMCID the registered pool holds (OpenAlex). A paper counts
as having a list only if a lookup returns references; a list whose references are all already held (a preprint that OpenAlex resolves to its
published twin) yields no new reference. NOTHING FOUND HERE IS SCREENED: the run reports how many references are new, and stops if any is, because
whether to run a top-up screen is the controller's decision and the two prefilters (country, topical) are not re-run here.

WRITES  outputs/backward_unreached.csv  one row per included paper without a fetched list: the lookup, what it returned, the outcome and the reason
        outputs/included_twin_reports.csv  an included paper whose lookup resolves to ANOTHER included paper (a preprint and its published version): two
                                        papers, one study, which a count of papers would count twice. A computed finding only: `linked_reports` is
                                        filled by code at reconciliation (09), after the population map (08), and is NOT set here
        outputs/backward_log.csv        the coverage counts, and one `unreached:<paper>:<outcome>` row per such paper (count = new references)
The HTTP user agent is pem.fetch.AGENT (nexus-studies-search/1.0), with no contact details.
"""
import importlib
import json
import sys
import urllib.error
import urllib.parse
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem import fetch, rereadmerge

ROOT = Path(__file__).resolve().parents[1]
OPENALEX = "https://api.openalex.org/works"
CROSSREF = "https://api.crossref.org/works/"
UNREACHED_COLUMNS = ["paper", "lookup", "openalex_id", "resolved_doi", "resolved_pmid", "resolved_type", "openalex_references",
                     "crossref_references", "new_references", "outcome", "reason"]


NOT_ATTEMPTED = {"lookup": "", "openalex_id": "", "resolved_doi": "", "resolved_pmid": "", "resolved_type": "", "openalex_references": "",
                 "crossref_references": "", "new_references": 0, "outcome": "not_attempted_agreed_route",
                 "reason": "both readers agreed on the paper, so it is in no adjudication file; the arm was built from the adjudicated includes only and "
                           "never had it in its source list. Not fetched in Task 17 (scope decision pending)"}


def get_json(url):
    """The parsed JSON of a GET, None on a 404 (the service answered: it does not hold the record); any other failure raises."""
    try:
        return json.loads(fetch.http_get(url))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def _read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _bare_doi(doi):
    return str(doi).strip().lower().removeprefix("https://doi.org/").removeprefix("http://doi.org/").removeprefix("https://dx.doi.org/")


def coverage(root):
    """(included keys, keys with a fetched reference list, the OpenAlex ids already held from every fetched list, {included key: route})."""
    root = Path(root)
    included = _read(root / "outputs" / "included_set.csv")
    included = included[included["eligibility"] == "include"]
    routes = dict(zip(included["paper"], included["route"]))
    included = list(included["paper"])
    back = root / "data_raw" / "backward"
    fetched = _read(back / "refs_included.csv")
    held = set(fetched["ref_id"]) | set(_read(back / "refs_reviews.csv")["ref_id"])
    return included, [k for k in included if k in set(fetched["source_key"])], held, routes


def look_up(key, pool_row, held, get=get_json):
    """One row of UNREACHED_COLUMNS for an included paper with no fetched list. `pool_row` is its record of the registered pool (dict)."""
    pmid, doi, pmcid = pool_row.get("pmid", ""), _bare_doi(pool_row.get("doi", "")), pool_row.get("pmcid", "")
    work, crossref, lookup = None, None, []
    if pmid:
        lookup.append("openalex:pmid")
        work = get(f"{OPENALEX}/pmid:{pmid}")
    elif doi:
        lookup += ["openalex:doi", "crossref:doi"]
        work = get(f"{OPENALEX}/https://doi.org/{urllib.parse.quote(doi, safe='/')}")
        crossref = get(CROSSREF + urllib.parse.quote(doi, safe="/"))
    elif pmcid:
        lookup.append("openalex:pmcid")
        work = get(f"{OPENALEX}/pmcid:{pmcid}")      # the single-entity route: the filter (list) route answers 429 where this does not
    refs = list((work or {}).get("referenced_works") or [])
    deposited = len(((crossref or {}).get("message") or {}).get("reference") or [])
    new = [r for r in refs if r not in held]
    ids = (work or {}).get("ids") or {}
    resolved_doi = _bare_doi((work or {}).get("doi") or "")
    resolved_pmid = str(ids.get("pmid", "")).rsplit("/", 1)[-1]
    if work is None:
        outcome, reason = "not_found", f"{' and '.join(lookup) or 'no lookup'} did not find the record"
    elif not refs and not deposited:
        outcome, reason = "empty_list", (f"OpenAlex holds the record ({work.get('type', '')}) with no referenced works"
                                        + (" and Crossref holds none for the DOI" if crossref is not None else ""))
    elif not new:
        twin = f"pmid:{resolved_pmid}" if resolved_pmid else resolved_doi
        reason = (f"OpenAlex resolves the identifier to a work whose {len(refs)} references are all already held"
                  + (f" ({twin}, DOI {resolved_doi}: the published version of the same study)" if resolved_doi and resolved_doi != doi else ""))
        outcome = "references_already_held"
    else:
        outcome, reason = "new_references", f"{len(new)} references not already held"
    return {"paper": key, "lookup": "+".join(lookup), "openalex_id": (work or {}).get("id", ""), "resolved_doi": resolved_doi,
            "resolved_pmid": resolved_pmid, "resolved_type": (work or {}).get("type", ""), "openalex_references": len(refs),
            "crossref_references": deposited, "new_references": len(new), "outcome": outcome, "reason": reason}


TWIN_COLUMNS = ["paper", "twin", "found_by", "paper_report_type", "twin_report_type", "paper_n_total", "twin_n_total", "paper_population",
                "twin_population", "paper_source", "twin_source", "paper_linked_reports", "twin_linked_reports", "population_map"]


def twin_pairs(detail, included, papers, population_map=None):
    """Rows of TWIN_COLUMNS: every looked-up included paper whose resolved PMID is another INCLUDED paper. `papers` is {paper: its paper row}
    (n_total, report_type, population, linked_reports, source). `population_map` is {population label: population_id} or None when the map
    (08_population_map.py) has not been built; the `population_map` column then says so, or whether the map already groups the pair."""
    rows = []
    for r in detail.to_dict("records"):
        twin = f"pmid:{r['resolved_pmid']}" if r["resolved_pmid"] else ""
        if not twin or twin == r["paper"] or twin not in set(included):
            continue
        one, two = papers.get(r["paper"], {}), papers.get(twin, {})
        if population_map is None:
            grouped = "not_built"
        else:
            ids = {population_map.get(x.get("population", "")) for x in (one, two)}
            grouped = "one_population" if len(ids) == 1 and None not in ids else "different_populations"
        rows.append({"paper": r["paper"], "twin": twin, "found_by": r["lookup"] + ":resolves_to_included_paper",
                     "paper_report_type": one.get("report_type", ""), "twin_report_type": two.get("report_type", ""),
                     "paper_n_total": one.get("n_total", ""), "twin_n_total": two.get("n_total", ""),
                     "paper_population": one.get("population", ""), "twin_population": two.get("population", ""),
                     "paper_source": one.get("source", ""), "twin_source": two.get("source", ""),
                     "paper_linked_reports": one.get("linked_reports", ""), "twin_linked_reports": two.get("linked_reports", ""),
                     "population_map": grouped})
    return pd.DataFrame(rows, columns=TWIN_COLUMNS)


def load_paper_rows(root):
    """({paper: paper row of the merged study rows, both routes}, {population label: population_id} or None if 08 has not been run)."""
    root = Path(root)
    runner = importlib.import_module("15_reread_merge")
    rows, _ = rereadmerge.merge_reread(root / runner.RETURNED, [(n, r) for n, r, _ in rereadmerge.present_rereads(root)])
    agreed = rereadmerge.settle_agreed(rows, rereadmerge.read_agreed(root / runner.AGREED), rereadmerge.load_india_basis(root))   # a routed, adjudicated paper is once
    rows = pd.concat([rows, agreed], ignore_index=True)
    papers = {r["paper"]: r for r in rows[rows["row_type"] == "paper"].to_dict("records")}
    path = root / "data" / "extraction" / "population_map.csv"
    mapping = None
    if path.exists():
        table = _read(path)
        mapping = dict(zip(table["label"], table["population_id"]))
    return papers, mapping


def build(root=ROOT, get=get_json, paper_rows=load_paper_rows):
    """Look up every included paper with no fetched list, write the detail file and the log rows. Returns (detail frame, counts).
    RuntimeError, nothing written, if a lookup yields references not already held (a top-up screen is the controller's decision)."""
    root = Path(root)
    included, fetched, held, routes = coverage(root)
    pool = _read(root / "data" / "search" / "records.csv").set_index("key")
    missing = [k for k in included if k not in set(fetched)]
    rows = [look_up(k, pool.loc[k].to_dict() if k in pool.index else {}, held, get) for k in missing if routes[k] == "adjudicated"]
    rows += [dict(NOT_ATTEMPTED, paper=k) for k in missing if routes[k] == "agreed"]
    if any(r["new_references"] for r in rows):
        raise RuntimeError("a lookup yielded references not already held: " + ", ".join(f"{r['paper']} {r['new_references']}" for r in rows if r["new_references"])
                           + ". Nothing was written: the prefilters are not re-run here and a top-up screen is not this step's decision")
    detail = pd.DataFrame(rows, columns=UNREACHED_COLUMNS)
    counts = {"included_papers": len(included), "included_papers_agreed_route": sum(routes[k] == "agreed" for k in included),
              "included_reference_list_fetched": len(fetched),
              "included_reference_list_unreached": len(rows), "included_unreached_empty_list": int((detail["outcome"] == "empty_list").sum()),
              "included_unreached_references_already_held": int((detail["outcome"] == "references_already_held").sum()),
              "included_unreached_not_found": int((detail["outcome"] == "not_found").sum()),
              "included_unreached_not_attempted_agreed_route": int((detail["outcome"] == "not_attempted_agreed_route").sum()),
              "included_new_references_from_unreached": int(detail["new_references"].sum())}
    papers, mapping = paper_rows(root)
    twins = twin_pairs(detail, included, papers, mapping)
    counts["included_twin_report_pairs"] = len(twins)
    twins.to_csv(root / "outputs" / "included_twin_reports.csv", index=False, encoding="utf-8", lineterminator="\n")
    detail.to_csv(root / "outputs" / "backward_unreached.csv", index=False, encoding="utf-8", lineterminator="\n")
    log = {stage: (n, None) for stage, n in counts.items()}
    log.update({f"unreached:{r['paper']}:{r['outcome']}": (r["new_references"], None) for r in rows})
    arm = importlib.import_module("14_backward_arm")
    arm.update_log(root, log, drop_prefix="unreached:")
    return detail, counts


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/14f_backward_coverage.py")
    detail, counts = build()
    for stage, n in counts.items():
        print(f"{n:5d}  {stage}")
    print(detail[["paper", "lookup", "openalex_references", "crossref_references", "new_references", "outcome"]].to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1:])
