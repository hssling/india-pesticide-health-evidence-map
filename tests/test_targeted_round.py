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


def _readers(round_dir, *keys):
    """The round's readers.json (what `18_targeted_round.write_reader_packs` writes): the papers the readers were given."""
    Path(round_dir).mkdir(parents=True, exist_ok=True)
    (Path(round_dir) / "readers.json").write_text(json.dumps({"round": Path(round_dir).name, "papers": [{"key": k} for k in keys]}), encoding="utf-8")


def _second(tmp_path):
    """The `_world` of the first re-read (pmid:1 and pmid:2 re-read; pmid:3 and pmid:4 not) plus a second re-read of pmid:3."""
    returned, reread = _world(tmp_path)
    second = _write(tmp_path / "reread_02" / "adjudication" / "reread_adj_rows.csv", [_paper("pmid:3", "exclude", "review"), _assoc("pmid:3", "aldrin", "7.0")])
    _readers(tmp_path / "reread_02", "pmid:3")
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
        _readers(folder.parent, "pmid:3")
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
    _readers(folder.parent, "pmid:3")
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


def test_the_reader_packs_list_their_papers_in_readers_json_for_the_coverage_check(tmp_path):
    targeted.write_reader_packs(tmp_path, keys=("pmid:7", "pmid:8"), papers=_papers())
    listing = json.loads((tmp_path / "data_raw" / "extraction" / "reread_02" / "readers.json").read_text(encoding="utf-8"))
    assert [p["key"] for p in listing["papers"]] == ["pmid:7", "pmid:8"]
    assert rereadmerge.round_coverage_problems(tmp_path / "data_raw" / "extraction" / "reread_02" / "adjudication" / "reread_adj_rows.csv", {"pmid:7", "pmid:8"}) == ""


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


def _reader_two_paper_row(tmp_path, key, **changes):
    """Rewrite reader 2's CSV of `_adjudication_world` with `changes` on the paper row of `key` (the reader's output as the form allows it, e.g. a blank design_group)."""
    path = tmp_path / "data_raw" / "extraction" / "reread_02" / "returned" / "pass2" / "p2.csv"
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    for name, value in changes.items():
        frame.loc[(frame["paper"] == key) & (frame["row_type"] == "paper"), name] = value
    frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


def test_the_pack_builds_when_a_reader_left_design_group_blank_and_shows_that_readers_rule_error(tmp_path):
    """The abstract names no design, so a reader may leave design_group blank; the deposited rule then cannot run on that row (it raises). The registered round shows
    that as `error: ...` (`07.rule_verdict`); the pack builder crashed on it on its first real run."""
    keys = _adjudication_world(tmp_path)
    _reader_two_paper_row(tmp_path, "pmid:7", design_group="")
    targeted.write_adjudication_packs(tmp_path, keys=keys)
    pack = (tmp_path / "data_raw" / "extraction" / "reread_02" / "packs_adj" / "pmid_7.txt").read_text(encoding="utf-8")
    two = [line for line in pack.splitlines() if "verdict on reader 2's paper row" in line]
    one = [line for line in pack.splitlines() if "verdict on reader 1's paper row" in line]
    assert len(two) == 1 and "error: ValueError: design must be one of" in two[0], two
    assert len(one) == 1 and "error" not in one[0] and "keep=" in one[0], one


def test_the_pack_shows_the_rule_verdict_on_both_readers_paper_rows_labelled(tmp_path):
    keys = _adjudication_world(tmp_path)
    _reader_two_paper_row(tmp_path, "pmid:7", outcome=UNCLASSIFIED)             # reader 2's outcome text is one the rule has no word for: a different verdict
    targeted.write_adjudication_packs(tmp_path, keys=keys)
    pack = (tmp_path / "data_raw" / "extraction" / "reread_02" / "packs_adj" / "pmid_7.txt").read_text(encoding="utf-8")
    frames = {n: eb.collect_extraction(tmp_path / "data_raw" / "extraction" / "reread_02" / "returned" / f"pass{n}", list(keys), fulltext_status={"pmid:7": "abstract_only", "pmid:8": "full"})
              for n in (1, 2)}
    expected = {n: eb._verdict_text(eb.rule_verdict(f[(f["paper"] == "pmid:7") & (f["row_type"] == "paper")].iloc[0].to_dict())) for n, f in frames.items()}
    assert expected[1] != expected[2]
    assert f"- the eligibility rule's verdict on reader 1's paper row: {expected[1]}\n" in pack
    assert f"- the eligibility rule's verdict on reader 2's paper row: {expected[2]}\n" in pack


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


# ---- every reader of the two routes settles a rule-routed agreed paper that is now adjudicated the same way (Task 24 fix 1, C1) ---------------

UNCLASSIFIED = "zz an outcome the rule has no word for"       # `outcome_unclassified`: the rule routes the paper to the adjudicator, as it routes pmid:38449835


def _gap_root(tmp_path):
    """pmid:5 is in agreed.csv as a reader exclusion that the eligibility rule ROUTES, and a new returned batch (`adj_gap_01`) adjudicates it `include`: the case of
    pmid:38449835 once its adjudicator returns. pmid:1 is agreed, pmid:2 adjudicated and re-read; none of them is routed."""
    agreed = [paper_row("pmid:1"), assoc_row("pmid:1"), paper_row("pmid:5", outcome=UNCLASSIFIED, eligibility="exclude", reason="out_of_scope_outcome")]
    root = make_root(tmp_path, agreed=agreed, adjudicated=[paper_row("pmid:2"), assoc_row("pmid:2")], reread=[paper_row("pmid:2", state="Goa"), assoc_row("pmid:2")])
    assert rereadmerge.routed_papers(rereadmerge.read_agreed(root / "data" / "extraction" / "agreed.csv")) == {"pmid:5"}, "the rule routes pmid:5"
    write_csv(root.joinpath(*RETURNED) / "adj_gap_01_rows.csv", [paper_row("pmid:5", outcome=UNCLASSIFIED, eligibility="include", population="Adjudicated pop"),
                                                               assoc_row("pmid:5", "DDT")], EXTRACT_COLUMNS)
    return root


def test_step_15_counts_a_routed_agreed_paper_once_on_the_adjudicated_route(tmp_path):
    root = _gap_root(tmp_path)
    before, after, _ = build15.build(root)
    included = pd.read_csv(root / "outputs" / "included_set.csv", dtype=str, keep_default_na=False)
    five = included[included["paper"] == "pmid:5"]
    assert len(five) == 1 and five["route"].item() == "adjudicated" and five["eligibility"].item() == "include"
    assert after["papers"] == 3 and after["include_adjudicated"] == 2 and after["include_agreed"] == 1


def test_step_14g_counts_a_routed_agreed_paper_once_on_the_adjudicated_route(tmp_path):
    root = _gap_root(tmp_path)
    included = importlib.import_module("14g_backward_provenance").load_included(root)
    five = included[included["paper"] == "pmid:5"]
    assert len(five) == 1 and five["route"].item() == "adjudicated" and five["eligibility"].item() == "include"


def test_step_14f_reads_the_adjudicated_paper_row_of_a_routed_agreed_paper_not_the_agreed_one(tmp_path):
    root = _gap_root(tmp_path)
    papers, _ = importlib.import_module("14f_backward_coverage").load_paper_rows(root)
    assert papers["pmid:5"]["eligibility"] == "include" and papers["pmid:5"]["population"] == "Adjudicated pop"      # the agreed row is `exclude`, other population
    settled = rereadmerge.settle_agreed(rereadmerge.read_returned(root.joinpath(*RETURNED)), rereadmerge.read_agreed(root / "data" / "extraction" / "agreed.csv"))
    assert "pmid:5" not in set(settled["paper"]), "the agreed rows of the paper are gone, so there is no second paper row to win"


def test_step_17_returns_one_paper_row_for_a_routed_agreed_paper_and_it_is_the_adjudicated_one(tmp_path):
    root = _gap_root(tmp_path)
    rows, adjudicated, route = importlib.import_module("17_india_basis").merged_rows(root)
    five = rows[(rows["paper"] == "pmid:5") & (rows["row_type"] == "paper")]
    assert len(five) == 1 and five["eligibility"].item() == "include" and five["population"].item() == "Adjudicated pop"
    assert "pmid:5" in adjudicated and route["pmid:5"] == "adjudicated"


def test_step_09_counts_a_routed_agreed_paper_once_on_the_adjudicated_route(tmp_path):
    root = _gap_root(tmp_path)
    paths = rec._paths(root)
    manifest = pd.read_csv(paths["manifest"], dtype=str, keep_default_na=False)
    adjudicated, _, _ = rec.read_adjudication(paths)
    routes = rec.study_routes(paths, manifest, adjudicated, rec.routed_papers(rec._read(paths["agreed"])))
    five = routes[routes["paper"] == "pmid:5"]
    assert len(five) == 1 and five["route"].item() == "adjudicated" and five["eligibility"].item() == "include"


def test_the_five_steps_share_one_routing_function_and_agree_on_the_included_set(tmp_path):
    root = _gap_root(tmp_path)
    build15.build(root)
    committed = pd.read_csv(root / "outputs" / "included_set.csv", dtype=str, keep_default_na=False)
    g = importlib.import_module("14g_backward_provenance").load_included(root)
    paths = rec._paths(root)
    adjudicated, _, _ = rec.read_adjudication(paths)
    manifest = pd.read_csv(paths["manifest"], dtype=str, keep_default_na=False)
    nine = rec.study_routes(paths, manifest, adjudicated, rec.routed_papers(rec._read(paths["agreed"])))
    pd.testing.assert_frame_equal(committed, g)
    pd.testing.assert_frame_equal(committed, nine)
    agreed = rec._read(paths["agreed"])
    assert rec.routed_papers(agreed) == rereadmerge.routed_papers(agreed) == {"pmid:5"}      # 09 delegates to the shared rule, it keeps no copy


def _unrouted_overlap_root(tmp_path):
    """pmid:1 is agreed and the rule does NOT route it; a returned batch adjudicates it as well: on both routes with no ground to prefer one."""
    root = _gap_root(tmp_path)
    write_csv(root.joinpath(*RETURNED) / "adj_gap_01_rows.csv", [paper_row("pmid:1", eligibility="include"), assoc_row("pmid:1", "DDT")], EXTRACT_COLUMNS)
    return root


BOTH = "a paper is on both the adjudicated and the agreed route.*pmid:1"


def test_step_15_refuses_an_agreed_and_adjudicated_paper_the_rule_does_not_route(tmp_path):
    with pytest.raises(ValueError, match=BOTH):
        build15.build(_unrouted_overlap_root(tmp_path))


def test_step_14g_refuses_an_agreed_and_adjudicated_paper_the_rule_does_not_route(tmp_path):
    with pytest.raises(ValueError, match=BOTH):
        importlib.import_module("14g_backward_provenance").load_included(_unrouted_overlap_root(tmp_path))


def test_step_14f_refuses_an_agreed_and_adjudicated_paper_the_rule_does_not_route(tmp_path):
    with pytest.raises(ValueError, match=BOTH):
        importlib.import_module("14f_backward_coverage").load_paper_rows(_unrouted_overlap_root(tmp_path))


def test_step_17_refuses_an_agreed_and_adjudicated_paper_the_rule_does_not_route(tmp_path):
    with pytest.raises(ValueError, match=BOTH):
        importlib.import_module("17_india_basis").merged_rows(_unrouted_overlap_root(tmp_path))


def test_step_09_refuses_an_agreed_and_adjudicated_paper_the_rule_does_not_route(tmp_path):
    root = _unrouted_overlap_root(tmp_path)
    paths = rec._paths(root)
    manifest = pd.read_csv(paths["manifest"], dtype=str, keep_default_na=False)
    adjudicated, _, _ = rec.read_adjudication(paths)
    with pytest.raises(ValueError, match=BOTH):
        rec.study_routes(paths, manifest, adjudicated, rec.routed_papers(rec._read(paths["agreed"])))


def test_settle_agreed_itself_refuses_the_unrouted_overlap_and_a_given_routed_set_decides(tmp_path):
    root = _unrouted_overlap_root(tmp_path)
    returned = rereadmerge.read_returned(root.joinpath(*RETURNED))
    agreed = rereadmerge.read_agreed(root / "data" / "extraction" / "agreed.csv")
    with pytest.raises(ValueError, match=BOTH):
        rereadmerge.settle_agreed(returned, agreed)
    assert "pmid:1" not in set(rereadmerge.settle_agreed(returned, agreed, routed={"pmid:1", "pmid:5"})["paper"])      # a routed set given by the caller is used as given
    with pytest.raises(ValueError, match="pmid:1"):
        rereadmerge.settle_agreed(returned, agreed, routed={"pmid:5"})


# ---- a round's adjudication covers exactly the papers its readers were given (Task 24 fix 1, I2) -----------------------------------------------

def _round_with(tmp_path, listed, adjudicated):
    returned, reread = _world(tmp_path)
    rows = [row for k in adjudicated for row in (_paper(k, "include"), _assoc(k, "DDT"))]
    second = _write(tmp_path / "reread_02" / "adjudication" / "reread_adj_rows.csv", rows)
    _readers(tmp_path / "reread_02", *listed)
    return returned, reread, second


def test_a_round_that_covers_exactly_its_listed_papers_is_read(tmp_path):
    returned, reread, second = _round_with(tmp_path, ["pmid:3", "pmid:4"], ["pmid:3", "pmid:4"])
    rows, log = rereadmerge.merge_reread(returned, [("reread", reread), ("reread_02", second)])
    assert set(log.loc[log["reread"] == "reread_02", "paper"]) == {"pmid:3", "pmid:4"}


def test_a_round_that_leaves_out_a_listed_paper_is_refused(tmp_path):
    returned, reread, second = _round_with(tmp_path, ["pmid:3", "pmid:4"], ["pmid:3"])
    with pytest.raises(ValueError, match="reread_02.*leaves out papers its readers read.*pmid:4"):
        rereadmerge.merge_reread(returned, [("reread", reread), ("reread_02", second)])


def test_a_round_that_adds_a_paper_its_readers_were_not_given_is_refused(tmp_path):
    returned, reread, second = _round_with(tmp_path, ["pmid:3"], ["pmid:3", "pmid:4"])
    with pytest.raises(ValueError, match="reread_02.*not given.*pmid:4"):
        rereadmerge.merge_reread(returned, [("reread", reread), ("reread_02", second)])


def test_a_round_with_no_list_of_its_papers_is_refused(tmp_path):
    returned, reread, second = _round_with(tmp_path, ["pmid:3"], ["pmid:3"])
    (second.parent.parent / "readers.json").unlink()
    with pytest.raises(ValueError, match="readers.json"):
        rereadmerge.merge_reread(returned, [("reread", reread), ("reread_02", second)])


def test_reconcile_inherits_the_coverage_check_and_so_does_the_runner(tmp_path):
    root = _reconcile_world(tmp_path / "a")
    readers = root / "data_raw" / "extraction" / "reread_02" / "readers.json"
    _readers(readers.parent, "pmid:3", "pmid:2")                            # the readers also read pmid:2, which the adjudicator did not return
    with pytest.raises(ValueError, match="leaves out papers.*pmid:2"):
        rec.read_adjudication(rec._paths(root))
    with pytest.raises(ValueError, match="leaves out papers.*pmid:2"):
        rereadmerge.merge_reread(root.joinpath(*RETURNED), [(n, r) for n, r, _ in rereadmerge.present_rereads(root)])
