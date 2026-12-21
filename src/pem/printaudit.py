"""Printed size of the text of a figure (Task 38, DEV-34): the journal prints a figure 17.5 cm wide, so a text drawn at `fontsize` pt in a figure whose saved width is W inches prints at
fontsize x (17.5 cm / W) pt. `audit` reads every visible text of a matplotlib figure (titles, tick labels, legend entries, annotations) and returns its printed size, so a figure can be held to
the rule "no text under 7 pt at print width" by a test, not by eye.

The saved width is the figure's tight bounding box plus the padding `savefig` adds (`pad_inches`), exactly what `bbox_inches="tight"` writes; for a figure saved without cropping it is the figure width.
"""
import matplotlib

matplotlib.use("Agg")
from matplotlib.text import Text  # noqa: E402

PRINT_WIDTH_CM = 17.5
PRINT_WIDTH_IN = PRINT_WIDTH_CM / 2.54
MIN_PRINTED_PT = 7.0


def saved_size_in(fig, tight=True, pad_inches=0.1) -> tuple:
    """(width, height) in inches of the PNG that `fig.savefig` writes: the tight bounding box plus the padding on each side, or the figure size when `tight` is False."""
    if not tight:
        return tuple(fig.get_size_inches())
    fig.canvas.draw()
    box = fig.get_tightbbox(fig.canvas.get_renderer())
    return box.width + 2 * pad_inches, box.height + 2 * pad_inches


def audit(fig, tight=True, pad_inches=0.1) -> dict:
    """{"width_in", "height_in", "scale", "height_cm_at_print_width", "texts": [(text, gid, fontsize, printed_pt)]} for every visible, non-empty text that lies inside the figure."""
    width, height = saved_size_in(fig, tight, pad_inches)
    scale = PRINT_WIDTH_IN / width
    renderer = fig.canvas.get_renderer()
    fig_box = fig.bbox
    texts = []
    for t in fig.findobj(Text):
        s = t.get_text().strip()
        if not s or not t.get_visible():
            continue
        try:
            box = t.get_window_extent(renderer)
        except Exception:      # a text that cannot be laid out is not drawn
            continue
        if box.width <= 0 or box.x1 < fig_box.x0 - 2 or box.x0 > fig_box.x1 + 2 or box.y1 < fig_box.y0 - 2 or box.y0 > fig_box.y1 + 2:
            continue           # a tick label outside the figure is not drawn
        texts.append((s.replace("\n", " "), t.get_gid() or "", t.get_fontsize(), t.get_fontsize() * scale))
    return {"width_in": width, "height_in": height, "scale": scale, "height_cm_at_print_width": PRINT_WIDTH_CM * height / width, "texts": texts}


def too_small(report: dict, minimum: float = MIN_PRINTED_PT) -> list:
    """The (text, gid, fontsize, printed_pt) entries of `audit` that print under `minimum` pt."""
    return [t for t in report["texts"] if t[3] < minimum - 1e-9]
