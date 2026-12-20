"""Phase 2, Task 27 (DEV-23): the backward arm's top-up screen is brought into the pipeline as a table of its own.

The 21 later candidates were screened by the same two passes into the same folders (ids T001-T021; the first screen's are R0001-R1652). Their kept
records are NOT appended to records_backward.csv (the 178 records the Task 21 readers were given): they sit in data/search/records_backward_topup_kept.csv
and move through retraction check, retrieval and packs by the `--topup` option of 14b-14e, 06 and 07, which write files of their own.

WHICH OF THESE RUN ON A CLEAN CHECKOUT. Every test builds its world in tmp_path, or reads tracked files only, except
`test_the_provenance_copy_reproduces_the_committed_topup_screen`, which reads the git-ignored provenance copy and SKIPS without data_raw/."""
import hashlib
import importlib
import json
import urllib.error
from pathlib import Path

import pandas as pd
import pytest

from pem import arms
from pem.armgate import read_arm_status
from pem.fulltext import _file_name
from test_backward_provenance import NEEDS_DATA_RAW

arm = importlib.import_module("14_backward_arm")
eb = importlib.import_module("07_extract_batches")
fulltext = importlib.import_module("06_fulltext")
retr = importlib.import_module("14c_backward_retractions")
abstracts = importlib.import_module("14d_backward_abstracts")
fulltext_log = importlib.import_module("14e_backward_fulltext_log")
extract_arm = importlib.import_module("test_extract_arm")
retr_tests = importlib.import_module("test_backward_retractions")
ROOT = Path(__file__).resolve().parents[1]
COLUMNS = ["key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources"]
EXPECTED = {"screened": 4, "decisions_agree": 2, "kept_pass1": 2, "kept_pass2": 2, "kept_both": 1, "kept_either": 3}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _csv(path, rows, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=columns).to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


def _row(key, pmid="", doi="", title="", year="2001", source="backward"):
    return {**dict.fromkeys(COLUMNS, ""), "key": key, "pmid": pmid, "doi": doi, "title": title or key, "year": year, "sources": source}


def _world(tmp_path):
    """A repo root and a scratch root: pool (pmid:1, doi 10.1/b), the arm (pmid:11, screened as R0001), and the top-up's four candidates T001-T004:
    pass 1 keeps T001 and T002, pass 2 keeps T002 and T003, so 3 are kept, 1 by both, and the passes agree on T002 and T004."""
    root, scratch = tmp_path / "repo", tmp_path / "scratch"
    _csv(root / "data/search/records.csv", [_row("pmid:1", "1", "10.1/a"), _row("doi:10.1/b", "", "10.1/b")], COLUMNS)
    _csv(root / "data/search/records_backward.csv", [_row("pmid:11", "11", "10.9/arm")], COLUMNS)
    candidates = [_row("pmid:21", "21", "10.2/x"), _row("pmid:22", "22"), _row("title:three:2003", "", "", "Three", "2003"),
                  _row("doi:10.2/z", "", "10.2/z")]
    _csv(root / "data/search/records_backward_topup.csv", candidates, COLUMNS)
    index = [["R0001", "pmid:11", "B01.txt", "1"], ["R0001", "pmid:11", "B01.txt", "2"]]
    for number in ("1", "2"):
        index += [[f"T00{n}", c["key"], "T01.txt", number] for n, c in enumerate(candidates, 1)]
    _csv(scratch / "data/screening/batch_index.csv", index, ["batch_id", "key", "batch_file", "pass"])
    decide = lambda keep: [[f"T00{n}", "include" if n in keep else "exclude", ""] for n in range(1, 5)]  # noqa: E731
    for number, rows in ((1, [["R0001", "include", ""]]), (2, [["R0001", "exclude", "review"]])):
        _csv(scratch / f"data_raw/screening/decisions/pass{number}/B01.csv", rows, ["id", "decision", "reason"])
    _csv(scratch / "data_raw/screening/decisions/pass1/T01.csv", decide({1, 2}), ["id", "decision", "reason"])
    _csv(scratch / "data_raw/screening/decisions/pass2/T01.csv", decide({2, 3})[::-1], ["id", "decision", "reason"])  # a shuffled order
    return root, scratch


def test_the_topup_stages_are_computed_from_the_decision_files_and_the_kept_records_written(tmp_path):
    root, scratch = _world(tmp_path)
    pool, armfile = sha(root / "data/search/records.csv"), sha(root / "data/search/records_backward.csv")
    table, computed = arm.build_topup(scratch, root, expected=EXPECTED)
    assert computed == {**EXPECTED, "kept_either": 3} and list(table["key"]) == ["pmid:21", "pmid:22", "title:three:2003"]
    assert set(table["sources"]) == {arm.TOPUP_SOURCE} == {"backward_topup"} and list(table.columns) == COLUMNS
    written = pd.read_csv(root / arm.TOPUP_KEPT, dtype=str, keep_default_na=False)
    assert written.equals(table)
    log = pd.read_csv(root / "outputs/backward_topup_log.csv", dtype=str, keep_default_na=False)
    assert list(log.columns) == ["stage", "count"]
    assert {s: int(n) for s, n in zip(log["stage"], log["count"])} == {**EXPECTED, "kept_without_any_metadata": 0, "kept_no_identifier_with_title": 1}
    assert (sha(root / "data/search/records.csv"), sha(root / "data/search/records_backward.csv")) == (pool, armfile)   # neither is written
    assert not (root / "outputs/backward_log.csv").exists()                                                            # the arm's log is not touched


def test_the_first_screens_functions_ignore_the_topup_ids_and_the_topups_ignore_the_first(tmp_path):
    root, scratch = _world(tmp_path)
    assert arm.backward_kept(scratch) == ["R0001"] and arm.pass_split(scratch) == {"both": 0, "pass1_only": 1, "pass2_only": 0}
    keys, one, two = arm._decisions(scratch, arm.TOPUP_PREFIX)
    assert sorted(keys) == ["T001", "T002", "T003", "T004"] and sorted(one) == sorted(two) == sorted(keys)


def test_an_id_of_neither_screen_is_an_unexplained_change_and_is_refused(tmp_path):
    root, scratch = _world(tmp_path)
    path = scratch / "data/screening/batch_index.csv"
    index = pd.read_csv(path, dtype=str, keep_default_na=False)
    pd.concat([index, pd.DataFrame([["X0001", "pmid:99", "B09.txt", "1"], ["X0001", "pmid:99", "B09.txt", "2"]], columns=index.columns)]).to_csv(path, index=False)
    with pytest.raises(ValueError, match="no known screen.*X0001"):
        arm.backward_kept(scratch)
    with pytest.raises(ValueError, match="no known screen.*X0001"):
        arm.build_topup(scratch, root, expected=EXPECTED)
    assert not (root / arm.TOPUP_KEPT).exists()


def test_a_topup_record_missing_from_a_pass_or_decided_twice_is_refused(tmp_path):
    root, scratch = _world(tmp_path)
    path = scratch / "data_raw/screening/decisions/pass1/T01.csv"
    rows = pd.read_csv(path, dtype=str, keep_default_na=False)
    rows.iloc[:3].to_csv(path, index=False)
    with pytest.raises(ValueError, match="missing"):
        arm.build_topup(scratch, root, expected=EXPECTED)
    pd.concat([rows, rows.iloc[:1]]).to_csv(path, index=False)
    with pytest.raises(ValueError, match="twice"):
        arm.build_topup(scratch, root, expected=EXPECTED)
    assert not (root / arm.TOPUP_KEPT).exists() and not (root / "outputs/backward_topup_log.csv").exists()


def test_a_wrong_figure_stops_the_topup_and_names_both_numbers_and_nothing_is_written(tmp_path):
    root, scratch = _world(tmp_path)
    with pytest.raises(RuntimeError, match=r"kept_either.*\b3\b.*\b5\b|kept_either.*\b5\b.*\b3\b"):
        arm.build_topup(scratch, root, expected={**EXPECTED, "kept_either": 5})
    assert not (root / arm.TOPUP_KEPT).exists() and not (root / "outputs/backward_topup_log.csv").exists()


def test_the_screened_ids_must_map_onto_exactly_the_21_candidates(tmp_path):
    root, scratch = _world(tmp_path)
    path = scratch / "data/screening/batch_index.csv"
    index = pd.read_csv(path, dtype=str, keep_default_na=False)
    index.loc[index["key"] == "pmid:22", "key"] = "pmid:2222"
    index.to_csv(path, index=False)
    with pytest.raises(RuntimeError, match="do not map onto exactly"):
        arm.build_topup(scratch, root, expected=EXPECTED)
    assert not (root / arm.TOPUP_KEPT).exists()


def test_the_log_must_agree_with_the_number_screened(tmp_path):
    root, scratch = _world(tmp_path)
    _csv(root / "outputs/backward_topup_log.csv", [["to_screen", "22"]], ["stage", "count"])
    with pytest.raises(RuntimeError, match="to_screen 22 but 4 were screened"):
        arm.build_topup(scratch, root, expected=EXPECTED)
    assert not (root / arm.TOPUP_KEPT).exists()


def _share(root, scratch, field, value, key="pmid:21"):
    """Make the candidate `key` share `field` with `value` (the batch index follows a changed key)."""
    path = root / "data/search/records_backward_topup.csv"
    candidates = pd.read_csv(path, dtype=str, keep_default_na=False)
    row = candidates.index[candidates["key"] == key][0]
    candidates.loc[row, field] = value
    candidates.to_csv(path, index=False)
    if field == "key":
        index_path = scratch / "data/screening/batch_index.csv"
        index = pd.read_csv(index_path, dtype=str, keep_default_na=False)
        index.loc[index["key"] == key, "key"] = value
        index.to_csv(index_path, index=False)


@pytest.mark.parametrize("field,value", [("key", "doi:10.1/b"), ("pmid", "1"), ("doi", "10.1/A")])
def test_a_kept_topup_record_in_the_registered_pool_stops_the_build_and_writes_nothing(tmp_path, field, value):
    root, scratch = _world(tmp_path)
    _share(root, scratch, field, value)
    with pytest.raises(RuntimeError, match=rf"share a {field} with the registered pool"):
        arm.build_topup(scratch, root, expected=EXPECTED)
    assert not (root / arm.TOPUP_KEPT).exists() and not (root / "outputs/backward_topup_log.csv").exists()


@pytest.mark.parametrize("field,value", [("key", "pmid:11"), ("pmid", "11"), ("doi", "10.9/ARM")])
def test_a_kept_topup_record_that_is_already_in_the_178_record_arm_stops_the_build_and_writes_nothing(tmp_path, field, value):
    root, scratch = _world(tmp_path)
    _share(root, scratch, field, value)
    with pytest.raises(RuntimeError, match=rf"share a {field} with the 178-record arm"):
        arm.build_topup(scratch, root, expected=EXPECTED)
    assert not (root / arm.TOPUP_KEPT).exists() and not (root / "outputs/backward_topup_log.csv").exists()


def test_a_screened_but_not_kept_topup_record_may_share_with_the_arm_without_stopping_the_build(tmp_path):
    """Only the KEPT records enter the arm's neighbourhood: the 21 candidates are tested against the arm by 14g `topup`, the kept ones here."""
    root, scratch = _world(tmp_path)
    _share(root, scratch, "pmid", "11", key="doi:10.2/z")          # T004 is kept by neither pass
    table, _ = arm.build_topup(scratch, root, expected=EXPECTED)
    assert "doi:10.2/z" not in set(table["key"])


def test_rebuilding_keeps_fetched_metadata_and_refuses_a_changed_record_set(tmp_path):
    root, scratch = _world(tmp_path)
    arm.build_topup(scratch, root, expected=EXPECTED)
    path = root / arm.TOPUP_KEPT
    filled = pd.read_csv(path, dtype=str, keep_default_na=False)
    filled.loc[0, "journal"] = "J Filled"
    filled.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    arm.build_topup(scratch, root, expected=EXPECTED)
    assert pd.read_csv(path, dtype=str, keep_default_na=False).loc[0, "journal"] == "J Filled"
    filled.loc[0, "title"] = "A different title"
    filled.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    with pytest.raises(RuntimeError, match="differs"):
        arm.build_topup(scratch, root, expected=EXPECTED)


def test_the_script_takes_the_topup_flag_and_nothing_else_after_the_scratch_root(tmp_path):
    with pytest.raises(SystemExit):
        arm.main(["scratch", "--other"])


# ---- the names of the two rounds' files -------------------------------------------------------------------------------------------------------
def test_the_two_rounds_share_no_file_name():
    assert arms.names(True) is arms.names("arm") is arms.ARM and arms.names("topup") is arms.TOPUP
    shared = {k for k, v in vars(arms.ARM).items() if v == vars(arms.TOPUP).get(k) and k != "name"}
    assert shared == set(), shared
    with pytest.raises(ValueError):
        arms.names(False)


# ---- retraction check, abstracts, retrieval, packs: each writes only the top-up's files ---------------------------------------------------------
def _topup_files(root, rows):
    """The top-up's kept table (rows: key, pmid, doi, title) in a root that also holds the arm's."""
    _csv(root / arms.TOPUP.records, [_row(k, p, d, t, source="backward_topup") for k, p, d, t in rows], COLUMNS)


def test_the_topup_retraction_check_writes_its_own_file_and_log_and_leaves_the_arms(tmp_path):
    root = retr_tests._world(tmp_path)
    arm_before = (sha(root / "data/search/records_backward.csv"),)
    _topup_files(root, [("pmid:2", "2", "", "Two"), ("pmid:1", "1", "", "One"), ("title:x:2001", "", "", "x")])
    block = retr.run(retr_tests.get_factory(), "2026-12-20", root, arm="topup")
    out = pd.read_csv(root / arms.TOPUP.retractions, dtype=str, keep_default_na=False).set_index("key")
    assert list(block["key"]) == ["pmid:2", "pmid:1", "title:x:2001"]
    assert out.loc["pmid:2", "verdict"] == "retracted" and out.loc["pmid:1", "verdict"] == "not_retracted"
    assert (out.loc["title:x:2001", "verdict"], out.loc["title:x:2001", "source"]) == ("unreachable", "no_identifier")
    log = pd.read_csv(root / "outputs/backward_topup_log.csv", dtype=str, keep_default_na=False)
    assert dict(zip(log["stage"], log["count"])) == {"retraction_retracted": "1", "retraction_not_retracted": "1", "retraction_unreachable": "1",
                                                     "retraction_unreachable_no_identifier": "1", "retraction_unreachable_service_failed": "0"}
    assert not (root / "outputs/retractions_backward.csv").exists() and not (root / "outputs/backward_log.csv").exists()
    assert (sha(root / "data/search/records_backward.csv"),) == arm_before


def test_the_topup_abstracts_are_read_from_the_t_batch_and_written_to_their_own_file(tmp_path):
    scratch, root = tmp_path / "scratch", tmp_path / "repo"
    index = [["R0001", "pmid:1", "B01.txt", "1"], ["T001", "pmid:5", "T01.txt", "1"], ["T002", "title:six:2002", "T01.txt", "1"]]
    _csv(scratch / "data/screening/batch_index.csv", index, ["batch_id", "key", "batch_file", "pass"])
    (scratch / "data_raw/screening/batches/pass1").mkdir(parents=True)
    (scratch / "data_raw/screening/batches/pass1/B01.txt").write_text("### R0001\nT: One\nA: Arm abstract.\n", encoding="utf-8")
    (scratch / "data_raw/screening/batches/pass1/T01.txt").write_text("### T001\nT: Five\nA: Top-up abstract.\n### T002\nT: Six\nA: (no abstract)\n", encoding="utf-8")
    _csv(root / "data/search/records_backward.csv", [_row("pmid:1", "1")], COLUMNS)
    _topup_files(root, [("pmid:5", "5", "", "Five"), ("title:six:2002", "", "", "Six")])
    abstracts.build(scratch, root, arm="topup")
    rows = [json.loads(x) for x in (root / arms.TOPUP.abstracts).read_text(encoding="utf-8").splitlines()]
    assert rows == [{"key": "pmid:5", "abstract": "Top-up abstract."}, {"key": "title:six:2002", "abstract": ""}]
    assert not (root / arms.ARM.abstracts).exists()


def _fulltext_world(tmp_path):
    """The arm's committed state (a status file, a text, an abstracts file) beside a top-up of three records."""
    root = extract_arm.arm_repo(tmp_path)
    _topup_files(root, [("pmid:201", "201", "", "Top-up full"), ("pmid:202", "202", "", "Top-up abstract"), ("pmid:203", "203", "", "Top-up nothing")])
    with open(root / arms.TOPUP.abstracts, "w", encoding="utf-8") as handle:
        for key, text in (("pmid:201", ""), ("pmid:202", "Top-up abstract 202 reports a cohort."), ("pmid:203", "")):
            handle.write(json.dumps({"key": key, "abstract": text}) + "\n")
    return root


def _not_found(url):
    raise urllib.error.HTTPError(url, 404, "not found", None, None)


def test_the_topup_retrieval_writes_only_its_own_status_and_never_touches_an_arm_record(tmp_path):
    root = _fulltext_world(tmp_path)
    before = {p: sha(p) for p in (root / "data/fulltext").glob("status*.csv")} | {root / "data/fulltext/status_backward.csv": sha(root / "data/fulltext/status_backward.csv")}
    text_files = sorted(p.name for p in (root / "data_raw/fulltext/backward/text").glob("*"))
    calls = []

    def get(url):
        calls.append(url)
        _not_found(url)

    counts = fulltext.run(get, lambda u: b"", root, arm="topup")
    status = pd.read_csv(root / arms.TOPUP.status, dtype=str, keep_default_na=False).set_index("key")
    assert dict(status["fulltext_status"]) == {"pmid:201": "not_obtained_text", "pmid:202": "abstract_only", "pmid:203": "not_obtained_text"}
    assert counts["abstract_only"] == 1 and counts["not_obtained_text"] == 2 and counts["retrieval_failed"] == 0
    assert all(sha(p) == h for p, h in before.items())                                                     # the arm's status and the registered one: bytes unchanged
    assert sorted(p.name for p in (root / "data_raw/fulltext/backward/text").glob("*")) == text_files      # no text written into the arm's folder
    assert calls and not any("101" in u.split("/")[-1] for u in calls)                                     # no arm record was asked about
    assert not (root / "data/fulltext/title_resolution_backward.csv").exists()


def test_the_topup_retrieval_needs_its_own_abstracts_file(tmp_path):
    root = _fulltext_world(tmp_path)
    (root / arms.TOPUP.abstracts).unlink()
    with pytest.raises(RuntimeError, match="14d_backward_abstracts.py <scratch root> --topup"):
        fulltext.load_kept(root, arm="topup")


def test_the_topup_log_counts_come_from_its_status_file(tmp_path):
    root = _fulltext_world(tmp_path)
    fulltext.run(lambda u: _not_found(u), lambda u: b"", root, arm="topup")
    rows = fulltext_log.counts(root, "topup")
    assert rows["fulltext_records"][0] == 3 and rows["fulltext_status_abstract_only"][0] == 1 and rows["fulltext_status_not_obtained_text"][0] == 2
    status = pd.read_csv(root / arms.TOPUP.status, dtype=str, keep_default_na=False).iloc[:2]
    status.to_csv(root / arms.TOPUP.status, index=False)
    with pytest.raises(RuntimeError, match="2 rows, not the arm's 3"):
        fulltext_log.counts(root, "topup")
    assert fulltext_log.counts(root)["fulltext_records"][0] == 5        # the arm's own is still the arm's 5 records


def test_the_arm_status_reader_takes_the_topups_file_when_asked(tmp_path):
    root = _fulltext_world(tmp_path)
    fulltext.run(lambda u: _not_found(u), lambda u: b"", root, arm="topup")
    assert sorted(read_arm_status(root, carry_forward=True, status_file=arms.TOPUP.status)["key"]) == ["pmid:201", "pmid:202", "pmid:203"]
    assert "pmid:201" not in set(read_arm_status(root, carry_forward=True)["key"])


# ---- the packs -------------------------------------------------------------------------------------------------------------------------------
def _arm_state(root):
    """{path: sha256} of everything the Task 21 readers were given or returned, and of the arm's records, status and log."""
    files = [p for sub in ("data_raw/extraction/batches_backward", "data_raw/extraction/returned_backward") for p in (root / sub).rglob("*") if p.is_file()]
    files += [root / n for n in ("data/extraction/manifest_backward.csv", "data/extraction/not_obtained_backward.csv", "data/fulltext/status_backward.csv",
                                 "data/search/records_backward.csv", "data_raw/backward/abstracts.jsonl")]
    return {p.relative_to(root).as_posix(): sha(p) for p in files if p.exists()}


def _packs_world(tmp_path):
    root = _fulltext_world(tmp_path)
    fulltext.run(lambda u: _not_found(u), lambda u: b"", root, arm="topup")
    # a top-up record that has a text on disk: the abstract-only record 202 becomes full by a hand-supplied text
    return root


def test_the_topup_packs_are_appended_beside_the_arms_which_are_not_rewritten_by_a_byte(tmp_path):
    root = _packs_world(tmp_path)
    eb.write_batches(root, arm=True)
    returned = root / "data_raw/extraction/returned_backward/pass1"
    returned.mkdir(parents=True)
    (returned / "reader.csv").write_text("paper\n", encoding="utf-8")       # the arm has been read: its writer now refuses
    before = _arm_state(root)
    assert len([k for k in before if k.startswith("data_raw/extraction/batches_backward/")]) == 2 * len(extract_arm.SENT)
    with pytest.raises(RuntimeError, match="reader rows already exist"):
        eb.write_batches(root, arm=True)
    manifest = eb.write_batches(root, arm="topup")
    assert _arm_state(root) == before
    assert list(manifest["key"]) == ["pmid:202"] and list(manifest["fulltext_status"]) == ["abstract_only"]
    for number in (1, 2):
        assert [p.name for p in (root / f"data_raw/extraction/batches_backward_topup/pass{number}").glob("*.txt")] == ["pmid_202.txt"]
    listed = pd.read_csv(root / "data/extraction/not_obtained_backward_topup.csv", dtype=str, keep_default_na=False)
    assert dict(zip(listed["key"], listed["reason"])) == {"pmid:201": "not_obtained_text", "pmid:203": "not_obtained_text"}
    for number in (1, 2):                                  # the topup's folder is the only one that was written to
        assert not set(p.name for p in (root / f"data_raw/extraction/batches_backward_topup/pass{number}").glob("*.txt")) & \
            set(p.name for p in (root / f"data_raw/extraction/batches_backward/pass{number}").glob("*.txt"))


def test_a_topup_pack_has_the_arms_instruction_prefix_byte_for_byte(tmp_path):
    root = _packs_world(tmp_path)
    eb.write_batches(root, arm=True)
    eb.write_batches(root, arm="topup")
    head = lambda path: path.read_bytes().split(b"The paper to read follows")[0]  # noqa: E731
    arm_pack = next((root / "data_raw/extraction/batches_backward/pass1").glob("*.txt"))
    top_pack = root / "data_raw/extraction/batches_backward_topup/pass1/pmid_202.txt"
    assert head(arm_pack) == head(top_pack) and len(head(top_pack)) > 1000
    assert top_pack.read_text(encoding="utf-8") == eb.prompt_for({"key": "pmid:202", "fulltext_status": "abstract_only", "title": "Top-up abstract",
                                                                    "abstract": "Top-up abstract 202 reports a cohort."})
    assert (root / "data_raw/extraction/batches_backward_topup/pass1/pmid_202.txt").read_bytes() == \
        (root / "data_raw/extraction/batches_backward_topup/pass2/pmid_202.txt").read_bytes()


def test_a_topup_record_that_is_in_the_arm_is_refused_before_anything_is_written(tmp_path):
    root = _packs_world(tmp_path)
    armed = pd.read_csv(root / "data/search/records_backward.csv", dtype=str, keep_default_na=False)
    armed.loc[0, "doi"] = "10.1/x"
    armed.to_csv(root / "data/search/records_backward.csv", index=False)
    for field, value in (("key", "pmid:101"), ("pmid", "101"), ("doi", "10.1/X")):
        table = pd.read_csv(root / arms.TOPUP.records, dtype=str, keep_default_na=False)
        table.loc[1, field] = value
        table.to_csv(root / arms.TOPUP.records, index=False)
        with pytest.raises(RuntimeError, match=rf"share a {field} with the 178-record arm"):
            eb.write_batches(root, arm="topup")
        assert not (root / "data/extraction/manifest_backward_topup.csv").exists()
        table.loc[1, field] = {"key": "pmid:202", "pmid": "202", "doi": ""}[field]
        table.to_csv(root / arms.TOPUP.records, index=False)


def test_collecting_the_topup_refuses_a_pack_that_has_gone_stale_and_names_the_topups_status_file(tmp_path):
    root = _packs_world(tmp_path)
    eb.write_batches(root, arm="topup")
    status = pd.read_csv(root / arms.TOPUP.status, dtype=str, keep_default_na=False)
    status.loc[status["key"] == "pmid:201", ["fulltext_status", "source"]] = ["abstract_only", "not_obtained"]    # a record never read, now readable
    status.to_csv(root / arms.TOPUP.status, index=False)
    with pytest.raises(ValueError, match="pmid:201.*not_obtained_text.*abstract_only"):
        eb.collect_passes(root, arm="topup")


def test_the_topup_option_is_on_the_command_lines_of_06_and_07():
    for module, argv in ((eb, ["--topup", "--arm"]), (eb, ["collect", "--arm", "--topup"])):
        with pytest.raises(SystemExit):
            module.main(argv)
    with pytest.raises(SystemExit):
        fulltext.main(["--arm", "--topup"])


# ---- the committed top-up: tracked files only (clean checkout) -----------------------------------------------------------------------------------
def _tracked(name):
    return pd.read_csv(ROOT / name, dtype=str, keep_default_na=False)


def test_the_committed_topup_kept_table_is_disjoint_from_the_pool_and_the_arm_and_is_the_screens_kept_five():
    kept, candidates = _tracked(arm.TOPUP_KEPT), _tracked("data/search/records_backward_topup.csv")
    pool, armed = _tracked("data/search/records.csv"), _tracked("data/search/records_backward.csv")
    assert list(kept.columns) == COLUMNS and set(kept["sources"]) == {"backward_topup"} and len(kept) == arm.TOPUP_EXPECTED["kept_either"] == 5
    assert set(kept["key"]) <= set(candidates["key"]) and not kept["key"].duplicated().any()
    for name, other in (("registered pool", pool), ("178-record arm", armed)):
        for field, norm in (("key", str), ("pmid", str), ("doi", lambda v: str(v).lower())):
            shared = ({norm(v) for v in kept[field]} & {norm(v) for v in other[field]}) - {""}
            assert not shared, f"{sorted(shared)} in the {name}"
    assert len(armed) == 178 and len(pool) == 3160, "the arm and the registered pool are not changed by the top-up"


def test_the_committed_topup_log_holds_the_screening_stages_the_dev23_figures_and_every_later_stage_is_the_files_own_count():
    log = _tracked("outputs/backward_topup_log.csv")
    counted = {s: int(n) for s, n in zip(log["stage"], log["count"])}
    assert list(log.columns) == ["stage", "count"] and not log["stage"].duplicated().any()
    assert {k: counted[k] for k in arm.TOPUP_EXPECTED} == arm.TOPUP_EXPECTED == {
        "screened": 21, "decisions_agree": 19, "kept_pass1": 3, "kept_pass2": 5, "kept_both": 3, "kept_either": 5}
    assert counted["to_screen"] == counted["screened"] and counted["kept_either"] == len(_tracked(arm.TOPUP_KEPT))
    retractions, status = _tracked("outputs/retractions_backward_topup.csv"), _tracked("data/fulltext/status_backward_topup.csv")
    assert sorted(retractions["key"]) == sorted(status["key"]) == sorted(_tracked(arm.TOPUP_KEPT)["key"])
    for verdict in ("retracted", "not_retracted", "unreachable"):
        assert counted[f"retraction_{verdict}"] == int((retractions["verdict"] == verdict).sum())
    for name, n in status["fulltext_status"].value_counts().items():
        assert counted[f"fulltext_status_{name}"] == n
    assert counted["fulltext_records"] == len(status) and not (status["fulltext_status"] == "retrieval_failed").any()


def test_the_committed_topup_packs_manifest_and_not_obtained_list_partition_the_kept_records():
    manifest, missing = _tracked("data/extraction/manifest_backward_topup.csv"), _tracked("data/extraction/not_obtained_backward_topup.csv")
    status, kept = _tracked("data/fulltext/status_backward_topup.csv"), _tracked(arm.TOPUP_KEPT)
    assert not set(manifest["key"]) & set(missing["key"]) and set(manifest["key"]) | set(missing["key"]) == set(kept["key"])
    sent = dict(zip(status["key"], status["fulltext_status"]))
    assert {k: sent[k] for k in manifest["key"]} == dict(zip(manifest["key"], manifest["fulltext_status"]))
    assert set(manifest["fulltext_status"]) <= {"full", "abstract_only"} and {sent[k] for k in missing["key"]} == {"not_obtained_text"}
    arm_manifest, arm_missing = _tracked("data/extraction/manifest_backward.csv"), _tracked("data/extraction/not_obtained_backward.csv")
    assert len(arm_manifest) == 91 and len(arm_missing) == 87, "the arm's packs and list are as the Task 21 readers had them"
    assert not set(manifest["key"]) & set(arm_manifest["key"])


@NEEDS_DATA_RAW
def test_the_provenance_copy_reproduces_the_committed_topup_screen():
    """SKIPS on a clean checkout (the screening pool is git-ignored third-party text). Rebuilds the screen from data_raw/backward/screening_pool into a
    copy of the tracked tables and requires the committed kept table and stages."""
    import shutil
    import tempfile
    pool = ROOT / "data_raw" / "backward" / "screening_pool"
    if not (pool / "data_raw" / "screening" / "batches" / "pass1" / "T01.txt").exists():
        pytest.skip("the top-up screen is not in the provenance copy")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in ("data/search/records.csv", "data/search/records_backward.csv", "data/search/records_backward_topup.csv", "outputs/backward_topup_log.csv"):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, root / name)
        (root / arm.TOPUP_KEPT).unlink(missing_ok=True)
        table, computed = arm.build_topup(pool, root)
        assert computed == arm.TOPUP_EXPECTED
        committed = _tracked(arm.TOPUP_KEPT)
        assert list(table["key"]) == list(committed["key"]) and table[arm.IDENTITY].equals(committed[arm.IDENTITY])
        assert (pool / "data_raw" / "screening" / "decisions" / "pass1" / "T01.csv").exists()
        # the first screen is still reproduced from the same folders, with the T rows in the index
        assert len(arm.backward_kept(pool)) == 178
