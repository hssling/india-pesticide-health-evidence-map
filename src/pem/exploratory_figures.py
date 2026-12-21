"""The exploratory figures (Task 35, DEV-31): drawn from the tables `pem.exploratory` builds, 300 dpi, every title says "exploratory, post hoc".

Colour. Blue, orange and grey mean a DIRECTION of a reported association (as in Fig. 2) and nothing else: the edge colour of the network (grey to orange = the
share of positive records) and the direction panels use them. The register status of a pesticide (Fig. 3's groups) has its own three colours and a marker;
the chemical-class and outcome-domain marks of the correspondence plot differ by SHAPE as well as colour, so no mark relies on colour alone.

The conceptual DAG is a drawing, not an estimate: `DAG_NODES` and `DAG_EDGES` are written to CSV beside it so that every box and arrow is checkable.
"""
import math
import textwrap
from pathlib import Path

import matplotlib
import matplotlib.ticker
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Patch  # noqa: E402

from pem import exploratory as ex  # noqa: E402
from pem.figures import BLUE, GREY, GRID, INK, MUTED, ORANGE, display_name  # noqa: E402

DPI = 300
TAG = "Exploratory, post hoc, not pre-registered"
STATUS_COLOUR = {"registered": "#1b7f79", "banned_or_withdrawn": "#8a5a2b", "refused_or_never_registered": "#d4a72c", "class_only": "#ffffff", "unspecified": "#dddddd"}
STATUS_LABEL = {"registered": "Registered", "banned_or_withdrawn": "Banned or withdrawn", "refused_or_never_registered": "Refused or never registered",
                "class_only": "Class only", "unspecified": "Unspecified"}
DOMAIN_STYLE = {"cancer": ("#b2182b", "^"), "neurological": ("#6a3d9a", "s"), "biomarker": ("#4d4d4d", "D"), "chemical class": (INK, "o")}
OUTCOME_LABEL = {"haem_cancer": "Haematological cancer", "breast_cancer": "Breast cancer", "other_solid_cancer": "Other solid cancer", "childhood_cancer": "Childhood cancer",
                 "parkinson": "Parkinson's disease", "dementia_cognitive": "Dementia, cognition", "mnd": "Motor neurone disease", "neuropathy": "Peripheral neuropathy",
                 "neurodevelopment": "Neurodevelopment", "adult_function": "Adult neurological function", "cholinesterase": "Cholinesterase (biomarker)",
                 "genotoxicity": "Genotoxicity (biomarker)"}
VAR_SHORT = {"iarc": "IARC group", "epa": "US EPA descriptor", "clp_carc": "CLP carcinogen", "stot_ns": "CLP STOT nervous system", "who": "WHO acute class", "ache": "AChE inhibitor"}


def _save(fig, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, facecolor="#ffffff", bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)
    return path


def _style(ax, grid=None):
    ax.spines[["top", "right"]].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=INK, labelsize=7, length=2.5)
    if grid:
        ax.grid(axis=grid, color=GRID, lw=0.5)
        ax.set_axisbelow(True)


def _tag(fig, title, y=0.995):
    fig.suptitle(f"{title}\n{TAG}", fontsize=8.5, color=INK, y=y, x=0.01, ha="left", fontweight="bold", linespacing=1.3)


def _offsets():
    out = []
    for k in (4, 7, 11, 16, 23):
        for ang in range(0, 360, 30):
            dx, dy = k * math.cos(math.radians(ang)), k * math.sin(math.radians(ang))
            ha = "left" if dx > 1 else ("right" if dx < -1 else "center")
            va = "bottom" if dy > 1 else ("top" if dy < -1 else "center")
            out.append((dx, dy, ha, va))
    return out


_OFFSETS = _offsets()


def _labels(ax, pts, labels, colours=None, fontsize=6.3, radii=None, obstacles=(), margin=0, pins=None):
    """Label points without overlap: each label takes the first of 60 candidate positions around its point (nearest first) that overlaps no label already placed, no
    point marker (`radii`: marker radii in points) and not the frame of the axes; if none is free the position with the fewest overlaps is kept. Deterministic and
    bounded, with a thin leader line for a label that sits away from its point. `margin` (points, default 0) keeps a label that far from every marker as well (DEV-32: the
    correspondence plot, where a label touched the large organochlorine marker). `pins` ({label: (dx, dy, ha, va) in points}) gives a label a position to try FIRST, and pinned labels
    are placed before the others, which then route around them; a pin that overlaps something is dropped for the usual search."""
    pins = pins or {}
    fig = ax.figure
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    px = fig.dpi / 72
    marks = [ax.transData.transform(p) for p in pts]
    radii = radii if radii is not None else [3] * len(pts)
    mark_boxes = [(m[0] - (r + margin) * px, m[1] - (r + margin) * px, m[0] + (r + margin) * px, m[1] + (r + margin) * px) for m, r in zip(marks, radii)]
    mark_boxes += [(o[0] - 4 * px, o[1] - 4 * px, o[0] + 4 * px, o[1] + 4 * px) for o in (ax.transData.transform(q) for q in obstacles)]
    frame = ax.get_window_extent(renderer)
    placed = []

    def hits(box, own):
        n = sum(1 for q in placed if not (box.x1 < q.x0 or box.x0 > q.x1 or box.y1 < q.y0 or box.y0 > q.y1))
        n += sum(1 for j, m in enumerate(mark_boxes) if not (box.x1 < m[0] or box.x0 > m[2] or box.y1 < m[1] or box.y0 > m[3]) and (j != own))
        n += 0 if (frame.x0 <= box.x0 and box.x1 <= frame.x1 and frame.y0 <= box.y0 and box.y1 <= frame.y1) else 1
        return n

    order = sorted(range(len(pts)), key=lambda i: (labels[i] not in pins, marks[i][1], marks[i][0]))
    notes = {}
    for i in order:
        best = None
        grow = radii[i]
        for dx, dy, ha, va in ([pins[labels[i]]] if labels[i] in pins else []) + _OFFSETS:
            ux, uy = (dx / math.hypot(dx, dy), dy / math.hypot(dx, dy))
            note = ax.annotate(labels[i], xy=pts[i], xytext=(dx + ux * grow, dy + uy * grow), textcoords="offset points", fontsize=fontsize, ha=ha, va=va, annotation_clip=False,
                               color=(colours[i] if colours else INK),
                               arrowprops=dict(arrowstyle="-", lw=0.3, color=MUTED, shrinkA=0, shrinkB=grow) if math.hypot(dx, dy) > 8 else None)
            box = note.get_window_extent(renderer).expanded(1.05, 1.15)
            score = hits(box, i)
            if best is None or score < best[0]:
                if best is not None:
                    best[1].remove()
                best = (score, note, box)
            else:
                note.remove()
            if score == 0:
                break
        notes[i] = best[1]
        placed.append(best[2])
    return [notes[i] for i in range(len(pts))]


# ---- A1 ------------------------------------------------------------------------------------------------------------------------------

def fig_concentration(conc, indices, mol_main, frame, path):
    per = mol_main.groupby("active").agg(n_studies=("study_id", "nunique"), n_records=("study_id", "size"), status=("status_group", "first")).sort_values(
        ["n_studies", "n_records"], ascending=[True, True])
    fig = plt.figure(figsize=(7.5, 6.3), dpi=DPI)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.35, 1], wspace=0.38)
    ax = fig.add_subplot(gs[0])
    y = np.arange(len(per))
    ax.barh(y, per["n_studies"], color=[STATUS_COLOUR[s] for s in per["status"]], edgecolor=INK, lw=0.5, height=0.72)
    for yi, (n, r) in enumerate(zip(per["n_studies"], per["n_records"])):
        ax.text(n + 0.25, yi, f"{r} rec.", va="center", fontsize=6, color=MUTED)
    ax.set_yticks(y, [display_name(a) for a in per.index], fontsize=6.8)             # Fig. 2's capitals (HCH, DDT); the CSVs keep the lower-case names (DEV-33)
    ax.set_xlabel("Studies (main layer, molecule level; a study counts once per molecule)", fontsize=7, color=MUTED)
    ax.set_title("A. Where the molecule-level evidence sits", fontsize=8, loc="left", color=INK)
    ax.set_xlim(0, per["n_studies"].max() * 1.18)
    _style(ax, "x")
    ax.legend(handles=[Patch(facecolor=STATUS_COLOUR[s], edgecolor=INK, label=STATUS_LABEL[s]) for s in ("registered", "banned_or_withdrawn", "refused_or_never_registered")],
              fontsize=6.5, frameon=False, loc="lower right", title="Register status (Fig. 3 groups)", title_fontsize=6.5)
    bx = fig.add_subplot(gs[1])
    f = indices[(indices.layer == "main") & (indices.dimension == "molecule_over_register_frame") & (indices.unit == "n_records")].iloc[0]
    studied = mol_main.groupby("active").size()
    universe = sorted(set(frame["active"]))
    counts = studied.reindex(universe).fillna(0).to_numpy()
    xs, ys = ex.lorenz(counts)
    bx.plot([0, 1], [0, 1], color=GRID, lw=1, label="Equal share")
    bx.plot(xs, ys, color="#4a2c7a", lw=1.6, label="Records, main layer")
    bx.fill_between(xs, ys, xs, color="#cbbbe6", alpha=0.6)
    bx.set_xlabel("Cumulative share of the 250 pesticides\n(226 in the frame + 24 studied outside it)", fontsize=6.8, color=MUTED)
    bx.set_ylabel("Cumulative share of molecule-level records", fontsize=7, color=MUTED)
    bx.set_title("B. Concentration across the register frame", fontsize=8, loc="left", color=INK)
    bx.text(0.03, 0.97, f"Gini {f['gini']:.3f}\nHHI {f['hhi']:.3f}\nTop 5 molecules: {100 * f['top5_share']:.0f}% of records\n{int((counts == 0).sum())} of {len(counts)} pesticides: no study",
            fontsize=6.8, color=INK, va="top", transform=bx.transAxes, linespacing=1.45)
    bx.set_xlim(0, 1)
    bx.set_ylim(0, 1.02)
    bx.legend(fontsize=6.5, frameon=False, loc="center left", bbox_to_anchor=(0.02, 0.5))
    _style(bx, "both")
    _tag(fig, "Concentration of the Indian evidence on pesticides and cancer or neurological disease")
    fig.subplots_adjust(top=0.9, left=0.12, right=0.97, bottom=0.12)
    return _save(fig, path)


# ---- A2 ------------------------------------------------------------------------------------------------------------------------------

def _mix(share):
    g, o = np.array(matplotlib.colors.to_rgb(GREY)), np.array(matplotlib.colors.to_rgb(ORANGE))
    return tuple(g + (o - g) * share)


def network_layout(edges: pd.DataFrame) -> tuple:
    """Deterministic bipartite layout: outcomes in the fixed domain order (cancer, neurological, biomarker), pesticides by the study-weighted mean position of their
    outcomes, ties by name. Returns ({pesticide: y}, {outcome: y}), y in [0, 1] from the top."""
    outcomes = [o for o in ex.OUTCOME_ORDER if o in set(edges["outcome_group"])]
    oy = {o: i for i, o in enumerate(outcomes)}
    bary = {n: float(np.average([oy[o] for o in g["outcome_group"]], weights=g["n_studies"])) for n, g in edges.groupby("node")}
    order = sorted(bary, key=lambda n: (round(bary[n], 6), n))
    py = {n: i / max(len(order) - 1, 1) for i, n in enumerate(order)}
    return py, {o: i / max(len(outcomes) - 1, 1) for i, o in enumerate(outcomes)}


def fig_network(edges, nodes, path):
    py, oy = network_layout(edges)
    fig = plt.figure(figsize=(7.5, 8.9), dpi=DPI)
    ax = fig.add_axes([0.24, 0.115, 0.50, 0.80])
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(1.03, -0.03)
    ax.axis("off")
    for r in edges.sort_values("n_studies").itertuples():
        ax.plot([0, 1], [py[r.node], oy[r.outcome_group]], color=_mix(r.positive_share), lw=0.5 + 0.8 * r.n_studies ** 0.85, alpha=0.8, solid_capstyle="round", zorder=1)
    pest = nodes[nodes.node_type == "pesticide"].set_index("node")
    for n, y in py.items():
        st = pest.loc[n, "status_group"]
        ax.scatter([0], [y], s=14 + 9 * pest.loc[n, "n_studies"], color=STATUS_COLOUR[st], edgecolor=INK, lw=0.7, zorder=3, hatch="////" if st == "class_only" else None)
        ax.text(-0.035, y, f"{display_name(n)}  ({pest.loc[n, 'n_studies']})", ha="right", va="center", fontsize=6.6, color=INK)
    out = nodes[nodes.node_type == "outcome"].set_index("node")
    for o, y in oy.items():
        colour, marker = DOMAIN_STYLE[ex.OUTCOME_DOMAIN[o]]
        ax.scatter([1], [y], s=24 + 9 * out.loc[o, "n_studies"], color=colour, marker=marker, edgecolor=INK, lw=0.5, zorder=3)
        ax.text(1.035, y, f"{OUTCOME_LABEL[o]}  ({out.loc[o, 'n_studies']})", ha="left", va="center", fontsize=6.6, color=INK)
    ax.text(0, -0.065, "Pesticide (studies)", ha="center", fontsize=7.2, color=INK, fontweight="bold")
    ax.text(1, -0.065, "Outcome group (studies)", ha="center", fontsize=7.2, color=INK, fontweight="bold")
    legend = fig.add_axes([0.08, 0.045, 0.86, 0.045])
    legend.axis("off")
    h = [Line2D([], [], marker="o", ls="", markerfacecolor=STATUS_COLOUR[s], markeredgecolor=INK, markersize=6, label=STATUS_LABEL[s]) for s in
         ("registered", "banned_or_withdrawn", "refused_or_never_registered", "class_only")]
    legend.legend(handles=h, loc="upper left", ncol=4, fontsize=6.4, frameon=False, title="Pesticide node: register status", title_fontsize=6.6, alignment="left", columnspacing=1)
    cax = fig.add_axes([0.10, 0.012, 0.28, 0.009])
    cax.imshow(np.linspace(0, 1, 100)[None, :], aspect="auto", cmap=matplotlib.colors.LinearSegmentedColormap.from_list("d", [GREY, ORANGE]), extent=[0, 100, 0, 1])
    cax.set_yticks([])
    cax.set_xticks([0, 50, 100], ["0%", "50%", "100%"], fontsize=6)
    cax.set_title("Edge colour: share of records reported as positive.  Edge width and node size: number of studies (all layers)", fontsize=6.4, color=INK, loc="left", x=0)
    _tag(fig, "Bipartite network of pesticides and outcome groups (main and biomarker layers; studies)")
    return _save(fig, path)


# ---- A3 ------------------------------------------------------------------------------------------------------------------------------

def fig_hazardspace(space, path):
    c, m = space["coords"], space["model"]
    rng = np.random.default_rng(ex.SEED)
    jit = rng.normal(0, 0.07, size=(len(c), 2))        # display only: the ordinal codes put many pesticides on one point
    x, y = c["PC1"].to_numpy() + jit[:, 0], c["PC2"].to_numpy() + jit[:, 1]
    fig = plt.figure(figsize=(7.5, 6.0), dpi=DPI)
    gs = fig.add_gridspec(1, 2, width_ratios=[2.2, 1], wspace=0.55)
    ax = fig.add_subplot(gs[0])
    inf, st = c["in_frame"].to_numpy(), c["studied"].to_numpy()
    low = inf & ~c["tier"].isin(["2", "3"]).to_numpy() & ~st
    t2 = inf & c["tier"].eq("2").to_numpy() & ~st
    t3 = inf & c["tier"].eq("3").to_numpy() & ~st
    ax.scatter(x[low], y[low], s=9, color="#d0d0d0", lw=0, label=f"Tier 1 and data-poor, unstudied ({low.sum()})", zorder=1)
    ax.scatter(x[t2], y[t2], s=12, color="#8f8f8f", lw=0, label=f"Tier 2, unstudied ({t2.sum()})", zorder=2)
    ax.scatter(x[t3], y[t3], s=34, marker="D", facecolor="none", edgecolor=INK, lw=0.9, label=f"Tier 3, unstudied ({t3.sum()})", zorder=3)
    from pem.names import status_today
    from pem.names import fig3_group
    stat = {a: fig3_group(status_today(a)[0], "molecule", active=a) for a in c.loc[st, "active"]}
    for grp in ("registered", "banned_or_withdrawn", "refused_or_never_registered"):
        sel = st & np.array([stat.get(a) == grp for a in c["active"]])
        ax.scatter(x[sel], y[sel], s=26 + 7 * c.loc[sel, "n_studies_main"].to_numpy(), color=STATUS_COLOUR[grp], edgecolor=INK, lw=0.8,
                   label=f"Studied, {STATUS_LABEL[grp].lower()} ({sel.sum()})", zorder=4)
    x0, x1 = ax.get_xlim()
    ax.set_xlim(x0 - 0.8, x1)                           # room for the long left-hand label (lambda-cyhalothrin) inside the frame (DEV-33)
    lab = c[st & ((c["n_studies_main"] >= 3) | c["in_frame"])]
    _labels(ax, [(x[i], y[i]) for i in lab.index], [f"{display_name(a)} ({n})" for a, n in zip(lab["active"], lab["n_studies_main"])], radii=[math.sqrt(26 + 7 * n) / 2 + 1 for n in lab["n_studies_main"]],
            obstacles=[(x[i], y[i]) for i in np.flatnonzero(t3 | t2)])
    ax.axhline(0, color=GRID, lw=0.6, zorder=0)
    ax.axvline(0, color=GRID, lw=0.6, zorder=0)
    ax.set_xlabel(f"PC1 ({100 * m['explained'][0]:.0f}% of variance)", fontsize=7, color=MUTED)
    ax.set_ylabel(f"PC2 ({100 * m['explained'][1]:.0f}% of variance)", fontsize=7, color=MUTED)
    ax.set_title("A. Register frame of 226 graded pesticides in hazard space, with the studied pesticides", fontsize=7.6, loc="left", color=INK)
    ax.legend(fontsize=6.1, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2)
    _style(ax)
    bx = fig.add_subplot(gs[1])
    yy = np.arange(len(ex.HAZARD_VARS))
    bx.barh(yy + 0.2, m["loadings"][:, 0], height=0.38, color="#4a2c7a", label="PC1")
    bx.barh(yy - 0.2, m["loadings"][:, 1], height=0.38, color="#9a82c2", label="PC2")
    bx.set_yticks(yy, [VAR_SHORT[v] for v in ex.HAZARD_VARS], fontsize=6.5)
    bx.invert_yaxis()
    bx.axvline(0, color=MUTED, lw=0.6)
    bx.set_xlabel("Loading", fontsize=7, color=MUTED)
    bx.set_title("B. What the axes are", fontsize=7.6, loc="left", color=INK)
    bx.legend(fontsize=6.4, frameon=False, loc="lower right")
    _style(bx, "x")
    s = space["stats"]
    fig.text(0.01, 0.002, f"Studied vs unstudied tier 3: centroids {s['centroid_distance_studied_vs_unstudied_tier3']:.2f} standard units apart; "
             f"{100 * s['share_unstudied_tier3_within_1_sd_of_a_studied_pesticide']:.0f}% of unstudied tier 3 have a studied pesticide within 1 unit. Points jittered for display; "
             "symbol area grows with studies.", fontsize=6.3, color=MUTED, ha="left", va="bottom", wrap=True)
    _tag(fig, "Hazard space of the pesticide register frame (principal components of six published hazard attributes)")
    fig.subplots_adjust(top=0.86, left=0.07, right=0.98, bottom=0.22)
    return _save(fig, path)


# ---- A4 ------------------------------------------------------------------------------------------------------------------------------

CA_PINS = {"main_plus_biomarker": {"Adult neurological function": (0, 11, "center", "bottom")}}      # DEV-32: its own marker's right-hand side ran into the genotoxicity marker


def fig_ca(ca, path):
    fig, axes = plt.subplots(2, 1, figsize=(7.5, 9.8), dpi=DPI, gridspec_kw={"height_ratios": [1, 1.5]})      # panel B is taller: its labels crowd the near-zero band (DEV-32)
    titles = {"main_layer": "A. Main-layer outcomes", "main_plus_biomarker": "B. Main-layer and biomarker outcomes"}
    for ax, (variant, res) in zip(axes, ca.items()):
        pct = res["pct"]
        pts, labs, cols, rad = [], [], [], []
        same = {}                                         # rows on one point (the residual bucket can share a class's profile): one label, said so (DEV-33)
        for i, r in enumerate(res["rows"]):
            ax.scatter(res["row_coords"][i, 0], res["row_coords"][i, 1], s=30 + 4 * res["row_mass"][i] * res["n"], marker="o", color=INK, zorder=3)
            same[(round(float(res["row_coords"][i, 0]), 9), round(float(res["row_coords"][i, 1]), 9))] = len(pts)
            pts.append(tuple(res["row_coords"][i, :2])), labs.append(display_name(r)), cols.append(INK), rad.append(math.sqrt(30 + 4 * res["row_mass"][i] * res["n"]) / 2 + 1)
        for i, r in enumerate(res.get("sup_rows", [])):
            ax.scatter(res["sup_coords"][i, 0], res["sup_coords"][i, 1], s=120, marker="o", facecolor="none", edgecolor=INK, lw=0.9, zorder=3)      # a ring: a row under it stays visible
            key = (round(float(res["sup_coords"][i, 0]), 9), round(float(res["sup_coords"][i, 1]), 9))
            if key in same:
                labs[same[key]] = f"{labs[same[key]]} = {display_name(r)} (supplementary)"
                rad[same[key]] = max(rad[same[key]], 7)
                continue
            pts.append(tuple(res["sup_coords"][i, :2])), labs.append(f"{display_name(r)} (supplementary)"), cols.append(MUTED), rad.append(5.5)
        merged = {}
        for i, o in enumerate(res["cols"]):
            colour, marker = DOMAIN_STYLE[ex.OUTCOME_DOMAIN[o]]
            ax.scatter(res["col_coords"][i, 0], res["col_coords"][i, 1], s=36, marker=marker, color=colour, edgecolor="white", lw=0.4, zorder=3)
            key = (round(float(res["col_coords"][i, 0]), 9), round(float(res["col_coords"][i, 1]), 9))
            merged.setdefault(key, []).append((OUTCOME_LABEL[o].replace(" (biomarker)", ""), colour))
        for (cx_, cy_), items in merged.items():          # outcomes with identical profiles sit on one point: one label, said so
            pts.append((cx_, cy_)), labs.append(" = ".join(t for t, _ in items)), cols.append(items[0][1]), rad.append(4)
        ax.axhline(0, color=GRID, lw=0.6)
        ax.axvline(0, color=GRID, lw=0.6)
        ax.set_xlabel(f"Dimension 1 ({pct[0]:.0f}% of inertia)", fontsize=7, color=MUTED)
        ax.set_ylabel(f"Dimension 2 ({pct[1]:.0f}% of inertia)", fontsize=7, color=MUTED)
        ax.set_title(titles[variant], fontsize=7.8, loc="left", color=INK)
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        padx, pady = 0.45 * (max(xs) - min(xs)) + 0.05, 0.2 * (max(ys) - min(ys)) + 0.05
        ax.set_xlim(min(xs) - 0.25 * padx, max(xs) + padx)
        ax.set_ylim(min(ys) - pady, max(ys) + pady)
        _style(ax)
        _labels(ax, pts, labs, cols, fontsize=6.1, radii=rad, margin=1.5, pins=CA_PINS.get(variant))
    handles = [Line2D([], [], marker=m_, ls="", color=c_, markersize=5.5, label=k) for k, (c_, m_) in DOMAIN_STYLE.items()]
    fig.legend(handles=handles, loc="lower center", ncol=4, fontsize=6.5, frameon=False, bbox_to_anchor=(0.5, 0.0))
    _tag(fig, "Correspondence analysis of chemical class by outcome group (studies; symmetric maps)")
    fig.subplots_adjust(top=0.91, left=0.09, right=0.97, bottom=0.08, hspace=0.3)
    return _save(fig, path)


# ---- A5 ------------------------------------------------------------------------------------------------------------------------------

def fig_direction_precision(direction, effects, small, path):
    fig = plt.figure(figsize=(7.5, 10.2), dpi=DPI)
    gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 1.9], hspace=0.28, wspace=0.32)
    ax = fig.add_subplot(gs[0, :])
    strata = ["all records", "layer main", "layer biomarker", "rob_tier 1", "rob_tier 2", "rob_tier 3", "rob_tier not_assessable", "rob_tier checklist"]
    nice = {"all records": "All records", "layer main": "Main layer", "layer biomarker": "Biomarker layer", "rob_tier 1": "Risk of bias tier 1", "rob_tier 2": "Tier 2",
            "rob_tier 3": "Tier 3", "rob_tier not_assessable": "Not assessable (abstract only)", "rob_tier checklist": "Biomarker checklist"}
    style = {"positive": (ORANGE, "o"), "null": (GREY, "s"), "inverse": (BLUE, "^"), "mixed": ("#ffffff", "D"), "not_reported": ("#ffffff", "x")}
    present = [s for s in strata if (direction.stratum == s).any() and int(direction[direction.stratum == s]["of"].iloc[0]) >= 10]      # tier 1 holds one record: its interval says nothing and is left off the plot (it stays in the CSV)
    for k, d in enumerate(ex.DIRECTIONS):
        g = direction[direction.direction == d].set_index("stratum")
        ys = np.array([present.index(s) for s in present]) + (k - 2) * 0.15
        colour, mk = style[d]
        ax.errorbar(g.loc[present, "share"], ys, xerr=[g.loc[present, "share"] - g.loc[present, "ci_low"], g.loc[present, "ci_high"] - g.loc[present, "share"]], fmt="none",
                    ecolor=INK if d in ("mixed", "not_reported") else colour, elinewidth=0.9, capsize=1.5, zorder=2)
        if mk == "x":
            ax.scatter(g.loc[present, "share"], ys, s=24, marker=mk, color=INK, lw=0.9, label=d.replace("_", " "), zorder=3)
        else:
            ax.scatter(g.loc[present, "share"], ys, s=24, marker=mk, facecolor=colour, edgecolor=INK, lw=0.7, label=d.replace("_", " "), zorder=3)
    ax.set_yticks(range(len(present)), [f"{nice[s]} (n={int(direction[direction.stratum == s]['of'].iloc[0])})" for s in present], fontsize=6.8)
    ax.invert_yaxis()
    ax.set_xlim(-0.02, 1.0)
    ax.set_xlabel("Share of records, with exact 95% interval (Clopper-Pearson)", fontsize=7, color=MUTED)
    ax.set_title("A. Direction of the reported association: what the papers report", fontsize=7.8, loc="left", color=INK)
    ax.legend(fontsize=6.4, frameon=False, ncol=5, loc="upper center", bbox_to_anchor=(0.5, -0.17))
    _style(ax, "x")
    bx = fig.add_subplot(gs[1, 0])
    order = [o for o in ex.OUTCOME_ORDER if (effects.outcome_group == o).any()]
    rows, ticks, y = [], [], 0
    for o in order:
        g = effects[effects.outcome_group == o].sort_values("log_estimate")
        for r in g.itertuples():
            rows.append((y, r))
            y += 1
        ticks.append((y - len(g) / 2 - 0.5, f"{OUTCOME_LABEL[o].replace(' (biomarker)', '')} ({len(g)})"))
        y += 1.2
    for y_, r in rows:
        colour = ORANGE if r.log_low > 0 else (BLUE if r.log_high < 0 else GREY)
        bx.plot([math.exp(r.log_low), math.exp(r.log_high)], [y_, y_], color=colour, lw=0.9, zorder=2)
        bx.scatter([math.exp(r.log_estimate)], [y_], s=11, color=colour, edgecolor=INK, lw=0.4, zorder=3)
    bx.axvline(1, color=INK, lw=0.7)
    bx.set_xscale("log")
    bx.set_xticks([0.1, 0.5, 1, 2, 5, 10, 50], ["0.1", "0.5", "1", "2", "5", "10", "50"], fontsize=6.5)
    bx.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    bx.set_yticks([t[0] for t in ticks], [t[1] for t in ticks], fontsize=6.4)
    bx.invert_yaxis()
    bx.set_xlabel("Reported odds or risk ratio and 95% interval (log scale); no pooling", fontsize=6.8, color=MUTED)
    bx.set_title(f"B. Each record with a ratio and both interval ends (n={len(effects)})", fontsize=7.4, loc="left", color=INK)
    _style(bx, "x")
    cx = fig.add_subplot(gs[1, 1])
    palette = {o: c_ for o, c_ in zip(order, ["#4a2c7a", "#9a82c2", "#1b7f79", "#8a5a2b", "#d4a72c", "#b2182b", "#6a3d9a", "#4d4d4d", "#7aa6c2", "#c27aa6", "#7ac27a", "#c2a77a"])}
    for o in order:
        g = effects[effects.outcome_group == o]
        cx.scatter(g["log_estimate"], g["se"], s=14, color=palette[o], edgecolor=INK, lw=0.3, label=OUTCOME_LABEL[o].replace(" (biomarker)", ""), zorder=3)
    cx.axvline(0, color=INK, lw=0.7)
    cx.invert_yaxis()
    cx.set_xlabel("Log of the ratio (0 = no difference)", fontsize=6.8, color=MUTED)
    cx.set_ylabel("Standard error of the log ratio (less precise downward)", fontsize=6.8, color=MUTED)
    cx.set_title("C. Effect against precision", fontsize=7.8, loc="left", color=INK)
    done = small[small["computed"]]
    note = "; ".join(f"{OUTCOME_LABEL[r.outcome_group].replace(' (biomarker)', '')}: Kendall tau {r.tau:.2f} (n={r.n_usable}, permutation p {"< 0.001" if r.p_permutation < 0.001 else format(r.p_permutation, ".3f")})" for r in done.itertuples())
    fig.text(0.02, 0.004, textwrap.fill("Small-study asymmetry (exploratory; computed only where an outcome group has at least 10 usable records): " + (note or "not computed for any outcome group")
                                        + ". Records of one study are not independent. Risk-of-bias tier 1 (one record) is left off panel A.", 150), fontsize=6.2, color=MUTED, va="bottom")
    cx.legend(fontsize=5.8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.07), ncol=2)
    _style(cx, "both")
    _tag(fig, "Direction and precision of the reported associations (descriptive; no pooling, no meta-analysis)")
    fig.subplots_adjust(top=0.93, left=0.2, right=0.97, bottom=0.2)
    return _save(fig, path)


# ---- A6 ------------------------------------------------------------------------------------------------------------------------------

def _node(id_, label, x, y, w, h, kind, ohat="", field="", inside=None, badge=""):
    return {"id": id_, "label": label, "x": x, "y": y, "w": w, "h": h, "kind": kind, "ohat": ohat, "field": field, "inside": inside, "badge": badge}


# coordinates are in a 100 x 100 canvas; `ohat` names the OHAT key item (or checklist) of the extraction form that scores the problem the box stands for
DAG_NODES = [
    _node("CONF", "Confounders and effect modifiers", 2, 76, 62, 22, "group", "confounding", "rob_confounding", badge="C"),
    _node("C_AGE", "Age", 4, 87, 9, 6, "confounder", "confounding", "rob_confounding", "CONF"),
    _node("C_SEX", "Sex", 15, 87, 9, 6, "confounder", "confounding", "rob_confounding", "CONF"),
    _node("C_SMOKE", "Smoking", 26, 87, 11, 6, "confounder", "confounding", "rob_confounding", "CONF"),
    _node("C_ALC", "Alcohol", 39, 87, 11, 6, "confounder", "confounding", "rob_confounding", "CONF"),
    _node("C_OCC", "Other occupational exposures", 4, 78, 22, 6.5, "confounder", "confounding", "rob_confounding", "CONF"),
    _node("C_SEP", "Socio-economic\nposition", 28, 78, 16, 6.5, "confounder", "confounding", "rob_confounding", "CONF"),
    _node("C_CO", "Co-exposure to\nother pesticides", 46, 78, 16, 6.5, "confounder", "confounding", "rob_confounding", "CONF"),
    _node("S_OCC", "Occupational\n(mixing, spraying)", 2, 59, 24, 9, "source", "", "exposure_route = occupational"),
    _node("S_RES", "Residential,\nspray drift", 2, 48, 24, 9, "source", "", "exposure_route = residential"),
    _node("S_FOOD", "Food and\ndrinking water", 2, 37, 24, 9, "source", "", "exposure_route = dietary"),
    _node("S_TAKE", "Take-home\n(clothing, household)", 2, 26, 24, 9, "source", "", "exposure_route = mixed (not scored separately)"),
    _node("EXP", "Pesticide exposure\n(molecule, class or\n'pesticides' as named)", 33, 42, 20, 16, "exposure", "", "pesticide_as_named, level", badge="E"),
    _node("DOSE", "Internal dose\n(biomarker layer:\ncholinesterase,\ngenotoxicity)", 58, 25, 20, 14, "dose", "", "layer = biomarker"),
    _node("OUT", "Cancer or\nneurological\noutcome", 83, 42, 15, 16, "outcome", "", "outcome_group (main layer)", badge="O"),
    _node("SEL", "Hospital-based controls\n(selection; collider)", 55, 59, 20, 10, "collider", "not scored", "design_group = case_control (no item scores selection)", badge="S"),
    _node("M_EXP", "Exposure misclassification:\njob title or recall rather than\nrecords or measurement", 28, 5, 28, 13, "measurement", "exposure", "rob_exposure, exposure_method", badge="E"),
    _node("M_DOSE", "Biomarker checklist:\nno comparison group, lab\nnot blind, small n, smoking\nand age not controlled", 58, 5, 21, 13, "measurement", "biomarker checklist",
          "bm_comparison, bm_lab_blinded, bm_n_adequate, bm_smoking_age", badge="B"),
    _node("M_OUT", "Outcome ascertainment:\nself-report, no confirmation,\nassessors aware of exposure", 81, 5, 18, 13, "measurement", "outcome", "rob_outcome", badge="O"),
]


def _edge(a, b, kind, fa, ta, note=""):
    return {"from": a, "to": b, "kind": kind, "from_anchor_x": fa[0], "from_anchor_y": fa[1], "to_anchor_x": ta[0], "to_anchor_y": ta[1], "note": note}


# anchors are fractions of the box (x from the left, y from the bottom)
DAG_EDGES = [
    _edge("S_OCC", "EXP", "causal", (1, .5), (0, .85)), _edge("S_RES", "EXP", "causal", (1, .5), (0, .62)), _edge("S_FOOD", "EXP", "causal", (1, .5), (0, .38)),
    _edge("S_TAKE", "EXP", "causal", (1, .5), (0, .15)),
    _edge("EXP", "OUT", "causal", (1, .5), (0, .5), "the registered main-layer question"), _edge("EXP", "DOSE", "causal", (1, .1), (0, .6)),
    _edge("DOSE", "OUT", "causal", (1, .6), (.2, 0), "the biomarker layer measures dose, not disease"),
    _edge("CONF", "EXP", "confounding", (.45, 0), (.4, 1)), _edge("CONF", "OUT", "confounding", (1, .1), (.5, 1)),
    _edge("EXP", "SEL", "selection", (.85, 1), (0, .5)), _edge("OUT", "SEL", "selection", (.1, 1), (1, .5)),
    _edge("M_EXP", "EXP", "measurement", (.5, 1), (.5, 0)), _edge("M_DOSE", "DOSE", "measurement", (.5, 1), (.5, 0)), _edge("M_OUT", "OUT", "measurement", (.5, 1), (.5, 0)),
]
_FILL = {"group": "#f3f3f3", "confounder": "#ffffff", "source": "#ffffff", "exposure": "#e6dff2", "dose": "#e6dff2", "outcome": "#cbbbe6", "measurement": "#fbf1c7",
         "collider": "#f6dede"}
_EDGE_STYLE = {"causal": (INK, "-", 1.1), "confounding": (MUTED, "-", 0.9), "selection": ("#a23a3a", (0, (3, 2)), 0.9), "measurement": ("#8a6d1a", (0, (2, 2)), 0.9)}


def fig_dag(path):
    fig = plt.figure(figsize=(7.5, 7.0), dpi=DPI)
    ax = fig.add_axes([0.01, 0.015, 0.98, 0.90])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    byid = {n["id"]: n for n in DAG_NODES}
    for n in DAG_NODES:
        dashed = n["kind"] == "collider"
        box = FancyBboxPatch((n["x"], n["y"]), n["w"], n["h"], boxstyle="round,pad=0,rounding_size=1.2", fc=_FILL[n["kind"]], ec=INK if n["kind"] != "confounder" else MUTED,
                             lw=1.1 if n["kind"] in ("exposure", "dose", "outcome") else 0.7, ls="--" if dashed else "-", zorder=2 if n["kind"] != "group" else 1)
        ax.add_patch(box)
        if n["kind"] == "group":
            ax.text(n["x"] + 1.5, n["y"] + n["h"] - 2, n["label"] + " (risk-of-bias domain: confounding)", fontsize=6.6, fontweight="bold", color=INK, va="center", zorder=3)
        else:
            ax.text(n["x"] + n["w"] / 2, n["y"] + n["h"] / 2, n["label"], fontsize=6.3 if n["kind"] != "confounder" else 6.2, color=INK, ha="center", va="center", zorder=3,
                    fontweight="bold" if n["kind"] in ("exposure", "outcome", "dose") else "normal", linespacing=1.15)
        if n["badge"]:
            ax.text(n["x"] + n["w"] - 1.2, n["y"] + n["h"] - 0.2, n["badge"], fontsize=6, fontweight="bold", ha="center", va="center", color="white", zorder=5,
                    bbox=dict(boxstyle="circle,pad=0.22", fc={"C": "#555555", "E": "#8a6d1a", "O": "#4a2c7a", "B": "#1b7f79", "S": "#a23a3a"}[n["badge"]], ec="none"))
    for e in DAG_EDGES:
        a, b = byid[e["from"]], byid[e["to"]]
        p = (a["x"] + e["from_anchor_x"] * a["w"], a["y"] + e["from_anchor_y"] * a["h"])
        q = (b["x"] + e["to_anchor_x"] * b["w"], b["y"] + e["to_anchor_y"] * b["h"])
        colour, ls, lw = _EDGE_STYLE[e["kind"]]
        ax.annotate("", xy=q, xytext=p, arrowprops=dict(arrowstyle="-|>", color=colour, lw=lw, ls=ls, shrinkA=0, shrinkB=0, mutation_scale=8), zorder=4)
    ax.text(68, 51.2, "main layer: exposure and disease", fontsize=5.8, color=MUTED, ha="center", va="bottom", zorder=4)
    key = ("Key: letters link boxes to the form's items\n"
           "C  OHAT key item: confounding\nE  OHAT key item: exposure\nO  OHAT key item: outcome\n"
           "B  biomarker checklist (no OHAT tier)\nS  selection: scored by no item\n"
           "black: causal path;  grey: confounding\nred dashed: collider conditioned on\ngold dotted: measurement problem")
    ax.text(67, 98.5, key, fontsize=5.6, color=INK, va="top", ha="left", linespacing=1.35, zorder=4,
            bbox=dict(boxstyle="round,pad=0.5", fc="#fafafa", ec=GRID, lw=0.6))
    fig.suptitle("Conceptual DAG of exposure, internal dose and disease, with the biases the extraction form scores\n"
                 "Conceptual, drawn by the author from the extraction form's risk-of-bias domains; nothing is estimated. " + TAG,
                 fontsize=7.8, color=INK, x=0.01, y=0.995, ha="left", fontweight="bold", linespacing=1.35)
    return _save(fig, path)
