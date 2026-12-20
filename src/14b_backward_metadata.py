"""Phase 2, Task 15, step 5: fill the backward arm's missing journal, language, PMC id and publication types.

Run: PYTHONPATH=src python src/14b_backward_metadata.py   (live: PubMed and Crossref; NOT with -I, see import_guard).
Reads and rewrites data/search/records_backward.csv (built by 14_backward_arm.py) and adds its counts to outputs/backward_log.csv.

What is fetched, and from where
  PubMed, by PMID (efetch, the parser `pem.search.parse_pubmed` that built the registered pool): journal (ISO abbreviation),
    language (PubMed's three-letter codes, `;`-joined), PMC id and publication types.
  Crossref, by DOI, ONLY for a field PubMed left empty (or for a record with no PMID): journal (`container-title`), language
    (`language`, mapped to PubMed's three-letter code; a code that cannot be mapped is left empty) and the Crossref `type`.
A record with neither a PMID nor a DOI is never asked about. A field that no service returns stays EMPTY: nothing is inferred
from a title, a year or a neighbouring record. A 404 from Crossref (it does not hold the DOI), a failure after the fetcher's
retries, and a reply about a different DOI are all "no answer" and leave the record as it was; they are counted, and running
the script again asks only for what is still empty.
`pub_types` of the arm already holds the OpenAlex type (`article`, `review`, `book-chapter`, ...) that the screening read; it is
KEPT, and the fetched types are appended after it (PubMed's as PubMed writes them, `Journal Article`; Crossref's with a
`crossref:` prefix, `crossref:journal-article`) so the vocabularies can be told apart. Crossref's type is added only when PubMed
gave none. The HTTP user agent is the one `pem.fetch` carries, with no contact details.
`--topup` (Task 27, DEV-23) does the same for the top-up's kept records (data/search/records_backward_topup_kept.csv, pem.arms) and adds its counts to
outputs/backward_topup_log.csv; the 178-record arm's table and log are not touched.
"""
import importlib
import json
import sys
import urllib.error
from pathlib import Path
from urllib.parse import quote

import pandas as pd

from import_guard import assert_pem_is_local
from pem.arms import names
from pem.fetch import EUTILS, http_get
from pem.retraction import CROSSREF
from pem.search import parse_pubmed

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "data" / "search" / "records_backward.csv"
BATCH = 200
# Crossref's ISO 639-1 codes to the three-letter (MARC) codes PubMed writes; `is_non_english` reads `eng`, so a bare `en`
# would be counted as non-English. A code not in this table is not guessed.
LANGUAGE = {"en": "eng", "de": "ger", "fr": "fre", "es": "spa", "pt": "por", "it": "ita", "ru": "rus", "ja": "jpn", "zh": "chi"}


def _fetched_type(token):
    """True for a publication type that was fetched (PubMed's start with a capital, Crossref's with `crossref:`), not the
    OpenAlex type the screening read."""
    return token.startswith("crossref:") or token[:1].isupper()


def _add_types(current, new):
    tokens = [t for t in str(current).split(";") if t]
    return ";".join(dict.fromkeys(tokens + [t for t in new if t]))


def _pubmed_phase(table, get, stats):
    todo = table[(table["pmid"] != "") & ((table["journal"] == "") | (table["language"] == ""))]
    ids = list(dict.fromkeys(todo["pmid"]))
    for start in range(0, len(ids), BATCH):
        batch = ids[start:start + BATCH]
        try:
            found = {r.pmid: r for r in parse_pubmed(get(f"{EUTILS}efetch.fcgi?db=pubmed&retmode=xml&id={','.join(batch)}"))
                     if r.pmid in batch}
        except Exception:  # noqa: BLE001 - a failure to look leaves the fields empty; the next run asks again
            stats["pubmed_failed"] += len(batch)
            continue
        for index in todo.index[todo["pmid"].isin(batch)]:
            record = found.get(table.at[index, "pmid"])
            if record is None:
                continue
            stats["pubmed_answered"] += 1
            for column, value in (("journal", record.journal), ("language", record.language), ("pmcid", record.pmcid)):
                if table.at[index, column] == "" and value:
                    table.at[index, column] = value
            table.at[index, "pub_types"] = _add_types(table.at[index, "pub_types"], record.pub_types)


def _crossref_phase(table, get, stats):
    todo = table[(table["doi"] != "") & ((table["journal"] == "") | (table["language"] == ""))]
    for index in todo.index:
        doi = table.at[index, "doi"]
        try:
            message = json.loads(get(CROSSREF.format(quote(doi, safe="/"))))["message"]
            if not isinstance(message, dict) or str(message.get("DOI") or "").strip().lower() != doi.strip().lower():
                stats["crossref_failed"] += 1  # empty, or about another record: not an answer
                continue
        except urllib.error.HTTPError as error:
            stats["crossref_not_held" if error.code == 404 else "crossref_failed"] += 1
            continue
        except Exception:  # noqa: BLE001
            stats["crossref_failed"] += 1
            continue
        stats["crossref_answered"] += 1
        titles = message.get("container-title") or []
        journal = str(titles[0]).strip() if titles else ""
        language = LANGUAGE.get(str(message.get("language") or "").strip().lower(), "")
        for column, value in (("journal", journal), ("language", language)):
            if table.at[index, column] == "" and value:
                table.at[index, column] = value
        kind = str(message.get("type") or "").strip().lower()
        if kind and not any(_fetched_type(t) for t in table.at[index, "pub_types"].split(";") if t):
            table.at[index, "pub_types"] = _add_types(table.at[index, "pub_types"], [f"crossref:{kind}"])


def fill(table, get):
    """(filled copy of `table`, stats of this run). `get(url)` returns the reply text, or raises."""
    table = table.copy()
    stats = dict.fromkeys(("pubmed_answered", "pubmed_failed", "crossref_answered", "crossref_not_held", "crossref_failed"), 0)
    _pubmed_phase(table, get, stats)
    _crossref_phase(table, get, stats)
    return table, stats


def fill_counts(table):
    """How many records end with each field filled (`pub_types` counts the records holding a FETCHED type)."""
    return {"journal": int((table["journal"] != "").sum()), "language": int((table["language"] != "").sum()),
            "pmcid": int((table["pmcid"] != "").sum()),
            "pub_types": int(table["pub_types"].map(lambda s: any(_fetched_type(t) for t in s.split(";") if t)).sum())}


def main(argv):
    assert_pem_is_local()
    if argv not in ([], ["--topup"]):
        sys.exit("usage: python src/14b_backward_metadata.py [--topup]   (it reads data/search/records_backward.csv, or with --topup the "
                 "top-up's kept records)")
    topup = bool(argv)
    arm_module = importlib.import_module("14_backward_arm")
    path = ROOT / names("topup").records if topup else PATH
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    filled, stats = fill(table, http_get)
    filled.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    counts = fill_counts(filled)
    rows = {**{f"metadata_{k}_filled": v for k, v in counts.items()}, "metadata_pubmed_failed": stats["pubmed_failed"],
            "metadata_crossref_not_held": stats["crossref_not_held"], "metadata_crossref_failed": stats["crossref_failed"]}
    if topup:
        arm_module.update_topup_log(ROOT, rows)
    else:
        arm_module.update_log(ROOT, {k: (v, None) for k, v in rows.items()})
    print(f"this run: {stats}")
    print(f"records with the field filled, of {len(filled)}: {counts}")


if __name__ == "__main__":
    main(sys.argv[1:])
