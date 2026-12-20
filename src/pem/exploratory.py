"""EXPLORATORY analytics for study 27 (Task 35, DEV-31): post hoc, requested by the author after the author check, NOT in the registered plan.

Nothing here feeds, replaces or edits a registered table, figure or headline. The registered primary result (33 of the 35 tier 3 pesticides have no
Indian main-layer human study) and its three sensitivity analyses are read BACK from the same records and tables, never recomputed under another rule.
Every output is named `exploratory_*` / `figS_exploratory_*` and every figure title says "exploratory, post hoc".

The statistics are written by hand (numpy only): the repository declares no scipy. Each is tested against a value worked out by hand and, where scipy is
installed, against scipy (tests/test_exploratory.py).

  A1 concentration of the evidence           `concentration_tables`, `concentration_indices`, `gini`, `hhi`, `top_share`
  A2 bipartite pesticide - outcome network   `network_edges`, `network_nodes`
  A3 hazard space (PCA) and Fisher tests     `encode_hazard`, `pca`, `fisher_*`, `holm`, `hazard_frame`
  A4 correspondence analysis                 `correspondence_analysis`
  A5 direction and precision                 `direction_table`, `effect_records`, `small_study`, `kendall_*`
  A6 conceptual DAG                          pem.exploratory_figures (a drawing; nothing is estimated)

Counting rules are the registered ones (pem.linkage): a study counts once per molecule (here: once per node and outcome group); the main layer is
`_main_individual`; the biomarker layer is its own count; `unspecified` records never count for a molecule or a class.
"""
import math
from math import comb, exp, lgamma, log, log1p

import numpy as np
import pandas as pd

from pem.linkage import _main_individual
from pem.names import fig3_group, status_today

SEED = 27
Z95 = 1.959964
FIG3_ORDER = ["registered", "banned_or_withdrawn", "refused_or_never_registered", "class_only", "unspecified"]
MAIN_OUTCOMES = ("haem_cancer", "breast_cancer", "other_solid_cancer", "childhood_cancer", "parkinson", "dementia_cognitive", "mnd", "neuropathy",
                 "neurodevelopment", "adult_function")
BIOMARKER_OUTCOMES = ("cholinesterase", "genotoxicity")
OUTCOME_ORDER = MAIN_OUTCOMES + BIOMARKER_OUTCOMES
OUTCOME_DOMAIN = {**{g: "cancer" for g in MAIN_OUTCOMES[:4]}, **{g: "neurological" for g in MAIN_OUTCOMES[4:]}, **{g: "biomarker" for g in BIOMARKER_OUTCOMES}}
DIRECTIONS = ("positive", "null", "inverse", "mixed", "not_reported")
HAZARD_VARS = ("iarc", "epa", "clp_carc", "stot_ns", "who", "ache")
HAZARD_VAR_LABELS = {"iarc": "IARC group (1 > 2A > 2B)", "epa": "US EPA carcinogenicity descriptor", "clp_carc": "CLP carcinogenicity (1A/1B > 2)",
                     "stot_ns": "CLP STOT RE, nervous system", "who": "WHO acute hazard class (Ia > Ib > II > III)", "ache": "AChE inhibitor (OP, carbamate)"}
ATTRIBUTES = ("iarc_1_2A_2B", "epa_carc_potential", "clp_carc_any", "any_carc_descriptor", "clp_stot_re_ns", "who_Ia_Ib_II", "ache_inhibitor", "study25_tier3")
MIN_RECORDS_ASYMMETRY = 10
NOT_MATCHED = "not matched"
READING_DIRECTION = ("A pattern of what is reported and published, not of exposure effects: the records are tabulated as the included reports printed them, "
                     "with no pooling and no allowance for selective reporting, publication or the choice of comparison, and with case-control and cross-sectional designs only.")


# ---- exact binomial, Fisher, Holm ---------------------------------------------------------------------------------------

def _binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p), summed exactly in log space."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0:
        return 1.0
    if p >= 1:
        return 0.0
    lp, lq = log(p), log1p(-p)
    return min(1.0, sum(exp(lgamma(n + 1) - lgamma(i + 1) - lgamma(n - i + 1) + i * lp + (n - i) * lq) for i in range(k + 1)))


def _bisect(f, lo: float, hi: float, increasing: bool, target: float, steps: int = 200) -> float:
    for _ in range(steps):
        mid = (lo + hi) / 2
        if (f(mid) < target) == increasing:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def clopper_pearson(k: int, n: int, conf: float = 0.95) -> tuple:
    """Exact (Clopper-Pearson) interval for k of n, by bisection on the exact binomial tails."""
    if n <= 0:
        raise ValueError("n must be positive")
    a = (1 - conf) / 2
    lo = 0.0 if k == 0 else _bisect(lambda p: 1 - _binom_cdf(k - 1, n, p), 0.0, 1.0, True, a)
    hi = 1.0 if k == n else _bisect(lambda p: _binom_cdf(k, n, p), 0.0, 1.0, False, a)
    return lo, hi


def _hyper_pmf(a: int, b: int, c: int, d: int) -> tuple:
    """(support of the first cell, probabilities) of the hypergeometric given the margins of [[a, b], [c, d]]."""
    r1, c1, n = a + b, a + c, a + b + c + d
    xs = list(range(max(0, r1 + c1 - n), min(r1, c1) + 1))
    total = comb(n, r1)
    return xs, [comb(c1, x) * comb(n - c1, r1 - x) / total for x in xs]


def fisher_exact_two_sided(a: int, b: int, c: int, d: int) -> float:
    """Two-sided Fisher exact p (the sum of the probabilities no larger than the observed table's: the rule R and scipy use)."""
    xs, probs = _hyper_pmf(a, b, c, d)
    observed = probs[xs.index(a)]
    return min(1.0, sum(p for p in probs if p <= observed * (1 + 1e-7)))


def fisher_min_p(a: int, b: int, c: int, d: int) -> float:
    """The smallest two-sided p ANY table with these margins can reach: if it is not below 0.05 the test has no power at all."""
    xs, probs = _hyper_pmf(a, b, c, d)
    return min(min(1.0, sum(q for q in probs if q <= p * (1 + 1e-7))) for p in probs)


def fisher_odds_ratio_ci(a: int, b: int, c: int, d: int, conf: float = 0.95) -> tuple:
    """Exact conditional confidence interval for the odds ratio (the one R's fisher.test prints); 0 and inf at the edges of the support."""
    xs, probs = _hyper_pmf(a, b, c, d)
    alpha = (1 - conf) / 2

    def upper_tail(log_psi):          # P(X >= a) under odds ratio exp(log_psi)
        w = [math.exp(log(p) + x * log_psi) if p > 0 else 0.0 for x, p in zip(xs, probs)]
        s = sum(w)
        return sum(wi for x, wi in zip(xs, w) if x >= a) / s

    def lower_tail(log_psi):
        w = [math.exp(log(p) + x * log_psi) if p > 0 else 0.0 for x, p in zip(xs, probs)]
        s = sum(w)
        return sum(wi for x, wi in zip(xs, w) if x <= a) / s

    lo = 0.0 if a == xs[0] else math.exp(_bisect(upper_tail, -40.0, 40.0, True, alpha))
    hi = math.inf if a == xs[-1] else math.exp(_bisect(lower_tail, -40.0, 40.0, False, alpha))
    return lo, hi


def holm(pvalues) -> list:
    """Holm step-down adjusted p-values, in the input order, capped at 1 and monotone."""
    p = list(pvalues)
    order = sorted(range(len(p)), key=lambda i: p[i])
    out, running = [0.0] * len(p), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(p) - rank) * p[i]))
        out[i] = running
    return out


# ---- concentration indices -----------------------------------------------------------------------------------------------

def gini(counts) -> float:
    x = np.sort(np.asarray(counts, dtype=float))
    n, total = len(x), x.sum()
    if n == 0 or total == 0:
        return float("nan")
    return float((2 * np.sum(np.arange(1, n + 1) * x)) / (n * total) - (n + 1) / n)


def hhi(counts) -> float:
    x = np.asarray(counts, dtype=float)
    return float(np.sum((x / x.sum()) ** 2)) if x.sum() else float("nan")


def top_share(counts, k: int = 5) -> float:
    x = np.sort(np.asarray(counts, dtype=float))[::-1]
    return float(x[:k].sum() / x.sum()) if x.sum() else float("nan")


def lorenz(counts) -> tuple:
    """(cumulative share of categories, cumulative share of records) from the smallest category up, starting at (0, 0)."""
    x = np.sort(np.asarray(counts, dtype=float))
    cum = np.concatenate([[0.0], np.cumsum(x) / x.sum()])
    return np.linspace(0, 1, len(x) + 1), cum


# ---- Kendall ---------------------------------------------------------------------------------------------------------------

def _sign_matrix(x) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    return np.sign(x[:, None] - x[None, :])


def kendall_tau_b(x, y) -> float:
    sx, sy = _sign_matrix(x), _sign_matrix(y)
    den = math.sqrt((sx ** 2).sum() * (sy ** 2).sum())
    return float((sx * sy).sum() / den) if den else float("nan")


def kendall_permutation_p(x, y, n_perm: int = 10000, seed: int = SEED) -> float:
    """Two-sided permutation p of Kendall's tau-b: the share of seeded permutations of y with |tau| at least the observed (observed counted in)."""
    sx, y = _sign_matrix(x), np.asarray(y, dtype=float)
    den = math.sqrt((sx ** 2).sum() * (_sign_matrix(y) ** 2).sum())
    if not den:
        return float("nan")
    observed = abs(float((sx * _sign_matrix(y)).sum() / den))
    rng = np.random.default_rng(seed)
    hits, done = 0, 0
    while done < n_perm:
        batch = min(1000, n_perm - done)
        perms = np.argsort(rng.random((batch, len(y))), axis=1)
        yp = y[perms]
        sy = np.sign(yp[:, :, None] - yp[:, None, :])
        tau = (sx[None, :, :] * sy).sum(axis=(1, 2)) / den
        hits += int((np.abs(tau) >= observed - 1e-12).sum())
        done += batch
    return (1 + hits) / (1 + n_perm)


# ---- PCA and correspondence analysis ---------------------------------------------------------------------------------------

def _fix_signs(vt: np.ndarray, u: np.ndarray | None = None) -> tuple:
    """Make each component's largest-|loading| entry positive, so the output does not depend on the SVD routine's arbitrary signs."""
    vt = vt.copy()
    u = None if u is None else u.copy()
    for k in range(vt.shape[0]):
        if vt[k, np.argmax(np.abs(vt[k]))] < 0:
            vt[k] *= -1
            if u is not None:
                u[:, k] *= -1
    return vt, u


def pca(X) -> dict:
    """Correlation-matrix PCA of the rows of X: scores, loadings (variables x components), explained (shares), the frame mean and sd (a constant column gets sd 1)."""
    X = np.asarray(X, dtype=float)
    mean, sd = X.mean(axis=0), X.std(axis=0, ddof=1)
    sd = np.where(sd == 0, 1.0, sd)
    Z = (X - mean) / sd
    u, s, vt = np.linalg.svd(Z / math.sqrt(len(X) - 1), full_matrices=False)
    vt, u = _fix_signs(vt, u)
    eig = s ** 2
    return {"scores": Z @ vt.T, "loadings": vt.T, "eigenvalues": eig, "explained": list(eig / eig.sum()), "mean": mean, "sd": sd}


def pca_project(model: dict, X) -> np.ndarray:
    """Scores of new rows on a fitted PCA (the frame's mean and sd, the frame's components)."""
    return ((np.asarray(X, dtype=float) - model["mean"]) / model["sd"]) @ model["loadings"]


def correspondence_analysis(table: pd.DataFrame, supplementary: pd.DataFrame | None = None) -> dict:
    """Simple correspondence analysis of a counts table (rows x columns), by SVD of the standardised residuals.

    Rows and columns that sum to zero are dropped (`rows`, `cols` say what is left). Coordinates are PRINCIPAL (a symmetric map). `inertia` are the
    eigenvalues, `pct` their shares of the total; `total_inertia` is chi-square / n, which is DESCRIPTIVE here (the expected counts are tiny: no test is made).
    `supplementary` rows (same columns) are projected on the axes and add no inertia."""
    t = table.loc[table.sum(axis=1) > 0, table.sum(axis=0) > 0]
    N = t.to_numpy(dtype=float)
    n = N.sum()
    P = N / n
    r, c = P.sum(axis=1), P.sum(axis=0)
    S = (P - np.outer(r, c)) / np.sqrt(np.outer(r, c))
    u, s, vt = np.linalg.svd(S, full_matrices=False)
    k = min(N.shape) - 1
    vt, u = _fix_signs(vt[:k], u[:, :k])
    s = s[:k]
    row_std, col_std = u / np.sqrt(r)[:, None], vt.T / np.sqrt(c)[:, None]
    row_coords, col_coords = row_std * s, col_std * s
    inertia = s ** 2
    out = {"rows": list(t.index), "cols": list(t.columns), "row_coords": row_coords, "col_coords": col_coords, "row_mass": r, "col_mass": c,
           "inertia": list(inertia), "pct": list(100 * inertia / inertia.sum()), "total_inertia": float((S ** 2).sum()), "n": float(n),
           "row_quality": (row_coords[:, :2] ** 2).sum(axis=1) / np.maximum((row_coords ** 2).sum(axis=1), 1e-300),
           "col_quality": (col_coords[:, :2] ** 2).sum(axis=1) / np.maximum((col_coords ** 2).sum(axis=1), 1e-300),
           "row_ctr": (r[:, None] * row_coords ** 2) / inertia, "col_ctr": (c[:, None] * col_coords ** 2) / inertia}
    if supplementary is not None and len(supplementary):
        prof = supplementary[t.columns].to_numpy(dtype=float)
        prof = prof / prof.sum(axis=1, keepdims=True)
        out["sup_rows"], out["sup_coords"] = list(supplementary.index), prof @ col_std
    return out


# ---- hazard encoding ---------------------------------------------------------------------------------------------------------

def _parts(value) -> list:
    return [p.strip() for p in str(value).split("|") if p.strip()]


def _max_code(value, fn) -> int:
    return max([fn(p) for p in _parts(value)] or [0])


def _iarc(p: str) -> int:
    return {"1": 3, "2A": 2, "2B": 1}.get(p.upper(), 0)


def _epa(p: str) -> int:
    p = p.lower()
    if p.startswith("likely") or p.startswith("group b"):
        return 2
    return 1 if p.startswith("suggestive") or p.startswith("group c") else 0


def _clp(p: str) -> int:
    return {"1A": 2, "1B": 2, "2": 1}.get(p.upper(), 0)


def _who(p: str) -> int:
    return {"IA": 4, "IB": 3, "II": 2, "III": 1}.get(p.upper(), 0)       # U, O (obsolete), FM and blank: no acute-hazard class


def _yes(v) -> int:
    return 1 if str(v).strip().lower() in ("yes", "true", "1") else 0


def encode_hazard(row: dict) -> dict:
    """The six ordinal hazard codes of a pesticide's published flags. Where a source lists several values the highest is kept; `not matched` and blank are 0
    (no classification could be read), and `n_not_matched` says how many flags that was."""
    return {"iarc": _max_code(row.get("iarc_group", ""), _iarc), "epa": _max_code(row.get("epa_descriptor", ""), _epa),
            "clp_carc": _max_code(row.get("clp_carc", ""), _clp), "stot_ns": _yes(row.get("clp_stot_re_ns", "")),
            "who": _max_code(row.get("who_class", ""), _who), "ache": _yes(row.get("ache_inhibitor", ""))}


def n_not_matched(row: dict) -> int:
    return sum(1 for f in ("iarc_group", "epa_descriptor", "clp_carc", "clp_stot_re_ns", "who_class") if str(row.get(f, "")).strip() == NOT_MATCHED)


def attribute_flags(code: dict, tier) -> dict:
    """The eight binary attributes the Fisher tests use, from the ordinal codes."""
    carc = int(code["iarc"] >= 1 or code["epa"] >= 1 or code["clp_carc"] >= 1)
    return {"iarc_1_2A_2B": int(code["iarc"] >= 1), "epa_carc_potential": int(code["epa"] >= 1), "clp_carc_any": int(code["clp_carc"] >= 1),
            "any_carc_descriptor": carc, "clp_stot_re_ns": int(code["stot_ns"] == 1), "who_Ia_Ib_II": int(code["who"] >= 2),
            "ache_inhibitor": int(code["ache"] == 1), "study25_tier3": int(str(tier) == "3")}


# ---- records ----------------------------------------------------------------------------------------------------------------

def _split_states(value) -> list:
    parts = [s.strip() for s in str(value).split(";") if s.strip()]
    return parts or ["not stated"]


def with_status(records: pd.DataFrame) -> pd.DataFrame:
    """The records with `status_group` (the registered Fig. 3 group, `pem.names.fig3_group`) and `status_today` of the molecule."""
    out = records.copy()
    cache = {a: status_today(a)[0] for a in set(out.loc[out["level"].eq("molecule"), "active"])}
    out["status_today"] = [cache.get(a, "") if lv == "molecule" else "" for a, lv in zip(out["active"], out["level"])]
    out["status_group"] = [fig3_group(cache[a], lv, active=a) if lv == "molecule" else fig3_group("", lv) for a, lv in zip(out["active"], out["level"])]
    return out


def _layers(records: pd.DataFrame) -> dict:
    return {"main": _main_individual(records), "biomarker": records[records["layer"].eq("biomarker")]}


def concentration_tables(records: pd.DataFrame, frame_actives=()) -> tuple:
    """(long counts, indices, status table). `records` must carry `status_group` (`with_status`). Counts are exact; nothing is resampled."""
    rows, idx, status_rows = [], [], []
    for layer, frame in _layers(records).items():
        mol = frame[frame["level"].eq("molecule")]
        dims = {"molecule": mol.assign(cat=mol["active"]),
                "class": frame[frame["cls"].ne("")].assign(cat=lambda f: f["cls"]),
                "state": frame.assign(cat=frame["state"].map(_split_states)).explode("cat"),
                "outcome_group": frame.assign(cat=frame["outcome_group"]),
                "exposure_route": frame.assign(cat=frame["exposure_route"].replace("", "not stated")),
                "status_group": frame.assign(cat=frame["status_group"])}
        for dim, d in dims.items():
            g = d.groupby("cat").agg(n_studies=("study_id", "nunique"), n_records=("study_id", "size")).sort_values(["n_records", "n_studies"], ascending=False)
            denominator = len(mol) if dim == "molecule" else len(frame)
            for cat, r in g.iterrows():
                rows.append({"layer": layer, "dimension": dim, "category": cat, "n_studies": int(r["n_studies"]), "n_records": int(r["n_records"]),
                             "share_of_records": r["n_records"] / denominator})
            named = g.drop(index=[i for i in ("not stated",) if i in g.index])
            for unit in ("n_records", "n_studies"):
                x = named[unit].to_numpy()
                if len(x):
                    idx.append({"layer": layer, "dimension": dim, "unit": unit, "n_categories": len(x), "total": int(x.sum()), "top1_share": top_share(x, 1),
                                "top5_share": top_share(x, 5), "gini": gini(x), "hhi": hhi(x)})
        if layer == "main":              # over the register frame, zeros included: how unequal is the evidence across pesticides that could have been studied
            counts = mol.groupby("active").agg(n_studies=("study_id", "nunique"), n_records=("study_id", "size"))
            universe = sorted(set(frame_actives) | set(counts.index))
            for unit in ("n_records", "n_studies"):
                x = counts[unit].reindex(universe).fillna(0).to_numpy()
                idx.append({"layer": layer, "dimension": "molecule_over_register_frame", "unit": unit, "n_categories": len(x), "total": int(x.sum()),
                            "top1_share": top_share(x, 1), "top5_share": top_share(x, 5), "gini": gini(x), "hhi": hhi(x)})
        for scope, d in (("all_records", frame), ("molecule_level_records", mol)):
            g = d.groupby("status_group").agg(n_studies=("study_id", "nunique"), n_records=("study_id", "size"))
            for grp in FIG3_ORDER:
                if grp in g.index or scope == "all_records":
                    n_rec = int(g["n_records"].get(grp, 0))
                    status_rows.append({"layer": layer, "scope": scope, "status_group": grp, "n_studies": int(g["n_studies"].get(grp, 0)), "n_records": n_rec,
                                        "n_molecules": int(d[d["status_group"].eq(grp) & d["level"].eq("molecule")]["active"].nunique()),
                                        "share_of_records": n_rec / len(d) if len(d) else float("nan")})
    return pd.DataFrame(rows), pd.DataFrame(idx), pd.DataFrame(status_rows)


# ---- network -------------------------------------------------------------------------------------------------------------------

def network_edges(records: pd.DataFrame) -> tuple:
    """(edges, n unspecified records left out). An edge is a pesticide (molecule, or `class: X` for a class-only record) and an outcome group, weighted by the
    number of distinct studies; `positive_share` is the share of its records whose direction is positive."""
    r = records[~records["level"].eq("unspecified")].copy()
    r["node"] = np.where(r["level"].eq("molecule"), r["active"], "class: " + r["cls"])
    r["node_kind"] = r["level"]
    rows = []
    for (node, outcome), g in r.groupby(["node", "outcome_group"], sort=True):
        d = g["direction"].value_counts()
        rows.append({"node": node, "node_kind": g["node_kind"].iloc[0], "outcome_group": outcome, "layer": "biomarker" if outcome in BIOMARKER_OUTCOMES else "main",
                     "n_studies": int(g["study_id"].nunique()), "n_records": len(g), **{f"n_{k}": int(d.get(k, 0)) for k in DIRECTIONS},
                     "positive_share": float(d.get("positive", 0) / len(g))})
    return pd.DataFrame(rows), int(records["level"].eq("unspecified").sum())


def network_nodes(records: pd.DataFrame, edges: pd.DataFrame, status_of: dict) -> pd.DataFrame:
    """One row per node: degree (edges), weighted degree (sum of the edges' study counts, so a study with two outcomes counts twice) and `n_studies`, the
    distinct studies at the node (what the figure sizes the node by)."""
    r = records[~records["level"].eq("unspecified")]
    node_of = np.where(r["level"].eq("molecule"), r["active"], "class: " + r["cls"])
    by_node, by_outcome = r.groupby(node_of)["study_id"].nunique(), r.groupby("outcome_group")["study_id"].nunique()
    rows = []
    for node, g in edges.groupby("node"):
        rows.append({"node": node, "node_type": "pesticide", "kind": g["node_kind"].iloc[0], "status_group": status_of.get(node, "class_only"),
                     "degree": len(g), "weighted_degree": int(g["n_studies"].sum()), "n_studies": int(by_node[node]), "n_records": int(g["n_records"].sum())})
    for node, g in edges.groupby("outcome_group"):
        rows.append({"node": node, "node_type": "outcome", "kind": OUTCOME_DOMAIN[node], "status_group": "", "degree": len(g),
                     "weighted_degree": int(g["n_studies"].sum()), "n_studies": int(by_outcome[node]), "n_records": int(g["n_records"].sum())})
    return pd.DataFrame(rows).sort_values(["node_type", "weighted_degree", "node"], ascending=[False, False, True], ignore_index=True)


# ---- direction and precision ------------------------------------------------------------------------------------------------------

def direction_table(records: pd.DataFrame) -> pd.DataFrame:
    """The share of records in each direction, with exact (Clopper-Pearson) intervals, for all records, by layer and by rob_tier. Descriptive: no pooling."""
    strata = [("all records", records)] + [(f"layer {k}", records[records["layer"].eq(k)]) for k in ("main", "biomarker")] + \
             [(f"rob_tier {t}", records[records["rob_tier"].eq(t)]) for t in ("1", "2", "3", "not_assessable", "checklist")]
    rows = []
    for name, g in strata:
        if not len(g):
            continue
        for d in DIRECTIONS:
            k = int(g["direction"].eq(d).sum())
            lo, hi = clopper_pearson(k, len(g))
            rows.append({"stratum": name, "direction": d, "n": k, "of": len(g), "share": k / len(g), "ci_low": lo, "ci_high": hi})
    return pd.DataFrame(rows)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def effect_records(records: pd.DataFrame) -> pd.DataFrame:
    """Records with an odds, risk or hazard ratio AND both interval ends, an estimate inside its interval and all three positive: log estimate and its SE
    ((ln upper - ln lower) / (2 x 1.959964)). Nothing is recomputed from the paper."""
    r = records[records["effect_measure"].isin(["OR", "RR", "HR"])].copy()
    est, lo, hi = (r[c].map(_num) for c in ("estimate", "ci_low", "ci_high"))
    ok = est.notna() & lo.notna() & hi.notna() & (lo > 0) & (est > 0) & (hi > 0) & (lo <= est) & (est <= hi)
    r = r[ok].copy()
    r["log_estimate"], r["se"] = est[ok].map(math.log), (hi[ok].map(math.log) - lo[ok].map(math.log)) / (2 * Z95)
    r["log_low"], r["log_high"] = lo[ok].map(math.log), hi[ok].map(math.log)
    return r.reset_index(drop=True)


def effect_exclusions(records: pd.DataFrame) -> dict:
    """Why records with a printed effect are not in the dot plot: not a ratio / no interval / estimate outside its interval (or not positive)."""
    has = records[records["estimate"].ne("")]
    ratio = has["effect_measure"].isin(["OR", "RR", "HR"])
    r = has[ratio]
    est, lo, hi = (r[c].map(_num) for c in ("estimate", "ci_low", "ci_high"))
    no_ci = lo.isna() | hi.isna()
    bad = ~no_ci & ~((lo > 0) & (est > 0) & (hi > 0) & (lo <= est) & (est <= hi))
    return {"not_a_ratio": int((~ratio).sum()), "no_interval": int(no_ci.sum()), "estimate_outside_interval": int(bad.sum())}


def small_study(effects: pd.DataFrame, n_perm: int = 10000) -> pd.DataFrame:
    """Kendall's tau-b between the log estimate and its SE, by outcome group, ONLY where there are at least 10 usable records (exploratory small-study asymmetry;
    the records are not independent, since a study can give several, so the permutation p is a description, not a test of publication bias)."""
    rows = []
    for outcome in OUTCOME_ORDER:
        g = effects[effects["outcome_group"].eq(outcome)]
        if not len(g):
            continue
        if len(g) < MIN_RECORDS_ASYMMETRY:
            rows.append({"outcome_group": outcome, "n_usable": len(g), "n_studies": int(g["study_id"].nunique()), "computed": False, "tau": float("nan"),
                         "p_permutation": float("nan"), "note": f"not computed: fewer than {MIN_RECORDS_ASYMMETRY} usable records"})
            continue
        rows.append({"outcome_group": outcome, "n_usable": len(g), "n_studies": int(g["study_id"].nunique()), "computed": True,
                     "tau": kendall_tau_b(g["log_estimate"], g["se"]), "p_permutation": kendall_permutation_p(g["log_estimate"], g["se"], n_perm=n_perm),
                     "note": "exploratory small-study asymmetry; records of one study are not independent"})
    return pd.DataFrame(rows)


# ---- hazard frame, space and tests ---------------------------------------------------------------------------------------------------

def hazard_frame(hazard: pd.DataFrame, table2: pd.DataFrame, n_studies: pd.Series) -> pd.DataFrame:
    """The register frame (study 25's 226 graded pesticides, plan 'Inputs: Hazard') PLUS the studied molecules outside it (24), one row each, with the six
    ordinal codes, the attribute flags and the number of main-layer studies. Hazard of a studied molecule outside the frame is Table 2's published flags
    (the plan's `not tiered by study 25` basis); `not matched` counts as 0 and is counted in `n_flags_not_matched`."""
    rows = []
    for _, h in hazard.iterrows():
        d = h.to_dict()
        rows.append({"active": d["pesticide_key"], "in_frame": True, "tier": d["tier"], "n_flags_not_matched": n_not_matched(d), **encode_hazard(d)})
    inside = {r["active"] for r in rows}
    for _, t in table2.iterrows():
        if t["active"] in inside:
            continue
        d = t.to_dict()
        rows.append({"active": d["active"], "in_frame": False, "tier": "not tiered", "n_flags_not_matched": n_not_matched(d), **encode_hazard(d)})
    f = pd.DataFrame(rows)
    f["n_studies_main"] = f["active"].map(n_studies).fillna(0).astype(int)
    f["studied"] = f["n_studies_main"] > 0
    flags = [attribute_flags({k: r[k] for k in HAZARD_VARS}, r["tier"]) for _, r in f.iterrows()]
    return pd.concat([f, pd.DataFrame(flags)], axis=1).sort_values(["in_frame", "tier", "active"], ascending=[False, True, True], ignore_index=True)


def hazard_space(frame: pd.DataFrame) -> dict:
    """PCA fitted on the register frame (the 226), the studied molecules outside it projected. Returns the model, the coordinates (PC1..PC3, z-space too) and
    descriptive distances: studied pesticides against the UNSTUDIED tier 3 ones (study 25's highest tier)."""
    inframe = frame[frame["in_frame"]].reset_index(drop=True)
    model = pca(inframe[list(HAZARD_VARS)].to_numpy(dtype=float))
    allz = (frame[list(HAZARD_VARS)].to_numpy(dtype=float) - model["mean"]) / model["sd"]
    scores = pca_project(model, frame[list(HAZARD_VARS)].to_numpy(dtype=float))
    out = frame.copy()
    for k in range(3):
        out[f"PC{k + 1}"] = scores[:, k]
    for j, v in enumerate(HAZARD_VARS):
        out[f"z_{v}"] = allz[:, j]
    studied = out["studied"].to_numpy()
    u3 = (out["in_frame"] & out["tier"].eq("3") & ~out["studied"]).to_numpy()
    u2 = (out["in_frame"] & out["tier"].eq("2") & ~out["studied"]).to_numpy()
    zc = [f"z_{v}" for v in HAZARD_VARS]
    Z = out[zc].to_numpy()

    def nn(src, dst):
        d = np.sqrt(((Z[src][:, None, :] - Z[dst][None, :, :]) ** 2).sum(axis=2))
        return d.min(axis=1)

    stats = {"n_studied": int(studied.sum()), "n_unstudied_tier3": int(u3.sum()), "n_unstudied_tier2": int(u2.sum()),
             "centroid_distance_studied_vs_unstudied_tier3": float(np.linalg.norm(Z[studied].mean(0) - Z[u3].mean(0))),
             "centroid_distance_studied_vs_unstudied_tier2": float(np.linalg.norm(Z[studied].mean(0) - Z[u2].mean(0))),
             "mean_nearest_studied_distance_unstudied_tier3": float(nn(u3, studied).mean()),
             "mean_nearest_studied_distance_unstudied_tier2": float(nn(u2, studied).mean()),
             "share_unstudied_tier3_within_1_sd_of_a_studied_pesticide": float((nn(u3, studied) <= 1.0).mean()),
             "share_unstudied_tier2_within_1_sd_of_a_studied_pesticide": float((nn(u2, studied) <= 1.0).mean()),
             "mean_PC1_studied": float(out.loc[studied, "PC1"].mean()), "mean_PC1_unstudied_tier3": float(out.loc[u3, "PC1"].mean()),
             "mean_PC2_studied": float(out.loc[studied, "PC2"].mean()), "mean_PC2_unstudied_tier3": float(out.loc[u3, "PC2"].mean()),
             "mean_PC1_register_frame": float(out.loc[out["in_frame"], "PC1"].mean())}
    return {"model": model, "coords": out, "stats": stats}


def hazard_tests(frame: pd.DataFrame) -> pd.DataFrame:
    """Fisher exact tests of 'has an Indian main-layer study' against each hazard attribute, in two frames (the 226 register frame; the 35 tier 3 pesticides),
    Holm-adjusted within each frame. Every row also carries the exact intervals of the two proportions, the exact conditional odds-ratio interval and the
    smallest p the margins allow (`min_attainable_p`): where it is not below 0.05 the test could not have been significant whatever the data."""
    rows = []
    inframe = frame[frame["in_frame"]]
    frames = {"register_frame_226": (inframe, ATTRIBUTES), "tier3_35": (inframe[inframe["tier"].eq("3")], tuple(a for a in ATTRIBUTES if a != "study25_tier3"))}
    for name, (f, attrs) in frames.items():
        block = []
        for a in attrs:
            flagged, unflagged = f[f[a] == 1], f[f[a] == 0]
            ys, ns, yu, nu = int(flagged["studied"].sum()), len(flagged) - int(flagged["studied"].sum()), int(unflagged["studied"].sum()), \
                len(unflagged) - int(unflagged["studied"].sum())
            p = fisher_exact_two_sided(ys, ns, yu, nu)
            lo, hi = fisher_odds_ratio_ci(ys, ns, yu, nu)
            pmin = fisher_min_p(ys, ns, yu, nu)
            fl_ci = clopper_pearson(ys, len(flagged)) if len(flagged) else (float("nan"), float("nan"))
            un_ci = clopper_pearson(yu, len(unflagged)) if len(unflagged) else (float("nan"), float("nan"))
            block.append({"frame": name, "attribute": a, "n_flagged": len(flagged), "flagged_studied": ys, "flagged_share_studied": ys / len(flagged) if len(flagged) else float("nan"),
                          "flagged_ci_low": fl_ci[0], "flagged_ci_high": fl_ci[1], "n_unflagged": len(unflagged), "unflagged_studied": yu,
                          "unflagged_share_studied": yu / len(unflagged) if len(unflagged) else float("nan"), "unflagged_ci_low": un_ci[0], "unflagged_ci_high": un_ci[1],
                          "odds_ratio_sample": (ys * nu) / (ns * yu) if ns * yu else (math.inf if ys * nu else float("nan")),
                          "odds_ratio_ci_low": lo, "odds_ratio_ci_high": hi, "p_fisher": p, "min_attainable_p": pmin,
                          "power_note": ("cannot reach p < 0.05 with these margins: no power at all" if pmin >= 0.05 else
                                         f"can reach p < 0.05 only if the table is extreme (smallest attainable p {pmin:.3g}); {ys + yu} studied in all")})
        for row, adj in zip(block, holm([b["p_fisher"] for b in block])):
            row["p_holm"] = adj
        rows += block
    return pd.DataFrame(rows)


# ---- class x outcome tables ---------------------------------------------------------------------------------------------------------------

def class_outcome_table(records: pd.DataFrame, outcomes) -> pd.DataFrame:
    """Distinct studies per chemical class x outcome group (a molecule-level record counts for its class; class-level records for theirs; `unspecified` records
    have no class and are left out). `other` is the residual bucket, not a class: it is in the table and is a SUPPLEMENTARY row in the analysis."""
    r = records[records["cls"].ne("") & records["outcome_group"].isin(outcomes)]
    t = r.groupby(["cls", "outcome_group"])["study_id"].nunique().unstack(fill_value=0)
    return t.reindex(columns=[o for o in outcomes if o in t.columns]).astype(int)
