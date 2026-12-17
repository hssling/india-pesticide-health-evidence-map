"""Verification and author-check rules (spec 6.3).

Every extracted effect estimate and direction gets a second-model verification pass (`verify_compare`). The author then
checks a seeded random sample of records, stratified by layer (`draw_sample`); an error rate strictly above 5%
(`needs_redo`) sends the affected field back for a targeted redo.
"""
import random
from decimal import Decimal, InvalidOperation

import pandas as pd

VERIFY_FIELDS = ("estimate", "ci_low", "ci_high", "direction", "effect_measure")
_BLANK = ("", "nan", "none", "nat", "<na>")


def _cell(value) -> str | Decimal | None:
    """A comparable form: None for a blank, a Decimal for a number (so 1.8 and 1.80 are the same printed number, and
    1.83 and 1.8 are not), otherwise the trimmed lower-case text."""
    if value is None or (not isinstance(value, str) and bool(pd.isna(value))):
        return None
    text = " ".join(str(value).split()).lower()
    if text in _BLANK:
        return None
    try:
        number = Decimal(text)
    except InvalidOperation:
        return text
    return number.normalize() if number.is_finite() else text


def _show(value) -> str:
    return "" if _cell(value) is None else " ".join(str(value).split())


def _prepare(frame: pd.DataFrame, fields, label: str) -> pd.DataFrame:
    missing = [c for c in ("record_id", *fields) if c not in frame.columns]
    if missing:
        raise ValueError(f"{label} lacks columns {missing}")
    if frame["record_id"].duplicated().any():
        raise ValueError(f"{label}: a record_id appears twice")
    return frame.set_index("record_id")


def _disagreements(left: pd.DataFrame, right: pd.DataFrame, fields) -> pd.DataFrame:
    rows = []
    for rid in sorted(set(left.index) | set(right.index)):
        if rid not in right.index or rid not in left.index:
            both = rid in left.index
            rows.append((rid, "record_id", "present" if both else "absent", "absent" if both else "present"))
            continue
        for name in fields:
            if _cell(left.at[rid, name]) != _cell(right.at[rid, name]):
                rows.append((rid, name, _show(left.at[rid, name]), _show(right.at[rid, name])))
    return pd.DataFrame(rows, columns=["record_id", "field", "primary", "verifier"])


def verify_compare(primary: pd.DataFrame, verifier: pd.DataFrame, fields=VERIFY_FIELDS) -> pd.DataFrame:
    """Every field on which the verifier differs from the primary reading: record_id, field, primary, verifier.
    Numbers are compared as numbers (1.8 equals 1.80; 1.83 does not equal 1.8), text without case or extra spaces, and
    two blanks agree. A record read in only one pass is listed with field "record_id" rather than dropped."""
    fields = list(fields)
    return _disagreements(_prepare(primary, fields, "primary"), _prepare(verifier, fields, "verifier"), fields)


def _allocate(sizes: dict[str, int], n: int, floor: int) -> dict[str, int]:
    """Counts per stratum that sum to n: proportional to size (largest remainder), never below min(size, floor) and
    never above size."""
    total = sum(sizes.values())
    low = {k: min(v, floor) for k, v in sizes.items()}
    if sum(low.values()) > n:
        raise ValueError(f"{len(sizes)} strata need at least {sum(low.values())} records, more than n={n}")
    ideal = {k: n * v / total for k, v in sizes.items()}
    alloc = {k: min(sizes[k], max(low[k], int(ideal[k]))) for k in sizes}
    while sum(alloc.values()) > n:       # the floors pushed us over: take from the stratum furthest above its share
        movable = [k for k in alloc if alloc[k] > low[k]]
        alloc[max(movable, key=lambda k: (alloc[k] - ideal[k], k))] -= 1
    while sum(alloc.values()) < n:       # hand out the rest by largest remainder, within each stratum's size
        room = [k for k in alloc if alloc[k] < sizes[k]]
        alloc[max(room, key=lambda k: (ideal[k] - alloc[k], k))] += 1
    return alloc


def draw_sample(records: pd.DataFrame, n: int = 60, seed: int = 27, strata: str = "layer") -> pd.DataFrame:
    """n records for the author check, seeded and independent of row order: proportional to stratum size, at least 10
    from every non-empty stratum (a stratum with fewer than 10 gives all it has). Fewer than n records is refused."""
    for col in ("record_id", strata):
        if col not in records.columns:
            raise ValueError(f"records lack the column {col!r}")
    if not records["record_id"].is_unique:
        raise ValueError("record_id must be unique")
    if len(records) < n:
        raise ValueError(f"only {len(records)} records; the author check needs {n}")
    ordered = records.sort_values("record_id").reset_index(drop=True)
    sizes = ordered[strata].astype(str).value_counts().sort_index().to_dict()
    take = _allocate(sizes, n, floor=10)
    rng = random.Random(seed)
    picked = []
    for stratum in sorted(sizes):
        ids = ordered.loc[ordered[strata].astype(str) == stratum, "record_id"].tolist()
        picked += rng.sample(ids, take[stratum])
    return ordered[ordered["record_id"].isin(picked)].reset_index(drop=True)


def error_rate(key: pd.DataFrame, answers: pd.DataFrame) -> tuple[float, pd.DataFrame]:
    """The author's answers against our extraction ("key"): both are record_id plus the same fields. The rate is the
    share of checked cells (record x field) that differ; the frame lists each difference. A record the author did not
    answer is refused, because a blank would be counted as an error or as agreement without being either."""
    fields = [c for c in key.columns if c != "record_id" and c in answers.columns]
    if not fields:
        raise ValueError("key and answers share no fields to compare")
    left, right = _prepare(key, fields, "key"), _prepare(answers, fields, "answers")
    unanswered = sorted(set(left.index) - set(right.index))
    if unanswered:
        raise ValueError(f"records with no answer: {unanswered}")
    left, right = left.loc[sorted(left.index)], right.loc[sorted(left.index)]
    bad = _disagreements(left, right, fields)
    return len(bad) / (len(left) * len(fields)), bad


def error_rate_by_field(key: pd.DataFrame, answers: pd.DataFrame) -> pd.Series:
    """The error rate of each field: the redo is targeted at a field, so each is judged on its own."""
    _, bad = error_rate(key, answers)
    fields = [c for c in key.columns if c != "record_id" and c in answers.columns]
    return (bad["field"].value_counts().reindex(fields, fill_value=0) / len(key)).rename_axis("field")


def needs_redo(rate: float, threshold: float = 0.05) -> bool:
    """True when the error rate is strictly above the threshold (5% exactly does not trigger a redo)."""
    return bool(rate > threshold)
