"""Verification and author-check rules (spec 6.3).

Every extracted effect estimate and direction gets a second-model verification pass (`verify_compare`). The author then
checks a seeded random sample of records, stratified by layer (`draw_sample`); an error rate strictly above 5%
(`needs_redo`) sends the affected field back for a targeted redo.
"""
import datetime
import random
from decimal import Decimal, InvalidOperation

import pandas as pd

VERIFY_FIELDS = ("estimate", "ci_low", "ci_high", "direction", "effect_measure")
# The author check: the unit is the association record, the key is the value after verification, and these are the
# fields compared. `effect_estimate` is the extraction column `estimate`. A blank in both key and answer is an agreement
# only for the fields that can legitimately be empty (a paper may give no interval or no estimate); anywhere else a
# blank in both is a disagreement, because a required field was never filled.
AUTHOR_CHECK_FIELDS = ("molecule", "class", "outcome", "outcome_group", "design", "comparison", "effect_measure",
                       "effect_estimate", "ci_low", "ci_high", "direction", "rob_tier")
OPTIONAL_FIELDS = ("effect_estimate", "ci_low", "ci_high")
NOT_APPLICABLE = "n/a"     # written by the key (and by the author) where a field does not apply to the record
MIN_APPLICABLE = 20        # a field can trigger a redo on its own only if this many sampled records have it
# each checked field and the extraction column it is read from (docs/EXTRACTION_FORM.md); `design` is the design GROUP,
# so that the ecological label, which removes a study from every count, is what the author checks
AUTHOR_FIELD_COLUMNS = {"molecule": "active", "class": "cls", "outcome": "outcome_text", "outcome_group": "outcome_group",
                        "design": "design_group", "comparison": "comparison", "effect_measure": "effect_measure",
                        "effect_estimate": "estimate", "ci_low": "ci_low", "ci_high": "ci_high",
                        "direction": "direction", "rob_tier": "rob_tier"}
# the literal text "none" is a value, not a blank: `effect_measure` is `none` for a paper that reports no estimate
_BLANK = ("", "nan", "nat", "<na>")


def _cell(value) -> str | Decimal | None:
    """A comparable form: None for a blank, a Decimal for a number (so 1.8 and 1.80 are the same printed number, and
    1.83 and 1.8 are not), otherwise the trimmed lower-case text. The words "none" and "n/a" are values."""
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
    """The association records the author checks, seeded and independent of row order: proportional to stratum size, at
    least 10 from every non-empty stratum (a stratum with fewer than 10 gives all it has). With fewer than n records in
    all, the author checks all of them."""
    for col in ("record_id", strata):
        if col not in records.columns:
            raise ValueError(f"records lack the column {col!r}")
    if not records["record_id"].is_unique:
        raise ValueError("record_id must be unique")
    ordered = records.sort_values("record_id").reset_index(drop=True)
    if len(ordered) <= n:
        return ordered
    sizes = ordered[strata].astype(str).value_counts().sort_index().to_dict()
    take = _allocate(sizes, n, floor=10)
    rng = random.Random(seed)
    picked = []
    for stratum in sorted(sizes):
        ids = ordered.loc[ordered[strata].astype(str) == stratum, "record_id"].tolist()
        picked += rng.sample(ids, take[stratum])
    return ordered[ordered["record_id"].isin(picked)].reset_index(drop=True)


def draw_excluded(records: pd.DataFrame, n: int = 20, seed: int = 27) -> pd.DataFrame:
    """A random sample of the papers excluded at full text, so that a wrong exclusion can be caught: every exclusion the
    rules make is otherwise final once both readers agree. All of them if there are n or fewer."""
    if "record_id" not in records.columns:
        raise ValueError("records lack the column 'record_id'")
    if not records["record_id"].is_unique:
        raise ValueError("record_id must be unique")
    ordered = records.sort_values("record_id").reset_index(drop=True)
    if len(ordered) <= n:
        return ordered
    ids = random.Random(seed).sample(ordered["record_id"].tolist(), n)
    return ordered[ordered["record_id"].isin(ids)].reset_index(drop=True)


def write_sample(included: pd.DataFrame, excluded: pd.DataFrame, path, n: int = 60, n_excluded: int = 20,
                 seed: int = 27) -> None:
    """Writes the drawn ids to the workbook that goes to the author, at draw time, so the draw is a deposited fact and
    never depends on a later run of `random.sample` on another Python version. Sheets: `sample` (the association
    records, then the excluded papers, with a `check_set` column) and `draw` (seed, sizes asked and drawn, date)."""
    sample = pd.concat([included.assign(check_set="association_record"), excluded.assign(check_set="full_text_exclusion")],
                       ignore_index=True)
    draw = pd.DataFrame({"item": ["seed", "n_association_records_asked", "n_association_records_drawn",
                                  "n_full_text_exclusions_asked", "n_full_text_exclusions_drawn", "date_drawn"],
                         "value": [seed, n, len(included), n_excluded, len(excluded),
                                   datetime.date.today().isoformat()]})
    with pd.ExcelWriter(path) as writer:
        sample.to_excel(writer, sheet_name="sample", index=False)
        draw.to_excel(writer, sheet_name="draw", index=False)


def author_key(records: pd.DataFrame) -> pd.DataFrame:
    """The key for the author check, from association records that carry the extraction columns (`level` and the
    columns of AUTHOR_FIELD_COLUMNS) after verification: record_id plus the twelve fields. A field that cannot apply is
    written `n/a`, not left blank: `molecule` for a class-only or unspecified record (no active), `class` for an
    unspecified record. `n/a` in both key and answer is an agreement, so these records do not force a spurious redo of
    `molecule` or `class`; a blank there is still a disagreement."""
    needed = ["record_id", "level", *AUTHOR_FIELD_COLUMNS.values()]
    missing = [c for c in needed if c not in records.columns]
    if missing:
        raise ValueError(f"records lack columns {missing}")
    out = pd.DataFrame({"record_id": records["record_id"].to_numpy()})
    for field, column in AUTHOR_FIELD_COLUMNS.items():
        out[field] = records[column].to_numpy()
    level = records["level"].to_numpy()
    out["molecule"] = [m if lv == "molecule" else NOT_APPLICABLE for m, lv in zip(out["molecule"], level)]
    out["class"] = [NOT_APPLICABLE if lv == "unspecified" else c for c, lv in zip(out["class"], level)]
    return out[["record_id", *AUTHOR_CHECK_FIELDS]]


def _author_cells(key: pd.DataFrame, answers: pd.DataFrame, fields, optional):
    """(disagreements, records checked, blank-in-both counts per field, `n/a`-in-both counts per field) for the author's
    answers against the key."""
    fields = list(fields)
    left, right = _prepare(key, fields, "key"), _prepare(answers, fields, "answers")
    unanswered, extra = sorted(set(left.index) - set(right.index)), sorted(set(right.index) - set(left.index))
    if unanswered:
        raise ValueError(f"records with no answer: {unanswered}")
    if extra:
        raise ValueError(f"answers for records that are not in the key: {extra}")
    rows, blank_both, na_both = [], dict.fromkeys(fields, 0), dict.fromkeys(fields, 0)
    for rid in sorted(left.index):
        for name in fields:
            k, a = _cell(left.at[rid, name]), _cell(right.at[rid, name])
            if k is None and a is None:
                blank_both[name] += 1
                if name in optional:
                    continue
            elif k == a:
                if k == NOT_APPLICABLE:
                    na_both[name] += 1
                continue
            rows.append((rid, name, _show(left.at[rid, name]), _show(right.at[rid, name])))
    bad = pd.DataFrame(rows, columns=["record_id", "field", "key", "answer"])
    return bad, len(left), pd.Series(blank_both), pd.Series(na_both)


def error_rate(key: pd.DataFrame, answers: pd.DataFrame, fields=AUTHOR_CHECK_FIELDS,
               optional=OPTIONAL_FIELDS) -> tuple[float, pd.DataFrame]:
    """The author's answers against our extraction after verification ("key"): both are record_id plus `fields`. The
    rate is the share of checked cells (record x field) that differ, over all cells; the frame lists each difference.
    A record the author did not answer, or an answer for a record that is not in the key, is refused: a blank would be
    counted as an error or as agreement without being either. A blank in both is an agreement only for `optional`."""
    bad, n_records, _, _ = _author_cells(key, answers, fields, optional)
    return len(bad) / (n_records * len(list(fields))), bad


def error_rate_by_field(key: pd.DataFrame, answers: pd.DataFrame, fields=AUTHOR_CHECK_FIELDS,
                        optional=OPTIONAL_FIELDS) -> pd.DataFrame:
    """One row per field: n_checked (records), n_blank_both, n_disagree, n_na_both, `rate` over all records and
    `rate_applicable` over the records where the field applies. A field does not apply to a record where key and answer
    are both `n/a` (any field), or both blank for an optional field; those records are not in `n_applicable`, so the
    dilution is visible and cannot hide an error rate. The redo, and the floor of `MIN_APPLICABLE`, are judged on
    `n_applicable` and `rate_applicable` (see `fields_to_redo`)."""
    fields = list(fields)
    bad, n, blank, na = _author_cells(key, answers, fields, optional)
    n_bad = bad["field"].value_counts().reindex(fields, fill_value=0)
    applicable = pd.Series({f: n - na[f] - (blank[f] if f in optional else 0) for f in fields})
    out = pd.DataFrame({"n_checked": n, "n_blank_both": blank, "n_disagree": n_bad, "n_na_both": na,
                        "n_applicable": applicable})
    out["rate"] = out["n_disagree"] / out["n_checked"]
    out["rate_applicable"] = (out["n_disagree"] / out["n_applicable"].where(out["n_applicable"] > 0)).fillna(0.0)
    return out.rename_axis("field")


def fields_to_redo(key: pd.DataFrame, answers: pd.DataFrame, threshold: float = 0.05, fields=AUTHOR_CHECK_FIELDS,
                   optional=OPTIONAL_FIELDS, min_applicable: int = MIN_APPLICABLE) -> list[str]:
    """The fields the redo is aimed at: those whose `rate_applicable` is strictly above the threshold AND that apply to
    at least `min_applicable` sampled records. Below that floor a field's rate is reported but cannot trigger a redo on
    its own (one error in 19 applicable records is 5.3% and would force a full redo on noise). The overall rate still
    applies regardless: if it is above the threshold and no field qualifies, every field with at least one disagreement
    is redone."""
    table = error_rate_by_field(key, answers, fields, optional)
    over = table.index[(table["rate_applicable"] > threshold) & (table["n_applicable"] >= min_applicable)].tolist()
    if over:
        return over
    overall, _ = error_rate(key, answers, fields, optional)
    return table.index[table["n_disagree"] > 0].tolist() if needs_redo(overall, threshold) else []


def needs_redo(rate: float, threshold: float = 0.05) -> bool:
    """True when the error rate is strictly above the threshold (5% exactly does not trigger a redo)."""
    return bool(rate > threshold)
