"""Phase 2, Task 12: the three figures. The data behind each figure is tested apart from the drawing; the PNGs are looked at."""
import pandas as pd
import pytest
from p12_fixtures import FULLTEXT, HANDSEARCH_LOG, PAPER_STATUS, POOL, RECORDS, RETRACTIONS, ROUTES, SEARCH_LOG, rec, records_frame

from pem.figures import fig1_boxes, fig2_data, fig3_data, make_fig1, make_fig2, make_fig3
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


def test_fig1_boxes_carry_the_flow_numbers_and_the_language_counts():
    boxes = " ".join(" ".join(b) for row in fig1_boxes(FLOW) for b in row if b)
    n = FLOW.set_index("line")["n"]
    for line in ("identified", "excluded_title_abstract", "full_text_sought", "abstract_only", "retracted", "included_studies"):
        assert str(int(n[line])) in boxes
    assert "non-English" in boxes and "language unknown" in boxes
    assert "poisoning" in boxes.lower() and "abstract only" in boxes.lower()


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
