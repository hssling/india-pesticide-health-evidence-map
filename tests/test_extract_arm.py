"""Phase 2, Task 18: the backward-citation arm's extraction packs for the two reader passes, and its strict collection.

The tiny world is the registered round's (`test_extract_batches.good_repo`: pmid:1..4) plus an arm of five records of its own. Tests
that need the real `data_raw/` or the real `data/extraction/` are marked as such and SKIP on a clean checkout; the ones that do not
say so are the protection CI has."""
import importlib
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from pem.fulltext import _file_name

eb = importlib.import_module("07_extract_batches")
arm_build = importlib.import_module("14_backward_arm")
base = importlib.import_module("test_extract_batches")  # the registered round's tiny world and reader-row helpers
ROOT = Path(__file__).resolve().parents[1]

RECORD_COLUMNS = ["key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources"]
ARM_TEXT = "Arm methods. Plasma cholinesterase fell in sprayers. Results. Odds ratio 3.3 for Parkinson disease. " * 4
# key -> (title, abstract, status, source, full text or None)
ARM = {"pmid:101": ("Arm full", "Arm abstract 101.", "full", "epmc_oa", ARM_TEXT),
       "pmid:102": ("Arm abstract only", "Arm abstract 102 reports fewer cases.", "abstract_only", "not_obtained", None),
       "pmid:103": ("Arm nothing", "", "not_obtained_text", "not_obtained", None),
       "pmid:104": ("Arm owed abstract", "Arm abstract 104, Europe PMC owed.", "abstract_only", "epmc_unavailable", None),
       "pmid:105": ("Arm owed nothing", "", "not_obtained_text", "epmc_unavailable", None)}
SENT = {"pmid:101": "full", "pmid:102": "abstract_only", "pmid:104": "abstract_only"}


def arm_repo(tmp_path, arm=None, extra_status=None):
    """The registered tiny world, built and written, plus the arm's three input tables, its abstracts and its one text."""
    root = base.good_repo(tmp_path)
    arm = dict(ARM if arm is None else arm)
    for sub in ("data/search", "data/fulltext", "data_raw/backward", "data_raw/fulltext/backward/text"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{**dict.fromkeys(RECORD_COLUMNS, ""), "key": k, "pmid": k.split(":")[1], "title": v[0], "year": "2015",
                   "sources": "backward"} for k, v in arm.items()]).to_csv(root / "data/search/records_backward.csv", index=False)
    with open(root / "data_raw/backward/abstracts.jsonl", "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps({"key": k, "abstract": v[1]}) + "\n" for k, v in arm.items())
    rows = []
    for key, (_, _, status, source, text) in arm.items():
        path = ""
        if text is not None:
            path = f"data_raw/fulltext/backward/text/{_file_name(key)}.txt"
            (root / path).write_text(text, encoding="utf-8")
        rows.append({"key": key, "fulltext_status": status, "source": source, "path": path})
    pd.DataFrame(rows + (extra_status or []), columns=["key", "fulltext_status", "source", "path"]
                 ).to_csv(root / "data/fulltext/status_backward.csv", index=False)
    return root


def set_status(root, which, **fields):
    path = root / "data/fulltext/status_backward.csv"
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    for name, value in fields.items():
        table.loc[table["key"] == which, name] = value
    table.to_csv(path, index=False)


def pack_keys(folder):
    """The `### key` line of every pack in a folder (the protocol text above it never starts a line with `### `)."""
    keys = []
    for file in sorted(Path(folder).glob("*.txt")):
        found = re.findall(r"(?m)^### (.+)$", file.read_text(encoding="utf-8"))
        assert len(found) == 1, (file.name, found)
        keys.append(found[0])
    return keys


def section(pack, key):
    return base.section(pack, key)


def packs(root, number, arm=True):
    return root / "data_raw" / "extraction" / ("batches_backward" if arm else "batches") / f"pass{number}"


# ---- the brief's tests ----------------------------------------------------------------------------------------------

def test_the_arm_writes_one_pack_per_extractable_record_for_each_pass(tmp_path):
    root = arm_repo(tmp_path)
    manifest = eb.write_batches(root, arm=True)
    expected = sorted(f"{_file_name(k)}.txt" for k in SENT)
    for number in (1, 2):
        assert sorted(p.name for p in packs(root, number).glob("*.txt")) == expected
    assert dict(zip(manifest["key"], manifest["fulltext_status"])) == SENT
    assert dict(zip(manifest["key"], manifest["file"])) == {k: f"{_file_name(k)}.txt" for k in SENT}


def test_the_two_passes_get_byte_identical_packs(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root, arm=True)
    names = sorted(p.name for p in packs(root, 1).glob("*.txt"))
    assert len(names) == len(SENT)
    for name in names:
        assert (packs(root, 1) / name).read_bytes() == (packs(root, 2) / name).read_bytes()


def test_a_full_record_carries_its_text_and_an_abstract_only_record_carries_its_abstract(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root, arm=True)
    full = section((packs(root, 1) / f"{_file_name('pmid:101')}.txt").read_text(encoding="utf-8"), "pmid:101")
    assert full.splitlines()[1] == "fulltext: full" and "Odds ratio 3.3 for Parkinson disease" in full
    assert "Arm abstract 101." not in full                                        # a full paper is shown its text, not its abstract
    only = section((packs(root, 1) / f"{_file_name('pmid:102')}.txt").read_text(encoding="utf-8"), "pmid:102")
    assert only.splitlines()[1] == "fulltext: abstract_only"
    assert "TITLE: Arm abstract only" in only and "ABSTRACT: Arm abstract 102 reports fewer cases." in only
    assert "Odds ratio 3.3" not in only


def test_an_arm_pack_has_the_registered_rounds_shape_so_a_reader_cannot_tell_the_arms_apart(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root)
    eb.write_batches(root, arm=True)
    registered = (packs(root, 1, arm=False) / "pmid_2.txt").read_text(encoding="utf-8")
    arm = (packs(root, 1) / f"{_file_name('pmid:102')}.txt").read_text(encoding="utf-8")
    head = lambda pack: pack.split("### ")[0]  # noqa: E731
    assert head(registered) == head(arm) and "extract" in head(arm).lower()
    assert arm == eb.prompt_for({"key": "pmid:102", "fulltext_status": "abstract_only", "abstract": ARM["pmid:102"][1],
                                 "title": ARM["pmid:102"][0]})


def test_a_not_obtained_text_record_is_never_sent_and_is_listed_with_its_reason(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root, arm=True)
    listed = pd.read_csv(root / "data/extraction/not_obtained_backward.csv", dtype=str, keep_default_na=False)
    assert listed["key"].tolist() == ["pmid:103", "pmid:105"]
    assert dict(zip(listed["key"], listed["reason"])) == {"pmid:103": "not_obtained_text", "pmid:105": eb.OWED_REASON}
    for number in (1, 2):
        assert not {"pmid:103", "pmid:105"} & set(pack_keys(packs(root, number)))
    assert "pmid:103" not in pd.read_csv(root / "data/extraction/manifest_backward.csv")["key"].tolist()


def test_a_stale_status_is_refused_not_repaired(tmp_path):
    stale = arm_repo(tmp_path / "a", arm={**ARM, "pmid:103": ("Arm nothing", "An abstract appeared.", "not_obtained_text",
                                                               "not_obtained", None)})
    with pytest.raises(RuntimeError, match="pmid:103.*not_obtained_text but an abstract"):
        eb.load_papers(stale, arm=True)
    assert not (stale / "data_raw" / "extraction").exists()                      # nothing written, nothing repaired
    empty = arm_repo(tmp_path / "b", arm={**ARM, "pmid:102": ("Arm abstract only", "", "abstract_only", "not_obtained", None)})
    with pytest.raises(RuntimeError, match="pmid:102.*abstract_only but no abstract"):
        eb.write_batches(empty, arm=True)
    assert not (empty / "data_raw" / "extraction").exists() and not (empty / "data" / "extraction" / "manifest_backward.csv").exists()


def _overlapping(tmp_path, how):
    """An arm world in which one arm record is also in the registered round, by key, PMID, DOI or manifest only."""
    root = arm_repo(tmp_path)
    eb.write_batches(root)                                                         # the registered round is already written
    path = root / "data/search/records_backward.csv"
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    row = table["key"] == "pmid:101"
    if how == "key":
        table.loc[row, "key"] = "pmid:1"
        set_status(root, "pmid:101", key="pmid:1")
    elif how == "pmid":
        table.loc[row, "pmid"] = "1"
    elif how == "doi":
        pool = pd.read_csv(root / "data/search/records.csv", dtype=str, keep_default_na=False)
        pool.loc[pool["key"] == "pmid:1", "doi"] = "10.1/Shared"
        pool.to_csv(root / "data/search/records.csv", index=False)
        table.loc[row, "doi"] = "https://doi.org/10.1/shared"
    else:                                                                          # in the registered manifest only, not in records.csv
        manifest = pd.read_csv(root / "data/extraction/manifest.csv", dtype=str, keep_default_na=False)
        pd.concat([manifest, pd.DataFrame([{"key": "pmid:101", "file": "pmid_101.txt", "fulltext_status": "full"}])]
                  ).to_csv(root / "data/extraction/manifest.csv", index=False)
    table.to_csv(path, index=False)
    return root


def _tree(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(Path(folder).rglob("*")) if p.is_file()}


def test_no_registered_record_appears_in_an_arm_pack_and_no_arm_record_in_a_registered_pack(tmp_path):
    # (1) the two rounds, built side by side from disjoint records: the pack headers are disjoint and neither round is short
    root = arm_repo(tmp_path / "ok")
    registered = eb.write_batches(root)
    before = _tree(root / "data_raw" / "extraction" / "batches")
    manifest = eb.write_batches(root, arm=True)
    assert _tree(root / "data_raw" / "extraction" / "batches") == before            # the arm never touches a registered pack
    reg_keys = {n: set(pack_keys(packs(root, n, arm=False))) for n in (1, 2)}
    arm_keys = {n: set(pack_keys(packs(root, n))) for n in (1, 2)}
    assert reg_keys[1] == reg_keys[2] == set(registered["key"]) and len(reg_keys[1]) == 3      # not vacuous: both rounds hold packs
    assert arm_keys[1] == arm_keys[2] == set(manifest["key"]) == set(SENT)
    assert not (reg_keys[1] | reg_keys[2]) & (arm_keys[1] | arm_keys[2])
    # (2) an arm record that is also a registered record is refused, by key, PMID, DOI or manifest, and nothing is written
    for how in ("key", "pmid", "doi", "manifest"):
        clash = _overlapping(tmp_path / how, how)
        registered_before = _tree(clash / "data_raw" / "extraction")
        with pytest.raises(RuntimeError, match="registered"):
            eb.write_batches(clash, arm=True)
        assert not (clash / "data" / "extraction" / "manifest_backward.csv").exists(), how
        assert _tree(clash / "data_raw" / "extraction") == registered_before, how    # no arm pack, no registered pack touched
        with pytest.raises(RuntimeError, match="registered"):
            eb.load_papers(clash, arm=True)


def test_the_real_arm_is_disjoint_from_the_real_registered_pool_on_a_clean_checkout():
    """Needs only the TRACKED tables (data/search/records*.csv), so unlike the pack tests below it does not skip in CI."""
    read = lambda name: pd.read_csv(ROOT / "data" / "search" / name, dtype=str, keep_default_na=False)  # noqa: E731
    arm, pool = read("records_backward.csv"), read("records.csv")
    assert len(arm) == 178 and len(pool) == 3160
    arm_build.assert_disjoint(arm, pool)


# ---- the arm's own refusals and the owed top-up ---------------------------------------------------------------------

def test_an_owed_abstract_only_record_is_extracted_now_and_the_owed_flag_is_carried(tmp_path):
    root = arm_repo(tmp_path)
    manifest = eb.write_batches(root, arm=True)
    assert "pmid:104" in pack_keys(packs(root, 1))                                    # extractable now, as abstract_only
    assert list(manifest.columns) == ["key", "file", "fulltext_status", "owed_top_up"]
    assert dict(zip(manifest["key"], manifest["owed_top_up"])) == {"pmid:101": "no", "pmid:102": "no", "pmid:104": "yes"}
    listed = pd.read_csv(root / "data/extraction/not_obtained_backward.csv", dtype=str, keep_default_na=False)
    assert dict(zip(listed["key"], listed["owed_top_up"])) == {"pmid:103": "no", "pmid:105": "yes"}   # owed is not a settled absence


def test_an_owed_not_obtained_record_has_its_own_reason_so_grouping_by_reason_cannot_count_it_as_a_settled_absence(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root, arm=True)
    listed = pd.read_csv(root / "data/extraction/not_obtained_backward.csv", dtype=str, keep_default_na=False)
    assert eb.OWED_REASON != "not_obtained_text" and eb.OWED_REASON.startswith("not_obtained_text")
    settled = listed[listed["reason"] == "not_obtained_text"]                         # what a consumer counts as settled
    assert settled["key"].tolist() == ["pmid:103"] and (settled["owed_top_up"] == "no").all()
    assert listed[listed["reason"] == eb.OWED_REASON]["key"].tolist() == ["pmid:105"]
    assert listed["reason"].value_counts().to_dict() == {"not_obtained_text": 1, eb.OWED_REASON: 1}


def test_the_committed_not_obtained_table_splits_the_owed_records_from_the_settled_ones_on_a_clean_checkout():
    """Reads only TRACKED files (not_obtained_backward.csv, status_backward.csv), so it runs in CI. DEV-18 (Task 20): the two records that were
    owed a Europe PMC top-up (source `epmc_unavailable`) were never retrievable, an outage label that was false, and are settled absences labelled
    `licence_restricted`; the table and these counts changed together, and a record that is owed again changes them again."""
    listed = pd.read_csv(ROOT / "data/extraction/not_obtained_backward.csv", dtype=str, keep_default_na=False)
    status = pd.read_csv(ROOT / "data/fulltext/status_backward.csv", dtype=str, keep_default_na=False).set_index("key")
    assert len(listed) == 87 and listed["key"].is_unique
    owed_now = {k for k in listed["key"] if status.at[k, "source"].endswith("_unavailable")}
    assert owed_now == set(listed.loc[listed["reason"] == eb.OWED_REASON, "key"]) == set(listed.loc[listed["owed_top_up"] == "yes", "key"])
    assert listed["reason"].value_counts().to_dict() == {"not_obtained_text": 87}
    assert set(listed["reason"]) <= {"not_obtained_text", eb.OWED_REASON}


def test_the_registered_rounds_tables_keep_their_columns_unchanged(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root)
    assert list(pd.read_csv(root / "data/extraction/manifest.csv").columns) == ["key", "file", "fulltext_status"]
    assert list(pd.read_csv(root / "data/extraction/not_obtained.csv").columns) == ["key", "reason"]


def test_a_retrieval_failed_arm_record_is_a_pipeline_fault_and_nothing_is_written(tmp_path):
    root = arm_repo(tmp_path)
    set_status(root, "pmid:102", fulltext_status="retrieval_failed")
    with pytest.raises(RuntimeError, match="PIPELINE FAULT.*pmid:102"):
        eb.write_batches(root, arm=True)
    assert not (root / "data_raw" / "extraction" / "batches_backward").exists()


def test_an_arm_record_with_no_status_row_or_an_unknown_status_or_a_missing_text_is_refused(tmp_path):
    lone = arm_repo(tmp_path / "a")
    status = pd.read_csv(lone / "data/fulltext/status_backward.csv", dtype=str, keep_default_na=False)
    status[status["key"] != "pmid:102"].to_csv(lone / "data/fulltext/status_backward.csv", index=False)
    with pytest.raises(RuntimeError, match="no row in status_backward.csv.*pmid:102"):
        eb.load_papers(lone, arm=True)
    odd = arm_repo(tmp_path / "b")
    set_status(odd, "pmid:102", fulltext_status="maybe")
    with pytest.raises(RuntimeError, match="pmid:102.*maybe"):
        eb.load_papers(odd, arm=True)
    gone = arm_repo(tmp_path / "c")
    (gone / "data_raw/fulltext/backward/text" / f"{_file_name('pmid:101')}.txt").unlink()
    with pytest.raises(RuntimeError, match="pmid:101.*missing or empty"):
        eb.load_papers(gone, arm=True)


def test_the_arms_abstract_file_is_required_never_assumed_empty(tmp_path):
    root = arm_repo(tmp_path)
    (root / "data_raw/backward/abstracts.jsonl").unlink()
    with pytest.raises(RuntimeError, match="abstracts.jsonl.*missing"):
        eb.load_papers(root, arm=True)


def test_write_batches_for_the_arm_refuses_when_its_returned_rows_exist_but_not_for_the_registered_ones(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root, arm=True)
    base.write_returned(root / "data_raw/extraction/returned/pass1", [base.paper_row("pmid:1")])            # the registered round's
    eb.write_batches(root, arm=True)                                                                          # not the arm's business
    base.write_returned(root / "data_raw/extraction/returned_backward/pass1", [base.paper_row("pmid:101")])
    with pytest.raises(RuntimeError, match="already exist"):
        eb.write_batches(root, arm=True)


# ---- collect --arm --------------------------------------------------------------------------------------------------

def arm_returned(root, number, rows, name="all.csv"):
    return base.write_returned(root / "data_raw/extraction/returned_backward" / f"pass{number}", rows, name=name)


def good_arm_rows(**overrides):
    return [base.paper_row(k, s, **overrides.get(k, {})) for k, s in SENT.items()]


def read_out(root, name):
    return pd.read_csv(root / "data/extraction" / name, dtype=str, keep_default_na=False)


def test_collect_arm_reads_its_own_folders_and_writes_only_backward_named_files(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root, arm=True)
    arm_returned(root, 1, good_arm_rows())
    arm_returned(root, 2, good_arm_rows())
    summary = eb.collect_passes(root, arm=True)
    assert summary["papers"] == 3 and summary["agreed"] == 3
    written = sorted(p.name for p in (root / "data/extraction").glob("*.csv"))
    assert written == sorted(["manifest_backward.csv", "not_obtained_backward.csv"]
                             + [f"{n}_backward.csv" for n in eb.COLLECTED])
    assert read_out(root, "agreed_backward.csv")["paper"].tolist() == list(SENT)


def test_collect_arm_does_not_read_the_registered_rounds_returned_rows(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root, arm=True)
    base.write_returned(root / "data_raw/extraction/returned/pass1", [base.paper_row(k, s) for k, s in SENT.items()])
    base.write_returned(root / "data_raw/extraction/returned/pass2", [base.paper_row(k, s) for k, s in SENT.items()])
    with pytest.raises(ValueError, match="pass 1.*returned_backward"):
        eb.collect_passes(root, arm=True)
    assert not (root / "data/extraction/agreed_backward.csv").exists()


def test_collect_arm_needs_the_arms_manifest_not_the_registered_one(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root)                                                         # the registered manifest exists, the arm's does not
    with pytest.raises(ValueError, match="manifest_backward"):
        eb.collect_passes(root, arm=True)


def test_collect_arm_refuses_a_paper_that_was_not_sent_including_one_not_obtained(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root, arm=True)
    arm_returned(root, 1, good_arm_rows() + [base.paper_row("pmid:103")])
    arm_returned(root, 2, good_arm_rows())
    with pytest.raises(ValueError, match="pass 1.*unexpected.*pmid:103"):
        eb.collect_passes(root, arm=True)
    arm_returned(root, 1, good_arm_rows() + [base.paper_row("pmid:1")], name="all.csv")      # a registered paper
    with pytest.raises(ValueError, match="pass 1.*unexpected.*pmid:1\\b"):
        eb.collect_passes(root, arm=True)


def test_collect_arm_refuses_a_cut_off_row_a_missing_paper_and_a_wrong_header(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root, arm=True)
    arm_returned(root, 2, good_arm_rows())
    arm_returned(root, 1, good_arm_rows()[:2])
    with pytest.raises(ValueError, match="pass 1.*missing.*pmid:104"):
        eb.collect_passes(root, arm=True)
    short = [c for c in base.EXTRACT_COLUMNS if c != "direction_rule"]
    base.write_returned(root / "data_raw/extraction/returned_backward/pass1", [{c: "" for c in short}], header=short)
    with pytest.raises(ValueError, match="direction_rule"):
        eb.collect_passes(root, arm=True)


def test_collect_arm_checks_fulltext_status_against_the_arms_manifest_not_the_status_table(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root, arm=True)
    set_status(root, "pmid:101", fulltext_status="abstract_only")                  # a WORSE status after the packs were sent is not drift
    arm_returned(root, 1, good_arm_rows())
    arm_returned(root, 2, good_arm_rows())
    assert eb.collect_passes(root, arm=True)["agreed"] == 3                          # what was GIVEN (full) is what counts
    arm_returned(root, 2, [base.paper_row("pmid:102", "full") if r["paper"] == "pmid:102" else r for r in good_arm_rows()])
    with pytest.raises(ValueError, match="pass 2.*pmid:102.*abstract_only"):
        eb.collect_passes(root, arm=True)


# ---- stale packs: a status that has improved since the packs were written ------------------------------------------------

def _written_and_returned(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root, arm=True)
    arm_returned(root, 1, good_arm_rows())
    arm_returned(root, 2, good_arm_rows())
    return root


def test_collect_arm_refuses_a_sent_abstract_only_record_that_has_since_become_full_and_says_what_to_do(tmp_path):
    root = _written_and_returned(tmp_path)
    set_status(root, "pmid:104", fulltext_status="full", source="epmc_oa")             # the top-up found the full text
    with pytest.raises(ValueError) as err:
        eb.collect_passes(root, arm=True)
    message = str(err.value)
    assert "pmid:104" in message and "'abstract_only'" in message and "'full'" in message
    assert "pmid:102" not in message and "pmid:101" not in message                      # only the drifted record is named
    assert "FRESH PACK" in message and "RE-READ" in message and "Nothing was collected" in message
    for step in ("WHAT TO DO", "leave the returned rows where they are", "never edit or delete", "audit record", "adjudicate that re-read on its own",
                 "at READ time, never in place", "NOT YET WIRED FOR THE ARM", "no command writes that pack", "hard-code the registered folders"):
        assert step in message, step                                                      # the way forward, and where it stops
    for name, (_, value) in eb.REREAD_POINTERS.items():                                   # every declared pointer reached the message
        assert value in message, name
    assert message.index("WHAT TO DO") < message.index("NOT YET WIRED")                  # the actionable sequence first, the caveat after
    assert len(message) < 1000
    assert not (root / "data/extraction/agreed_backward.csv").exists()


def test_collect_arm_refuses_a_never_sent_record_that_has_since_become_extractable(tmp_path):
    root = _written_and_returned(tmp_path)
    set_status(root, "pmid:105", fulltext_status="abstract_only", source="epmc_oa")       # an owed not-obtained record, topped up
    with pytest.raises(ValueError, match=r"pmid:105.*'not_obtained_text'.*'abstract_only'.*FRESH PACK.*RE-READ"):
        eb.collect_passes(root, arm=True)
    assert not (root / "data/extraction/agreed_backward.csv").exists()
    set_status(root, "pmid:105", fulltext_status="full")
    with pytest.raises(ValueError, match=r"pmid:105.*'full'"):
        eb.collect_passes(root, arm=True)


def test_collect_arm_does_not_call_a_settled_absence_or_an_unchanged_status_drift(tmp_path):
    root = _written_and_returned(tmp_path)
    set_status(root, "pmid:104", source="not_obtained")           # the top-up ran and found nothing: still abstract_only, no longer owed
    set_status(root, "pmid:105", source="not_obtained")           # settled absence for the other owed record
    set_status(root, "pmid:101", fulltext_status="not_obtained_text")   # worse than what was sent: not drift
    assert eb.collect_passes(root, arm=True)["agreed"] == 3


def test_collect_arm_cannot_check_for_stale_packs_without_the_status_table_and_does_not_guess(tmp_path):
    root = _written_and_returned(tmp_path)
    (root / "data/fulltext/status_backward.csv").unlink()
    with pytest.raises(ValueError, match="status_backward.csv is missing"):
        eb.collect_passes(root, arm=True)


def test_the_registered_collect_does_not_consult_a_status_table(tmp_path):
    root = base.good_repo(tmp_path)
    eb.write_batches(root)
    (root / "data/fulltext/status.csv").unlink()
    good = [base.paper_row("pmid:1"), base.paper_row("pmid:2", "abstract_only"), base.paper_row("pmid:4")]
    base.write_returned(root / "data_raw/extraction/returned/pass1", good)
    base.write_returned(root / "data_raw/extraction/returned/pass2", good)
    assert eb.collect_passes(root)["agreed"] == 3


def test_collect_arm_reconciles_the_two_passes_as_the_registered_round_does(tmp_path):
    root = arm_repo(tmp_path)
    eb.write_batches(root, arm=True)
    arm_returned(root, 1, good_arm_rows())
    arm_returned(root, 2, good_arm_rows(**{"pmid:101": {"eligibility": "exclude", "reason": "no_comparison"}}))
    eb.collect_passes(root, arm=True)
    lines = read_out(root, "disagreements_backward.csv")
    assert set(lines.loc[lines["paper"] == "pmid:101", "field"]) >= {"eligibility", "reason"}
    assert "pmid:101" not in read_out(root, "agreed_backward.csv")["paper"].tolist()


def test_the_command_line_takes_arm_and_collect_in_either_order_and_refuses_anything_else(monkeypatch):
    for bad in (["--bogus"], ["collect", "--bogus"], ["--arm", "--arm"], ["--arm", "collect", "x"]):
        with pytest.raises(SystemExit, match="usage"):
            eb.main(bad)
    seen = []
    monkeypatch.setattr(eb, "collect_passes", lambda root, arm=False: seen.append(("collect", arm)) or
                        {"papers": 0, "rows": {1: 0, 2: 0}, "agreed": 0, "disputed_rows": 0, "disagreement_lines": 0,
                         "by_field": {}, "rule_unrunnable": 0})
    for argv in (["collect", "--arm"], ["--arm", "collect"], ["collect"]):
        eb.main(argv)
    assert seen == [("collect", True), ("collect", True), ("collect", False)]


# ---- the real arm (needs data_raw/ and data/extraction/: these SKIP on a clean checkout and do not protect CI) --------

REAL_ARM = ROOT / "data_raw" / "extraction" / "batches_backward"
needs_real = pytest.mark.skipif(not (REAL_ARM / "pass1").is_dir() or not (ROOT / "data" / "extraction" / "manifest_backward.csv").exists(),
                                reason="needs the real packs under data_raw/ (git-ignored): skipped on a clean checkout")


@needs_real
def test_the_real_arm_packs_are_91_per_pass_identical_and_disjoint_from_the_registered_packs():
    manifest = pd.read_csv(ROOT / "data/extraction/manifest_backward.csv", dtype=str, keep_default_na=False)
    status = pd.read_csv(ROOT / "data/fulltext/status_backward.csv", dtype=str, keep_default_na=False)
    sendable = status[status["fulltext_status"].isin(["full", "abstract_only"])]
    assert len(manifest) == len(sendable) == 91 and dict(zip(manifest["key"], manifest["fulltext_status"])) == \
        dict(zip(sendable["key"], sendable["fulltext_status"]))
    for number in (1, 2):
        assert sorted(p.name for p in (REAL_ARM / f"pass{number}").glob("*.txt")) == sorted(manifest["file"])
    for name in manifest["file"]:
        assert (REAL_ARM / "pass1" / name).read_bytes() == (REAL_ARM / "pass2" / name).read_bytes()
    registered = ROOT / "data_raw" / "extraction" / "batches" / "pass1"
    if registered.is_dir():
        assert not set(pack_keys(REAL_ARM / "pass1")) & set(pack_keys(registered))
    not_obtained = pd.read_csv(ROOT / "data/extraction/not_obtained_backward.csv", dtype=str, keep_default_na=False)
    assert len(not_obtained) == 87 and not set(not_obtained["key"]) & set(manifest["key"])


def _stale_message(tmp_path):
    root = _written_and_returned(tmp_path)
    set_status(root, "pmid:104", fulltext_status="full", source="epmc_oa")
    with pytest.raises(ValueError) as err:
        eb.collect_passes(root, arm=True)
    return str(err.value)


def _fields(template):
    """(the placeholder names, the literal prose between them) of a format template."""
    import string
    parsed = list(string.Formatter().parse(template))
    return {name for _, name, _, _ in parsed if name}, [text for text, *_ in parsed]


def _check_pointer(name, kind, value):
    """Assert that a declared pointer names something that exists, of the kind it declares."""
    if kind == "attribute":                                                            # module.path.name: a constant is as good as a function
        module, attribute = value.rsplit(".", 1)
        assert hasattr(importlib.import_module(module), attribute), (name, value)
    elif kind in ("file", "hardwired_file"):
        assert (ROOT / value).is_file(), (name, value)
        if kind == "hardwired_file":                                                   # the message says this file wires the registered round
            assert "merge_reread" in (ROOT / value).read_text(encoding="utf-8"), (name, value)
    elif kind == "deviation":
        rows = [line for line in (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8").splitlines() if line.startswith(f"| {value} |")]
        assert len(rows) == 1 and "re-read" in rows[0].lower(), (name, value)
    elif kind == "identifier":
        assert hasattr(eb, value), (name, value)
    elif kind in ("planned_folder", "registered_folder"):
        runner = importlib.import_module("15_reread_merge")                            # the registered round's own re-read folder
        registered = Path(runner.REREAD).parent.parent.as_posix() + "/"
        assert (value == registered) == (kind == "registered_folder"), (name, value, registered)
        assert value.startswith("data_raw/extraction/") and value.endswith("/"), (name, value)
    else:
        raise AssertionError(f"{name}: unknown pointer kind {kind!r}")


def test_every_declared_pointer_of_the_stale_pack_message_exists_and_the_message_is_built_only_from_them():
    """The message is FORMATTED from `REREAD_POINTERS`, so the test iterates the declared list instead of guessing at pointer forms in
    prose. It also requires that the template uses every declared pointer and nothing undeclared, and that its prose (the literal text
    outside the fields) names no path, file, module, identifier, deviation, digit or backtick of its own."""
    for name, (kind, value) in eb.REREAD_POINTERS.items():
        _check_pointer(name, kind, value)
    fields, prose = _fields(eb.STALE_PACK_TEMPLATE)
    assert fields == set(eb.REREAD_POINTERS) | {"count", "records"}, fields ^ (set(eb.REREAD_POINTERS) | {"count", "records"})
    for text in prose:
        for forbidden in ("/", "_", "`", "pem", "DEV", ".py", ".md", ".csv"):
            assert forbidden not in text, (forbidden, text)
        assert not re.search(r"\d", text), text


def test_the_pointer_check_bites_a_pointer_to_nothing_and_a_pointer_typed_into_the_prose(monkeypatch):
    """The test above is not hollow: each of these would have to fail it."""
    for kind, value in (("attribute", "pem.rereadmerge.merge_reread_gone"), ("attribute", "pem.rereadmerge_gone.merge_reread"),
                        ("file", "src/16_reread_gone.py"), ("file", "docs/PLAN_GONE.txt"), ("hardwired_file", "docs/DEVIATIONS.md"),
                        ("deviation", "DEV-98"), ("identifier", "prompt_for_gone"), ("planned_folder", "data_raw/extraction/reread/"),
                        ("registered_folder", "data_raw/extraction/nope_gone/")):
        with pytest.raises((AssertionError, ImportError, ModuleNotFoundError)):
            _check_pointer("ghost", kind, value)
    _check_pointer("constant", "attribute", "pem.evidence.EXTRACT_COLUMNS")              # a constant, not a function, is a valid pointer
    _fields_ok, prose = _fields(eb.STALE_PACK_TEMPLATE + " See src/16_reread_gone.py.")   # a pointer typed into the template's prose
    assert any("/" in text for text in prose)
    undeclared, _ = _fields(eb.STALE_PACK_TEMPLATE + " via {ghost}")                       # a field with no declared pointer
    assert "ghost" not in eb.REREAD_POINTERS and "ghost" in undeclared


def test_the_message_sends_an_arm_reread_to_a_folder_of_its_own_and_never_the_registered_one(tmp_path):
    message = _stale_message(tmp_path)
    folder, registered = eb.REREAD_POINTERS["folder"][1], eb.REREAD_POINTERS["registered_folder"][1]
    assert folder in message and folder != registered and not folder.startswith(registered)
    for hit in re.finditer(re.escape(registered), message):
        assert message[:hit.start()].endswith("(not "), "the registered round's reread/ may be named only to say not to use it"
