"""The gate between the backward arm's retrieval and whatever reads it (Task 16 fix I-4).

A record whose Europe PMC (or PubMed Central) leg did not run is written with source `<service>_unavailable` and a `fulltext_status` of
abstract_only or not_obtained_text, which is the same status as an honest absence. Only the `source` column tells them apart, and an
abstract-only record is kept, extracted from its abstract and rated `not_assessable` for risk of bias: a stage that read the status
alone would count an owed record as a settled absence and inflate the study's primary measure. So a stage that consumes
data/fulltext/status_backward.csv reads it through `read_arm_status`, which REFUSES while any record is owed a top-up or failed
(`retrieval_failed`), unless the caller says `carry_forward=True`, in which case the table comes back with an `owed_top_up` column
that the caller must carry into its own output.
"""
from pathlib import Path

import pandas as pd


class ArmRetrievalOwed(RuntimeError):
    """The arm's retrieval is not settled: some record is owed a top-up run, or failed."""


def is_owed(row):
    """A record is owed if a service leg did not run (`*_unavailable`) or the look failed (`retrieval_failed`)."""
    return str(row["source"]).endswith("_unavailable") or row["fulltext_status"] == "retrieval_failed"


def read_arm_status(root, carry_forward=False, status_file="data/fulltext/status_backward.csv"):
    """data/fulltext/status_backward.csv with an `owed_top_up` column (bool). Raises ArmRetrievalOwed, naming the keys, if any record is
    owed and `carry_forward` is False. `status_file` is the top-up's own status file when the top-up round is read (pem.arms)."""
    table = pd.read_csv(Path(root) / status_file, dtype=str, keep_default_na=False)
    table["owed_top_up"] = [is_owed(row) for _, row in table.iterrows()]
    owed = list(table.loc[table["owed_top_up"], "key"])
    if owed and not carry_forward:
        raise ArmRetrievalOwed(f"{len(owed)} arm records are owed a top-up retrieval (source `*_unavailable` or retrieval_failed), "
                               f"e.g. {owed[:3]}: they are not settled absences. Run `06_fulltext.py --arm` once the service is back, "
                               "or read with carry_forward=True and carry the `owed_top_up` flag into the output")
    return table
