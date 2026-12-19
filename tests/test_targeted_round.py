"""Task 24 (DEV-21): the targeted round. One paper (pmid:38449835) is adjudicated for the first time (a new returned batch), two (pmid:23543683, pmid:29450776) are read
again by a fresh pair of readers and adjudicated (`reread_02`). The tests cover the read-time wiring (a second re-read, a round that has not run, a half-written round,
a rule-routed agreed paper that is now adjudicated) and the two pack builders (`src/18_targeted_round.py`).

Every test runs on synthetic files in `tmp_path`; none writes under the repository root. The one raw-data test skips on a clean checkout, with its reason."""
import importlib
import json
from pathlib import Path

import pandas as pd
import pytest

from pem import rereadmerge
from pem.evidence import EXTRACT_COLUMNS
from test_reconcile_runner import LOG_HEADER, REREAD, RETURNED, assoc_row, make_root, paper_row, write_csv
from test_reread_merge import _assoc, _paper, _world, _write

rec = importlib.import_module("09_reconcile")
eb = importlib.import_module("07_extract_batches")
build15 = importlib.import_module("15_reread_merge")
targeted = importlib.import_module("18_targeted_round")

ROOT = Path(__file__).resolve().parents[1]


def _second(tmp_path):
    """The `_world` of the first re-read (pmid:1 and pmid:2 re-read; pmid:3 and pmid:4 not) plus a second re-read of pmid:3."""
    returned, reread = _world(tmp_path)
    second = _write(tmp_path / "reread_02" / "adjudication" / "reread_adj_rows.csv", [_paper("pmid:3", "exclude", "review"), _assoc("pmid:3", "aldrin", "7.0")])
    return returned, reread, second


# ---- merge_reread takes an ordered list -------------------------------------------------------------------------------

def test_a_second_re_read_supersedes_a_returned_paper_and_the_log_names_the_re_read(tmp_path):
    returned, reread, second = _second(tmp_path)
    rows, log = rereadmerge.merge_reread(returned, [("reread", reread), ("reread_02", second)])
    three = rows[rows["paper"] == "pmid:3"]
    assert list(three["row_type"]) == ["paper", "association"] and set(three["source"]) == {"reread_02"}
    assert three.loc[three["row_type"] == "paper", "eligibility"].item() == "exclude" and set(three["estimate"]) == {"", "7.0"}
    assert "endrin" not in set(three["pesticide_as_named"]), "the first reading's other row is dropped with the paper"
    assert set(rows[rows["paper"] == "pmid:1"]["source"]) == {"reread"} and set(rows[rows["paper"] == "pmid:4"]["source"]) == {"adj_full_02_rows.csv"}
    assert list(log.columns) == rereadmerge.LOG_COLUMNS
    assert dict(zip(log["paper"], log["reread"])) == {"pmid:1": "reread", "pmid:2": "reread", "pmid:3": "reread_02"}
    by = log.set_index("paper")
    assert (by.loc["pmid:3", "original_rows"], by.loc["pmid:3", "reread_rows"], by.loc["pmid:3", "verdict_changed"]) == (3, 2, "yes")
    assert len(rows) == 10 - 3 + 2 + 0, "pmid:3 had 3 returned rows and now has 2"


def test_a_list_of_one_and_a_bare_path_give_the_same_merge(tmp_path):
    returned, reread = _world(tmp_path)
    one, log_one = rereadmerge.merge_reread(returned, reread)
    two, log_two = rereadmerge.merge_reread(returned, [reread])
    pd.testing.assert_frame_equal(one, two)
    pd.testing.assert_frame_equal(log_one, log_two)
    assert set(log_one["reread"]) == {"reread"}


def test_a_paper_in_two_re_reads_is_refused(tmp_path):
    returned, reread, second = _second(tmp_path)
    _write(second, [_paper("pmid:1", "include")])                     # pmid:1 is already in the first re-read
    with pytest.raises(ValueError, match="more than one re-read.*pmid:1"):
        rereadmerge.merge_reread(returned, [("reread", reread), ("reread_02", second)])


def test_a_second_re_read_paper_that_was_never_adjudicated_is_still_refused(tmp_path):
    returned, reread, second = _second(tmp_path)
    _write(second, [_paper("pmid:99", "include")])
    with pytest.raises(ValueError, match="never adjudicated.*pmid:99"):
        rereadmerge.merge_reread(returned, [("reread", reread), ("reread_02", second)])


def test_the_committed_log_keeps_its_seven_columns_until_a_second_re_read_supersedes_a_paper(tmp_path):
    returned, reread, second = _second(tmp_path)
    _, one = rereadmerge.merge_reread(returned, reread)
    assert list(rereadmerge.committed_log(one).columns) == rereadmerge.FIRST_LOG_COLUMNS
    _, two = rereadmerge.merge_reread(returned, [("reread", reread), ("reread_02", second)])
    assert list(rereadmerge.committed_log(two).columns) == rereadmerge.LOG_COLUMNS


# ---- which rounds are read --------------------------------------------------------------------------------------------

def _root_with_first(tmp_path):
    root = tmp_path / "study"
    for name in ("rows", "log"):
        path = rereadmerge.round_paths(root, "reread")[0 if name == "rows" else 1]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
    return root


def test_a_round_that_has_not_run_is_skipped_whether_its_folder_is_missing_or_holds_only_packs(tmp_path):
    root = _root_with_first(tmp_path)
    assert [n for n, _, _ in rereadmerge.present_rereads(root)] == ["reread"]                  # no reread_02 folder at all
    (root / "data_raw" / "extraction" / "reread_02" / "pass1").mkdir(parents=True)             # the packs are built, nothing returned
    (root / "data_raw" / "extraction" / "reread_02" / "returned" / "pass1").mkdir(parents=True)
    assert [n for n, _, _ in rereadmerge.present_rereads(root)] == ["reread"]


def test_the_first_round_is_always_listed_so_that_its_absence_is_the_readers_error_not_a_skip(tmp_path):
    root = tmp_path / "study"                                              # no re-read at all
    assert [n for n, _, _ in rereadmerge.present_rereads(root)] == ["reread"]
    with pytest.raises(FileNotFoundError):
        rereadmerge.merge_reread(*_world(tmp_path / "fixture")[:1], [(n, r) for n, r, _ in rereadmerge.present_rereads(root)])


def test_a_round_with_rows_and_log_is_read_after_the_first(tmp_path):
    root = _root_with_first(tmp_path)
    rows, log = rereadmerge.round_paths(root, "reread_02")
    rows.parent.mkdir(parents=True)
    rows.write_text("x", encoding="utf-8")
    log.write_text("x", encoding="utf-8")
    assert [n for n, _, _ in rereadmerge.present_rereads(root)] == ["reread", "reread_02"]


@pytest.mark.parametrize("keep", [0, 1])
def test_a_round_with_rows_but_no_log_or_a_log_but_no_rows_is_refused(tmp_path, keep):
    root = _root_with_first(tmp_path)
    only = rereadmerge.round_paths(root, "reread_02")[keep]
    only.parent.mkdir(parents=True)
    only.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="reread_02.*(rows without its log|a log without its rows)"):
        rereadmerge.present_rereads(root)


# ---- reconcile reads the rounds ---------------------------------------------------------------------------------------

def _logline(key, decision, field="state"):
    return {"key": key, "field": field, "pass1": "Kerala", "pass2": "Goa", "decision": decision, "reason": "text"}


def _reconcile_world(tmp_path, with_second=True):
    """pmid:2 and pmid:3 adjudicated (first reading); pmid:2 superseded by the first re-read, pmid:3 by a second."""
    first = [paper_row("pmid:2", state="Kerala"), assoc_row("pmid:2", "endosulfan"), paper_row("pmid:3", state="Kerala"), assoc_row("pmid:3", "malathion")]
    root = make_root(tmp_path, agreed=[paper_row("pmid:1"), assoc_row("pmid:1")], adjudicated=first,
                     log=[_logline("pmid:2", "Kerala"), _logline("pmid:3", "Kerala")],
                     reread=[paper_row("pmid:2", state="Goa"), assoc_row("pmid:2", "endosulfan")], reread_log=[_logline("pmid:2|paper", "Goa")])
    if with_second:
        folder = root / "data_raw" / "extraction" / "reread_02" / "adjudication"
        write_csv(folder / "reread_adj_rows.csv", [paper_row("pmid:3", state="Assam"), assoc_row("pmid:3", "malathion")], EXTRACT_COLUMNS)
        write_csv(folder / "reread_adj_log.csv", [_logline("pmid:3|paper", "Assam")], LOG_HEADER)
    return root


def test_read_adjudication_supersedes_rows_and_log_by_every_round(tmp_path):
    root = _reconcile_world(tmp_path)
    rows, log, supersession = rec.read_adjudication(rec._paths(root))
    assert dict(zip(supersession["paper"], supersession["reread"])) == {"pmid:2": "reread", "pmid:3": "reread_02"}
    state = rows[rows["row_type"] == "paper"].set_index("paper")["state"]
    assert state.to_dict() == {"pmid:2": "Goa", "pmid:3": "Assam"}
    assert sorted(zip(log["key"], log["decision"])) == [("pmid:2", "Goa"), ("pmid:3", "Assam")], "each paper's first-reading line is dropped, the round's own is in"


def test_read_adjudication_is_the_one_round_read_as_before_while_reread_02_has_not_run(tmp_path):
    root = _reconcile_world(tmp_path, with_second=False)
    rows, log, supersession = rec.read_adjudication(rec._paths(root))
    assert list(supersession["paper"]) == ["pmid:2"] and set(supersession["reread"]) == {"reread"}
    assert rows[rows["row_type"] == "paper"].set_index("paper")["state"].to_dict() == {"pmid:2": "Goa", "pmid:3": "Kerala"}
    assert sorted(zip(log["key"], log["decision"])) == [("pmid:2", "Goa"), ("pmid:3", "Kerala")]


def test_read_adjudication_refuses_a_half_written_second_round(tmp_path):
    root = _reconcile_world(tmp_path)
    (root / "data_raw" / "extraction" / "reread_02" / "adjudication" / "reread_adj_log.csv").unlink()
    with pytest.raises(ValueError, match="reread_02.*rows without its log"):
        rec.read_adjudication(rec._paths(root))


def test_the_first_re_read_stays_required(tmp_path):
    root = _reconcile_world(tmp_path, with_second=False)
    root.joinpath(*REREAD, "reread_adj_log.csv").unlink()
    with pytest.raises(ValueError, match="is missing"):
        rec.read_adjudication(rec._paths(root))


def test_the_runner_names_the_second_round_in_the_committed_log_once_it_has_run(tmp_path):
    import shutil
    returned, reread, second = _second(tmp_path / "fixture")
    root = tmp_path / "study"
    (root / build15.RETURNED).parent.mkdir(parents=True)
    shutil.copytree(returned, root / build15.RETURNED)
    (root / build15.REREAD).parent.mkdir(parents=True)
    shutil.copy(reread, root / build15.REREAD)
    (root / build15.AGREED).parent.mkdir(parents=True)
    shutil.copy(_agreed(tmp_path / "fixture"), root / build15.AGREED)
    pd.DataFrame({"key": [f"pmid:{i}" for i in range(1, 7)], "file": "", "fulltext_status": "full"}).to_csv(root / build15.MANIFEST, index=False)
    build15.build(root)
    assert list(pd.read_csv(root / "outputs" / "reread_supersession_log.csv").columns) == rereadmerge.FIRST_LOG_COLUMNS      # round two has not run: unchanged
    folder = root / "data_raw" / "extraction" / "reread_02" / "adjudication"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(second, folder / "reread_adj_rows.csv")
    (folder / "reread_adj_log.csv").write_text(",".join(LOG_HEADER) + "\n", encoding="utf-8")
    _, after, log = build15.build(root)
    committed = pd.read_csv(root / "outputs" / "reread_supersession_log.csv", dtype=str, keep_default_na=False)
    assert dict(zip(committed["paper"], committed["reread"])) == {"pmid:1": "reread", "pmid:2": "reread", "pmid:3": "reread_02"}
    included = pd.read_csv(root / "outputs" / "included_set.csv", dtype=str, keep_default_na=False)
    assert dict(zip(included["paper"], included["eligibility"]))["pmid:3"] == "exclude" and after["include"] == 3


def _agreed(tmp_path):
    return _write(tmp_path / "extraction" / "agreed.csv", [_paper("pmid:5", "include"), _assoc("pmid:5", "DDT"), _paper("pmid:6", "exclude", "review")])


# ---- a rule-routed agreed paper that is now adjudicated (pmid:38449835) -------------------------------------------------

def test_a_rule_routed_agreed_paper_with_a_new_returned_batch_is_on_the_adjudicated_route_only(tmp_path):
    routed = [paper_row("pmid:5", eligibility="exclude", reason="out_of_scope_outcome")]
    adjudicated_rows = [paper_row("pmid:5", eligibility="include"), assoc_row("pmid:5", "DDT")]
    root = make_root(tmp_path, agreed=[paper_row("pmid:1"), assoc_row("pmid:1")] + routed, adjudicated=[paper_row("pmid:2"), assoc_row("pmid:2")],
                     reread=[paper_row("pmid:2", state="Goa"), assoc_row("pmid:2")])
    paths = rec._paths(root)
    manifest = pd.read_csv(paths["manifest"], dtype=str, keep_default_na=False)
    before, _, _ = rec.read_adjudication(paths)          # pmid:5 is on the agreed route only
    # the new returned batch, as `adj_gap_01_rows.csv` will arrive
    write_csv(root.joinpath(*RETURNED) / "adj_gap_01_rows.csv", adjudicated_rows, EXTRACT_COLUMNS)
    after, _, _ = rec.read_adjudication(paths)
    assert "pmid:5" in set(after["paper"]) and "pmid:5" not in set(before["paper"])
    agreed = rereadmerge.read_agreed(paths["agreed"])
    with pytest.raises(ValueError, match="both"):                                     # unfiltered, the two routes would both hold it
        rereadmerge.study_papers(after, agreed, manifest["key"])
    table = rec.study_routes(paths, manifest, after, routed_agreed={"pmid:5"})        # the rule routes it: the agreed side drops it
    row = table[table["paper"] == "pmid:5"]
    assert len(row) == 1 and row["route"].item() == "adjudicated" and row["eligibility"].item() == "include"
    assert dict(zip(table["paper"], table["route"])) == {"pmid:1": "agreed", "pmid:2": "adjudicated", "pmid:5": "adjudicated"}
    # a paper that is on disk but NOT rule-routed is still refused on both routes
    with pytest.raises(ValueError, match="both"):
        rec.study_routes(paths, manifest, after, routed_agreed=set())


# ---- the pack builders ------------------------------------------------------------------------------------------------

def _papers():
    return [{"key": "pmid:7", "fulltext_status": "abstract_only", "text": "", "abstract": "An abstract about exposure.", "title": "A title"},
            {"key": "pmid:8", "fulltext_status": "full", "text": "Full text of the paper.\n# a heading line", "abstract": "", "title": ""},
            {"key": "pmid:9", "fulltext_status": "full", "text": "Not part of the round.", "abstract": "", "title": ""}]


def test_the_reader_packs_are_the_prompt_for_text_of_the_paper_in_both_passes(tmp_path):
    table = targeted.write_reader_packs(tmp_path, keys=("pmid:7", "pmid:8"), papers=_papers())
    assert list(table["key"]) == ["pmid:7", "pmid:8"] and list(table["fulltext_status"]) == ["abstract_only", "full"]
    base = tmp_path / "data_raw" / "extraction" / "reread_02"
    for number in ("pass1", "pass2"):
        assert sorted(p.name for p in (base / number).iterdir()) == ["pmid_7.txt", "pmid_8.txt"]
        for paper in _papers()[:2]:
            assert (base / number / f"{paper['key'].replace(':', '_')}.txt").read_text(encoding="utf-8") == eb.prompt_for(paper)
    assert list(table["bytes"]) == [(base / "pass1" / "pmid_7.txt").stat().st_size, (base / "pass1" / "pmid_8.txt").stat().st_size]
    text = (base / "pass1" / "pmid_7.txt").read_text(encoding="utf-8")
    assert (ROOT / "docs" / "prompts" / "extract.md").read_text(encoding="utf-8").strip() in text, "the frozen reader prompt, unedited"
    assert (ROOT / "docs" / "EXTRACTION_FORM.md").read_text(encoding="utf-8").strip() in text


def test_the_reader_packs_refuse_an_unknown_paper_and_a_round_that_has_been_read(tmp_path):
    with pytest.raises(ValueError, match="pmid:99"):
        targeted.write_reader_packs(tmp_path, keys=("pmid:99",), papers=_papers())
    out = tmp_path / "data_raw" / "extraction" / "reread_02" / "returned" / "pass2"
    out.mkdir(parents=True)
    (out / "x.csv").write_text("a", encoding="utf-8")
    with pytest.raises(ValueError, match="orphan"):
        targeted.write_reader_packs(tmp_path, keys=("pmid:7",), papers=_papers())
    assert not (tmp_path / "data_raw" / "extraction" / "reread_02" / "pass1").exists(), "nothing was written"


FIRST_ADJUDICATION_MARKER = "Zz-first-adjudication-marker-91731"      # a value no reader row carries


def _adjudication_world(tmp_path, keys=("pmid:7", "pmid:8")):
    papers = [{**p, "key": k} for p, k in zip(_papers(), keys)]
    targeted.write_reader_packs(tmp_path, keys=keys, papers=papers)
    base = tmp_path / "data_raw" / "extraction" / "reread_02" / "returned"
    k7, k8 = keys
    status = {k7: "abstract_only", k8: "full"}
    one = [paper_row(k7, status[k7], state="Kerala"), assoc_row(k7, "DDT"), paper_row(k8, state="Goa"), assoc_row(k8, "aldrin")]
    two = [paper_row(k7, status[k7], state="Assam"), assoc_row(k7, "DDT"), paper_row(k8, state="Goa")]
    write_csv(base / "pass1" / "p1.csv", one, EXTRACT_COLUMNS)
    write_csv(base / "pass2" / "p2.csv", two, EXTRACT_COLUMNS)
    write_csv(tmp_path / "data" / "extraction" / "manifest.csv", [{"key": k, "file": f"{k}.txt", "fulltext_status": s} for k, s in status.items()], eb.MANIFEST_COLUMNS)
    write_csv(tmp_path.joinpath(*RETURNED) / "adj_x_rows.csv", [paper_row(k7, "abstract_only", eligibility="exclude", reason="review", population=FIRST_ADJUDICATION_MARKER),
                                                                      assoc_row(k7, "FIRSTADJPESTICIDE")], EXTRACT_COLUMNS)
    return keys


def test_the_adjudication_pack_carries_the_frozen_prompts_the_disagreements_both_readers_rows_and_the_paper(tmp_path):
    keys = _adjudication_world(tmp_path)
    table = targeted.write_adjudication_packs(tmp_path, keys=keys)
    folder = tmp_path / "data_raw" / "extraction" / "reread_02" / "packs_adj"
    assert sorted(p.name for p in folder.iterdir()) == ["pmid_7.txt", "pmid_8.txt", "reread_02.json"]
    assert list(table["bytes"]) == [(folder / "pmid_7.txt").stat().st_size, (folder / "pmid_8.txt").stat().st_size]
    pack = (folder / "pmid_7.txt").read_text(encoding="utf-8")
    for prompt in ("prompts/adjudicate.md", "prompts/extract.md", "EXTRACTION_FORM.md"):
        assert (ROOT / "docs" / prompt).read_text(encoding="utf-8") in pack, f"{prompt}, unedited"
    assert '"pmid:7","state","Kerala","Assam"' in pack.split("### Disagreements")[1].split("### Reader 1")[0]
    assert pack.index("### Reader 1 rows") < pack.index("### Reader 2 rows") < pack.index("### The paper")
    assert "Kerala" in pack.split("### Reader 1 rows")[1].split("### Reader 2 rows")[0] and "Assam" in pack.split("### Reader 2 rows")[1]
    assert pack.rstrip().endswith("An abstract about exposure.") and "fulltext: abstract_only" in pack.split("### The paper")[1]
    assert "Standing rules" not in pack, "the controller adds the standing rules at dispatch"
    other = (folder / "pmid_8.txt").read_text(encoding="utf-8")
    assert "first adjudication's rows" not in pack and "first adjudication's rows" not in other
    index = json.loads((folder / "reread_02.json").read_text(encoding="utf-8"))
    assert index["expected_returns"] == ["reread_adj_rows.csv", "reread_adj_log.csv"] and index["save_to"] == "data_raw/extraction/reread_02/adjudication"
    assert [p["key"] for p in index["papers"]] == ["pmid:7", "pmid:8"]


def test_the_adjudication_pack_is_blind_to_the_first_adjudication(tmp_path):
    """The second reading exists because the first adjudication is in doubt: none of its rows may be in the pack (the synthetic first adjudication of pmid:7 carries
    a population label and a pesticide no reader row has)."""
    keys = _adjudication_world(tmp_path)
    assert (tmp_path.joinpath(*RETURNED) / "adj_x_rows.csv").exists()
    targeted.write_adjudication_packs(tmp_path, keys=keys)
    for pack in (tmp_path / "data_raw" / "extraction" / "reread_02" / "packs_adj").glob("*.txt"):
        text = pack.read_text(encoding="utf-8")
        assert FIRST_ADJUDICATION_MARKER not in text and "FIRSTADJPESTICIDE" not in text, pack.name
        assert "first adjudication" not in text.lower().replace("the first adjudicator", ""), pack.name


FORBIDDEN_IN_A_BLIND_PACK = ("first adjudicat", "the adjudicator changed", "changed the verdict")


def test_the_why_paragraphs_and_the_packs_of_the_real_keys_never_say_what_the_first_adjudication_did(tmp_path):
    """Checked on the committed why text and on the packs built for the two real keys (synthetic reader rows), case-insensitively."""
    for text in (*targeted.WHY.values(), targeted.GENERIC_WHY, targeted.OUTPUT_NOTE):
        for phrase in FORBIDDEN_IN_A_BLIND_PACK:
            assert phrase not in text.lower(), (phrase, text[:60])
    assert set(targeted.WHY) == set(targeted.KEYS)
    keys = _adjudication_world(tmp_path, keys=targeted.KEYS)
    targeted.write_adjudication_packs(tmp_path, keys=keys)
    folder = tmp_path / "data_raw" / "extraction" / "reread_02" / "packs_adj"
    for key in keys:
        pack = (folder / f"{key.replace(':', '_')}.txt").read_text(encoding="utf-8")
        why = pack.split("### Why this paper is in your pack")[1].split("### Disagreements")[0]
        assert targeted.WHY[key] in why
        for phrase in FORBIDDEN_IN_A_BLIND_PACK:
            assert phrase not in why.lower(), (key, phrase)
        assert FIRST_ADJUDICATION_MARKER not in pack


def test_the_adjudication_pack_is_refused_before_the_readers_return_and_after_the_adjudicator_has(tmp_path):
    keys = ("pmid:7", "pmid:8")
    targeted.write_reader_packs(tmp_path, keys=keys, papers=_papers())
    write_csv(tmp_path / "data" / "extraction" / "manifest.csv", [{"key": "pmid:7", "file": "", "fulltext_status": "abstract_only"},
                                                                 {"key": "pmid:8", "file": "", "fulltext_status": "full"}], eb.MANIFEST_COLUMNS)
    with pytest.raises(ValueError, match="pass 1"):
        targeted.write_adjudication_packs(tmp_path, keys=keys)
    tmp2 = tmp_path / "again"
    keys = _adjudication_world(tmp2)
    done = tmp2 / "data_raw" / "extraction" / "reread_02" / "adjudication" / "reread_adj_rows.csv"
    done.parent.mkdir(parents=True)
    done.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="already holds the adjudicator's output"):
        targeted.write_adjudication_packs(tmp2, keys=keys)


def test_a_reader_output_that_is_not_the_form_is_refused_by_the_forms_own_checks(tmp_path):
    keys = _adjudication_world(tmp_path)
    (tmp_path / "data_raw" / "extraction" / "reread_02" / "returned" / "pass2" / "p2.csv").write_text("paper,row_type\npmid:7,paper\n", encoding="utf-8")
    with pytest.raises(ValueError, match="pass 2.*header is not the extraction form"):
        targeted.write_adjudication_packs(tmp_path, keys=keys)


_BATCHES = ROOT / "data_raw" / "extraction" / "batches"
needs_raw = pytest.mark.skipif(not (_BATCHES / "pass1" / "pmid_23543683.txt").exists(),
                               reason="needs the registered round's batch files and texts under data_raw/ (git-ignored): skipped on a clean checkout")


@needs_raw
def test_the_real_reader_packs_are_byte_for_byte_the_registered_batch_files(tmp_path):
    """The two papers' texts have not changed since the registered round, so a fresh pack is the pack the first readers were given: the re-read differs by the
    reader, not by what it is shown. Built into a scratch root; the repository's own data_raw is read only."""
    import shutil
    scratch = tmp_path / "scratch"
    for rel in ("data/screening", "data/fulltext", "data/search"):
        shutil.copytree(ROOT / rel, scratch / rel)
    shutil.copytree(ROOT / "data_raw" / "fulltext", scratch / "data_raw" / "fulltext")
    shutil.copytree(ROOT / "data_raw" / "search", scratch / "data_raw" / "search")
    table = targeted.write_reader_packs(scratch)
    assert list(table["key"]) == list(targeted.KEYS)
    for key in targeted.KEYS:
        name = key.replace(":", "_") + ".txt"
        for number in ("pass1", "pass2"):
            assert (scratch / "data_raw" / "extraction" / "reread_02" / number / name).read_bytes() == (_BATCHES / number / name).read_bytes()
