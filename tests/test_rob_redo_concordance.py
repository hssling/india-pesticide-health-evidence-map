"""DEV-30: the redo's tiers were not adopted because they agree with the author's own rob_tier answers less often than the original tiers do."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("rob_redo_concordance", ROOT / "src/22_rob_redo_concordance.py")
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)


def test_the_redo_agrees_with_the_author_less_often_than_the_original_tiers():
    rows = _mod.concordance()
    assert len(rows) == 16
    assert sum(r["original_agrees"] for r in rows) == 13
    assert sum(r["redo_agrees"] for r in rows) == 4


def test_by_paper_the_original_agrees_on_seven_of_eight_and_the_redo_on_three():
    papers = _mod.by_paper(_mod.concordance())
    assert len(papers) == 8
    assert sum(a["original"] for a in papers.values()) == 7
    assert sum(a["redo"] for a in papers.values()) == 3


def test_the_redo_items_are_not_where_the_reconcile_reads_them():
    assert not (ROOT / "data/extraction/rob_redo_items.csv").exists()
    assert (ROOT / "data/extraction/rob_redo_items_not_adopted.csv").exists()
