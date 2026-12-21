"""Fig. 1 of the combined evidence set (Task 31, DEV-27): the PRISMA 2020 flow with a second stream, "identification via other methods" (citation searching).

`pem.figures.make_fig1` draws the registered round's flow and ends in the registered included box; it is not changed. This module draws the two streams one under the other, both
feeding the SAME included box (the combined numbers):

    A. databases, registers and hand search     identification, screening, retrieval, assessment   (the five boxes of `pem.figures.fig1_boxes`, less its included box)
    B. citation searching                       identification, screening, retrieval, assessment   (the arm's lines, `pem.prismacombined.arm_flow`)
    the included box                            reports, studies and records of both streams       (`pem.prismacombined.combined_lines`)

Every number is read from the flow table (`pem.prismacombined.combined_flow`); nothing is typed here. `fig1_combined_boxes` is the data function (tested apart from the drawing); `_draw_fig1_combined`
returns the matplotlib figure with its parts tagged (`gid`): fig1-box-left / fig1-box-right / fig1-box-final, fig1-text-left / -right / -final, fig1-section, fig1-stream, fig1-arrow-removal,
fig1-arrow-flow, fig1-arrow-final, fig1-footnote. The stream of the arm has no language counts (the arm's log does not store language), which the footnote says.
"""
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

from pem.figures import FIG1_SECTIONS, INK, MUTED, _n, _save, fig1_boxes, plain_name  # noqa: E402

STREAMS = ("A. Identification of studies via databases, registers and hand search (the registered round)",
           "B. Identification of studies via other methods: citation searching of the included papers")
# The footnote is journal-ready (DEV-32): it names no internal file or deviation number, it says in words that the counts follow the registered protocol and its logged deviations.
FIG1_FOOTNOTE = ("Counts are reports or papers except where studies are named. Language is never a reason for exclusion: non-English and language-unknown counts are descriptive and are "
                 "given from the unique records onwards; the raw per-search counts and the duplicates removed carry none, because language was not stored for records removed as "
                 "duplicates. All counts follow the registered protocol and the deviations logged against it.")
ARM_FOOTNOTE = ("Stream B ran in two rounds, the first and a top-up of later-found citations; its numbers are the two rounds added. Its records carry no language counts (the citation "
                "log does not store language). The papers once held for the author's decision were answered by the author and each is counted where the answer put it, except one: it is held, excluded provisionally as insufficient information, until its full methods can be read.")


def _arm(flow: pd.DataFrame, line: str) -> int:
    return int(_n(flow, line)["n"])


def _arm_excluded(flow: pd.DataFrame) -> list:
    """The arm's `arm_excluded:<reason>` lines as "  reason: n" (with the file's own note where it has one, for the provisional holds)."""
    out = []
    for r in flow.itertuples():
        if str(r.line).startswith("arm_excluded:"):
            held = " (held pending the full methods)" if "provisional" in str(r.note) else ""
            out.append(f"  {plain_name(r.line.split(':', 1)[1])}: {int(r.n)}{held}")
    return out


def _arm_removed(flow: pd.DataFrame) -> list:
    """The arm's `arm_removed:<reason>` lines as "  reason: n" (final review I-1: PRISMA 2020's "records removed before screening")."""
    return [f"  {plain_name(r.line.split(':', 1)[1])}: {int(r.n)}" for r in flow.itertuples() if str(r.line).startswith("arm_removed:")]


def fig1_combined_boxes(flow: pd.DataFrame) -> dict:
    """{"a": the registered stream's four rows, "b": the arm's four rows, "final": the included box's lines}; a row is (left box lines, right box lines), top to bottom.
    ValueError if a line the diagram needs is missing. The stream-A rows are `pem.figures.fig1_boxes`' first four rows, so stream A reads as the registered figure does."""
    rows_a = fig1_boxes(flow, plain=True)[:4]
    provisional = flow.loc[flow["line"] == "excluded_full_text_provisional"]
    if not provisional.empty and int(provisional["n"].iloc[0]):
        rows_a[3][1].append(f"  of the excluded at full text, held for the author (provisional): {int(provisional['n'].iloc[0])}")
    a = lambda line: _arm(flow, line)  # noqa: E731
    ident = ["References identified by citation searching (unique within each round)", f"Total: {a('arm_references_identified')}",
             f"Candidates after the search filter: {a('arm_candidates')}"]
    removed = [f"Removed before screening (PRISMA 2020): {a('arm_removed_before_screening')}", *_arm_removed(flow)]
    screened = [f"References screened: {a('arm_screened')}"]
    screened_out = [f"Duplicate references removed (key duplicates): {a('arm_duplicates_removed')}", f"Excluded at title and abstract: {a('arm_excluded_at_title_abstract')}"]
    sought = [f"Sought at full text: {a('arm_kept')}"]
    unreachable = flow.loc[flow["line"] == "arm_retraction_check_unreachable"]
    if not unreachable.empty and int(unreachable["n"].iloc[0]):
        sought.append(f"  of which the retraction check could not reach a service (no identifier): {int(unreachable['n'].iloc[0])} (not treated as retracted)")
    not_got = [f"Full text not obtained (no text, no abstract): {a('arm_fulltext_not_obtained')}"]
    sent = [f"Assessed by two readers: {a('arm_assessed')}", f"  open full text: {a('arm_fulltext_full')}", f"  abstract only (kept): {a('arm_fulltext_abstract_only')}"]
    out = [f"Retracted: {a('arm_retracted')}", f"Excluded at full text: {sum(int(r.n) for r in flow.itertuples() if str(r.line).startswith('arm_excluded:'))}", *_arm_excluded(flow)]
    arm = [(ident, removed), (screened, screened_out), (sought, not_got), (sent, out)]
    final = ["Included in the evidence map (both streams)", f"Included reports: {_arm(flow, 'combined_included_papers')} "
             f"({_arm(flow, 'included_papers')} from stream A, {a('arm_included_papers')} from stream B)",
             f"Included studies: {_arm(flow, 'combined_included_studies')} ({_arm(flow, 'combined_studies_with_papers_from_both_rounds')} with reports from both streams)",
             f"Association records: {_arm(flow, 'combined_included_records')} (main layer {_arm(flow, 'combined_included_records_main_layer')}; "
             f"biomarker layer {_arm(flow, 'combined_included_records_biomarker_layer')})"]
    return {"a": rows_a, "b": arm, "final": final}


def make_fig1_combined(flow: pd.DataFrame, path) -> Path:
    return _save(_draw_fig1_combined(flow), path)


def _wrap(lines, width):
    return [w for t in lines for w in (textwrap.wrap(t, width, subsequent_indent="  ", break_on_hyphens=False) or [""])]


def _draw_fig1_combined(flow: pd.DataFrame):
    """Fig. 1, two streams and the one included box, as a matplotlib figure (see the module docstring for the `gid`s)."""
    boxes = fig1_combined_boxes(flow)
    wrap, line_h, pad, gap = 58, 0.19, 0.12, 0.42
    prepared = [[(_wrap(left, wrap), _wrap(right, wrap)) for left, right in boxes[s]] for s in ("a", "b")]
    final_lines = _wrap(boxes["final"], 112)
    min_h = 1.2                                          # tall enough for the rotated stage name beside the row (a short row would let two names overlap)
    heights = [[max(max(len(pl), len(pr)) * line_h + 2 * pad, min_h) for pl, pr in stream] for stream in prepared]
    final_h = len(final_lines) * line_h + 2 * pad
    foot_lines = textwrap.wrap(FIG1_FOOTNOTE, 150, break_on_hyphens=False) + textwrap.wrap(ARM_FOOTNOTE, 150, break_on_hyphens=False)
    head_h = 0.5
    total = sum(map(sum, heights)) + gap * (sum(len(h) for h in heights) + 1) + 2 * head_h + final_h + 0.7 + 0.17 * len(foot_lines)
    fig, ax = plt.subplots(figsize=(11.5, total))
    ax.set_xlim(0, 11.5)
    ax.set_ylim(0, total)
    ax.axis("off")
    lx, rx, w = 1.2, 6.5, 4.8
    gutter = 0.8                                        # the elbow of the arrow from stream A to the included box runs here
    y = total - 0.3
    last_bottom, bottoms = None, []
    for stream, rows, hs, title in zip(("a", "b"), prepared, heights, STREAMS):
        ax.text(lx, y, title, va="top", ha="left", fontsize=10, color=INK, weight="bold", gid="fig1-stream")
        y -= head_h
        prev_bottom = None
        for (pl, pr), h, section in zip(rows, hs, FIG1_SECTIONS[:4]):
            ax.add_patch(FancyBboxPatch((lx, y - h), w, h, boxstyle="round,pad=0,rounding_size=0.05", fc="#f4f6f8", ec=INK, lw=0.9, gid="fig1-box-left"))
            ax.text(lx + 0.1, y - pad, "\n".join(pl), va="top", ha="left", fontsize=8.2, color=INK, linespacing=1.25, gid="fig1-text-left")
            if pr:
                ax.add_patch(FancyBboxPatch((rx, y - h), w, h, boxstyle="round,pad=0,rounding_size=0.05", fc="#ffffff", ec=MUTED, lw=0.9, gid="fig1-box-right"))
                ax.text(rx + 0.1, y - pad, "\n".join(pr), va="top", ha="left", fontsize=8.2, color=INK, linespacing=1.25, gid="fig1-text-right")
                ax.annotate("", xy=(rx, y - h / 2), xytext=(lx + w, y - h / 2), arrowprops={"arrowstyle": "-|>", "color": INK, "lw": 0.9}, gid="fig1-arrow-removal")
            if prev_bottom is not None:
                ax.annotate("", xy=(lx + w / 2, y), xytext=(lx + w / 2, prev_bottom), arrowprops={"arrowstyle": "-|>", "color": INK, "lw": 0.9}, gid="fig1-arrow-flow")
            ax.text(0.5, y - h / 2, section, rotation=90, va="center", ha="center", fontsize=9, color=MUTED, weight="bold", gid="fig1-section")
            prev_bottom = y - h
            y -= h + gap
        bottoms.append((prev_bottom, hs[-1]))
        last_bottom = prev_bottom
    # the included box, fed from the assessment box of each stream
    ax.add_patch(FancyBboxPatch((lx, y - final_h), 2 * w + (rx - lx - w), final_h, boxstyle="round,pad=0,rounding_size=0.05", fc="#eaf1fb", ec=INK, lw=1.3, gid="fig1-box-final"))
    ax.text(lx + 0.1, y - pad, "\n".join(final_lines), va="top", ha="left", fontsize=8.6, color=INK, linespacing=1.25, gid="fig1-text-final")
    ax.annotate("", xy=(lx + w / 2, y), xytext=(lx + w / 2, last_bottom), arrowprops={"arrowstyle": "-|>", "color": INK, "lw": 0.9}, gid="fig1-arrow-final")
    a_bottom, a_h = bottoms[0]
    a_mid = a_bottom + a_h / 2                           # the middle of stream A's assessment box
    ax.plot([lx, gutter], [a_mid, a_mid], color=INK, lw=0.9, gid="fig1-arrow-final")
    ax.plot([gutter, gutter], [a_mid, y - final_h / 2], color=INK, lw=0.9, gid="fig1-arrow-final")
    ax.annotate("", xy=(lx, y - final_h / 2), xytext=(gutter, y - final_h / 2), arrowprops={"arrowstyle": "-|>", "color": INK, "lw": 0.9}, gid="fig1-arrow-final")
    ax.text(0.2, 0.3, "\n".join(foot_lines), fontsize=7.8, color=MUTED, ha="left", va="bottom", gid="fig1-footnote")
    return fig
