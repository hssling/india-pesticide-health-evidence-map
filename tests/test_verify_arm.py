"""Task 30 (DEV-26): the verification pass over the backward arm's rows, corrections reaching the arm and the combined tables, and the direction rule that follows a corrected direction.

`10_verify.py --arm` is the registered verification's own code on the arm's rows (paths with the suffix `_backward`); `19_reconcile_backward` reads `data/verification/corrections_backward.csv`
when it exists; `20_combine` rebuilds the combined records from both rounds' corrected rows; `09_reconcile._apply_corrections` sets `direction_rule` as the consequence of a corrected `direction`.
Synthetic roots only (the arm's synthetic root of tests/test_reconcile_backward.py plus the texts the verifier is sent); every build runs in a `tmp_path` root, so no test writes under the
repository root."""
import dataclasses
import hashlib
import importlib
import inspect
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from pem.check import VERIFY_FIELDS
from test_reconcile_backward import make_arm_root, read
from test_reconcile_runner import assoc_row, frame, paper_row, pmap, write_csv
from test_verify_runner import make_repo, verdict, write_verdicts

vf = importlib.import_module("10_verify")
arm = importlib.import_module("19_reconcile_backward")
comb = importlib.import_module("20_combine")
rec = importlib.import_module("09_reconcile")
eb = importlib.import_module("07_extract_batches")

ROOT = Path(__file__).resolve().parents[1]
DDT = "pmid:1 | ddt | haem_cancer"
ENDO = "pmid:2 | endosulfan | parkinson"
ARM_TEXT = "Methods. Sprayers and controls. Results. Odds ratio 2.1 for leukaemia. " * 4


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def make_arm_verify_root(tmp_path):
    """The arm's synthetic root with what the verifier is sent: the registered pool (for the disjointness check), the arm's abstracts and the one full text."""
    root = make_arm_root(tmp_path)
    write_csv(root / "data" / "search" / "records.csv", [{"key": "pmid:100", "pmid": "100", "doi": "", "title": "registered"}], ["key", "pmid", "doi", "title"])
    (root / "data_raw" / "fulltext" / "backward").mkdir(parents=True, exist_ok=True)
    (root / "data_raw" / "fulltext" / "backward" / "pmid_1.txt").write_text(ARM_TEXT, encoding="utf-8")
    statuses = read(root, "data/fulltext/status_backward.csv")
    statuses.loc[statuses["key"] == "pmid:1", "path"] = "data_raw/fulltext/backward/pmid_1.txt"
    statuses.to_csv(root / "data" / "fulltext" / "status_backward.csv", index=False)
    (root / "data_raw" / "backward").mkdir(parents=True, exist_ok=True)
    with open(root / "data_raw" / "backward" / "abstracts.jsonl", "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps({"key": f"pmid:{i}", "abstract": f"Abstract of pmid:{i}. Farmers had more disease."}) + "\n" for i in range(1, 7))
    return root


def settle(path, decisions):
    """Fill `decision`/`reason` of the corrections file for {(record_id, field): value}."""
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    for (rid, field), value in decisions.items():
        i = table.index[(table["record_id"] == rid) & (table["field"] == field)][0]
        table.loc[i, ["decision", "reason"]] = [value, "Table 2"]
    table.to_csv(path, index=False)


def correction(rid, field, primary, decision, verifier=""):
    return {"record_id": rid, "field": field, "primary": primary, "verifier": verifier or decision, "decision": decision, "reason": "Table 2"}


# ---- 1. the registered mode is what it was ---------------------------------------------------------------------------

def test_the_registered_mode_writes_the_files_and_bytes_it_wrote_before_arm_mode_existed(tmp_path):
    paths = vf._paths(tmp_path)
    assert {k: v.relative_to(tmp_path).as_posix() for k, v in paths.items()} == {
        "rows": "data/verification/rows.csv", "corrections": "data/verification/corrections.csv", "to_adjudicate": "data/verification/to_adjudicate.csv",
        "batches": "data_raw/verification/batches", "returned": "data_raw/verification/returned"}
    assert vf._paths(tmp_path, False) == paths
    root = make_repo(tmp_path / "reg")
    vf.write_batches(root)
    # the digests of the output of the code at 368f80c (the commit before Task 30) on this fixture: the registered rows, and the two prompts
    assert sha(root / "data/verification/rows.csv") == "a1eac8d3366c598af15c10636e5441cb46524e0fbcd764a02be8468294a45f25"
    assert sha(root / "data_raw/verification/batches/pmid_1.txt") == "b3cb6b1a398333e94b2309f6d0ab4628d603edee45e1a0e8570b91f9d57c0fc8"
    assert sha(root / "data_raw/verification/batches/pmid_2.txt") == "752726f85bf5e44472378e050f6c3b55ca66a42a217cc405fa9635226c933e69"
    assert not list(root.rglob("*_backward*"))                                               # the arm's files are never touched by the registered mode


def test_the_registered_reconcile_with_no_corrections_file_is_byte_for_byte_what_it_was(tmp_path):
    root = make_repo(tmp_path)
    assert not (root / "data" / "verification").exists()
    rec.build(root)
    # the digests of the tables of the code at 368f80c on this fixture (Task 30 step 3b changed `_apply_corrections`, which is not reached with no corrections)
    expected = {"records.csv": "a32b7e90170193a6df957ea02da82304bc43d924a5071b50b4c1be1df39bc9ee", "paper_status.csv": "23f856d07b13d6bd45ef8c624f447fea5a53ddab921b879190323a3073817076",
                "exclusions.csv": "cb6546fcbb8b8a929868e5d240a69436f136d5e00be76fc5f538e71beb69ebc8", "unresolved.csv": "e2579ad42d925b52612d6e6e02b4b9792cf2c59c8ce110a0991859fea857ae94",
                "reconcile_counts.csv": "82b92224217cddc095590ddc20d9f70c4b7f25e117b8380096a34324bca729d7"}
    assert {n: sha(root / "data" / "extraction" / n) for n in expected} == expected


# ---- 2. arm mode -----------------------------------------------------------------------------------------------------

def test_the_arm_paths_are_the_registered_names_with_the_suffix_backward(tmp_path):
    paths = vf._paths(tmp_path, True)
    assert {k: v.relative_to(tmp_path).as_posix() for k, v in paths.items()} == {
        "rows": "data/verification/rows_backward.csv", "corrections": "data/verification/corrections_backward.csv",
        "to_adjudicate": "data/verification/to_adjudicate_backward.csv", "batches": "data_raw/verification/batches_backward",
        "returned": "data_raw/verification/returned_backward"}
    assert paths["corrections"] == arm.round_paths(tmp_path, True)["corrections"]             # the file 19 reads is the file 10 --arm collect writes


def test_the_verifier_is_sent_every_included_association_row_of_the_arm_and_nothing_else(tmp_path):
    root = make_arm_verify_root(tmp_path)
    rows = vf.write_batches(root, arm=True)
    assert set(rows["record_id"]) == {DDT, ENDO} and list(rows.columns) == vf.ROWS_COLUMNS      # pmid:5 (zero rows), the holds and the exclusions send nothing
    on_disk = pd.read_csv(root / "data" / "verification" / "rows_backward.csv", dtype=str, keep_default_na=False)
    assert list(on_disk["record_id"]) == list(rows["record_id"])
    assert sorted(p.name for p in (root / "data_raw" / "verification" / "batches_backward").glob("*.txt")) == ["pmid_1.txt", "pmid_2.txt"]
    assert not (root / "data" / "verification" / "rows.csv").exists() and not (root / "data_raw" / "verification" / "batches").exists()
    protocol = (ROOT / "docs" / "prompts" / "verify.md").read_text(encoding="utf-8").strip()
    full = (root / "data_raw" / "verification" / "batches_backward" / "pmid_1.txt").read_text(encoding="utf-8")
    abstract = (root / "data_raw" / "verification" / "batches_backward" / "pmid_2.txt").read_text(encoding="utf-8")
    assert full.startswith(protocol) and DDT in full and "Odds ratio 2.1" in full and ENDO not in full
    assert "fulltext: abstract_only" in abstract and "Abstract of pmid:2" in abstract and "Odds ratio" not in abstract


def test_the_arm_prompt_is_the_registered_prompt_function_on_the_arms_paper(tmp_path):
    root = make_arm_verify_root(tmp_path)
    rows = vf.write_batches(root, arm=True)
    papers, _ = eb.load_papers(root, True)
    paper = next(p for p in papers if p["key"] == "pmid:1")
    sent = (root / "data_raw" / "verification" / "batches_backward" / "pmid_1.txt").read_text(encoding="utf-8")
    assert sent == vf.verify_prompt(paper, rows[rows["paper"] == "pmid:1"])                      # the same function, not a copy of it


def test_the_arms_rows_are_the_rows_before_any_correction(tmp_path):
    root = make_arm_verify_root(tmp_path)
    before = vf.write_batches(root, arm=True)
    write_csv(root / "data" / "verification" / "corrections_backward.csv", [correction(DDT, "estimate", "2.1", "2.4")], rec.CORRECTION_COLUMNS)
    after = vf.write_batches(root, arm=True)                                                    # a settled correction is on disk, and the verifier is still sent the primary reading
    assert after.equals(before) and after.set_index("record_id").at[DDT, "estimate"] == "2.1"


def test_the_arm_rows_come_from_the_reading_code_and_not_from_the_committed_tables():
    source = (ROOT / "src" / "10_verify.py").read_text(encoding="utf-8")
    body = source[source.index("def arm_assoc"):source.index("def write_batches")]
    assert "round_tables(root, arm, corrections=False)" in body and "read_csv" not in body and "records_backward" not in body.replace("records_backward_", "")


def test_an_empty_round_is_skipped_and_a_top_up_with_included_rows_is_refused(tmp_path, monkeypatch):
    root = make_arm_verify_root(tmp_path)
    assert len(vf.arm_assoc(root)) == 2                                                          # the top-up has no included paper: skipped, no error
    real = arm.round_tables

    def topup_with_rows(root_, arm_, *args, **kwargs):
        out = real(root_, arm_, *args, **kwargs)
        if arm_ == "topup":                                                                      # give the top-up the arm's rows
            out = (dataclasses.replace(out[0], assoc_rows=real(root_, True, corrections=False)[0].assoc_rows),) + tuple(out[1:])
        return out
    monkeypatch.setattr(arm, "round_tables", topup_with_rows)
    with pytest.raises(RuntimeError, match="backward_topup round has 2 included association rows"):
        vf.arm_assoc(root)


def test_the_arm_batches_are_not_rewritten_once_verdicts_exist_and_collect_writes_the_arm_files_only(tmp_path):
    root = make_arm_verify_root(tmp_path)
    vf.write_batches(root, arm=True)
    write_verdicts(root / "data_raw" / "verification" / "returned_backward",
                   [verdict(DDT, "wrong", "estimate", "2.1", "2.4", paper="pmid:1"), verdict(ENDO, "unverifiable", paper="pmid:2", where="not in the abstract")])
    with pytest.raises(RuntimeError, match="orphan"):
        vf.write_batches(root, arm=True)
    summary = vf.collect(root, arm=True)
    assert summary["rows"] == 2 and summary["unverifiable_records"] == 1
    corrections = pd.read_csv(root / "data" / "verification" / "corrections_backward.csv", dtype=str, keep_default_na=False)
    assert list(corrections.columns) == rec.CORRECTION_COLUMNS and len(corrections) == 1 + len(VERIFY_FIELDS) and set(corrections["decision"]) == {""}
    assert (root / "data" / "verification" / "to_adjudicate_backward.csv").exists()
    assert not (root / "data" / "verification" / "corrections.csv").exists() and not (root / "data" / "verification" / "to_adjudicate.csv").exists()
    settle(root / "data" / "verification" / "corrections_backward.csv", {(DDT, "estimate"): "2.4"})
    with pytest.raises(ValueError, match="decisions"):
        vf.collect(root, arm=True)                                                               # decisions are never overwritten, in arm mode too


def test_collect_in_arm_mode_needs_the_arms_rows_and_the_arms_verdicts(tmp_path):
    root = make_arm_verify_root(tmp_path)
    with pytest.raises(ValueError, match="rows_backward.csv"):
        vf.collect(root, arm=True)
    vf.write_batches(root, arm=True)
    write_verdicts(root / "data_raw" / "verification" / "returned", [verdict(DDT, "ok", paper="pmid:1"), verdict(ENDO, "ok", paper="pmid:2")])    # the registered folder is not read
    with pytest.raises(ValueError, match="no CSV"):
        vf.collect(root, arm=True)


def test_the_main_function_takes_arm_before_collect_and_refuses_anything_else(monkeypatch):
    seen = []
    monkeypatch.setattr(vf, "write_batches", lambda root, arm=False: seen.append(("write", arm)) or pd.DataFrame({"paper": ["a"]}))
    monkeypatch.setattr(vf, "collect", lambda root, arm=False: seen.append(("collect", arm)) or {"rows": 0, "verdicts": {}, "disagreements": 0, "dismissed_wrong_rows": 0})
    for argv in ([], ["--arm"], ["collect"], ["--arm", "collect"]):
        vf.main(argv)
    assert seen == [("write", False), ("write", True), ("collect", False), ("collect", True)]
    for bad in (["collect", "--arm"], ["--arms"], ["--arm", "write"], ["--arm", "collect", "x"]):
        with pytest.raises(SystemExit):
            vf.main(bad)


# ---- 3. corrections reach the arm ------------------------------------------------------------------------------------

def arm_outputs(root):
    names = ("paper_status_backward.csv", "records_backward.csv", "exclusions_backward.csv", "unresolved_backward.csv", "reconcile_counts_backward.csv")
    return {n: (root / "data" / "extraction" / n).read_bytes() for n in names} | {"prisma": (root / "outputs" / "prisma_backward.csv").read_bytes()}


def test_with_no_corrections_file_the_arms_outputs_are_what_they_were_and_an_empty_file_changes_nothing(tmp_path):
    a, b = make_arm_root(tmp_path / "a"), make_arm_root(tmp_path / "b")
    arm.build(a)
    write_csv(b / "data" / "verification" / "corrections_backward.csv", [], rec.CORRECTION_COLUMNS)
    arm.build(b)
    assert arm_outputs(a) == arm_outputs(b)
    assert not (a / "data" / "verification").exists()                                            # nothing is written there by 19


def test_a_settled_correction_changes_the_arms_record_and_nothing_else(tmp_path):
    a, b = make_arm_root(tmp_path / "a"), make_arm_root(tmp_path / "b")
    arm.build(a)
    write_csv(b / "data" / "verification" / "corrections_backward.csv",
              [correction(DDT, "estimate", "2.1", "2.4"), correction(DDT, "direction", "positive", "null")], rec.CORRECTION_COLUMNS)
    arm.build(b)
    before, after = read(a, "data/extraction/records_backward.csv").set_index("record_id"), read(b, "data/extraction/records_backward.csv").set_index("record_id")
    assert list(before.index) == list(after.index)
    assert (before.at[DDT, "estimate"], before.at[DDT, "direction"]) == ("2.1", "positive") and (after.at[DDT, "estimate"], after.at[DDT, "direction"]) == ("2.4", "null")
    assert before.drop(index=DDT).equals(after.drop(index=DDT))
    assert before.loc[DDT].drop(["estimate", "direction"]).equals(after.loc[DDT].drop(["estimate", "direction"]))      # null keeps the interval rule: nothing else of the row moves
    for name in ("paper_status_backward.csv", "exclusions_backward.csv", "unresolved_backward.csv", "reconcile_counts_backward.csv"):
        assert (a / "data" / "extraction" / name).read_bytes() == (b / "data" / "extraction" / name).read_bytes(), name


def test_an_undecided_or_stale_arm_correction_stops_the_build_as_in_the_registered_round(tmp_path):
    root = make_arm_root(tmp_path)
    path = root / "data" / "verification" / "corrections_backward.csv"
    write_csv(path, [{**correction(DDT, "estimate", "2.1", "2.4"), "decision": "", "reason": ""}], rec.CORRECTION_COLUMNS)
    with pytest.raises(ValueError, match="no decision"):
        arm.build(root)
    write_csv(path, [correction(DDT, "estimate", "9.9", "2.4")], rec.CORRECTION_COLUMNS)
    with pytest.raises(ValueError, match="stale"):
        arm.build(root)
    write_csv(path, [correction("pmid:1 | ddt | dementia_cognitive", "estimate", "2.1", "2.4")], rec.CORRECTION_COLUMNS)
    with pytest.raises(ValueError, match="no such included row"):
        arm.build(root)
    assert not (root / "data" / "extraction" / "records_backward.csv").exists()                 # nothing was written


def test_the_listing_of_the_arms_included_papers_does_not_wait_for_the_corrections(tmp_path):
    """The listing (08 --union, 19b) never depends on a correction, as 08's registered listing does not (`with_corrections=False`)."""
    root = make_arm_root(tmp_path)
    write_csv(root / "data" / "verification" / "corrections_backward.csv", [{**correction(DDT, "estimate", "2.1", "2.4"), "decision": "", "reason": ""}], rec.CORRECTION_COLUMNS)
    assert set(arm.included_papers(root)["paper"]) == {"pmid:1", "pmid:2", "pmid:5"}
    with pytest.raises(ValueError, match="no decision"):
        arm.round_tables(root, True)


def test_the_top_ups_corrections_are_its_own_file(tmp_path):
    assert arm.round_paths(tmp_path, "topup")["corrections"].name == "corrections_backward_topup.csv"
    assert arm.round_paths(tmp_path, True)["corrections"].name == "corrections_backward.csv"


# ---- 4. corrections reach the combined tables ------------------------------------------------------------------------

def test_the_combined_records_carry_the_corrected_estimate_and_direction_of_the_arm(tmp_path):
    root = make_arm_root(tmp_path)
    write_csv(root / "data" / "verification" / "corrections_backward.csv",
              [correction(DDT, "estimate", "2.1", "2.4"), correction(DDT, "direction", "positive", "null")], rec.CORRECTION_COLUMNS)
    with arm.arm_vocabulary():
        tables = arm.round_tables(root, True)[0]                                                 # the call 20_combine.round_inputs makes
    papers = tables.included_papers.assign(source="backward")
    umap = pd.DataFrame({"label": papers["population"], "population_id": [f"G{i}" for i in range(len(papers))], "reason": ""})
    records, _ = comb.combined_records(tables.assoc_rows, comb.link_union(papers, umap))
    got = records.set_index("record_id")
    assert (got.at[DDT, "estimate"], got.at[DDT, "direction"]) == ("2.4", "null")


def test_20_combine_reads_both_rounds_with_their_corrections_and_never_the_pre_correction_rows(monkeypatch, tmp_path):
    source = (ROOT / "src" / "20_combine.py").read_text(encoding="utf-8")
    assert "with_corrections=False" not in source and "corrections=False" not in source
    assert "load_inputs(root, need_map=False)" in source and "round_tables(root, arm)[0]" in source
    # it reads no round's records table: the combined records are rebuilt from the rows; the committed files it reads are status, exclusions and the map
    assert sorted(set(re.findall(r'read_committed\(root, "([a-z_.]+)"\)', source))) == [
        "exclusions.csv", "exclusions_backward.csv", "paper_status.csv", "paper_status_backward.csv", "population_map_union.csv"]
    assert inspect.signature(rec.load_inputs).parameters["with_corrections"].default is True
    assert inspect.signature(arm.round_tables).parameters["corrections"].default is True

    class Stop(Exception):
        pass
    seen = {}

    def spy(root_, *args, **kwargs):
        seen["registered_with_corrections"] = kwargs.get("with_corrections", True)
        raise Stop
    monkeypatch.setattr(rec, "load_inputs", spy)
    with pytest.raises(Stop):
        comb.round_inputs(tmp_path)
    assert seen == {"registered_with_corrections": True}


# ---- 5. the direction rule follows a corrected direction (step 3b) ----------------------------------------------------

def build_with(rows, corrections):
    """(assoc_rows, problems) of `build_tables` over one paper's rows with the given corrections."""
    labels = ("Pop P001",)
    table = pd.DataFrame(corrections, columns=rec.CORRECTION_COLUMNS) if corrections else None
    try:
        return rec.build_tables(frame(rows), pmap(*labels), corrections=table).assoc_rows.set_index("row_id"), ""
    except ValueError as err:
        return None, str(err)


KEY = "P001 | ddt | haem_cancer"
NO_INTERVAL = dict(estimate="", ci_low="", ci_high="", direction="not_reported", direction_rule="not_applicable", effect_measure="none")


def test_a_direction_corrected_to_mixed_or_not_reported_is_not_applicable():
    for new in ("mixed", "not_reported"):
        out, problem = build_with([paper_row("P001"), assoc_row("P001")], [correction(KEY, "direction", "positive", new)])
        assert problem == "" and out.at[KEY, "direction"] == new and out.at[KEY, "direction_rule"] == "not_applicable"


def test_a_direction_corrected_off_not_reported_takes_interval_with_both_interval_ends_and_authors_without():
    out, problem = build_with([paper_row("P001"), assoc_row("P001", **NO_INTERVAL)], [correction(KEY, "direction", "not_reported", "positive")])
    assert problem == "" and out.at[KEY, "direction"] == "positive" and out.at[KEY, "direction_rule"] == "authors"
    with_interval = [paper_row("P001"), assoc_row("P001", **{**NO_INTERVAL, "ci_low": "1.1", "ci_high": "3.4", "estimate": "2.1"})]
    out, problem = build_with(with_interval, [correction(KEY, "direction", "not_reported", "positive")])
    assert problem == "" and out.at[KEY, "direction_rule"] == "interval"


def test_the_interval_is_the_row_after_every_correction_of_it():
    rows = [paper_row("P001"), assoc_row("P001", **NO_INTERVAL)]
    out, problem = build_with(rows, [correction(KEY, "direction", "not_reported", "inverse"), correction(KEY, "ci_low", "", "0.4"), correction(KEY, "ci_high", "", "0.9")])
    assert problem == "" and out.at[KEY, "direction"] == "inverse" and out.at[KEY, "direction_rule"] == "interval"      # the interval corrected in the same file decides
    out, problem = build_with(rows, [correction(KEY, "ci_low", "", "0.4"), correction(KEY, "direction", "not_reported", "inverse")])
    assert "ci_low and ci_high must both be given" in problem                                                          # a half interval is still refused by the rule's own check


def test_a_direction_corrected_between_two_directions_keeps_its_rule():
    for rule, extra in (("interval", {}), ("authors", {"ci_low": "", "ci_high": ""})):
        out, problem = build_with([paper_row("P001"), assoc_row("P001", direction="inverse", direction_rule=rule, **extra)], [correction(KEY, "direction", "inverse", "positive")])
        assert problem == "" and out.at[KEY, "direction"] == "positive" and out.at[KEY, "direction_rule"] == rule


def test_a_none_decision_and_a_correction_of_another_field_leave_the_rule_alone():
    rows = [paper_row("P001"), assoc_row("P001")]
    out, problem = build_with(rows, [correction(KEY, "estimate", "2.1", "none")])
    assert problem == "" and out.at[KEY, "estimate"] == "" and out.at[KEY, "direction"] == "positive" and out.at[KEY, "direction_rule"] == "interval"
    out, problem = build_with([paper_row("P001"), assoc_row("P001", **NO_INTERVAL)], [correction(KEY, "effect_measure", "none", "OR"), correction(KEY, "estimate", "", "2.1")])
    assert problem == "" and out.at[KEY, "direction"] == "not_reported" and out.at[KEY, "direction_rule"] == "not_applicable"
    out, problem = build_with(rows, [correction(KEY, "direction", "positive", "none")])
    assert out is None and "`none` is not a value of direction" in problem                                             # a direction cannot be corrected to `none`: refused, nothing moved


def test_a_direction_decision_that_is_the_value_already_there_is_no_change():
    out, problem = build_with([paper_row("P001"), assoc_row("P001")], [correction(KEY, "direction", "positive", "positive")])
    assert problem == "" and out.at[KEY, "direction_rule"] == "interval"


def test_with_no_corrections_the_rule_is_never_reached():
    rows = [paper_row("P001"), assoc_row("P001")]
    assert rec.build_tables(frame(rows), pmap("Pop P001")).assoc_rows.equals(rec.build_tables(frame(rows), pmap("Pop P001"), corrections=pd.DataFrame(columns=rec.CORRECTION_COLUMNS)).assoc_rows)
