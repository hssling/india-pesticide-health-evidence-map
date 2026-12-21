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
import re
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

from pem.figures import FIG1_SECTIONS, INK, MUTED, PRINT_DPI, PRINT_WIDTH_IN, _n, _save, fig1_boxes, plain_name  # noqa: E402

STREAMS = ("A. Identification of studies via databases, registers and hand search (the registered round)",
           "B. Identification of studies via other methods: citation searching of the included papers")
# The footnote is journal-ready (DEV-32): it names no internal file or deviation number, it says in words that the counts follow the registered protocol and its logged deviations.
FIG1_FOOTNOTE = ("Counts are reports or papers except where studies are named. Language was never a reason for exclusion; the language counts are descriptive and begin at the unique records, "
                 "because language was not stored for records removed as duplicates. All counts follow the registered protocol and the deviations logged against it.")
ARM_FOOTNOTE = ("Stream B ran in two rounds, a first search and a top-up; its counts are the two added, and its logs store no language. Papers once held for the author's decision are counted "
                "where the answer placed them, except one, held and excluded provisionally as insufficient information until its full methods can be read.")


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
    return _save(_draw_fig1_combined(flow), path, tight=False, dpi=PRINT_DPI)


# DEV-34 (21 Dec 2026): Fig. 1 is DRAWN AT PRINT SIZE (17.5 cm wide, one data unit = one inch, every text at least 7 pt) with shorter wording in the boxes; the manuscript's legend carries
# the explanations. Every count, every box and every arrow is unchanged: `compact_lines` only rewords a line (keeping its numbers in their order), drops the abstract-only paragraph and joins the
# reason lines of a removal box into one wrapped line.
_REWORD = [(re.compile(r"^  of which screened on the title alone \(no abstract held\): (\d+)$"), r"  title only, no abstract: \1"),
           (re.compile(r"^  of which both passes excluded and one named poisoning, so the adjudicator read them: (\d+) \(kept for full text (\d+), exclusion confirmed (\d+)\)$"),
            r"  poisoning flag, read by the adjudicator: \1 (kept \2, excluded \3)"),
           (re.compile(r"^  of which the retraction check could not reach a service(?: \(no identifier\))?: (\d+) \(not treated as retracted\)$"), r"  retraction check not possible: \1"),
           (re.compile(r"^  of which poisoning-flagged, read by the adjudicator: (\d+) \(included (\d+), acute poisoning (\d+), poisoning sequelae (\d+), other (\d+)\)$"),
            r"  poisoning-flagged: \1 (included \2, acute poisoning \3, sequelae \4, other \5)"),
           (re.compile(r"^References identified by citation searching \(unique within each round\)$"), "References found by citation searching (unique per round)")]
_REASON = re.compile(r"^  (?P<reason>[^:]+): (?P<n>\d+)(?P<tail> \(.*\))?$")
NBSP = "\u00a0"


def compact_lines(lines) -> list:
    """The lines of one box as Fig. 1 draws them: reworded (`_REWORD`), without the abstract-only paragraph (it has no number), and with the run of reason lines under a heading ("  reason: n")
    joined into one line "  reason: n; reason: n" (a reason is never split across two drawn lines: its words are tied with no-break spaces). The numbers of the result are those of `lines`, in the same order."""
    out, reasons = [], []
    under_heading = False                                                    # the run of "  reason: n" lines directly under a heading that counts removed or excluded papers

    def flush():
        if reasons:
            out.append("  " + "; ".join(reasons))
            reasons.clear()
    for line in lines:
        if line.startswith("  Abstract-only papers have no open full text"):
            continue
        for pattern, repl in _REWORD:
            if pattern.match(line):
                line = pattern.sub(repl, line)
                break
        m = _REASON.match(line)
        if m and under_heading:
            reasons.append(m["reason"].replace(" ", NBSP) + ":" + NBSP + m["n"] + (m["tail"] or ""))
            continue
        flush()
        out.append(line)
        under_heading = line.startswith(("Excluded at full text", "Removed before screening"))
    flush()
    return out


def fig1_drawn_boxes(flow: pd.DataFrame) -> dict:
    """`fig1_combined_boxes` with every box passed through `compact_lines` (what the drawing shows); the final box is not compacted."""
    boxes = fig1_combined_boxes(flow)
    return {"a": [(compact_lines(left), compact_lines(right)) for left, right in boxes["a"]], "b": [(compact_lines(left), compact_lines(right)) for left, right in boxes["b"]], "final": boxes["final"]}


def _wrap_to_width(lines, width_in, fontsize, renderer, indent="  ") -> list:
    """Greedy word wrap by the measured width of the text in the figure's own font (so a line never runs out of its box); a continuation line is indented by `indent`."""
    from matplotlib.font_manager import FontProperties
    prop = FontProperties(size=fontsize)

    def width(text):
        return renderer.get_text_width_height_descent(text.replace(NBSP, " "), prop, ismath=False)[0] / renderer.dpi
    out = []
    for line in lines:
        words, cur = line.split(" "), ""
        lead = ""
        if line.startswith("  "):
            lead = "  "
            words = line[2:].split(" ")
        cur = lead
        first = True
        for w in words:
            trial = cur + ("" if cur.strip() == "" else " ") + w
            if width(trial) <= width_in or cur.strip() == "":
                cur = trial
            else:
                out.append(cur)
                cur = indent + w
        out.append(cur)
    return out


def _centred_block(ax, renderer, lines, box_x, box_y, box_w, box_h, fontsize, linespacing, gid):
    """DEV-35: a box's text as one block centred in its box, vertically and horizontally; the lines keep their left edge (and their indents) inside the block, so the list structure survives."""
    from matplotlib.font_manager import FontProperties
    prop = FontProperties(size=fontsize)
    widest = max(renderer.get_text_width_height_descent(s.replace(NBSP, " "), prop, ismath=False)[0] for s in lines) / renderer.dpi
    return ax.text(box_x + max((box_w - widest) / 2, 0.04), box_y + box_h / 2, "\n".join(lines), va="center", ha="left", fontsize=fontsize, color=INK, linespacing=linespacing, gid=gid)


def _draw_fig1_combined(flow: pd.DataFrame):
    """Fig. 1, two streams and the one included box, as a matplotlib figure drawn at print size (see the note above; see the module docstring for the `gid`s)."""
    boxes = fig1_drawn_boxes(flow)
    width = PRINT_WIDTH_IN
    body, final_pt, title_pt, section_pt, foot_pt = 7.2, 7.6, 8.0, 7.0, 7.0
    line_h, pad, gap, min_h = body * 1.17 / 72, 0.05, 0.14, 0.68        # min_h: tall enough for the rotated stage name beside the row
    lx, w, between = 0.46, 2.95, 0.38
    rx = lx + w + between
    gutter, sec_x = 0.31, 0.15
    fig = plt.figure(figsize=(width, 10))                            # height is set once the text is laid out
    renderer = fig.canvas.get_renderer()
    inner = w - 0.16
    prepared = [[(_wrap_to_width(left, inner, body, renderer), _wrap_to_width(right, inner, body, renderer)) for left, right in boxes[s]] for s in ("a", "b")]
    final_lines = _wrap_to_width(boxes["final"], rx + w - lx - 0.16, final_pt, renderer)
    heights = [[max(max(len(pl), len(pr)) * line_h + 2 * pad, min_h) for pl, pr in stream] for stream in prepared]
    final_h = len(final_lines) * (final_pt * 1.22 / 72) + 2 * pad + 0.02
    foot_lines = _wrap_to_width([FIG1_FOOTNOTE], width - 0.2, foot_pt, renderer, indent="") + _wrap_to_width([ARM_FOOTNOTE], width - 0.2, foot_pt, renderer, indent="")
    foot_h = len(foot_lines) * (foot_pt * 1.22 / 72) + 0.12
    head_h = 0.26
    total = sum(map(sum, heights)) + gap * (sum(len(h) for h in heights) + 1) + 2 * head_h + final_h + foot_h + 0.1
    fig.set_size_inches(width, total)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, width)
    ax.set_ylim(0, total)
    ax.axis("off")
    y = total - 0.06
    last_bottom, bottoms = None, []
    for stream, rows, hs, title in zip(("a", "b"), prepared, heights, STREAMS):
        ax.text(lx, y, title, va="top", ha="left", fontsize=title_pt, color=INK, weight="bold", gid="fig1-stream")
        y -= head_h
        prev_bottom = None
        for (pl, pr), h, section in zip(rows, hs, FIG1_SECTIONS[:4]):
            ax.add_patch(FancyBboxPatch((lx, y - h), w, h, boxstyle="round,pad=0,rounding_size=0.04", fc="#f4f6f8", ec=INK, lw=0.7, gid="fig1-box-left"))
            _centred_block(ax, renderer, pl, lx, y - h, w, h, body, 1.17, "fig1-text-left")
            if pr:
                ax.add_patch(FancyBboxPatch((rx, y - h), w, h, boxstyle="round,pad=0,rounding_size=0.04", fc="#ffffff", ec=MUTED, lw=0.7, gid="fig1-box-right"))
                _centred_block(ax, renderer, pr, rx, y - h, w, h, body, 1.17, "fig1-text-right")
                ax.annotate("", xy=(rx, y - h / 2), xytext=(lx + w, y - h / 2), arrowprops={"arrowstyle": "-|>", "color": INK, "lw": 0.7, "mutation_scale": 7}, gid="fig1-arrow-removal")
            if prev_bottom is not None:
                ax.annotate("", xy=(lx + w / 2, y), xytext=(lx + w / 2, prev_bottom), arrowprops={"arrowstyle": "-|>", "color": INK, "lw": 0.7, "mutation_scale": 7}, gid="fig1-arrow-flow")
            ax.text(sec_x, y - h / 2, section, rotation=90, va="center", ha="center", fontsize=section_pt, color=MUTED, gid="fig1-section")
            prev_bottom = y - h
            y -= h + gap
        bottoms.append((prev_bottom, hs[-1]))
        last_bottom = prev_bottom
    # the included box, fed from the assessment box of each stream
    ax.add_patch(FancyBboxPatch((lx, y - final_h), rx + w - lx, final_h, boxstyle="round,pad=0,rounding_size=0.04", fc="#eaf1fb", ec=INK, lw=1.0, gid="fig1-box-final"))
    _centred_block(ax, renderer, final_lines, lx, y - final_h, rx + w - lx, final_h, final_pt, 1.22, "fig1-text-final")
    ax.annotate("", xy=(lx + w / 2, y), xytext=(lx + w / 2, last_bottom), arrowprops={"arrowstyle": "-|>", "color": INK, "lw": 0.7, "mutation_scale": 7}, gid="fig1-arrow-final")
    a_bottom, a_h = bottoms[0]
    a_mid = a_bottom + a_h / 2                           # the middle of stream A's assessment box
    ax.plot([lx, gutter], [a_mid, a_mid], color=INK, lw=0.7, gid="fig1-arrow-final")
    ax.plot([gutter, gutter], [a_mid, y - final_h / 2], color=INK, lw=0.7, gid="fig1-arrow-final")
    ax.annotate("", xy=(lx, y - final_h / 2), xytext=(gutter, y - final_h / 2), arrowprops={"arrowstyle": "-|>", "color": INK, "lw": 0.7, "mutation_scale": 7}, gid="fig1-arrow-final")
    ax.text(0.1, 0.06, "\n".join(foot_lines), fontsize=foot_pt, color=MUTED, ha="left", va="bottom", linespacing=1.22, gid="fig1-footnote")
    return fig
