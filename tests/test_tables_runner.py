"""Phase 2, Task 12: src/11_tables.py and src/12_figures.py on a scratch repository (real pinned census and hazard table, fixture literature)."""
import importlib
import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
from p12_fixtures import FULLTEXT, HANDSEARCH_LOG, PAPER_STATUS, POOL, RECORDS, RETRACTIONS, ROUTES, SEARCH_LOG

from pem.linkage import REFUTED_AT

t11 = importlib.import_module("11_tables")
f12 = importlib.import_module("12_figures")
REAL = Path(__file__).resolve().parents[1]


def _stub_hazard(active):
    return {"tier": "3", "basis": "study 25 tier", "iarc_group": "2A", "epa_descriptor": "", "clp_carc": "", "clp_stot_re_ns": "",
            "who_class": "II", "ache_inhibitor": False}


def make_root(tmp_path, **replace) -> Path:
    root = tmp_path / "repo"
    files = {"data/search/records.csv": POOL, "outputs/search_log.csv": SEARCH_LOG, "outputs/handsearch_log.csv": HANDSEARCH_LOG,
             "data/screening/ta_routes.csv": ROUTES, "data/fulltext/status.csv": FULLTEXT, "outputs/retractions.csv": RETRACTIONS,
             "data/extraction/records.csv": RECORDS, "data/extraction/paper_status.csv": PAPER_STATUS}
    files.update(replace)
    for rel, frame in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(path, index=False, lineterminator="\n")
    (root / "data/pinned").mkdir(parents=True, exist_ok=True)
    for name in ("pesticide_hazard.csv", "census_pairs.csv"):
        shutil.copy(REAL / "data/pinned" / name, root / "data/pinned" / name)
    return root


def test_headline_json_carries_the_primary_measure_and_all_three_sensitivity_analyses(tmp_path):
    root = make_root(tmp_path)
    t11.build(root, hazard=_stub_hazard, registered=True)
    written = json.loads((root / "outputs" / "headline.json").read_text())
    assert {"n_targets", "n_no_study", "refuted", "sensitivity_class", "sensitivity_biomarker", "sensitivity_ecological",
            "layer_overlap", "n_abstract_only"} <= set(written)
    assert written["n_targets"] == 35 and REFUTED_AT == 18
    from pem.linkage import headline as linkage_headline
    from pem.linkage import gap_targets
    targets = gap_targets(pd.read_csv(root / "data/pinned/pesticide_hazard.csv", dtype=str, keep_default_na=False),
                          pd.read_csv(root / "data/pinned/census_pairs.csv", dtype=str, keep_default_na=False))
    assert set(linkage_headline(RECORDS, targets)) <= set(written)               # every key headline() returns is kept
    assert written["layer_overlap"] == 1 and written["abstract_only_share"] == [1, 2]


def test_the_runner_writes_every_output_and_the_tables_say_records_not_studies(tmp_path):
    root = make_root(tmp_path)
    t11.build(root, hazard=_stub_hazard, registered=True)
    names = ["prisma", "table1", "table2", "table3", "table3_summary", "table3_tier2", "table4"]
    for n in names:
        assert (root / "outputs" / f"{n}.csv").exists()
    assert len(pd.read_csv(root / "outputs/table3.csv")) == 35 and len(pd.read_csv(root / "outputs/table3_tier2.csv")) == 91
    assert "n_records" in pd.read_csv(root / "outputs/table1.csv").columns
    assert "n_records" in pd.read_csv(root / "outputs/table2.csv").columns
    assert "n_studies" not in pd.read_csv(root / "outputs/table4.csv").columns


def test_the_runner_gives_tables_1_to_3_the_same_study_level_abstract_only_set_as_the_headline(tmp_path):
    """S2 (k5, abstract only) is the only study of the first tier 3 target, so Tables 1, 2, 3 (both tiers) and the headline must all say so; a runner that
    passed Table 1, 2 or 3 an empty set would write zeros here and every table-level test on the functions would still pass."""
    from p12_fixtures import rec, records_frame
    from pem.linkage import gap_targets
    hazard = pd.read_csv(REAL / "data/pinned/pesticide_hazard.csv", dtype=str, keep_default_na=False)
    census = pd.read_csv(REAL / "data/pinned/census_pairs.csv", dtype=str, keep_default_na=False)
    targets = gap_targets(hazard, census)
    target = targets[targets["tier"].astype(str).eq("3")]["active"].iloc[0]
    target2 = targets[targets["tier"].astype(str).eq("2")]["active"].iloc[0]                  # the same study also names a tier 2 molecule
    assert target != target2
    records = pd.concat([RECORDS, records_frame([rec("S2", "k5", "molecule", target, fulltext="abstract_only", rob="not_assessable"),
                                                 rec("S2", "k5", "molecule", target2, fulltext="abstract_only", rob="not_assessable")])],
                        ignore_index=True)
    root = make_root(tmp_path, **{"data/extraction/records.csv": records})
    headline = t11.build(root, hazard=_stub_hazard, registered=True)
    out = root / "outputs"
    t1 = pd.read_csv(out / "table1.csv", dtype=str, keep_default_na=False)
    assert dict(zip(t1["study_id"], t1["abstract_only"])) == {"S1": "no", "S2": "yes"}
    for name in ("table2", "table3"):
        t = pd.read_csv(out / f"{name}.csv", dtype=str, keep_default_na=False).set_index("active")
        assert t.loc[target, "n_studies_abstract_only_for_molecule"] == "1", name
    t3b = pd.read_csv(out / "table3_tier2.csv", dtype=str, keep_default_na=False).set_index("active")        # the fourth call that takes the set
    assert t3b.loc[target2, "n_studies_abstract_only_for_molecule"] == "1", "table3_tier2"
    assert headline["n_with_study_only_via_abstract_only"] == 1 and headline["abstract_only_share"] == [1, 2]


def test_table3_n_a_survives_the_csv(tmp_path):
    root = make_root(tmp_path)
    t11.build(root, hazard=_stub_hazard, registered=True)
    t = pd.read_csv(root / "outputs/table3.csv", dtype=str, keep_default_na=False)
    assert "n/a" in set(t["n_class_only_studies"])                                  # 24 of the 35 are in class `other`: n/a, never 0
    assert t["n_class_only_studies"].ne("").all()


def test_retrieval_failed_stops_the_run_and_writes_nothing(tmp_path):
    ft = FULLTEXT.assign(fulltext_status=["full", "abstract_only", "full", "abstract_only", "retrieval_failed", "full"])
    root = make_root(tmp_path, **{"data/fulltext/status.csv": ft})
    with pytest.raises(RuntimeError, match="retrieval_failed|not finished"):
        t11.build(root, hazard=_stub_hazard, registered=True)
    assert not (root / "outputs" / "headline.json").exists() and not (root / "outputs" / "prisma.csv").exists()


def test_an_inconsistent_flow_stops_the_run_and_writes_nothing(tmp_path):
    root = make_root(tmp_path, **{"data/extraction/paper_status.csv": PAPER_STATUS[PAPER_STATUS["paper"] != "k6"]})
    with pytest.raises(ValueError, match="no decision"):
        t11.build(root, hazard=_stub_hazard, registered=True)
    assert not list((root / "outputs").glob("table*.csv")) or not (root / "outputs" / "headline.json").exists()
    assert not (root / "outputs" / "headline.json").exists()


def test_a_missing_input_is_named(tmp_path):
    root = make_root(tmp_path)
    (root / "data/screening/ta_routes.csv").unlink()
    with pytest.raises(ValueError, match="ta_routes.csv is missing"):
        t11.build(root, hazard=_stub_hazard, registered=True)


def test_a_gap_list_that_is_not_the_registered_one_stops_the_run(tmp_path, monkeypatch):
    root = make_root(tmp_path)
    monkeypatch.setattr(t11, "EXPECTED_TARGETS", {"3": 34, "2": 91})
    with pytest.raises(ValueError, match="not the registered one"):
        t11.build(root, hazard=_stub_hazard, registered=True)


def test_no_records_is_an_error_not_an_empty_set_of_tables(tmp_path):
    root = make_root(tmp_path, **{"data/extraction/records.csv": RECORDS.iloc[0:0]})
    with pytest.raises(RuntimeError, match="no records"):
        t11.build(root, hazard=_stub_hazard, registered=True)


def test_the_figures_script_writes_three_pngs_and_builds_nothing_on_a_bad_input(tmp_path):
    root = make_root(tmp_path)
    paths = f12.build(root, registered=True)
    assert [p.name for p in paths] == ["fig1_prisma.png", "fig2_evidence_map.png", "fig3_status_and_gap.png"]
    assert all(p.stat().st_size > 10_000 for p in paths)
    # a flow that is consistent but has no main-layer record: Fig. 2 cannot be drawn, so Fig. 1 must not be written either
    from p12_fixtures import rec, records_frame
    only_bm = records_frame([rec("S1", "k4", "molecule", "ddt", group="genotoxicity"),
                             rec("S2", "k5", "molecule", "ddt", group="cholinesterase", fulltext="abstract_only")])
    bad = make_root(tmp_path / "bad", **{"data/extraction/records.csv": only_bm})
    with pytest.raises(ValueError, match="no main-layer"):
        f12.build(bad, registered=True)
    assert not (bad / "outputs" / "figures").exists()


def test_retrieval_failed_stops_the_figures_too_and_nothing_is_drawn(tmp_path):
    ft = FULLTEXT.assign(fulltext_status=["full", "abstract_only", "full", "abstract_only", "retrieval_failed", "full"])
    root = make_root(tmp_path, **{"data/fulltext/status.csv": ft})
    with pytest.raises(RuntimeError, match="not finished"):
        f12.build(root, registered=True)
    assert not (root / "outputs" / "figures").exists()


def test_the_figures_script_stops_on_an_empty_record_table_and_draws_nothing(tmp_path):
    root = make_root(tmp_path, **{"data/extraction/records.csv": RECORDS.iloc[0:0]})
    with pytest.raises(RuntimeError, match="no records"):
        f12.build(root, registered=True)
    assert not (root / "outputs" / "figures").exists()


def test_headline_json_records_the_retraction_checks(tmp_path):
    root = make_root(tmp_path)
    t11.build(root, hazard=_stub_hazard, registered=True)
    written = json.loads((root / "outputs" / "headline.json").read_text())
    assert written["retraction_check_dates"] == ["2026-12-18"] and written["n_retractions_found"] == 1      # k7 is the one retracted record
