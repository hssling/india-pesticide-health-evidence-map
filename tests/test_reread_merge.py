"""Phase 2, Task 17: the re-read rows of the four repaired full texts supersede the first reading at READ time (DEV-11, DEV-14).

Standing rule 23: a returned adjudication file is never edited. The merge therefore drops a re-read paper's original rows as it reads
and logs each drop; nothing on disk changes."""
import hashlib
from pathlib import Path

import pandas as pd
import pytest

from pem import rereadmerge
from pem.evidence import EXTRACT_COLUMNS

ROOT = Path(__file__).resolve().parents[1]


def _row(paper, row_type, **given):
    row = {c: "" for c in EXTRACT_COLUMNS}
    row.update(paper=paper, row_type=row_type, **given)
    return row


def _paper(paper, eligibility, reason=""):
    return _row(paper, "paper", eligibility=eligibility, reason=reason, population=f"{paper} population")


def _assoc(paper, name, estimate="1.5"):
    return _row(paper, "association", pesticide_as_named=name, estimate=estimate)


def _write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=EXTRACT_COLUMNS).to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    return path


def _world(tmp_path):
    """Two returned files; pmid:1 (include, 3 rows: DDT, and lindane which the re-read LACKS) and pmid:2 (exclude, 1 row) are re-read; pmid:3 and pmid:4 are not."""
    returned = tmp_path / "returned"
    _write(returned / "adj_full_01_rows.csv", [_paper("pmid:1", "include"), _assoc("pmid:1", "DDT"), _assoc("pmid:1", "lindane", "9.9"),
                                               _paper("pmid:3", "include"), _assoc("pmid:3", "aldrin"), _assoc("pmid:3", "endrin")])
    _write(returned / "adj_full_02_rows.csv", [_paper("pmid:2", "exclude", "out_of_scope_outcome"), _paper("pmid:4", "exclude", "review")])
    reread = _write(tmp_path / "reread" / "reread_adj_rows.csv",
                    [_paper("pmid:1", "include"), _assoc("pmid:1", "DDT", "2.0"), _assoc("pmid:1", "HCH", "3.0"), _assoc("pmid:1", "dieldrin", "4.0"),
                     _paper("pmid:2", "include"), _assoc("pmid:2", "pesticides", "")])
    return returned, reread


def _hashes(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(folder).glob("*"))}


def test_a_re_read_paper_contributes_only_its_re_read_rows(tmp_path):
    # pmid:1 has 3 original rows, one of them (lindane) with no counterpart in the re-read, and 4 re-read rows: the merge yields exactly the 4.
    # A row-by-row merge (re-read wins where rows match, unmatched originals kept) would keep lindane and fail here.
    returned, reread = _world(tmp_path)
    rows, log = rereadmerge.merge_reread(returned, reread)
    one = rows[rows["paper"] == "pmid:1"]
    assert list(one["row_type"]) == ["paper", "association", "association", "association"]
    assert sorted(one.loc[one["row_type"] == "association", "pesticide_as_named"]) == ["DDT", "HCH", "dieldrin"]
    assert set(one["estimate"]) == {"", "2.0", "3.0", "4.0"}, "no first-reading value survives for a re-read paper"
    assert "lindane" not in set(one["pesticide_as_named"]) and "9.9" not in set(one["estimate"]), "an original row the re-read lacks is dropped, not kept"
    assert len(one) == 4
    assert set(one["source"]) == {"reread"}
    # the verdict of pmid:2 is the re-read's, not the first reading's
    assert rows.loc[(rows["paper"] == "pmid:2") & (rows["row_type"] == "paper"), "eligibility"].item() == "include"
    assert len(rows[rows["paper"] == "pmid:2"]) == 2


def test_the_returned_files_are_not_modified(tmp_path):
    returned, reread = _world(tmp_path)
    before, before_reread = _hashes(returned), _hashes(reread.parent)
    rereadmerge.merge_reread(returned, reread)
    assert _hashes(returned) == before
    assert _hashes(reread.parent) == before_reread
    assert sorted(before) == ["adj_full_01_rows.csv", "adj_full_02_rows.csv"], "nothing was added to the returned folder either"


def test_a_paper_with_no_re_read_is_untouched(tmp_path):
    returned, reread = _world(tmp_path)
    rows, _ = rereadmerge.merge_reread(returned, reread)
    three = rows[rows["paper"] == "pmid:3"]
    assert list(three["pesticide_as_named"]) == ["", "aldrin", "endrin"]
    assert set(three["source"]) == {"adj_full_01_rows.csv"}
    four = rows[rows["paper"] == "pmid:4"]
    assert len(four) == 1 and four["eligibility"].item() == "exclude" and four["reason"].item() == "review"
    original = pd.concat([pd.read_csv(p, dtype=str, keep_default_na=False) for p in sorted(returned.glob("*_rows.csv"))])
    original = original[original["paper"].isin(["pmid:3", "pmid:4"])]
    assert rows[rows["paper"].isin(["pmid:3", "pmid:4"])][EXTRACT_COLUMNS].reset_index(drop=True).equals(original.reset_index(drop=True))


def test_one_log_row_per_superseded_paper_with_counts_and_verdicts(tmp_path):
    returned, reread = _world(tmp_path)
    _, log = rereadmerge.merge_reread(returned, reread)
    assert list(log.columns) == rereadmerge.LOG_COLUMNS
    by = log.set_index("paper")
    assert sorted(by.index) == ["pmid:1", "pmid:2"]
    assert (by.loc["pmid:1", "original_rows"], by.loc["pmid:1", "reread_rows"]) == (3, 4)
    assert (by.loc["pmid:1", "original_eligibility"], by.loc["pmid:1", "reread_eligibility"], by.loc["pmid:1", "verdict_changed"]) == ("include", "include", "no")
    assert (by.loc["pmid:2", "original_rows"], by.loc["pmid:2", "reread_rows"]) == (1, 2)
    assert (by.loc["pmid:2", "original_eligibility"], by.loc["pmid:2", "reread_eligibility"], by.loc["pmid:2", "verdict_changed"]) == ("exclude", "include", "yes")
    assert by.loc["pmid:1", "original_file"] == "adj_full_01_rows.csv" and by.loc["pmid:2", "original_file"] == "adj_full_02_rows.csv"


def test_the_counts_before_and_after(tmp_path):
    returned, reread = _world(tmp_path)
    rows, _ = rereadmerge.merge_reread(returned, reread)
    before = rereadmerge.counts(rereadmerge.read_returned(returned))
    after = rereadmerge.counts(rows)
    assert before == {"papers": 4, "rows": 8, "include": 2, "exclude": 2}
    assert after == {"papers": 4, "rows": 10, "include": 3, "exclude": 1}


def test_a_re_read_paper_that_was_never_adjudicated_is_refused(tmp_path):
    returned, reread = _world(tmp_path)
    _write(reread, [_paper("pmid:99", "include")])
    with pytest.raises(ValueError, match="pmid:99"):
        rereadmerge.merge_reread(returned, reread)


def test_a_re_read_paper_without_exactly_one_paper_row_is_refused(tmp_path):
    returned, reread = _world(tmp_path)
    _write(reread, [_paper("pmid:1", "include"), _paper("pmid:1", "include")])
    with pytest.raises(ValueError, match="pmid:1"):
        rereadmerge.merge_reread(returned, reread)


def test_a_returned_file_with_the_wrong_header_is_refused(tmp_path):
    returned, reread = _world(tmp_path)
    (returned / "adj_full_03_rows.csv").write_text("paper,row_type\npmid:7,paper\n", encoding="utf-8")
    with pytest.raises(ValueError, match="adj_full_03_rows.csv"):
        rereadmerge.merge_reread(returned, reread)


def test_a_paper_in_two_returned_files_is_refused(tmp_path):
    returned, reread = _world(tmp_path)
    _write(returned / "adj_full_03_rows.csv", [_paper("pmid:3", "include")])
    with pytest.raises(ValueError, match="pmid:3"):
        rereadmerge.merge_reread(returned, reread)


def _agreed(tmp_path):
    """The papers both readers agreed on: pmid:5 include (1 association), pmid:6 exclude. Not in any adjudication file."""
    path = _write(tmp_path / "extraction" / "agreed.csv", [_paper("pmid:5", "include"), _assoc("pmid:5", "DDT"), _paper("pmid:6", "exclude", "review")])
    return path


def test_the_included_set_is_read_from_both_routes_not_from_adjudication_alone(tmp_path):
    # the miscount this pins: the adjudication files held 121 includes, the study held 128, because 7 agreed papers appear in no adjudication file
    returned, reread = _world(tmp_path)
    agreed = rereadmerge.read_agreed(_agreed(tmp_path))
    rows, _ = rereadmerge.merge_reread(returned, reread)
    original = rereadmerge.read_returned(returned)
    manifest = ["pmid:1", "pmid:2", "pmid:3", "pmid:4", "pmid:5", "pmid:6"]
    before = rereadmerge.study_counts(rereadmerge.study_papers(original, agreed, manifest))
    after = rereadmerge.study_counts(rereadmerge.study_papers(rows, agreed, manifest))
    assert rereadmerge.counts(original)["include"] == 2, "the adjudication files alone undercount"
    assert before == {"papers": 6, "include": 3, "exclude": 3, "include_adjudicated": 2, "include_agreed": 1}
    assert after == {"papers": 6, "include": 4, "exclude": 2, "include_adjudicated": 3, "include_agreed": 1}


def test_a_paper_on_both_routes_or_on_neither_is_refused(tmp_path):
    returned, reread = _world(tmp_path)
    rows, _ = rereadmerge.merge_reread(returned, reread)
    agreed = rereadmerge.read_agreed(_agreed(tmp_path))
    with pytest.raises(ValueError, match="both"):
        rereadmerge.study_papers(rows, rereadmerge.read_agreed(_write(tmp_path / "x" / "agreed.csv", [_paper("pmid:3", "include")])))
    with pytest.raises(ValueError, match="manifest"):
        rereadmerge.study_papers(rows, agreed, ["pmid:1", "pmid:2", "pmid:3", "pmid:4", "pmid:5", "pmid:6", "pmid:7"])
    with pytest.raises(ValueError, match="manifest"):
        rereadmerge.study_papers(rows, agreed, ["pmid:1", "pmid:2", "pmid:3", "pmid:4", "pmid:5"])


_REAL = ROOT / "data_raw" / "extraction" / "reread" / "adjudication" / "reread_adj_rows.csv"
_AGREED = ROOT / "data" / "extraction" / "agreed.csv"


@pytest.mark.skipif(not (_REAL.exists() and _AGREED.exists()), reason="data_raw/ is git-ignored: absent from a clean checkout, so this test does not run in CI (data/extraction/ is tracked since Task 19)")
def test_the_real_study_counts_over_both_routes():
    root = ROOT / "data_raw" / "extraction"
    returned = root / "adjudication" / "returned"
    rows, log = rereadmerge.merge_reread(returned, _REAL)
    original = rereadmerge.read_returned(returned)
    agreed = rereadmerge.read_agreed(_AGREED)
    manifest = pd.read_csv(ROOT / "data" / "extraction" / "manifest.csv", dtype=str, keep_default_na=False)["key"]
    # the returned folder holds adj_gap_01 (DEV-21: pmid:38449835, one paper, one row, EXCLUDE) since the targeted round: 190 -> 191 papers, 453 -> 454 rows, 69 -> 70 exclude
    assert rereadmerge.counts(original) == {"papers": 191, "rows": 454, "include": 121, "exclude": 70}
    assert rereadmerge.counts(rows) == {"papers": 191, "rows": 461, "include": 122, "exclude": 69}
    assert len(manifest) == 199 and len(agreed[agreed["row_type"] == "paper"]) == 9
    assert rereadmerge.study_counts(rereadmerge.study_papers(original, agreed, manifest)) == {
        "papers": 199, "include": 128, "exclude": 71, "include_adjudicated": 121, "include_agreed": 7}
    assert rereadmerge.study_counts(rereadmerge.study_papers(rows, agreed, manifest)) == {
        "papers": 199, "include": 129, "exclude": 70, "include_adjudicated": 122, "include_agreed": 7}
    assert sorted(log["paper"]) == ["pmid:23936670", "pmid:27688820", "pmid:29576811", "pmid:37508933"]
    assert (log["original_rows"].sum(), log["reread_rows"].sum()) == (14, 21)
    assert list(log.loc[log["verdict_changed"] == "yes", "paper"]) == ["pmid:37508933"]


def test_the_runner_writes_the_log_and_the_included_set_and_leaves_the_sources_alone(tmp_path):
    import importlib
    import shutil
    runner = importlib.import_module("15_reread_merge")
    returned, reread = _world(tmp_path / "fixture")
    root = tmp_path / "study"
    (root / runner.RETURNED).parent.mkdir(parents=True)
    (root / runner.REREAD).parent.mkdir(parents=True)
    shutil.copytree(returned, root / runner.RETURNED)
    shutil.copy(reread, root / runner.REREAD)
    (root / runner.AGREED).parent.mkdir(parents=True)
    shutil.copy(_agreed(tmp_path / "fixture"), root / runner.AGREED)
    pd.DataFrame({"key": [f"pmid:{i}" for i in range(1, 7)], "file": "", "fulltext_status": "full"}).to_csv(root / runner.MANIFEST, index=False)
    before = runner.hashes(root / runner.RETURNED, (root / runner.REREAD).parent)
    counts_before, counts_after, log = runner.build(root)
    assert runner.hashes(root / runner.RETURNED, (root / runner.REREAD).parent) == before
    assert counts_before["include"] == 3 and counts_after["include"] == 4
    included = pd.read_csv(root / "outputs" / "included_set.csv", dtype=str, keep_default_na=False)
    assert list(included["paper"]) == [f"pmid:{i}" for i in range(1, 7)]
    assert list(included.loc[included["eligibility"] == "include", "paper"]) == ["pmid:1", "pmid:2", "pmid:3", "pmid:5"]
    assert dict(zip(included["paper"], included["route"])) == {"pmid:1": "adjudicated", "pmid:2": "adjudicated", "pmid:3": "adjudicated",
                                                               "pmid:4": "adjudicated", "pmid:5": "agreed", "pmid:6": "agreed"}
    assert len(pd.read_csv(root / "outputs" / "reread_supersession_log.csv")) == 2 == len(log)
