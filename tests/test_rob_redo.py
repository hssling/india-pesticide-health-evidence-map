"""Task 33 (DEV-30), phase A: the risk-of-bias redo's prompt, packs, collector, comparison, adjudication packs and applier (src/pem/robredo.py, src/21_rob_redo.py), and the three readers that lay the redo's
ratings over the extraction (09, 19, 20). Synthetic material only: no test needs data_raw/ and no test writes under the repository root."""
import csv
import importlib
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from pem import robredo
from pem.evidence import ohat_tier
from test_combine import papers_of, umap
from test_reconcile_runner import assoc_row, frame, paper_row, pmap

rec = importlib.import_module("09_reconcile")
comb = importlib.import_module("20_combine")
arm = importlib.import_module("19_reconcile_backward")
redo = importlib.import_module("21_rob_redo")

ROOT = Path(__file__).resolve().parents[1]
LOW, HIGH = "definitely_low", "definitely_high"
PL, PH = "probably_low", "probably_high"


def tier(c, e, o):
    return robredo.tier_of({"confounding": c, "exposure": e, "outcome": o})


# ---- the tier rule on hand-built cases (and the redo changing a record's tier through the reading code) ---------------

def test_one_definitely_high_item_is_tier_3_two_probably_high_are_tier_3_one_probably_high_with_two_low_is_tier_2():
    assert tier(HIGH, LOW, LOW) == "3"
    assert tier(PL, HIGH, PL) == "3"
    assert tier(PH, PH, LOW) == "3" and tier(LOW, PH, PH) == "3"
    assert tier(PH, LOW, LOW) == "2" and tier(PL, PH, PL) == "2"
    assert tier(LOW, PL, LOW) == "1"
    # the function is the deposited rule, not a second one
    assert tier(PH, LOW, LOW) == ohat_tier({"confounding": PH, "exposure": LOW, "outcome": LOW}, "full")


def test_the_redo_changes_the_tier_of_a_record_and_nothing_else_through_reconcile_studies():
    rows = [paper_row("P001", rob_confounding=HIGH), assoc_row("P001", "DDT"),
            paper_row("P002", rob_exposure=PH), assoc_row("P002", "endosulfan"),
            paper_row("P003", status="abstract_only"), assoc_row("P003", "malathion")]
    before = rec.reconcile_studies(frame(rows), pmap("Pop P001", "Pop P002", "Pop P003")).set_index("paper")
    assert (before.at["P001", "rob_tier"], before.at["P002", "rob_tier"], before.at["P003", "rob_tier"]) == ("3", "2", "not_assessable")
    lookup = {"P001": {"confounding": PH, "exposure": PL, "outcome": PL}, "P002": {"confounding": PH, "exposure": PH, "outcome": LOW},
              "P003": {"confounding": HIGH, "exposure": HIGH, "outcome": HIGH}}            # the last is an abstract-only paper: by rule it stays not_assessable
    after = rec.reconcile_studies(frame(rows), pmap("Pop P001", "Pop P002", "Pop P003"), rob_redo=lookup).set_index("paper")
    assert (after.at["P001", "rob_tier"], after.at["P002", "rob_tier"], after.at["P003", "rob_tier"]) == ("2", "3", "not_assessable")
    cols = [c for c in before.columns if c != "rob_tier"]
    assert before[cols].equals(after[cols])                                                  # only the tier moved
    assert rec.reconcile_studies(frame(rows), pmap("Pop P001", "Pop P002", "Pop P003"), rob_redo={})["rob_tier"].tolist() == before["rob_tier"].tolist()


def test_the_combined_records_take_the_redo_too():
    papers = papers_of(("P1", "A", "registered", "full_paper"), ("P2", "B", "backward", "full_paper"))
    assoc = frame([assoc_row("P1", "DDT"), assoc_row("P2", "malathion", "parkinson")]).assign(
        row_id=lambda t: [rec.row_id(p, a, g) for p, a, g in zip(t["paper"], t["pesticide_as_named"], t["outcome_group"])],
        active=lambda t: t["pesticide_as_named"].str.lower(), cls="organochlorine", level="molecule", settled_to="")
    papers.loc[papers["paper"] == "P2", "rob_outcome"] = HIGH
    linked = comb.link_union(papers, umap(A="G1", B="G2"))
    plain, _ = comb.combined_records(assoc, linked)
    assert plain.set_index("paper")["rob_tier"].to_dict() == {"P1": "1", "P2": "3"}
    redone, _ = comb.combined_records(assoc, linked, rob={"P2": {"confounding": PL, "exposure": PL, "outcome": PH}, "NOT_HERE": {"confounding": HIGH, "exposure": HIGH, "outcome": HIGH}})
    assert redone.set_index("paper")["rob_tier"].to_dict() == {"P1": "1", "P2": "2"}
    assert robredo.stale({"P2": {}, "NOT_HERE": {}}, ["P1", "P2"]) == ["NOT_HERE"]


def test_the_three_readers_read_the_redo_and_pass_it_to_the_tier():
    nine = (ROOT / "src" / "09_reconcile.py").read_text(encoding="utf-8")
    assert "robredo.read_lookup(" in nine and "rob=rob_redo" in nine
    assert 'rob=kwargs.get("rob_redo")' in (ROOT / "src" / "19_reconcile_backward.py").read_text(encoding="utf-8")
    twenty = (ROOT / "src" / "20_combine.py").read_text(encoding="utf-8")
    assert "robredo.read_lookup(root)" in twenty and "rob=rob" in twenty and "robredo.stale(" in twenty


# ---- the items file is read strictly --------------------------------------------------------------------------------

def items_frame(rows):
    return pd.DataFrame(rows, columns=robredo.ITEMS_COLUMNS)


def three(paper, a, b, adj=("", "", ""), final=None):
    """Three items' rows: the readers' ratings, the adjudicator's (empty where they agree) and the final (the adjudicator's where there is one, else reader A's) unless `final` is given."""
    return [[paper, item, a[i], b[i], adj[i], (final or tuple(adj[j] or a[j] for j in range(3)))[i]] for i, item in enumerate(robredo.ITEMS)]


def write_items(root, rows):
    robredo.write_csv(items_frame(rows), Path(root) / robredo.ITEMS_PATH)


def test_the_items_file_is_read_strictly_and_an_absent_file_changes_nothing(tmp_path):
    assert robredo.read_items(tmp_path) is None and robredo.read_lookup(tmp_path) == {}
    write_items(tmp_path, three("P1", (LOW, PL, PH), (LOW, PL, PH)) + three("P2", (LOW, PL, PH), (LOW, HIGH, PH), adj=("", PH, "")))
    table = robredo.read_items(tmp_path)
    assert robredo.read_lookup(tmp_path) == {"P1": {"confounding": LOW, "exposure": PL, "outcome": PH}, "P2": {"confounding": LOW, "exposure": PH, "outcome": PH}}
    assert list(table.columns) == robredo.ITEMS_COLUMNS
    for broken in (three("P1", (LOW, PL, "unclear"), (LOW, PL, PH)),                          # a rating outside the four
                   three("P1", (LOW, PL, PH), (LOW, PL, PH))[:2],                              # a missing item
                   three("P1", (LOW, PL, PH), (LOW, HIGH, PH), adj=("", "", "")),             # the readers differ and nobody adjudicated
                   three("P1", (LOW, PL, PH), (LOW, PL, PH), final=(LOW, PL, HIGH))):         # a final that is not the shared rating
        write_items(tmp_path, broken)
        with pytest.raises(ValueError):
            robredo.read_items(tmp_path)


def test_apply_lays_the_ratings_over_the_papers_in_the_round_and_ignores_the_rest():
    linked = pd.DataFrame({"rob_confounding": [HIGH, LOW], "rob_exposure": [HIGH, LOW], "rob_outcome": [HIGH, LOW]}, index=["P1", "P2"])
    out = robredo.apply(linked, {"P1": {"confounding": PL, "exposure": PL, "outcome": PL}, "P9": {"confounding": HIGH, "exposure": HIGH, "outcome": HIGH}})
    assert out.loc["P1"].tolist() == [PL, PL, PL] and out.loc["P2"].tolist() == [LOW, LOW, LOW]
    assert linked.loc["P1"].tolist() == [HIGH, HIGH, HIGH]                                  # the input is not changed
    assert robredo.apply(linked, {}).equals(linked)


# ---- the collector --------------------------------------------------------------------------------------------------

TEXT = "The study recruited sprayers in one district and compared them with unexposed farmers who lived nearby and had a similar age profile and similar household income levels."


def write_reader(folder, rows, header=robredo.READER_COLUMNS, name="g.csv"):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / name, "w", encoding="utf-8", newline="") as handle:
        w = csv.writer(handle)
        w.writerow(header)
        w.writerows(rows)


def good(paper="P1"):
    return [[paper, "confounding", PL, "Age and sex are matched, but smoking is not mentioned."], [paper, "exposure", PH, "Exposure rests on a questionnaire alone."],
            [paper, "outcome", LOW, "Cases were confirmed by pathology."]]


EXPECTED = robredo.expected_pairs(["P1"])


def test_the_collector_reads_a_sound_file(tmp_path):
    write_reader(tmp_path, good())
    got = robredo.read_returned(tmp_path, EXPECTED, {"P1": TEXT})
    assert got["item"].tolist() == list(robredo.ITEMS) and got["rating"].tolist() == [PL, PH, LOW]


@pytest.mark.parametrize("what,rows,header", [
    ("a rating that is not one of the four", [["P1", "exposure", "high", "x y"]] + good()[:1] + good()[2:], None),
    ("an empty rating", [["P1", "exposure", "", "x y"]] + good()[:1] + good()[2:], None),
    ("an empty evidence cell", [["P1", "exposure", PH, ""]] + good()[:1] + good()[2:], None),
    ("an item that is not one of the three", [["P1", "selection", PH, "x y"]] + good(), None),
    ("a cut-off row", good()[:2] + [["P1", "outcome", LOW]], None),
    ("an extra cell", good()[:2] + [["P1", "outcome", LOW, "fine", "extra"]], None),
    ("an item given twice", good() + [["P1", "outcome", PL, "again"]], None),
    ("a missing item", good()[:2], None),
    ("a paper that was not sent", good() + [["P9", "outcome", LOW, "elsewhere"]], None),
    ("the wrong header", good(), ["paper", "item", "rating", "reason"]),
    ("an evidence sentence over the word limit", good()[:2] + [["P1", "outcome", LOW, " ".join(["word"] * (robredo.MAX_WORDS + 1))]], None),
    ("an evidence cell of two lines", good()[:2] + [["P1", "outcome", LOW, "one line\nanother line"]], None),
])
def test_the_collector_refuses_a_malformed_or_missing_cell_and_never_defaults(tmp_path, what, rows, header):
    write_reader(tmp_path, rows, header or robredo.READER_COLUMNS)
    with pytest.raises(ValueError):
        robredo.read_returned(tmp_path, EXPECTED, {"P1": TEXT})


def test_the_collector_refuses_a_sentence_that_repeats_fifteen_words_of_the_paper_and_allows_fourteen(tmp_path):
    words = TEXT.split()
    for n, ok in ((robredo.QUOTE_WORDS - 1, True), (robredo.QUOTE_WORDS, False)):
        rows = good()[:2] + [["P1", "outcome", LOW, "The text says: " + " ".join(words[2:2 + n]) + "."]]
        write_reader(tmp_path, rows)
        if ok:
            robredo.read_returned(tmp_path, EXPECTED, {"P1": TEXT})
        else:
            with pytest.raises(ValueError, match="consecutive words"):
                robredo.read_returned(tmp_path, EXPECTED, {"P1": TEXT})


def test_the_collector_needs_a_folder_with_a_csv(tmp_path):
    with pytest.raises(ValueError, match="no CSV"):
        robredo.read_returned(tmp_path / "nowhere", EXPECTED)
    (tmp_path / "empty").mkdir()
    with pytest.raises(ValueError, match="no CSV"):
        robredo.read_returned(tmp_path / "empty", EXPECTED)


def test_every_problem_is_reported_together(tmp_path):
    write_reader(tmp_path, [["P1", "exposure", "bad", "x y"], ["P1", "outcome", LOW, ""]])
    with pytest.raises(ValueError) as err:
        robredo.read_returned(tmp_path, EXPECTED, {"P1": TEXT})
    text = str(err.value)
    assert "rating 'bad'" in text and "evidence sentence is empty" in text and "have no row" in text


# ---- the comparison, the routing and the adjudication pack ----------------------------------------------------------

def reader_frame(rows):
    return pd.DataFrame(rows, columns=robredo.READER_COLUMNS)


A = reader_frame([["P1", "confounding", LOW, "a1"], ["P1", "exposure", PH, "a2"], ["P1", "outcome", PL, "a3"],
                  ["P2", "confounding", PH, "a4"], ["P2", "exposure", PH, "a5"], ["P2", "outcome", HIGH, "a6"]])
B = reader_frame([["P1", "confounding", LOW, "b1"], ["P1", "exposure", HIGH, "b2"], ["P1", "outcome", PL, "b3"],
                  ["P2", "confounding", PL, "b4"], ["P2", "exposure", PH, "b5"], ["P2", "outcome", HIGH, "b6"]])


def test_items_are_compared_by_code_and_only_the_differing_ones_are_routed():
    comparison = robredo.compare(A, B)
    assert comparison[["paper", "item", "agree"]].values.tolist() == [["P1", "confounding", "yes"], ["P1", "exposure", "no"], ["P1", "outcome", "yes"],
                                                                      ["P2", "confounding", "no"], ["P2", "exposure", "yes"], ["P2", "outcome", "yes"]]
    diff = robredo.differing(comparison, A, B)
    assert diff[["paper", "item", "evidenceA", "evidenceB"]].values.tolist() == [["P1", "exposure", "a2", "b2"], ["P2", "confounding", "a4", "b4"]]
    stats = robredo.agreement_stats(comparison)
    assert stats["n_items"] == 6 and stats["exact_percent"] == pytest.approx(100 * 4 / 6)
    assert stats["side_percent"] == pytest.approx(100 * 5 / 6)                              # PH against HIGH is the same side; PH against PL is not
    with pytest.raises(ValueError, match="different items"):
        robredo.compare(A, B.iloc[:-1])


def test_the_adjudication_pack_carries_the_same_prompt_both_readers_and_the_paper_and_only_the_differing_items():
    prompt = (ROOT / robredo.PROMPT_PATH).read_text(encoding="utf-8")
    comparison = robredo.compare(A, B)
    diff = robredo.differing(comparison, A, B)
    pack = robredo.adjudication_pack(prompt, "P1", "fulltext: full\nBody text.\n", diff[diff["paper"] == "P1"])
    assert pack.startswith(prompt.strip())
    assert "a2" in pack and "b2" in pack and f"`{PH}`" in pack and f"`{HIGH}`" in pack
    assert "Reader 1" in pack and "Reader 2" in pack and "readerA" not in pack and "reader A" not in pack
    assert "items to settle for this paper: `exposure`" in pack and "a1" not in pack and "b1" not in pack      # an agreed item is not in the pack
    assert pack.endswith("### P1\nfulltext: full\nBody text.\n")
    # the order of the two readers depends on the paper and item and is not always the same
    firsts = {robredo.adjudication_pack(prompt, f"P{i}", "x", diff[diff["paper"] == "P1"].assign(paper=f"P{i}")).find("a2") < robredo.adjudication_pack(
        prompt, f"P{i}", "x", diff[diff["paper"] == "P1"].assign(paper=f"P{i}")).find("b2") for i in range(12)}
    assert firsts == {True, False}


def test_final_items_take_the_readers_where_they_agree_and_the_adjudicator_where_they_differ_with_no_third_state():
    comparison = robredo.compare(A, B)
    adjudicated = reader_frame([["P1", "exposure", PL, "j1"], ["P2", "confounding", PH, "j2"]])
    items = robredo.final_items(comparison, adjudicated)
    assert list(items.columns) == robredo.ITEMS_COLUMNS
    assert items[["paper", "item", "adjudicated", "final"]].values.tolist() == [
        ["P1", "confounding", "", LOW], ["P1", "exposure", PL, PL], ["P1", "outcome", "", PL],
        ["P2", "confounding", PH, PH], ["P2", "exposure", "", PH], ["P2", "outcome", "", HIGH]]
    for wrong in (adjudicated.iloc[:1],                                                       # a differing item left unsettled
                  pd.concat([adjudicated, reader_frame([["P1", "outcome", LOW, "j3"]])]),    # an agreed item adjudicated anyway
                  None):
        with pytest.raises(ValueError, match="not the items the readers differ on"):
            robredo.final_items(comparison, wrong)
    same = robredo.compare(A, A)
    assert robredo.final_items(same, None)["adjudicated"].eq("").all()


def test_the_tiers_are_the_deposited_rule_on_the_final_ratings_and_keep_the_frozen_tier_before():
    scope = pd.DataFrame([["P1 | a", "P1", "registered", "full", "3"], ["P1 | b", "P1", "registered", "full", "3"], ["P2 | a", "P2", "backward", "full", "1"]], columns=robredo.SCOPE_COLUMNS)
    items = robredo.final_items(robredo.compare(A, B), reader_frame([["P1", "exposure", PL, "j"], ["P2", "confounding", PH, "j"]]))
    out = robredo.tiers(scope, items)
    assert out.values.tolist() == [["P1 | a", "3", "1"], ["P1 | b", "3", "1"], ["P2 | a", "1", "3"]]        # P1: low, low, low; P2: high, high, definitely high
    with pytest.raises(ValueError, match="no final rating"):
        robredo.tiers(scope.assign(paper=["P1", "P1", "P9"]), items)
    with pytest.raises(ValueError, match="not in the scope"):
        robredo.tiers(scope[scope["paper"] == "P1"], items)


def test_the_scope_is_the_tiered_main_layer_full_text_records_only():
    records = pd.DataFrame({"record_id": ["r1", "r2", "r3", "r4"], "paper": ["P1", "P1", "P2", "P3"], "source": ["registered", "registered", "backward", "registered"],
                            "fulltext_status": ["full", "full", "abstract_only", "full"], "layer": ["main", "main", "main", "biomarker"],
                            "rob_tier": ["3", "2", "not_assessable", "checklist"]})
    scope = robredo.scope_from_records(records)
    assert scope["record_id"].tolist() == ["r1", "r2"] and scope["tier_before"].tolist() == ["3", "2"]
    with pytest.raises(ValueError, match="not a main-layer full-text"):
        robredo.scope_from_records(records.assign(fulltext_status="abstract_only", rob_tier="2"))


def test_batches_are_consecutive_and_balanced():
    groups = robredo.batches([f"p{i:02d}" for i in range(26)], 6)
    assert [len(k) for _, k in groups] == [5, 5, 4, 4, 4, 4] and [g for g, _ in groups][:2] == ["rob_b1", "rob_b2"]
    assert [p for _, k in groups for p in k] == sorted(f"p{i:02d}" for i in range(26))
    assert len(robredo.batches(["a", "b"], 6)) == 2


# ---- the script: packs, compare and apply on a small world ----------------------------------------------------------

PAPER_TEXT = "Methods. Workers were interviewed. Results follow. " + " ".join(f"token{i}" for i in range(60))


def small_root(tmp_path):
    """A repository root with the prompt, a combined-records table and the papers of two scope papers (P1 registered, P2 backward) and one paper out of scope."""
    root = tmp_path / "repo"
    (root / "docs" / "prompts").mkdir(parents=True)
    (root / "docs" / "prompts" / "rob_redo.md").write_text((ROOT / "docs" / "prompts" / "rob_redo.md").read_text(encoding="utf-8"), encoding="utf-8")
    for name in ("extract.md",):
        (root / "docs" / "prompts" / name).write_text("# extract\n", encoding="utf-8")
    (root / "docs" / "EXTRACTION_FORM.md").write_text("# form\n", encoding="utf-8")
    records = pd.DataFrame({"record_id": ["P1 | ddt | haem", "P1 | ddt | brca", "P2 | mal | pd", "P3 | x | y"], "paper": ["P1", "P1", "P2", "P3"],
                            "source": ["registered", "registered", "backward", "registered"], "fulltext_status": ["full", "full", "full", "abstract_only"],
                            "layer": "main", "rob_tier": ["3", "3", "2", "not_assessable"]})
    (root / "data" / "extraction").mkdir(parents=True)
    records.to_csv(root / "data" / "extraction" / "records_combined.csv", index=False)
    papers = {k: {"key": k, "fulltext_status": "full", "text": PAPER_TEXT, "abstract": "", "title": ""} for k in ("P1", "P2")}
    return root, papers


def sound(paper, ratings, evidence="The paper describes it."):
    return [[paper, item, r, f"{evidence} ({paper} {item})"] for item, r in zip(robredo.ITEMS, ratings)]


def test_packs_scope_compare_and_apply_end_to_end_and_apply_is_idempotent(tmp_path):
    root, papers = small_root(tmp_path)
    scope = redo.scope_for(root)
    assert scope["record_id"].tolist() == ["P1 | ddt | brca", "P1 | ddt | haem", "P2 | mal | pd"] and scope["tier_before"].tolist() == ["3", "3", "2"]
    counts = redo.build_packs(root, scope, papers, n_batches=2)
    assert counts == {"papers": 2, "groups": 2}
    d = redo._dirs(root)
    packs = sorted(p.name for p in d["packs"].glob("*.txt"))
    assert packs == ["P1.txt".replace("P1", redo._file_name("P1")), "P2.txt".replace("P2", redo._file_name("P2"))] or len(packs) == 2
    text = (d["packs"] / f"{redo._file_name('P1')}.txt").read_text(encoding="utf-8")
    prompt = (root / robredo.PROMPT_PATH).read_text(encoding="utf-8").strip()
    assert text.startswith(prompt) and "### P1\nfulltext: full\n" in text and "token59" in text
    assert "rob_" not in text.replace("rob_redo", "")             # no earlier rating, no column of the extraction, in what a reader is given
    spec = json.loads(d["groups"].read_text(encoding="utf-8"))
    assert [g["papers"] for g in spec["readers"]["A"]["groups"]] == [["P1"], ["P2"]] and spec["readers"]["A"]["model"] == "sonnet" and spec["readers"]["B"]["model"] == "haiku"
    assert [g["files"] for g in spec["readers"]["A"]["groups"]] == [g["files"] for g in spec["readers"]["B"]["groups"]]          # the same packs
    assert all("readerA" in g["returned"] for g in spec["readers"]["A"]["groups"]) and all("readerB" in g["returned"] for g in spec["readers"]["B"]["groups"])
    for reader in "AB":
        brief = d["brief"][reader].read_text(encoding="utf-8")
        assert f"`readers.{reader}`" in brief and spec["readers"][reader]["brief"].endswith(f"READER_BRIEF_{reader}.md")
        assert "do not look at any other file" in brief.lower() and "tier" not in brief.lower().replace("tiers", "")

    # reader A and B: they differ on P1 exposure and P2 outcome
    write_reader(d["returned"]["A"], sound("P1", (LOW, PH, PL)) + sound("P2", (PH, PH, HIGH)), name="all.csv")
    write_reader(d["returned"]["B"], sound("P1", (LOW, HIGH, PL)) + sound("P2", (PH, PH, PH)), name="all.csv")
    stats = redo.compare_step(root)
    assert stats["differing_items"] == 2 and stats["papers_to_adjudicate"] == 2 and stats["n_items"] == 6
    adj = json.loads(d["adj_groups"].read_text(encoding="utf-8"))
    assert adj["items_to_settle"] == 2 and len(adj["files"]) == 2
    one = (d["adj_packs"] / f"{redo._file_name('P1')}.txt").read_text(encoding="utf-8")
    assert one.startswith(prompt) and "items to settle for this paper: `exposure`" in one and "token59" in one

    # apply refuses before the adjudicator has answered
    with pytest.raises(ValueError, match="no CSV"):
        redo.apply_step(root)
    assert not (root / robredo.ITEMS_PATH).exists() and not (root / robredo.TIERS_PATH).exists()
    write_reader(d["adj_returned"], [["P1", "exposure", PL, "Records give the exposure."], ["P2", "outcome", PH, "The outcome method is not reported."]], name="adjudication.csv")
    result = redo.apply_step(root)
    assert result["items"] == 6 and result["differing_items"] == 2 and result["records"] == 3
    items = pd.read_csv(root / robredo.ITEMS_PATH, dtype=str, keep_default_na=False)
    assert items[["paper", "item", "readerA", "readerB", "adjudicated", "final"]].values.tolist()[1] == ["P1", "exposure", PH, HIGH, PL, PL]
    tiers = pd.read_csv(root / robredo.TIERS_PATH, dtype=str, keep_default_na=False)
    assert tiers.values.tolist() == [["P1 | ddt | brca", "3", "1"], ["P1 | ddt | haem", "3", "1"], ["P2 | mal | pd", "2", "3"]]
    assert result["records_changed_tier"] == 3 and result["papers_changed_tier"] == 2
    assert robredo.read_lookup(root)["P1"] == {"confounding": LOW, "exposure": PL, "outcome": PL}            # and the readers' lookup reads it back

    # idempotent: the same inputs give the same bytes, and the frozen scope is not rewritten from the changed tables
    first = [(root / p).read_bytes() for p in (robredo.ITEMS_PATH, robredo.TIERS_PATH, robredo.SCOPE_PATH)]
    assert redo.apply_step(root) == result
    assert [(root / p).read_bytes() for p in (robredo.ITEMS_PATH, robredo.TIERS_PATH, robredo.SCOPE_PATH)] == first
    assert redo.scope_for(root)["tier_before"].tolist() == ["3", "3", "2"]


def test_packs_refuse_to_be_written_again_over_reader_rows_and_a_paper_without_full_text(tmp_path):
    root, papers = small_root(tmp_path)
    scope = redo.scope_for(root)
    with pytest.raises(ValueError, match="no full text"):
        redo.build_packs(root, scope, {**papers, "P2": {**papers["P2"], "fulltext_status": "abstract_only"}})
    redo.build_packs(root, scope, papers, n_batches=1)
    write_reader(redo._dirs(root)["returned"]["A"], sound("P1", (LOW, LOW, LOW)) + sound("P2", (LOW, LOW, LOW)))
    with pytest.raises(ValueError, match="orphan"):
        redo.build_packs(root, scope, papers)


def test_a_reader_file_that_quotes_the_paper_is_refused_by_compare(tmp_path):
    root, papers = small_root(tmp_path)
    redo.build_packs(root, redo.scope_for(root), papers, n_batches=1)
    d = redo._dirs(root)
    quote = " ".join(PAPER_TEXT.split()[10:10 + robredo.QUOTE_WORDS])
    write_reader(d["returned"]["A"], [["P1", "confounding", LOW, quote]] + sound("P1", (LOW, LOW, LOW))[1:] + sound("P2", (LOW, LOW, LOW)))
    write_reader(d["returned"]["B"], sound("P1", (LOW, LOW, LOW)) + sound("P2", (LOW, LOW, LOW)))
    with pytest.raises(ValueError, match="reader A.*consecutive words"):
        redo.compare_step(root)


def test_when_the_readers_agree_on_everything_nothing_goes_to_the_adjudicator_and_a_stray_adjudication_is_refused(tmp_path):
    root, papers = small_root(tmp_path)
    redo.build_packs(root, redo.scope_for(root), papers, n_batches=1)
    d = redo._dirs(root)
    for reader in "AB":
        write_reader(d["returned"][reader], sound("P1", (LOW, PL, PH)) + sound("P2", (PH, PH, PH)))
    assert redo.compare_step(root)["differing_items"] == 0 and not list(d["adj_packs"].glob("*.txt"))
    result = redo.apply_step(root)
    assert result["differing_items"] == 0
    assert pd.read_csv(root / robredo.TIERS_PATH, dtype=str, keep_default_na=False)["tier_after"].tolist() == ["2", "2", "3"]
    write_reader(d["adj_returned"], [["P1", "exposure", LOW, "x"]], name="adjudication.csv")
    with pytest.raises(ValueError, match="nothing was asked"):
        redo.apply_step(root)


def test_rebuild_problems_name_a_record_that_does_not_carry_its_new_tier():
    tier_table = pd.DataFrame([["r1", "3", "2"], ["r2", "3", "1"], ["r3", "2", "2"]], columns=robredo.TIERS_COLUMNS)
    records = pd.DataFrame({"record_id": ["r1", "r2"], "rob_tier": ["2", "3"]})
    problems = robredo.rebuild_problems(records, tier_table)
    assert len(problems) == 2 and "r2" in problems[0] and "r3" in problems[1]
    assert robredo.rebuild_problems(records.assign(rob_tier=["2", "1"]), tier_table.iloc[:2]) == []


# ---- the prompt -----------------------------------------------------------------------------------------------------

def test_the_prompt_is_the_handbooks_four_ratings_with_its_own_anchors_and_nothing_from_the_check():
    text = (ROOT / "docs" / "prompts" / "rob_redo.md").read_text(encoding="utf-8")
    for rating in robredo.RATINGS:
        assert f"`{rating}`" in text
    for item in robredo.ITEMS:
        assert f"`{item}`" in text
    # the handbook's own anchors (Table 4, p. 36): direct and indirect evidence, and "not reported"
    for anchor in ("direct evidence of low risk of bias practices", "indirect evidence of low risk of bias practices", "indirect evidence of high risk of bias practices",
                   "insufficient information", "direct evidence of high risk of bias practices", "not reported"):
        assert anchor in text
    assert "paper,item,rating,evidence" in text and str(robredo.MAX_WORDS) in text and str(robredo.QUOTE_WORDS) in text
    # blind to the author's check and to its sample: nothing in the prompt names either, or any paper, or any earlier rating
    lowered = text.lower()
    for forbidden in ("author check", "author's check", "sample", "pmid", "doi:", "rob_tier", "tier 3 is", "disagree"):
        assert forbidden not in lowered, forbidden
    assert not re.search(r"\bP\d{3}\b", text)
    assert "key items" in lowered and "ohat" in lowered


def test_the_adjudicator_pack_adds_only_the_fixed_preface_to_the_same_prompt():
    prompt = (ROOT / "docs" / "prompts" / "rob_redo.md").read_text(encoding="utf-8").strip()
    diff = pd.DataFrame([{"paper": "P1", "item": "exposure", "readerA": LOW, "readerB": PH, "evidenceA": "e1", "evidenceB": "e2"}])
    pack = robredo.adjudication_pack(prompt, "P1", "body\n", diff)
    assert pack.split("\n\n---\n\n", 1)[0] == prompt.split("\n\n---\n\n", 1)[0] or pack.startswith(prompt)
    assert robredo.ADJUDICATION_PREFACE in pack and "no third answer" in robredo.ADJUDICATION_PREFACE


def test_the_script_calls_the_import_guard_first_and_is_not_run_in_isolated_mode(monkeypatch):
    assert "assert_pem_is_local()" in (ROOT / "src" / "21_rob_redo.py").read_text(encoding="utf-8")
    assert "python -I" not in redo.__doc__ and "python src/21_rob_redo.py" in redo.__doc__
    calls = []
    monkeypatch.setattr(redo, "assert_pem_is_local", lambda: calls.append(1) or (_ for _ in ()).throw(ImportError("x")))
    with pytest.raises(ImportError):
        redo.main([])
    assert calls == [1]
