"""Papers the registered protocol excludes and the deposited eligibility rule keeps: resolved by a table, at read time (Task 22, DEV-19).
A NEW module: nothing deposited at v0.1.0 is changed.

THE PROBLEM. `pem.evidence.screen` decides which papers are studies from the readers' structured fields. On a few papers a reader or the adjudicator
EXCLUDED the paper on a ground the protocol states, and the rule KEEPS it, because the rule reads the outcome text for a word and cannot read what the
word is doing there (a patient group, a negated measure, the exposure assay) or has no test at all for the ground (an absent
exposure, an acute outbreak worded without "poison", a study protocol with no results). `src/09_reconcile.py` refuses such a conflict ("including it would be a guess"), which is right
unless the protocol itself decides it. `src/pem/evidence.py` is deposited and may not be corrected at source.

THE LAYER. As for `pem.indiabasis`: `data/extraction/eligibility_overrides.csv` (TABLE_COLUMNS, one row per paper) is read strictly, and `src/09_reconcile.py`
applies a row at READ time, in ONE state only: the readers (or the adjudicator) coded the paper `exclude` and the rule keeps it without sending it
to adjudication. In every other state a row is REFUSED as stale, loudly: a paper the readers included is never turned into an exclusion by this table, and
a paper outside the table is never touched. A returned adjudication file is never edited (standing rule 23).

THE TABLE SAYS WHAT THE RULE DID, AND THAT IS CHECKED. `rule_group` is the outcome group the rule gave the paper (or `biomarker`, the layer, when it
gave none and the biomarker words fired) and `rule_matched_phrase` is the words that put it there; `trace` re-derives both from the paper's own `outcome`
text with the deposited regular expressions, and a row whose group or phrase is not what the rule does with the row it is applied to is refused. The
phrases are the readers' own outcome wording as the rule matched it ("cancer", "DNA damage"): never a title, an abstract or a sentence of a paper.

THE EXCLUSION CODE. `reason` is the code the paper is excluded under (one of the frozen exclusion codes). Where the reader's own code is one of them the
table must say the same: the table settles a conflict, it does not re-code a reader. Where it is not (`no_pesticide_exposure`), the table carries it to
the frozen code, as DEV-4 and DEV-14 carry that word at title and abstract.

PROVISIONAL ROWS (Task 25, DEV-22). Two papers are the AUTHOR'S call, not the plan's: both readers coded them `exclude` and the deposited rule keeps them, but whether
the outcome is in scope turns on a judgement the plan does not make (a sperm DNA-fragmentation test is in scope only if it was a comet assay; a tumour gene-mutation status
among cancer patients). They are held in a SECOND table, `data/extraction/eligibility_overrides_provisional.csv` (PROVISIONAL_COLUMNS: the six columns above plus
`author_question`, the question the author is asked), so that the six rows DEV-19 settled keep their meaning and their columns. It is read as strictly as the first
(`read_table(..., provisional=True)`), applied in the same ONE state and refused as stale in every other, and a paper may be in at most one of the two tables
(`merge_lookups`). What differs is the mark: `decided_by` is `DECIDED_BY_PROVISIONAL` wherever it is written (paper_status.csv), `is_provisional` recognises it, and
`provisional_rows` is the ONE function that lists the provisional rows (the author-hold builder reads it). The readers' own exclusion is what is applied: the author may
reverse it, which will be a DEV entry, and the table then loses the row.
"""
import datetime
import re
from pathlib import Path

import pandas as pd

from pem.evidence import (_BIOMARKER, _CANCER, _CHILD, _CHILD_FUNCTION, _CHILD_ONLY_TUMOUR, _CHILDREN_AS_COVARIATE, _DEMENTIA, _FUNCTION, _HAEM,
                          _MND, _NEURODEV, _NEUROPATHY, _PARKINSON, OUTCOME_GROUPS, outcome_group)

ROOT = Path(__file__).resolve().parents[2]
TABLE_PATH = Path("data") / "extraction" / "eligibility_overrides.csv"
TABLE_COLUMNS = ["paper", "decision", "reason", "protocol_basis", "rule_group", "rule_matched_phrase", "checked_on"]
DECISION = "exclude"
DECIDED_BY = "eligibility override (DEV-19)"
PROVISIONAL_PATH = Path("data") / "extraction" / "eligibility_overrides_provisional.csv"
PROVISIONAL_COLUMNS = TABLE_COLUMNS + ["author_question"]
DECIDED_BY_PROVISIONAL = "eligibility override (DEV-22, PROVISIONAL pending author check)"
BIOMARKER_LAYER = "biomarker"
RULE_GROUPS = tuple(OUTCOME_GROUPS) + (BIOMARKER_LAYER,)
SEPARATOR = "; "
_BASIS = re.compile(r"^docs/ANALYSIS_PLAN\.md L\d+(?:-\d+)?(?:; docs/ANALYSIS_PLAN\.md L\d+(?:-\d+)?)*$")


def _first(pattern, text):
    match = pattern.search(text)
    return match.group(0) if match else None


def trace(outcome) -> tuple:
    """(rule_group, [the words that decided it]) for an `outcome` as `pem.evidence.eligible` reads it, or (None, []) when the rule gives no group and the
    biomarker words do not fire either. The main-layer group is `pem.evidence.outcome_group`'s (the deposited function is asked, and the phrase is found
    with the regular expression that function used, in its order); the biomarker layer is named `biomarker`. ValueError if this reading of the order
    disagrees with the deposited function, so a change there cannot pass unseen."""
    text = "" if outcome is None or (not isinstance(outcome, str) and pd.isna(outcome)) else str(outcome)
    group = outcome_group(text)
    phrases = []
    if group is None:
        hit = _first(_BIOMARKER, text)
        return (BIOMARKER_LAYER, [hit]) if hit else (None, [])
    child = _CHILD.search(_CHILDREN_AS_COVARIATE.sub(" ", text))
    if _CANCER.search(text):
        phrases = [_first(_CANCER, text)]
        if child or _CHILD_ONLY_TUMOUR.search(text):
            phrases.append(child.group(0) if child else _first(_CHILD_ONLY_TUMOUR, text))
        elif _HAEM.search(text):
            phrases.append(_first(_HAEM, text))
    elif _PARKINSON.search(text):
        phrases = [_first(_PARKINSON, text)]
    elif _MND.search(text):
        phrases = [_first(_MND, text)]
    elif _NEURODEV.search(text):
        phrases = [_first(_NEURODEV, text)]
    elif child and _CHILD_FUNCTION.search(text):
        phrases = [child.group(0), _first(_CHILD_FUNCTION, text)]
    elif _NEUROPATHY.search(text):
        phrases = [_first(_NEUROPATHY, text)]
    elif _DEMENTIA.search(text):
        phrases = [_first(_DEMENTIA, text)]
    elif _FUNCTION.search(text):
        phrases = [_first(_FUNCTION, text)]
    if not phrases or None in phrases:
        raise ValueError(f"the rule's outcome group {group!r} could not be traced to the words that gave it: the deposited outcome_group has "
                         "changed or this reading of its order is wrong")
    return group, phrases


def trace_phrase(outcome) -> tuple:
    """(rule_group, phrase) of `trace`, the phrase as the table writes it (the deciding words, SEPARATOR between them)."""
    group, phrases = trace(outcome)
    return group, SEPARATOR.join(phrases)


def table_problems(table, exclusion_codes, columns=None) -> list:
    """Every problem with a loaded table, as text: wrong columns, a blank or repeated paper key, a decision that is not `exclude`, a `reason` that is not
    one of `exclusion_codes`, a `protocol_basis` that is not one or more `docs/ANALYSIS_PLAN.md L<n>[-<m>]` citations (joined by `; `), a `rule_group`
    outside the ten outcome groups and `biomarker`, no matched phrase, a `checked_on` that is not an ISO date. `columns` is TABLE_COLUMNS, or PROVISIONAL_COLUMNS for the provisional table (which must also give an `author_question`)."""
    columns = TABLE_COLUMNS if columns is None else columns
    if list(table.columns) != columns:
        return [f"the columns are {list(table.columns)}, not {columns}"]
    problems = []
    for paper in sorted(table.loc[table["paper"].duplicated(), "paper"].unique()):
        problems.append(f"{paper}: more than one row")
    for row in table.to_dict("records"):
        paper = row["paper"]
        if not paper.strip():
            problems.append("a row has no paper key")
        if row["decision"] != DECISION:
            problems.append(f"{paper}: decision {row['decision']!r} is not {DECISION!r}: this table can only exclude")
        if row["reason"] not in exclusion_codes:
            problems.append(f"{paper}: reason {row['reason']!r} is not one of the exclusion codes {tuple(exclusion_codes)}")
        if not _BASIS.match(row["protocol_basis"]):
            problems.append(f"{paper}: protocol_basis {row['protocol_basis']!r} does not cite the plan as `docs/ANALYSIS_PLAN.md L<n>[-<m>]`")
        if row["rule_group"] not in RULE_GROUPS:
            problems.append(f"{paper}: rule_group {row['rule_group']!r} is not one of {RULE_GROUPS}")
        if not row["rule_matched_phrase"].strip():
            problems.append(f"{paper}: no rule_matched_phrase: the words that made the rule keep the paper are the evidence")
        try:
            datetime.date.fromisoformat(row["checked_on"])
        except ValueError:
            problems.append(f"{paper}: checked_on {row['checked_on']!r} is not an ISO date")
        if "author_question" in row and not row["author_question"].strip():
            problems.append(f"{paper}: a provisional row has no author_question: what the author is asked is the reason it is provisional")
    return problems


def read_table(path, exclusion_codes, provisional=False) -> pd.DataFrame:
    """The committed table, strictly: ValueError naming every problem of `table_problems` (`provisional`: the provisional table's columns)."""
    table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    problems = table_problems(table, exclusion_codes, PROVISIONAL_COLUMNS if provisional else TABLE_COLUMNS)
    if problems:
        raise ValueError(f"{Path(path).name}: " + "; ".join(problems))
    return table


def as_lookup(table, provisional=False) -> dict:
    """{paper: table row as a dict}. None stays None (no table: nothing is overridden). With `provisional`, every row carries `provisional` True (the rows of the first
    table carry no such key: `entry.get("provisional")` is the one way to ask)."""
    if table is None:
        return None
    return {r["paper"]: ({**r, "provisional": True} if provisional else r) for r in table.to_dict("records")}


def merge_lookups(final, provisional) -> dict | None:
    """One lookup from the two tables' (None where a table is absent); None if both are. ValueError if a paper is in both: a paper is settled by the plan or held for the
    author, not both."""
    if final is None and provisional is None:
        return None
    both = sorted(set(final or {}) & set(provisional or {}))
    if both:
        raise ValueError(f"{both} are in both eligibility_overrides.csv and eligibility_overrides_provisional.csv: a paper is settled by the plan or held for the author, not both")
    return {**(final or {}), **(provisional or {})}


def is_provisional(decided_by) -> bool:
    """True for the `decided_by` a provisional row writes."""
    return decided_by == DECIDED_BY_PROVISIONAL


def provisional_rows(exclusion_codes, root=ROOT) -> pd.DataFrame:
    """THE ONE LISTING of the provisional rows (PROVISIONAL_COLUMNS), as the committed table holds them, read strictly (`read_table`); an empty frame when the table does not
    exist. `exclusion_codes` are the frozen exclusion codes (`09_reconcile.EXCLUSION_CODES`). The author-hold builder reads this."""
    path = Path(root) / PROVISIONAL_PATH
    if not path.exists():
        return pd.DataFrame(columns=PROVISIONAL_COLUMNS)
    return read_table(path, exclusion_codes, provisional=True)


def trace_problem(entry, outcome) -> str | None:
    """Why the table row `entry` is not what the rule does with `outcome`, or None when the rule gives that group on those words."""
    try:
        group, phrase = trace_phrase(outcome)
    except ValueError as err:
        return str(err)
    if group != entry["rule_group"] or phrase != entry["rule_matched_phrase"]:
        return (f"the table says the rule keeps it on group {entry['rule_group']!r} by the words {entry['rule_matched_phrase']!r}, "
                f"the rule gives {group!r} by {phrase!r}")
    return None
