"""The risk-of-bias redo (Task 33, DEV-30): a fresh reading of the three key items of every tiered full-text paper, by two readers and one adjudicator.

A NEW module: nothing deposited at v0.1.0 is changed. The author check found the `rob_tier` field wrong on 4 of 60 records (6.7%, above the plan's 5%), and the plan says the field is then
"redone across all records, and the redo is logged". This module is the machinery of that redo; `src/21_rob_redo.py` runs it. The reading code (`src/09_reconcile.py`, `19_reconcile_backward.py`,
`20_combine.py`) lays the redo's final ratings over each paper's three `rob_*` cells at READ time (`apply`), the way corrections are laid over association rows, so the extraction files stay what the
readers wrote and `pem.evidence.ohat_tier` (deposited) is the only tier rule.

FILES (all values, no source text; the packs and the readers' sentences stay in the untracked `data_raw/rob_redo/`):
  data/extraction/rob_redo_scope.csv   record_id, paper, source, fulltext_status, tier_before: the records the redo covers (a tier 1, 2 or 3 record of a full-text main-layer paper), as they stood
                                       when the packs were built. Frozen: `tier_before` is read from here, never from the tables the redo itself changes.
  data/extraction/rob_redo_items.csv   paper, item, readerA, readerB, adjudicated, final: one row per paper and key item. `adjudicated` is empty where the two readers agree, and then `final` is their
                                       rating; where they differ `final` is the adjudicator's.
  data/extraction/rob_redo_tiers.csv   record_id, tier_before, tier_after: the tier of each scope record from the final ratings (`pem.evidence.ohat_tier`).

WHAT COMES BACK from a reader is `paper,item,rating,evidence`, read as strictly as `pem.review`'s and `10_verify.py`'s collectors: the exact header, whole rows, an item and a rating from the lists,
a non-empty evidence sentence of at most MAX_WORDS words that does not repeat a run of QUOTE_WORDS words of the paper, and exactly the (paper, item) pairs that were asked for. A malformed or
missing cell is an error, never defaulted.
"""
import csv
import hashlib
import math
import re
from pathlib import Path

import pandas as pd

from pem.evidence import ohat_tier

ITEMS = ("confounding", "exposure", "outcome")
RATINGS = ("definitely_low", "probably_low", "probably_high", "definitely_high")
LOW = ("definitely_low", "probably_low")
READER_COLUMNS = ["paper", "item", "rating", "evidence"]
SCOPE_COLUMNS = ["record_id", "paper", "source", "fulltext_status", "tier_before"]
ITEMS_COLUMNS = ["paper", "item", "readerA", "readerB", "adjudicated", "final"]
TIERS_COLUMNS = ["record_id", "tier_before", "tier_after"]
COMPARE_COLUMNS = ["paper", "item", "readerA", "readerB", "agree"]
TIERS = ("1", "2", "3")
SOURCES = ("registered", "backward")
MAX_WORDS = 60
QUOTE_WORDS = 15
OUT = Path("data") / "extraction"
SCOPE_PATH, ITEMS_PATH, TIERS_PATH = OUT / "rob_redo_scope.csv", OUT / "rob_redo_items.csv", OUT / "rob_redo_tiers.csv"
RAW = Path("data_raw") / "rob_redo"
PROMPT_PATH = Path("docs") / "prompts" / "rob_redo.md"
ADJUDICATION_PREFACE = (
    "Two independent readers rated the items below from this paper and they differ. Read the paper yourself and rate EACH LISTED ITEM once, by the rule above, with one sentence of evidence of your "
    "own. Write one row for each listed item and for no other item. The readers' sentences are their reasons and may be wrong; the paper's text decides. There is no third answer: choose one of the "
    "four ratings.")


def _n(value) -> str:
    return " ".join(str(value).split())


# ---- the final ratings, laid over the extraction at read time ------------------------------------------------------------

def read_items(root) -> pd.DataFrame | None:
    """data/extraction/rob_redo_items.csv, strictly, or None when the redo has not been applied. ValueError naming every problem: the columns; an item or a rating outside the lists; a paper without
    exactly its three items; `adjudicated` filled where the readers agree (or empty where they differ); a `final` that is not the adjudicated rating (differ) or the shared rating (agree)."""
    path = Path(root) / ITEMS_PATH
    if not path.exists():
        return None
    table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    if list(table.columns) != ITEMS_COLUMNS:
        raise ValueError(f"{path.name}: the columns are {list(table.columns)}, not {ITEMS_COLUMNS}")
    problems = []
    for r in table.to_dict("records"):
        tag = f"{r['paper']} / {r['item']}"
        if r["item"] not in ITEMS:
            problems.append(f"{tag}: item must be one of {ITEMS}")
        for c in ("readerA", "readerB", "final"):
            if r[c] not in RATINGS:
                problems.append(f"{tag}: {c} {r[c]!r} is not one of {RATINGS}")
        if r["readerA"] == r["readerB"]:
            if r["adjudicated"] != "" or r["final"] != r["readerA"]:
                problems.append(f"{tag}: the readers agree, so `adjudicated` is empty and `final` is their rating")
        elif r["adjudicated"] not in RATINGS or r["final"] != r["adjudicated"]:
            problems.append(f"{tag}: the readers differ, so `adjudicated` is a rating and `final` is it")
    for paper, part in table.groupby("paper"):
        if sorted(part["item"]) != sorted(ITEMS):
            problems.append(f"{paper}: the items are {sorted(part['item'])}, not one each of {list(ITEMS)}")
    if problems:
        raise ValueError(f"{path.name}: " + "; ".join(problems))
    return table


def read_lookup(root) -> dict:
    """paper -> {confounding, exposure, outcome} -> final rating, from the committed items file; {} when there is none (the redo has not been applied)."""
    table = read_items(root)
    if table is None:
        return {}
    out = {}
    for r in table.to_dict("records"):
        out.setdefault(r["paper"], {})[r["item"]] = r["final"]
    return out


def apply(linked, lookup) -> pd.DataFrame:
    """A copy of `linked` (indexed by paper, with `rob_confounding`, `rob_exposure`, `rob_outcome`) whose three cells are the redo's final ratings for every paper the lookup holds. A paper the lookup
    does not hold keeps its cells, and a lookup paper that is not in `linked` is ignored here (each round holds only its own papers; `stale` is the check across the rounds)."""
    out = linked.copy()
    for paper, ratings in (lookup or {}).items():
        if paper in out.index:
            for item in ITEMS:
                out.at[paper, f"rob_{item}"] = ratings[item]
    return out


def stale(lookup, included) -> list:
    """The papers of the lookup that are not among the included papers of the combined set: a redo row for a paper that is no longer a study."""
    return sorted(set(lookup or {}) - set(included))


def tier_of(ratings) -> str:
    """The tier of one paper's final key-item ratings (`pem.evidence.ohat_tier`, full text): 1 all three low, 3 any definitely high or two high, else 2."""
    return ohat_tier({item: ratings[item] for item in ITEMS}, "full")


# ---- the scope ----------------------------------------------------------------------------------------------------------

def scope_from_records(records) -> pd.DataFrame:
    """The scope of the redo from the combined records: every record whose tier is 1, 2 or 3, which is a main-layer record of a full-text paper that is not a conference abstract. ValueError if one
    of them is not `full` text (a tier cannot be read from anything else) or its source is not one of SOURCES."""
    tiered = records[records["rob_tier"].isin(TIERS)]
    bad = tiered[(tiered["fulltext_status"] != "full") | ~tiered["source"].isin(SOURCES) | (tiered["layer"] != "main")]
    if len(bad):
        raise ValueError(f"a tiered record is not a main-layer full-text record of a known source: {sorted(bad['record_id'])[:5]}")
    out = tiered.assign(tier_before=tiered["rob_tier"])[SCOPE_COLUMNS].sort_values("record_id").reset_index(drop=True)
    if out["record_id"].duplicated().any():
        raise ValueError("a record_id appears twice in the scope")
    return out


def read_scope(root) -> pd.DataFrame:
    path = Path(root) / SCOPE_PATH
    if not path.exists():
        raise ValueError(f"{path} is missing: build the packs first (`PYTHONPATH=src python src/21_rob_redo.py packs`)")
    table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    if list(table.columns) != SCOPE_COLUMNS:
        raise ValueError(f"{path.name}: the columns are {list(table.columns)}, not {SCOPE_COLUMNS}")
    if (~table["tier_before"].isin(TIERS)).any() or (~table["source"].isin(SOURCES)).any():
        raise ValueError(f"{path.name}: a tier outside {TIERS} or a source outside {SOURCES}")
    # one source per paper
    if (table.groupby("paper")["source"].nunique() > 1).any():
        raise ValueError(f"{path.name}: a paper has records from two sources")
    return table


def papers_of(scope) -> list:
    """The scope's papers, sorted, with their source: [(paper, source)]."""
    return sorted(scope.drop_duplicates("paper")[["paper", "source"]].itertuples(index=False, name=None))


def batches(papers, n_batches) -> list:
    """`papers` (sorted) in `n_batches` consecutive groups whose sizes differ by at most one, as [("rob_b1", [paper, ...]), ...]."""
    papers = sorted(papers)
    n_batches = max(1, min(int(n_batches), len(papers)))
    size, extra = divmod(len(papers), n_batches)
    out, i = [], 0
    for b in range(n_batches):
        take = size + (1 if b < extra else 0)
        out.append((f"rob_b{b + 1}", papers[i:i + take]))
        i += take
    return out


# ---- the packs ----------------------------------------------------------------------------------------------------------

def reader_pack(prompt, key, body) -> str:
    """One paper's pack: the frozen rob_redo prompt, then the paper as `07_extract_batches.prompt_for` renders it (its `###` line, its status line and its text). Readers A and B are given the same file."""
    return f"{prompt.strip()}\n\n---\n\nThe paper to rate follows; its key is on the `###` line.\n\n### {key}\n{body}"


def adjudication_pack(prompt, key, body, differing) -> str:
    """The adjudicator's pack for one paper: the SAME prompt, the paper, then a table of the items the readers differ on, each reader's rating and sentence. `differing` is a frame with `item`, `readerA`,
    `readerB`, `evidenceA`, `evidenceB`. The two readers are called Reader 1 and Reader 2 and are put in an order that depends on the paper and item (a hash), not always A first."""
    lines = []
    for r in differing.sort_values("item", key=lambda s: s.map(ITEMS.index)).to_dict("records"):
        first_is_a = int(hashlib.sha1(f"{key}|{r['item']}".encode()).hexdigest(), 16) % 2 == 0
        (r1, e1), (r2, e2) = ((r["readerA"], r["evidenceA"]), (r["readerB"], r["evidenceB"])) if first_is_a else ((r["readerB"], r["evidenceB"]), (r["readerA"], r["evidenceA"]))
        lines.append(f"- item `{r['item']}`\n  - Reader 1: `{r1}`: {_n(e1)}\n  - Reader 2: `{r2}`: {_n(e2)}")
    items = ", ".join(f"`{i}`" for i in differing.sort_values("item", key=lambda s: s.map(ITEMS.index))["item"])
    return (f"{prompt.strip()}\n\n---\n\n{ADJUDICATION_PREFACE}\n\nThe items to settle for this paper: {items}\n\n" + "\n".join(lines)
            + f"\n\n---\n\nThe paper to rate follows; its key is on the `###` line.\n\n### {key}\n{body}")


# ---- what comes back ----------------------------------------------------------------------------------------------------

def _tokens(text) -> list:
    return re.findall(r"[a-z0-9]+", str(text).lower())


def _grams(tokens, n) -> set:
    return {tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


def read_returned(folder, expected, texts=None) -> pd.DataFrame:
    """The rows of every CSV in `folder` as one frame (READER_COLUMNS), strictly. `expected` is the set of (paper, item) pairs asked for: exactly those pairs, once each, must come back. `texts` (paper ->
    the text the reader was given), where given, is checked for a verbatim run: an evidence sentence that repeats QUOTE_WORDS consecutive words of its paper is refused. ValueError, naming every problem
    found together, for: no CSV; a header that is not READER_COLUMNS; a cut-off or over-long row; an item or a rating outside the lists; an empty, multi-line or over-long (MAX_WORDS) evidence sentence;
    a pair that is not expected; a pair twice; an expected pair missing."""
    folder = Path(folder)
    files = sorted(folder.glob("*.csv")) if folder.is_dir() else []
    if not files:
        raise ValueError(f"no CSV in {folder}")
    expected = set(expected)
    problems, rows, seen = [], [], set()
    grams = {}
    for path in files:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            header = [h.strip() for h in next(reader, [])]
            if header != READER_COLUMNS:
                raise ValueError(f"{path.name}: the header is {header}, not {READER_COLUMNS}")
            for cells in reader:
                if not cells:
                    continue
                where = f"{path.name} line {reader.line_num}"
                if len(cells) != len(header):
                    problems.append(f"{where} is cut off or has extra cells ({len(cells)} cells, the header has {len(header)}; first cell {cells[0]!r})")
                    continue
                row = dict(zip(header, (c.strip() for c in cells)))
                paper, item, rating, evidence = row["paper"], row["item"], row["rating"], row["evidence"]
                if item not in ITEMS:
                    problems.append(f"{where}: item {item!r} is not one of {ITEMS}")
                    continue
                if rating not in RATINGS:
                    problems.append(f"{where}: {paper} / {item}: rating {rating!r} is not one of {RATINGS}")
                if not evidence:
                    problems.append(f"{where}: {paper} / {item}: the evidence sentence is empty")
                elif "\n" in evidence or "\r" in evidence:
                    problems.append(f"{where}: {paper} / {item}: the evidence is more than one line")
                elif len(evidence.split()) > MAX_WORDS:
                    problems.append(f"{where}: {paper} / {item}: the evidence is {len(evidence.split())} words, at most {MAX_WORDS}")
                elif texts is not None and paper in texts:
                    if paper not in grams:
                        grams[paper] = _grams(_tokens(texts[paper]), QUOTE_WORDS)
                    if _grams(_tokens(evidence), QUOTE_WORDS) & grams[paper]:
                        problems.append(f"{where}: {paper} / {item}: the evidence repeats {QUOTE_WORDS} or more consecutive words of the paper")
                if (paper, item) not in expected:
                    problems.append(f"{where}: {paper} / {item} was not asked for")
                    continue
                if (paper, item) in seen:
                    problems.append(f"{where}: {paper} / {item} is given twice")
                    continue
                seen.add((paper, item))
                rows.append({"paper": paper, "item": item, "rating": rating, "evidence": evidence})
    absent = sorted(expected - seen)
    if absent:
        problems.append(f"{len(absent)} (paper, item) pairs asked for have no row, for example {absent[:4]}")
    if problems:
        raise ValueError("; ".join(problems))
    return pd.DataFrame(rows, columns=READER_COLUMNS).sort_values(["paper", "item"], key=lambda s: s.map(ITEMS.index) if s.name == "item" else s).reset_index(drop=True)


def expected_pairs(papers) -> set:
    return {(p, i) for p in papers for i in ITEMS}


# ---- the comparison, by code --------------------------------------------------------------------------------------------

def compare(a, b) -> pd.DataFrame:
    """The two readers' ratings item by item (COMPARE_COLUMNS), `agree` yes or no on the rating code. ValueError if they do not cover the same (paper, item) pairs."""
    ka, kb = set(zip(a["paper"], a["item"])), set(zip(b["paper"], b["item"]))
    if ka != kb:
        raise ValueError(f"the two readers cover different items: {len(ka ^ kb)} pairs are in only one")
    merged = a[["paper", "item", "rating"]].merge(b[["paper", "item", "rating"]], on=["paper", "item"], suffixes=("A", "B"))
    merged = merged.rename(columns={"ratingA": "readerA", "ratingB": "readerB"})
    merged["agree"] = ["yes" if x == y else "no" for x, y in zip(merged["readerA"], merged["readerB"])]
    merged = merged.sort_values(["paper", "item"], key=lambda s: s.map(ITEMS.index) if s.name == "item" else s).reset_index(drop=True)
    return merged[COMPARE_COLUMNS]


def differing(comparison, a, b) -> pd.DataFrame:
    """The items the readers differ on, with each reader's sentence: `paper`, `item`, `readerA`, `readerB`, `evidenceA`, `evidenceB`."""
    d = comparison[comparison["agree"] == "no"][["paper", "item", "readerA", "readerB"]]
    ea = a.rename(columns={"evidence": "evidenceA"})[["paper", "item", "evidenceA"]]
    eb = b.rename(columns={"evidence": "evidenceB"})[["paper", "item", "evidenceB"]]
    return d.merge(ea, on=["paper", "item"]).merge(eb, on=["paper", "item"]).reset_index(drop=True)


def kappa(x, y, categories) -> float:
    """Cohen's kappa of two equal-length lists over `categories` (NaN when chance agreement is 1)."""
    n = len(x)
    if n == 0 or n != len(y):
        raise ValueError("two non-empty lists of the same length are needed")
    observed = sum(p == q for p, q in zip(x, y)) / n
    chance = sum((sum(p == c for p in x) / n) * (sum(q == c for q in y) / n) for c in categories)
    return float("nan") if math.isclose(chance, 1.0) else (observed - chance) / (1 - chance)


def agreement_stats(comparison) -> dict:
    """Agreement of the two readers on the items: n, exact agreement (percent), kappa over the four ratings, agreement and kappa on low versus high, and the same per item."""
    a, b = list(comparison["readerA"]), list(comparison["readerB"])
    side = lambda r: "low" if r in LOW else "high"  # noqa: E731
    sa, sb = [side(r) for r in a], [side(r) for r in b]
    out = {"n_items": len(a), "exact_percent": 100 * sum(p == q for p, q in zip(a, b)) / len(a), "kappa_four_ratings": kappa(a, b, RATINGS),
           "side_percent": 100 * sum(p == q for p, q in zip(sa, sb)) / len(a), "kappa_low_high": kappa(sa, sb, ("low", "high"))}
    for item in ITEMS:
        part = comparison[comparison["item"] == item]
        out[f"{item}_exact_percent"] = 100 * (part["agree"] == "yes").mean()
    return out


# ---- the final ratings and the tiers ------------------------------------------------------------------------------------

def final_items(comparison, adjudicated) -> pd.DataFrame:
    """ITEMS_COLUMNS: the readers' ratings, the adjudicator's where they differ, and the final rating. `adjudicated` is the adjudicator's collected frame (READER_COLUMNS), which must hold exactly the
    differing items (an agreed item is never adjudicated, and a differing one never left). ValueError otherwise."""
    differ = set(zip(comparison.loc[comparison["agree"] == "no", "paper"], comparison.loc[comparison["agree"] == "no", "item"]))
    given = {} if adjudicated is None or len(adjudicated) == 0 else {(p, i): r for p, i, r in zip(adjudicated["paper"], adjudicated["item"], adjudicated["rating"])}
    if set(given) != differ:
        raise ValueError(f"the adjudicator's items are not the items the readers differ on: {len(set(given) ^ differ)} pairs are in only one")
    rows = []
    for r in comparison.to_dict("records"):
        adj = given.get((r["paper"], r["item"]), "")
        rows.append({"paper": r["paper"], "item": r["item"], "readerA": r["readerA"], "readerB": r["readerB"], "adjudicated": adj,
                     "final": adj if adj else r["readerA"]})
    return pd.DataFrame(rows, columns=ITEMS_COLUMNS)


def tiers(scope, items) -> pd.DataFrame:
    """TIERS_COLUMNS: for every scope record, the tier before (from the frozen scope) and after (from the final ratings of its paper). ValueError if a scope paper has no rating for an item."""
    final = {}
    for r in items.to_dict("records"):
        final.setdefault(r["paper"], {})[r["item"]] = r["final"]
    problems = [p for p in sorted(set(scope["paper"])) if sorted(final.get(p, {})) != sorted(ITEMS)]
    if problems:
        raise ValueError(f"no final rating for all three items of: {problems[:5]}")
    unknown = sorted(set(final) - set(scope["paper"]))
    if unknown:
        raise ValueError(f"final ratings for papers that are not in the scope: {unknown[:5]}")
    out = pd.DataFrame({"record_id": scope["record_id"], "tier_before": scope["tier_before"],
                        "tier_after": [tier_of(final[p]) for p in scope["paper"]]})
    return out.sort_values("record_id").reset_index(drop=True)


def write_csv(frame, path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


def rebuild_problems(records, tier_table) -> list:
    """After the tables are rebuilt: every scope record must exist in `records` with `rob_tier` equal to its `tier_after`. A list of problems, empty when the redo is fully applied."""
    have = dict(zip(records["record_id"], records["rob_tier"]))
    problems = []
    for r in tier_table.to_dict("records"):
        if r["record_id"] not in have:
            problems.append(f"{r['record_id']}: not in the rebuilt records")
        elif have[r["record_id"]] != r["tier_after"]:
            problems.append(f"{r['record_id']}: the rebuilt tier is {have[r['record_id']]!r}, the redo's is {r['tier_after']!r}")
    return problems
