"""Phase 2, Task 16, step 6: the arm's retrieval counts, computed from data/fulltext/status_backward.csv, into outputs/backward_log.csv.

Run: PYTHONPATH=src python src/14e_backward_fulltext_log.py   (after `06_fulltext.py --arm` has settled every record). One row per
`fulltext_status` and per `source` actually present, plus the number of identifiers an exact title search found. Counts are read
from the files, never typed in; `fulltext_owed_top_up` carries forward the records a later top-up still owes (see pem.armgate); the run raises if the status table does not hold exactly the arm's records, or if any record is
still retrieval_failed (the stage is not final). Rows of an earlier run (prefix `fulltext_`) are replaced.
`--topup` (Task 27, DEV-23) does the same for the top-up's kept records, from status_backward_topup.csv, into outputs/backward_topup_log.csv (pem.arms).
"""
import importlib
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem import armgate
from pem.arms import names

ROOT = Path(__file__).resolve().parents[1]
arm = importlib.import_module("14_backward_arm")


def counts(root=ROOT, arm=True):
    root, files = Path(root), names(arm)
    status = pd.read_csv(root / files.status, dtype=str, keep_default_na=False)
    records = pd.read_csv(root / files.records, dtype=str, keep_default_na=False)
    if sorted(status["key"]) != sorted(records["key"]):
        raise RuntimeError(f"status_backward.csv holds {len(status)} rows, not the arm's {len(records)} records: run "
                           "`06_fulltext.py --arm` to completion first")
    if (status["fulltext_status"] == "retrieval_failed").any():
        raise RuntimeError(f"{int((status['fulltext_status'] == 'retrieval_failed').sum())} records are retrieval_failed: a service "
                           "failed, the stage is not final; run `06_fulltext.py --arm` again")
    rows = {"fulltext_records": (len(status), None)}
    for name, n in status["fulltext_status"].value_counts().sort_index().items():
        rows[f"fulltext_status_{name}"] = (int(n), None)
    for name, n in status["source"].value_counts().sort_index().items():
        rows[f"fulltext_source_{name}"] = (int(n), None)
    path = root / files.title_resolution
    rows["fulltext_owed_top_up"] = (int(armgate.read_arm_status(root, carry_forward=True, status_file=files.status)["owed_top_up"].sum()), None)  # carried forward, not hidden
    rows["fulltext_title_resolved"] = (len(pd.read_csv(path, dtype=str)) if path.exists() else 0, None)
    control = root / files.epmc_control
    if control.exists():  # the verdict of the one control request made at the start of the run (timestamp is in that file)
        verdict = pd.read_csv(control, dtype=str, keep_default_na=False).iloc[-1]
        rows["fulltext_epmc_control_healthy"] = (int(verdict["healthy"] == "True"), None)
        if "forced" in verdict.index:  # the run was declared Europe-PMC-down by the operator (--epmc-down), whatever the control said
            rows["fulltext_epmc_declared_down"] = (int(verdict["forced"] == "True"), None)
        rows["fulltext_epmc_control_http_status"] = (int(verdict["http_status"]), None)
        rows["fulltext_epmc_control_bytes"] = (int(verdict["bytes"]), None)
    return rows


def main(argv):
    assert_pem_is_local()
    if argv not in ([], ["--topup"]):
        sys.exit("usage: python src/14e_backward_fulltext_log.py [--topup]")
    rows = counts(ROOT, "topup" if argv else True)
    if argv:
        arm.update_topup_log(ROOT, {k: n for k, (n, _) in rows.items()}, drop_prefix="fulltext_")
    else:
        arm.update_log(ROOT, rows, drop_prefix="fulltext_")
    for stage, (n, _) in rows.items():
        print(f"{n:5d}  {stage}")


if __name__ == "__main__":
    main(sys.argv[1:])
