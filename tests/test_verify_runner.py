"""Phase 2, Task 10: the verification pass (src/10_verify.py): what is sent, how the verdicts are read, and the comparison by code."""
import importlib
import json
from pathlib import Path

import pandas as pd
import pytest

from pem.check import VERIFY_FIELDS, verify_compare
from test_reconcile_runner import assoc_row, make_root, paper_row, write_csv  # the same scratch repository as the 09 tests

vf = importlib.import_module("10_verify")
rec = importlib.import_module("09_reconcile")


# ---- the brief's tests -----------------------------------------------------------------------------------------------

def frame(estimate):
    return pd.DataFrame([{"record_id": "R1", "estimate": estimate, "ci_low": "1.1", "ci_high": "3.4", "direction": "positive",
                          "effect_measure": "OR"}])


def test_verify_compare_is_exact_on_printed_numbers():
    assert len(verify_compare(frame("1.8"), frame("1.80"))) == 0
    assert len(verify_compare(frame("1.8"), frame("1.83"))) == 1


def verdict(record_id, verdict, field="", extracted="", paper_value="", where="Table 2", paper="P001"):
    return {"record_id": record_id, "paper": paper, "verdict": verdict, "field": field, "extracted": extracted,
            "paper_value": paper_value, "where": where}


def verdicts_of(*rows):
    return pd.DataFrame(rows, columns=vf.VERDICT_COLUMNS)


def sent(*ids):
    """The primary reading that was sent: one row per id, all five fields filled."""
    return pd.DataFrame([{"record_id": i, "paper": "P001", "pesticide_as_named": "DDT", "outcome_text": "leukaemia", "effect_measure": "OR",
                          "estimate": "2.1", "ci_low": "1.1", "ci_high": "3.4", "direction": "positive"} for i in ids], columns=vf.ROWS_COLUMNS)


def test_an_unverifiable_row_goes_to_adjudication_like_a_wrong_one():
    verdicts = verdicts_of(verdict("A", "ok"), verdict("B", "wrong", "estimate", "2.1", "2.4"), verdict("C", "unverifiable"))
    assert set(vf.to_adjudicate(verdicts)["verdict"]) == {"wrong", "unverifiable"}
    assert list(vf.to_adjudicate(verdicts)["record_id"]) == ["B", "C"]


# ---- the verifier's values, compared by code -------------------------------------------------------------------------

def test_an_ok_record_is_the_value_that_was_sent_and_a_wrong_field_takes_the_papers_value():
    primary = sent("A", "B")
    verdicts = verdicts_of(verdict("A", "ok"), verdict("B", "wrong", "estimate", "2.1", "2.4"), verdict("B", "wrong", "direction", "positive", "null"))
    got = vf.verifier_frame(verdicts, primary).set_index("record_id")
    assert list(got.loc["A", list(VERIFY_FIELDS)]) == list(primary.set_index("record_id").loc["A", list(VERIFY_FIELDS)])
    assert (got.loc["B", "estimate"], got.loc["B", "direction"], got.loc["B", "ci_low"]) == ("2.4", "null", "1.1")
    found = verify_compare(primary[["record_id", *VERIFY_FIELDS]], vf.verifier_frame(verdicts, primary))
    assert sorted(zip(found["record_id"], found["field"])) == [("B", "direction"), ("B", "estimate")]


def test_a_record_the_verifier_could_not_verify_is_absent_from_its_frame_and_so_listed_by_the_comparison():
    primary = sent("A", "C")
    verdicts = verdicts_of(verdict("A", "ok"), verdict("C", "unverifiable", where="the text has no Table 3"))
    assert list(vf.verifier_frame(verdicts, primary)["record_id"]) == ["A"]
    corrections, dismissed = vf.disagreements(verdicts, primary)
    assert list(corrections["field"]) == list(VERIFY_FIELDS) and set(corrections["record_id"]) == {"C"}
    assert set(corrections["verifier"]) == {"unverifiable"} and set(corrections["decision"]) == {""}
    assert dismissed == 0


def test_a_wrong_row_whose_two_values_are_the_same_printed_number_is_dismissed_by_the_code():
    primary = sent("B").assign(estimate="1.8")
    verdicts = verdicts_of(verdict("B", "wrong", "estimate", "1.8", "1.80"))
    corrections, dismissed = vf.disagreements(verdicts, primary)
    assert corrections.empty and dismissed == 1
    other = verdicts_of(verdict("B", "wrong", "estimate", "1.8", "1.83"))
    corrections, dismissed = vf.disagreements(other, primary)
    assert list(corrections["field"]) == ["estimate"] and dismissed == 0
    assert (corrections.loc[0, "primary"], corrections.loc[0, "verifier"]) == ("1.8", "1.83")


def test_a_verdict_file_that_is_not_about_the_rows_sent_is_refused():
    primary = sent("A", "B")
    assert vf.check_verdicts(verdicts_of(verdict("A", "ok"), verdict("B", "ok")), primary) == []
    cases = {
        "no verdict": verdicts_of(verdict("A", "ok")),
        "not sent": verdicts_of(verdict("A", "ok"), verdict("B", "ok"), verdict("Z", "ok")),
        "mixes": verdicts_of(verdict("A", "ok"), verdict("A", "wrong", "estimate", "2.1", "9"), verdict("B", "ok")),
        "quotes": verdicts_of(verdict("A", "ok"), verdict("B", "wrong", "estimate", "7.7", "9")),
        "not one of": verdicts_of(verdict("A", "ok"), verdict("B", "wrong", "outcome_text", "leukaemia", "x")),
        "different paper": verdicts_of(verdict("A", "ok"), verdict("B", "ok", paper="P002")),
        "verdict outside": verdicts_of(verdict("A", "ok"), verdict("B", "fine")),
        "same field": verdicts_of(verdict("A", "ok"), verdict("B", "wrong", "estimate", "2.1", "9"), verdict("B", "wrong", "estimate", "2.1", "8")),
        "more than one `ok`": verdicts_of(verdict("A", "ok"), verdict("A", "ok"), verdict("B", "ok")),
    }
    for needle, verdicts in cases.items():
        text = "; ".join(vf.check_verdicts(verdicts, primary))
        assert needle in text, (needle, text)


def test_a_misquoted_value_that_is_the_same_printed_number_is_not_a_misquote():
    primary = sent("A").assign(estimate="2.10")
    assert vf.check_verdicts(verdicts_of(verdict("A", "wrong", "estimate", "2.1", "2.4")), primary) == []


# ---- reading the files -----------------------------------------------------------------------------------------------

def write_verdicts(folder, rows):
    write_csv(Path(folder) / "v.csv", rows, vf.VERDICT_COLUMNS)


def test_the_verdict_files_are_read_strictly(tmp_path):
    with pytest.raises(ValueError, match="no CSV"):
        vf.read_verdicts(tmp_path / "none")
    write_verdicts(tmp_path / "a", [verdict("A", "ok")])
    assert list(vf.read_verdicts(tmp_path / "a")["record_id"]) == ["A"]
    short = [c for c in vf.VERDICT_COLUMNS if c != "where"]
    write_csv(tmp_path / "b" / "v.csv", [{c: "" for c in short}], short)
    with pytest.raises(ValueError, match="header"):
        vf.read_verdicts(tmp_path / "b")


# ---- the repository: what is sent, and collect -----------------------------------------------------------------------

TEXT = "Methods. Sprayers and controls. Results. Odds ratio 2.1 for leukaemia. " * 4


def make_repo(tmp_path):
    """Two included papers, one with its full text and one abstract-only, in a scratch repository that 07 and 09 can both read."""
    agreed = [paper_row("pmid:1"), assoc_row("pmid:1", "DDT"), assoc_row("pmid:1", "endosulfan", "parkinson", estimate=""),
              paper_row("pmid:2", status="abstract_only"), assoc_row("pmid:2", "malathion"),
              paper_row("pmid:3", human="no")]                                         # excluded by the rule: never verified
    root = make_root(tmp_path, agreed=agreed)
    for sub in ("data/screening", "data/fulltext", "data_raw/search", "data_raw/fulltext/text"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"key": ["pmid:1", "pmid:2", "pmid:3"], "batch_id": ["R1", "R2", "R3"], "route": "full_text"}).to_csv(
        root / "data/screening/ta_kept.csv", index=False)
    pool = pd.read_csv(root / "data/search/records.csv", dtype=str).assign(title=["T1", "T2", "T3"])
    pool.to_csv(root / "data/search/records.csv", index=False)
    (root / "data_raw/fulltext/text/pmid_1.txt").write_text(TEXT, encoding="utf-8")
    (root / "data_raw/fulltext/text/pmid_3.txt").write_text("Animal paper text. " * 10, encoding="utf-8")
    pd.DataFrame([{"key": "pmid:1", "fulltext_status": "full", "source": "epmc_oa", "path": "data_raw/fulltext/text/pmid_1.txt"},
                  {"key": "pmid:2", "fulltext_status": "abstract_only", "source": "not_obtained", "path": ""},
                  {"key": "pmid:3", "fulltext_status": "full", "source": "epmc_oa", "path": "data_raw/fulltext/text/pmid_3.txt"}]
                 ).to_csv(root / "data/fulltext/status.csv", index=False)
    with open(root / "data_raw/search/records.jsonl", "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps({"key": k, "abstract": f"Abstract of {k}. Sprayers had more leukaemia."}) + "\n" for k in ("pmid:1", "pmid:2", "pmid:3"))
    return root


def test_the_verifier_is_sent_every_association_row_of_every_included_paper_and_nothing_else(tmp_path):
    root = make_repo(tmp_path)
    rows = vf.write_batches(root)
    assert set(rows["record_id"]) == {"pmid:1 | ddt | haem_cancer", "pmid:1 | endosulfan | parkinson", "pmid:2 | malathion | haem_cancer"}
    assert list(rows.columns) == vf.ROWS_COLUMNS
    on_disk = pd.read_csv(root / "data" / "verification" / "rows.csv", dtype=str, keep_default_na=False)
    assert list(on_disk["record_id"]) == list(rows["record_id"])          # a row with no estimate is sent too: its direction can be wrong
    names = sorted(p.name for p in (root / "data_raw" / "verification" / "batches").glob("*.txt"))
    assert names == ["pmid_1.txt", "pmid_2.txt"]


def test_a_prompt_holds_the_frozen_prompt_the_rows_and_only_its_own_paper(tmp_path):
    root = make_repo(tmp_path)
    vf.write_batches(root)
    full = (root / "data_raw" / "verification" / "batches" / "pmid_1.txt").read_text(encoding="utf-8")
    abstract = (root / "data_raw" / "verification" / "batches" / "pmid_2.txt").read_text(encoding="utf-8")
    protocol = (Path(vf.ROOT) / "docs" / "prompts" / "verify.md").read_text(encoding="utf-8").strip()
    assert full.startswith(protocol) and "pmid:1 | ddt | haem_cancer" in full and "Odds ratio 2.1 for leukaemia" in full
    assert "pmid:2 | malathion" not in full and "pmid:3" not in full
    assert "fulltext: abstract_only" in abstract and "Abstract of pmid:2" in abstract and "Odds ratio" not in abstract
    assert "extraction form" not in full.lower()                          # the extraction prompt is not what the verifier is given


def test_the_batches_are_not_rewritten_once_verdicts_exist(tmp_path):
    root = make_repo(tmp_path)
    vf.write_batches(root)
    write_verdicts(root / "data_raw" / "verification" / "returned", [verdict("pmid:1 | ddt | haem_cancer", "ok", paper="pmid:1")])
    with pytest.raises(RuntimeError, match="orphan"):
        vf.write_batches(root)


def verdict_rows(root, wrong=None, unverifiable=None):
    """The verifier's file for the three rows of make_repo: `wrong` is (record, field, extracted, paper_value)."""
    ids = [("pmid:1 | ddt | haem_cancer", "pmid:1"), ("pmid:1 | endosulfan | parkinson", "pmid:1"), ("pmid:2 | malathion | haem_cancer", "pmid:2")]
    rows = []
    for rid, paper in ids:
        if unverifiable == rid:
            rows.append(verdict(rid, "unverifiable", paper=paper, where="not in the abstract"))
        elif wrong and wrong[0] == rid:
            rows.append(verdict(rid, "wrong", wrong[1], wrong[2], wrong[3], paper=paper))
        else:
            rows.append(verdict(rid, "ok", paper=paper))
    write_verdicts(root / "data_raw" / "verification" / "returned", rows)


def test_collect_writes_the_disagreements_for_adjudication_with_empty_decisions(tmp_path):
    root = make_repo(tmp_path)
    vf.write_batches(root)
    verdict_rows(root, wrong=("pmid:1 | ddt | haem_cancer", "estimate", "2.1", "2.4"), unverifiable="pmid:2 | malathion | haem_cancer")
    summary = vf.collect(root)
    corrections = pd.read_csv(root / "data" / "verification" / "corrections.csv", dtype=str, keep_default_na=False)
    assert list(corrections.columns) == rec.CORRECTION_COLUMNS
    assert len(corrections) == 1 + len(VERIFY_FIELDS) and set(corrections["decision"]) == {""}
    asked = pd.read_csv(root / "data" / "verification" / "to_adjudicate.csv", dtype=str, keep_default_na=False)
    assert list(asked["verdict"]) == ["wrong", "unverifiable"] and "where" in asked.columns
    assert summary["unverifiable_records"] == 1 and summary["dismissed_wrong_rows"] == 0


def test_collect_does_not_ask_the_adjudicator_about_a_wrong_row_the_code_dismissed(tmp_path):
    root = make_repo(tmp_path)
    vf.write_batches(root)
    verdict_rows(root, wrong=("pmid:1 | ddt | haem_cancer", "estimate", "2.1", "2.10"))
    summary = vf.collect(root)
    assert summary["disagreements"] == 0 and summary["dismissed_wrong_rows"] == 1
    assert pd.read_csv(root / "data" / "verification" / "to_adjudicate.csv").empty


def test_collect_refuses_to_overwrite_decisions_and_an_unsound_verdict_file_writes_nothing(tmp_path):
    root = make_repo(tmp_path)
    vf.write_batches(root)
    verdict_rows(root, wrong=("pmid:1 | ddt | haem_cancer", "estimate", "2.1", "2.4"))
    vf.collect(root)
    path = root / "data" / "verification" / "corrections.csv"
    settled = pd.read_csv(path, dtype=str, keep_default_na=False)
    settled.loc[0, ["decision", "reason"]] = ["2.4", "Table 2"]
    settled.to_csv(path, index=False)
    with pytest.raises(ValueError, match="decisions"):
        vf.collect(root)
    assert pd.read_csv(path, dtype=str, keep_default_na=False).loc[0, "decision"] == "2.4"
    # a verdict file that misses a row
    root2 = make_repo(tmp_path / "two")
    vf.write_batches(root2)
    write_verdicts(root2 / "data_raw" / "verification" / "returned", [verdict("pmid:1 | ddt | haem_cancer", "ok", paper="pmid:1")])
    with pytest.raises(ValueError, match="no verdict"):
        vf.collect(root2)
    assert not (root2 / "data" / "verification" / "corrections.csv").exists()


def test_the_settled_corrections_file_is_what_09_applies(tmp_path):
    root = make_repo(tmp_path)
    vf.write_batches(root)
    verdict_rows(root, wrong=("pmid:1 | ddt | haem_cancer", "estimate", "2.1", "2.4"))
    vf.collect(root)
    path = root / "data" / "verification" / "corrections.csv"
    with pytest.raises(ValueError, match="no decision"):
        rec.build(root)                                    # an unsettled disagreement stops the record build
    settled = pd.read_csv(path, dtype=str, keep_default_na=False)
    settled.loc[0, ["decision", "reason"]] = ["2.4", "Table 2, row 1"]
    settled.to_csv(path, index=False)
    rec.build(root)
    records = pd.read_csv(root / "data" / "extraction" / "records.csv", dtype=str, keep_default_na=False).set_index("record_id")
    assert records.loc["pmid:1 | ddt | haem_cancer", "estimate"] == "2.4"
