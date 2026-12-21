"""Task 36 (DEV-32, 21 December 2026): Fig. 1, Fig. 2 and the correspondence plot are relabelled for the journal, and nothing but labels changes.

  Fig. 1  plain names for the search keys and the reason codes, a footnote that names no file and no deviation (`pem.figures.fig1_boxes(plain=True)`, `pem.figures_combined`)
  Fig. 2  acronym-style molecule names in capitals, every other row label in sentence case (`pem.figures.display_name`; `fig2_data` is unchanged)
  CA plot a label no longer touches a marker (`pem.exploratory_figures._labels(margin=, pins=)`)

The numbers: the committed tables the figures are drawn from are byte-identical to the commit before the figures were drawn from them (BASE), and the numbers in a relabelled box are
exactly those of the unlabelled one.
"""
import importlib
import re
import subprocess
from pathlib import Path

import matplotlib
import matplotlib.text
import pandas as pd
import pytest

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from pem import exploratory_figures as ef  # noqa: E402
from pem import figures as fg  # noqa: E402
from pem.figures_combined import ARM_FOOTNOTE, FIG1_FOOTNOTE, _draw_fig1_combined, fig1_combined_boxes  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BASE_COMMIT = "e7edb7f"
t11 = importlib.import_module("11_tables")


@pytest.fixture(scope="module")
def flow():
    return t11.flow_of(t11.load_inputs(ROOT))


@pytest.fixture(scope="module")
def drawn(flow):
    fig = _draw_fig1_combined(flow)
    texts = [t.get_text() for t in fig.axes[0].texts]
    yield texts
    plt.close(fig)


# ---- Fig. 1: the words -------------------------------------------------------------------------------------------------------

def test_fig1_says_the_search_keys_and_reason_codes_in_plain_words(drawn):
    text = " ".join("\n".join(drawn).replace("\u00a0", " ").split())      # DEV-34: the reasons of a removal box are joined into wrapped lines, each "reason: n" tied with no-break spaces
    for plain in ("PubMed, main string: 1810", "Europe PMC, main string: 1796", "PubMed, biomarker string: 1230", "Europe PMC, biomarker string: 1143", "Hand search of journal issues: 347",
                  "acute poisoning: 5", "animal or in vitro study: 29", "outcome out of scope: 18", "no pesticide exposure: 4", "country filter: 10852"):
        assert plain in text, plain
    for code in ("main_pubmed", "main_europepmc", "biomarker_pubmed", "biomarker_europepmc", "handsearch", "acute_poisoning", "out_of_scope_outcome", "no_pesticide_exposure",
                 "animal_or_in_vitro", "india_not_separable", "country_filter", "poisoning_sequelae"):
        assert code not in text, code


def test_fig1_has_no_underscore_and_names_no_file_or_deviation(drawn):
    text = "\n".join(drawn)
    assert "_" not in text
    for banned in ("DEV-", "prisma.csv", ".csv", ".py"):
        assert banned not in text, banned
    assert "registered protocol" in text and "deviations logged" in text
    assert "DEV-" not in FIG1_FOOTNOTE + ARM_FOOTNOTE


def test_the_registered_figure_keeps_its_internal_names():
    """`fig1_boxes` without `plain` is the registered figure's text, unchanged: its footnote still names DEV-8 (tests/test_figures.py)."""
    assert "DEV-8" in fg.FIG1_FOOTNOTE
    flow = pd.DataFrame([{"section": "identification", "line": "identified:main_pubmed", "n": 8, "non_english": None, "language_unknown": None, "note": ""}])
    with pytest.raises(ValueError):                       # an incomplete flow is still refused, plain or not
        fg.fig1_boxes(flow, plain=True)


def test_plain_name_falls_back_to_underscores_read_as_spaces():
    assert fg.plain_name("some_new_reason") == "some new reason" and fg.plain_name("handsearch", fg.SEARCH_NAMES) == "Hand search of journal issues"


# ---- Fig. 1: the numbers are the same -------------------------------------------------------------------------------------

def _numbers(boxes):
    return re.findall(r"\d+", "\n".join(line for part in boxes for row in part for side in row for line in side))


def test_the_numbers_in_the_relabelled_boxes_are_those_of_the_unlabelled_ones(flow):
    raw = fg.fig1_boxes(flow)[:4]
    plain = fg.fig1_boxes(flow, plain=True)[:4]
    assert _numbers([raw]) == _numbers([plain]) and len(_numbers([plain])) > 40
    assert [[len(side) for side in row] for row in raw] == [[len(side) for side in row] for row in plain]      # same lines in every box, only worded differently
    combined = fig1_combined_boxes(flow)
    assert _numbers([combined["a"]]) == _numbers([plain])
    for token in ("157", "127", "30", "144", "301", "187", "114"):
        assert token in "\n".join(combined["final"])


def _base_blob(name):
    return subprocess.run(["git", "cat-file", "blob", f"{BASE_COMMIT}:{name}"], cwd=ROOT, capture_output=True).stdout


@pytest.mark.skipif(subprocess.run(["git", "rev-parse", "--verify", f"{BASE_COMMIT}^{{commit}}"], cwd=ROOT, capture_output=True).returncode != 0, reason="commit e7edb7f is not in this clone")
@pytest.mark.parametrize("name", ["outputs/table1.csv", "outputs/table2.csv", "outputs/table3.csv", "outputs/table4.csv", "outputs/headline.json", "data/extraction/records_combined.csv"])
def test_the_tables_that_feed_fig1_and_fig2_are_byte_identical_to_the_commit_before_the_relabelling(name):
    blob = _base_blob(name)
    assert blob, name
    assert (ROOT / name).read_bytes().replace(b"\r\n", b"\n") == blob.replace(b"\r\n", b"\n")      # a Windows checkout may turn LF into CRLF: the content is pinned


# DEV-33 (21 Dec 2026): the author's re-check turns D017 into a held decision, so FOUR of the files that feed Fig. 1 changed by exactly the lines that count it. Every other line is the
# bytes of the commit before the relabelling, and Tables 1-4, the headline and the records (above) did not move at all.
HELD_LINES = {"outputs/prisma.csv": ("arm_excluded:no_comparison", "arm_excluded:insufficient_information"),
              "outputs/prisma_backward.csv": ("excluded:no_comparison", "excluded:insufficient_information"),
              "data/extraction/reconcile_counts_combined.csv": ("insufficient_information_provisional_holds",),
              "data/extraction/reconcile_counts_backward.csv": ("author_exclusions", "coded_blank_excluded_by_author", "coded_blank_held", "held_eligibility_blank_rule_cannot_decide",
                                                                "provisional_holds", "provisional_overrides_applied")}


@pytest.mark.skipif(subprocess.run(["git", "rev-parse", "--verify", f"{BASE_COMMIT}^{{commit}}"], cwd=ROOT, capture_output=True).returncode != 0, reason="commit e7edb7f is not in this clone")
@pytest.mark.parametrize("name", sorted(HELD_LINES))
def test_the_four_tables_the_held_paper_moves_differ_from_the_relabelling_commit_only_in_the_held_lines(name):
    now = (ROOT / name).read_bytes().replace(b"\r\n", b"\n").decode().splitlines()
    then = _base_blob(name).replace(b"\r\n", b"\n").decode().splitlines()
    moved = [line for line in set(now) ^ set(then)]
    assert moved and all(any(key in line for key in HELD_LINES[name]) for line in moved), moved


# ---- Fig. 2 -------------------------------------------------------------------------------------------------------------------

def test_display_name_capitalises_acronyms_and_sentence_cases_the_rest():
    assert [fg.display_name(x) for x in ("hch", "ddt", "dde", "ddd", "2,4-d", "2,4,5-t", "mcpa", "epn", "tca")] == ["HCH", "DDT", "DDE", "DDD", "2,4-D", "2,4,5-T", "MCPA", "EPN", "TCA"]
    assert [fg.display_name(x) for x in ("endosulfan", "lambda-cyhalothrin", "parathion-methyl", "1,2-dichloropropane", "organochlorine (class only)", "pesticides, unspecified")] == [
        "Endosulfan", "Lambda-cyhalothrin", "Parathion-methyl", "1,2-Dichloropropane", "Organochlorine (class only)", "Pesticides, unspecified"]


def test_fig2_data_is_not_relabelled_and_the_drawing_shows_the_capitalised_labels():
    inputs = t11.load_inputs(ROOT)
    from pem.combined import split_unresolved
    records, _ = split_unresolved(inputs["records"])
    d = fg.fig2_data(records)
    labels = [r["label"] for r in d["rows"]]
    assert labels == [x.lower() if x.lower() in fg.ACRONYM_NAMES else x for x in labels] and all(x == x.lower() or x[0].isdigit() for x in labels)      # the data keeps lower case
    fig = fg._draw_fig2(records)
    try:
        drawn = [t.get_text() for t in fig.axes[0].texts if t.get_gid() == "fig2-row-label"]
        assert drawn == [fg.display_name(x) for x in labels]
        assert {"HCH", "DDT"} <= set(drawn) and "hch" not in drawn and "ddt" not in drawn and "Endosulfan" in drawn
        assert sum(1 for p in fig.axes[0].patches if p.get_gid() == "fig2-square") == sum(len(c) for r in d["rows"] for c in r["cells"].values())      # one square per study per cell, as before
        assert (d["n_studies"], d["n_records"]) == (72, 187)
    finally:
        plt.close(fig)


# ---- the correspondence plot -----------------------------------------------------------------------------------------------

def _overlap(a, b):
    return not (a.x1 < b.x0 or a.x0 > b.x1 or a.y1 < b.y0 or a.y0 > b.y1)


def test_a_label_keeps_clear_of_a_large_marker_by_the_margin():
    fig, ax = plt.subplots(figsize=(6, 4), dpi=100)
    ax.scatter([0], [0], s=900)
    ax.set_xlim(-1, 1)
    ax.set_ylim(-1, 1)
    notes = ef._labels(ax, [(0, 0)], ["big marker"], radii=[15], margin=3)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    c = ax.transData.transform((0, 0))
    r = (15 + 3) * fig.dpi / 72
    from matplotlib.transforms import Bbox
    mark = Bbox([[c[0] - r, c[1] - r], [c[0] + r, c[1] + r]])
    assert not _overlap(notes[0].get_window_extent(renderer), mark)          # margin 3 points beyond the marker's own radius
    plt.close(fig)


def test_a_pin_is_tried_first_and_pinned_labels_are_placed_before_the_others():
    fig, ax = plt.subplots(figsize=(6, 4), dpi=100)
    ax.scatter([-0.5, 0.5], [0, 0])
    ax.set_xlim(-1, 1)
    ax.set_ylim(-1, 1)
    notes = ef._labels(ax, [(-0.5, 0), (0.5, 0)], ["left", "right"], radii=[4, 4], pins={"right": (0, 12, "center", "bottom")})
    right = notes[1]
    assert right.get_ha() == "center" and right.get_va() == "bottom" and right.xyann[1] > 0 and right.xyann[0] == 0          # the pin was free, so it was taken
    plt.close(fig)


def test_the_committed_ca_figure_pins_the_one_label_that_touched_a_marker():
    assert ef.CA_PINS == {"main_plus_biomarker": {"Adult neurological function": (0, 11, "center", "bottom")}}


# ---- the six exploratory figures (DEV-33, release 1.0.1) -----------------------------------------------------------------------
# The text of every drawn figure is read from the figure object (the `_save` of the module is replaced for the run), because a PNG says nothing to a test: an internal token or a
# lower-case acronym would pass every other check.

@pytest.fixture(scope="module")
def exploratory_drawn(tmp_path_factory):
    captured = {}
    real = ef._save

    def keep(fig, path):
        fig.canvas.draw()
        captured[Path(path).name] = fig
        return real(fig, path)

    ef._save = keep
    try:
        importlib.import_module("23_exploratory").build(ROOT, tmp_path_factory.mktemp("s_figs"))
    finally:
        ef._save = real
    return captured


def _texts(fig):
    out = []
    for t in fig.findobj(matplotlib.text.Text):
        s = t.get_text().strip()
        if s and t.get_visible():
            out.append(s)
    return out


INTERNAL = (re.compile(r"_"), re.compile(r"DEV-\d"), re.compile(r"[Ss]tudy \d\d"), re.compile(r"\.(csv|py|json|md)\b"), re.compile(r"\brob_|\bbm_|\bohat\b"))


def test_no_exploratory_figure_shows_an_internal_token(exploratory_drawn):
    assert len(exploratory_drawn) == 6
    for name, fig in exploratory_drawn.items():
        for text in _texts(fig):
            for pattern in INTERNAL:
                assert not pattern.search(text), (name, text)


def test_s1_to_s3_write_molecule_names_as_fig_2_does(exploratory_drawn):
    acronyms = re.compile(r"^(hch|ddt|dde|ddd|epn|mcpa|tca|2,4-d|2,4,5-t)\b")
    for name in ("figS_exploratory_concentration.png", "figS_exploratory_network.png", "figS_exploratory_hazardspace.png"):
        texts = _texts(exploratory_drawn[name])
        assert not [t for t in texts if acronyms.match(t)], (name, [t for t in texts if acronyms.match(t)])
    assert {"HCH", "DDT"} <= set(_texts(exploratory_drawn["figS_exploratory_concentration.png"]))
    assert any(re.match(r"^HCH\s+\(", t) for t in _texts(exploratory_drawn["figS_exploratory_network.png"]))
    assert any(re.match(r"^HCH\s+\(", t) for t in _texts(exploratory_drawn["figS_exploratory_hazardspace.png"]))


def test_s3_panel_a_names_no_study_number(exploratory_drawn):
    texts = _texts(exploratory_drawn["figS_exploratory_hazardspace.png"])
    assert "A. Register frame of 226 graded pesticides in hazard space, with the studied pesticides" in texts
    assert not [t for t in texts if "study 25" in t]


def test_s6_names_the_risk_of_bias_domain_in_words(exploratory_drawn):
    texts = _texts(exploratory_drawn["figS_exploratory_dag.png"])
    assert "Confounders and effect modifiers (risk-of-bias domain: confounding)" in texts
    assert not [t for t in texts if "rob_" in t or "scored under" in t]


def test_s4_panel_a_draws_the_triazine_row_and_the_residual_bucket_as_one_labelled_point(exploratory_drawn):
    fig = exploratory_drawn["figS_exploratory_ca.png"]
    a, b = fig.axes[0], fig.axes[1]
    labels = [t.get_text() for t in a.texts]
    assert "Triazine = Other (supplementary)" in labels and not [t for t in labels if t.startswith("Other (supplementary)")]     # the two coincide in panel A
    assert "Other (supplementary)" in [t.get_text() for t in b.texts] and "Triazine" in [t.get_text() for t in b.texts]          # they do not in panel B
    renderer = fig.canvas.get_renderer()
    for ax in (a, b):
        boxes = [(t.get_text(), t.get_window_extent(renderer)) for t in ax.texts]
        for i, (n1, b1) in enumerate(boxes):
            for n2, b2 in boxes[i + 1:]:
                assert not (b1.x1 > b2.x0 and b2.x1 > b1.x0 and b1.y1 > b2.y0 and b2.y1 > b1.y0), (n1, n2)           # no two labels overlap
