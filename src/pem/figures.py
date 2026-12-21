"""The three figures: Fig. 1 (PRISMA flow), Fig. 2 (evidence map) and Fig. 3 (evidence by register status against the gap).

Each figure has a DATA function (`fig1_boxes`, `fig2_data`, `fig3_data`) that is tested apart from the drawing, and a builder
(`make_fig1`, `make_fig2`, `make_fig3`) that writes a PNG. A chart can be numerically right and visually wrong, so the PNGs are
opened and looked at before a result is used (docs: "Figures are inspected before the final version").

Colour. Direction of the reported association uses the validated reference palette's blue and orange for the two poles and a
neutral grey for no difference; "mixed" is hatched and "not reported" is empty, so no direction relies on colour alone. The
risk-of-bias tier is printed inside each mark, so it is read as a number, not a shade. Blue, orange and grey mean a DIRECTION and
nothing else: Fig. 3 (counts and shares of studies) is drawn in purples, so one colour never means two things in one paper.

What is drawn is tested, not only the data behind it: each `_draw_fig*` returns the matplotlib figure with its texts and patches
tagged (`gid`), and the tests read the label strings and the geometry from it.
"""
import math
import re
import textwrap
from pathlib import Path

import matplotlib
import matplotlib.ticker  # noqa: F401

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle  # noqa: E402

from pem.evidence import OUTCOME_GROUPS  # noqa: E402
from pem.linkage import FIG3_GROUPS, _main_individual, _records, no_study_share, status_shares  # noqa: E402
from pem.names import class_of  # noqa: E402

INK, MUTED, GRID = "#191919", "#666666", "#d9d9d9"
BLUE, ORANGE, GREY = "#257de0", "#f47230", "#b8b8b8"            # direction of an association (Fig. 2), nothing else
PURPLE_DARK, PURPLE_MID, PURPLE_LIGHT = "#4a2c7a", "#9a82c2", "#cbbbe6"   # counts and shares of studies (Fig. 3)
DIRECTION_STYLE = {            # fill, hatch, edge colour, text colour
    "positive": (ORANGE, None, INK, INK), "inverse": (BLUE, None, INK, "#ffffff"), "null": (GREY, None, INK, INK),
    "mixed": ("#ffffff", "////", INK, INK), "records_differ": ("#ffffff", "////", INK, INK),
    "not_reported": ("#ffffff", None, MUTED, MUTED)}
DIRECTION_LEGEND = [("positive", "Higher in the exposed (positive)"), ("inverse", "Lower in the exposed (inverse)"),
                    ("null", "No difference (null)"), ("mixed", "Mixed, or records of one study differ"),
                    ("not_reported", "Direction not reported")]
OUTCOME_LABELS = {"haem_cancer": "Haematological\ncancer", "breast_cancer": "Breast\ncancer", "other_solid_cancer": "Other solid\ncancer",
                  "childhood_cancer": "Childhood\ncancer", "parkinson": "Parkinson's\ndisease", "dementia_cognitive": "Dementia,\ncognition",
                  "mnd": "Motor neurone\ndisease", "neuropathy": "Peripheral\nneuropathy", "neurodevelopment": "Neuro-\ndevelopment",
                  "adult_function": "Adult neuro-\nlogical function"}
GROUP_LABELS = {"registered": "Registered", "banned_or_withdrawn": "Banned or withdrawn",
                "refused_or_never_registered": "Refused or never registered", "class_only": "Class only, no molecule",
                "unspecified": "Unspecified pesticides"}
CANCER_GROUPS = ("haem_cancer", "breast_cancer", "other_solid_cancer", "childhood_cancer")   # the cancer half of Fig. 2's columns
if tuple(OUTCOME_GROUPS[:len(CANCER_GROUPS)]) != CANCER_GROUPS:          # the divider is drawn after this many columns
    raise ImportError("OUTCOME_GROUPS no longer starts with the cancer groups: Fig. 2's cancer/neurological divider would be misplaced")
DPI = 200


# ---- Fig. 3 ------------------------------------------------------------------------------------------------------------

def fig3_data(records: pd.DataFrame, targets: pd.DataFrame) -> dict:
    """{"groups": {group: studies}, "share_tier3": (no study, targets), "share_tier2": (...)}.

    The two halves use one population, main-layer individual-level studies, so ecological studies are in neither. The shares
    are the (number, of) pairs `pem.linkage.no_study_share` returns, not ratios: the denominator is part of the finding."""
    shares = status_shares(records)
    return {"groups": dict(zip(shares["fig3_group"], (int(n) for n in shares["n_studies"]))),
            "share_tier3": no_study_share(records, targets, "3"), "share_tier2": no_study_share(records, targets, "2")}


def make_fig3(records: pd.DataFrame, targets: pd.DataFrame, path) -> Path:
    return _save(_draw_fig3(records, targets), path, tight=False, dpi=PRINT_DPI)


def _draw_fig3(records: pd.DataFrame, targets: pd.DataFrame):
    """Fig. 3 as a matplotlib figure, drawn at print size (DEV-34: 17.5 cm wide, every text at least 7 pt). Left bars (`gid` fig3-left-bar) are the status counts; right bars are the tier shares:
    the segment `fig3-no-study` is the share with no study, `fig3-has-study` the rest, and the label beside each bar
    (`fig3-share-label`) is "k of n" with its denominator, never a bare percentage."""
    data = fig3_data(records, targets)
    width, height = PRINT_WIDTH_IN, 3.4
    pt, small, title_pt = 7.5, 7.0, 8.0
    fig = plt.figure(figsize=(width, height))
    to_frac = lambda x0, y0, w, h: [x0 / width, y0 / height, w / width, h / height]  # noqa: E731    inches to figure fractions
    left = fig.add_axes(to_frac(1.62, 0.98, 1.15, 1.75))
    right = fig.add_axes(to_frac(3.98, 0.98, 2.8, 1.75))
    names = [GROUP_LABELS[g] for g in FIG3_GROUPS]
    counts = [data["groups"][g] for g in FIG3_GROUPS]
    ypos = list(range(len(names)))[::-1]
    for patch in left.barh(ypos, counts, color=PURPLE_MID, height=0.55):
        patch.set_gid("fig3-left-bar")
    top = max(max(counts), 1)
    for y, c in zip(ypos, counts):
        left.text(c + top * 0.03, y, str(c), va="center", ha="left", color=INK, fontsize=pt, gid="fig3-left-count")
    left.set_yticks(ypos, names, fontsize=pt)
    left.set_xlim(0, top * 1.25)
    left.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(nbins=4, integer=True))
    left.tick_params(axis="x", labelsize=pt)
    left.set_xlabel("Studies (a study counts once in\neach group it falls in)", fontsize=small, color=MUTED)
    left.set_title("A. Where the Indian evidence sits,\nby the register status of what was studied", fontsize=title_pt, loc="left", color=INK, x=-1.37)
    right_rows = [("Tier 3 pesticides\n(the main list)", data["share_tier3"]), ("Tier 2 pesticides\n(supplement)", data["share_tier2"])]
    for y, (label, (none, total)) in zip((1, 0), right_rows):
        share = none / total if total else 0.0          # the bar shows the share; the label keeps the numerator and the denominator
        right.barh(y, 1 - share, color=PURPLE_LIGHT, height=0.5, gid="fig3-has-study")
        right.barh(y, share, left=1 - share, color=PURPLE_DARK, height=0.5, gid="fig3-no-study")
        pct = f"{100 * share:.0f}%" if total else "n/a"
        right.text(1.05, y, f"{none} of {total}\nhave no study ({pct})\n{total - none} have at least one", va="center", ha="left",
                   fontsize=pt, color=INK, gid="fig3-share-label")
        if total - none >= 0.12 * total:
            right.text((1 - share) / 2, y, f"{total - none}", va="center", ha="center", fontsize=pt, color=INK, gid="fig3-in-bar-count")
    right.set_yticks([1, 0], [r[0] for r in right_rows], fontsize=pt)
    right.set_xlim(0, 1.75)
    right.set_xticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"], fontsize=pt)
    right.set_ylim(-0.6, 1.9)
    right.set_xlabel("Share of the pesticides in the tier\n(counts beside the bars)", fontsize=small, color=MUTED, x=0.29)
    right.set_title("B. Gap-list pesticides with no included study\n(main layer, individual level, molecule level)", fontsize=title_pt, loc="left", color=INK)
    right.legend(handles=[Patch(color=PURPLE_DARK, label="No study"), Patch(color=PURPLE_LIGHT, label="At least one study")], loc="upper right",
                 frameon=False, fontsize=pt, bbox_to_anchor=(1.0, 1.0), handlelength=1.2)
    right.spines["bottom"].set_bounds(0, 1)
    for ax in (left, right):
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=INK)
    fig.text(0.01, 0.05 / height, textwrap.fill("Ecological, class-only and biomarker studies are not counted as a study of a molecule in panel B. "
                                                "An absence of studies is a gap in knowledge, not evidence of safety.", 125), fontsize=small, color=MUTED, va="bottom")
    return fig


# ---- Fig. 2 ------------------------------------------------------------------------------------------------------------

def _row_label(level, active, cls):
    if level == "molecule":
        return active
    return f"{cls} (class only)" if level == "class" else "pesticides, unspecified"


ACRONYM_NAMES = frozenset({"hch", "ddt", "dde", "ddd", "epn", "tca", "mcpa", "2,4-d", "2,4,5-t"})     # molecule names that are acronyms or letter-coded: drawn in capitals


def display_name(label: str) -> str:
    """A row label of Fig. 2 as drawn (DEV-32): acronym-style molecule names in capitals (HCH, DDT, 2,4-D), every other label in sentence case (first letter after any
    leading locants capital). Display only: `fig2_data` keeps the lower-case labels the tables and tests read."""
    if label.lower() in ACRONYM_NAMES:
        return label.upper()
    i = re.match(r"[\d,\-\s]*", label).end()
    return label[:i] + label[i:i + 1].upper() + label[i + 1:]


def fig2_data(records: pd.DataFrame) -> dict:
    """The evidence map's cells: rows (a molecule, a class-only entry, or unspecified pesticides) by main-layer outcome group.

    A cell lists STUDIES, one entry per study with its risk-of-bias tier (the primary report's, where reports differ) and a
    direction: the direction of its records in that cell if they agree, "records_differ" if they do not. No direction is
    derived for a study from several differing records (plan, Table 2). Ecological studies are left out and counted."""
    records = records.reset_index(drop=True)
    _records(records)
    main = records[records["layer"].eq("main")]
    if main.empty:
        raise ValueError("no main-layer records to map")
    individual = main[~main["design_group"].eq("ecological")]
    n_eco = int(main.loc[main["design_group"].eq("ecological"), "study_id"].nunique())
    columns = list(OUTCOME_GROUPS)
    rows = []
    for (level, active, cls), part in individual.groupby(["level", "active", "cls"], sort=False):
        cells = {}
        for group, cell in part.groupby("outcome_group"):
            entries = []
            for study, srecs in cell.groupby("study_id", sort=True):
                directions = set(srecs["direction"])
                primary = srecs.assign(_p=srecs["paper"].ne(srecs["primary_paper"])).sort_values("_p", kind="stable")
                entries.append({"study_id": study, "direction": directions.pop() if len(directions) == 1 else "records_differ",
                                "rob": primary["rob_tier"].iloc[0]})
            cells[group] = entries
        rows.append({"label": _row_label(level, active, cls), "kind": level, "cls": class_of(active) if level == "molecule" else cls,
                     "n_studies": int(part["study_id"].nunique()), "cells": cells})
    kind_order = {"molecule": 0, "class": 1, "unspecified": 2}
    rows.sort(key=lambda r: (kind_order[r["kind"]], r["cls"] if r["kind"] == "molecule" else "", -r["n_studies"], r["label"]))
    return {"columns": columns, "rows": rows, "n_ecological_studies_left_out": n_eco,
            "n_studies": int(individual["study_id"].nunique()), "n_records": len(individual)}


def make_fig2(records: pd.DataFrame, path) -> Path:
    return _save(_draw_fig2(records), path, tight=False, dpi=PRINT_DPI)


# DEV-34 (21 Dec 2026): Fig. 2 is DRAWN AT PRINT SIZE. The figure is exactly the width the journal prints (17.5 cm), one data unit is one inch, and every text is at least 7 pt, so a text
# prints at the size it is set in. Column headings are broken into short lines so that ten of them fit across the page; a class is named once, in a band above its molecules, instead of under
# every molecule (the class of a molecule is the band it sits in). Nothing is dropped: every study is still one square with its tier, every row its name and study count.
PRINT_WIDTH_IN = 17.5 / 2.54
PRINT_DPI = 310                    # at least 300 dpi at the printed width (2,136 px across 17.5 cm = 310 dpi; a plain 300 would give 2,066 px = 299.9 dpi): Fig. 1, Fig. 2 and Fig. 3 are drawn at print size
FIG2_HEADERS = {"haem_cancer": "Haemato-\nlogical\ncancer", "breast_cancer": "Breast\ncancer", "other_solid_cancer": "Other\nsolid\ncancer",
                "childhood_cancer": "Child-\nhood\ncancer", "parkinson": "Parkin-\nson's\ndisease", "dementia_cognitive": "Dementia,\ncognition",
                "mnd": "Motor\nneurone\ndisease", "neuropathy": "Periph-\neral\nneuro-\npathy", "neurodevelopment": "Neuro-\ndevelop-\nment",
                "adult_function": "Adult\nneuro-\nlogical\nfunction"}
FIG2_FONT = {"name": 7.5, "class": 7.0, "count": 7.0, "header": 7.0, "group": 7.5, "tier": 7.0, "legend": 7.5, "note": 7.0}


def _draw_fig2(records: pd.DataFrame):
    """Fig. 2 as a matplotlib figure, drawn at print size (see above); its parts carry a `gid`: fig2-column-header, fig2-divider, fig2-divider-label, fig2-row-label, fig2-row-class (the class
    band above the molecules of that class), fig2-row-count, fig2-square (a Rectangle, one per study per cell), fig2-tier (the number inside it), fig2-note.

    Ecological studies are NOT in this figure and that is not a deviation: they are the registered sensitivity arm
    (`sensitivity_ecological`), the registered Fig. 2 is the evidence map of the main layer, and the protocol gives ecological
    studies their own column in the supplementary tier-2 table (Table 1 lists them too). The footer counts them."""
    d = fig2_data(records)
    cols, rows = d["columns"], d["rows"]
    per_line, side, gap, pad_x = 3, 0.14, 0.015, 0.03          # squares across one line of a cell, a square's side, the gap between squares, the cell's side padding (inches)
    cell_w = per_line * side + (per_line - 1) * gap + 2 * pad_x
    line_h, band_h, min_row = side + gap, 0.14, 0.16
    heights = [max(max([math.ceil(len(c) / per_line) for c in r["cells"].values()] or [1]) * line_h + 0.02, min_row) for r in rows]
    width = PRINT_WIDTH_IN
    label_w = width - 0.04 - cell_w * len(cols)
    head_h, foot = 0.62, 0.98
    bands = [r["kind"] == "molecule" and (i == 0 or rows[i - 1]["kind"] != "molecule" or rows[i - 1]["cls"] != r["cls"]) for i, r in enumerate(rows)]
    height = head_h + sum(heights) + band_h * sum(bands) + foot + 0.12
    fig = plt.figure(figsize=(width, height))
    ax = fig.add_axes([0, 0, 1, 1])                     # the axes fill the figure, so one data unit is one inch
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.axis("off")
    top = height - 0.08
    n_cancer = len(CANCER_GROUPS)
    body = sum(heights) + band_h * sum(bands)
    for j, g in enumerate(cols):
        x = label_w + j * cell_w
        ax.text(x + cell_w / 2, top - 0.17, FIG2_HEADERS[g], ha="center", va="top", fontsize=FIG2_FONT["header"], color=INK, linespacing=1.05, gid="fig2-column-header")
    ax.plot([label_w + n_cancer * cell_w] * 2, [top - head_h, top - head_h - body], color=MUTED, lw=1.0, gid="fig2-divider")
    ax.text(label_w + n_cancer * cell_w / 2, top - 0.01, "Cancer", ha="center", va="top", fontsize=FIG2_FONT["group"], color=MUTED, weight="bold", gid="fig2-divider-label")
    ax.text(label_w + (n_cancer + (len(cols) - n_cancer) / 2) * cell_w, top - 0.01, "Neurological", ha="center", va="top", fontsize=FIG2_FONT["group"],
            color=MUTED, weight="bold", gid="fig2-divider-label")
    ax.text(label_w - 0.04, top - head_h + 0.01, "studies", ha="right", va="bottom", fontsize=FIG2_FONT["count"], color=MUTED)
    y = top - head_h
    for r, h, band in zip(rows, heights, bands):
        if band:
            ax.add_patch(Rectangle((0.02, y - band_h), width - 0.04, band_h, facecolor="#eeeeee", edgecolor="none"))
            ax.text(0.05, y - band_h / 2 - 0.005, r["cls"], ha="left", va="center", fontsize=FIG2_FONT["class"], color=INK, style="italic", gid="fig2-row-class")
            y -= band_h
        ax.plot([0.02, width - 0.02], [y, y], color=GRID, lw=0.5)
        ax.text(0.05, y - 0.02, display_name(r["label"]), ha="left", va="top", fontsize=FIG2_FONT["name"], color=INK, gid="fig2-row-label")
        ax.text(label_w - 0.04, y - 0.02, f"{r['n_studies']}", ha="right", va="top", fontsize=FIG2_FONT["count"], color=MUTED, gid="fig2-row-count")
        for j, g in enumerate(cols):
            for k, entry in enumerate(r["cells"].get(g, [])):
                fill, hatch, edge, ink = DIRECTION_STYLE[entry["direction"]]
                sx = label_w + j * cell_w + pad_x + (k % per_line) * (side + gap)
                sy = y - 0.01 - side - (k // per_line) * line_h
                ax.add_patch(Rectangle((sx, sy), side, side, facecolor=fill, edgecolor=edge, hatch=hatch, lw=0.7,
                                       linestyle="--" if entry["direction"] == "not_reported" else "-", gid="fig2-square"))
                label = {"not_assessable": "-"}.get(entry["rob"], entry["rob"])
                ax.text(sx + side / 2, sy + side / 2, label, ha="center", va="center", fontsize=FIG2_FONT["tier"], color=ink, weight="bold",
                        bbox={"fc": "#ffffff", "ec": "none", "pad": 1.0} if hatch else None,   # keeps the number readable over the hatching
                        gid="fig2-tier")
        y -= h
    ax.plot([0.02, width - 0.02], [y, y], color=GRID, lw=0.5)
    handles = [Patch(facecolor=DIRECTION_STYLE[k][0], edgecolor=DIRECTION_STYLE[k][2], hatch=DIRECTION_STYLE[k][1], label=lab,
                     linestyle="--" if k == "not_reported" else "-") for k, lab in DIRECTION_LEGEND]
    fig.legend(handles=handles, loc="lower left", ncol=3, frameon=False, fontsize=FIG2_FONT["legend"], handlelength=1.3, columnspacing=1.0, handletextpad=0.5, labelspacing=0.3,
               bbox_to_anchor=(0.005, 0.58 / height))
    note1 = textwrap.fill("Each square is one study; the number inside is its risk-of-bias tier (1 lowest risk, 3 highest; - = not assessable, abstract only). "
                          "Direction is as reported by the paper, never a vote across studies.", 128)
    note2 = textwrap.fill(f"Main layer, individual-level designs: {d['n_studies']} studies, {d['n_records']} records. "
                          f"Ecological studies are not shown (n = {d['n_ecological_studies_left_out']}); the biomarker layer is in Table S5 of the supplementary material.", 128)
    fig.text(0.01, 0.53 / height, note1, fontsize=FIG2_FONT["note"], color=MUTED, va="top", gid="fig2-note")
    fig.text(0.01, 0.27 / height, note2, fontsize=FIG2_FONT["note"], color=MUTED, va="top", gid="fig2-note")
    return fig


# ---- Fig. 1 ------------------------------------------------------------------------------------------------------------

def _n(flow: pd.DataFrame, line: str):
    found = flow.loc[flow["line"] == line]
    if found.empty:
        raise ValueError(f"the flow has no line {line!r}")
    return found.iloc[0]


def _fmt(row, label) -> str:
    """"label: n (non-English a; language unknown b)"."""
    return f"{label}: {int(row['n'])} ({int(row['non_english'])} non-English; {int(row['language_unknown'])} language unknown)"


ABSTRACT_ONLY_NOTE = ("Abstract-only papers have no open full text: extracted from the abstract, kept in the counts, risk of bias "
                      "not assessable. Molecule counts from abstract-only studies (studies none of whose included reports has open full "
                      "text) are lower bounds.")
FIG1_FOOTNOTE = ("Counts are reports or papers except where studies are named. Language is never a reason for exclusion: non-English and "
                 "language-unknown counts are descriptive and are given from the unique records onwards; the raw per-search counts and the "
                 "duplicates removed carry none, because language was not stored for records removed as duplicates (DEV-8).")
FIG1_SECTIONS = ["Identification", "Screening", "Retrieval", "Assessment", "Included"]     # one per row of fig1_boxes

# Journal-ready wording (DEV-32, 21 Dec 2026): the registered flow keeps its internal search keys and reason codes in outputs/prisma.csv; the DRAWING of the combined flow says them in
# plain words (`fig1_boxes(flow, plain=True)`). Labels only: no count is touched. A code not listed here falls back to its underscores read as spaces.
SEARCH_NAMES = {"main_pubmed": "PubMed, main string", "main_europepmc": "Europe PMC, main string", "biomarker_pubmed": "PubMed, biomarker string",
                "biomarker_europepmc": "Europe PMC, biomarker string", "handsearch": "Hand search of journal issues"}
REASON_NAMES = {"acute_poisoning": "acute poisoning", "poisoning_sequelae": "poisoning sequelae", "animal_or_in_vitro": "animal or in vitro study",
                "india_not_separable": "India data not separable", "no_comparison": "no comparison group", "not_india": "not in India",
                "not_obtained_text": "text not obtained", "out_of_scope_outcome": "outcome out of scope", "review": "review",
                "duplicate_text": "duplicate text", "no_pesticide_exposure": "no pesticide exposure", "insufficient_information": "insufficient information",
                "country_filter": "country filter", "already_held": "already held", "not_topical": "not topical"}


def plain_name(code: str, names: dict = REASON_NAMES) -> str:
    """A reason code or search key in plain words (`REASON_NAMES` / `SEARCH_NAMES`; unknown codes: underscores read as spaces)."""
    return names.get(code, code.replace("_", " "))


def fig1_boxes(flow: pd.DataFrame, plain: bool = False) -> list:
    """The boxes of Fig. 1 as five rows of (left box lines, right box lines), top to bottom; every number is read from the flow, and
    the language counts are carried on every box that has them. ValueError if a line the diagram needs is missing.

    PRISMA 2020 layout: the LEFT box is what continues down the flow (and every group in it is kept); the RIGHT box of a row is
    what was removed from it. So the right-hand boxes hold the duplicates, the title-and-abstract exclusions, the records whose text
    was not obtained, and, at assessment, the retracted and the excluded-at-full-text papers. Abstract-only papers are KEPT: they are
    a split of the assessed box ("of which") with their lower-bound note, never an exclusion. So is the poisoning-flagged line: it
    counts papers of the assessed box whatever their settlement (included, excluded, retracted), so it is an "of which" line of the
    left box and never a line among the removals. The last row has no right box.

    `plain=True` (the combined figure, DEV-32) writes the search keys and the reason codes in plain words; the numbers are the same either way."""
    sname = (lambda k: plain_name(k, SEARCH_NAMES)) if plain else (lambda k: k)
    rname = plain_name if plain else (lambda k: k)
    g = lambda line: _n(flow, line)  # noqa: E731
    queries = [r for r in flow.itertuples() if str(r.line).startswith("identified:")]
    if not queries:
        raise ValueError("the flow has no line of the form identified:<search>")
    ident = ["Records identified, before de-duplication"] + [f"{sname(r.line.split(':', 1)[1])}: {int(r.n)}" for r in queries] + [
        f"Total: {int(g('identified_raw_total')['n'])}"]
    screened = [_fmt(g("identified"), "Records screened (unique)"),
                f"  of which screened on the title alone (no abstract held): {int(g('title_only_screened')['n'])}",
                f"  of which both passes excluded and one named poisoning, so the adjudicator read them: {int(g('poisoning_ta_adjudicated')['n'])} "
                f"(kept for full text {int(g('poisoning_ta_kept')['n'])}, exclusion confirmed {int(g('poisoning_ta_excluded')['n'])})"]
    excl_ta = [_fmt(g("excluded_title_abstract"), "Excluded at title and abstract")]
    failed = int(g("retrieval_failed")["n"])
    sought = [_fmt(g("full_text_sought"), "Sought at full text"),
              f"  of which the retraction check could not reach a service: {int(g('retraction_check_unreachable')['n'])} "
              "(not treated as retracted)"]
    not_got = [_fmt(g("not_obtained_text"), "Full text not obtained (no text, no abstract)")]
    if failed:
        not_got.append(f"Retrieval failed (unresolved): {failed}")
    sent = [_fmt(g("sent_to_readers"), "Assessed by two readers"), _fmt(g("full_text_open"), "  open full text"),
            _fmt(g("abstract_only"), "  abstract only (kept)"), "  " + ABSTRACT_ONLY_NOTE,
            f"  of which poisoning-flagged, read by the adjudicator: {int(g('poisoning_total')['n'])} (included "
            f"{int(g('poisoning_included')['n'])}, {rname('acute_poisoning')} {int(g('poisoning_acute_poisoning')['n'])}, "
            f"{rname('poisoning_sequelae')} {int(g('poisoning_poisoning_sequelae')['n'])}, other {int(g('poisoning_other')['n'])})"]
    out = [_fmt(g("retracted"), "Retracted")]
    out.append(_fmt(g("excluded_full_text"), "Excluded at full text"))
    out += [f"  {rname(r.line.split(':', 1)[1])}: {int(r.n)}" for r in flow.itertuples() if str(r.line).startswith("excluded:")]
    incl = [_fmt(g("included_papers"), "Included reports"), f"  of which abstract only: {int(g('included_papers_abstract_only')['n'])}",
            _fmt(g("included_studies"), "Included studies"),
            f"  main layer {int(g('included_studies_main_layer')['n'])}; biomarker layer {int(g('included_studies_biomarker_layer')['n'])}; "
            f"both layers {int(g('included_studies_both_layers')['n'])}"]
    return [(ident, [f"Duplicates removed: {int(g('duplicates_removed')['n'])}"]),
            (screened, excl_ta), (sought, not_got), (sent, out), (incl, [])]


def make_fig1(flow: pd.DataFrame, path) -> Path:
    return _save(_draw_fig1(flow), path)


def _draw_fig1(flow: pd.DataFrame):
    """Fig. 1 as a matplotlib figure. Boxes are FancyBboxPatches (`gid` fig1-box-left / fig1-box-right), the text inside each is
    `fig1-text-left` / `fig1-text-right` (wrapped with newlines), the stage names are `fig1-section`, the footnote `fig1-footnote`; the
    arrow from a left box to the right box of its row is `fig1-arrow-removal`, the arrow down the left column `fig1-arrow-flow`."""
    rows = fig1_boxes(flow)
    if len(rows) != len(FIG1_SECTIONS):
        raise ValueError(f"Fig. 1 has {len(rows)} rows and {len(FIG1_SECTIONS)} stage names")
    wrap, line_h, pad = 58, 0.19, 0.12
    prepared = []
    for left, right in rows:
        pl = [w for t in left for w in (textwrap.wrap(t, wrap, subsequent_indent="  ", break_on_hyphens=False) or [""])]
        pr = [w for t in right for w in (textwrap.wrap(t, wrap, subsequent_indent="  ", break_on_hyphens=False) or [""])]
        prepared.append((pl, pr))
    heights = [max(len(pl), len(pr)) * line_h + 2 * pad for pl, pr in prepared]
    gap = 0.42
    foot_lines = textwrap.wrap(FIG1_FOOTNOTE, 150, break_on_hyphens=False)
    total = sum(heights) + gap * (len(rows) - 1) + 1.0 + 0.17 * len(foot_lines)
    fig, ax = plt.subplots(figsize=(11.5, total))
    ax.set_xlim(0, 11.5)
    ax.set_ylim(0, total)
    ax.axis("off")
    lx, rx, w = 0.85, 6.35, 5.0
    y = total - 0.4
    prev_bottom = None
    for (pl, pr), h, section in zip(prepared, heights, FIG1_SECTIONS):
        ax.add_patch(FancyBboxPatch((lx, y - h), w, h, boxstyle="round,pad=0,rounding_size=0.05", fc="#f4f6f8", ec=INK, lw=0.9,
                                    gid="fig1-box-left"))
        ax.text(lx + 0.1, y - pad, "\n".join(pl), va="top", ha="left", fontsize=8.2, color=INK, linespacing=1.25, gid="fig1-text-left")
        if pr:
            ax.add_patch(FancyBboxPatch((rx, y - h), w, h, boxstyle="round,pad=0,rounding_size=0.05", fc="#ffffff", ec=MUTED, lw=0.9,
                                        gid="fig1-box-right"))
            ax.text(rx + 0.1, y - pad, "\n".join(pr), va="top", ha="left", fontsize=8.2, color=INK, linespacing=1.25, gid="fig1-text-right")
            ax.annotate("", xy=(rx, y - h / 2), xytext=(lx + w, y - h / 2), arrowprops={"arrowstyle": "-|>", "color": INK, "lw": 0.9},
                        gid="fig1-arrow-removal")
        if prev_bottom is not None:
            ax.annotate("", xy=(lx + w / 2, y), xytext=(lx + w / 2, prev_bottom),
                        arrowprops={"arrowstyle": "-|>", "color": INK, "lw": 0.9}, gid="fig1-arrow-flow")
        ax.text(0.35, y - h / 2, section, rotation=90, va="center", ha="center", fontsize=9.5, color=MUTED, weight="bold", gid="fig1-section")
        prev_bottom = y - h
        y -= h + gap
    ax.text(0.35, 0.3, "\n".join(foot_lines), fontsize=7.8, color=MUTED, ha="left", va="bottom", gid="fig1-footnote")
    return fig


def _save(fig, path, tight=True, dpi=DPI) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=dpi, facecolor="#ffffff", bbox_inches="tight" if tight else None)
    plt.close(fig)
    return path
