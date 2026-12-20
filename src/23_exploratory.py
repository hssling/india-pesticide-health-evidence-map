"""Phase 2, Task 35 (DEV-31): EXPLORATORY analytics (post hoc, requested by the author after the author check; NOT in the registered plan).

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/23_exploratory.py

READS the same committed inputs the registered tables read, and changes none of them:
  data/extraction/records_combined.csv                 the 301 association records (187 main layer, 114 biomarker layer)
  data/pinned/pesticide_hazard.csv                     study 25's 226 graded pesticides: the REGISTER FRAME (plan, "Inputs: Hazard"; tier 3: 35, tier 2: 91, tier 1: 75, data-poor: 25)
  outputs/table2.csv, table3.csv, headline.json        the studied molecules and their published hazard flags; the registered result, read BACK as a cross-check
The frame is the 226 and not a wider register list: the plan documents hazard classifications for these 226 only (the other 217 registered actives have no
tier and the archived sources hold no uniform classification for them), so "the register frame" below always means those 226, plus the 24 studied molecules
outside it, which are projected on the same axes and never enter a test.

WRITES (outputs/, nothing already there is touched; every name says "exploratory"):
  exploratory_concentration.csv, _concentration_indices.csv, _status_evidence.csv                              A1
  exploratory_network_edges.csv, _network_nodes.csv, _network_summary.csv, figS_exploratory_network.png         A2
  exploratory_hazard_frame.csv, _hazard_pca.csv, _hazard_space.csv, _hazard_tests.csv, figS_exploratory_hazardspace.png   A3
  exploratory_ca_class_outcome_counts.csv, _ca_coordinates.csv, _ca_inertia.csv, figS_exploratory_ca.png        A4
  exploratory_direction.csv, _effects.csv, _small_study.csv, figS_exploratory_direction_precision.png           A5
  exploratory_dag_nodes.csv, _dag_edges.csv, figS_exploratory_dag.png                                           A6
  figS_exploratory_concentration.png, exploratory_headline.json                                                 every number the manuscript quotes from these analyses
Deterministic: nothing is resampled; the one permutation test is seeded (`pem.exploratory.SEED`).
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from import_guard import assert_pem_is_local
from pem import exploratory as ex
from pem import exploratory_figures as figs
from pem.combined import split_unresolved
from pem.linkage import _main_individual, _records

ROOT = Path(__file__).resolve().parents[1]
STATUS = ("exploratory, post hoc, not pre-registered (DEV-31, 21 December 2026): requested by the author after the author check; none of it alters a registered "
          "table, figure or headline; no pooling, no causal claim")


def _read(root, rel):
    path = Path(root) / rel
    if not path.exists():
        raise ValueError(f"{path} is missing")
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _clean(value):
    """JSON-safe: numpy scalars to Python, NaN and inf to None."""
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        v = float(value)
        return None if math.isnan(v) or math.isinf(v) else v
    if isinstance(value, (np.bool_,)):
        return bool(value)
    return value


def _write(frame: pd.DataFrame, path: Path):
    frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n", float_format="%.10g")


def build(root=None, out=None, n_perm: int = 10000) -> dict:
    """Write every exploratory table, figure and the headline into `out` (default <root>/outputs); returns the headline. ValueError, nothing written, if the
    exploratory reading disagrees with the registered headline."""
    root = Path(ROOT if root is None else root)
    out = Path(out) if out is not None else root / "outputs"
    records_all = _read(root, "data/extraction/records_combined.csv")
    records, unresolved = split_unresolved(records_all)
    _records(records)                                                    # the registered validation: allowed values, known classes and actives
    records = ex.with_status(records)
    hazard, table2, table3 = (_read(root, p) for p in ("data/pinned/pesticide_hazard.csv", "outputs/table2.csv", "outputs/table3.csv"))
    registered = json.loads((root / "outputs" / "headline.json").read_text(encoding="utf-8"))

    main = _main_individual(records)
    mol_main = main[main["level"].eq("molecule")]
    n_studies = mol_main.groupby("active")["study_id"].nunique()
    if set(n_studies.index) != set(table2["active"]) or any(int(n_studies[a]) != int(n) for a, n in zip(table2["active"], table2["n_studies"])):
        raise ValueError("the exploratory molecule counts disagree with the registered Table 2")

    # ---- the register frame, the hazard space and the tests (A3)
    frame = ex.hazard_frame(hazard, table2, n_studies)
    space = ex.hazard_space(frame)
    coords = space["coords"]
    tests = ex.hazard_tests(frame)
    inframe = frame[frame["in_frame"]]
    t3 = inframe[inframe["tier"].eq("3")]
    if (int(t3["studied"].sum()), len(t3)) != (registered["n_with_study"], registered["n_targets"]) or int((~t3["studied"]).sum()) != registered["n_no_study"]:
        raise ValueError("the exploratory reading of the 35 tier 3 pesticides disagrees with the registered primary measure")

    # ---- A1 concentration
    conc, indices, status_tab = ex.concentration_tables(records, frame_actives=set(inframe["active"]))

    # ---- A2 network
    edges_all, n_unspecified = ex.network_edges(records)
    edges_main, _ = ex.network_edges(main)
    status_of = {a: g for a, g in zip(mol_main["active"], mol_main["status_group"])}
    status_of.update({a: g for a, g in zip(records.loc[records["level"].eq("molecule"), "active"], records.loc[records["level"].eq("molecule"), "status_group"])})
    nodes = ex.network_nodes(records, edges_all, status_of)
    named_main = set(edges_main.loc[edges_main["node_kind"].eq("molecule"), "node"])
    named_all = set(edges_all.loc[edges_all["node_kind"].eq("molecule"), "node"])
    summary = [("n_pesticide_nodes", int(nodes["node_type"].eq("pesticide").sum())), ("n_outcome_nodes", int(nodes["node_type"].eq("outcome").sum())),
               ("n_edges", len(edges_all)), ("n_unspecified_records_left_out", n_unspecified),
               ("density", len(edges_all) / (nodes["node_type"].eq("pesticide").sum() * nodes["node_type"].eq("outcome").sum()))]
    for tier in ("3", "2", "1", "data_poor"):
        members = set(inframe.loc[inframe["tier"].eq(tier), "active"])
        summary += [(f"isolated_tier{tier}_main_layer_network", len(members - named_main)), (f"isolated_tier{tier}_all_layers_network", len(members - named_all)),
                    (f"n_tier{tier}", len(members))]
    summary += [("isolated_register_frame_main_layer_network", len(set(inframe["active"]) - named_main)),
                ("isolated_register_frame_all_layers_network", len(set(inframe["active"]) - named_all))]
    net_summary = pd.DataFrame(summary, columns=["measure", "value"])

    # ---- A4 correspondence analysis
    ca_in = {"main_layer": ex.class_outcome_table(main, ex.MAIN_OUTCOMES), "main_plus_biomarker": ex.class_outcome_table(records, ex.OUTCOME_ORDER)}
    ca, ca_rows, ca_inertia, ca_counts = {}, [], [], []
    for variant, table in ca_in.items():
        for cls, row in table.iterrows():
            for outcome, n in row.items():
                ca_counts.append({"variant": variant, "cls": cls, "outcome_group": outcome, "n_studies": int(n)})
        core = table.drop(index="other") if "other" in table.index else table
        sup = table.loc[["other"]] if "other" in table.index else None
        res = ex.correspondence_analysis(core, supplementary=sup)
        ca[variant] = res
        for kind, labels, co, mass, q, ctr in (("row", res["rows"], res["row_coords"], res["row_mass"], res["row_quality"], res["row_ctr"]),
                                               ("column", res["cols"], res["col_coords"], res["col_mass"], res["col_quality"], res["col_ctr"])):
            for i, label in enumerate(labels):
                ca_rows.append({"variant": variant, "kind": kind, "label": label, "domain": ex.OUTCOME_DOMAIN.get(label, "chemical class"), "dim1": co[i, 0],
                                "dim2": co[i, 1], "mass": mass[i], "quality_dim1_2": q[i], "contribution_dim1": ctr[i, 0], "contribution_dim2": ctr[i, 1]})
        for i, label in enumerate(res.get("sup_rows", [])):
            ca_rows.append({"variant": variant, "kind": "supplementary_row", "label": label, "domain": "residual bucket, not a class", "dim1": res["sup_coords"][i, 0],
                            "dim2": res["sup_coords"][i, 1], "mass": float("nan"), "quality_dim1_2": float("nan"), "contribution_dim1": float("nan"),
                            "contribution_dim2": float("nan")})
        for k, (val, pct) in enumerate(zip(res["inertia"], res["pct"]), 1):
            ca_inertia.append({"variant": variant, "dimension": k, "inertia": val, "pct_inertia": pct, "total_inertia": res["total_inertia"], "n_studies_cells": res["n"]})
    ca_coords, ca_inertia = pd.DataFrame(ca_rows), pd.DataFrame(ca_inertia)

    # ---- A5 direction and precision
    direction = ex.direction_table(records)
    effects = ex.effect_records(records)
    excluded = ex.effect_exclusions(records)
    small = ex.small_study(effects, n_perm=n_perm)

    # ---- A6 DAG (a drawing; its nodes and edges are written so that the drawing is checkable)
    dag_nodes, dag_edges = pd.DataFrame(figs.DAG_NODES), pd.DataFrame(figs.DAG_EDGES)

    headline = _headline(records, main, mol_main, frame, space, tests, conc, indices, status_tab, nodes, edges_all, net_summary, ca, ca_inertia, direction, effects,
                         excluded, small, registered, n_unspecified)

    # ---- nothing is written until everything is built
    out.mkdir(parents=True, exist_ok=True)
    fig_dir = out / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    csvs = {"exploratory_concentration.csv": conc, "exploratory_concentration_indices.csv": indices, "exploratory_status_evidence.csv": status_tab,
            "exploratory_network_edges.csv": edges_all, "exploratory_network_nodes.csv": nodes, "exploratory_network_summary.csv": net_summary,
            "exploratory_hazard_frame.csv": coords, "exploratory_hazard_pca.csv": _pca_table(space["model"]),
            "exploratory_hazard_space.csv": pd.DataFrame(list(space["stats"].items()), columns=["measure", "value"]), "exploratory_hazard_tests.csv": tests,
            "exploratory_ca_class_outcome_counts.csv": pd.DataFrame(ca_counts), "exploratory_ca_coordinates.csv": ca_coords, "exploratory_ca_inertia.csv": ca_inertia,
            "exploratory_direction.csv": direction, "exploratory_effects.csv": effects[["study_id", "record_id", "layer", "outcome_group", "effect_measure", "estimate", "ci_low",
                                                                                      "ci_high", "log_estimate", "se", "direction", "rob_tier"]],
            "exploratory_small_study.csv": small, "exploratory_dag_nodes.csv": dag_nodes, "exploratory_dag_edges.csv": dag_edges}
    for name, frame_ in csvs.items():
        _write(frame_, out / name)
    (out / "exploratory_headline.json").write_text(json.dumps(_clean(headline), indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    figs.fig_concentration(conc, indices, mol_main, frame, fig_dir / "figS_exploratory_concentration.png")
    figs.fig_network(edges_all, nodes, fig_dir / "figS_exploratory_network.png")
    figs.fig_hazardspace(space, fig_dir / "figS_exploratory_hazardspace.png")
    figs.fig_ca(ca, fig_dir / "figS_exploratory_ca.png")
    figs.fig_direction_precision(direction, effects, small, fig_dir / "figS_exploratory_direction_precision.png")
    figs.fig_dag(fig_dir / "figS_exploratory_dag.png")
    return headline


def _pca_table(model) -> pd.DataFrame:
    rows = [{"component": f"PC{k + 1}", "explained_share": model["explained"][k], "eigenvalue": model["eigenvalues"][k],
             **{f"loading_{v}": model["loadings"][j, k] for j, v in enumerate(ex.HAZARD_VARS)}} for k in range(len(model["explained"]))]
    return pd.DataFrame(rows)


def _share(k, n):
    return k / n if n else float("nan")


def _headline(records, main, mol_main, frame, space, tests, conc, indices, status_tab, nodes, edges, net_summary, ca, ca_inertia, direction, effects, excluded, small,
              registered, n_unspecified) -> dict:
    inframe = frame[frame["in_frame"]]
    t3 = inframe[inframe["tier"].eq("3")]
    h = {"status": STATUS, "deviation": "DEV-31", "seed": ex.SEED}
    h["registered_readback"] = {"n_targets": registered["n_targets"], "n_no_study": registered["n_no_study"], "n_with_study": registered["n_with_study"],
                                "note": "read back from outputs/headline.json and reproduced from the records here; the registered numbers are not recomputed under another rule"}
    h["hazard_frame"] = {"n_frame": len(inframe), "n_studied_in_frame": int(inframe["studied"].sum()), "n_studied_outside_frame": int((~frame["in_frame"]).sum()),
                         "n_tier3_studied": int(t3["studied"].sum()), "n_tier3_unstudied": int((~t3["studied"]).sum()),
                         "n_studied_molecules_main_layer": int(frame["studied"].sum()),
                         "n_flags_not_matched_in_studied_outside_frame": int(frame.loc[~frame["in_frame"], "n_flags_not_matched"].sum()),
                         "frame_note": "the 226 pesticides study 25 graded (the only register list with a uniform hazard classification in the plan); the 24 studied molecules "
                                       "outside it are projected on the same axes and enter no test"}
    # A1
    cm = conc[(conc.layer == "main") & (conc.dimension == "molecule")]
    mi = indices[(indices.layer == "main") & (indices.dimension == "molecule") & (indices.unit == "n_records")].iloc[0]
    fi = indices[(indices.layer == "main") & (indices.dimension == "molecule_over_register_frame") & (indices.unit == "n_records")].iloc[0]
    fs = indices[(indices.layer == "main") & (indices.dimension == "molecule_over_register_frame") & (indices.unit == "n_studies")].iloc[0]
    top5 = cm.sort_values(["n_records", "n_studies"], ascending=False).head(5)
    n_mol_records = int(cm["n_records"].sum())
    st = status_tab[(status_tab.layer == "main") & (status_tab.scope == "molecule_level_records")].set_index("status_group")
    sa = status_tab[(status_tab.layer == "main") & (status_tab.scope == "all_records")].set_index("status_group")
    bm = status_tab[(status_tab.layer == "biomarker") & (status_tab.scope == "molecule_level_records")].set_index("status_group")
    states = conc[(conc.layer == "main") & (conc.dimension == "state") & (conc.category != "not stated")].sort_values("n_records", ascending=False)
    n_main = len(main)
    n_state_stated = int(main["state"].ne("").sum())
    routes = conc[(conc.layer == "main") & (conc.dimension == "exposure_route")].set_index("category")["n_records"]
    classes = conc[(conc.layer == "main") & (conc.dimension == "class")].sort_values("n_records", ascending=False)
    legacy_rec = int(st["n_records"].get("banned_or_withdrawn", 0))
    h["concentration"] = {
        "n_main_records": n_main, "n_main_molecule_level_records": n_mol_records, "n_main_molecules": len(cm),
        "main_molecule_top5": [{"molecule": r.category, "n_studies": int(r.n_studies), "n_records": int(r.n_records)} for r in top5.itertuples()],
        "main_molecule_top5_share_of_molecule_records": float(mi["top5_share"]), "main_molecule_gini_among_studied": float(mi["gini"]), "main_molecule_hhi_among_studied": float(mi["hhi"]),
        "register_frame_n_pesticides_incl_studied_outside": int(fi["n_categories"]), "register_frame_gini_records": float(fi["gini"]), "register_frame_gini_studies": float(fs["gini"]),
        "register_frame_hhi_records": float(fi["hhi"]),
        "n_main_records_with_a_state": n_state_stated, "n_states_named": len(states), "top_state": states.iloc[0]["category"],
        "top_state_n_records": int(states.iloc[0]["n_records"]), "top_state_share_of_records_naming_a_state": float(states.iloc[0]["n_records"] / n_state_stated),
        "top3_states_share": float(states.head(3)["n_records"].sum() / n_state_stated),
        "main_classes_top": [{"class": r.category, "n_studies": int(r.n_studies), "n_records": int(r.n_records)} for r in classes.head(3).itertuples()],
        "main_organochlorine_share_of_class_named_records": float(classes.set_index("category")["n_records"].get("organochlorine", 0) / classes["n_records"].sum()),
        "main_exposure_route_records": {k: int(v) for k, v in routes.items()},
        "main_occupational_share_of_route_stated": float(routes.get("occupational", 0) / routes.drop("not stated", errors="ignore").sum()),
    }
    h["legacy_vs_registered"] = {
        "main_molecule_level_records_by_status": {g: int(st["n_records"].get(g, 0)) for g in ex.FIG3_ORDER if g in st.index},
        "main_molecule_level_studies_by_status": {g: int(st["n_studies"].get(g, 0)) for g in ex.FIG3_ORDER if g in st.index},
        "main_molecules_by_status": {g: int(st["n_molecules"].get(g, 0)) for g in ex.FIG3_ORDER if g in st.index},
        "main_banned_or_withdrawn_share_of_molecule_records": _share(legacy_rec, n_mol_records),
        "main_registered_share_of_molecule_records": _share(int(st["n_records"].get("registered", 0)), n_mol_records),
        "main_refused_or_never_share_of_molecule_records": _share(int(st["n_records"].get("refused_or_never_registered", 0)), n_mol_records),
        "main_all_records_by_status": {g: int(sa["n_records"].get(g, 0)) for g in ex.FIG3_ORDER},
        "biomarker_molecule_level_records_by_status": {g: int(bm["n_records"].get(g, 0)) for g in ex.FIG3_ORDER if g in bm.index},
        "note": "status is the registered Fig. 3 group (pem.names.fig3_group); DDT and fenitrothion are banned_or_withdrawn for agriculture"}
    # A2
    ns = net_summary.set_index("measure")["value"]
    pest = nodes[nodes.node_type == "pesticide"]
    h["network"] = {"n_pesticide_nodes": int(ns["n_pesticide_nodes"]), "n_outcome_nodes": int(ns["n_outcome_nodes"]), "n_edges": int(ns["n_edges"]),
                    "n_unspecified_records_left_out": int(n_unspecified), "density": float(ns["density"]),
                    "n_isolated_register_pesticides_main": int(ns["isolated_register_frame_main_layer_network"]),
                    "n_isolated_register_pesticides_all_layers": int(ns["isolated_register_frame_all_layers_network"]),
                    "n_isolated_tier3_main": int(ns["isolated_tier3_main_layer_network"]), "n_isolated_tier3_all_layers": int(ns["isolated_tier3_all_layers_network"]),
                    "n_isolated_tier2_main": int(ns["isolated_tier2_main_layer_network"]),
                    "top_pesticide_nodes_by_weighted_degree": [{"node": r.node, "degree": int(r.degree), "weighted_degree": int(r.weighted_degree), "n_studies": int(r.n_studies)}
                                                               for r in pest.sort_values(["weighted_degree", "node"], ascending=[False, True]).head(5).itertuples()],
                    "outcome_nodes_by_weighted_degree": {r.node: int(r.weighted_degree) for r in nodes[nodes.node_type == "outcome"].sort_values("weighted_degree", ascending=False).itertuples()},
                    "n_pesticide_nodes_with_one_outcome": int((pest["degree"] == 1).sum())}
    # A3
    s = space["stats"]
    model = space["model"]
    h["hazard_space"] = {"pca_variables": list(ex.HAZARD_VARS), "explained_share": [float(x) for x in model["explained"][:3]],
                         "explained_share_pc1_pc2": float(sum(model["explained"][:2])),
                         "loadings_pc1": {v: float(model["loadings"][j, 0]) for j, v in enumerate(ex.HAZARD_VARS)},
                         "loadings_pc2": {v: float(model["loadings"][j, 1]) for j, v in enumerate(ex.HAZARD_VARS)}, **{k: v for k, v in s.items()},
                         "reading": ("Descriptive, in the standardised six-attribute space of the register frame: the studied pesticides are "
                                     f"{s['centroid_distance_studied_vs_unstudied_tier3']:.2f} standard units from the unstudied tier 3 pesticides at the centroid, and "
                                     f"{100 * s['share_unstudied_tier3_within_1_sd_of_a_studied_pesticide']:.0f}% of the unstudied tier 3 pesticides have a studied pesticide within one "
                                     "standard unit. No test is made.")}
    h["hazard_tests"] = {}
    for name, g in tests.groupby("frame"):
        h["hazard_tests"][name] = {"n_tests": len(g), "n_p_below_0.05_raw": int((g["p_fisher"] < 0.05).sum()), "n_p_below_0.05_holm": int((g["p_holm"] < 0.05).sum()),
                                   "n_tests_that_cannot_reach_0.05": int((g["min_attainable_p"] >= 0.05).sum()),
                                   "tests": [{"attribute": r.attribute, "flagged": f"{r.flagged_studied} of {r.n_flagged}", "unflagged": f"{r.unflagged_studied} of {r.n_unflagged}",
                                              "p_fisher": r.p_fisher, "p_holm": r.p_holm, "min_attainable_p": r.min_attainable_p} for r in g.itertuples()]}
    # A4
    h["correspondence"] = {}
    for variant, res in ca.items():
        g = ca_inertia[ca_inertia.variant == variant]
        h["correspondence"][variant] = {"rows": res["rows"], "columns": res["cols"], "total_inertia": res["total_inertia"], "pct_inertia": [float(x) for x in g["pct_inertia"]],
                                        "pct_dim1_dim2": float(g["pct_inertia"].head(2).sum()), "n_study_cells": res["n"],
                                        "note": "descriptive: counts are small and a study can fall in several cells; no test is made; `other` is a supplementary row"}
    # A5
    d = direction[direction.stratum == "all records"].set_index("direction")
    dl = direction.pivot(index="stratum", columns="direction", values="share")
    h["direction"] = {"n_records": int(d["of"].iloc[0]), "counts": {k: int(d["n"][k]) for k in ex.DIRECTIONS},
                      "positive_share": float(d["share"]["positive"]), "positive_ci": [float(d["ci_low"]["positive"]), float(d["ci_high"]["positive"])],
                      "null_share": float(d["share"]["null"]), "inverse_share": float(d["share"]["inverse"]),
                      "inverse_ci": [float(d["ci_low"]["inverse"]), float(d["ci_high"]["inverse"])],
                      "positive_share_main_layer": float(dl.loc["layer main", "positive"]), "positive_share_biomarker_layer": float(dl.loc["layer biomarker", "positive"]),
                      "positive_share_by_rob_tier": {t: float(dl.loc[f"rob_tier {t}", "positive"]) for t in ("1", "2", "3", "not_assessable", "checklist") if f"rob_tier {t}" in dl.index},
                      "n_by_rob_tier": {t: int(direction[(direction.stratum == f"rob_tier {t}")]["of"].iloc[0]) for t in ("1", "2", "3", "not_assessable", "checklist")
                                        if (direction.stratum == f"rob_tier {t}").any()},
                      "reading": ex.READING_DIRECTION}
    h["effects"] = {"n_records_with_a_printed_estimate": int(records["estimate"].ne("").sum()), "n_usable_ratio_with_interval": len(effects),
                    "n_studies_usable": int(effects["study_id"].nunique()), "excluded": excluded,
                    "n_usable_by_outcome": {k: int(v) for k, v in effects["outcome_group"].value_counts().items()},
                    "n_usable_ratio_gt_1": int((effects["log_estimate"] > 0).sum()), "n_usable_ratio_lt_1": int((effects["log_estimate"] < 0).sum()),
                    "n_usable_interval_excludes_1": int(((effects["log_low"] > 0) | (effects["log_high"] < 0)).sum()),
                    "median_ratio": float(np.exp(effects["log_estimate"].median())), "pooled": "none: the plan registers no pooling and none is made"}
    h["small_study_asymmetry"] = {"min_records_per_outcome_group": ex.MIN_RECORDS_ASYMMETRY, "n_groups_computed": int(small["computed"].sum()),
                                  "groups": [{"outcome_group": r.outcome_group, "n_usable": int(r.n_usable), "computed": bool(r.computed), "tau": r.tau, "p_permutation": r.p_permutation}
                                             for r in small.itertuples()],
                                  "note": "exploratory; records of one study are not independent; not a test of publication bias"}
    h["policy_numbers"] = _policy_numbers(h)
    return h


def _policy_numbers(h) -> list:
    """The eight numbers a policy reader would most want from these analyses, each with the sentence it supports."""
    c, lv, n, hs, ht, dr = h["concentration"], h["legacy_vs_registered"], h["network"], h["hazard_space"], h["hazard_tests"], h["direction"]
    top3 = ", ".join(f"{m['molecule']} {m['n_studies']}" for m in c["main_molecule_top5"][:3])
    regtest = {t["attribute"]: t for t in ht["register_frame_226"]["tests"]}
    carc = regtest["any_carc_descriptor"]
    return [
        {"id": 1, "value": c["main_molecule_top5_share_of_molecule_records"], "label": "share of molecule-level main-layer records that sit on five molecules "
         f"({', '.join(m['molecule'] for m in c['main_molecule_top5'])})", "detail": f"studies: {top3}"},
        {"id": 2, "value": lv["main_banned_or_withdrawn_share_of_molecule_records"], "label": "share of molecule-level main-layer records on banned or withdrawn pesticides",
         "detail": f"registered {lv['main_registered_share_of_molecule_records']:.3f}; refused or never registered {lv['main_refused_or_never_share_of_molecule_records']:.3f}"},
        {"id": 3, "value": [n["n_isolated_register_pesticides_main"], h["hazard_frame"]["n_frame"]], "label": "register-frame pesticides with no main-layer study (isolated nodes)",
         "detail": f"tier 3: {n['n_isolated_tier3_main']} of {h['hazard_frame']['n_tier3_studied'] + h['hazard_frame']['n_tier3_unstudied']}"},
        {"id": 4, "value": c["register_frame_gini_records"], "label": "Gini index of main-layer molecule-level records across the register frame (0 equal, 1 all on one pesticide)",
         "detail": f"HHI {c['register_frame_hhi_records']:.3f}; Gini among the {c['n_main_molecules']} studied molecules {c['main_molecule_gini_among_studied']:.3f}"},
        {"id": 5, "value": c["top_state_share_of_records_naming_a_state"], "label": f"share of main-layer records naming a State that name {c['top_state']}",
         "detail": f"{c['top_state_n_records']} of {c['n_main_records_with_a_state']}; {c['n_states_named']} States named; top three {c['top3_states_share']:.3f}"},
        {"id": 6, "value": [dr["positive_share"], dr["inverse_share"]], "label": "share of all 301 records reported as positive, and as inverse (what is reported, not what exposure does)",
         "detail": f"positive {dr['counts']['positive']}, null {dr['counts']['null']}, mixed {dr['counts']['mixed']}, not reported {dr['counts']['not_reported']}, inverse {dr['counts']['inverse']}"},
        {"id": 7, "value": [carc["flagged"], carc["unflagged"]], "label": "pesticides of the register frame with a published carcinogenicity descriptor that have an Indian study, against those without",
         "detail": f"Fisher p {carc['p_fisher']:.3g}, Holm {carc['p_holm']:.3g}; smallest attainable p {carc['min_attainable_p']:.3g}: "
                   f"{'no power' if carc['min_attainable_p'] >= 0.05 else 'some power'}"},
        {"id": 8, "value": hs["share_unstudied_tier3_within_1_sd_of_a_studied_pesticide"], "label": "share of the unstudied tier 3 pesticides lying within one standard unit "
         "of a studied pesticide in hazard space", "detail": f"centroid distance {hs['centroid_distance_studied_vs_unstudied_tier3']:.2f}; PC1+PC2 explain {hs['explained_share_pc1_pc2']:.3f}"},
    ]


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/23_exploratory.py")
    try:
        h = build(ROOT)
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")
    for p in h["policy_numbers"]:
        print(p["id"], p["value"], "-", p["label"], "|", p["detail"])


if __name__ == "__main__":
    main(sys.argv[1:])
