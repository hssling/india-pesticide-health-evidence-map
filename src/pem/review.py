"""Two-pass review helpers (ported from study 31 v1.0.2): keep rule, audit sample and reconciliation."""
import math
import random
import re

import pandas as pd

SEED = 20261215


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


def audit_sample(keys, share=0.10, minimum=50):
    """The decisions the author checks: a seeded random tenth, at least 50, whatever order the keys arrive in."""
    keys = sorted(keys)
    size = min(len(keys), max(minimum, math.ceil(share * len(keys))))
    return sorted(random.Random(SEED).sample(keys, size))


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

