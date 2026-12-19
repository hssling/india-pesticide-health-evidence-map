"""Cohen's kappa and percent agreement of two reader passes on the include/exclude decision.

Moved here from `pem.review` in Task 19: `pem/review.py` is part of the deposited v0.1.0 code and may not be edited, and `agreement` had been
added to it after the deposit (commit 3e7bf53). The function body is copied unchanged; `pem.review.reconcile`, the registered method, is untouched."""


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
