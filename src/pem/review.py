"""Two-pass review helpers (ported from study 31 v1.0.2): the title-and-abstract keep rule and reconciliation. The
author check is drawn by `pem.check.draw_sample`; this module has no sampling rule."""
import re

import pandas as pd


def _poisoning_reason(reason) -> bool:
    return bool(re.search(r"poison|intoxicat", str(reason or ""), re.I))


def ta_route(pass1, pass2, reason1, reason2):
    """Where a title-and-abstract record goes: "full_text" (either pass includes it), "adjudicate" or "exclude".

    A record both passes exclude goes to the adjudicator, with the reasons and the abstract, when either pass gave a
    poisoning reason (acute_poisoning or poisoning_sequelae): both passes saying poisoning, or one saying poisoning and
    the other a different reason. It is never dropped silently. If the adjudicator keeps it, it goes to full text as an
    ordinary include, and the full-text poisoning rule (`pem.evidence.screen`) applies there independently."""
    decisions = (str(pass1).strip().lower(), str(pass2).strip().lower())
    if "include" in decisions:
        return "full_text"
    if _poisoning_reason(reason1) or _poisoning_reason(reason2):
        return "adjudicate"
    return "exclude"


def ta_keep(pass1, pass2, reason1, reason2):
    """Title and abstract: kept for full text if either pass keeps it, or for adjudication under `ta_route`. The reasons
    are required: a call without them would drop a poisoning-worded record silently."""
    return ta_route(pass1, pass2, reason1, reason2) != "exclude"


def reconcile(pass1, pass2, keys, fields):
    """Rows where both passes give the same value in every field, and all other rows with both versions."""
    for frame in (pass1, pass2):
        if frame.duplicated(keys).any():
            raise ValueError("a key appears twice in one pass; add the field that tells the rows apart to the keys")
    both = pass1[keys + fields].merge(pass2[keys + fields], on=keys, how="outer", suffixes=("", "_2"))
    both = both.fillna("")
    clean = lambda s: s.astype(str).str.strip().str.lower()  # noqa: E731
    same = pd.Series(True, index=both.index)
    for name in fields:
        same &= clean(both[name]).eq(clean(both[name + "_2"]))
    return both.loc[same, keys + fields].reset_index(drop=True), both.loc[~same].reset_index(drop=True)



def agreement(pass1, pass2):
    """Agreement between two reader passes on the two-category decision, id -> "include" | "exclude" for each.

    Returns {"n", "percent", "kappa"}: n records, percent agreement (0 to 100) and Cohen's kappa. Kappa is NaN, not 1,
    when chance agreement is itself 1 (both passes used one category for every record): it has no value there and the
    paper must say so rather than quote a number. Raises ValueError if the two passes do not cover the same records, if
    there are none, or if a decision is not include or exclude."""
    if set(pass1) != set(pass2):
        raise ValueError(f"the two passes cover different records: {len(set(pass1) ^ set(pass2))} ids are in only one")
    if not pass1:
        raise ValueError("no records to compare")
    clean = lambda value: str(value).strip().lower()  # noqa: E731
    pairs = [(clean(pass1[key]), clean(pass2[key])) for key in pass1]
    for decision in {d for pair in pairs for d in pair}:
        if decision not in ("include", "exclude"):
            raise ValueError(f"a decision must be include or exclude, not {decision!r}")
    n = len(pairs)
    observed = sum(a == b for a, b in pairs) / n
    chance = sum((sum(a == c for a, _ in pairs) / n) * (sum(b == c for _, b in pairs) / n) for c in ("include", "exclude"))
    kappa = float("nan") if chance == 1 else (observed - chance) / (1 - chance)
    return {"n": n, "percent": 100 * observed, "kappa": kappa}
