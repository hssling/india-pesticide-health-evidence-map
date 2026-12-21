"""Task 38 (DEV-34): Fig. 1, Fig. 2 and Fig. 3 are drawn at print size (17.5 cm wide) and no text prints under 7 pt.

`pem.printaudit.audit` reads every visible text of the drawn figure and returns its printed size (fontsize x 17.5 cm / saved width). These tests hold the three figures to the rule, hold Fig. 2 to a printed
height of 23 cm, check that the committed PNGs are at least 300 dpi at the printed width, and check that the numbers in Fig. 1's boxes are still the flow's own (prisma.csv, prisma_backward.csv and the
combined counts), whatever the wording around them.
"""
import importlib
import re
from pathlib import Path

import matplotlib
import pandas as pd
import pytest

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

from pem import figures as fg  # noqa: E402
from pem import figures_combined as fc  # noqa: E402
from pem.combined import split_unresolved  # noqa: E402
from pem.printaudit import MIN_PRINTED_PT, PRINT_WIDTH_CM, PRINT_WIDTH_IN, audit, too_small  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
t11 = importlib.import_module("11_tables")


@pytest.fixture(scope="module")
def inputs():
    return t11.load_inputs(ROOT)


@pytest.fixture(scope="module")
def flow(inputs):
    return t11.flow_of(inputs)


@pytest.fixture(scope="module")
def records(inputs):
    return split_unresolved(inputs["records"])[0]


def _report(fig):
    try:
        return audit(fig, tight=False)
    finally:
        plt.close(fig)


# ---- the rule: no text under 7 pt at print width ---------------------------------------------------------------------------

def test_the_audit_measures_fontsize_times_print_scale():
    fig, ax = plt.subplots(figsize=(PRINT_WIDTH_IN * 2, 2))          # twice the print width: every text prints at half its size
    ax.text(0.5, 0.5, "hello", fontsize=12)
    r = audit(fig, tight=False)
    plt.close(fig)
    assert r["scale"] == pytest.approx(0.5) and [round(t[3], 6) for t in r["texts"] if t[0] == "hello"] == [6.0]
    assert too_small(r) and not too_small(r, minimum=6.0)


@pytest.mark.parametrize("name", ["fig1", "fig2", "fig3"])
def test_no_text_of_the_three_main_figures_prints_under_7_pt(name, flow, records, inputs):
    fig = {"fig1": lambda: fc._draw_fig1_combined(flow), "fig2": lambda: fg._draw_fig2(records),
           "fig3": lambda: fg._draw_fig3(records, t11.targets_of(inputs))}[name]()
    r = _report(fig)
    assert r["width_in"] == pytest.approx(PRINT_WIDTH_IN)             # drawn at the printed width: a text prints at the size it is set in
    assert r["texts"] and too_small(r) == [], too_small(r)[:5]
    assert min(t[3] for t in r["texts"]) >= MIN_PRINTED_PT - 1e-9


def test_fig2_prints_at_most_23_cm_tall_and_its_tier_numbers_are_bold_and_at_least_7_pt(records):
    fig = fg._draw_fig2(records)
    try:
        r = audit(fig, tight=False)
        assert r["height_cm_at_print_width"] <= 23.0
        tiers = [t for t in fig.axes[0].texts if t.get_gid() == "fig2-tier"]
        assert len(tiers) > 100
        assert all(t.get_fontweight() == "bold" and t.get_fontsize() >= 7.0 for t in tiers)
        names = [t for t in fig.axes[0].texts if t.get_gid() in ("fig2-row-label", "fig2-row-class", "fig2-row-count", "fig2-column-header")]
        assert names and all(t.get_fontsize() >= 7.0 for t in names)
        assert all(h.get_fontsize() >= 7.0 for h in fig.legends[0].get_texts())
    finally:
        plt.close(fig)


def test_fig2_row_names_do_not_run_into_the_study_counts(records):
    fig = fg._draw_fig2(records)
    try:
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        texts = fig.axes[0].texts
        labels = sorted((t for t in texts if t.get_gid() == "fig2-row-label"), key=lambda t: -t.get_position()[1])
        counts = sorted((t for t in texts if t.get_gid() == "fig2-row-count"), key=lambda t: -t.get_position()[1])
        assert len(labels) == len(counts) == 32
        for label, count in zip(labels, counts):
            assert label.get_window_extent(renderer).x1 < count.get_window_extent(renderer).x0, label.get_text()
        first_cell_x = min(p.get_x() for p in fig.axes[0].patches if p.get_gid() == "fig2-square")
        px = fig.dpi
        assert all(count.get_window_extent(renderer).x1 / px < first_cell_x for count in counts)
    finally:
        plt.close(fig)


def test_fig2_every_study_is_still_a_square_with_its_tier_and_every_class_is_named_once(records):
    d = fg.fig2_data(records)
    fig = fg._draw_fig2(records)
    try:
        ax = fig.axes[0]
        assert sum(1 for p in ax.patches if p.get_gid() == "fig2-square") == sum(len(c) for r in d["rows"] for c in r["cells"].values()) == len([t for t in ax.texts if t.get_gid() == "fig2-tier"])
        classes = [t.get_text() for t in sorted((t for t in ax.texts if t.get_gid() == "fig2-row-class"), key=lambda t: -t.get_position()[1])]
        in_data = list(dict.fromkeys(r["cls"] for r in d["rows"] if r["kind"] == "molecule"))
        assert classes == in_data == ["organochlorine", "organophosphate", "other", "pyrethroid", "triazine"]
    finally:
        plt.close(fig)


# ---- the committed PNGs ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["fig1_prisma", "fig2_evidence_map", "fig3_status_and_gap"])
def test_the_committed_png_is_at_least_300_dpi_at_17_5_cm(name):
    with Image.open(ROOT / "outputs/figures" / f"{name}.png") as im:
        assert im.size[0] / (PRINT_WIDTH_CM / 2.54) >= 300


def test_fig2_png_is_at_most_23_cm_tall_at_print_width():
    with Image.open(ROOT / "outputs/figures/fig2_evidence_map.png") as im:
        assert PRINT_WIDTH_CM * im.size[1] / im.size[0] <= 23.0


# ---- Fig. 1: the numbers are the flow's, the words are shorter ---------------------------------------------------------------

def _ints(text):
    return sorted(int(x) for x in re.findall(r"\d+", text.replace("\u00a0", " ")))


def _drawn_box_text(fig):
    return "\n".join(t.get_text() for t in fig.axes[0].texts if t.get_gid() in ("fig1-text-left", "fig1-text-right", "fig1-text-final"))


def test_fig1_boxes_hold_exactly_the_numbers_of_the_flow(flow):
    fig = fc._draw_fig1_combined(flow)
    try:
        drawn = _ints(_drawn_box_text(fig))
    finally:
        plt.close(fig)
    boxes = fc.fig1_combined_boxes(flow)
    full = "\n".join(line for part in (boxes["a"], boxes["b"]) for row in part for side in row for line in side) + "\n" + "\n".join(boxes["final"])
    assert drawn == _ints(full) and len(drawn) > 80                       # shortened wording, every count kept, none added


def test_fig1_boxes_agree_with_prisma_csv_prisma_backward_csv_and_the_combined_counts(flow):
    fig = fc._draw_fig1_combined(flow)
    try:
        text = _drawn_box_text(fig).replace("\u00a0", " ")
        text = re.sub(r"\s+", " ", text)
    finally:
        plt.close(fig)
    prisma = pd.read_csv(ROOT / "outputs/prisma.csv", dtype=str, keep_default_na=False).set_index("line")["n"]
    for line, label in (("identified_raw_total", "Total: {}"), ("identified", "Records screened (unique): {} "), ("excluded_title_abstract", "Excluded at title and abstract: {} "),
                        ("full_text_sought", "Sought at full text: {} "), ("not_obtained_text", "Full text not obtained (no text, no abstract): {} "), ("sent_to_readers", "Assessed by two readers: {} "),
                        ("included_papers", None), ("duplicates_removed", "Duplicates removed: {}")):
        if label:
            assert label.format(prisma[line]) in text + " ", line
    for reason in re.findall(r"excluded:(\w+)", "\n".join(prisma.index[prisma.index.str.startswith("excluded:")].map(lambda x: x + " "))):
        pass
    back = pd.read_csv(ROOT / "outputs/prisma_backward.csv", dtype=str, keep_default_na=False)
    arm = lambda line: sum(int(n) for n in back.loc[back["line"] == line, "n"])  # noqa: E731
    for line, label in (("references_identified", "Total: {}"), ("candidates", "Candidates after the search filter: {}"), ("screened", "References screened: {}"),
                        ("excluded_at_title_abstract", "Excluded at title and abstract: {}"), ("kept", "Sought at full text: {}"), ("assessed", "Assessed by two readers: {}")):
        assert label.format(arm(line)) in text, line
    counts = pd.read_csv(ROOT / "data/extraction/reconcile_counts_combined.csv", dtype=str).set_index("measure")["value"]
    final = (f"Included reports: {counts['included_papers']} ({counts['included_papers_registered']} from stream A, {counts['included_papers_backward']} from stream B) "
             f"Included studies: {counts['studies']} ({counts['studies_with_papers_from_both_rounds']} with reports from both streams) "
             f"Association records: {counts['records']} (main layer {counts['records_main_layer']}; biomarker layer {counts['records_biomarker_layer']})")
    assert final in text


def test_compact_lines_keeps_every_number_in_order_and_joins_reason_lines():
    lines = ["Excluded at full text: 71 (0 non-English; 3 language unknown)", "  acute poisoning: 5", "  no comparison group: 8", "  insufficient information: 1 (held pending the full methods)",
             "Assessed by two readers: 199", "  of which poisoning-flagged, read by the adjudicator: 12 (included 1, acute poisoning 4, poisoning sequelae 0, other 7)",
             "  Abstract-only papers have no open full text: extracted from the abstract, kept in the counts."]
    out = fc.compact_lines(lines)
    assert len(out) == 4 and out[1].replace("\u00a0", " ") == "  acute poisoning: 5; no comparison group: 8; insufficient information: 1 (held pending the full methods)"
    assert out[3] == "  poisoning-flagged: 12 (included 1, acute poisoning 4, sequelae 0, other 7)"
    assert _ints("\n".join(out)) == _ints("\n".join(lines))
    assert not any("Abstract-only papers" in x for x in out)
