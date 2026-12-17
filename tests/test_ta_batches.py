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
        folder = root / "data_raw" / "screening" / "batches" / f"pass{number}"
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


def test_the_two_pass_folders_hold_the_same_batches_and_no_decisions(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    base = tmp_path / "data_raw" / "screening" / "batches"
    one, two = sorted(p.name for p in (base / "pass1").iterdir()), sorted(p.name for p in (base / "pass2").iterdir())
    assert one == two and one and all(name.endswith(".txt") for name in one)      # no csv: nothing a reader decided
    assert all((base / "pass1" / n).read_text(encoding="utf-8") == (base / "pass2" / n).read_text(encoding="utf-8") for n in one)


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
    victim = tmp_path / "data_raw" / "screening" / "batches" / "pass2" / "B02.csv"
    lines = victim.read_text(encoding="utf-8").splitlines()
    dropped = [line.split(",")[0] for line in lines[-2:]]                # the safety filter cut the batch short
    victim.write_text("\n".join(lines[:-2]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError) as caught:
        ta.collect_passes(tmp_path)
    message = str(caught.value)
    assert "missing" in message and "pass 2" in message and "B02" in message
    assert all(i in message for i in dropped)
    assert "--max-chars" in message                                       # the actionable fallback named by the plan
    assert not (tmp_path / "data" / "screening" / "ta_routes.csv").exists()
    assert not (tmp_path / "data" / "screening" / "ta_kept.csv").exists()
    assert not (tmp_path / "outputs" / "agreement.csv").exists()


def test_a_batch_whose_decisions_never_came_back_is_named_too(tmp_path):
    _pool(tmp_path)
    ta.write_batches(tmp_path, max_chars=400)
    _write_decisions(tmp_path, lambda n, key: ("include", ""))
    (tmp_path / "data_raw" / "screening" / "batches" / "pass1" / "B01.csv").unlink()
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
