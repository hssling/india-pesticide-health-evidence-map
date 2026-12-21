"""Phase 2, Task 12: the three figures. The data behind each figure is tested apart from the drawing; the PNGs are looked at."""
import re

import matplotlib.pyplot as plt
import pandas as pd
import pytest
from matplotlib.colors import to_rgba
from matplotlib.patches import Rectangle
from matplotlib.text import Annotation, Text
from p12_fixtures import FULLTEXT, HANDSEARCH_LOG, PAPER_STATUS, POOL, RECORDS, RETRACTIONS, ROUTES, SEARCH_LOG, rec, records_frame

from pem.figures import (FIG2_HEADERS, ABSTRACT_ONLY_NOTE, BLUE, CANCER_GROUPS, FIG1_FOOTNOTE, GREY, GROUP_LABELS, ORANGE, OUTCOME_LABELS, PURPLE_DARK,
                         PURPLE_LIGHT, _draw_fig1, _draw_fig2, _draw_fig3, fig1_boxes, fig2_data, fig3_data, make_fig1, make_fig2, make_fig3)
from pem.evidence import OUTCOME_GROUPS
from pem.linkage import FIG3_GROUPS, no_study_share, status_shares
from pem.prisma import flow

TARGETS = pd.DataFrame({"active": ["ddt", "chlorpyrifos", "mancozeb", "dicofol"], "tier": ["3", "3", "3", "2"],
                        "n_food_pairs_no_mrl": [2, 3, 3, 1],
                        "cls": ["organochlorine", "organophosphate", "dithiocarbamate", "organochlorine"]})
FLOW = flow(POOL, ROUTES, FULLTEXT, PAPER_STATUS, RECORDS, RETRACTIONS, SEARCH_LOG, HANDSEARCH_LOG)


def test_fig3_plots_the_status_counts_against_both_tier_shares():
    fig = fig3_data(RECORDS, TARGETS)
    assert fig["share_tier3"] == no_study_share(RECORDS, TARGETS, "3") == (1, 3)
    assert fig["share_tier2"] == no_study_share(RECORDS, TARGETS, "2") == (1, 1)
    assert isinstance(fig["share_tier3"], tuple)             # the pair, not a ratio: the denominator is the finding's scale
    shares = status_shares(RECORDS)
    assert fig["groups"] == dict(zip(shares["fig3_group"], shares["n_studies"])) and list(fig["groups"]) == FIG3_GROUPS


def test_fig3_has_every_group_even_when_no_study_falls_in_it():
    only = records_frame([rec("S1", "k4", "molecule", "ddt")])
    groups = fig3_data(only, TARGETS)["groups"]
    assert list(groups) == FIG3_GROUPS and groups["unspecified"] == 0 and groups["registered"] + groups["banned_or_withdrawn"] >= 1


def test_fig3_leaves_ecological_studies_out_of_both_halves():
    eco = pd.concat([RECORDS, records_frame([rec("E1", "k4", "molecule", "mancozeb", design="ecological")])], ignore_index=True)
    assert fig3_data(eco, TARGETS) == fig3_data(RECORDS, TARGETS)


def test_fig2_data_cells_are_studies_with_a_direction_and_a_risk_of_bias_tier():
    d = fig2_data(RECORDS)
    rows = {r["label"]: r for r in d["rows"]}
    assert set(rows) == {"ddt", "chlorpyrifos", "organochlorine (class only)"}
    assert rows["ddt"]["cells"]["haem_cancer"] == [{"study_id": "S1", "direction": "positive", "rob": "2"}]
    assert rows["chlorpyrifos"]["cells"]["dementia_cognitive"] == [{"study_id": "S1", "direction": "null", "rob": "3"}]
    assert rows["organochlorine (class only)"]["cells"]["parkinson"][0]["rob"] == "not_assessable"
    assert d["columns"][0] == "haem_cancer" and "genotoxicity" not in d["columns"]       # the biomarker layer is Table 4
    assert "genotoxicity" not in {g for r in d["rows"] for g in r["cells"]}


def test_fig2_leaves_out_ecological_studies_and_says_how_many():
    eco = pd.concat([RECORDS, records_frame([rec("E1", "k4", "molecule", "mancozeb", design="ecological"),
                                             rec("E2", "k4", "molecule", "ddt", design="ecological")])], ignore_index=True)
    d = fig2_data(eco)
    assert "mancozeb" not in {r["label"] for r in d["rows"]} and d["n_ecological_studies_left_out"] == 2
    ddt = {r["label"]: r for r in d["rows"]}["ddt"]
    assert [s["study_id"] for s in ddt["cells"]["haem_cancer"]] == ["S1"]


def test_fig2_a_study_whose_records_in_one_cell_differ_is_shown_as_differing_not_given_a_direction():
    two = records_frame([rec("S1", "k4", "molecule", "ddt", direction="positive"),
                         rec("S1", "k4", "molecule", "ddt", direction="null", name="p,p'-DDE")])
    cell = fig2_data(two)["rows"][0]["cells"]["haem_cancer"]
    assert cell == [{"study_id": "S1", "direction": "records_differ", "rob": "2"}]


def test_fig2_counts_a_study_once_per_cell_however_many_records():
    many = records_frame([rec("S1", "k4", "molecule", "ddt", name=f"ddt {i}") for i in range(3)])
    row = fig2_data(many)["rows"][0]
    assert len(row["cells"]["haem_cancer"]) == 1 and row["n_studies"] == 1


def test_fig2_rows_are_molecules_then_class_only_then_unspecified():
    r = pd.concat([RECORDS, records_frame([rec("S3", "k6", "unspecified", group="neuropathy")])], ignore_index=True)
    kinds = [x["kind"] for x in fig2_data(r)["rows"]]
    assert kinds == sorted(kinds, key={"molecule": 0, "class": 1, "unspecified": 2}.get) and kinds[-1] == "unspecified"


def test_fig1_shows_the_language_counts_of_the_screening_box_exactly():
    left = fig1_boxes(FLOW)[1][0][0]
    assert left == "Records screened (unique): 9 (2 non-English; 1 language unknown)"


def test_fig1_shows_unresolved_retrieval_failures():
    ft = FULLTEXT.assign(fulltext_status=["full", "abstract_only", "full", "abstract_only", "retrieval_failed", "full"])
    f = flow(POOL, ROUTES, ft, PAPER_STATUS, RECORDS, RETRACTIONS, SEARCH_LOG, HANDSEARCH_LOG)
    assert "Retrieval failed (unresolved): 1" in fig1_boxes(f)[2][1]


def test_fig1_boxes_refuse_a_flow_that_lacks_a_line():
    with pytest.raises(ValueError, match="no line"):
        fig1_boxes(FLOW[FLOW["line"] != "retracted"])


@pytest.mark.parametrize("maker,args", [(make_fig1, lambda: (FLOW,)), (make_fig2, lambda: (RECORDS,)),
                                        (make_fig3, lambda: (RECORDS, TARGETS))])
def test_the_figure_builders_write_a_png(tmp_path, maker, args):
    out = tmp_path / "figures" / "fig.png"
    maker(*args(), out)
    data = out.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 10_000


def test_fig2_with_no_records_is_an_error_not_an_empty_picture(tmp_path):
    with pytest.raises(ValueError, match="no main-layer"):
        make_fig2(RECORDS[RECORDS["layer"] == "biomarker"], tmp_path / "x.png")


def test_fig1_boxes_refuse_a_flow_with_no_identification_lines():
    with pytest.raises(ValueError, match="identified:"):
        fig1_boxes(FLOW[~FLOW["line"].str.startswith("identified:")])


def test_every_direction_has_its_own_mark_so_none_relies_on_colour_alone():
    from pem.figures import DIRECTION_STYLE
    from pem.linkage import _ALLOWED
    assert set(DIRECTION_STYLE) == _ALLOWED["direction"] | {"records_differ"}
    distinct = {k: DIRECTION_STYLE[k][:2] + (k == "not_reported",) for k in ("positive", "inverse", "null", "mixed", "not_reported")}
    assert len(set(distinct.values())) == 5                           # five directions, five different fill-and-hatch marks
    assert DIRECTION_STYLE["records_differ"][:2] == DIRECTION_STYLE["mixed"][:2]   # "differs" is drawn as mixed, named so in the legend
    assert DIRECTION_STYLE["positive"][1] is None and DIRECTION_STYLE["mixed"][1]


def test_the_cell_of_a_differing_study_is_drawn_with_the_hatched_mark():
    from pem.figures import DIRECTION_STYLE
    two = records_frame([rec("S1", "k4", "molecule", "ddt", direction="positive"),
                         rec("S1", "k4", "molecule", "ddt", direction="null", name="p,p'-DDE")])
    direction = fig2_data(two)["rows"][0]["cells"]["haem_cancer"][0]["direction"]
    assert DIRECTION_STYLE[direction][1] and DIRECTION_STYLE[direction][0] != DIRECTION_STYLE["positive"][0]


# ======================================================================================================================
# Fig. 1: every box asserted exactly, on a flow where every line has its OWN number, so a wrong line cannot hide
# ======================================================================================================================

_DISTINCT = [1811, 1797, 347, 3955, 795, 3160, 2925, 37, 41, 43, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101, 103, 107, 109, 113, 127, 131,
             137, 139, 149, 151, 157, 163]
_LINES = ["identified:main_pubmed", "identified:main_europepmc", "identified:handsearch", "identified_raw_total", "duplicates_removed",
          "identified", "excluded_title_abstract", "poisoning_ta_adjudicated", "poisoning_ta_kept", "poisoning_ta_excluded",
          "title_only_screened", "retrieval_failed", "full_text_sought", "retraction_check_unreachable", "not_obtained_text",
          "sent_to_readers", "full_text_open", "abstract_only", "retracted", "excluded_full_text", "excluded:no_comparison",
          "excluded:review", "poisoning_total", "poisoning_included", "poisoning_acute_poisoning", "poisoning_poisoning_sequelae",
          "poisoning_other", "included_papers", "included_papers_abstract_only", "included_studies", "included_studies_main_layer",
          "included_studies_biomarker_layer", "included_studies_both_layers"]


def _distinct_flow() -> pd.DataFrame:
    """A flow table (not computed by `flow`, so it need not add up) in which every line has a number that no other line has, and
    every language count differs from every other. Any box that shows the number of another line shows a different string."""
    rows = []
    for i, (line, n) in enumerate(zip(_LINES, _DISTINCT)):
        raw = line.startswith("identified:") or line in ("identified_raw_total", "duplicates_removed")
        rows.append({"section": "x", "line": line, "n": n, "non_english": None if raw else 500 + i, "language_unknown": None if raw else 700 + i,
                     "note": ""})
    return pd.DataFrame(rows)


DISTINCT_BOXES = [
    (["Records identified, before de-duplication", "main_pubmed: 1811", "main_europepmc: 1797", "handsearch: 347", "Total: 3955"],
     ["Duplicates removed: 795"]),
    (["Records screened (unique): 3160 (505 non-English; 705 language unknown)",
      "  of which screened on the title alone (no abstract held): 53",
      "  of which both passes excluded and one named poisoning, so the adjudicator read them: 37 (kept for full text 41, exclusion confirmed 43)"],
     ["Excluded at title and abstract: 2925 (506 non-English; 706 language unknown)"]),
    (["Sought at full text: 61 (512 non-English; 712 language unknown)",
      "  of which the retraction check could not reach a service: 67 (not treated as retracted)"],
     ["Full text not obtained (no text, no abstract): 71 (514 non-English; 714 language unknown)", "Retrieval failed (unresolved): 59"]),
    (["Assessed by two readers: 73 (515 non-English; 715 language unknown)", "  open full text: 79 (516 non-English; 716 language unknown)",
      "  abstract only (kept): 83 (517 non-English; 717 language unknown)", "  " + ABSTRACT_ONLY_NOTE,
      "  of which poisoning-flagged, read by the adjudicator: 107 (included 109, acute_poisoning 113, poisoning_sequelae 127, other 131)"],
     ["Retracted: 89 (518 non-English; 718 language unknown)", "Excluded at full text: 97 (519 non-English; 719 language unknown)",
      "  no_comparison: 101", "  review: 103"]),
    (["Included reports: 137 (527 non-English; 727 language unknown)", "  of which abstract only: 139",
      "Included studies: 149 (529 non-English; 729 language unknown)", "  main layer 151; biomarker layer 157; both layers 163"], []),
]
_BOX_IDS = ["identification", "screening", "retrieval", "assessment", "included"]


@pytest.mark.parametrize("side", [0, 1], ids=["left", "right"])
@pytest.mark.parametrize("row", range(5), ids=_BOX_IDS)
def test_fig1_every_box_shows_exactly_its_own_lines_with_a_number_no_other_line_has(row, side):
    assert fig1_boxes(_distinct_flow())[row][side] == DISTINCT_BOXES[row][side]


def test_the_abstract_only_note_is_the_lower_bound_sentence_and_sits_in_the_assessment_box():
    assert "lower bounds" in ABSTRACT_ONLY_NOTE and ABSTRACT_ONLY_NOTE.startswith("Abstract-only papers have no open full text")
    assert "  " + ABSTRACT_ONLY_NOTE in fig1_boxes(FLOW)[3][0]


def test_the_note_names_the_study_level_set_the_code_flags_not_these_papers():
    """DEV-9: the set behind every molecule count is STUDIES with no included report that has open full text
    (`pem.tables.abstract_only_studies`), the same wording as the table note. The box above it counts papers; its note must not say
    "these papers", which would put the lower bound on the paper count the reader is looking at."""
    from pem.tables import ABSTRACT_ONLY_NOTE as TABLE_NOTE
    assert "these papers" not in ABSTRACT_ONLY_NOTE
    assert "Molecule counts from abstract-only studies" in ABSTRACT_ONLY_NOTE and "Molecule counts from abstract-only studies" in TABLE_NOTE
    assert "none of whose included reports has open full text" in ABSTRACT_ONLY_NOTE
    assert ABSTRACT_ONLY_NOTE.endswith("are lower bounds.")


FIXTURE_BOXES = [
    (["Records identified, before de-duplication", "main_pubmed: 8", "main_europepmc: 3", "handsearch: 3", "Total: 14"], ["Duplicates removed: 5"]),
    (["Records screened (unique): 9 (2 non-English; 1 language unknown)", "  of which screened on the title alone (no abstract held): 1",
      "  of which both passes excluded and one named poisoning, so the adjudicator read them: 2 (kept for full text 1, exclusion confirmed 1)"],
     ["Excluded at title and abstract: 3 (1 non-English; 1 language unknown)"]),
    (["Sought at full text: 6 (1 non-English; 0 language unknown)",
      "  of which the retraction check could not reach a service: 1 (not treated as retracted)"],
     ["Full text not obtained (no text, no abstract): 1 (0 non-English; 0 language unknown)"]),
    (["Assessed by two readers: 5 (1 non-English; 0 language unknown)", "  open full text: 3 (1 non-English; 0 language unknown)",
      "  abstract only (kept): 2 (0 non-English; 0 language unknown)", "  " + ABSTRACT_ONLY_NOTE,
      "  of which poisoning-flagged, read by the adjudicator: 2 (included 1, acute_poisoning 1, poisoning_sequelae 0, other 0)"],
     ["Retracted: 1 (0 non-English; 0 language unknown)", "Excluded at full text: 2 (1 non-English; 0 language unknown)",
      "  acute_poisoning: 1", "  no_comparison: 1"]),
    (["Included reports: 2 (0 non-English; 0 language unknown)", "  of which abstract only: 1",
      "Included studies: 2 (0 non-English; 0 language unknown)", "  main layer 2; biomarker layer 1; both layers 1"], []),
]


def test_fig1_boxes_computed_from_the_worked_pipeline_state_are_exactly_these():
    # the numbers are worked out by hand from tests/p12_fixtures.py (nine pool records, see its docstring), not read back from the code
    assert fig1_boxes(FLOW) == FIXTURE_BOXES


def test_fig1_shows_the_retrieval_failed_line_only_when_there_is_one_and_never_hides_it():
    assert not any("Retrieval failed" in line for line in fig1_boxes(FLOW)[2][1])
    assert "Retrieval failed (unresolved): 59" in fig1_boxes(_distinct_flow())[2][1]


# ---- Fig. 1 as drawn -----------------------------------------------------------------------------------------------------

def _texts(fig, gid):
    return [t for t in fig.findobj(Text) if t.get_gid() == gid and t.get_text()]


def _squash(text):
    return "".join(text.split())


@pytest.fixture
def fig1():
    fig = _draw_fig1(FLOW)
    yield fig
    plt.close(fig)


def test_fig1_draws_every_box_text_it_was_given_in_the_row_it_was_given(fig1):
    left = sorted(_texts(fig1, "fig1-text-left"), key=lambda t: -t.get_position()[1])
    right = sorted(_texts(fig1, "fig1-text-right"), key=lambda t: -t.get_position()[1])
    assert [_squash(t.get_text()) for t in left] == [_squash(" ".join(b[0])) for b in FIXTURE_BOXES]
    assert [_squash(t.get_text()) for t in right] == [_squash(" ".join(b[1])) for b in FIXTURE_BOXES if b[1]]
    assert [t.get_text() for t in _texts(fig1, "fig1-section")] == ["Identification", "Screening", "Retrieval", "Assessment", "Included"]


def test_fig1_a_kept_group_is_not_drawn_on_the_exclusion_side(fig1):
    """PRISMA 2020: the right-hand box of a row is what was removed from the left. Abstract-only papers are kept, so none of the
    right-hand boxes may mention them, and the lower-bound note sits in the left (continuing) box of the assessment row."""
    right = [t.get_text() for t in _texts(fig1, "fig1-text-right")]
    assert right and not any("abstractonly" in _squash(t).lower() or "abstract-only" in t.lower() for t in right)
    assert not any("Included" in t for t in right)                       # nothing is removed from the included box
    left = {t.get_text() for t in _texts(fig1, "fig1-text-left")}
    assessed = next(t for t in left if t.startswith("Assessed by two readers"))
    assert "abstractonly(kept)" in _squash(assessed)
    assert "lowerbounds" in _squash(assessed)


def test_fig1_the_removals_branch_from_the_row_they_were_removed_in(fig1):
    top = {t.get_text().split(":")[0].split("\n")[0]: t.get_position()[1] for t in _texts(fig1, "fig1-text-left") + _texts(fig1, "fig1-text-right")}
    assert top["Retracted"] == top["Assessed by two readers"]                      # excluded/retracted leave the assessed box
    assert top["Excluded at title and abstract"] == top["Records screened (unique)"]
    assert top["Full text not obtained (no text, no abstract)"] == top["Sought at full text"]
    assert top["Duplicates removed"] == top["Records identified, before de-duplication"]
    assert top["Included reports"] < top["Assessed by two readers"]                # included is the next row down
    boxes = [p for p in fig1.findobj(lambda o: o.get_gid() in ("fig1-box-left", "fig1-box-right"))]
    assert sorted(b.get_gid() for b in boxes) == ["fig1-box-left"] * 5 + ["fig1-box-right"] * 4      # no box on the last row's right


def test_fig1_footnote_says_the_raw_counts_have_no_language_split_and_names_the_deviation(fig1):
    drawn = _squash(" ".join(t.get_text() for t in _texts(fig1, "fig1-footnote")))
    assert drawn == _squash(FIG1_FOOTNOTE)
    assert "rawper-searchcounts" in drawn and "DEV-8" in drawn and "unique" in drawn
    assert "non-\n" not in " ".join(t.get_text() for t in _texts(fig1, "fig1-text-left") + _texts(fig1, "fig1-text-right"))   # no hyphen break


# ---- Fig. 1: what is on the kept side and what is on the removed side, as a reader would add it up --------------------------------

REMOVAL_LINES = ("Duplicates removed", "Excluded at title and abstract", "Full text not obtained", "Retrieval failed", "Retracted",
                 "Excluded at full text")
KEPT_BOX_STARTS = ("Records identified", "Records screened", "Sought at full text", "Assessed by two readers", "Included reports")


def _first_number(line):
    return int(re.search(r":\s*(\d+)", line).group(1))


def test_fig1_a_right_box_holds_only_removals_and_its_top_level_lines_sum_to_what_left_the_row():
    """The reader's sum: what a row removes (the top-level lines of its right box) is the left box's count minus the next row's. A
    line that is not a removal (kept, of which, a subset) makes the sum wrong; this is the check the PNG used to get from a person."""
    rows = fig1_boxes(FLOW)
    entering = [_first_number(rows[0][0][-1]), *[_first_number(left[0]) for left, _ in rows[1:]]]      # row 0 enters with "Total: n"
    for i, (_, right) in enumerate(rows[:-1]):
        top = [line for line in right if not line.startswith(" ")]
        assert all(line.startswith(REMOVAL_LINES) for line in top), (i, top)
        assert sum(_first_number(line) for line in top) == entering[i] - entering[i + 1], (i, top)
    assert rows[-1][1] == []                                                         # nothing is removed from the included box
    removed_at_full_text = rows[3][1]
    reasons = [line for line in removed_at_full_text if line.startswith("  ")]
    assert sum(_first_number(line) for line in reasons) == _first_number(next(l for l in removed_at_full_text if l.startswith("Excluded at full")))


def test_fig1_the_poisoning_papers_are_an_of_which_line_of_the_assessed_box_never_a_removal():
    left, right = fig1_boxes(FLOW)[3]
    assert any(line.startswith("  of which poisoning-flagged") for line in left)
    assert not any("oisoning-flagged" in line for line in right)


def _fig1_parts(fig):
    ax = fig.axes[0]
    patches = sorted((p for p in ax.patches if p.get_gid() in ("fig1-box-left", "fig1-box-right")), key=lambda p: (-p.get_y(), p.get_x()))
    arrows = [a for a in fig.findobj(Annotation) if a.get_gid() in ("fig1-arrow-removal", "fig1-arrow-flow")]
    return ax, patches, arrows


def test_fig1_the_kept_boxes_are_drawn_on_the_left_and_the_removed_boxes_on_the_right(fig1):
    """By content and by x, so that swapping the two columns fails here whatever the gid names say."""
    ax, patches, _ = _fig1_parts(fig1)
    middle = sum(ax.get_xlim()) / 2
    texts = _texts(fig1, "fig1-text-left") + _texts(fig1, "fig1-text-right")
    kept = [t for t in texts if t.get_text().startswith(KEPT_BOX_STARTS)]
    removed = [t for t in texts if t.get_text().startswith(REMOVAL_LINES)]
    assert len(kept) == 5 and len(removed) == 4
    assert all(t.get_position()[0] < middle for t in kept) and all(t.get_position()[0] > middle for t in removed)
    assert max(t.get_position()[0] for t in kept) < min(t.get_position()[0] for t in removed)
    for p in patches:                                          # the boxes: the kept ones left of the middle of the figure, the removed ones right
        side = "left" if p.get_gid() == "fig1-box-left" else "right"
        assert (p.get_x() + p.get_width() / 2 < middle) == (side == "left"), (side, p.get_x())
    assert len({p.get_x() for p in patches if p.get_gid() == "fig1-box-left"}) == 1                   # one kept column
    assert len({p.get_x() for p in patches if p.get_gid() == "fig1-box-right"}) == 1                  # one removed column
    assert max(p.get_x() + p.get_width() for p in patches if p.get_gid() == "fig1-box-left") < min(
        p.get_x() for p in patches if p.get_gid() == "fig1-box-right")                              # the columns do not overlap


def test_fig1_every_text_is_drawn_inside_the_box_of_its_own_side_at_the_top_left_of_it(fig1):
    """Exact x (the box's left edge plus the 0.1 in padding), left-aligned and top-anchored, so the text grows right and down from the
    box's top-left corner: a right-aligned or bottom-anchored text, or one shifted along, runs out of its box and fails here."""
    _, patches, _ = _fig1_parts(fig1)
    for gid, box in (("fig1-text-left", "fig1-box-left"), ("fig1-text-right", "fig1-box-right")):
        for t in _texts(fig1, gid):
            x, y = t.get_position()
            inside = [p for p in patches if p.get_gid() == box and p.get_y() < y <= p.get_y() + p.get_height() and abs(p.get_x() + 0.1 - x) < 1e-9]
            assert len(inside) == 1, (gid, t.get_text()[:30], x)
            assert t.get_ha() == "left" and t.get_va() == "top", (gid, t.get_ha(), t.get_va())
            assert y > inside[0].get_y() + inside[0].get_height() - 0.3                         # hangs from the top of its box


def test_fig1_each_stage_name_is_drawn_upright_beside_its_own_row_left_of_every_box(fig1):
    _, patches, _ = _fig1_parts(fig1)
    lefts = sorted((p for p in patches if p.get_gid() == "fig1-box-left"), key=lambda p: -p.get_y())
    sections = sorted(_texts(fig1, "fig1-section"), key=lambda t: -t.get_position()[1])
    assert len(sections) == len(lefts) == 5
    for t, box in zip(sections, lefts):
        x, y = t.get_position()
        assert x == pytest.approx(0.35) and x < min(p.get_x() for p in patches)               # the same strip at the far left, outside both columns
        assert y == pytest.approx(box.get_y() + box.get_height() / 2)                           # level with the middle of its own row's kept box
        assert (t.get_ha(), t.get_va(), t.get_rotation()) == ("center", "center", 90)


def _assert_arrowhead_at_xy(a):
    """matplotlib draws the head of an annotation arrow by its `arrowstyle`, not by which end is `xy`: `-|>` has the head at the `xy`
    end, `<|-` at the `xytext` end, `-` has none, `<|-|>` has two. Only a style that starts with a plain stem and ends in a head qualifies."""
    style = a.arrowprops["arrowstyle"]
    assert isinstance(style, str) and style.startswith("-") and style.endswith(">"), (a.get_gid(), style)


@pytest.mark.parametrize("style", ["-|>", "->", "-"])
def test_the_arrowhead_helper_accepts_only_a_head_at_the_xy_end(style):
    """The assertion the two arrow tests use, run against the styles it exists to separate."""
    arrow = Annotation("", xy=(1, 0), xytext=(0, 0), arrowprops={"arrowstyle": style})
    if style == "-":
        with pytest.raises(AssertionError):
            _assert_arrowhead_at_xy(arrow)
    else:
        _assert_arrowhead_at_xy(arrow)
    for bad in ("<|-", "<-", "<|-|>", "<->"):
        with pytest.raises(AssertionError):
            _assert_arrowhead_at_xy(Annotation("", xy=(1, 0), xytext=(0, 0), arrowprops={"arrowstyle": bad}))


def test_fig1_each_removal_arrow_runs_from_the_kept_box_to_the_removed_box_of_its_own_row(fig1):
    _, patches, arrows = _fig1_parts(fig1)
    removal = [a for a in arrows if a.get_gid() == "fig1-arrow-removal"]
    lefts = {round(p.get_y(), 6): p for p in patches if p.get_gid() == "fig1-box-left"}
    rights = {round(p.get_y(), 6): p for p in patches if p.get_gid() == "fig1-box-right"}
    assert len(removal) == 4 == len(rights)
    for a in removal:
        _assert_arrowhead_at_xy(a)                                              # and the head is drawn at xy, not at the tail
        (hx, hy), (tx, ty) = a.xy, a.xyann                                     # xy is the arrow head, xyann its tail
        assert hx > tx and hy == ty                                             # to the right, level
        row = next(k for k, p in rights.items() if p.get_y() < hy < p.get_y() + p.get_height())
        left, right = lefts[row], rights[row]
        assert (tx, hx) == pytest.approx((left.get_x() + left.get_width(), right.get_x()))      # tail on the kept box's edge, head on the removed box's
        assert hy == pytest.approx(right.get_y() + right.get_height() / 2)


def test_fig1_the_flow_arrows_run_down_the_kept_column_from_each_box_to_the_next(fig1):
    _, patches, arrows = _fig1_parts(fig1)
    flow_arrows = sorted((a for a in arrows if a.get_gid() == "fig1-arrow-flow"), key=lambda a: -a.xyann[1])
    lefts = sorted((p for p in patches if p.get_gid() == "fig1-box-left"), key=lambda p: -p.get_y())
    assert len(flow_arrows) == 4 == len(lefts) - 1
    for a, upper, lower in zip(flow_arrows, lefts, lefts[1:]):
        _assert_arrowhead_at_xy(a)
        (hx, hy), (tx, ty) = a.xy, a.xyann
        assert hy < ty and hx == tx                                             # downwards, vertical
        assert tx == pytest.approx(upper.get_x() + upper.get_width() / 2)       # in the middle of the kept column
        assert ty == pytest.approx(upper.get_y()) and hy == pytest.approx(lower.get_y() + lower.get_height())   # bottom of one box to the top of the next


# ======================================================================================================================
# Fig. 3 as drawn
# ======================================================================================================================

_F3 = [("S1", "chlorpyrifos"), ("S3", "mancozeb"), ("S4", "glyphosate"), ("S5", "malathion"),       # registered: 4 studies
       ("S1", "ddt"), ("S6", "endosulfan"), ("S8", "2,4,5-t")]                                      # banned: 2 (S1, S6), refused: 1
FIG3_RECORDS = records_frame(
    [rec(s, "k4", "molecule", a) for s, a in _F3]
    + [rec("S2", "k5", "class", cls="organochlorine"), rec("S9", "k5", "class", cls="organophosphate")]            # class only: 2
    + [rec(s, "k6", "unspecified", group="neuropathy") for s in ("S10", "S11", "S12")]                           # unspecified: 3
    + [rec("E1", "k6", "molecule", "captan", design="ecological")])                                              # ecological: in neither half
FIG3_TARGETS = pd.DataFrame({
    "active": ["ddt", "chlorpyrifos", "mancozeb", "endosulfan", "glyphosate", "captan", "aldrin", "dicofol", "lindane", "carbaryl", "malathion"],
    "tier": ["3"] * 7 + ["2"] * 4, "n_food_pairs_no_mrl": list(range(1, 12)),
    "cls": ["organochlorine", "organophosphate", "dithiocarbamate", "organochlorine", "other", "other", "organochlorine", "organochlorine",
            "organochlorine", "carbamate", "organophosphate"]})


@pytest.fixture
def fig3():
    fig = _draw_fig3(FIG3_RECORDS, FIG3_TARGETS)
    yield fig
    plt.close(fig)


def _axes(fig):
    left, right = fig.axes[0], fig.axes[1]
    return left, right


def test_fig3_the_numbers_it_is_drawn_from_are_these():
    d = fig3_data(FIG3_RECORDS, FIG3_TARGETS)
    assert d["groups"] == {"registered": 4, "banned_or_withdrawn": 2, "refused_or_never_registered": 1, "class_only": 2, "unspecified": 3}
    assert (d["share_tier3"], d["share_tier2"]) == ((2, 7), (3, 4))


def test_fig3_left_bars_are_the_status_counts_one_per_group_in_the_registered_order_top_down(fig3):
    left, _ = _axes(fig3)
    ticks = dict(zip(left.get_yticks(), (t.get_text() for t in left.get_yticklabels())))
    bars = [(ticks[p.get_y() + p.get_height() / 2], p.get_width()) for p in left.patches if p.get_gid() == "fig3-left-bar"]
    expected = {GROUP_LABELS["registered"]: 4, GROUP_LABELS["banned_or_withdrawn"]: 2, GROUP_LABELS["refused_or_never_registered"]: 1,
                GROUP_LABELS["class_only"]: 2, GROUP_LABELS["unspecified"]: 3}
    assert dict(bars) == expected and len(bars) == 5
    # top to bottom is FIG3_GROUPS order: the first group has the highest y
    by_y = sorted(((p.get_y(), ticks[p.get_y() + p.get_height() / 2]) for p in left.patches if p.get_gid() == "fig3-left-bar"), reverse=True)
    assert [name for _, name in by_y] == [GROUP_LABELS[g] for g in FIG3_GROUPS]
    # the printed count sits beside its own bar, at the same height
    labels = {round(t.get_position()[1], 6): t.get_text() for t in _texts(fig3, "fig3-left-count")}
    assert {round(p.get_y() + p.get_height() / 2, 6): str(int(p.get_width())) for p in left.patches if p.get_gid() == "fig3-left-bar"} == labels


def test_fig3_the_share_label_is_k_of_n_with_the_denominator_never_a_bare_percentage(fig3):
    labels = {round(t.get_position()[1]): t.get_text() for t in _texts(fig3, "fig3-share-label")}
    assert labels == {1: "2 of 7\nhave no study (29%)\n5 have at least one", 0: "3 of 4\nhave no study (75%)\n1 have at least one"}


def test_fig3_tier_3_is_the_upper_bar_and_tier_2_the_lower_and_each_is_labelled_so(fig3):
    _, right = _axes(fig3)
    ticks = dict(zip(right.get_yticks(), (t.get_text() for t in right.get_yticklabels())))
    assert ticks[1].startswith("Tier 3") and ticks[0].startswith("Tier 2") and set(ticks) == {0, 1}


def test_fig3_the_no_study_segment_is_the_share_with_no_study_and_the_other_segment_the_rest(fig3):
    _, right = _axes(fig3)
    segs = {(round(p.get_y() + p.get_height() / 2), p.get_gid()): (p.get_x(), p.get_width()) for p in right.patches
            if p.get_gid() in ("fig3-no-study", "fig3-has-study")}
    assert len(segs) == 4
    for y, (none, total) in ((1, (2, 7)), (0, (3, 4))):
        has_x, has_w = segs[(y, "fig3-has-study")]
        no_x, no_w = segs[(y, "fig3-no-study")]
        assert (has_x, has_w) == pytest.approx((0, 1 - none / total)) and (no_x, no_w) == pytest.approx((1 - none / total, none / total))
        assert has_w + no_w == pytest.approx(1)          # the bar is the whole tier, so two tiers of different size share one 0-100% scale
    assert {round(t.get_position()[1]): t.get_text() for t in _texts(fig3, "fig3-in-bar-count")} == {1: "5", 0: "1"}


def test_fig3_does_not_use_the_colours_that_mean_a_direction_in_fig_2(fig3):
    colours = {to_rgba(p.get_facecolor()) for ax in fig3.axes for p in ax.patches}
    assert colours.isdisjoint({to_rgba(c) for c in (BLUE, ORANGE, GREY)})
    _, right = _axes(fig3)
    assert {p.get_gid(): to_rgba(p.get_facecolor()) for p in right.patches if p.get_gid()} == {
        "fig3-no-study": to_rgba(PURPLE_DARK), "fig3-has-study": to_rgba(PURPLE_LIGHT)}
    legend = right.get_legend()
    assert [t.get_text() for t in legend.get_texts()] == ["No study", "At least one study"]
    assert [to_rgba(h.get_facecolor()) for h in legend.legend_handles] == [to_rgba(PURPLE_DARK), to_rgba(PURPLE_LIGHT)]


# ======================================================================================================================
# Fig. 2 as drawn
# ======================================================================================================================

FIG2_RECORDS = records_frame([
    rec("S1", "k4", "molecule", "ddt", group="haem_cancer", direction="positive", rob="2"),
    rec("S3", "k4", "molecule", "ddt", group="haem_cancer", direction="inverse", rob="1"),
    rec("S8", "k4", "molecule", "ddt", group="haem_cancer", direction="null", rob="3"),
    rec("S9", "k4", "molecule", "ddt", group="haem_cancer", direction="positive", rob="not_assessable"),     # the fourth study of a cell wraps
    rec("S4", "k4", "molecule", "ddt", group="breast_cancer", direction="mixed", rob="2"),
    rec("S5", "k4", "molecule", "ddt", group="breast_cancer", direction="not_reported", rob="3"),
    rec("S6", "k4", "molecule", "ddt", group="neuropathy", direction="positive", rob="1"),
    rec("S6", "k4", "molecule", "ddt", group="neuropathy", direction="null", rob="1", name="p,p'-DDE"),     # records of one study differ
    rec("S1", "k4", "molecule", "chlorpyrifos", group="dementia_cognitive", direction="null", rob="3"),
    rec("S2", "k5", "class", cls="organochlorine", group="parkinson", direction="inverse", rob="not_assessable", fulltext="abstract_only"),
    rec("S7", "k5", "unspecified", group="mnd", direction="null", rob="1"),
    rec("E1", "k6", "molecule", "ddt", group="haem_cancer", design="ecological"),
    rec("E2", "k6", "molecule", "endosulfan", group="mnd", design="ecological"),
    rec("B1", "k6", "molecule", "ddt", group="genotoxicity")])


@pytest.fixture
def fig2():
    fig = _draw_fig2(FIG2_RECORDS)
    yield fig
    plt.close(fig)


def _squares(fig):
    """Every square of Fig. 2 as (column header text, row label, index in its cell, facecolour, hatch, linestyle, tier text)."""
    headers = sorted(((t.get_position()[0], t.get_text()) for t in _texts(fig, "fig2-column-header")))
    rows = [(t.get_position()[1], t.get_text().lower()) for t in _texts(fig, "fig2-row-label")]      # DEV-32: the drawn labels are capitalised (display_name); the lookups below use the data's lower case
    tiers = {(round(t.get_position()[0], 6), round(t.get_position()[1], 6)): t.get_text() for t in _texts(fig, "fig2-tier")}
    out = []
    for p in (q for q in fig.axes[0].patches if q.get_gid() == "fig2-square"):
        cx, cy = p.get_x() + p.get_width() / 2, p.get_y() + p.get_height() / 2
        column = min(headers, key=lambda h: abs(h[0] - cx))[1]
        row = min((r for r in rows if r[0] > cy), key=lambda r: r[0] - cy)[1]           # the nearest row label above the square
        out.append({"column": column, "row": row, "x": p.get_x(), "y": p.get_y(), "face": to_rgba(p.get_facecolor()), "hatch": p.get_hatch(),
                    "dashed": p.get_linestyle() == "--", "tier": tiers[(round(cx, 6), round(cy, 6))]})
    return out


def _cell(squares, row, group):
    found = [s for s in squares if s["row"] == row and s["column"] == FIG2_HEADERS[group]]
    return sorted(found, key=lambda s: (-s["y"], s["x"]))


def test_fig2_the_columns_are_the_ten_outcome_groups_in_protocol_order_evenly_spaced(fig2):
    headers = sorted((t.get_position()[0], t.get_text()) for t in _texts(fig2, "fig2-column-header"))
    assert [h for _, h in headers] == [FIG2_HEADERS[g] for g in OUTCOME_GROUPS] and len(headers) == 10      # DEV-34: Fig. 2 is drawn at print size, with these broken headings
    gaps = [b[0] - a[0] for a, b in zip(headers, headers[1:])]
    assert max(gaps) - min(gaps) < 1e-9


def test_fig2_the_divider_falls_between_the_last_cancer_column_and_the_first_neurological_one(fig2):
    headers = [x for x, _ in sorted((t.get_position()[0], t.get_text()) for t in _texts(fig2, "fig2-column-header"))]
    n = len(CANCER_GROUPS)
    assert CANCER_GROUPS == tuple(OUTCOME_GROUPS[:4]) and OUTCOME_GROUPS[4] == "parkinson"      # four cancers, then the neurological groups
    (divider,) = [a for a in fig2.axes[0].lines if a.get_gid() == "fig2-divider"]
    x = set(divider.get_xdata())
    assert len(x) == 1 and next(iter(x)) == pytest.approx((headers[n - 1] + headers[n]) / 2)
    names = {t.get_text(): t.get_position()[0] for t in _texts(fig2, "fig2-divider-label")}
    assert set(names) == {"Cancer", "Neurological"}
    assert headers[0] <= names["Cancer"] <= headers[n - 1] and names["Neurological"] >= headers[n]
    assert names["Cancer"] == pytest.approx((headers[0] + headers[n - 1]) / 2)
    assert names["Neurological"] == pytest.approx((headers[n] + headers[-1]) / 2)


def test_fig2_rows_their_class_tags_and_their_study_counts(fig2):
    labels = [t.get_text() for t in sorted(_texts(fig2, "fig2-row-label"), key=lambda t: -t.get_position()[1])]
    assert labels == ["DDT", "Chlorpyrifos", "Organochlorine (class only)", "Pesticides, unspecified"]      # DEV-32 (21 Dec 2026): acronyms in capitals, other names in sentence case
    tags = [t.get_text() for t in sorted(_texts(fig2, "fig2-row-class"), key=lambda t: -t.get_position()[1])]
    assert tags == ["organochlorine", "organophosphate"]
    counts = [t.get_text() for t in sorted(_texts(fig2, "fig2-row-count"), key=lambda t: -t.get_position()[1])]
    assert counts == ["7", "1", "1", "1"]      # ddt: S1, S3, S8, S9, S4, S5, S6 (ecological E1 and the biomarker record are not in the map)


def test_fig2_each_square_has_the_fill_hatch_and_tier_of_its_study(fig2):
    sq = _squares(fig2)
    assert len(sq) == 4 + 2 + 1 + 1 + 1 + 1 == 10        # one per study per cell: haem 4, breast 2, neuropathy, dementia, parkinson, mnd
    white, orange, blue, grey = (to_rgba(c) for c in ("#ffffff", ORANGE, BLUE, GREY))

    def mark(row, group, i):
        s = _cell(sq, row, group)[i]
        return s["face"], s["hatch"], s["dashed"], s["tier"]
    assert [_cell(sq, "ddt", "haem_cancer")[i]["tier"] for i in range(4)] == ["2", "1", "3", "-"]        # S1, S3, S8, S9 (sorted by study id)
    assert mark("ddt", "haem_cancer", 0) == (orange, None, False, "2")                  # positive
    assert mark("ddt", "haem_cancer", 1) == (blue, None, False, "1")                    # inverse
    assert mark("ddt", "haem_cancer", 2) == (grey, None, False, "3")                    # null
    assert mark("ddt", "haem_cancer", 3) == (orange, None, False, "-")                  # positive, risk of bias not assessable: a dash
    assert mark("ddt", "breast_cancer", 0) == (white, "////", False, "2")               # mixed: hatched
    assert mark("ddt", "breast_cancer", 1) == (white, None, True, "3")                  # not reported: empty, dashed edge
    assert mark("ddt", "neuropathy", 0) == (white, "////", False, "1")                  # records differ: hatched like mixed
    assert mark("chlorpyrifos", "dementia_cognitive", 0) == (grey, None, False, "3")
    assert mark("organochlorine (class only)", "parkinson", 0) == (blue, None, False, "-")
    assert mark("pesticides, unspecified", "mnd", 0) == (grey, None, False, "1")


def test_fig2_a_fourth_study_in_a_cell_wraps_to_a_second_line_under_the_first(fig2):
    cell = _cell(_squares(fig2), "ddt", "haem_cancer")
    xs = [s["x"] for s in cell]
    assert xs[0] < xs[1] < xs[2] and xs[3] == xs[0]
    assert cell[0]["y"] == cell[1]["y"] == cell[2]["y"] > cell[3]["y"]


def test_fig2_the_footer_gives_the_counts_and_says_ecological_studies_are_left_out(fig2):
    notes = [t.get_text() for t in sorted(_texts(fig2, "fig2-note"), key=lambda t: -t.get_position()[1])]
    notes = [" ".join(n.split()) for n in notes]      # DEV-34: the two notes are wrapped to the printed width
    assert notes[0].startswith("Each square is one study; the number inside is its risk-of-bias tier (1 lowest risk, 3 highest; - = not assessable")
    assert notes[1] == ("Main layer, individual-level designs: 9 studies, 11 records. "
                        "Ecological studies are not shown (n = 2); the biomarker layer is in Table S5 of the supplementary material.")
    legend = [t.get_text() for t in fig2.legends[0].get_texts()]
    assert legend == ["Higher in the exposed (positive)", "Lower in the exposed (inverse)", "No difference (null)",
                      "Mixed, or records of one study differ", "Direction not reported"]


# ---- the words on the figures, as literals (a swap of two labels must fail, so none is compared with the dict it is drawn from) ----------

def test_the_outcome_labels_are_these_words_for_these_groups():
    assert OUTCOME_LABELS == {
        "haem_cancer": "Haematological\ncancer", "breast_cancer": "Breast\ncancer", "other_solid_cancer": "Other solid\ncancer",
        "childhood_cancer": "Childhood\ncancer", "parkinson": "Parkinson's\ndisease", "dementia_cognitive": "Dementia,\ncognition",
        "mnd": "Motor neurone\ndisease", "neuropathy": "Peripheral\nneuropathy", "neurodevelopment": "Neuro-\ndevelopment",
        "adult_function": "Adult neuro-\nlogical function"}


def test_the_group_labels_are_these_words_for_these_register_statuses():
    assert GROUP_LABELS == {"registered": "Registered", "banned_or_withdrawn": "Banned or withdrawn",
                            "refused_or_never_registered": "Refused or never registered", "class_only": "Class only, no molecule",
                            "unspecified": "Unspecified pesticides"}


def test_fig2_draws_these_column_headings_left_to_right(fig2):
    headers = [t.get_text() for _, t in sorted((t.get_position()[0], t) for t in _texts(fig2, "fig2-column-header"))]
    # DEV-34: drawn at print size, ten headings across 17.5 cm, so each is broken into short lines (read with the line breaks as spaces and the hyphen breaks closed they are the same ten words)
    assert [h.replace("-\n", "").replace("\n", " ") for h in headers] == [
        "Haematological cancer", "Breast cancer", "Other solid cancer", "Childhood cancer", "Parkinson's disease", "Dementia, cognition",
        "Motor neurone disease", "Peripheral neuropathy", "Neurodevelopment", "Adult neurological function"]


def test_fig3_draws_these_bar_names_top_down_and_these_axis_ticks(fig3):
    left, right = _axes(fig3)
    names = [t.get_text() for _, t in sorted(zip(left.get_yticks(), left.get_yticklabels()), reverse=True)]
    assert names == ["Registered", "Banned or withdrawn", "Refused or never registered", "Class only, no molecule", "Unspecified pesticides"]
    assert list(right.get_xticks()) == [0, 0.25, 0.5, 0.75, 1.0]
    assert [t.get_text() for t in right.get_xticklabels()] == ["0%", "25%", "50%", "75%", "100%"]      # the tick text belongs to its position


def test_fig2_each_legend_swatch_sits_beside_its_own_words(fig2):
    legend = fig2.legends[0]
    white = to_rgba("#ffffff")
    ink, muted = to_rgba("#191919"), to_rgba("#666666")          # the "not reported" swatch has the muted (and dashed) edge, the others ink
    pairs = [(t.get_text(), to_rgba(h.get_facecolor()), h.get_hatch(), to_rgba(h.get_edgecolor())) for t, h in zip(legend.get_texts(), legend.legend_handles)]
    assert pairs == [("Higher in the exposed (positive)", to_rgba(ORANGE), None, ink),
                     ("Lower in the exposed (inverse)", to_rgba(BLUE), None, ink),
                     ("No difference (null)", to_rgba(GREY), None, ink),
                     ("Mixed, or records of one study differ", white, "////", ink),
                     ("Direction not reported", white, None, muted)]
