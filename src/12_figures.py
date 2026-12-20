"""Phase 2, step 12: Fig. 1 (PRISMA flow), Fig. 2 (evidence map) and Fig. 3 (status against the gap), as PNGs in outputs/figures/.

Run (NOT with -I): PYTHONPATH=src python src/12_figures.py              the COMBINED evidence set (DEV-27)
                   PYTHONPATH=src python src/12_figures.py --registered  the registered round alone (the reading of Task 12)

Reads the same inputs as 11_tables.py and recomputes the flow itself, so a figure is never drawn from a stale prisma.csv. A figure
can be numerically right and visually wrong: open each PNG and look at it before the result is used.

COMBINED: Fig. 1 has two streams, the registered round's flow and the citation-searching arm's, feeding the one included box (154 reports / 139 studies /
298 records; `pem.figures_combined`); Fig. 2 and Fig. 3 are drawn over the combined records (the 3 unresolved biomarker records are not main-layer records and are
not in either figure; `pem.combined.split_unresolved`). The registered flow keeps `pem.figures.make_fig1`.
"""
import importlib
import sys
from pathlib import Path

from import_guard import assert_pem_is_local
from pem.combined import split_unresolved
from pem.figures import fig2_data, fig3_data, make_fig1, make_fig2, make_fig3
from pem.figures_combined import fig1_combined_boxes, make_fig1_combined

tables = importlib.import_module("11_tables")
ROOT = Path(__file__).resolve().parents[1]


def build(root=None, out=None, registered=False) -> list:
    """Write the three figures; returns their paths. ValueError or RuntimeError, nothing written, on an inconsistent input."""
    root = Path(ROOT if root is None else root)
    out = Path(out) if out is not None else root / "outputs" / "figures"
    inputs = tables.load_inputs(root, registered=registered)
    tables.check_ready(inputs)
    targets = tables.targets_of(inputs)
    records, _ = split_unresolved(inputs["records"])
    flow = tables.flow_of(inputs)
    fig2_data(records), fig3_data(records, targets)      # every figure's data is built before any file is written
    if registered:
        fig1 = make_fig1(flow, out / "fig1_prisma.png")
    else:
        fig1_combined_boxes(flow)
        fig1 = make_fig1_combined(flow, out / "fig1_prisma.png")
    return [fig1, make_fig2(records, out / "fig2_evidence_map.png"), make_fig3(records, targets, out / "fig3_status_and_gap.png")]


def main(argv):
    assert_pem_is_local()
    if argv not in ([], ["--registered"]):
        sys.exit("usage: PYTHONPATH=src python src/12_figures.py [--registered]")
    try:
        paths = build(ROOT, registered=bool(argv))
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")
    print("\n".join(str(p) for p in paths))


if __name__ == "__main__":
    main(sys.argv[1:])
