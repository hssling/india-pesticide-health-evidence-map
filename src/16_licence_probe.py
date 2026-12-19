"""Phase 2, Task 20, Part B: why seven arm records have no full text, asked of the services directly (not inferred from a log).

Run: PYTHONPATH=src python src/16_licence_probe.py   (NOT with -I: isolated mode ignores PYTHONPATH)   Network: Europe PMC and NCBI, one request each per record.

The seven arm records `data/fulltext/status_backward.csv` had marked `epmc_unavailable` (an outage label) were probed on 19 December 2026 after Europe PMC's
`fullTextXML` endpoint recovered, with two healthy controls (PMC2927996, PMC6618179) asked in the same run. For each PMCID, three questions:
  1. Europe PMC search (`PMCID:<id>`, lite): is there a record at all, and is it open access (`isOpenAccess`) and in Europe PMC (`inEPMC`)?
  2. Europe PMC `fullTextXML`: HTTP status, size, and WHAT THE BODY IS (`jats` | `html` | `json` | `other`), because an outage and a licence refusal
     both answer HTTP 500 and only the body tells them apart (the outage served a ~19.6 kB HTML page, a licence refusal a ~150-byte JSON error, and a
     healthy PMCID on the same endpoint serves JATS throughout).
  3. NCBI PMC efetch: HTTP status, size, body kind, and whether the body is the service's `publisher_restricted` message.
A record is `licence_restricted` when neither service returns JATS and the evidence names no outage: Europe PMC says `isOpenAccess` N (or holds no
record) and, where it answers, the body is not the outage page. A control is `retrievable`. Anything else is `inconclusive` and the run says so.
WRITES outputs/backward_licence_probe.csv: keys, flags, sizes and codes only (no third-party text; the NCBI message is stored as a code).
The classification (`body_kind`, `verdict`) is pure and is what tests/test_licence_probe.py tests; the requests are the thin layer around it.
"""
import datetime
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local

ROOT = Path(__file__).resolve().parents[1]
AGENT = {"User-Agent": "nexus-studies-search/1.0"}          # no contact details go to outside services
EPMC_SEARCH = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&resultType=lite&query=PMCID:{}"
EPMC_XML = "https://www.ebi.ac.uk/europepmc/webservices/rest/{}/fullTextXML"
NCBI_XML = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={}"
CONTROLS = ("PMC2927996", "PMC6618179")
OUT = "outputs/backward_licence_probe.csv"
COLUMNS = ["key", "pmcid", "role", "epmc_hits", "epmc_is_open_access", "epmc_in_epmc", "epmc_xml_http", "epmc_xml_bytes", "epmc_xml_kind",
           "ncbi_http", "ncbi_bytes", "ncbi_kind", "verdict", "probed_on"]
RESTRICTED_MARK = b"does not allow downloading"          # the NCBI refusal's wording; only its presence is kept, as the code `publisher_restricted`


def body_kind(body: bytes, restricted_mark=RESTRICTED_MARK) -> str:
    """What a reply body IS: `jats` (an XML `article` with a `<body`), `publisher_restricted` (the NCBI refusal), `html`, `json`, `empty` or `other`.
    Decided from the bytes, never from the HTTP status: a 500 is an outage or a licence refusal and only the body says which."""
    head = body.lstrip()[:400].lower()
    if restricted_mark in body:
        return "publisher_restricted"
    if head.startswith(b"<!doctype html") or head.startswith(b"<html"):
        return "html"
    if head.startswith(b"{") or head.startswith(b"["):
        return "json"
    if not body.strip():
        return "empty"
    if b"<article" in body and b"<body" in body:
        return "jats"
    return "other"


def verdict(role, epmc_hits, is_open_access, xml_kind, ncbi_kind) -> str:
    """`retrievable` if either service returned JATS; `licence_restricted` if neither did and nothing in the evidence is an outage (the Europe PMC
    record is absent or not open access, and no body is the outage page); else `inconclusive`. A control that is not retrievable is `inconclusive`:
    the probe itself is then not trusted."""
    if "jats" in (xml_kind, ncbi_kind):
        return "retrievable"
    if role == "control":
        return "inconclusive"
    not_open = (epmc_hits == 0) or (is_open_access == "N")
    outage = xml_kind == "html"
    return "licence_restricted" if (not_open and not outage) else "inconclusive"


def _get(url, opener=urllib.request.urlopen):
    """(http status, body bytes), one request, no retry: a retry would hide exactly what is being asked."""
    try:
        with opener(urllib.request.Request(url, headers=AGENT), timeout=120) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def probe_one(key, pmcid, role, get=_get, today=None):
    """One output row (COLUMNS) for one PMCID."""
    status, body = get(EPMC_SEARCH.format(pmcid))
    found = json.loads(body).get("resultList", {}).get("result", []) if status == 200 else []
    hits = len(found)
    open_access, in_epmc = (found[0].get("isOpenAccess", ""), found[0].get("inEPMC", "")) if found else ("", "")
    x_status, x_body = get(EPMC_XML.format(pmcid))
    n_status, n_body = get(NCBI_XML.format(pmcid[3:]))
    xml_kind, ncbi_kind = body_kind(x_body), body_kind(n_body)
    return {"key": key, "pmcid": pmcid, "role": role, "epmc_hits": hits, "epmc_is_open_access": open_access, "epmc_in_epmc": in_epmc,
            "epmc_xml_http": x_status, "epmc_xml_bytes": len(x_body), "epmc_xml_kind": xml_kind, "ncbi_http": n_status, "ncbi_bytes": len(n_body),
            "ncbi_kind": ncbi_kind, "verdict": verdict(role, hits, open_access, xml_kind, ncbi_kind),
            "probed_on": today or datetime.date.today().isoformat()}


def targets(root=ROOT):
    """[(key, pmcid, role)]: the arm records written with a source `epmc_unavailable` or `licence_restricted`, then the controls."""
    root = Path(root)
    status = pd.read_csv(root / "data" / "fulltext" / "status_backward.csv", dtype=str, keep_default_na=False)
    records = pd.read_csv(root / "data" / "search" / "records_backward.csv", dtype=str, keep_default_na=False).set_index("key")
    keys = sorted(status.loc[status["source"].isin(["epmc_unavailable", "licence_restricted"]), "key"])
    return [(k, records.at[k, "pmcid"], "arm_record") for k in keys] + [("", c, "control") for c in CONTROLS]


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/16_licence_probe.py")
    rows = [probe_one(*t) for t in targets()]
    table = pd.DataFrame(rows, columns=COLUMNS)
    (ROOT / OUT).parent.mkdir(exist_ok=True)
    table.to_csv(ROOT / OUT, index=False, encoding="utf-8", lineterminator="\n")
    print(table.to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1:])
