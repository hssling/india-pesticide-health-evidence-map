"""Phase 2, step 12: Fig. 1 (PRISMA flow), Fig. 2 (evidence map) and Fig. 3 (status against the gap), as PNGs in outputs/figures/.

Run (NOT with -I): PYTHONPATH=src python src/12_figures.py

Reads the same inputs as 11_tables.py and recomputes the flow itself, so a figure is never drawn from a stale prisma.csv. A figure
can be numerically right and visually wrong: open each PNG and look at it before the result is used.
"""
import importlib
import sys
from pathlib import Path

from import_guard import assert_pem_is_local
from pem.figures import fig2_data, fig3_data, make_fig1, make_fig2, make_fig3

tables = importlib.import_module("11_tables")
ROOT = Path(__file__).resolve().parents[1]


def build(root=None, out=None) -> list:
    """Write the three figures; returns their paths. ValueError or RuntimeError, nothing written, on an inconsistent input."""
    root = Path(ROOT if root is None else root)
    out = Path(out) if out is not None else root / "outputs" / "figures"
    inputs = tables.load_inputs(root)
    tables.check_ready(inputs)
    targets, records = tables.targets_of(inputs), inputs["records"]
    flow = tables.flow_of(inputs)
    fig2_data(records), fig3_data(records, targets)      # every figure's data is built before any file is written
    return [make_fig1(flow, out / "fig1_prisma.png"), make_fig2(records, out / "fig2_evidence_map.png"),
            make_fig3(records, targets, out / "fig3_status_and_gap.png")]


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/12_figures.py")
    try:
        paths = build(ROOT)
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")
    print("\n".join(str(p) for p in paths))


if __name__ == "__main__":
    main(sys.argv[1:])
