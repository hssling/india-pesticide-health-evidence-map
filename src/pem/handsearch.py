"""The hand search of five Indian journals (analysis plan, "Literature"; deviations DEV-1 and DEV-2).

The plan asks for every issue of five journals to be listed and screened. DEV-1 restricts that listing to the items that
match the pesticide block of the registered `main_pubmed` search (the India and outcome blocks are dropped, since they are
the two that could wrongly drop a poorly indexed Indian study); DEV-2 takes the listing from PubMed by ISSN, because three
of the five publisher sites refuse automated access. Nothing here sends a request by itself: `search_journal` takes the
transports as arguments.
"""
import re

import pandas as pd

from pem.fetch import search_pubmed
from pem.search import _first, parse_pubmed

SOURCE_LABEL = "PubMed, by ISSN"  # the `source` column of the log (DEV-2)
HANDSEARCH = "handsearch"  # the source tag on every record this search finds
LOG_COLUMNS = ["journal", "volume", "issue", "source", "date_listed", "n_items"]
_ARTICLE = re.compile(r"<Pubmed(?:Book)?Article>.*?</Pubmed(?:Book)?Article>", re.S)  # as in pem.search.parse_pubmed


def pesticide_block(main_pubmed):
    """The pesticide block of the registered `main_pubmed` string: its leading group, up to the first top-level `) AND (`,
    without that group's outer brackets. It is read from the registered string itself, not rebuilt from the YAML term
    lists, so it cannot drift from what was deposited. Brackets inside a quoted phrase are not counted. Raises ValueError
    if the string has no leading group followed by a top-level AND group."""
    depth, quoted = 0, False
    for i, char in enumerate(main_pubmed):
        if char == '"':
            quoted = not quoted
        elif quoted:
            continue
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0 and main_pubmed.startswith(") AND (", i):
                if not main_pubmed.startswith("("):
                    break
                return main_pubmed[1:i]
            if depth < 0:
                break
    raise ValueError(f"no leading group followed by a top-level ') AND (' in {main_pubmed[:80]!r}")


def journal_query(target, block):
    """One journal's PubMed query: its print and online ISSNs paired with the pesticide block."""
    return f"({target['issn_print']}[is] OR {target['issn_online']}[is]) AND ({block})"


def issue_rows(xml):
    """One row per record in a PubMed efetch reply: pmid, journal, volume, issue. Volume and issue are read from the
    record's `JournalIssue`, in the same XML `pem.search.parse_pubmed` reads; a record with neither (online first, or a
    book chapter) gets empty strings, never a missing row."""
    rows = []
    for art in _ARTICLE.findall(xml):
        record = parse_pubmed(art)[0]
        issue = re.search(r"<JournalIssue[^>]*>(.*?)</JournalIssue>", re.sub(r"<ReferenceList>.*</ReferenceList>", "", art, flags=re.S), re.S)
        body = issue[1] if issue else ""
        rows.append({"pmid": record.pmid, "journal": record.journal, "volume": _first(r"<Volume>(.*?)</Volume>", body),
                     "issue": _first(r"<Issue>(.*?)</Issue>", body)})
    return rows


def log_table(rows, source, date_listed):
    """The hand-search log (`outputs/handsearch_log.csv`): one row per journal, volume and issue, in order of first
    appearance, with the source of the listing, the date it was listed and the number of items listed in that issue. An
    online-first record is an issue of its own, with empty volume and issue."""
    counts = {}
    for row in rows:
        key = (row["journal"], row["volume"], row["issue"])
        counts[key] = counts.get(key, 0) + 1
    return pd.DataFrame([{"journal": j, "volume": v, "issue": i, "source": source, "date_listed": date_listed, "n_items": n}
                         for (j, v, i), n in counts.items()], columns=LOG_COLUMNS)


def search_journal(target, block, get, post=None):
    """Search one journal by its ISSNs and the pesticide block through `pem.fetch.search_pubmed`. Returns (records, rows):
    the records, each tagged with the source `handsearch` alone, and `issue_rows` for them, read from the very efetch
    replies the records were parsed from. Raises RuntimeError if any record has no row, so that the log accounts for every
    record."""
    replies = []

    def capturing_get(url):
        reply = get(url)
        if "efetch.fcgi" in url:
            replies.append(reply)
        return reply

    records = search_pubmed(journal_query(target, block), capturing_get, post=post)
    rows = [row for reply in replies for row in issue_rows(reply)]
    missing = {r.pmid for r in records} - {row["pmid"] for row in rows}
    if missing:
        raise RuntimeError(f"{target['journal']}: no issue row for PMID {', '.join(sorted(missing))}")
    for record in records:
        record.sources = {HANDSEARCH}
    return records, rows
