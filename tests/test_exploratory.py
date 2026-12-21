"""Task 35 (DEV-31): the EXPLORATORY analytics, post hoc and not pre-registered (src/pem/exploratory.py, src/pem/exploratory_figures.py, src/23_exploratory.py).

Four groups of tests:
  1. the statistics, written by hand because requirements carry no scipy: each is checked against a value worked out by hand and, where scipy is installed, against scipy;
  2. the encodings and builders on small fixtures;
  3. the committed data: the exploratory numbers reconcile with the registered tables (they read the same records and may not disagree with them);
  4. the guarantee that matters most: the registered analysis is NOT touched (hashes pinned at the commit before this task; the step writes only `exploratory_*` / `figS_exploratory_*` files).
"""
import importlib
import json
import math
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pem import exploratory as ex

ROOT = Path(__file__).resolve().parents[1]
BASE_COMMIT = "e7edb7f"     # the last commit before Task 35: the registered outputs below are pinned to it


# ---- 1. statistics -----------------------------------------------------------------------------------------------------

def test_clopper_pearson_known_values():
    lo, hi = ex.clopper_pearson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(1 - 0.025 ** (1 / 10), abs=1e-9)           # 0.3085
    lo, hi = ex.clopper_pearson(10, 10)
    assert hi == 1.0 and lo == pytest.approx(0.025 ** (1 / 10), abs=1e-9)
    lo, hi = ex.clopper_pearson(2, 35)
    assert lo == pytest.approx(0.00702, abs=2e-4) and hi == pytest.approx(0.1916, abs=2e-4)


def test_clopper_pearson_agrees_with_scipy():
    stats = pytest.importorskip("scipy.stats")
    for k, n in [(1, 5), (5, 226), (186, 301), (9, 301), (74, 301), (0, 3), (3, 3)]:
        lo, hi = ex.clopper_pearson(k, n)
        ref = stats.binomtest(k, n).proportion_ci(confidence_level=0.95, method="exact")
        assert lo == pytest.approx(ref.low, abs=1e-7) and hi == pytest.approx(ref.high, abs=1e-7)


def test_fisher_two_sided_by_hand_and_min_attainable_p():
    assert ex.fisher_exact_two_sided(3, 1, 1, 3) == pytest.approx(34 / 70, abs=1e-12)    # the tea-tasting table: p = 0.4857
    assert ex.fisher_exact_two_sided(1, 0, 0, 5) == pytest.approx(1 / 6, abs=1e-12)
    assert ex.fisher_min_p(1, 0, 0, 5) == pytest.approx(1 / 6, abs=1e-12)                  # margins (1,5) x (1,5): no table gets below 1/6
    assert ex.fisher_min_p(3, 1, 1, 3) == pytest.approx(2 * 1 / 70, abs=1e-12)             # the most extreme table 4,0,0,4 has p = 2/70


def test_fisher_and_odds_ratio_interval_agree_with_scipy():
    stats = pytest.importorskip("scipy.stats")
    for table in [(2, 8, 3, 213), (0, 5, 5, 216), (1, 30, 4, 191), (5, 5, 5, 5), (3, 1, 1, 3)]:
        a, b, c, d = table
        assert ex.fisher_exact_two_sided(a, b, c, d) == pytest.approx(stats.fisher_exact([[a, b], [c, d]])[1], rel=1e-9)
    for table in [(2, 8, 3, 213), (1, 30, 4, 191), (5, 5, 5, 5), (3, 1, 1, 3)]:
        a, b, c, d = table
        lo, hi = ex.fisher_odds_ratio_ci(a, b, c, d)
        ref = stats.contingency.odds_ratio([[a, b], [c, d]], kind="conditional").confidence_interval(0.95)
        assert lo == pytest.approx(ref.low, rel=1e-4) and hi == pytest.approx(ref.high, rel=1e-4)


def test_odds_ratio_interval_is_open_at_the_edges():
    lo, hi = ex.fisher_odds_ratio_ci(0, 5, 5, 216)          # nothing flagged was studied: the lower limit is 0
    assert lo == 0.0 and 0 < hi < math.inf
    lo, hi = ex.fisher_odds_ratio_ci(5, 0, 0, 5)            # the upper limit is infinite
    assert hi == math.inf and lo > 1


def test_holm_by_hand():
    assert ex.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert ex.holm([0.5]) == [0.5] and ex.holm([]) == []
    assert ex.holm([0.4, 0.5, 0.9]) == pytest.approx([1.0, 1.0, 1.0])          # capped at 1, kept monotone


def test_concentration_indices_by_hand():
    assert ex.gini([1, 1, 1, 1]) == pytest.approx(0.0) and ex.hhi([1, 1, 1, 1]) == pytest.approx(0.25)
    assert ex.gini([0, 0, 0, 4]) == pytest.approx(0.75) and ex.hhi([0, 0, 0, 4]) == pytest.approx(1.0)
    assert ex.top_share([5, 4, 3, 2, 1, 1, 1, 1], 5) == pytest.approx(15 / 18)
    assert ex.top_share([3, 1], 5) == pytest.approx(1.0)


def test_kendall_tau_b_and_the_seeded_permutation_p():
    assert ex.kendall_tau_b([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert ex.kendall_tau_b([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    x = [1.0, 2.0, 2.0, 3.0, 5.0, 8.0, 9.0, 4.0, 7.0, 6.0]
    y = [3.0, 1.0, 2.0, 2.0, 7.0, 5.0, 8.0, 4.0, 4.0, 9.0]
    stats = pytest.importorskip("scipy.stats")
    assert ex.kendall_tau_b(x, y) == pytest.approx(stats.kendalltau(x, y).statistic, abs=1e-12)
    p1, p2 = ex.kendall_permutation_p(x, y, n_perm=2000, seed=27), ex.kendall_permutation_p(x, y, n_perm=2000, seed=27)
    assert p1 == p2 and 0 < p1 <= 1                         # deterministic
    assert ex.kendall_permutation_p([1, 2, 3, 4, 5, 6, 7, 8], [1, 2, 3, 4, 5, 6, 7, 8], n_perm=5000, seed=1) < 0.001


def test_pca_is_deterministic_orthogonal_and_explains_all_variance():
    rng = np.random.default_rng(3)
    X = rng.normal(size=(40, 5)) @ rng.normal(size=(5, 5))
    a, b = ex.pca(X), ex.pca(X)
    assert np.allclose(a["scores"], b["scores"]) and sum(a["explained"]) == pytest.approx(1.0)
    assert np.allclose(a["scores"].T @ a["scores"], np.diag(np.diag(a["scores"].T @ a["scores"])), atol=1e-8)
    eig = np.sort(np.linalg.eigvalsh(np.corrcoef(X, rowvar=False)))[::-1] / 5
    assert np.allclose(a["explained"], eig)
    assert np.allclose(ex.pca_project(a, X), a["scores"])
    assert all(a["loadings"][np.argmax(np.abs(a["loadings"][:, k])), k] > 0 for k in range(5))      # the sign convention


def test_correspondence_analysis_total_inertia_is_chi_square_over_n():
    table = pd.DataFrame([[10, 5, 2], [3, 8, 6], [1, 2, 9], [4, 4, 4]], index=list("abcd"), columns=["x", "y", "z"])
    res = ex.correspondence_analysis(table)
    n = table.to_numpy().sum()
    expected = table.to_numpy() / n
    r, c = expected.sum(1), expected.sum(0)
    chi2 = (((table.to_numpy() - n * np.outer(r, c)) ** 2) / (n * np.outer(r, c))).sum()
    assert res["total_inertia"] == pytest.approx(chi2 / n) and sum(res["inertia"]) == pytest.approx(chi2 / n)
    assert len(res["inertia"]) == 2 and sum(res["pct"]) == pytest.approx(100.0)       # min(4,3) - 1 dimensions
    # the weighted mean of the row coordinates on each axis is zero
    assert np.allclose(res["row_mass"] @ res["row_coords"], 0, atol=1e-10)
    # a supplementary row that is proportional to a real row lands where that row does, and adds no inertia
    sup = ex.correspondence_analysis(table, supplementary=pd.DataFrame([table.loc["b"] * 3], index=["b3"]))
    assert np.allclose(sup["sup_coords"][0], sup["row_coords"][1]) and sup["total_inertia"] == pytest.approx(res["total_inertia"])


def test_ca_drops_empty_rows_and_columns_and_says_so():
    table = pd.DataFrame([[3, 0, 1], [0, 0, 0], [2, 0, 5]], index=["a", "b", "c"], columns=["x", "y", "z"])
    res = ex.correspondence_analysis(table)
    assert res["rows"] == ["a", "c"] and res["cols"] == ["x", "z"]


# ---- 2. encodings and small builders -----------------------------------------------------------------------------------

def test_hazard_encoding():
    e = ex.encode_hazard({"iarc_group": "2A", "epa_descriptor": "Likely To Be Carcinogenic To Humans.", "clp_carc": "1B",
                          "clp_stot_re_ns": "yes", "who_class": "Ib", "ache_inhibitor": "yes"})
    assert e == {"iarc": 2, "epa": 2, "clp_carc": 2, "stot_ns": 1, "who": 3, "ache": 1}
    e = ex.encode_hazard({"iarc_group": "3", "epa_descriptor": "Not Likely To Be Carcinogenic To Humans.", "clp_carc": "",
                          "clp_stot_re_ns": "", "who_class": "U", "ache_inhibitor": False})
    assert e == {"iarc": 0, "epa": 0, "clp_carc": 0, "stot_ns": 0, "who": 0, "ache": 0}
    e = ex.encode_hazard({"iarc_group": "2B | 3", "epa_descriptor": "Group C--Possible Human Carcinogen.", "clp_carc": "2",
                          "clp_stot_re_ns": "", "who_class": "II", "ache_inhibitor": "True"})
    assert e == {"iarc": 1, "epa": 1, "clp_carc": 1, "stot_ns": 0, "who": 2, "ache": 1}
    e = ex.encode_hazard({"iarc_group": "not matched", "epa_descriptor": "not matched", "clp_carc": "", "clp_stot_re_ns": "",
                          "who_class": "O", "ache_inhibitor": "False"})
    assert e["iarc"] == 0 and e["epa"] == 0 and e["who"] == 0 and ex.n_not_matched({"iarc_group": "not matched", "epa_descriptor": "not matched"}) == 2


def test_attribute_flags():
    flags = ex.attribute_flags({"iarc": 0, "epa": 1, "clp_carc": 0, "stot_ns": 0, "who": 2, "ache": 0}, tier="3")
    assert flags == {"iarc_1_2A_2B": 0, "epa_carc_potential": 1, "clp_carc_any": 0, "any_carc_descriptor": 1, "clp_stot_re_ns": 0,
                     "who_Ia_Ib_II": 1, "ache_inhibitor": 0, "study25_tier3": 1}


def _records(rows):
    cols = ["study_id", "layer", "design_group", "level", "active", "cls", "outcome_group", "direction", "rob_tier", "record_id", "state", "exposure_route",
            "effect_measure", "estimate", "ci_low", "ci_high"]
    frame = pd.DataFrame(rows, columns=cols[:len(rows[0])])
    for c in cols:
        if c not in frame:
            frame[c] = ""
    return frame[cols]


def test_effect_records_need_a_ratio_and_both_interval_ends():
    rec = _records([
        ["S1", "main", "case_control", "molecule", "ddt", "organochlorine", "breast_cancer", "positive", "2", "r1", "", "", "OR", "2.0", "1.0", "4.0"],
        ["S2", "main", "case_control", "molecule", "ddt", "organochlorine", "breast_cancer", "positive", "2", "r2", "", "", "OR", "2.0", "", ""],
        ["S3", "main", "case_control", "molecule", "ddt", "organochlorine", "breast_cancer", "null", "2", "r3", "", "", "beta", "0.5", "0.1", "0.9"],
        ["S4", "main", "case_control", "molecule", "ddt", "organochlorine", "breast_cancer", "null", "2", "r4", "", "", "RR", "5", "1", "4"],      # estimate outside its interval
        ["S5", "main", "case_control", "molecule", "ddt", "organochlorine", "breast_cancer", "null", "2", "r5", "", "", "OR", "0.5", "0.25", "1.0"],
    ])
    got = ex.effect_records(rec)
    assert list(got["record_id"]) == ["r1", "r5"]
    assert got.loc[got.record_id == "r1", "log_estimate"].iloc[0] == pytest.approx(math.log(2))
    assert got.loc[got.record_id == "r1", "se"].iloc[0] == pytest.approx((math.log(4) - math.log(1)) / (2 * 1.959964), rel=1e-6)
    assert ex.effect_exclusions(rec) == {"not_a_ratio": 1, "no_interval": 1, "estimate_outside_interval": 1}


def test_small_study_asymmetry_is_computed_only_from_ten_records():
    rng = np.random.default_rng(1)
    rows = []
    for i in range(12):
        est = float(np.exp(rng.normal(0.5, 0.3)))
        rows.append(["S%d" % i, "main", "case_control", "molecule", "ddt", "organochlorine", "breast_cancer", "positive", "2", "r%d" % i, "", "", "OR",
                     f"{est:.3f}", f"{est / 1.8:.3f}", f"{est * 1.8:.3f}"])
    rows.append(["S99", "main", "case_control", "molecule", "ddt", "organochlorine", "parkinson", "positive", "2", "rp", "", "", "OR", "2", "1.1", "3.6"])
    table = ex.small_study(ex.effect_records(_records(rows)))
    done = table.set_index("outcome_group")
    assert done.loc["breast_cancer", "computed"] and done.loc["breast_cancer", "n_usable"] == 12
    assert not done.loc["parkinson", "computed"] and math.isnan(done.loc["parkinson", "tau"]) and "fewer than 10" in done.loc["parkinson", "note"]


def test_direction_table_counts_and_exact_intervals():
    rows = [["S%d" % i, "main", "case_control", "molecule", "ddt", "organochlorine", "breast_cancer", d, t, "r%d" % i]
            for i, (d, t) in enumerate([("positive", "2"), ("positive", "2"), ("null", "3"), ("inverse", "3"), ("mixed", "1")])]
    table = ex.direction_table(_records(rows))
    all_pos = table[(table.stratum == "all records") & (table.direction == "positive")].iloc[0]
    assert (all_pos.n, all_pos.of) == (2, 5) and all_pos.share == pytest.approx(0.4)
    assert (all_pos.ci_low, all_pos.ci_high) == pytest.approx(ex.clopper_pearson(2, 5))
    t3 = table[(table.stratum == "rob_tier 3")]
    assert set(t3.direction) == {"positive", "null", "inverse", "mixed", "not_reported"} and t3.groupby("stratum")["n"].sum().iloc[0] == 2


def test_network_edges_count_a_study_once_per_node_and_outcome():
    rows = [["S1", "main", "case_control", "molecule", "ddt", "organochlorine", "breast_cancer", "positive", "2", "a"],
            ["S1", "main", "case_control", "molecule", "ddt", "organochlorine", "breast_cancer", "null", "2", "b"],
            ["S2", "main", "case_control", "molecule", "ddt", "organochlorine", "breast_cancer", "positive", "2", "c"],
            ["S2", "main", "case_control", "class", "", "organophosphate", "parkinson", "inverse", "2", "d"],
            ["S3", "main", "case_control", "unspecified", "", "", "parkinson", "positive", "2", "e"]]
    edges, n_unspecified = ex.network_edges(_records(rows))
    e = edges.set_index(["node", "outcome_group"])
    assert e.loc[("ddt", "breast_cancer"), "n_studies"] == 2 and e.loc[("ddt", "breast_cancer"), "n_records"] == 3
    assert e.loc[("ddt", "breast_cancer"), "positive_share"] == pytest.approx(2 / 3)
    assert ("class: organophosphate", "parkinson") in e.index and n_unspecified == 1 and len(edges) == 2


# ---- 3. the committed data ---------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    step = importlib.import_module("23_exploratory")
    out = tmp_path_factory.mktemp("exploratory")
    result = step.build(ROOT, out)
    return out, result


def test_the_molecule_counts_are_the_registered_tables_counts(built):
    """The exploratory step reads the same records as Table 2: a molecule's studies there are Table 2's `n_studies`."""
    out, _ = built
    t2 = pd.read_csv(ROOT / "outputs" / "table2.csv", dtype=str, keep_default_na=False).set_index("active")["n_studies"].astype(int)
    frame = pd.read_csv(out / "exploratory_hazard_frame.csv", dtype=str, keep_default_na=False)
    studied = frame[frame["n_studies_main"].astype(int) > 0].set_index("active")["n_studies_main"].astype(int)
    assert studied.to_dict() == t2.to_dict() and len(studied) == 29


def test_the_hazard_frame_is_the_226_study_25_pesticides_plus_the_studied_ones_outside_it(built):
    out, h = built
    frame = pd.read_csv(out / "exploratory_hazard_frame.csv", dtype=str, keep_default_na=False)
    assert (frame["in_frame"] == "True").sum() == 226 and len(frame) == 226 + 24
    assert frame.loc[frame["in_frame"] == "True", "tier"].value_counts().to_dict() == {"2": 91, "1": 75, "3": 35, "data_poor": 25}
    assert h["hazard_frame"]["n_frame"] == 226 and h["hazard_frame"]["n_studied_in_frame"] == 5 and h["hazard_frame"]["n_studied_outside_frame"] == 24
    assert h["hazard_frame"]["n_tier3_studied"] == 2 and h["hazard_frame"]["n_tier3_unstudied"] == 33          # the registered primary measure, read back


def test_the_exploratory_directions_are_the_registered_records_directions(built):
    out, h = built
    d = pd.read_csv(out / "exploratory_direction.csv", keep_default_na=False)   # "null" is a direction, not a missing value
    allrec = d[d.stratum == "all records"].set_index("direction")["n"].to_dict()
    assert allrec == {"positive": 186, "null": 74, "mixed": 14, "not_reported": 18, "inverse": 9}
    assert h["direction"]["positive_share"] == pytest.approx(186 / 301) and h["direction"]["inverse_share"] == pytest.approx(9 / 301)
    assert "reported and published" in h["direction"]["reading"]


def test_holm_adjusted_values_never_fall_below_the_raw_ones_and_every_test_states_its_power(built):
    out, _ = built
    t = pd.read_csv(out / "exploratory_hazard_tests.csv")
    assert set(t.frame) == {"register_frame_226", "tier3_35"} and (t.p_holm >= t.p_fisher - 1e-12).all()
    assert (t[t.frame == "register_frame_226"].groupby("frame").size() == 8).all()
    assert t["power_note"].notna().all() and t["min_attainable_p"].between(0, 1).all()
    assert ((t.min_attainable_p >= 0.05) == t.power_note.str.contains("cannot reach")).all()


def test_the_concentration_headline_is_recomputable_from_the_counts(built):
    out, h = built
    c = pd.read_csv(out / "exploratory_concentration.csv", dtype={"category": str})
    mol = c[(c.layer == "main") & (c.dimension == "molecule")].sort_values("n_records", ascending=False)
    assert mol["n_records"].sum() == 122 and len(mol) == 29
    assert h["concentration"]["main_molecule_top5_share_of_molecule_records"] == pytest.approx(mol["n_records"].head(5).sum() / 122)


def test_the_network_degree_sums_agree(built):
    out, h = built
    nodes = pd.read_csv(out / "exploratory_network_nodes.csv")
    edges = pd.read_csv(out / "exploratory_network_edges.csv")
    pest, outc = nodes[nodes.node_type == "pesticide"], nodes[nodes.node_type == "outcome"]
    assert pest["degree"].sum() == outc["degree"].sum() == len(edges)
    assert pest["weighted_degree"].sum() == outc["weighted_degree"].sum() == edges["n_studies"].sum()
    assert h["network"]["n_isolated_register_pesticides_main"] == 226 - 5 and h["network"]["n_isolated_tier3_main"] == 33


def test_the_ca_biplot_data_are_complete_and_inertia_adds_up(built):
    out, _ = built
    inertia = pd.read_csv(out / "exploratory_ca_inertia.csv")
    for variant, g in inertia.groupby("variant"):
        assert g["pct_inertia"].sum() == pytest.approx(100.0, abs=1e-6)
    coords = pd.read_csv(out / "exploratory_ca_coordinates.csv")
    assert {"row", "column", "supplementary_row"} <= set(coords["kind"])


def test_the_dag_is_geometrically_sound_and_every_confounder_maps_to_an_ohat_key_item():
    figs = importlib.import_module("pem.exploratory_figures")
    nodes, edges = figs.DAG_NODES, figs.DAG_EDGES
    ids = {n["id"] for n in nodes}
    assert len(ids) == len(nodes) and all(e["from"] in ids and e["to"] in ids for e in edges)
    for n in nodes:
        assert 0 <= n["x"] and n["x"] + n["w"] <= 100 and 0 <= n["y"] and n["y"] + n["h"] <= 100
    standalone = [n for n in nodes if n.get("inside") is None]
    for i, a in enumerate(standalone):
        for b in standalone[i + 1:]:
            assert a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"] or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"], (a["id"], b["id"])
    for n in nodes:
        if n.get("inside"):
            p = next(m for m in nodes if m["id"] == n["inside"])
            assert p["x"] <= n["x"] and n["x"] + n["w"] <= p["x"] + p["w"] and p["y"] <= n["y"] and n["y"] + n["h"] <= p["y"] + p["h"], n["id"]
    chips = [n for n in nodes if n["kind"] == "confounder"]
    assert len(chips) == 7 and all(n["ohat"] == "confounding" for n in chips)
    assert {n["ohat"] for n in nodes if n["kind"] == "measurement"} == {"exposure", "outcome", "biomarker checklist"}
    collider = [n for n in nodes if n["kind"] == "collider"]
    assert len(collider) == 1 and collider[0]["ohat"] == "not scored"


# ---- 4. the registered analysis is untouched ---------------------------------------------------------------------------

REGISTERED = ["outputs/headline.json"] + [f"outputs/table{n}.csv" for n in (1, 2, 3, 4)]
# DEV-32 (21 Dec 2026): Fig. 1 and Fig. 2 were RELABELLED for the journal (plain names for search keys and reason codes, a footnote without file or deviation names, capitalised molecule
# names). Labels only: no number changed (tests/test_figure_labels.py). Their pin moved from the blob at BASE_COMMIT to the sha256 of the relabelled bytes; Fig. 3, the headline and
# Tables 1-4 stay pinned to BASE_COMMIT. DEV-33 (21 Dec 2026, release 1.0.1) moved both pins once more: Fig. 1 now says the one held paper is held pending the full methods; Fig. 2's footnote
# names Supplementary Table S5 for the biomarker layer. Labels only; every count is unchanged.
# DEV-34 (21 Dec 2026, release 1.0.2): Fig. 1, Fig. 2 AND Fig. 3 are redrawn at print size (17.5 cm wide, no text under 7 pt, 310 dpi); Fig. 3 leaves the BASE_COMMIT pin for the same reason. Every count,
# box, square and bar is unchanged (tests/test_print_size.py, tests/test_figures.py).
RELABELLED_PNG_SHA256 = {"outputs/figures/fig1_prisma.png": "a04c6ee0a86748a0a76019b8e5a262cc3cdb4cc68187274b1cd202ab96152b57",
                         "outputs/figures/fig2_evidence_map.png": "49425307995e0481d7acc6ca11b72e04ae6b67485ea27cc21a58cfe59a1e440c",
                         "outputs/figures/fig3_status_and_gap.png": "6f7773e8d56a295ff08082262a81515fc1c1d6deb02817a26cca4a2433b6f162"}


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


@pytest.mark.skipif(_git("rev-parse", "--verify", f"{BASE_COMMIT}^{{commit}}").returncode != 0, reason=f"commit {BASE_COMMIT} is not in this clone")
@pytest.mark.parametrize("name", REGISTERED)
def test_a_registered_output_is_byte_identical_to_the_commit_before_task_35(name, built):
    """Run AFTER the exploratory step has built (the `built` fixture): the blob at the pinned commit and the file on disk are the same bytes."""
    blob = subprocess.run(["git", "cat-file", "blob", f"{BASE_COMMIT}:{name}"], cwd=ROOT, capture_output=True, check=True).stdout
    got = (ROOT / name).read_bytes()
    if not name.endswith(".png"):
        got = got.replace(b"\r\n", b"\n")      # a Windows checkout with autocrlf turns the text files' LF into CRLF: the content is what is pinned
    assert got == blob


@pytest.mark.parametrize("name", sorted(RELABELLED_PNG_SHA256))
def test_the_relabelled_figures_are_the_bytes_dev_32_pinned(name, built):
    import hashlib
    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == RELABELLED_PNG_SHA256[name]


def test_the_step_writes_only_exploratory_files_and_labels_them(built):
    out, _ = built
    names = sorted(p.name for p in out.rglob("*") if p.is_file())
    assert names and all(n.startswith(("exploratory_", "figS_exploratory_")) for n in names), names
    figs = [n for n in names if n.endswith(".png")]
    assert len(figs) == 6 and all("exploratory" in n for n in figs)
    h = json.loads((out / "exploratory_headline.json").read_text(encoding="utf-8"))
    assert h["status"].startswith("exploratory, post hoc, not pre-registered") and h["deviation"] == "DEV-31"


def test_the_step_is_deterministic(built, tmp_path):
    out, _ = built
    step = importlib.import_module("23_exploratory")
    step.build(ROOT, tmp_path)
    for p in sorted(out.glob("exploratory_*")):
        assert (tmp_path / p.name).read_bytes() == p.read_bytes(), p.name


def test_the_figures_are_300_dpi_and_wide_enough_for_a_journal_page(built):
    from PIL import Image  # noqa: PLC0415 (matplotlib depends on pillow)
    out, _ = built
    for p in out.rglob("figS_exploratory_*.png"):
        with Image.open(p) as im:
            assert round(im.info["dpi"][0]) == 300 and im.size[0] >= 7 * 300 * 0.9, p.name
