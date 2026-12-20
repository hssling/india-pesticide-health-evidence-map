"""What an empty `india` cell is resolved to, and on what evidence (Task 20, DEV-17). A NEW module: nothing deposited at v0.1.0 is changed.

THE PROBLEM. `docs/EXTRACTION_FORM.md` gives `india` only "yes / no" (it gives `comparison` an explicit `unclear`). 34 papers coded `include` by the readers
have an EMPTY `india` (72 papers have one in all, 38 of them excluded on a coded reason, which the eligibility rule is never run on): the readers declined to
assert what an abstract does not state and the form gave them nowhere to say so. `pem.evidence.screen` refuses a blank `india`, so `src/09_reconcile.py` could
not decide those 34. The search does not settle it: the registered clause is `{india_terms:tiab} OR India[ad] OR "India"[Mesh]`, and `India[ad]` is the
authors' address, so entry to the pool does not show the STUDY was Indian.

THE LAYER. A returned adjudication file is never edited (standing rule 23), so the answer is resolved at READ time, as `pem.rereadmerge` supersedes the re-read
papers: `data/extraction/india_basis.csv` (TABLE_COLUMNS, one row per such paper) is read by `src/09_reconcile.py`, which fills the blank into the dict it hands
to `screen`. A reader's own non-blank answer ALWAYS wins and is never overwritten, a reader's `no` included: resolution applies only to an EMPTY cell.

THE BASIS, in this vocabulary and no other (BASES):
  paper_text        an `india_terms` string occurs, as a WORD, in the paper's own title or abstract                       -> india `yes`
  nlm_mesh          PubMed carries the `India` MeSH descriptor (D007194)                                                      -> india `yes`
  fulltext          a deterministic string test of a stored full text for the same terms found one                           -> india `yes`
  affiliation_only  nothing beyond the authors' address                                                                      -> india `unresolved`
`unresolved` is what the evidence settles, and it is what the table says. The registered policy is that such a paper stays INCLUDED (the readers coded it
include and the registered search put it in the pool), so `india_for_rule` shows the rule `yes` for it; the basis travels to the records file (`india_basis`)
so that the primary measure can be computed with and without these papers. WHY IT IS FLAGGED AND NOT KEPT SILENTLY: the primary measure counts tier-3
molecules with ZERO included Indian studies, so a paper wrongly included LOWERS that count, which is the direction that favours the study's own hypothesis.

WORD BOUNDARIES. India terms are matched as whole words (`matched_terms`), never as substrings: `Goa` is inside "goal", `India` and `Indian` inside "Indiana",
`Assam` inside "Assamese", `Bihar` inside "biharmonic", `Delhi` inside "delhiver". A first measurement that matched substrings found 7 papers with India in their
own text and 27 without; the true split is 6 and 28.

The table holds keys, bases, flags and the matched term or descriptor NAME: never a title, an abstract or a sentence of a paper.
"""
import datetime
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]
TABLE_PATH = Path("data") / "extraction" / "india_basis.csv"
TERMS_PATH = Path("data") / "search" / "evidence_map.yaml"
TABLE_COLUMNS = ["paper", "basis", "india", "evidence", "checked_on"]
BASES = ("paper_text", "nlm_mesh", "fulltext", "affiliation_only")
EVIDENCE_BASES = ("paper_text", "nlm_mesh", "fulltext")
AUTHOR = "author"                      # DEV-29: the author's own answer to a hold (the India term the author's own note names); the registered and arm readers never write it, and BASES stays theirs
TABLE_BASES = BASES + (AUTHOR,)
UNRESOLVED = "unresolved"
READER = "reader"                      # the `india_basis` of a paper whose own India answer stands
MESH_DESCRIPTOR, MESH_UI = "India", "D007194"
SEPARATOR = ";"


def load_terms(root=ROOT):
    """The registered `india_terms` of data/search/evidence_map.yaml, in file order."""
    return list(yaml.safe_load(Path(root, TERMS_PATH).read_text(encoding="utf-8"))["india_terms"])


def _pattern(terms):
    ordered = sorted((str(t) for t in terms), key=len, reverse=True)
    return re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(t).replace(r"\ ", r"\s+") for t in ordered) + r")(?![A-Za-z])", re.IGNORECASE)


def matched_terms(text, terms) -> list:
    """The India terms (spelt as in `terms`) that occur in `text` as WHOLE WORDS, case aside, sorted. A term is not a match inside a longer word."""
    canonical = {" ".join(str(t).lower().split()): str(t) for t in terms}
    found = {canonical[" ".join(m.group(1).lower().split())] for m in _pattern(terms).finditer(text or "")}
    return sorted(found)


def pubmed_records(xml: bytes) -> dict:
    """{pmid: {"title", "abstract", "mesh": [descriptor names], "mesh_india": bool}} from a PubMed efetch XML. `mesh_india` is the `India` descriptor
    (name and UI D007194). The text stays in memory: only derived values are ever written."""
    out = {}
    for article in ET.fromstring(xml).findall("PubmedArticle"):
        pmid = (article.findtext("MedlineCitation/PMID") or "").strip()
        title = "".join(article.find(".//ArticleTitle").itertext()) if article.find(".//ArticleTitle") is not None else ""
        abstract = " ".join("".join(a.itertext()) for a in article.findall(".//Abstract/AbstractText"))
        descriptors = article.findall(".//MeshHeadingList/MeshHeading/DescriptorName")
        out[pmid] = {"title": title, "abstract": abstract, "mesh": [d.text or "" for d in descriptors],
                     "mesh_india": any(d.get("UI") == MESH_UI and (d.text or "") == MESH_DESCRIPTOR for d in descriptors)}
    return out


def derive(record, terms, fulltext=None):
    """(basis, india, evidence) for one paper. `record` is a `pubmed_records` value; `fulltext` is the stored full text, or None where none is held.
    Order: the paper's own title or abstract, then the MeSH descriptor, then the full text; none of them is `affiliation_only`."""
    hits = matched_terms(f"{record['title']}\n{record['abstract']}", terms)
    if hits:
        return "paper_text", "yes", SEPARATOR.join(hits)
    if record["mesh_india"]:
        return "nlm_mesh", "yes", MESH_DESCRIPTOR
    if fulltext is not None:
        hits = matched_terms(fulltext, terms)
        if hits:
            return "fulltext", "yes", SEPARATOR.join(hits)
    return "affiliation_only", UNRESOLVED, ""


def table_problems(table, terms=None) -> list:
    """Every problem with a loaded table, as text: a basis outside BASES, an `india` that does not follow from the basis (`yes` for the three evidence bases,
    `unresolved` for affiliation_only), evidence that is not what the basis says (the matched India terms, as in `terms`, for paper_text and fulltext; the
    descriptor `India` for nlm_mesh; nothing for affiliation_only), a repeated or blank paper key, a `checked_on` that is not an ISO date."""
    problems = []
    if list(table.columns) != TABLE_COLUMNS:
        return [f"the columns are {list(table.columns)}, not {TABLE_COLUMNS}"]
    known = {str(t) for t in terms} if terms is not None else None
    for paper in sorted(table.loc[table["paper"].duplicated(), "paper"].unique()):
        problems.append(f"{paper}: more than one row")
    for row in table.to_dict("records"):
        paper, basis, india, evidence = row["paper"], row["basis"], row["india"], row["evidence"]
        if not paper.strip():
            problems.append("a row has no paper key")
        if basis not in TABLE_BASES:
            problems.append(f"{paper}: basis {basis!r} is not one of {TABLE_BASES}")
            continue
        expected = "yes" if basis in EVIDENCE_BASES + (AUTHOR,) else UNRESOLVED
        if india != expected:
            problems.append(f"{paper}: basis {basis} gives india {expected!r}, the table says {india!r}")
        if basis == "nlm_mesh" and evidence != MESH_DESCRIPTOR:
            problems.append(f"{paper}: nlm_mesh evidence must be the descriptor {MESH_DESCRIPTOR!r}, not {evidence!r}")
        elif basis == "affiliation_only" and evidence != "":
            problems.append(f"{paper}: affiliation_only has no evidence, the table says {evidence!r}")
        elif basis in ("paper_text", "fulltext", AUTHOR):
            parts = evidence.split(SEPARATOR)
            if not evidence or (known is not None and not set(parts) <= known):
                problems.append(f"{paper}: {basis} evidence {evidence!r} is not India terms of the registered list")
        try:
            datetime.date.fromisoformat(row["checked_on"])
        except ValueError:
            problems.append(f"{paper}: checked_on {row['checked_on']!r} is not an ISO date")
    return problems


def read_table(path, terms=None) -> pd.DataFrame:
    """The committed india_basis table, strictly: ValueError naming every problem of `table_problems`."""
    table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    problems = table_problems(table, terms)
    if problems:
        raise ValueError(f"{Path(path).name}: " + "; ".join(problems))
    return table


def as_lookup(table) -> dict:
    """{paper: table row as a dict}, for `resolve_row`. None stays None (no table: nothing is resolved)."""
    return None if table is None else {r["paper"]: r for r in table.to_dict("records")}


def india_for_rule(table_india) -> str:
    """What the eligibility rule is shown for a table row. `yes`/`no` as the table says; `unresolved` (affiliation_only) is shown `yes`: the paper stays
    included, flagged by its basis, and the primary measure can be computed without it. Anything else is refused."""
    if table_india in ("yes", "no"):
        return table_india
    if table_india == UNRESOLVED:
        return "yes"
    raise ValueError(f"india {table_india!r} is not yes, no or {UNRESOLVED}")


def is_empty(value) -> bool:
    """True only for an EMPTY cell (None, NaN, or whitespace). The words `none`, `unclear` and `nan` are answers the rule reads as blank and refuses; they are
    not resolved here, because they are not an absent answer."""
    return value is None or bool(pd.isna(value)) or str(value).strip() == ""


def resolve_row(row, lookup):
    """(row with `india` filled where it was EMPTY and the table has the paper, the `india_basis` of the result). A non-empty `india` is returned untouched with
    basis `reader`; an empty one with no table row comes back empty with basis '' (the rule then refuses it, as before). The input dict is not changed."""
    if not is_empty(row.get("india")):
        return dict(row), READER
    entry = (lookup or {}).get(row.get("paper"))
    if entry is None:
        return dict(row), ""
    return {**row, "india": india_for_rule(entry["india"])}, entry["basis"]


def coverage_problems(paper_rows, lookup) -> list:
    """Problems between the table and the paper rows: a paper coded `include` with an EMPTY `india` that the table does not cover (it would be refused by the
    rule), and a table row for a paper whose `india` is NOT empty (a stale row: the reader's answer wins, so the row would be dead) or that is not a paper of
    the study at all. `paper_rows` is a frame or list of dicts with `paper`, `india`, `eligibility`."""
    rows = paper_rows.to_dict("records") if hasattr(paper_rows, "to_dict") else list(paper_rows)
    lookup = lookup or {}
    problems, seen = [], set()
    for row in rows:
        seen.add(row["paper"])
        empty = is_empty(row["india"])
        if empty and str(row["eligibility"]).strip().lower() == "include" and row["paper"] not in lookup:
            problems.append(f"{row['paper']}: coded include with an empty india and no row in india_basis.csv")
        if not empty and row["paper"] in lookup:
            problems.append(f"{row['paper']}: india_basis.csv has a row but the reader answered india {row['india']!r}, which stands")
    for paper in sorted(set(lookup) - seen):
        problems.append(f"{paper}: india_basis.csv has a row for a paper that is not in the study")
    return problems
