"""Phase 2, Task 19, part C: the outputs that three scripts label "committed" are tracked, and none carries copied source text.

`06_fulltext.py` ("committed: no text"), `05_retractions.py` ("committed: ids only") and `07_extract_batches.py` ("committed: values, no source text")
all promise that what they write holds no third-party prose, and the files were untracked and not ignored, so nothing kept the promise. They are
tracked now; these tests are what stands behind the promise.

WHICH RUN ON A CLEAN CHECKOUT. The length guard and its own fixture test read tracked files or tmp_path: they run everywhere. The verbatim-run
guard needs the stored full texts and abstracts under data_raw/ (git-ignored) and SKIPS on a clean checkout.

HOW DEEP THE LENGTH GUARD IS. It is a SIZE check: it catches a run that pastes a paragraph into a cell, not a short quotation, and it cannot see
what a 900-character value says. The claim "no source text" is stronger than that, so the second test measures the claim itself against the texts
(no value shares a 15-word verbatim run with any of them); on 19 December 2026 the longest verbatim run was between 12 and 14 words, a phrase such
as 'agricultural workers exposed to a mixture of pesticides', not prose."""
import csv
import glob
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# the committed outputs (nine of them in Task 19, thirteen since Task 25 added the tables 08 and 09 write); `adjudication_log.csv` is NOT among them because it is not committed
COMMITTED = ["data/fulltext/status.csv", "outputs/retractions.csv"] + [f"data/extraction/{n}.csv" for n in (
    "agreed", "disagreements", "manifest", "not_obtained", "pass1", "pass2", "rule_unrunnable",
    "records", "paper_status", "exclusions", "population_map")]
# the backward arm and its top-up (Task 28): the collected reader passes, and the tables the arm's reconcile writes and reads (`src/19_reconcile_backward.py`); the one file that holds the adjudicators'
# sentences, `adjudication_log_backward.csv`, is not committed and is not here (a test below asserts it)
ARM_COMMITTED = ([f"data/extraction/{n}{sfx}.csv" for sfx in ("_backward", "_backward_topup") for n in ("agreed", "disagreements", "manifest", "not_obtained", "pass1", "pass2", "rule_unrunnable")]
                 + [f"data/extraction/{n}_backward.csv" for n in ("paper_status", "records", "exclusions", "unresolved", "reconcile_counts", "india_basis", "provisional", "zero_row_includes",
                                                                   "eligibility_overrides")]
                 + ["data/extraction/india_basis_backward_sources.csv", "outputs/prisma_backward.csv", "outputs/log_normalisation_backward.csv"])
# Task 29 (DEV-25): the correction-notice check and the one table it feeds (ids, codes and dates; the PubMed and Crossref replies stay in git-ignored data_raw/)
NOTICE_COMMITTED = ["outputs/correction_notice_check.csv", "data/extraction/correction_notices_backward.csv"]
# Task 29 (DEV-25): the union grouping, its two comparisons and the author-check list, and the combined tables (ids, group ids, counts and codes; the grouper's returned files stay in git-ignored data_raw/)
UNION_COMMITTED = (["data/extraction/population_map_union.csv", "data/extraction/population_union_run1.csv"]
                   + [f"data/extraction/{n}_combined.csv" for n in ("records", "paper_status", "exclusions", "reconcile_counts")]
                   + [f"outputs/population_union_{n}.csv" for n in ("vs_registered", "vs_run1", "author_check")])
# Task 11 (DEV-26 addendum): the verification rows sent, the corrections and the direction re-check (values, codes and the controller's own grounds; the verifiers' sentences stay in git-ignored files)
VERIFY_COMMITTED = [f"data/verification/{n}.csv" for n in ("rows", "rows_backward", "corrections", "corrections_backward", "direction_recheck")]
COMMITTED = COMMITTED + ARM_COMMITTED + NOTICE_COMMITTED + UNION_COMMITTED + VERIFY_COMMITTED
LIMIT = 1000     # characters in any one cell
VERBATIM = 15    # words in a run copied from a source


def longest_value(path):
    """(length, column, first 60 characters) of the longest cell of a CSV file."""
    best = (0, "", "")
    with open(path, encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            for column, value in row.items():
                if value is not None and len(value) > best[0]:
                    best = (len(value), column, value[:60])
    return best


def too_long(path, limit=LIMIT):
    """The cells of a CSV file longer than `limit` characters, as (row number, column, length)."""
    found = []
    with open(path, encoding="utf-8", newline="") as handle:
        for number, row in enumerate(csv.DictReader(handle), 1):
            found += [(number, c, len(v)) for c, v in row.items() if v is not None and len(v) > limit]
    return found


def test_the_guard_flags_a_cell_of_a_thousand_and_one_characters_and_passes_a_thousand(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("key,notes\nk1," + "a" * LIMIT + "\nk2," + "b" * (LIMIT + 1) + "\n", encoding="utf-8")
    assert too_long(path) == [(2, "notes", LIMIT + 1)]
    assert longest_value(path)[:2] == (LIMIT + 1, "notes")


@pytest.mark.parametrize("name", COMMITTED)
def test_a_committed_output_holds_no_free_text_value_longer_than_a_thousand_characters(name):
    path = ROOT / name
    assert path.exists(), f"{name} must be tracked: three scripts call it committed"
    assert too_long(path) == [], f"{name} holds a value over {LIMIT} characters: copied source text must not be committed"


def _norm(text):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", text.lower())).strip()


_SOURCES = glob.glob(str(ROOT / "data_raw" / "fulltext" / "text" / "*")) + glob.glob(str(ROOT / "data_raw" / "fulltext" / "text_superseded" / "*")) + \
    glob.glob(str(ROOT / "data_raw" / "backward" / "screening_pool" / "data_raw" / "screening" / "batches" / "*" / "*.txt")) + \
    glob.glob(str(ROOT / "data_raw" / "fulltext" / "backward" / "text" / "*")) + glob.glob(str(ROOT / "data_raw" / "fulltext" / "backward_topup" / "text" / "*")) + \
    glob.glob(str(ROOT / "data_raw" / "extraction" / "batches_backward" / "pass1" / "*.txt")) + glob.glob(str(ROOT / "data_raw" / "extraction" / "batches_backward_topup" / "pass1" / "*.txt"))
# ^ the arm's stored texts and its reader packs (a pack holds the abstract of an abstract-only record: Task 28)


@pytest.mark.skipif(not _SOURCES, reason="data_raw/ is git-ignored: the stored full texts are absent from a clean checkout, so this guard does not run in CI")
def test_no_committed_value_shares_a_verbatim_run_of_fifteen_words_with_a_stored_source():
    corpus = ""
    for source in _SOURCES:
        corpus += " " + _norm(Path(source).read_text(encoding="utf-8", errors="ignore"))
    assert len(corpus) > 1_000_000, "the corpus is the stored full texts and abstracts: a near-empty one would let anything pass"
    found = []
    for name in COMMITTED:
        with open(ROOT / name, encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                for column, value in row.items():
                    words = _norm(value or "").split()
                    if len(words) >= VERBATIM and any(" ".join(words[i:i + VERBATIM]) in corpus for i in range(len(words) - VERBATIM + 1)):
                        found.append((name, column, value[:60]))
    assert found == [], f"{len(found)} value(s) share a {VERBATIM}-word run with a source text, e.g. {found[:2]}"


def test_the_arms_adjudication_log_is_not_tracked_and_is_ignored_either():
    """The arm's reconcile writes `data/extraction/adjudication_log_backward.csv` (the adjudicators' sentences again); like its registered twin it is git-ignored and not tracked."""
    import shutil
    import subprocess
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("git or the repository metadata is not available")
    name = "data/extraction/adjudication_log_backward.csv"
    tracked = subprocess.run(["git", "ls-files", "--", name], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    assert tracked == [] and name in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert name not in COMMITTED


def test_the_adjudication_log_is_not_tracked_and_is_ignored():
    """`data/extraction/adjudication_log.csv` is written by 09 and holds the adjudicators' explanatory sentences; one `reason` cell shares a 15-word run with a source text.
    The project rule against committing source text keeps it out: it is git-ignored and must not be tracked. (It is deliberately not in COMMITTED above.)"""
    import shutil
    import subprocess
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("git or the repository metadata is not available")
    name = "data/extraction/adjudication_log.csv"
    tracked = subprocess.run(["git", "ls-files", "--", name], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    assert tracked == [], f"{name} is tracked: it carries source text and must stay out of the repository"
    assert name in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
