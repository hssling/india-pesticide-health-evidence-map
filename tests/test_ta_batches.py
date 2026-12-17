"""Phase 2, Task 4: title-and-abstract batches, the batch index, strict collection and reader agreement."""
import csv
import importlib
import json
import math
from pathlib import Path

import pandas as pd
import pytest

from pem.screen import collect, make_batches, routes

ta = importlib.import_module("04_ta_batches")
ROOT = Path(__file__).resolve().parents[1]
COLUMNS = ["key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources"]


def _pool(root, n=12):
    """A small pool in the two real layouts. Every metadata value is a distinctive token so a leak into a batch shows."""
    rows, raw = [], []
    for i in range(1, n + 1):
        language = ["eng", "hin", "", "und", "fre;eng"][i % 5]
        row = {"key": f"pmid:9{i:03d}", "pmid": f"9{i:03d}", "doi": f"10.9999/doi-{i}", "title": f"Title {i} on exposure",
               "year": f"19{i:02d}", "journal": f"Journal-of-Leak-{i}", "language": language, "pmcid": "",
               "pub_types": "Journal Article", "sources": f"source-leak-{i}"}
        rows.append(row)
        raw.append({**row, "abstract": "" if i % 6 == 0 else f"Abstract {i} " + "w " * 40})
    (root / "data" / "search").mkdir(parents=True)
    (root / "data_raw" / "search").mkdir(parents=True)
    pd.DataFrame(rows, columns=COLUMNS).to_csv(root / "data" / "search" / "records.csv", index=False)
    with open(root / "data_raw" / "search" / "records.jsonl", "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in raw)
    return rows


def _write_decisions(root, rule):
    """Write each batch's decisions into its pass folder as the reader would: rule(pass_number, key) -> (decision, reason)."""
    index = pd.read_csv(root / "data" / "screening" / "batch_index.csv", dtype=str, keep_default_na=False)
    for number in (1, 2):
        folder = root / "data_raw" / "screening" / "decisions" / f"pass{number}"
        folder.mkdir(parents=True, exist_ok=True)
        for batch_file, part in index[index["pass"] == str(number)].groupby("batch_file"):
            with open(folder / (Path(batch_file).stem + ".csv"), "w", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(["id", "decision", "reason"])
                for row in part.itertuples():
                    writer.writerow([row.batch_id, *rule(number, row.key)])


# --- brief tests ---------------------------------------------------------------------------------------------------
def test_a_record_with_no_abstract_still_enters_a_batch():
    assert sum(len(b) for b in make_batches([{"title": "t", "abstract": ""}], "R", 100)) == 1


def _csv(folder, rows):
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "B01.csv", "w", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows([["id", "decision", "reason"], *rows])


def test_collect_refuses_a_pass_that_came_back_short(tmp_path):
    # the safety filter stopping a batch must fail loudly, not shrink the pool
    _csv(tmp_path / "p", [["R0001", "include", ""]])
    with pytest.raises(ValueError, match="missing"):
        collect(tmp_path / "p", expected=["R0001", "R0002"])


def test_routes_sends_a_double_exclusion_naming_poisoning_to_the_adjudicator(tmp_path):
    _csv(tmp_path / "p1", [["R0001", "exclude", "acute_poisoning"]])
    _csv(tmp_path / "p2", [["R0001", "exclude", "review"]])
    assert routes(tmp_path / "p1", tmp_path / "p2", ["R0001"])["R0001"] == "adjudicate"


# --- the batches and the batch index (ruling P-2) -------------------------------------------------------------------
def test_every_record_is_in_exactly_one_batch_per_pass_and_no_batch_id_repeats_within_a_pass(tmp_path):
    rows = _pool(tmp_path)
    index = ta.write_batches(tmp_path, max_chars=300)
    assert list(index.columns) == ["batch_id", "key", "batch_file", "pass"]
    assert index["batch_file"].nunique() > 2 * 1                      # the small limit really split the pool
    for number in ("1", "2"):
        part = index[index["pass"] == number]
        assert sorted(part["key"]) == sorted(r["key"] for r in rows)    # every record, once
        assert part["batch_id"].is_unique and part["key"].is_unique
    one, two = (index[index["pass"] == n].set_index("batch_id")["key"] for n in ("1", "2"))
    assert one.to_dict() == two.to_dict()                              # one id names one record in both passes
    on_disk = pd.read_csv(tmp_path / "data" / "screening" / "batch_index.csv", dtype=str, keep_default_na=False)
    assert on_disk.equals(index.astype(str))


def test_a_batch_file_carries_only_the_id_the_title_and_the_abstract(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    for number in (1, 2):
        text = "\n".join(p.read_text(encoding="utf-8") for p in
                         (tmp_path / "data_raw" / "screening" / "batches" / f"pass{number}").glob("*.txt"))
        for leak in ("pmid:", "9001", "10.9999", "Journal-of-Leak", "source-leak", "1901", "fre;eng", "Journal Article"):
            assert leak not in text, leak
        assert "### R0001" in text and "T: Title 1 on exposure" in text and "A: Abstract 1 " in text
        assert "(no abstract)" in text                                  # a title-only record is shown as such, not dropped


def test_the_two_pass_folders_hold_the_same_records_and_no_decisions(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    base = tmp_path / "data_raw" / "screening" / "batches"
    one, two = sorted(p.name for p in (base / "pass1").iterdir()), sorted(p.name for p in (base / "pass2").iterdir())
    assert one and all(name.endswith(".txt") for name in one + two)                # no csv: nothing a reader decided

    def ids(folder):
        return sorted(line for p in folder.glob("*.txt") for line in p.read_text(encoding="utf-8").splitlines()
                      if line.startswith("### "))
    assert ids(base / "pass1") == ids(base / "pass2") and len(ids(base / "pass1")) == 12


def test_pass_2_has_its_own_batch_order_but_the_same_ids_for_the_same_records(tmp_path):
    rows = _pool(tmp_path)
    index = ta.write_batches(tmp_path, max_chars=400)
    one, two = index[index["pass"] == "1"], index[index["pass"] == "2"]
    assert list(one["batch_id"]) != list(two["batch_id"])                          # a different order of the pool
    assert list(one["batch_file"]) != list(two["batch_file"])                      # so different batch contents
    assert one.set_index("batch_id")["key"].to_dict() == two.set_index("batch_id")["key"].to_dict()
    assert sorted(two["key"]) == sorted(r["key"] for r in rows) and two["key"].is_unique
    assert ta.PASS_SEEDS[1] != ta.PASS_SEEDS[2]                                    # the two seeds are recorded in the module


def test_the_batch_index_holds_no_title_or_abstract_so_it_can_be_committed(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    text = (tmp_path / "data" / "screening" / "batch_index.csv").read_text(encoding="utf-8")
    assert "Abstract" not in text and "Title" not in text


def test_the_order_is_fixed_and_repeatable(tmp_path):
    _pool(tmp_path)
    first = ta.write_batches(tmp_path, max_chars=400).copy()
    second = ta.write_batches(tmp_path, max_chars=400)
    assert first.equals(second)


def test_writing_batches_again_is_refused_once_a_reader_has_returned_decisions(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _write_decisions(tmp_path, lambda n, key: ("include", ""))
    with pytest.raises(RuntimeError, match="decisions"):
        ta.write_batches(tmp_path, max_chars=200)


def test_the_pool_table_and_the_abstract_file_must_list_the_same_records(tmp_path):
    _pool(tmp_path)
    jsonl = tmp_path / "data_raw" / "search" / "records.jsonl"
    jsonl.write_text("".join(jsonl.read_text(encoding="utf-8").splitlines(True)[:-1]), encoding="utf-8")
    with pytest.raises(RuntimeError, match="disagree"):
        ta.write_batches(tmp_path, max_chars=400)
    assert not (tmp_path / "data" / "screening").exists()               # nothing written


# --- collection -----------------------------------------------------------------------------------------------------
def _run_collect(tmp_path, rule):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _write_decisions(tmp_path, rule)
    return ta.collect_passes(tmp_path)


def test_collect_writes_routes_kept_and_agreement(tmp_path):
    def rule(number, key):
        i = int(key[-3:])
        if i == 1:
            return ("exclude", "acute_poisoning") if number == 1 else ("exclude", "review")   # -> adjudicate
        if i == 2:
            return ("include", "") if number == 1 else ("exclude", "review")                  # -> full_text
        return ("exclude", "review")                                                           # -> exclude
    summary = _run_collect(tmp_path, rule)
    routes_ = pd.read_csv(tmp_path / "data" / "screening" / "ta_routes.csv", dtype=str, keep_default_na=False)
    by_key = routes_.set_index("key")
    assert len(routes_) == 12 and by_key.loc["pmid:9001", "route"] == "adjudicate"
    assert by_key.loc["pmid:9002", "route"] == "full_text" and by_key.loc["pmid:9003", "route"] == "exclude"
    assert {"key", "batch_id", "pass1", "pass2", "reason1", "reason2", "route", "language_status", "no_abstract"} <= set(routes_)
    assert by_key.loc["pmid:9001", "reason1"] == "acute_poisoning"
    kept = pd.read_csv(tmp_path / "data" / "screening" / "ta_kept.csv", dtype=str, keep_default_na=False)
    assert sorted(kept["key"]) == ["pmid:9001", "pmid:9002"]               # an adjudication is not a silent drop
    agree = pd.read_csv(tmp_path / "outputs" / "agreement.csv", dtype=str, keep_default_na=False)
    assert list(agree.columns) == ["stage", "n", "percent", "kappa"] and agree.loc[0, "n"] == "12"
    assert float(agree.loc[0, "percent"]) == pytest.approx(100 * 11 / 12)   # the readers differ only on record 2
    assert summary["routes"] == {"adjudicate": 1, "exclude": 10, "full_text": 1}


def test_language_is_reported_apart_at_this_stage_and_never_decides_a_route(tmp_path):
    _run_collect(tmp_path, lambda n, key: ("exclude", "review"))
    routes_ = pd.read_csv(tmp_path / "data" / "screening" / "ta_routes.csv", dtype=str, keep_default_na=False)
    status = routes_.set_index("key")["language_status"]
    # the fixture's language is [eng, hin, "", und, "fre;eng"][i % 5]
    assert status["pmid:9001"] == "non_english" and status["pmid:9002"] == "language_unknown"
    assert status["pmid:9003"] == "language_unknown" and status["pmid:9004"] == "english" and status["pmid:9005"] == "english"
    assert (routes_["route"] == "exclude").all()         # a non-English record is routed on the decision, like any other


def test_no_abstract_is_recorded_for_the_title_only_records(tmp_path):
    _run_collect(tmp_path, lambda n, key: ("include", ""))
    routes_ = pd.read_csv(tmp_path / "data" / "screening" / "ta_routes.csv", dtype=str, keep_default_na=False)
    assert routes_.set_index("key").loc[["pmid:9006", "pmid:9012", "pmid:9001"], "no_abstract"].tolist() == ["yes", "yes", "no"]


def test_a_short_pass_stops_the_run_naming_the_batch_and_the_missing_ids_and_writes_nothing(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _write_decisions(tmp_path, lambda n, key: ("include", ""))
    victim = tmp_path / "data_raw" / "screening" / "decisions" / "pass2" / "B02.csv"
    lines = victim.read_text(encoding="utf-8").splitlines()
    dropped = [line.split(",")[0] for line in lines[-2:]]                # the safety filter cut the batch short
    victim.write_text("\n".join(lines[:-2]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError) as caught:
        ta.collect_passes(tmp_path)
    message = str(caught.value)
    assert "missing" in message and "pass 2" in message and "B02" in message
    assert all(i in message for i in dropped)
    assert "--pass 2 --only" in message and "--max-chars" in message          # the fallback named by the plan
    assert not (tmp_path / "data" / "screening" / "ta_routes.csv").exists()
    assert not (tmp_path / "data" / "screening" / "ta_kept.csv").exists()
    assert not (tmp_path / "outputs" / "agreement.csv").exists()


def test_a_batch_whose_decisions_never_came_back_is_named_too(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _write_decisions(tmp_path, lambda n, key: ("include", ""))
    (tmp_path / "data_raw" / "screening" / "decisions" / "pass1" / "B01.csv").unlink()
    with pytest.raises(ValueError, match=r"pass 1.*B01"):
        ta.collect_passes(tmp_path)


def test_collect_refuses_when_the_pool_changed_after_the_batches_were_made(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _write_decisions(tmp_path, lambda n, key: ("include", ""))
    table = tmp_path / "data" / "search" / "records.csv"
    frame = pd.read_csv(table, dtype=str, keep_default_na=False)
    frame.iloc[:-1].to_csv(table, index=False)                          # a record leaves the pool, in both pool files
    jsonl = tmp_path / "data_raw" / "search" / "records.jsonl"
    jsonl.write_text("".join(jsonl.read_text(encoding="utf-8").splitlines(True)[:-1]), encoding="utf-8")
    with pytest.raises(ValueError, match="batch index"):
        ta.collect_passes(tmp_path)


def test_a_pass_that_used_a_reason_outside_the_codes_is_refused_by_collect(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _write_decisions(tmp_path, lambda n, key: ("exclude", "not in english") if n == 1 else ("include", ""))
    with pytest.raises(ValueError, match="codes"):
        ta.collect_passes(tmp_path)
    assert not (tmp_path / "outputs" / "agreement.csv").exists()


def test_main_turns_a_collection_failure_into_a_clear_exit(tmp_path, monkeypatch, capsys):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    monkeypatch.setattr(ta, "ROOT", tmp_path)
    with pytest.raises(SystemExit) as caught:
        ta.main(["collect"])
    assert "nothing was written" in str(caught.value)


def test_the_agreement_file_gives_a_kappa_the_paper_can_quote(tmp_path):
    _run_collect(tmp_path, lambda n, key: ("include", "") if int(key[-3:]) % 2 == 0 and n == 1 or int(key[-3:]) % 3 == 0
                 else ("exclude", "review"))
    row = pd.read_csv(tmp_path / "outputs" / "agreement.csv").iloc[0]
    assert row["stage"] == "title_abstract" and row["n"] == 12 and not math.isnan(row["kappa"]) and -1 <= row["kappa"] <= 1


# --- the real pool ---------------------------------------------------------------------------------------------------
@pytest.mark.skipif(not (ROOT / "data" / "screening" / "batch_index.csv").exists(), reason="the batches have not been written")
def test_the_committed_batch_index_covers_the_whole_pool_once_per_pass():
    pool = pd.read_csv(ROOT / "data" / "search" / "records.csv", dtype=str, keep_default_na=False)
    index = pd.read_csv(ROOT / "data" / "screening" / "batch_index.csv", dtype=str, keep_default_na=False)
    assert list(index.columns) == ["batch_id", "key", "batch_file", "pass"]
    for number in ("1", "2"):
        part = index[index["pass"] == number]
        assert len(part) == len(pool) and sorted(part["key"]) == sorted(pool["key"]) and part["batch_id"].is_unique


# --- fix round 1 -----------------------------------------------------------------------------------------------------
def _decide_all(root, rule, skip=()):
    """Write decisions for every record of both passes, by id, into one file per batch file name (skip: names to omit)."""
    index = pd.read_csv(root / "data" / "screening" / "batch_index.csv", dtype=str, keep_default_na=False)
    for number in ("1", "2"):
        folder = root / "data_raw" / "screening" / "decisions" / f"pass{number}"
        folder.mkdir(parents=True, exist_ok=True)
        for batch_file, part in index[index["pass"] == number].groupby("batch_file"):
            if (number, batch_file) in skip:
                continue
            with open(folder / (Path(batch_file).stem + ".csv"), "w", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(["id", "decision", "reason"])
                for row in part.itertuples():
                    writer.writerow([row.batch_id, *rule(int(number), row.key)])


def _index(root):
    return pd.read_csv(root / "data" / "screening" / "batch_index.csv", dtype=str, keep_default_na=False)


# A: re-split exactly one batch
def test_only_re_splits_one_batch_of_one_pass_and_leaves_everything_else_alone(tmp_path):
    _pool(tmp_path)
    before = ta.write_batches(tmp_path, max_chars=400)
    base = tmp_path / "data_raw" / "screening" / "batches"
    target = before[(before["pass"] == "2")]["batch_file"].iloc[0]                       # the first batch of pass 2
    stem = Path(target).stem
    others = {p: p.read_bytes() for p in base.glob("pass*/*.txt") if not (p.parent.name == "pass2" and p.name == target)}
    ids = list(before[(before["pass"] == "2") & (before["batch_file"] == target)]["batch_id"])
    after = ta.split_batch(tmp_path, 2, stem, max_chars=200)
    new_files = [f for f in after[after["pass"] == "2"]["batch_file"].unique() if f.startswith(stem)]
    assert len(new_files) >= 2 and all(f.startswith(stem) and f[len(stem):-4].isalpha() for f in new_files)   # B01a, B01b...
    assert not (base / "pass2" / target).exists() and all((base / "pass2" / f).exists() for f in new_files)
    assert {p: p.read_bytes() for p in others} == others                                  # every other batch file untouched
    assert sorted(after[after["batch_file"].isin(new_files)]["batch_id"]) == sorted(ids)  # same ids, none lost or doubled
    keep = lambda frame: frame[~frame["batch_file"].isin([target, *new_files])].reset_index(drop=True)  # noqa: E731
    assert keep(before).equals(keep(after))                                               # the rest of the index is identical
    on_disk = _index(tmp_path)
    assert on_disk.equals(after.astype(str))
    text = "".join((base / "pass2" / f).read_text(encoding="utf-8") for f in new_files)
    assert all(f"### {i}" in text for i in ids) and "Journal-of-Leak" not in text


def test_a_batch_that_was_re_split_is_collected_by_id(tmp_path):
    _pool(tmp_path)
    before = ta.write_batches(tmp_path, max_chars=400)
    target = before[before["pass"] == "1"]["batch_file"].iloc[1]
    after = ta.split_batch(tmp_path, 1, Path(target).stem, max_chars=150)
    _decide_all(tmp_path, lambda n, key: ("include", ""))                                  # one file per (new) batch name
    folder = tmp_path / "data_raw" / "screening" / "decisions" / "pass1"
    assert not (folder / (Path(target).stem + ".csv")).exists() and (folder / (Path(target).stem + "a.csv")).exists()
    summary = ta.collect_passes(tmp_path)
    assert summary["agreement"]["n"] == 12 and summary["routes"] == {"full_text": 12}
    assert len(after[after["pass"] == "1"]) == 12


def test_only_defaults_to_half_the_batch_and_refuses_what_cannot_be_split(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=100_000)                                          # one batch of all 12 per pass
    after = ta.split_batch(tmp_path, 1, "B01")
    assert after[after["pass"] == "1"]["batch_file"].nunique() >= 2
    with pytest.raises(RuntimeError, match="cannot be split"):
        ta.split_batch(tmp_path, 1, "B01a", max_chars=10_000_000)                          # everything fits one batch


def test_only_refuses_a_batch_that_already_has_decisions_and_an_unknown_batch(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _decide_all(tmp_path, lambda n, key: ("include", ""))
    folder = tmp_path / "data_raw" / "screening" / "decisions" / "pass1"
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    with pytest.raises(RuntimeError, match="B01.csv"):                                     # names the file to move aside
        ta.split_batch(tmp_path, 1, "B01", max_chars=100)
    with pytest.raises(ValueError, match="no batch"):
        ta.split_batch(tmp_path, 1, "B99")
    assert before == {p.name: p.read_bytes() for p in folder.iterdir()}                    # decisions never touched


def test_a_short_batch_can_be_re_split_and_then_finished(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _decide_all(tmp_path, lambda n, key: ("include", ""), skip={("2", "B02.txt")})         # the filter stopped B02 of pass 2
    with pytest.raises(ValueError, match="B02"):
        ta.collect_passes(tmp_path)
    ta.split_batch(tmp_path, 2, "B02", max_chars=100)
    ids = _index(tmp_path)
    redo = ids[(ids["pass"] == "2") & ids["batch_file"].str.startswith("B02")]
    for name, part in redo.groupby("batch_file"):
        (tmp_path / "data_raw" / "screening" / "decisions" / "pass2" / (Path(name).stem + ".csv")).write_text(
            "id,decision,reason\n" + "".join(f"{i},include,\n" for i in part["batch_id"]), encoding="utf-8")
    assert ta.collect_passes(tmp_path)["agreement"]["n"] == 12


def test_main_runs_only_with_a_pass(tmp_path, monkeypatch):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    monkeypatch.setattr(ta, "ROOT", tmp_path)
    with pytest.raises(SystemExit):
        ta.main(["--only", "B01"])                                                         # which pass? batches differ
    ta.main(["--pass", "1", "--only", "B01", "--max-chars", "100"])
    assert any(n.startswith("B01a") for n in _index(tmp_path)["batch_file"])


# B: duplicate_text must name a record that survives
def test_a_duplicate_citing_a_record_that_is_kept_is_an_ordinary_exclusion():
    where = {"R0001": "exclude", "R0002": "full_text"}
    fixed, changed = ta.resolve_duplicate_routes(where, {"R0001": ("exclude", "duplicate_text R0002"), "R0002": ("include", "")},
                                                 {"R0001": ("exclude", "duplicate_text: R0002"), "R0002": ("include", "")})
    assert fixed == where and changed == set()


def test_two_records_citing_each_other_as_duplicates_are_adjudicated_not_dropped():
    where = {"R0001": "exclude", "R0002": "exclude"}
    both = {"R0001": ("exclude", "duplicate_text R0002"), "R0002": ("exclude", "duplicate_text R0001")}
    fixed, changed = ta.resolve_duplicate_routes(where, both, both)
    assert fixed == {"R0001": "adjudicate", "R0002": "adjudicate"} and changed == {"R0001", "R0002"}


def test_a_duplicate_citing_an_id_that_does_not_exist_or_itself_is_adjudicated():
    where = {"R0001": "exclude", "R0002": "exclude", "R0003": "full_text"}
    reasons = {"R0001": ("exclude", "duplicate_text R9999"), "R0002": ("exclude", "duplicate_text"),
               "R0003": ("include", "")}
    fixed, _ = ta.resolve_duplicate_routes(where, reasons, reasons)
    assert fixed["R0001"] == "adjudicate" and fixed["R0002"] == "adjudicate"          # dangling id, and no id at all
    self_cite = {"R0001": ("exclude", "duplicate_text R0001")}
    assert ta.resolve_duplicate_routes({"R0001": "exclude"}, self_cite, self_cite)[0] == {"R0001": "adjudicate"}


def test_a_duplicate_citing_a_record_that_is_itself_excluded_is_adjudicated():
    where = {"R0001": "exclude", "R0002": "exclude"}
    r1 = {"R0001": ("exclude", "duplicate_text R0002"), "R0002": ("exclude", "review")}
    fixed, changed = ta.resolve_duplicate_routes(where, r1, r1)
    assert fixed == {"R0001": "adjudicate", "R0002": "exclude"} and changed == {"R0001"}   # R0002 stays a plain exclusion


def test_one_pass_calling_it_a_duplicate_without_a_survivor_is_enough_to_adjudicate():
    where = {"R0001": "exclude", "R0002": "exclude"}
    one = {"R0001": ("exclude", "duplicate_text R0002"), "R0002": ("exclude", "review")}
    two = {"R0001": ("exclude", "review"), "R0002": ("exclude", "review")}
    assert ta.resolve_duplicate_routes(where, one, two)[0]["R0001"] == "adjudicate"


def test_a_record_not_excluded_is_never_touched_by_the_duplicate_rule():
    where = {"R0001": "full_text", "R0002": "adjudicate"}
    reasons = {"R0001": ("include", ""), "R0002": ("exclude", "acute_poisoning")}
    assert ta.resolve_duplicate_routes(where, reasons, reasons) == (where, set())


def test_collect_does_not_drop_a_study_that_two_records_call_each_others_duplicate(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    index = _index(tmp_path)
    id_of = index[index["pass"] == "1"].set_index("key")["batch_id"].to_dict()
    a, b = id_of["pmid:9001"], id_of["pmid:9002"]

    def rule(number, key):
        if key == "pmid:9001":
            return ("exclude", f"duplicate_text {b}")
        if key == "pmid:9002":
            return ("exclude", f"duplicate_text {a}")
        return ("exclude", "review")
    _decide_all(tmp_path, rule)
    summary = ta.collect_passes(tmp_path)
    routes_ = pd.read_csv(tmp_path / "data" / "screening" / "ta_routes.csv", dtype=str, keep_default_na=False).set_index("key")
    assert routes_.loc["pmid:9001", "route"] == routes_.loc["pmid:9002", "route"] == "adjudicate"
    assert routes_.loc["pmid:9001", "route_note"] == "duplicate_text_without_a_kept_record"
    assert routes_.loc["pmid:9003", "route_note"] == "" and summary["routes"] == {"adjudicate": 2, "exclude": 10}
    kept = pd.read_csv(tmp_path / "data" / "screening" / "ta_kept.csv", dtype=str, keep_default_na=False)
    assert sorted(kept["key"]) == ["pmid:9001", "pmid:9002"]


def test_collect_keeps_the_ordinary_duplicate_exclusion(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    id_of = _index(tmp_path).query("`pass` == '1'").set_index("key")["batch_id"].to_dict()

    def rule(number, key):
        if key == "pmid:9001":
            return ("exclude", f"duplicate_text {id_of['pmid:9002']}")
        return ("include", "") if key == "pmid:9002" else ("exclude", "review")
    _decide_all(tmp_path, rule)
    ta.collect_passes(tmp_path)
    routes_ = pd.read_csv(tmp_path / "data" / "screening" / "ta_routes.csv", dtype=str, keep_default_na=False).set_index("key")
    assert routes_.loc["pmid:9001", "route"] == "exclude" and routes_.loc["pmid:9002", "route"] == "full_text"


# D: damaged and short passes
def test_a_decision_file_cut_off_mid_row_fails_naming_the_pass_the_batch_and_the_row(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _decide_all(tmp_path, lambda n, key: ("include", ""))
    victim = tmp_path / "data_raw" / "screening" / "decisions" / "pass1" / "B01.csv"
    lines = victim.read_text(encoding="utf-8").splitlines()
    cut = lines[-1].split(",")[0]
    victim.write_text("\n".join(lines[:-1] + [cut]), encoding="utf-8")                      # "R0007" and nothing after it
    with pytest.raises(ValueError) as caught:
        ta.collect_passes(tmp_path)
    assert not isinstance(caught.value, AttributeError)
    message = str(caught.value)
    assert "pass 1" in message and "B01" in message and cut in message and f"line {len(lines)}" in message
    assert not (tmp_path / "data" / "screening" / "ta_routes.csv").exists()


def test_every_short_pass_is_reported_in_one_message(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _decide_all(tmp_path, lambda n, key: ("include", ""), skip={("1", "B01.txt"), ("2", "B02.txt")})
    with pytest.raises(ValueError) as caught:
        ta.collect_passes(tmp_path)
    message = str(caught.value)
    assert "pass 1 is missing" in message and "B01" in message and "pass 2 is missing" in message and "B02" in message


def test_a_cut_row_in_one_pass_and_a_short_batch_in_the_other_are_both_reported(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _decide_all(tmp_path, lambda n, key: ("include", ""), skip={("2", "B02.txt")})
    victim = tmp_path / "data_raw" / "screening" / "decisions" / "pass1" / "B01.csv"
    victim.write_text(victim.read_text(encoding="utf-8").rstrip("\n").rsplit(",", 2)[0] + "\n", encoding="utf-8")
    with pytest.raises(ValueError) as caught:
        ta.collect_passes(tmp_path)
    assert "pass 1" in str(caught.value) and "pass 2 is missing" in str(caught.value)


def test_an_undefined_kappa_is_written_so_it_reads_back(tmp_path):
    _run_collect(tmp_path, lambda n, key: ("include", ""))                                  # one category throughout
    path = tmp_path / "outputs" / "agreement.csv"
    cell = pd.read_csv(path, dtype=str, keep_default_na=False).loc[0, "kappa"]
    assert cell != "" and math.isnan(float(cell))                                           # float() reads it back
    assert math.isnan(pd.read_csv(path).loc[0, "kappa"])                                   # and so does a default read
    assert float(pd.read_csv(path, dtype=str, keep_default_na=False).loc[0, "percent"]) == 100.0


# --- fix round 2 -----------------------------------------------------------------------------------------------------
def test_one_command_is_given_for_every_short_or_cut_off_batch_across_both_passes(tmp_path):
    _pool(tmp_path)
    index = ta.write_batches(tmp_path, max_chars=300)
    files = {n: sorted(index[index["pass"] == n]["batch_file"].unique()) for n in ("1", "2")}
    assert len(files["1"]) >= 4
    skip = {("1", files["1"][0]), ("1", files["1"][1]), ("2", files["2"][2])}                # three batches never came back
    _decide_all(tmp_path, lambda n, key: ("include", ""), skip=skip)
    cut = tmp_path / "data_raw" / "screening" / "decisions" / "pass2" / (Path(files["2"][3]).stem + ".csv")  # one cut mid-row
    lines = cut.read_text(encoding="utf-8").splitlines()
    cut.write_text("\n".join(lines[:-1] + [lines[-1].split(",")[0]]), encoding="utf-8")
    with pytest.raises(ValueError) as caught:
        ta.collect_passes(tmp_path)
    message = str(caught.value)
    wanted = {(1, Path(files["1"][0]).stem), (1, Path(files["1"][1]).stem), (2, Path(files["2"][2]).stem),
              (2, Path(files["2"][3]).stem)}
    for number, stem in wanted:
        assert f"--pass {number} --only {stem}" in message, (number, stem)
    assert message.count("--pass ") == len(wanted)                                          # one each, none invented
    assert "N --only" not in message and "B07" not in message                               # no placeholder example


def test_a_pass_whose_only_problem_is_a_cut_off_row_gets_its_own_command(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _decide_all(tmp_path, lambda n, key: ("include", ""))
    victim = tmp_path / "data_raw" / "screening" / "decisions" / "pass2" / "B02.csv"
    lines = victim.read_text(encoding="utf-8").splitlines()
    victim.write_text("\n".join(lines[:-1] + [lines[-1].split(",")[0]]), encoding="utf-8")
    with pytest.raises(ValueError) as caught:
        ta.collect_passes(tmp_path)
    assert "--pass 2 --only B02" in str(caught.value) and str(caught.value).count("--pass ") == 1


def test_a_duplicate_reason_must_cite_only_records_that_go_on():
    where = {"R0001": "exclude", "R0002": "full_text", "R0003": "exclude"}
    for reason in ("duplicate_text R0002 R9999",         # a kept id and a dangling one
                   "duplicate_text R0002, R0003",         # a kept id and an excluded one
                   "duplicate_text R0002 R0001"):         # a kept id and itself
        reasons = {"R0001": ("exclude", reason), "R0002": ("include", ""), "R0003": ("exclude", "review")}
        fixed, changed = ta.resolve_duplicate_routes(where, reasons, reasons)
        assert fixed["R0001"] == "adjudicate" and changed == {"R0001"}, reason
    ok = {"R0001": ("exclude", "duplicate_text R0002 and R0004"), "R0002": ("include", ""), "R0003": ("exclude", "review")}
    assert ta.resolve_duplicate_routes({**where, "R0004": "adjudicate"}, ok, ok)[0]["R0001"] == "exclude"   # every id kept


# --- DEV-4: the reader's word `no_pesticide_exposure`, carried as a note on a frozen code ------------------------------
ALIASED = "out_of_scope_outcome: no_pesticide_exposure"


def _hashes(root):
    import hashlib
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((root / "data_raw" / "screening").rglob("*.csv")) if "decisions_normalised" not in p.parts}


def _alias_rule(number, key):
    """Pass 2 uses the out-of-vocabulary word on records 3 and 7; pass 1 excludes them with a frozen code."""
    i = int(key[-3:])
    if i in (3, 7):
        return ("exclude", "out_of_scope_outcome") if number == 1 else ("exclude", "no_pesticide_exposure")
    return ("exclude", "review")


def test_a_pass_that_used_no_pesticide_exposure_collects_and_the_reason_is_the_normalised_string(tmp_path):
    _run_collect(tmp_path, _alias_rule)
    by_key = pd.read_csv(tmp_path / "data" / "screening" / "ta_routes.csv", dtype=str, keep_default_na=False).set_index("key")
    for key in ("pmid:9003", "pmid:9007"):
        assert by_key.loc[key, "reason2"] == ALIASED and by_key.loc[key, "reason1"] == "out_of_scope_outcome"
    assert by_key.loc["pmid:9001", "reason2"] == "review"            # every other reason is untouched


def test_collect_leaves_the_readers_own_decision_files_byte_identical(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _write_decisions(tmp_path, _alias_rule)
    before = _hashes(tmp_path)
    ta.collect_passes(tmp_path)
    assert before and _hashes(tmp_path) == before
    copy = (tmp_path / "data_raw" / "screening" / "decisions_normalised" / "pass2")
    text = "".join(p.read_text(encoding="utf-8") for p in sorted(copy.glob("*.csv")))
    assert text.count(ALIASED) == 2 and "," + "no_pesticide_exposure" not in text.replace(ALIASED, "")


def test_the_normalised_copy_differs_from_the_original_only_in_the_aliased_reasons(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _write_decisions(tmp_path, _alias_rule)
    ta.collect_passes(tmp_path)
    for number in (1, 2):
        for original in sorted((tmp_path / "data_raw" / "screening" / "decisions" / f"pass{number}").glob("*.csv")):
            copy = tmp_path / "data_raw" / "screening" / "decisions_normalised" / f"pass{number}" / original.name
            assert copy.read_bytes() == original.read_bytes().replace(b"no_pesticide_exposure", ALIASED.encode())


def test_a_reason_outside_the_codes_and_the_alias_map_still_raises_naming_the_file_and_the_id(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _write_decisions(tmp_path, lambda n, key: ("exclude", "no_such_exposure") if (n == 2 and key.endswith("003"))
                     else ("exclude", "review"))
    with pytest.raises(ValueError, match=r"pass 2: B\d+\.csv R\d+: the reason 'no_such_exposure'"):
        ta.collect_passes(tmp_path)
    assert not (tmp_path / "data" / "screening" / "ta_routes.csv").exists()


def test_the_alias_map_holds_only_the_one_logged_word():
    assert ta.REASON_ALIASES == {"no_pesticide_exposure": ALIASED}


def test_the_alias_changes_neither_the_decision_nor_the_route(tmp_path):
    def with_word(number, key):
        return _alias_rule(number, key)

    def with_carrier(number, key):                      # the same readers, the reason already carried on the frozen code
        decision, reason = _alias_rule(number, key)
        return decision, ALIASED if reason == "no_pesticide_exposure" else reason
    first, second = tmp_path / "a", tmp_path / "b"
    first.mkdir(), second.mkdir()
    _run_collect(first, with_word)
    _run_collect(second, with_carrier)
    one = pd.read_csv(first / "data" / "screening" / "ta_routes.csv", dtype=str, keep_default_na=False)
    two = pd.read_csv(second / "data" / "screening" / "ta_routes.csv", dtype=str, keep_default_na=False)
    pd.testing.assert_frame_equal(one, two)
    assert set(one.loc[one["key"].isin(["pmid:9003", "pmid:9007"]), "pass2"]) == {"exclude"}
    assert set(one.loc[one["key"].isin(["pmid:9003", "pmid:9007"]), "route"]) == {"exclude"}


def test_the_summary_reports_how_many_aliases_were_applied_and_zero_as_zero(tmp_path, monkeypatch, capsys):
    summary = _run_collect(tmp_path, _alias_rule)
    assert summary["aliases"] == {"applied": 2, "by_word": {"no_pesticide_exposure": 2}}
    monkeypatch.setattr(ta, "ROOT", tmp_path)
    ta.main(["collect"])
    assert "reason aliases applied 2 {'no_pesticide_exposure': 2}" in capsys.readouterr().out
    clean = tmp_path / "clean"
    clean.mkdir()
    assert _run_collect(clean, lambda n, key: ("exclude", "review"))["aliases"] == {"applied": 0, "by_word": {}}
    monkeypatch.setattr(ta, "ROOT", clean)
    ta.main(["collect"])
    assert "reason aliases applied 0 {}" in capsys.readouterr().out


# --- one home for the decisions: data_raw/screening/decisions/passN, no fallback ----------------------------------------
def test_decisions_beside_the_batch_files_are_not_read(tmp_path):
    import shutil
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _write_decisions(tmp_path, lambda n, key: ("include", ""))
    shutil.rmtree(tmp_path / "data_raw" / "screening" / "decisions" / "pass1")
    for csv_file in (tmp_path / "data_raw" / "screening" / "decisions" / "pass2").glob("*.csv"):    # a stray copy in the batch folder
        shutil.copy(csv_file, tmp_path / "data_raw" / "screening" / "batches" / "pass1" / csv_file.name)
    with pytest.raises(ValueError, match=r"decisions[\\/]pass1"):
        ta.collect_passes(tmp_path)


def test_a_decisions_folder_without_any_csv_is_refused_naming_the_folder(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _write_decisions(tmp_path, lambda n, key: ("include", ""))
    for csv_file in (tmp_path / "data_raw" / "screening" / "decisions" / "pass2").glob("*.csv"):
        csv_file.unlink()
    with pytest.raises(ValueError, match=r"decisions[\\/]pass2"):
        ta.collect_passes(tmp_path)
    assert not (tmp_path / "data" / "screening" / "ta_routes.csv").exists()


def test_writing_batches_is_refused_when_only_the_decisions_folder_holds_a_decision(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    folder = tmp_path / "data_raw" / "screening" / "decisions" / "pass1"
    folder.mkdir(parents=True)
    (folder / "B01.csv").write_text("id,decision,reason\nR0001,include,\n", encoding="utf-8")
    before = {p: p.read_bytes() for p in (tmp_path / "data_raw" / "screening" / "batches").rglob("*.txt")}
    with pytest.raises(RuntimeError, match=r"decisions already exist"):
        ta.write_batches(tmp_path, max_chars=200)
    assert before == {p: p.read_bytes() for p in (tmp_path / "data_raw" / "screening" / "batches").rglob("*.txt")}


def test_splitting_a_batch_is_refused_when_its_own_decision_csv_exists_in_the_decisions_folder(tmp_path):
    _pool(tmp_path)
    index = ta.write_batches(tmp_path, max_chars=400)
    name, other = index[index["pass"] == "1"]["batch_file"].unique()[:2]
    ids = list(index[(index["pass"] == "1") & (index["batch_file"] == name)]["batch_id"])
    folder = tmp_path / "data_raw" / "screening" / "decisions" / "pass1"
    folder.mkdir(parents=True)
    (folder / (Path(name).stem + ".csv")).write_text("id,decision,reason\n" + "".join(f"{i},include,\n" for i in ids), encoding="utf-8")
    with pytest.raises(RuntimeError, match=Path(name).stem + r"\.csv"):
        ta.split_batch(tmp_path, 1, Path(name).stem, max_chars=100)
    assert (tmp_path / "data_raw" / "screening" / "batches" / "pass1" / name).exists()    # nothing was changed
    ta.split_batch(tmp_path, 1, Path(other).stem, max_chars=100)                           # a batch with no decision still splits


# --- the poisoning adjudication is applied by collect ---------------------------------------------------------------
def _adj_rule(number, key):
    """Records 1 and 4 are a poisoning exclusion by pass 1 and another reason by pass 2 (route adjudicate); 2 is kept."""
    i = int(key[-3:])
    if i in (1, 4):
        return ("exclude", "acute_poisoning") if number == 1 else ("exclude", "review")
    return ("include", "") if (i == 2 and number == 1) else ("exclude", "review")


def _ids_of(root, *numbers):
    index = pd.read_csv(root / "data" / "screening" / "batch_index.csv", dtype=str, keep_default_na=False)
    part = index[index["pass"] == "1"].set_index("key")["batch_id"]
    return [part[f"pmid:9{n:03d}"] for n in numbers]


def _adjudicate(root, files):
    """files: {"A01.csv": [[id, decision, reason], ...]} written under data_raw/screening/adjudication."""
    folder = root / "data_raw" / "screening" / "adjudication"
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in files.items():
        with open(folder / name, "w", encoding="utf-8", newline="") as fh:
            csv.writer(fh).writerows([["id", "decision", "reason"], *rows])


def _adj_setup(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _write_decisions(tmp_path, _adj_rule)
    return _ids_of(tmp_path, 1, 4)


def test_adjudicated_decisions_are_applied_to_the_routes_and_the_kept_list(tmp_path):
    one, four = _adj_setup(tmp_path)
    _adjudicate(tmp_path, {"A01.csv": [[one, "include", "Repeated occupational exposure, not an acute episode."]],
                           "A02.csv": [[four, "exclude", "acute_poisoning Hospitalised patients with acute ingestion."]]})
    summary = ta.collect_passes(tmp_path)
    routes_ = pd.read_csv(tmp_path / "data" / "screening" / "ta_routes.csv", dtype=str, keep_default_na=False).set_index("batch_id")
    assert routes_.loc[one, "route"] == "full_text" and routes_.loc[four, "route"] == "exclude"
    assert routes_.loc[one, "adjudication_decision"] == "include" and routes_.loc[four, "adjudication_decision"] == "exclude"
    assert routes_.loc[four, "adjudication_reason"].startswith("acute_poisoning Hospitalised")
    assert routes_.loc[one, "reason1"] == "acute_poisoning" and routes_.loc[one, "reason2"] == "review"   # the readers' words stay
    assert (routes_.drop([one, four])["adjudication_decision"] == "").all()
    kept = pd.read_csv(tmp_path / "data" / "screening" / "ta_kept.csv", dtype=str, keep_default_na=False)
    assert sorted(kept["batch_id"]) == sorted([one, *_ids_of(tmp_path, 2)]) and set(kept["route"]) == {"full_text"}
    assert summary["adjudication"] == {"applied": True, "read": 2, "full_text": 1, "exclude": 1, "kept": 2, "still_adjudicate": 0}
    assert summary["routes"] == {"exclude": 11, "full_text": 1} or summary["routes"] == {"exclude": 10, "full_text": 2}


def test_without_an_adjudication_folder_collect_runs_and_says_none_was_applied(tmp_path, monkeypatch, capsys):
    one, four = _adj_setup(tmp_path)
    summary = ta.collect_passes(tmp_path)
    assert summary["adjudication"] == {"applied": False, "read": 0, "full_text": 0, "exclude": 0, "kept": 3, "still_adjudicate": 2}
    kept = pd.read_csv(tmp_path / "data" / "screening" / "ta_kept.csv", dtype=str, keep_default_na=False)
    assert sorted(set(kept["route"])) == ["adjudicate", "full_text"] and len(kept) == 3
    monkeypatch.setattr(ta, "ROOT", tmp_path)
    ta.main(["collect"])
    assert "adjudication: no adjudication folder, none applied; 2 records still routed adjudicate; ta_kept 3" in capsys.readouterr().out


def test_the_summary_prints_the_adjudication_counts(tmp_path, monkeypatch, capsys):
    one, four = _adj_setup(tmp_path)
    _adjudicate(tmp_path, {"A01.csv": [[one, "include", "x"], [four, "exclude", "poisoning_sequelae neuropathy after ingestion"]]})
    monkeypatch.setattr(ta, "ROOT", tmp_path)
    ta.main(["collect"])
    assert "adjudication: read 2, became full_text 1, became exclude 1; ta_kept 2" in capsys.readouterr().out


@pytest.mark.parametrize("label, build, message", [
    ("an id that was not routed adjudicate",
     lambda one, four, other: {"A01.csv": [[one, "include", "x"], [four, "exclude", "acute_poisoning y"], [other, "include", "z"]]},
     "not routed adjudicate"),
    ("an adjudicate id with no row", lambda one, four, other: {"A01.csv": [[one, "include", "x"]]}, "no adjudication"),
    ("the same id in two files",
     lambda one, four, other: {"A01.csv": [[one, "include", "x"], [four, "exclude", "acute_poisoning y"]],
                               "A02.csv": [[one, "include", "x"]]}, "decided twice"),
    ("a decision word that is not include or exclude",
     lambda one, four, other: {"A01.csv": [[one, "maybe", "x"], [four, "exclude", "acute_poisoning y"]]}, "include or exclude"),
    ("an exclusion without a poisoning code",
     lambda one, four, other: {"A01.csv": [[one, "include", "x"], [four, "exclude", "review of poisoning"]]}, "acute_poisoning"),
    ("an exclusion with no reason",
     lambda one, four, other: {"A01.csv": [[one, "include", "x"], [four, "exclude", ""]]}, "acute_poisoning"),
])
def test_an_adjudication_that_cannot_be_applied_cleanly_is_refused_and_nothing_is_written(tmp_path, label, build, message):
    one, four = _adj_setup(tmp_path)
    (other,) = _ids_of(tmp_path, 3)
    _adjudicate(tmp_path, build(one, four, other))
    with pytest.raises(ValueError, match=message):
        ta.collect_passes(tmp_path)
    assert not (tmp_path / "data" / "screening" / "ta_routes.csv").exists()
    assert not (tmp_path / "data" / "screening" / "ta_kept.csv").exists()


def test_an_adjudication_folder_without_a_csv_is_refused_not_skipped(tmp_path):
    _adj_setup(tmp_path)
    (tmp_path / "data_raw" / "screening" / "adjudication").mkdir(parents=True)
    with pytest.raises(ValueError, match="adjudication"):
        ta.collect_passes(tmp_path)


def test_an_adjudication_file_without_the_three_columns_is_refused(tmp_path):
    _adj_setup(tmp_path)
    folder = tmp_path / "data_raw" / "screening" / "adjudication"
    folder.mkdir(parents=True)
    (folder / "A01.csv").write_text("id,verdict\nR0001,include\n", encoding="utf-8")
    with pytest.raises(ValueError, match="columns"):
        ta.collect_passes(tmp_path)


def test_collect_leaves_the_adjudication_files_byte_identical(tmp_path):
    one, four = _adj_setup(tmp_path)
    _adjudicate(tmp_path, {"A01.csv": [[one, "include", "x"], [four, "exclude", "acute_poisoning y"]]})
    path = tmp_path / "data_raw" / "screening" / "adjudication" / "A01.csv"
    before = path.read_bytes()
    ta.collect_passes(tmp_path)
    assert path.read_bytes() == before


# --- the duplicate_text allowance: narrow, checked against the FINAL routes ---------------------------------------------
def _mutual_duplicates(tmp_path, adjudication):
    """Records 1 and 2 cite each other as duplicates (both readers), so the duplicate rule sends both to adjudication."""
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    a, b = _ids_of(tmp_path, 1, 2)
    _decide_all(tmp_path, lambda n, key: ("exclude", f"duplicate_text {b if key.endswith('001') else a}")
                if key[-3:] in ("001", "002") else ("exclude", "review"))
    _adjudicate(tmp_path, {"A01.csv": adjudication(a, b)})
    return a, b


def _routes_of(tmp_path):
    return pd.read_csv(tmp_path / "data" / "screening" / "ta_routes.csv", dtype=str, keep_default_na=False).set_index("batch_id")


def test_two_mutually_citing_duplicates_both_adjudicated_exclude_are_refused_not_dropped(tmp_path):
    _mutual_duplicates(tmp_path, lambda a, b: [[a, "exclude", f"duplicate_text {b}"], [b, "exclude", f"duplicate_text {a}"]])
    with pytest.raises(ValueError, match="duplicate_text"):
        ta.collect_passes(tmp_path)
    assert not (tmp_path / "data" / "screening" / "ta_routes.csv").exists()


def test_an_adjudicated_duplicate_exclusion_citing_a_record_that_goes_on_is_accepted(tmp_path):
    a, b = _mutual_duplicates(tmp_path, lambda a, b: [[a, "exclude", f"duplicate_text {b}"], [b, "include", "x"]])
    ta.collect_passes(tmp_path)
    routes_ = _routes_of(tmp_path)
    assert routes_.loc[a, "route"] == "exclude" and routes_.loc[b, "route"] == "full_text"
    kept = pd.read_csv(tmp_path / "data" / "screening" / "ta_kept.csv", dtype=str, keep_default_na=False)
    assert list(kept["batch_id"]) == [b]


@pytest.mark.parametrize("label, reason", [("cites nothing", lambda a, b: "duplicate_text"),
                                           ("cites an id that does not exist", lambda a, b: "duplicate_text R9999"),
                                           ("cites itself", lambda a, b: f"duplicate_text {a}")])
def test_an_adjudicated_duplicate_exclusion_that_cites_no_record_that_goes_on_is_refused(tmp_path, label, reason):
    _mutual_duplicates(tmp_path, lambda a, b: [[a, "exclude", reason(a, b)], [b, "include", "x"]])
    with pytest.raises(ValueError, match="duplicate_text"):
        ta.collect_passes(tmp_path)


def test_duplicate_text_from_the_adjudicator_is_refused_for_a_record_the_duplicate_rule_did_not_send(tmp_path):
    one, four = _adj_setup(tmp_path)                                # routed adjudicate for poisoning, not as a duplicate
    (kept_one,) = _ids_of(tmp_path, 2)                              # a record that goes on, so the citation itself is fine
    _adjudicate(tmp_path, {"A01.csv": [[one, "include", "x"], [four, "exclude", f"duplicate_text {kept_one}"]]})
    with pytest.raises(ValueError, match="an exclusion must start with"):
        ta.collect_passes(tmp_path)


def test_a_stray_csv_in_the_adjudication_folder_is_not_read(tmp_path):
    one, four = _adj_setup(tmp_path)
    _adjudicate(tmp_path, {"A01.csv": [[one, "include", "x"], [four, "exclude", "acute_poisoning y"]],
                           "scratch.csv": [["R9999", "maybe", "junk"]], "notes_A02.csv": [[one, "include", "again"]]})
    assert ta.collect_passes(tmp_path)["adjudication"]["read"] == 2


def test_an_adjudication_folder_holding_only_a_stray_csv_is_refused(tmp_path):
    _adj_setup(tmp_path)
    _adjudicate(tmp_path, {"scratch.csv": [["R0001", "include", "x"]]})
    with pytest.raises(ValueError, match=r"no A\*\.csv"):
        ta.collect_passes(tmp_path)
