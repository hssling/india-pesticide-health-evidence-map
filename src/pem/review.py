"""Two-pass review helpers (ported from study 31 v1.0.2): keep rule, audit sample and reconciliation."""
import math
import random

import pandas as pd

SEED = 20261215


def ta_keep(pass1, pass2):
    """Title and abstract: kept for full text if either pass keeps it."""
    return "include" in (str(pass1).strip().lower(), str(pass2).strip().lower())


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

