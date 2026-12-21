"""Phase 2, Task 38 (DEV-34): the exploratory indirect-exposure sensitivity and the tier 3 basis of Table 3, two new committed outputs.

Run (NOT with -I): PYTHONPATH=src python src/25_indirect_tier3_basis.py

READS (nothing is rewritten): data/extraction/records_combined.csv (the unresolved records are set aside as the registered tables do), data/pinned/pesticide_hazard.csv, data/pinned/census_pairs.csv,
data/indirect_exposure_linkages.csv (curated, committed).
WRITES (outputs/; every registered output stays byte-identical):
  indirect_exposure_sensitivity.csv   measure, n, of, note   (exploratory, post hoc: `pem.indirect`)
  table3_tier3_basis.csv              the 35 tier 3 pesticides in Table 3's order with the hazard inputs and the tier 3 criteria each meets (`pem.tier3`)
"""
import importlib
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.combined import split_unresolved
from pem.indirect import read_linkages, sensitivity_table
from pem.tier3 import tier3_basis

ROOT = Path(__file__).resolve().parents[1]


def build(root=None, out=None) -> dict:
    """Write the two files to `out` (default <root>/outputs); returns {name: frame}. ValueError, nothing written, if an input disagrees with the rule."""
    tables = importlib.import_module("11_tables")
    root = Path(ROOT if root is None else root)
    out = Path(out) if out is not None else root / "outputs"
    inputs = tables.load_inputs(root)
    targets = tables.targets_of(inputs)
    records, _ = split_unresolved(inputs["records"])
    linkages = read_linkages(root / "data/indirect_exposure_linkages.csv")
    built = {"indirect_exposure_sensitivity": sensitivity_table(records, targets, linkages),
             "table3_tier3_basis": tier3_basis(targets, inputs["hazard"])}
    out.mkdir(parents=True, exist_ok=True)
    for name, frame in built.items():
        frame.to_csv(out / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")
    return built


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/25_indirect_tier3_basis.py")
    try:
        built = build(ROOT)
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")
    for name, frame in built.items():
        print(name)
        print(frame.drop(columns=["note"], errors="ignore").to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1:])
