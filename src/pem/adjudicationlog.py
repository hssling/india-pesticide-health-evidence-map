"""The adjudication log the plan's supplement can actually name (final review M-7).

The plan's supplement (L533) promises "the adjudication log", but `data/extraction/adjudication_log.csv` and its arm counterpart
`adjudication_log_backward.csv` are both git-ignored: their `reason` column holds the adjudicators' own explanatory sentences, and one of
them shares a run with a source text (the project rule against committing source text keeps the whole file out, not just that cell).
`public_log` is the version without that one column, so the supplement can point to a committed file after all; every other column,
key/field/pass1/pass2/decision/kind, is unchanged.
"""
import pandas as pd


def public_log(log: pd.DataFrame) -> pd.DataFrame:
    """`log` without its `reason` column. ValueError if `log` has no `reason` column to drop."""
    if "reason" not in log.columns:
        raise ValueError("the log has no reason column to drop")
    return log.drop(columns=["reason"])
