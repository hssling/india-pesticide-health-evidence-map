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
# the final review's fix wave (DEV-28): the informational rows of the author hold (paper keys and the controller's own words) and the collapsed record ids
FIX_WAVE_COMMITTED = ["data/extraction/author_hold_informational.csv", "data/extraction/adjudication_log_public.csv", "data/extraction/adjudication_log_backward_public.csv",
                      "data/extraction/dev7_collapsed_records_combined.csv"]
COMMITTED = COMMITTED + ARM_COMMITTED + NOTICE_COMMITTED + UNION_COMMITTED + VERIFY_COMMITTED + FIX_WAVE_COMMITTED
# Task 31 (DEV-27): what 11_tables.py and 13_author_check.py write (the figures are PNGs). They are written by the controller's real run and committed after it, so each is guarded WHERE IT EXISTS
# (the next test, and the verbatim guard below); tests/test_tables_combined.py and tests/test_decisions.py run the same steps on fixtures and on a scratch copy of the real tables and apply the same size guard to what they write
STEP_OUTPUTS = [f"outputs/{n}.csv" for n in ("prisma", "table1", "table2", "table3", "table3_summary", "table3_tier2", "table4", "author_check_key", "author_check_result",
                                              "author_check_disagreements", "author_check_wrong_exclusions", "author_decisions")] + ["outputs/headline.json"]
# Task 35 (DEV-31): the EXPLORATORY analytics' tables (numbers, codes and pesticide, outcome and State names; no source text); `exploratory_headline.json` is the JSON guard's
EXPLORATORY_OUTPUTS = [f"outputs/exploratory_{n}.csv" for n in (
    "concentration", "concentration_indices", "status_evidence", "network_edges", "network_nodes", "network_summary", "hazard_frame", "hazard_pca", "hazard_space", "hazard_tests",
    "ca_class_outcome_counts", "ca_coordinates", "ca_inertia", "direction", "effects", "small_study", "dag_nodes", "dag_edges")] + ["outputs/exploratory_headline.json"]
STEP_OUTPUTS = STEP_OUTPUTS + EXPLORATORY_OUTPUTS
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


def _pool_titles():
    """The titles of the screening pools, committed (data/search/records.csv, records_backward.csv, records_backward_topup_kept.csv): Table 1's `title` column is exactly these."""
    titles = set()
    for n in ("records", "records_backward", "records_backward_topup_kept"):
        with open(ROOT / "data" / "search" / f"{n}.csv", encoding="utf-8", newline="") as handle:
            titles |= {row["title"] for row in csv.DictReader(handle)}
    return titles


@pytest.mark.skipif(not (ROOT / "outputs/table1.csv").exists(), reason="Table 1 is not written yet")
def test_table_1_titles_are_titles_of_the_committed_pools_and_nothing_else_is_exempt_from_the_verbatim_guard():
    with open(ROOT / "outputs/table1.csv", encoding="utf-8", newline="") as handle:
        titles = [row["title"] for row in csv.DictReader(handle)]
    assert titles and set(titles) <= _pool_titles()


def _present_step_outputs():
    return [n for n in STEP_OUTPUTS if (ROOT / n).exists()]


@pytest.mark.parametrize("name", STEP_OUTPUTS)
def test_a_step_output_holds_no_free_text_value_longer_than_a_thousand_characters_where_it_exists(name):
    path = ROOT / name
    if not path.exists():
        pytest.skip(f"{name} is not written yet: the controller's real run writes it")
    if name.endswith(".json"):
        import json
        values = []

        def walk(node):
            if isinstance(node, dict):
                for v in node.values():
                    walk(v)
            elif isinstance(node, list):
                for v in node:
                    walk(v)
            elif isinstance(node, str):
                values.append(node)
        walk(json.loads(path.read_text(encoding="utf-8")))
        assert [v[:40] for v in values if len(v) > LIMIT] == []
    else:
        assert too_long(path) == [], f"{name} holds a value over {LIMIT} characters: copied source text must not be committed"


def test_every_step_output_is_listed_for_the_guard():
    """The outputs the steps write are the ones listed: a step that gained an output would otherwise escape the guard."""
    import importlib
    ac = importlib.import_module("13_author_check")
    assert {Path(p).name for k, p in ac._paths(ROOT).items()} <= {Path(n).name for n in STEP_OUTPUTS} | {"author_check_workbook.xlsx"}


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
    for name in COMMITTED + [n for n in _present_step_outputs() if n.endswith(".csv")]:
        with open(ROOT / name, encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                for column, value in row.items():
                    if name == "outputs/table1.csv" and column == "title" and value in _pool_titles():
                        continue            # a paper's title is bibliographic data, already committed in data/search/records*.csv; every stored text begins with it, so it cannot pass a verbatim test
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
