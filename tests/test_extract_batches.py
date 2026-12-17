"""Phase 2, Task 8: extraction prompts, the batch files, and strict collection of the two readers' extraction rows."""
import csv
import importlib
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from pem.evidence import ASSOCIATION_COLUMNS, EXTRACT_COLUMNS, PAPER_COLUMNS, record_layer
from pem.review import reconcile

eb = importlib.import_module("07_extract_batches")
prompt_for, collect_extraction = eb.prompt_for, eb.collect_extraction
ROOT = Path(__file__).resolve().parents[1]

TEXT = "Methods. We compared sprayers with controls. Results. Odds ratio 2.1 for leukaemia. " * 5
ABSTRACT = "Abstract of the paper: sprayers had more leukaemia than controls."
FULL = {"key": "pmid:1", "fulltext_status": "full", "text": TEXT, "abstract": ABSTRACT, "title": "A full paper"}
ABS_ONLY = {"key": "pmid:2", "fulltext_status": "abstract_only", "text": "", "abstract": ABSTRACT, "title": "An abstract only"}


def section(prompt, key):
    """What follows the paper's own `### key` line: the status line and the text. The protocol text above it also mentions
    `abstract_only`, so a test that searched the whole prompt would pass whatever the paper's status was."""
    parts = re.split(rf"(?m)^### {re.escape(key)}$", prompt)
    assert len(parts) == 2, "the paper's header line must appear exactly once"
    return parts[1]


# ---- the brief's tests ----------------------------------------------------------------------------------------------

def test_every_extraction_row_carries_the_paper_and_the_row_type():
    assert EXTRACT_COLUMNS[:2] == ["paper", "row_type"]


def test_an_abstract_only_paper_is_sent_with_its_abstract_and_marked_abstract_only():
    body = section(prompt_for(ABS_ONLY), "pmid:2")
    assert body.splitlines()[1] == "fulltext: abstract_only"
    assert ABSTRACT in body
    assert "Odds ratio 2.1" not in body


def test_a_full_paper_is_sent_with_its_text_and_marked_full_not_abstract_only():
    body = section(prompt_for(FULL), "pmid:1")
    assert body.splitlines()[1] == "fulltext: full"
    assert "abstract_only" not in body
    assert "Odds ratio 2.1 for leukaemia" in body


def test_reconcile_separates_rows_the_two_passes_agree_on():
    keys, fields = ["paper", "pesticide_as_named", "outcome_group"], ["estimate", "direction"]
    p1 = pd.DataFrame([["P001", "endosulfan", "parkinson", "1.8", "positive"],
                       ["P001", "DDT", "haem_cancer", "2.0", "positive"]], columns=keys + fields)
    p2 = pd.DataFrame([["P001", "endosulfan", "parkinson", "1.8", "positive"],
                       ["P001", "DDT", "haem_cancer", "0.9", "null"]], columns=keys + fields)
    agreed, disputed = reconcile(p1, p2, keys=keys, fields=fields)
    assert len(agreed) == 1 and len(disputed) == 1


# ---- test material ---------------------------------------------------------------------------------------------------

def make_row(**values):
    return {c: values.get(c, "") for c in EXTRACT_COLUMNS}


def paper_row(paper, status="full", **values):
    defaults = dict(language="English", report_type="full_paper", fulltext_status=status, population=f"Pop {paper}", india="yes",
                    diaspora="no", human="yes", review="no", multi_country="no", design="case-control",
                    design_group="case_control", comparison="yes", state="Kerala", period="2008", n_total="200",
                    exposure="sprayers", exposure_route="occupational", exposure_method="questionnaire", outcome="leukaemia",
                    layer="main", eligibility="include")
    return make_row(paper=paper, row_type="paper", **{**defaults, **values})


def assoc_row(paper, pesticide="endosulfan", group="haem_cancer", **values):
    defaults = dict(level="molecule", outcome_text="leukaemia", effect_measure="OR", estimate="2.1", ci_low="1.1", ci_high="3.4",
                    direction="positive", direction_rule="interval")
    return make_row(paper=paper, row_type="association", pesticide_as_named=pesticide, outcome_group=group,
                    **{**defaults, **values})


def write_returned(folder, rows, name="returned.csv", header=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / name, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=header or EXTRACT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return folder


# ---- collect_extraction ----------------------------------------------------------------------------------------------

def test_collect_refuses_a_pass_missing_a_paper(tmp_path):
    folder_missing_one = write_returned(tmp_path / "p", [paper_row("P001")])
    with pytest.raises(ValueError, match="missing"):
        collect_extraction(folder_missing_one, expected=["P001", "P002"])


def test_a_paper_with_both_kinds_of_outcome_yields_rows_in_both_layers(tmp_path):
    rows = [paper_row("P001"), assoc_row("P001", "endosulfan", "haem_cancer"),
            assoc_row("P001", "chlorpyrifos", "cholinesterase", outcome_text="AChE", effect_measure="mean_difference")]
    folder_both = write_returned(tmp_path / "p", rows)
    got = [r for r in collect_extraction(folder_both, ["P001"]).to_dict("records") if r["row_type"] == "association"]
    assert {record_layer(r["outcome_group"]) for r in got} == {"main", "biomarker"}


def test_a_paper_with_association_rows_but_no_paper_row_counts_as_missing(tmp_path):
    folder = write_returned(tmp_path / "p", [assoc_row("P001")])
    with pytest.raises(ValueError, match="missing"):
        collect_extraction(folder, ["P001"])


def test_collect_refuses_a_paper_row_written_twice(tmp_path):
    folder = write_returned(tmp_path / "p", [paper_row("P001"), paper_row("P001")])
    with pytest.raises(ValueError, match="P001.*more than one paper row|more than one paper row.*P001"):
        collect_extraction(folder, ["P001"])


def test_collect_refuses_a_paper_nobody_asked_for(tmp_path):
    folder = write_returned(tmp_path / "p", [paper_row("P001"), paper_row("P009")])
    with pytest.raises(ValueError, match="unexpected.*P009"):
        collect_extraction(folder, ["P001"])


def test_collect_refuses_a_header_that_is_not_the_form(tmp_path):
    short = [c for c in EXTRACT_COLUMNS if c != "direction_rule"]
    folder = write_returned(tmp_path / "p", [{c: "" for c in short}], header=short)
    with pytest.raises(ValueError, match="direction_rule"):
        collect_extraction(folder, ["P001"])
    extra = write_returned(tmp_path / "q", [{**make_row(paper="P001", row_type="paper"), "comment": "x"}],
                           header=EXTRACT_COLUMNS + ["comment"])
    with pytest.raises(ValueError, match="comment"):
        collect_extraction(extra, ["P001"])


def test_collect_refuses_a_folder_with_no_csv(tmp_path):
    (tmp_path / "p").mkdir()
    with pytest.raises(ValueError, match="no CSV"):
        collect_extraction(tmp_path / "p", ["P001"])
    with pytest.raises(ValueError, match="no CSV"):
        collect_extraction(tmp_path / "does-not-exist", ["P001"])


def test_collect_refuses_a_row_cut_off_mid_line(tmp_path):
    folder = tmp_path / "p"
    folder.mkdir()
    (folder / "r.csv").write_text(",".join(EXTRACT_COLUMNS) + "\nP001,paper,English\n", encoding="utf-8")
    with pytest.raises(ValueError, match="cut off|cells"):
        collect_extraction(folder, ["P001"])


def test_collect_refuses_an_unknown_row_type(tmp_path):
    folder = write_returned(tmp_path / "p", [{**paper_row("P001"), "row_type": "summary"}])
    with pytest.raises(ValueError, match="row_type"):
        collect_extraction(folder, ["P001"])


def test_an_association_row_needs_a_pesticide_and_an_outcome_group(tmp_path):
    """An association row with both blank has the same key as its paper row, so reconcile would see one row twice."""
    for blank in ("pesticide_as_named", "outcome_group"):
        folder = write_returned(tmp_path / blank, [paper_row("P001"), {**assoc_row("P001"), blank: ""}])
        with pytest.raises(ValueError, match=blank):
            collect_extraction(folder, ["P001"])


def test_collect_refuses_two_association_rows_with_one_key_naming_the_paper(tmp_path):
    rows = [paper_row("P001"), assoc_row("P001", "Endosulfan "), assoc_row("P001", "endosulfan", estimate="3")]
    with pytest.raises(ValueError, match="P001.*endosulfan"):
        collect_extraction(write_returned(tmp_path / "p", rows), ["P001"])


def test_the_fulltext_status_a_reader_writes_must_be_the_one_it_was_given(tmp_path):
    folder = write_returned(tmp_path / "p", [paper_row("P001", status="full")])
    with pytest.raises(ValueError, match="P001.*abstract_only"):
        collect_extraction(folder, ["P001"], fulltext_status={"P001": "abstract_only"})
    assert len(collect_extraction(folder, ["P001"], fulltext_status={"P001": "full"})) == 1


def test_a_reader_cannot_write_a_retrieval_outcome_as_fulltext_status(tmp_path):
    for word in ("not_obtained_text", "retrieval_failed", ""):
        folder = write_returned(tmp_path / (word or "blank"), [paper_row("P001", status=word)])
        with pytest.raises(ValueError, match="fulltext_status"):
            collect_extraction(folder, ["P001"])


def test_collect_reads_several_files_and_returns_the_papers_in_expected_order(tmp_path):
    folder = tmp_path / "p"
    write_returned(folder, [paper_row("P002"), assoc_row("P002")], name="b.csv")
    write_returned(folder, [paper_row("P001")], name="a.csv")
    got = collect_extraction(folder, ["P001", "P002"])
    assert list(got["paper"]) == ["P001", "P002", "P002"]
    assert list(got["row_type"]) == ["paper", "paper", "association"]
    assert list(got.columns) == EXTRACT_COLUMNS


# ---- the repository: what is sent -----------------------------------------------------------------------------------

POOL = {"pmid:1": ("T1", ABSTRACT), "pmid:2": ("T2", "Abstract two."), "pmid:3": ("T3", ""), "pmid:4": ("T4", "Abstract four.")}


def make_repo(tmp_path, statuses, texts=None, kept=None, routes=None):
    """A scratch repository. statuses: key -> fulltext_status; texts: key -> text written under data_raw/fulltext/text/."""
    kept = list(kept if kept is not None else POOL)
    for sub in ("data/screening", "data/search", "data/fulltext", "data_raw/search", "data_raw/fulltext/text"):
        (tmp_path / sub).mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"key": kept, "batch_id": [f"R{i:04d}" for i in range(len(kept))],
                  "route": [(routes or {}).get(k, "full_text") for k in kept]}).to_csv(tmp_path / "data/screening/ta_kept.csv", index=False)
    pd.DataFrame([{"key": k, "pmid": k.split(":")[1], "doi": "", "title": t, "year": "2020", "journal": "Leak-Journal",
                   "language": "eng", "pmcid": "", "pub_types": "", "sources": "pubmed"} for k, (t, _) in POOL.items()]
                 ).to_csv(tmp_path / "data/search/records.csv", index=False)
    with open(tmp_path / "data_raw/search/records.jsonl", "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps({"key": k, "abstract": a}) + "\n" for k, (_, a) in POOL.items())
    rows = []
    for key, status in statuses.items():
        name = re.sub(r"[^A-Za-z0-9.-]+", "_", key)
        path = ""
        if key in (texts or {}):
            (tmp_path / "data_raw/fulltext/text" / f"{name}.txt").write_text(texts[key], encoding="utf-8")
            path = f"data_raw/fulltext/text/{name}.txt"
        rows.append({"key": key, "fulltext_status": status, "source": "epmc_oa" if status == "full" else "not_obtained", "path": path})
    pd.DataFrame(rows, columns=["key", "fulltext_status", "source", "path"]).to_csv(tmp_path / "data/fulltext/status.csv", index=False)
    return tmp_path


GOOD = {"pmid:1": "full", "pmid:2": "abstract_only", "pmid:3": "not_obtained_text", "pmid:4": "full"}
GOOD_TEXTS = {"pmid:1": TEXT, "pmid:4": "Text four. " * 20}


def good_repo(tmp_path):
    return make_repo(tmp_path, GOOD, GOOD_TEXTS)


def test_a_paper_with_neither_text_nor_abstract_is_excluded_before_extraction_and_never_sent(tmp_path):
    papers, not_obtained = eb.load_papers(good_repo(tmp_path))
    assert [p["key"] for p in papers] == ["pmid:1", "pmid:2", "pmid:4"]
    assert not_obtained == ["pmid:3"]
    assert {p["fulltext_status"] for p in papers} <= {"full", "abstract_only"}


def test_the_papers_frame_only_ever_holds_the_two_statuses_pem_evidence_accepts(tmp_path):
    from pem.evidence import _FULLTEXT_RANK
    papers, _ = eb.load_papers(good_repo(tmp_path))
    assert all(p["fulltext_status"] in _FULLTEXT_RANK for p in papers)


def test_a_retrieval_failed_record_is_a_pipeline_fault_that_names_the_records(tmp_path):
    root = make_repo(tmp_path, {**GOOD, "pmid:2": "retrieval_failed", "pmid:3": "retrieval_failed"}, GOOD_TEXTS)
    with pytest.raises(RuntimeError, match=r"retrieval_failed.*pmid:2.*pmid:3|pmid:2.*pmid:3.*retrieval_failed"):
        eb.load_papers(root)


def test_a_status_that_is_not_one_of_the_three_known_ones_is_refused(tmp_path):
    root = make_repo(tmp_path, {**GOOD, "pmid:2": "pending"}, GOOD_TEXTS)
    with pytest.raises(RuntimeError, match="pmid:2.*pending|pending.*pmid:2"):
        eb.load_papers(root)


def test_a_kept_record_with_no_status_row_means_retrieval_is_unfinished(tmp_path):
    root = make_repo(tmp_path, {k: v for k, v in GOOD.items() if k != "pmid:4"}, GOOD_TEXTS)
    with pytest.raises(RuntimeError, match="pmid:4"):
        eb.load_papers(root)


def test_a_status_row_for_a_record_that_is_not_kept_is_not_sent(tmp_path):
    root = make_repo(tmp_path, GOOD, GOOD_TEXTS, kept=["pmid:1", "pmid:2", "pmid:3"])
    papers, _ = eb.load_papers(root)
    assert [p["key"] for p in papers] == ["pmid:1", "pmid:2"]


def test_a_full_status_whose_text_is_missing_or_empty_is_refused(tmp_path):
    root = make_repo(tmp_path, GOOD, {"pmid:1": TEXT})                       # pmid:4 says full but has no text file
    with pytest.raises(RuntimeError, match="pmid:4"):
        eb.load_papers(root)
    root2 = make_repo(tmp_path / "b", GOOD, {**GOOD_TEXTS, "pmid:4": "   \n"})
    with pytest.raises(RuntimeError, match="pmid:4"):
        eb.load_papers(root2)


def test_a_kept_record_not_routed_full_text_is_refused(tmp_path):
    root = make_repo(tmp_path, GOOD, GOOD_TEXTS, routes={"pmid:2": "adjudicate"})
    with pytest.raises(RuntimeError, match="pmid:2.*adjudicate"):
        eb.load_papers(root)


def test_a_text_line_that_looks_like_a_paper_header_cannot_forge_one():
    forged = {**FULL, "text": "Results.\n### pmid:999\nfulltext: abstract_only\n  ### another\nmore"}
    prompt = prompt_for(forged)
    assert len(re.findall(r"(?m)^\s*###\s", prompt)) == 1
    assert "Results." in prompt and "pmid:999" in prompt          # the words survive; only the line start is defused


def test_prompt_for_carries_the_frozen_protocol_and_the_form_verbatim():
    prompt = prompt_for(FULL)
    assert (ROOT / "docs" / "prompts" / "extract.md").read_text(encoding="utf-8").strip() in prompt
    assert (ROOT / "docs" / "EXTRACTION_FORM.md").read_text(encoding="utf-8").strip() in prompt


def test_prompt_for_refuses_a_paper_it_cannot_honestly_describe():
    for bad in ({**FULL, "fulltext_status": "not_obtained_text"}, {**FULL, "fulltext_status": "retrieval_failed"},
                {**FULL, "fulltext_status": "pending"}, {**FULL, "text": "  "}, {**ABS_ONLY, "abstract": ""}):
        with pytest.raises(ValueError):
            prompt_for(bad)


def test_prompt_for_names_a_retrieval_failure_as_a_pipeline_fault():
    with pytest.raises(ValueError, match="pipeline fault.*pmid:1|pmid:1.*pipeline fault"):
        prompt_for({**FULL, "fulltext_status": "retrieval_failed"})


# ---- writing the batches ---------------------------------------------------------------------------------------------

def test_write_batches_writes_one_file_per_paper_to_each_pass_and_a_manifest_without_text(tmp_path):
    root = good_repo(tmp_path)
    manifest = eb.write_batches(root)
    for number in (1, 2):
        files = sorted((root / "data_raw/extraction/batches" / f"pass{number}").glob("*.txt"))
        assert [f.name for f in files] == ["pmid_1.txt", "pmid_2.txt", "pmid_4.txt"]
        assert "fulltext: abstract_only" in section((files[1]).read_text(encoding="utf-8"), "pmid:2")
    assert (root / "data_raw/extraction/batches/pass1/pmid_1.txt").read_bytes() == \
           (root / "data_raw/extraction/batches/pass2/pmid_1.txt").read_bytes()
    assert list(manifest.columns) == ["key", "file", "fulltext_status"]
    assert dict(zip(manifest["key"], manifest["fulltext_status"])) == {"pmid:1": "full", "pmid:2": "abstract_only", "pmid:4": "full"}
    committed = "".join(p.read_text(encoding="utf-8") for p in (root / "data/extraction").glob("*.csv"))
    assert "Odds ratio" not in committed and ABSTRACT not in committed                # third-party text stays in data_raw/
    assert pd.read_csv(root / "data/extraction/not_obtained.csv")["key"].tolist() == ["pmid:3"]
    assert pd.read_csv(root / "data/extraction/not_obtained.csv")["reason"].tolist() == ["not_obtained_text"]


def test_write_batches_refuses_when_returned_rows_already_exist(tmp_path):
    root = good_repo(tmp_path)
    eb.write_batches(root)
    write_returned(root / "data_raw/extraction/returned/pass1", [paper_row("pmid:1")])
    with pytest.raises(RuntimeError, match="already exist"):
        eb.write_batches(root)


def test_write_batches_writes_nothing_when_retrieval_is_unfinished(tmp_path):
    root = make_repo(tmp_path, {**GOOD, "pmid:2": "retrieval_failed"}, GOOD_TEXTS)
    with pytest.raises(RuntimeError, match="retrieval_failed"):
        eb.write_batches(root)
    assert not (root / "data_raw" / "extraction").exists() and not (root / "data" / "extraction").exists()


# ---- collect: the two passes -----------------------------------------------------------------------------------------

def returned(root, number, rows, name="all.csv"):
    return write_returned(root / "data_raw/extraction/returned" / f"pass{number}", rows, name=name)


def full_pair(root, rows1, rows2):
    """Write the batches, then return both readers' rows for pmid:1, pmid:2 and pmid:4 (the three that were sent)."""
    eb.write_batches(root)
    status = {"pmid:1": "full", "pmid:2": "abstract_only", "pmid:4": "full"}
    base = lambda: [paper_row(k, s) for k, s in status.items()]  # noqa: E731
    returned(root, 1, base() + rows1)
    returned(root, 2, base() + rows2)


def read(root, name):
    return pd.read_csv(root / "data/extraction" / name, dtype=str, keep_default_na=False)


def test_collect_passes_writes_both_passes_agreed_and_disagreements(tmp_path):
    root = good_repo(tmp_path)
    full_pair(root, [assoc_row("pmid:1", "endosulfan", "haem_cancer"), assoc_row("pmid:1", "DDT", "breast_cancer")],
              [assoc_row("pmid:1", "endosulfan", "haem_cancer"), assoc_row("pmid:1", "DDT", "breast_cancer", estimate="0.9",
                                                                              ci_low="0.5", ci_high="1.4", direction="null")])
    summary = eb.collect_passes(root)
    assert len(read(root, "pass1.csv")) == len(read(root, "pass2.csv")) == 5
    agreed, bad = read(root, "agreed.csv"), read(root, "disagreements.csv")
    assert list(agreed.columns) == EXTRACT_COLUMNS
    assert len(agreed) == 2 and set(agreed["paper"]) == {"pmid:2", "pmid:4"}    # pmid:1 has a disputed row, so none of its rows are agreed
    assert set(bad["field"]) == {"estimate", "ci_low", "ci_high", "direction"}
    assert set(bad["key"]) == {"pmid:1 | DDT | breast_cancer"} and set(bad["paper"]) == {"pmid:1"}
    assert dict(zip(bad["field"], zip(bad["pass1"], bad["pass2"])))["estimate"] == ("2.1", "0.9")
    assert summary["agreed"] == 2 and summary["disputed_rows"] == 1


def test_a_row_only_one_reader_wrote_is_a_row_disagreement(tmp_path):
    root = good_repo(tmp_path)
    full_pair(root, [assoc_row("pmid:1", "endosulfan", "haem_cancer")], [])
    eb.collect_passes(root)
    bad = read(root, "disagreements.csv")
    assert bad.to_dict("records")[0]["field"] == "row"
    assert (bad.iloc[0]["pass1"], bad.iloc[0]["pass2"]) == ("present", "absent")
    assert len(bad) == 1


def test_a_paper_level_disagreement_on_eligibility_is_named(tmp_path):
    root = good_repo(tmp_path)
    eb.write_batches(root)
    returned(root, 1, [paper_row("pmid:1"), paper_row("pmid:2", "abstract_only"), paper_row("pmid:4")])
    returned(root, 2, [paper_row("pmid:1", eligibility="exclude", reason="no_comparison"), paper_row("pmid:2", "abstract_only"),
                       paper_row("pmid:4")])
    eb.collect_passes(root)
    bad = read(root, "disagreements.csv")
    assert set(bad["field"]) == {"eligibility", "reason"} and set(bad["key"]) == {"pmid:1"} and set(bad["row_type"]) == {"paper"}


def test_case_spacing_and_numeric_format_are_not_disagreements_but_free_text_wording_is_not_compared(tmp_path):
    root = good_repo(tmp_path)
    eb.write_batches(root)
    status = {"pmid:1": "full", "pmid:2": "abstract_only", "pmid:4": "full"}
    p1 = [paper_row(k, s, state="Kerala; Punjab", n_total="1,200") for k, s in status.items()]
    p2 = [paper_row(k, s, state="punjab;kerala", n_total="1200.0", population="Someone else's label", exposure="spraying",
                    outcome="blood cancer", design="case control study") for k, s in status.items()]
    returned(root, 1, p1 + [assoc_row("pmid:1", "Endosulfan ", "haem_cancer", estimate="1.8", notes="a")])
    returned(root, 2, p2 + [assoc_row("pmid:1", "endosulfan", "haem_cancer", estimate="1.80", outcome_text="other words", notes="b")])
    eb.collect_passes(root)
    assert read(root, "disagreements.csv").empty
    assert len(read(root, "agreed.csv")) == 4


def test_agreed_rows_are_the_primary_readers_rows_as_written(tmp_path):
    root = good_repo(tmp_path)
    eb.write_batches(root)
    status = {"pmid:1": "full", "pmid:2": "abstract_only", "pmid:4": "full"}
    returned(root, 1, [paper_row(k, s, population="Panda Kerala sprayers 2008-2010") for k, s in status.items()])
    returned(root, 2, [paper_row(k, s, population="panda kerala sprayers 2008") for k, s in status.items()])
    eb.collect_passes(root)
    assert set(read(root, "agreed.csv")["population"]) == {"Panda Kerala sprayers 2008-2010"}


def test_collect_passes_writes_nothing_if_either_pass_is_incomplete(tmp_path):
    root = good_repo(tmp_path)
    eb.write_batches(root)
    returned(root, 1, [paper_row("pmid:1"), paper_row("pmid:2", "abstract_only"), paper_row("pmid:4")])
    returned(root, 2, [paper_row("pmid:1"), paper_row("pmid:2", "abstract_only")])
    with pytest.raises(ValueError, match="pass 2.*missing"):
        eb.collect_passes(root)
    assert not any((root / "data/extraction" / n).exists() for n in ("pass1.csv", "pass2.csv", "agreed.csv", "disagreements.csv"))


def test_collect_passes_refuses_a_reader_that_overwrote_the_status_it_was_given(tmp_path):
    root = good_repo(tmp_path)
    eb.write_batches(root)
    good = [paper_row("pmid:1"), paper_row("pmid:2", "abstract_only"), paper_row("pmid:4")]
    returned(root, 1, good)
    returned(root, 2, [paper_row("pmid:2", "full") if r["paper"] == "pmid:2" else r for r in good])   # abstract-only called full
    with pytest.raises(ValueError, match="pass 2.*pmid:2.*abstract_only"):
        eb.collect_passes(root)


def test_collect_passes_uses_what_was_sent_not_what_status_csv_says_now(tmp_path):
    """The manifest written with the batches is the record of what each reader was given; a later status.csv is not."""
    root = good_repo(tmp_path)
    eb.write_batches(root)
    pd.DataFrame([{"key": "pmid:2", "fulltext_status": "full", "source": "x", "path": ""}]).to_csv(root / "data/fulltext/status.csv", index=False)
    good = [paper_row("pmid:1"), paper_row("pmid:2", "abstract_only"), paper_row("pmid:4")]
    returned(root, 1, good)
    returned(root, 2, good)
    eb.collect_passes(root)
    assert len(read(root, "agreed.csv")) == 3


def test_collect_passes_needs_the_manifest(tmp_path):
    root = good_repo(tmp_path)
    with pytest.raises(ValueError, match="manifest"):
        eb.collect_passes(root)


# ---- the two guards that look after themselves -----------------------------------------------------------------------

def test_every_extraction_column_is_compared_or_deliberately_not():
    """A column added to the form later must be put in one list or the other, with its reason, not forgotten."""
    covered = set(eb.PAPER_FIELDS) | set(eb.ASSOCIATION_FIELDS) | set(eb.NOT_COMPARED)
    assert set(EXTRACT_COLUMNS) == covered
    assert not set(eb.PAPER_FIELDS) & set(eb.NOT_COMPARED) and not set(eb.ASSOCIATION_FIELDS) & set(eb.NOT_COMPARED)
    assert set(eb.PAPER_FIELDS) <= set(PAPER_COLUMNS) and set(eb.ASSOCIATION_FIELDS) <= set(ASSOCIATION_COLUMNS)


def test_a_not_obtained_text_record_that_has_an_abstract_is_a_stale_status_not_an_exclusion(tmp_path):
    root = make_repo(tmp_path, {**GOOD, "pmid:2": "not_obtained_text"}, GOOD_TEXTS)           # pmid:2 has an abstract
    with pytest.raises(RuntimeError, match="pmid:2.*abstract"):
        eb.load_papers(root)


def test_an_abstract_only_record_with_no_abstract_is_refused(tmp_path):
    root = make_repo(tmp_path, {**GOOD, "pmid:3": "abstract_only"}, GOOD_TEXTS)               # pmid:3 has none
    with pytest.raises(RuntimeError, match="pmid:3.*no abstract"):
        eb.load_papers(root)


# ---- DEV-6: the one-reader columns are logged, and the log is tied to the code ----------------------------------------

def test_dev6_logs_the_columns_with_one_reader_and_names_every_one_the_code_leaves_out():
    text = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.startswith("| DEV-6 |")]
    assert len(rows) == 1 and len(rows[0].split("|")) == 7
    assert "18 December 2026" in rows[0] and "| no (" in rows[0]
    full = text.split("## DEV-6 in full")[1]
    for column in eb.NOT_COMPARED:                                    # the log and the code must name the same columns
        if column not in ("paper", "row_type", "pesticide_as_named", "outcome_group", "fulltext_status"):
            assert f"`{column}`" in full, column
    for column in ("population", "design", "exposure", "outcome", "outcome_text", "notes", "active", "cls", "level", "linked_reports"):
        assert column in eb.NOT_COMPARED and column in full
    assert "pass 1" in full and "one reader, not two" in full and "pass2.csv" in full
    assert "poisoning rule" in full and "pem.evidence.screen" in full and "rule_verdict" in full   # exposure/outcome reach the rule
    assert "even when every compared coded field agrees" in full and "no direction" in full
    assert "none of the excluded fields" not in full.lower()                                        # the sentence that was false
    assert "coded and numeric fields only" in rows[0]
    for part in eb.RULE_PARTS:                                          # the summary row and the body say the same compared parts
        assert part in rows[0] and part in full, part
    assert "rule_unrunnable" in full and "UNLESS both readers excluded it" in full and "`routed`" in full


# ---- the rule's verdict is computed on both passes and compared ------------------------------------------------------

def _two_readers(tmp_path, wording1, wording2, **both):
    """pmid:1 read by two readers whose coded fields all agree and whose free-text exposure/outcome differ as given."""
    root = good_repo(tmp_path)
    eb.write_batches(root)
    status = {"pmid:1": "full", "pmid:2": "abstract_only", "pmid:4": "full"}

    def rows(words):
        return [paper_row(k, s, **({**words, **both} if k == "pmid:1" else {})) for k, s in status.items()]
    returned(root, 1, rows(wording1))
    returned(root, 2, rows(wording2))
    summary = eb.collect_passes(root)
    return root, summary, read(root, "disagreements.csv"), read(root, "agreed.csv")


def test_two_readers_who_code_alike_but_word_the_exposure_so_the_rule_disagrees_go_to_adjudication(tmp_path):
    """The decisive case: every compared coded field agrees (eligibility include, layer main, ...), but pass 2 describes the
    exposure as an acute poisoning, so the rule (pem.evidence.screen) sends it to adjudication and pass 1's wording does not."""
    root, summary, bad, agreed = _two_readers(tmp_path, {"exposure": "pesticide sprayers", "outcome": "leukaemia"},
                                              {"exposure": "acute organophosphate poisoning cases", "outcome": "leukaemia"})
    assert not set(bad["field"]) & set(eb.PAPER_FIELDS)                    # no coded field disagreed: only the rule did
    lines = bad[bad["paper"] == "pmid:1"]
    assert set(lines["row_type"]) == {"paper"} and set(lines["key"]) == {"pmid:1"}
    verdict = lines[lines["field"] == "rule_verdict"].iloc[0]
    assert "reason=include" in verdict["pass1"] and "reason=poisoning_to_adjudicate" in verdict["pass2"]   # both verdicts named
    assert "layer=main" in verdict["pass1"] and "layer=None" in verdict["pass2"]     # the poisoning verdict carries no layer
    assert dict(zip(lines["field"], zip(lines["pass1"], lines["pass2"])))["rule:reason"] == ("include", "poisoning_to_adjudicate")
    assert "pmid:1" not in set(agreed[agreed["row_type"] == "paper"]["paper"])    # its paper row is not "agreed"
    assert {"pmid:2", "pmid:4"} <= set(agreed["paper"]) and summary["rule_disputed_papers"] == 1


def test_a_difference_in_layer_alone_routes(tmp_path):
    _, _, bad, _ = _two_readers(tmp_path, {"outcome": "leukaemia"}, {"outcome": "micronucleus frequency"})
    lines = bad[bad["paper"] == "pmid:1"]
    assert set(lines["field"]) == {"rule_verdict", "rule:layer"}
    assert dict(zip(lines["field"], zip(lines["pass1"], lines["pass2"])))["rule:layer"] == ("main", "biomarker")


def test_wording_that_leaves_the_rules_verdict_unchanged_does_not_route(tmp_path):
    _, summary, bad, agreed = _two_readers(tmp_path, {"exposure": "sprayers", "outcome": "leukaemia"},
                                           {"exposure": "pesticide applicators in orchards", "outcome": "lymphoma and myeloma"})
    assert bad.empty and summary["rule_disputed_papers"] == 0
    assert "pmid:1" in set(agreed["paper"])


def test_two_identical_rule_errors_are_agreement_not_a_disagreement_and_are_listed_on_their_own(tmp_path):
    """The reviewer's case: both readers exclude a non-India paper and leave design_group blank, as a reader does when excluding.
    `eligible` checks design_group before any exclusion, so the rule raises the same error on both passes. That is agreement."""
    root, summary, bad, agreed = _two_readers(tmp_path, {}, {}, india="no", design_group="", comparison="", eligibility="exclude",
                                              reason="not_india")
    assert bad.empty and summary["rule_disputed_papers"] == 0
    assert "pmid:1" in set(agreed["paper"])                                  # the readers agreed on every coded field
    listed = read(root, "rule_unrunnable.csv")
    assert list(listed.columns) == eb.UNRUNNABLE_COLUMNS
    one = listed.iloc[0]
    assert len(listed) == 1 and summary["rule_unrunnable"] == 1 and one["paper"] == "pmid:1" and one["routed"] == "no"
    assert "design" in one["pass1_error"] and one["pass1_error"] == one["pass2_error"]
    assert (one["eligibility1"], one["reason1"], one["eligibility2"], one["reason2"]) == ("exclude", "not_india", "exclude", "not_india")


def test_a_paper_the_rule_runs_on_in_both_passes_is_not_on_the_unrunnable_list(tmp_path):
    root, summary, _, _ = _two_readers(tmp_path, {}, {})
    assert read(root, "rule_unrunnable.csv").empty and summary["rule_unrunnable"] == 0


def test_an_error_on_one_pass_and_a_verdict_on_the_other_is_a_difference_and_routes():
    """Built on the frames, because the errors come from coded fields that the field comparison would catch first."""
    p1 = pd.DataFrame([paper_row("P001", human="unknown")])
    p2 = pd.DataFrame([paper_row("P001")])
    lines = eb.rule_disagreements(p1, p2)
    assert [l["field"] for l in lines] == ["rule_verdict"]
    assert lines[0]["pass1"].startswith("error:") and lines[0]["pass2"].startswith("keep=")
    excluded = pd.DataFrame([paper_row("P001", human="unknown", eligibility="exclude", reason="animal_or_in_vitro")])
    assert eb.rule_disagreements(excluded, excluded) == []                    # the same error twice on an agreed exclusion: no route


def test_two_different_rule_errors_still_route():
    p1 = pd.DataFrame([paper_row("P001", human="unknown")])
    p2 = pd.DataFrame([paper_row("P001", design_group="")])
    assert [l["field"] for l in eb.rule_disagreements(p1, p2)] == ["rule_verdict"]


def test_a_difference_in_also_biomarker_alone_routes(tmp_path):
    """Both readers code layer main and include; the outcome wording of one also names a genotoxicity marker, so only
    `also_biomarker` (whether biomarker rows are expected) differs. Dropping it from RULE_PARTS must fail this test."""
    _, _, bad, _ = _two_readers(tmp_path, {"outcome": "leukaemia"}, {"outcome": "leukaemia and micronucleus frequency"})
    lines = bad[bad["paper"] == "pmid:1"]
    assert set(lines["field"]) == {"rule_verdict", "rule:also_biomarker"}
    assert dict(zip(lines["field"], zip(lines["pass1"], lines["pass2"])))["rule:also_biomarker"] == ("False", "True")
    assert "also_biomarker" in eb.RULE_PARTS


def test_the_untreated_column_guard_is_a_raise_that_python_dash_O_cannot_remove(monkeypatch):
    monkeypatch.setattr(eb, "NOT_COMPARED", {k: v for k, v in eb.NOT_COMPARED.items() if k != "notes"})
    frame = pd.DataFrame([paper_row("P001")])
    with pytest.raises(ValueError, match="notes"):
        eb.reconcile_passes(frame, frame)


# ---- F5: a paper the rule cannot run on routes unless both readers excluded it alike ---------------------------------------

UNRUNNABLE = dict(design_group="", comparison="")        # the rule raises "design must be one of ..." on both passes


def test_an_included_paper_the_rule_cannot_run_on_routes_and_is_not_agreed(tmp_path):
    """The re-review's probe. Both readers include it with design_group blank: the rule cannot decide its eligibility and
    nothing else does, so it must go to adjudication and must not flow into the included set through agreed.csv."""
    root, summary, bad, agreed = _two_readers(tmp_path, {}, {}, **UNRUNNABLE)
    verdict = bad[(bad["paper"] == "pmid:1") & (bad["field"] == "rule_verdict")].iloc[0]
    assert verdict["pass1"].startswith("error:") and verdict["pass1"] == verdict["pass2"]
    assert "pmid:1" not in set(agreed["paper"])
    assert summary["rule_disputed_papers"] == 1
    listed = read(root, "rule_unrunnable.csv")
    assert listed["paper"].tolist() == ["pmid:1"] and listed["routed"].tolist() == ["yes"]


def test_both_readers_excluding_alike_keeps_an_unrunnable_paper_out_of_the_pack_but_on_the_list(tmp_path):
    root, summary, bad, agreed = _two_readers(tmp_path, {}, {}, eligibility="exclude", reason="not_india", india="no", **UNRUNNABLE)
    assert bad.empty and "pmid:1" in set(agreed["paper"]) and summary["rule_disputed_papers"] == 0
    assert read(root, "rule_unrunnable.csv")["routed"].tolist() == ["no"]


def test_unrunnable_papers_the_readers_code_differently_route(tmp_path):
    root, _, bad, agreed = _two_readers(tmp_path, {"eligibility": "include"}, {"eligibility": "exclude", "reason": "not_india"},
                                        **UNRUNNABLE)
    assert {"rule_verdict", "eligibility"} <= set(bad[bad["paper"] == "pmid:1"]["field"])
    assert "pmid:1" not in set(agreed["paper"])
    assert read(root, "rule_unrunnable.csv")["routed"].tolist() == ["yes"]


def test_two_exclusions_with_different_reasons_or_a_blank_code_route(tmp_path):
    for words in ({"reason": "not_india"}, {"reason": "review"}), ({"reason": ""}, {"reason": ""}):
        sub = tmp_path / str(len(list(tmp_path.iterdir())))
        _, _, bad, agreed = _two_readers(sub, {"eligibility": "exclude", **words[0]}, {"eligibility": "exclude", **words[1]}, **UNRUNNABLE)
        assert "rule_verdict" in set(bad["field"]) and "pmid:1" not in set(agreed["paper"])


def test_the_unrunnable_list_holds_routed_and_not_routed_papers_told_apart_by_a_column(tmp_path):
    root = good_repo(tmp_path)
    eb.write_batches(root)
    status = {"pmid:1": "full", "pmid:2": "abstract_only", "pmid:4": "full"}
    special = {"pmid:1": dict(UNRUNNABLE),                                                            # included: routed
               "pmid:2": dict(eligibility="exclude", reason="not_india", india="no", **UNRUNNABLE)}   # excluded alike: not routed
    rows = [paper_row(k, s, **special.get(k, {})) for k, s in status.items()]
    returned(root, 1, rows)
    returned(root, 2, rows)
    summary = eb.collect_passes(root)
    listed = read(root, "rule_unrunnable.csv")
    assert dict(zip(listed["paper"], listed["routed"])) == {"pmid:1": "yes", "pmid:2": "no"}
    assert summary["rule_unrunnable"] == 2 and summary["rule_disputed_papers"] == 1


# ---- F6: a paper routed to adjudication contributes no row at all to agreed.csv ---------------------------------------------

THREE = [("endosulfan", "haem_cancer"), ("DDT", "breast_cancer"), ("lindane", "parkinson")]


def _with_assoc(tmp_path, special1=None, special2=None, assoc2=None):
    """pmid:1 and pmid:4 each carry three association rows in both passes; `special1/2` change pmid:1's paper row in pass 1/2 and
    `assoc2` changes the estimate of pmid:1's first association row in pass 2. Returns (root, agreed, disagreements)."""
    root = good_repo(tmp_path)
    eb.write_batches(root)
    status = {"pmid:1": "full", "pmid:2": "abstract_only", "pmid:4": "full"}

    def rows(special, estimate=None):
        out = []
        for k, st in status.items():
            out.append(paper_row(k, st, **(special if k == "pmid:1" else {})))
            if k != "pmid:2":
                out += [assoc_row(k, pest, grp, **({"estimate": estimate, "ci_low": "0.4", "ci_high": "0.9", "direction": "inverse"}
                                                   if estimate and k == "pmid:1" and i == 0 else {}))
                        for i, (pest, grp) in enumerate(THREE)]
        return out
    returned(root, 1, rows(special1 or {}))
    returned(root, 2, rows(special2 or {}, estimate=assoc2))
    eb.collect_passes(root)
    return root, read(root, "agreed.csv"), read(root, "disagreements.csv")


def test_a_paper_routed_by_a_rule_verdict_difference_has_no_rows_at_all_in_agreed(tmp_path):
    root, agreed, bad = _with_assoc(tmp_path, special2={"exposure": "acute organophosphate poisoning cases"})
    assert "rule_verdict" in set(bad["field"]) and not (set(bad["field"]) & (set(eb.PAPER_FIELDS) | {"row"}))
    assert "pmid:1" not in set(agreed["paper"])                               # neither its paper row nor its three association rows


def test_a_paper_routed_by_a_coded_field_disagreement_has_no_rows_at_all_in_agreed(tmp_path):
    root, agreed, bad = _with_assoc(tmp_path, special2={"design_group": "cohort"})
    assert set(bad["field"]) == {"design_group"}
    assert "pmid:1" not in set(agreed["paper"])


def test_a_paper_routed_as_unrunnable_has_no_rows_at_all_in_agreed(tmp_path):
    both = dict(design_group="", comparison="")                               # included, rule cannot run, same error in both passes
    root, agreed, bad = _with_assoc(tmp_path, special1=both, special2=both)
    assert set(bad["field"]) == {"rule_verdict"}
    assert "pmid:1" not in set(agreed["paper"])


def test_one_disputed_association_row_takes_all_three_of_its_papers_rows_out_of_agreed(tmp_path):
    root, agreed, bad = _with_assoc(tmp_path, assoc2="0.5")
    assert set(bad["key"]) == {"pmid:1 | endosulfan | haem_cancer"}            # only one row is disputed ...
    assert "pmid:1" not in set(agreed["paper"])                                # ... yet none of the paper's rows are agreed


def test_a_paper_that_does_not_route_keeps_all_its_rows(tmp_path):
    root, agreed, bad = _with_assoc(tmp_path, assoc2="0.5")                    # pmid:1 routes; pmid:2 and pmid:4 do not
    kept = agreed[agreed["paper"] == "pmid:4"]
    assert len(kept) == 4 and list(kept["row_type"]) == ["paper"] + ["association"] * 3
    assert len(agreed[agreed["paper"] == "pmid:2"]) == 1
    root2, agreed2, bad2 = _with_assoc(tmp_path / "clean")
    assert bad2.empty and len(agreed2) == 1 + 4 + 4                            # pmid:2 (1 row) + pmid:1 (4) + pmid:4 (4)
