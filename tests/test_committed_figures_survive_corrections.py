"""Task 30 (DEV-26): a verification correction can change a direction or an estimate, never the NUMBER of records, studies or papers: the tests that pin DEV figures must survive one.

A correction rewrites only the five verified fields (`pem.check.VERIFY_FIELDS`: effect_measure, estimate, ci_low, ci_high, direction) and, as their consequence, `direction_rule`. No figure of DEV-1..25 is a
count by one of those columns (the audit below is a test, so a later test cannot start to be one without this failing), and no key of a record, a study or a paper depends on them. Where a committed
table is compared with a rebuild or with another committed table (the combined records against each round's own), the comparison is table to table, so a corrected value is the same value on both sides
once both tables are rebuilt. These tests read only committed files and the code, so they run on a clean checkout and write nothing."""
import importlib
import re
from pathlib import Path

import pandas as pd

from pem.check import VERIFY_FIELDS
from test_reconcile_runner import assoc_row, frame, paper_row, pmap

rec = importlib.import_module("09_reconcile")

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
CORRECTABLE = tuple(VERIFY_FIELDS) + ("direction_rule",)
FIGURE_TESTS = ("test_reconcile_committed_figures.py", "test_reconcile_backward_committed_figures.py", "test_combine.py", "test_correction_notice.py", "test_zero_rows_and_provisional.py",
                "test_india_basis.py", "test_eligibility_overrides.py", "test_population_union.py", "test_reconcile_backward.py", "test_reread_merge.py")


def table(name):
    return pd.read_csv(ROOT / "data" / "extraction" / name, dtype=str, keep_default_na=False)


def pins_a_correctable_column(line) -> bool:
    column = "|".join(CORRECTABLE)
    patterns = [rf"""\[["']({column})["']\]\s*\.\s*(value_counts|nunique|isin|eq|ne|str\.contains|replace|map)\b""", rf"""groupby\(\s*\[?["']({column})["']""",
                rf"""["']({column})["']\s*\]\s*(==|!=|in)\s"""]
    return any(re.search(p, line) for p in patterns)


def test_the_audit_recognises_a_count_by_a_correctable_column():
    assert pins_a_correctable_column('assert records["direction"].value_counts().to_dict() == {"positive": 40}')
    assert pins_a_correctable_column('assert (records["estimate"] == "").sum() == 12') and pins_a_correctable_column('records.groupby("direction").size()')
    assert not pins_a_correctable_column('keep = ["record_id", "paper", "estimate", "ci_low", "ci_high", "direction"]')
    assert not pins_a_correctable_column('assert records["layer"].value_counts().to_dict() == {"main": 184}')


def test_no_committed_figure_test_counts_or_groups_by_a_column_a_correction_can_change():
    found = []
    for name in FIGURE_TESTS:
        for n, line in enumerate((TESTS / name).read_text(encoding="utf-8").splitlines(), 1):
            if pins_a_correctable_column(line):
                found.append(f"{name}:{n}: {line.strip()[:100]}")
    assert found == [], "a figure test pins a column a correction can change; pin it to the committed table instead:\n" + "\n".join(found)


def test_a_correction_changes_no_count_of_records_studies_key_groups_or_layers():
    rows = [paper_row("P001", population="A"), assoc_row("P001", "DDT"), assoc_row("P001", "endosulfan", "parkinson"), assoc_row("P001", "Fictional Trade Name XZ-9"),
            paper_row("P002", population="A", report_type="short_report"), assoc_row("P002", "DDT", outcome_text="leukaemia")]
    labels = ("A",)
    before = rec.build_tables(frame(rows), pmap(*labels))
    corrections = pd.DataFrame([
        {"record_id": "P001 | ddt | haem_cancer", "field": "direction", "primary": "positive", "verifier": "mixed", "decision": "mixed", "reason": "Table 2"},
        {"record_id": "P001 | ddt | haem_cancer", "field": "estimate", "primary": "2.1", "verifier": "9.9", "decision": "9.9", "reason": "Table 2"},
        {"record_id": "P001 | ddt | haem_cancer", "field": "ci_low", "primary": "1.1", "verifier": "none", "decision": "none", "reason": "Table 2"},
        {"record_id": "P001 | ddt | haem_cancer", "field": "ci_high", "primary": "3.4", "verifier": "none", "decision": "none", "reason": "Table 2"},
        {"record_id": "P001 | ddt | haem_cancer", "field": "effect_measure", "primary": "OR", "verifier": "HR", "decision": "HR", "reason": "Table 2"},
        {"record_id": "P001 | endosulfan | parkinson", "field": "direction", "primary": "positive", "verifier": "null", "decision": "null", "reason": "Table 3"}],
        columns=rec.CORRECTION_COLUMNS)
    after = rec.build_tables(frame(rows), pmap(*labels), corrections=corrections)
    changed = after.assoc_rows.set_index("row_id").loc[before.assoc_rows["row_id"]].reset_index()
    assert not changed[list(CORRECTABLE)].equals(before.assoc_rows[list(CORRECTABLE)])             # the corrections did change values
    keys = ["row_id", "paper", "outcome_group", "level", "active", "cls", "pesticide_as_named"]
    assert changed[keys].equals(before.assoc_rows[keys])                                          # and not one key, name or level
    assert after.counts == before.counts
    assert list(after.status["status"]) == list(before.status["status"])


def test_the_combined_records_of_both_rounds_are_each_rounds_own_records_but_for_the_union_s_columns():
    """Table to table, for both rounds: whatever a correction does to an estimate, direction or interval it does to the round's own table and the combined one alike."""
    combined, registered, backward = table("records_combined.csv"), table("records.csv"), table("records_backward.csv")
    keep = ["record_id", "paper", "effect_measure", "estimate", "ci_low", "ci_high", "direction", "direction_rule", "outcome_group", "active", "cls", "layer", "rob_tier"]
    for source, own in (("registered", registered), ("backward", backward)):
        part = combined[combined["source"] == source]
        merged = part[keep].merge(own[keep], on="record_id", suffixes=("_c", "_r"))
        assert len(merged) == len(part) > 0, source
        for column in keep[1:]:
            assert (merged[column + "_c"] == merged[column + "_r"]).all(), (source, column)
