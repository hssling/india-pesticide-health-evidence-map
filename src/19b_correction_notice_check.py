"""Phase 2, Task 29 (DEV-25): the correction-notice check over every included paper of BOTH rounds.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/19b_correction_notice_check.py

`docs/ANALYSIS_PLAN.md` L211: "a retraction or correction notice is not a study". The retraction check (05, 14c) looks for retractions only. This looks, for every paper that is a study at
this point, for a CORRECTION or ERRATUM notice (`pem.correctionnotice`): the registered round's included papers (`08_population_map.list_labels`) and the arm's included papers read
WITHOUT the correction-notice table (`19_reconcile_backward.included_papers(notices=False)`), so that a paper the table excludes is still looked at and shows as a notice.
  PubMed, for a PMID paper: ONE efetch request for all of them, publication type `Published Erratum`.
  Crossref, for a paper with a DOI and no PMID: works/<doi>, an `update-to` of type correction, erratum or corrigendum, or a title that begins `Correction:` / `Erratum`.
  A paper with neither is `unchecked`.
The raw replies are saved under data_raw/correction_notice/ (git-ignored) and read back if present, so a rerun makes no request; User-Agent `nexus-studies-search/1.0`, no contact details,
no email parameter, a pause between requests (`pem.fetch.http_get`). The committed result is outputs/correction_notice_check.csv (pem.correctionnotice.CHECK_COLUMNS): ids, a yes/no, the
corrected work and the date, no title. If a REGISTERED paper is a notice the run STOPS and writes nothing: the registered figures are frozen at this step and the list goes to the controller.
"""
import datetime
import importlib
import sys
import urllib.error
from pathlib import Path
from urllib.parse import quote

import pandas as pd

from import_guard import assert_pem_is_local
from pem import correctionnotice as cn
from pem.fetch import http_get

ROOT = Path(__file__).resolve().parents[1]
RAW = Path("data_raw") / "correction_notice"


def papers_to_check(root=ROOT) -> list:
    """[(paper, source)]: the registered round's included papers, then the arm's included papers read without the notice table, each sorted by paper."""
    pm = importlib.import_module("08_population_map")
    arm = importlib.import_module("19_reconcile_backward")
    registered = sorted(pm.list_labels(root)["paper"])
    backward = arm.included_papers(root, notices=False)
    return [(p, "registered") for p in registered] + sorted((p, s) for p, s in zip(backward["paper"], backward["source"]))


def _safe(doi) -> str:
    return "".join(c if c.isalnum() or c in "-._" else "_" for c in doi)


def pubmed_reply(root, pmids, today, get=http_get) -> bytes | None:
    folder = Path(root) / RAW
    found = sorted(folder.glob("pubmed_efetch_*.xml")) if folder.is_dir() else []
    if found:
        return found[-1].read_bytes()
    if not pmids:
        return None
    xml = get(cn.PUBMED.format(",".join(pmids)), raw=True)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"pubmed_efetch_{today}.xml").write_bytes(xml)
    return xml


def crossref_reply(root, doi, get=http_get) -> str | None:
    """Crossref's reply text for `doi`, from the saved file when there is one; None where Crossref answers 404 (saved as an empty `.404` marker)."""
    folder = Path(root) / RAW
    body, marker = folder / f"crossref_{_safe(doi)}.json", folder / f"crossref_{_safe(doi)}.404"
    if body.exists():
        return body.read_text(encoding="utf-8")
    if marker.exists():
        return None
    folder.mkdir(parents=True, exist_ok=True)
    try:
        text = get(cn.CROSSREF.format(quote(doi, safe="/")))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            marker.write_bytes(b"")
            return None
        raise
    body.write_text(text, encoding="utf-8", newline="\n")
    return text


def run(root=ROOT, today=None, papers=None, get=http_get) -> pd.DataFrame:
    """The check table (CHECK_COLUMNS). ValueError, nothing written, if a registered paper is a notice or an answer is missing. Writes outputs/correction_notice_check.csv."""
    today = today or datetime.date.today().isoformat()
    papers = papers_to_check(root) if papers is None else papers
    pmids = [p.split(":", 1)[1] for p, _ in papers if cn.id_kind(p) == "pmid"]
    xml = pubmed_reply(root, pmids, today, get)
    table = cn.check_rows(papers, xml, lambda doi: crossref_reply(root, doi, get), today)
    hits = table[(table["notice"] == "yes") & (table["source"] == "registered")]
    if len(hits):
        raise ValueError(f"BLOCKED: {len(hits)} registered paper(s) are correction notices, and the registered figures are frozen at this step: {sorted(hits['paper'])}")
    path = Path(root) / cn.CHECK_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    return table


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/19b_correction_notice_check.py")
    try:
        table = run(ROOT)
    except (ValueError, RuntimeError, urllib.error.URLError) as err:
        sys.exit(f"stopped, nothing was written: {err}")
    by = table.groupby("basis").size().to_dict()
    print(f"{len(table)} papers checked ({by}); notices: {table.loc[table['notice'] == 'yes', 'paper'].tolist()}; unchecked: {table.loc[table['notice'] == 'unchecked', 'paper'].tolist()}")


if __name__ == "__main__":
    main(sys.argv[1:])
