"""Phase 2, Task 20, Part A: the basis of the 34 empty `india` answers, into data/extraction/india_basis.csv, and what the rule then does with them.

Run: PYTHONPATH=src python src/17_india_basis.py   (NOT with -I: isolated mode ignores PYTHONPATH)   Network only if the PubMed file below is absent.

READS   data_raw/extraction/adjudication/returned/*_rows.csv, data_raw/extraction/reread/adjudication/reread_adj_rows.csv, data/extraction/agreed.csv
                                        the paper rows of BOTH routes (`pem.rereadmerge`; the returned files are never edited, rule 23)
        outputs/included_set.csv        the included set (Task 19); CHECKED against the raw files above, not recomputed from them
        data_raw/india_basis/pubmed_efetch_<date>.xml   PubMed efetch of the papers (fetched once, one request, `nexus-studies-search/1.0`)
        data_raw/fulltext/text/<key>.txt                the stored full text, for a paper whose fulltext_status is `full`
        data/search/evidence_map.yaml   the registered `india_terms`
WRITES  data/extraction/india_basis.csv         one row per paper coded `include` whose `india` is EMPTY (34): paper, basis, india, evidence, checked_on
        outputs/india_basis_resolution.csv      what `09_reconcile.paper_decisions` does with each of them WITH the table (the committed pin that a clean
                                                checkout compares the table, the DEVIATIONS text and the code against)
The 38 other papers with an empty `india` are excluded on a coded reason and the rule is never run on them (`09_reconcile.EXCLUSION_CODES`), so they are not
blocked and get no row. Matching is by WORD (`pem.indiabasis.matched_terms`), never by substring.
"""
import datetime
import importlib
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem import fulltext, indiabasis, rereadmerge
from pem.fetch import EUTILS, http_get

ROOT = Path(__file__).resolve().parents[1]
RETURNED = Path("data_raw") / "extraction" / "adjudication" / "returned"
REREAD = Path("data_raw") / "extraction" / "reread" / "adjudication" / "reread_adj_rows.csv"
AGREED = Path("data") / "extraction" / "agreed.csv"
INCLUDED = Path("outputs") / "included_set.csv"
PUBMED_DIR = Path("data_raw") / "india_basis"
TEXT_DIR = Path("data_raw") / "fulltext" / "text"
RESOLUTION = Path("outputs") / "india_basis_resolution.csv"
RESOLUTION_COLUMNS = ["paper", "route", "fulltext_status", "basis", "table_india", "rule_india", "status", "reason", "decided_by"]


def merged_rows(root=ROOT):
    """(every row of the study, both routes, as `rereadmerge.EXTRACT_COLUMNS`; the set of adjudicated papers; paper -> route)."""
    root = Path(root)
    adjudicated, _ = rereadmerge.merge_reread(root / RETURNED, [(n, r) for n, r, _ in rereadmerge.present_rereads(root)])
    agreed = rereadmerge.settle_agreed(adjudicated, rereadmerge.read_agreed(root / AGREED), rereadmerge.load_india_basis(root))   # a routed, adjudicated paper is once
    rows = pd.concat([adjudicated, agreed], ignore_index=True)
    route = {p: ("adjudicated" if p in set(adjudicated["paper"]) else "agreed") for p in rows["paper"].unique()}
    return rows[rereadmerge.EXTRACT_COLUMNS].astype(str), set(adjudicated["paper"]), route


def check_included_set(rows, root=ROOT):
    """ValueError unless outputs/included_set.csv says, paper by paper, what the raw paper rows of both routes say (eligibility included)."""
    committed = pd.read_csv(Path(root) / INCLUDED, dtype=str, keep_default_na=False)
    papers = rows[rows["row_type"] == "paper"]
    raw = dict(zip(papers["paper"], papers["eligibility"].str.strip()))
    if dict(zip(committed["paper"], committed["eligibility"])) != raw:
        raise ValueError("outputs/included_set.csv does not agree with the raw paper rows of the two routes")


def blocked_papers(rows) -> pd.DataFrame:
    """The paper rows coded `include` whose `india` is EMPTY, sorted by paper."""
    papers = rows[rows["row_type"] == "paper"]
    mask = papers["india"].map(indiabasis.is_empty) & (papers["eligibility"].str.strip().str.lower() == "include")
    return papers[mask].sort_values("paper").reset_index(drop=True)


def pubmed_file(root=ROOT, papers=()):
    """The PubMed efetch XML for the PMIDs of `papers`, from data_raw/india_basis/ (fetched, once, if absent)."""
    folder = Path(root) / PUBMED_DIR
    found = sorted(folder.glob("pubmed_efetch_*.xml")) if folder.is_dir() else []
    if found:
        return found[-1].read_bytes()
    if not all(p.startswith("pmid:") for p in papers):
        raise ValueError("a paper has no PMID, so PubMed cannot be asked for it")
    xml = http_get(EUTILS + "efetch.fcgi?db=pubmed&retmode=xml&id=" + ",".join(p[5:] for p in papers), raw=True)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"pubmed_efetch_{datetime.date.today().isoformat()}.xml").write_bytes(xml)
    return xml


def build_table(blocked, records, terms, text_of, checked_on) -> pd.DataFrame:
    """The india_basis table (TABLE_COLUMNS) for the blocked papers: `records` is pmid -> `pubmed_records` value, `text_of(paper)` the stored full text of a
    paper whose fulltext_status is `full` (else None)."""
    out = []
    for row in blocked.to_dict("records"):
        record = records.get(row["paper"][5:])
        if record is None:
            raise ValueError(f"{row['paper']}: PubMed returned no record")
        text = text_of(row["paper"]) if row["fulltext_status"].strip() == "full" else None
        basis, india, evidence = indiabasis.derive(record, terms, text)
        out.append({"paper": row["paper"], "basis": basis, "india": india, "evidence": evidence, "checked_on": checked_on})
    return pd.DataFrame(out, columns=indiabasis.TABLE_COLUMNS)


def resolution(rows, adjudicated, route, table) -> pd.DataFrame:
    """What `09_reconcile.paper_decisions` does, WITH the table, with each blocked paper (RESOLUTION_COLUMNS). ValueError if the rule still cannot decide one."""
    rec = importlib.import_module("09_reconcile")
    lookup = indiabasis.as_lookup(table)
    problems = []
    decisions = rec.paper_decisions(rows, adjudicated, problems, lookup).set_index("paper")
    still = [p for p in problems if "india must be yes or no" in p]
    if still:
        raise ValueError("the rule still cannot run on: " + "; ".join(still))
    papers = rows[rows["row_type"] == "paper"].set_index("paper")
    out = []
    for entry in table.to_dict("records"):
        paper = entry["paper"]
        out.append({"paper": paper, "route": route[paper], "fulltext_status": papers.at[paper, "fulltext_status"].strip(), "basis": entry["basis"],
                    "table_india": entry["india"], "rule_india": indiabasis.india_for_rule(entry["india"]), "status": decisions.at[paper, "status"],
                    "reason": decisions.at[paper, "reason"], "decided_by": decisions.at[paper, "decided_by"]})
    return pd.DataFrame(out, columns=RESOLUTION_COLUMNS)


def build(root=ROOT, checked_on=None):
    """Write the table and the resolution file; return (table, resolution). ValueError, nothing written, on any problem."""
    root = Path(root)
    rows, adjudicated, route = merged_rows(root)
    check_included_set(rows, root)
    blocked = blocked_papers(rows)
    records = indiabasis.pubmed_records(pubmed_file(root, list(blocked["paper"])))
    terms = indiabasis.load_terms(root)

    def text_of(paper):
        path = root / TEXT_DIR / f"{fulltext._file_name(paper)}.txt"
        return path.read_text(encoding="utf-8") if path.exists() else None

    table = build_table(blocked, records, terms, text_of, checked_on or datetime.date.today().isoformat())
    problems = indiabasis.table_problems(table, terms) + indiabasis.coverage_problems(rows[rows["row_type"] == "paper"], indiabasis.as_lookup(table))
    if problems:
        raise ValueError("; ".join(problems))
    resolved = resolution(rows, adjudicated, route, table)
    table.to_csv(root / indiabasis.TABLE_PATH, index=False, encoding="utf-8", lineterminator="\n")
    resolved.to_csv(root / RESOLUTION, index=False, encoding="utf-8", lineterminator="\n")
    return table, resolved


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/17_india_basis.py")
    table, resolved = build()
    print(table["basis"].value_counts().to_string())
    print(resolved.groupby(["status", "decided_by"]).size().to_string())


if __name__ == "__main__":
    main(sys.argv[1:])
