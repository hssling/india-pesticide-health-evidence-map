"""Task 29 (DEV-25): the union listing and the union grouping read-back in src/08_population_map.py (`--union`).

Unit tests on synthetic frames and a synthetic root (run everywhere; no test writes under the repository root); the one real-data test skips, with the reason, where data_raw/ is absent."""
import importlib
from pathlib import Path

import pandas as pd
import pytest

pm = importlib.import_module("08_population_map")

ROOT = Path(__file__).resolve().parents[1]


def listed_rows(*items):
    """items: (paper, label). Rows in LIST_COLUMNS."""
    return pd.DataFrame([{"paper": p, "label": label, "first_author": label.split()[0], "state": "Kerala", "period": "2008", "n": "100", "report_type": "full_paper"}
                         for p, label in items], columns=pm.LIST_COLUMNS)


def union_of(registered, arm):
    return pm.union_listing(listed_rows(*registered), listed_rows(*arm))


# ---- the listing ---------------------------------------------------------------------------------------------------

def test_the_union_lists_both_rounds_with_a_source_that_is_not_in_the_prompt():
    listed = union_of([("pmid:2", "Panda Kerala"), ("pmid:1", "Rao Punjab")], [("pmid:3", "Singh Delhi")])
    assert list(listed.columns) == pm.UNION_COLUMNS and list(listed["paper"]) == ["pmid:1", "pmid:2", "pmid:3"]
    assert dict(zip(listed["paper"], listed["source"])) == {"pmid:1": "registered", "pmid:2": "registered", "pmid:3": "backward"}
    prompt = pm.grouping_prompt(listed)
    table = prompt.split("The table to group:\n\n")[1]
    assert table.splitlines()[0] == ",".join(pm.PROMPT_COLUMNS) and "source" not in table and "backward" not in table
    assert prompt.startswith((ROOT / "docs" / "prompts" / "population_group.md").read_text(encoding="utf-8").strip())


def test_a_label_carried_by_papers_of_both_rounds_is_reported_and_never_merged():
    with pytest.raises(ValueError, match="both rounds"):
        union_of([("pmid:1", "Rao Punjab 2008")], [("pmid:2", "  rao  PUNJAB 2008 ")])      # `_n` normalisation: case and spacing
    assert pm.label_clashes(pm.union_listing(listed_rows(("pmid:1", "A")), listed_rows(("pmid:2", "B")))) == {}


def test_a_label_shared_inside_one_round_is_not_a_clash():
    listed = union_of([("pmid:1", "Rao Punjab"), ("pmid:2", "Rao Punjab")], [("pmid:3", "Singh Delhi"), ("pmid:4", "Singh Delhi")])
    assert pm.label_clashes(listed) == {} and listed["label"].map(pm._n).nunique() == 2


def test_a_paper_in_both_rounds_is_refused():
    with pytest.raises(ValueError, match="both rounds"):
        union_of([("pmid:1", "A")], [("pmid:1", "B")])


# ---- the read-back ---------------------------------------------------------------------------------------------------

def returned(*rows):
    return pd.DataFrame(rows, columns=pm.RETURN_COLUMNS)


def test_the_union_grouping_is_read_as_strictly_as_the_registered_one():
    listed = union_of([("pmid:1", "A"), ("pmid:2", "B")], [("pmid:3", "C")])
    good = returned(("pmid:1", "A", "G1", "same cohort"), ("pmid:2", "B", "G1", "same cohort"), ("pmid:3", "C", "G2", ""))
    table = pm.read_grouping(good, listed)
    assert dict(zip(table["label"], table["population_id"])) == {"A": "G1", "B": "G1", "C": "G2"}
    with pytest.raises(ValueError, match="not grouped"):
        pm.read_grouping(good.iloc[:2], listed)                                           # an arm paper the grouper left out
    with pytest.raises(ValueError, match="not in the list"):
        pm.read_grouping(pd.concat([good, returned(("pmid:9", "Z", "G3", ""))]), listed)
    with pytest.raises(ValueError, match="no reason"):
        pm.read_grouping(returned(("pmid:1", "A", "G1", ""), ("pmid:2", "B", "G1", ""), ("pmid:3", "C", "G2", "")), listed)


# ---- the comparison with the registered-only map ------------------------------------------------------------------------

def label_map(**groups):
    return pd.DataFrame({"label": list(groups), "population_id": list(groups.values()), "reason": ""})


def test_only_pairs_of_registered_papers_whose_togetherness_differs_are_listed():
    registered = listed_rows(("pmid:1", "A"), ("pmid:2", "B"), ("pmid:3", "C"), ("pmid:4", "D"))
    reg_map = label_map(A="R1", B="R1", C="R2", D="R3")
    union_map = label_map(A="U1", B="U2", C="U2", D="U3", X="U1")                        # A-B apart now, B-C together now; A-X is an arm paper's pair and is not a registered pair
    changes = pm.togetherness_changes(reg_map, union_map, registered)
    assert list(changes.columns) == pm.COMPARISON_COLUMNS
    assert changes.to_dict("records") == [
        {"paper_a": "pmid:1", "paper_b": "pmid:2", "together_registered": "yes", "together_union": "no"},
        {"paper_a": "pmid:2", "paper_b": "pmid:3", "together_registered": "no", "together_union": "yes"}]
    same = pm.togetherness_changes(reg_map, label_map(A="U9", B="U9", C="U8", D="U7"), registered)
    assert len(same) == 0 and list(same.columns) == pm.COMPARISON_COLUMNS            # new ids, same groups: nothing changed
    with pytest.raises(ValueError, match="absent"):
        pm.togetherness_changes(reg_map, label_map(A="U1"), registered)


def test_collect_union_writes_the_union_map_and_the_comparison_and_leaves_the_registered_map(tmp_path):
    listed = union_of([("pmid:1", "A"), ("pmid:2", "B")], [("pmid:3", "C")])
    (tmp_path / "data" / "extraction").mkdir(parents=True)
    registered_map = tmp_path / "data" / "extraction" / "population_map.csv"
    label_map(A="R1", B="R2").to_csv(registered_map, index=False, lineterminator="\n")
    before = registered_map.read_bytes()
    folder = tmp_path / "data_raw" / "extraction" / "population_union" / "returned"
    folder.mkdir(parents=True)
    returned(("pmid:1", "A", "G1", "same cohort"), ("pmid:2", "B", "G1", "same cohort"), ("pmid:3", "C", "G2", "")).to_csv(folder / "g.csv", index=False)
    table, changes = pm.collect_union(tmp_path, listed)
    assert len(table) == 3 and len(changes) == 1
    written = pd.read_csv(tmp_path / "data" / "extraction" / "population_map_union.csv", dtype=str, keep_default_na=False)
    assert list(written.columns) == pm.MAP_COLUMNS and len(written) == 3
    assert pd.read_csv(tmp_path / "outputs" / "population_union_vs_registered.csv", dtype=str)["together_union"].tolist() == ["yes"]
    assert registered_map.read_bytes() == before
    check = pd.read_csv(tmp_path / "outputs" / "population_union_author_check.csv", dtype=str, keep_default_na=False)
    assert list(check.columns) == pm.AUTHOR_CHECK_COLUMNS and list(check["papers"]) == ["pmid:1; pmid:2"] and list(check["run1_kept_apart"]) == ["not run"]
    assert not (tmp_path / "outputs" / "population_union_vs_run1.csv").exists()            # no superseded run on disk: no run-1 outputs
    with pytest.raises(ValueError, match="no CSV"):
        pm.collect_union(tmp_path / "data", listed)


# ---- the real data ---------------------------------------------------------------------------------------------------

@pytest.mark.skipif(not (ROOT / "data_raw" / "extraction" / "adjudication_backward").exists(),
                    reason="data_raw/ is not in this checkout (git-ignored); the listing is rebuilt from the adjudicators' rows")
def test_the_real_union_is_the_registered_studies_plus_the_arms_included_papers_and_no_hold():
    listed = pm.list_union(ROOT)
    status = pd.read_csv(ROOT / "data" / "extraction" / "paper_status_backward.csv", dtype=str, keep_default_na=False)
    arm_included = set(status.loc[status["status"] == "included", "paper"])
    held = set(pd.read_csv(ROOT / "data" / "extraction" / "provisional_backward.csv", dtype=str, keep_default_na=False)["paper"])
    registered = pm.list_labels(ROOT)
    assert set(listed.loc[listed["source"] == "backward", "paper"]) == arm_included and not (set(listed["paper"]) & held)
    assert set(listed.loc[listed["source"] == "registered", "paper"]) == set(registered["paper"])
    assert len(listed) == len(registered) + len(arm_included) and listed["paper"].is_unique
    assert pm.label_clashes(listed) == {}
