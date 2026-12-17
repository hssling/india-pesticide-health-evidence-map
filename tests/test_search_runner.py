"""The Phase 2 search runner (src/02_search.py). The module name starts with a digit, so it is loaded with importlib."""
import importlib
import json
import logging
import shutil
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import pytest

from pem.fetch import EPMC, EPMC_POST
from pem.queries import build_queries
from pem.search import Record, dedupe

ROOT = Path(__file__).resolve().parents[1]
runner = importlib.import_module("02_search")  # src/ is on the path (pytest.ini); import_module accepts a digit-led name
records_table, run = runner.records_table, runner.run
QUERIES = build_queries(ROOT / "data" / "search" / "evidence_map.yaml")
# The three counts of the Zenodo deposit (docs/ANALYSIS_PLAN.md lines 558 and 579) and, apart, the Phase 2 baseline (DEV-3)
DEPOSITED = {"main_pubmed": 1810, "main_europepmc": 1796, "biomarker_europepmc": 1142}
BASELINE = {"biomarker_pubmed": 1230}
OK = lambda query, post=None: {"smoke_hit_count": 1, "registered_hit_count": 2}  # noqa: E731  (2 = the fakes' main_europepmc count)


def rec(pmid="", doi="", title="T", year="2020", sources=None, abstract="", **kw):
    return Record("", pmid, doi, title, year, "J", abstract, set(sources or ()), **kw)


def boom(query, post=None):
    raise RuntimeError("Europe PMC is down")


# What each registered search returns from the fake services (PMIDs). PMID 1 is in both main searches, PMID 2 is found by
# the PubMed main and biomarker searches, PMID 4 only by the biomarker PubMed search.
PUBMED = {"main_pubmed": ["1", "2"], "biomarker_pubmed": ["2", "4"]}
EPMC_IDS = {"main_europepmc": ["1", "3"], "biomarker_europepmc": ["3"]}
FAKE_COUNTS = {"main_pubmed": 2, "main_europepmc": 2, "biomarker_pubmed": 2, "biomarker_europepmc": 1}


def pubmed_xml(pmids):
    return "<PubmedArticleSet>" + "".join(
        f'<PubmedArticle><MedlineCitation><PMID Version="1">{p}</PMID><Article><Journal><ISOAbbreviation>J</ISOAbbreviation>'
        f'<JournalIssue><PubDate><Year>2020</Year></PubDate></JournalIssue></Journal><ArticleTitle>Title {p}</ArticleTitle>'
        f'<Abstract><AbstractText>Abstract {p}.</AbstractText></Abstract><Language>eng</Language></Article></MedlineCitation>'
        f'</PubmedArticle>' for p in pmids) + "</PubmedArticleSet>"


class Services:
    """Fake transports: get(url) and post(url, body) answer as PubMed and Europe PMC would, and log every call. A short
    query goes by GET, a long one by POST, as in pem.fetch; `queries` says which string is which."""

    def __init__(self, queries=QUERIES):
        self.calls, self.queries = [], queries

    def _which(self, text, table):
        return next(ids for key, ids in table.items() if quote(self.queries[key]) in text)

    def _answer(self, url, text):
        if url.startswith(EPMC) or url == EPMC_POST:
            ids = self._which(text, EPMC_IDS)
            result = [{"id": p, "source": "MED", "pmid": p, "title": f"Title {p}", "pubYear": "2020",
                       "abstractText": f"Abstract {p}.", "language": "eng"} for p in ids]
            return json.dumps({"hitCount": len(ids), "nextCursorMark": "*", "resultList": {"result": result}})
        ids = self._which(text, PUBMED)
        return json.dumps({"esearchresult": {"count": str(len(ids)), "idlist": ids}})

    def get(self, url):
        self.calls.append(url)
        if "efetch.fcgi" in url:
            return pubmed_xml(url.split("id=")[1].split("&")[0].split(","))
        return self._answer(url, url)

    def post(self, url, body):
        self.calls.append(url)
        return self._answer(url, body)


def set_counts(monkeypatch, counts):
    """Expect `counts`: the three deposited keys go to REGISTERED_COUNTS, biomarker_pubmed to PHASE2_BASELINE_COUNTS."""
    monkeypatch.setattr(runner, "REGISTERED_COUNTS", {k: v for k, v in counts.items() if k != "biomarker_pubmed"})
    monkeypatch.setattr(runner, "PHASE2_BASELINE_COUNTS", {k: v for k, v in counts.items() if k == "biomarker_pubmed"})


@pytest.fixture
def root(tmp_path):
    (tmp_path / "data" / "search").mkdir(parents=True)
    shutil.copy(ROOT / "data" / "search" / "evidence_map.yaml", tmp_path / "data" / "search" / "evidence_map.yaml")
    return tmp_path


@pytest.fixture
def fake_counts(monkeypatch):
    """The fakes return 2, 2, 2 and 1 records, not the registered 1,810 and so on: expect those counts instead."""
    set_counts(monkeypatch, FAKE_COUNTS)


def go(root, today="2026-12-18", preflight=OK, **kw):
    services = Services()
    run(preflight=preflight, get=services.get, post=services.post, today=today, root=root, **kw)
    return services


# ---- the preflight gate ---------------------------------------------------------------------------------------------

def test_preflight_runs_before_any_search(root):
    # a preflight that raises must stop the run before any fetcher is called
    calls = []
    with pytest.raises(RuntimeError):
        run(preflight=boom, get=lambda u: calls.append(u), post=lambda u, b: calls.append(u), today="2026-12-18", root=root)
    assert calls == []
    assert not (root / "data" / "search" / "records.csv").exists()


@pytest.mark.parametrize("reply", [{"smoke_hit_count": 1}, {"registered_hit_count": "74"}, {"registered_hit_count": None},
                                   {"registered_hit_count": True}, {"registered_hit_count": 17.0}, None, 74])
def test_a_preflight_without_an_integer_registered_count_stops_the_run(root, reply):
    calls = []
    with pytest.raises(RuntimeError):
        run(preflight=lambda q, post=None: reply, get=lambda u: calls.append(u), post=lambda u, b: calls.append(u),
            today="2026-12-18", root=root)
    assert calls == []


@pytest.mark.parametrize("count", [0, -1, -1796])
def test_a_preflight_count_that_is_not_positive_stops_the_run(root, count):
    calls = []
    with pytest.raises(RuntimeError, match="positive"):
        run(preflight=lambda q, post=None: {"registered_hit_count": count}, get=lambda u: calls.append(u),
            post=lambda u, b: calls.append(u), today="2026-12-18", root=root)
    assert calls == []


@pytest.mark.parametrize("count", [74, 1796 - 91, 1796 + 91, 5000])
def test_a_preflight_count_outside_the_registered_band_stops_the_run(root, count):
    # the Phase 1 fault: the registered main_europepmc string once counted 74 instead of 1,796. The real constants are used.
    calls = []
    with pytest.raises(RuntimeError) as error:
        run(preflight=lambda q, post=None: {"registered_hit_count": count}, get=lambda u: calls.append(u),
            post=lambda u, b: calls.append(u), today="2026-12-18", root=root)
    assert all(x in str(error.value) for x in ("main_europepmc", "1796", str(count)))
    assert calls == []


@pytest.mark.parametrize("count", [1796, 1796 - 89, 1796 + 89])
def test_a_preflight_count_inside_the_registered_band_passes_the_gate(count):
    assert runner._checked_preflight(lambda q, post=None: {"registered_hit_count": count}, "q", None) == count


def test_preflight_is_given_the_registered_europe_pmc_main_string_and_the_post_transport(root, fake_counts):
    seen = []
    services = Services()
    run(preflight=lambda q, post=None: seen.append((q, post)) or {"registered_hit_count": 2}, get=services.get,
        post=services.post, today="2026-12-18", root=root)
    assert seen == [(QUERIES["main_europepmc"], services.post)]


# ---- the registered counts ------------------------------------------------------------------------------------------

def test_the_registered_counts_are_the_three_of_the_deposit_and_the_tolerance_is_five_per_cent():
    assert runner.REGISTERED_COUNTS == DEPOSITED and runner.COUNT_TOLERANCE == 0.05
    assert "biomarker_pubmed" not in runner.REGISTERED_COUNTS  # the deposit holds no PubMed biomarker count


def test_the_pubmed_biomarker_expectation_is_a_phase_2_baseline_and_is_not_called_registered():
    # counted live on 17 December 2026 (1,230; 1,224 had been seen in Phase 1), recorded as DEV-3, not in the deposit
    assert runner.PHASE2_BASELINE_COUNTS == BASELINE
    assert runner.count_provenance("biomarker_pubmed") == "phase2_baseline" != "registered"
    assert [runner.count_provenance(k) for k in DEPOSITED] == ["registered"] * 3
    assert runner.expected_count("biomarker_pubmed") == 1230
    assert {k: runner.expected_count(k) for k in DEPOSITED} == DEPOSITED


def test_the_baseline_constant_is_commented_as_outside_the_deposit_and_logged_as_dev_3():
    source = (ROOT / "src" / "02_search.py").read_text(encoding="utf-8")
    comment = source[:source.index("PHASE2_BASELINE_COUNTS = ")][-800:]
    assert "not part of the deposit" in comment and "DEV-3" in comment


@pytest.mark.parametrize("count, inside", [(1810, True), (1810 - 90, True), (1810 + 90, True), (1810 - 91, False),
                                           (1810 + 91, False), (74, False), (0, False)])
def test_the_band_is_five_per_cent_either_side_of_the_registered_count(count, inside):
    assert runner.within_band(count, 1810) is inside


@pytest.mark.parametrize("key, hits, expected", [
    ("main_pubmed", 2, 100),            # far below the band
    ("biomarker_pubmed", 2, 1),         # above the band
    ("main_europepmc", 2, 3),           # a third lower than registered
    ("biomarker_europepmc", 1, 74)])
def test_a_search_whose_hit_count_is_outside_its_band_stops_the_run_and_writes_nothing(root, monkeypatch, key, hits, expected):
    set_counts(monkeypatch, {**FAKE_COUNTS, key: expected})
    with pytest.raises(RuntimeError) as error:
        go(root)
    assert key in str(error.value) and str(expected) in str(error.value) and str(hits) in str(error.value)
    assert not (root / "data" / "search" / "records.csv").exists()
    assert not (root / "outputs" / "search_log.csv").exists()


def test_a_hit_count_inside_the_band_is_accepted_without_being_equal(root, monkeypatch):
    monkeypatch.setattr(runner, "COUNT_TOLERANCE", 0.5)
    set_counts(monkeypatch, {**FAKE_COUNTS, "main_pubmed": 3})  # service says 2: 1 off, band 1.5
    go(root)
    log = pd.read_csv(root / "outputs" / "search_log.csv")
    assert list(log["hit_count"]) == [2, 2, 2, 1]


def test_the_opt_out_logs_a_loud_warning_and_the_run_completes(root, monkeypatch, caplog):
    set_counts(monkeypatch, {**FAKE_COUNTS, "main_pubmed": 100, "biomarker_europepmc": 74})
    with caplog.at_level(logging.WARNING):
        go(root, preflight=lambda q, post=None: {"registered_hit_count": 74}, allow_count_drift=True)
    warned = [r for r in caplog.records if r.levelno >= logging.WARNING]
    text = " ".join(r.getMessage() for r in warned)
    assert "main_pubmed" in text and "100" in text and "biomarker_europepmc" in text and "main_europepmc" in text
    assert (root / "data" / "search" / "records.csv").exists() and (root / "outputs" / "search_log.csv").exists()


def test_the_opt_out_is_off_by_default_and_does_not_excuse_a_malformed_preflight(root):
    import inspect
    assert inspect.signature(run).parameters["allow_count_drift"].default is False
    for bad in (0, -3, True, "74"):
        with pytest.raises(RuntimeError):
            go(root, preflight=lambda q, post=None, bad=bad: {"registered_hit_count": bad}, allow_count_drift=True)


def test_the_opt_out_is_documented_as_needing_a_dated_deviation_entry():
    assert "DEVIATIONS.md" in runner.run.__doc__


# ---- records_table --------------------------------------------------------------------------------------------------

def test_records_table_has_no_layer_column():
    # layer comes from the outcome group, never from which query found the record
    assert "layer" not in records_table([rec(pmid="1")]).columns


def test_records_table_columns_are_the_registered_ones():
    assert list(records_table([rec(pmid="1")]).columns) == [
        "key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources"]


def test_a_record_found_by_both_queries_is_one_row_keeping_both_sources():
    table = records_table(dedupe([rec(pmid="1", sources={"pubmed"}), rec(pmid="1", sources={"europepmc"})]))
    assert len(table) == 1 and table.loc[0, "sources"] == "europepmc;pubmed"


def test_pub_types_are_joined_and_other_fields_are_written_as_given():
    table = records_table([rec(pmid="9", doi="10.1/x", pub_types=("Journal Article", "Review"), language="eng;hin",
                               pmcid="PMC5")])
    assert table.loc[0, "pub_types"] == "Journal Article;Review"
    assert (table.loc[0, "pmid"], table.loc[0, "doi"], table.loc[0, "language"], table.loc[0, "pmcid"]) == (
        "9", "10.1/x", "eng;hin", "PMC5")


def test_records_table_is_a_pure_function_of_its_argument():
    records = [rec(pmid="1", sources={"pubmed"}, pub_types=("Review",))]
    first = records_table(records)
    assert records_table(records).equals(first)
    assert records[0].sources == {"pubmed"} and records[0].pub_types == ("Review",)  # the argument is not altered


def test_abstracts_are_not_written_to_the_committed_table():
    assert "abstract" not in records_table([rec(abstract="x")]).columns


# ---- the three files ------------------------------------------------------------------------------------------------

def test_search_log_records_hit_count_and_retrieved_per_query(root, fake_counts):
    go(root)
    log = pd.read_csv(root / "outputs" / "search_log.csv", dtype={"search_date": str})
    assert list(log.columns) == ["source", "query_key", "search_date", "hit_count", "retrieved", "count_provenance"]
    assert len(log) == 4
    assert list(log["count_provenance"]) == ["registered", "registered", "phase2_baseline", "registered"]
    assert list(log["query_key"]) == ["main_pubmed", "main_europepmc", "biomarker_pubmed", "biomarker_europepmc"]
    assert list(log["source"]) == ["pubmed", "europepmc", "pubmed", "europepmc"]
    assert list(log["hit_count"]) == [2, 2, 2, 1] and list(log["retrieved"]) == [2, 2, 2, 1]


def test_hit_count_is_what_the_service_said_and_retrieved_is_what_came_back(root, monkeypatch):
    # the two are logged apart and never reconciled: a gap is the signal that a search was truncated
    def truncated(source, said):
        def search(query, get, post=None, **kw):
            (post or get)("https://x/" + source, "")  # the service answers with its count; the fetcher returns fewer
            return [rec(pmid=str(n)) for n in range(2)]
        return search

    def post(url, body=""):
        return json.dumps({"esearchresult": {"count": "5", "idlist": []}} if url.endswith("pubmed")
                          else {"hitCount": 7, "resultList": {"result": []}})

    monkeypatch.setattr(runner, "search_pubmed", truncated("pubmed", 5))
    monkeypatch.setattr(runner, "search_europepmc", truncated("europepmc", 7))
    set_counts(monkeypatch, {"main_pubmed": 5, "biomarker_pubmed": 5, "main_europepmc": 7, "biomarker_europepmc": 7})
    run(preflight=lambda q, p=None: {"registered_hit_count": 7}, get=post, post=post, today="2026-12-18", root=root)
    log = pd.read_csv(root / "outputs" / "search_log.csv")
    assert list(log["hit_count"]) == [5, 7, 5, 7] and list(log["retrieved"]) == [2, 2, 2, 2]


def test_a_short_query_goes_by_get_and_its_count_is_read_from_that_path(root, monkeypatch):
    # the registered strings are thousands of characters and go by POST; a short one goes by GET (esearch and hitCount)
    short = {"main_pubmed": "alpha", "main_europepmc": "bravo", "biomarker_pubmed": "charlie", "biomarker_europepmc": "delta"}
    (root / "data" / "search" / "evidence_map.yaml").write_text(
        "".join(f"{k}: {v}\n" for k, v in short.items()) + "handsearch_targets: []\n", encoding="utf-8")
    set_counts(monkeypatch, FAKE_COUNTS)
    services = Services(queries=short)
    run(preflight=OK, get=services.get, post=None, today="2026-12-18", root=root)  # post=None: any POST would fail
    log = pd.read_csv(root / "outputs" / "search_log.csv")
    assert list(log["hit_count"]) == [2, 2, 2, 1] and list(log["retrieved"]) == [2, 2, 2, 1]
    assert any("esearch.fcgi" in c for c in services.calls) and any(c.startswith(EPMC) for c in services.calls)


def test_one_search_date_on_every_row_of_the_log(root, fake_counts):
    go(root, today="2026-12-18")
    log = pd.read_csv(root / "outputs" / "search_log.csv", dtype={"search_date": str})
    assert set(log["search_date"]) == {"2026-12-18"}


@pytest.mark.parametrize("today", ["17/12/2026", "2026-13-01", "2026-12-32", "20261218", "2026-1-5", "", None, "today"])
def test_a_search_date_that_is_not_an_iso_date_is_refused_before_anything_runs(root, today):
    calls = []
    with pytest.raises(ValueError):
        run(preflight=lambda q, post=None: calls.append(q), get=lambda u: calls.append(u), post=lambda u, b: calls.append(u),
            today=today, root=root)
    assert calls == [] and not (root / "outputs").exists()


def test_the_pool_is_deduplicated_across_all_four_searches_with_sources_unioned(root, fake_counts):
    go(root)
    table = pd.read_csv(root / "data" / "search" / "records.csv", dtype=str, keep_default_na=False)
    assert sorted(table["pmid"]) == ["1", "2", "3", "4"]
    assert dict(zip(table["pmid"], table["sources"])) == {
        "1": "europepmc;pubmed", "2": "pubmed", "3": "europepmc", "4": "pubmed"}
    assert "layer" not in table.columns and "abstract" not in table.columns


def test_abstracts_go_to_the_git_ignored_jsonl_not_the_committed_csv(root, fake_counts):
    go(root)
    assert "Abstract" not in (root / "data" / "search" / "records.csv").read_text(encoding="utf-8")
    rows = [json.loads(x) for x in (root / "data_raw" / "search" / "records.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 4 and all(r["abstract"].startswith("Abstract") for r in rows)
    assert {"key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources", "abstract"} <= set(rows[0])
    assert "layer" not in rows[0]
    assert next(r for r in rows if r["pmid"] == "1")["sources"] == "europepmc;pubmed"


def test_the_jsonl_row_builder_is_importable_for_the_hand_search():
    # Task 2 merges its records into records.jsonl through this function: the same fields plus the abstract
    row = runner.raw_row(rec(pmid="5", abstract="Some text.", sources={"hand", "pubmed"}, pub_types=("Review",)))
    assert row == {**records_table([rec(pmid="5", sources={"hand", "pubmed"}, pub_types=("Review",))]).iloc[0].to_dict(),
                   "abstract": "Some text."}
    assert row["sources"] == "hand;pubmed" and "layer" not in row


def test_the_committed_table_must_be_read_as_text_to_keep_identifiers(root, monkeypatch):
    # a default read_csv turns PMID "007" into 7 and every empty field into NaN, which would silently break the retraction
    # check and full-text retrieval; the files are written so that dtype=str, keep_default_na=False reads them back exactly
    monkeypatch.setitem(PUBMED, "main_pubmed", ["007", "2"])
    set_counts(monkeypatch, FAKE_COUNTS)
    go(root)
    path = root / "data" / "search" / "records.csv"
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    assert "007" in set(table["pmid"]) and set(table["doi"]) == {""} and set(table["pmcid"]) == {""}
    assert "007" in path.read_text(encoding="utf-8")
    assert "007" not in set(pd.read_csv(path)["pmid"].astype(str))  # the trap the default read falls into


def test_data_raw_is_git_ignored():
    assert "data_raw/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_nothing_is_written_if_a_search_fails_part_way(root, fake_counts):
    services = Services()

    def failing_post(url, body):
        if quote(QUERIES["biomarker_europepmc"]) in body:
            raise RuntimeError("Europe PMC fell over")
        return services.post(url, body)

    with pytest.raises(RuntimeError):
        run(preflight=OK, get=services.get, post=failing_post, today="2026-12-18", root=root)
    assert not (root / "data" / "search" / "records.csv").exists()
    assert not (root / "outputs" / "search_log.csv").exists()
    assert not (root / "data_raw" / "search" / "records.jsonl").exists()


def test_a_band_failure_on_the_biomarker_pubmed_search_calls_its_expectation_a_baseline_not_registered(root, monkeypatch):
    set_counts(monkeypatch, {**FAKE_COUNTS, "biomarker_pubmed": 74})
    with pytest.raises(RuntimeError) as error:
        go(root)
    assert "Phase 2 baseline (not registered)" in str(error.value) and "74" in str(error.value)


# ---- the pool that 03_hand_search.py has added to is not silently overwritten ---------------------------------------------

def _seed_handsearch_pool(root, jsonl_only=False):
    """A pool as 03_hand_search.py leaves it: one record only the hand search found, one found by both, and its log."""
    records = [rec(pmid="500", title="Only the hand search", sources={"handsearch"}, abstract="HS text."),
               rec(pmid="2", title="Title 2", sources={"handsearch", "pubmed"}, abstract="Abstract 2.")]
    (root / "data_raw" / "search").mkdir(parents=True)
    (root / "outputs").mkdir(exist_ok=True)
    if not jsonl_only:
        records_table(records).to_csv(root / "data" / "search" / "records.csv", index=False, encoding="utf-8", lineterminator="\n")
    with open(root / "data_raw" / "search" / "records.jsonl", "w", encoding="utf-8", newline="\n") as handle:
        for r in records:
            handle.write(json.dumps(runner.raw_row(r), ensure_ascii=False) + "\n")
    (root / "outputs" / "handsearch_log.csv").write_text("journal,volume,issue,source,date_listed,n_items\nJ,1,1,x,2026-12-18,2\n",
                                                          encoding="utf-8")


def _snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("jsonl_only", [False, True])
def test_a_pool_holding_handsearch_records_is_refused_without_the_rebuild_flag(root, fake_counts, jsonl_only):
    _seed_handsearch_pool(root, jsonl_only)
    before = _snapshot(root)
    calls = []
    with pytest.raises(RuntimeError, match="--rebuild") as error:
        run(preflight=lambda q, post=None: calls.append(q), get=lambda u: calls.append(u), post=lambda u, b: calls.append(u),
            today="2026-12-18", root=root)
    assert "hand-search" in str(error.value) and calls == []  # refused before any request
    assert _snapshot(root) == before  # nothing overwritten, and the hand-search log still there


def test_the_rebuild_flag_discards_the_handsearch_records_and_their_stale_log(root, fake_counts):
    _seed_handsearch_pool(root)
    go(root, rebuild=True)
    table = pd.read_csv(root / "data" / "search" / "records.csv", dtype=str, keep_default_na=False)
    assert sorted(table["pmid"]) == ["1", "2", "3", "4"] and not any("handsearch" in s for s in table["sources"])
    assert not (root / "outputs" / "handsearch_log.csv").exists()  # it described records that are gone


def test_a_pool_without_handsearch_records_is_overwritten_as_before(root, fake_counts):
    go(root)
    go(root)  # a second run over the registered pool needs no flag
    assert len(pd.read_csv(root / "data" / "search" / "records.csv")) == 4


def test_the_rebuild_flag_is_on_the_command_line_with_help_that_says_what_it_discards(monkeypatch):
    seen = {}
    monkeypatch.setattr(runner, "run", lambda *a, **kw: seen.update(kw, args=a))
    runner.main(["2026-12-18", "--rebuild"])
    assert seen["rebuild"] is True and seen["allow_count_drift"] is False
    runner.main(["2026-12-18"])
    assert seen["rebuild"] is False
    assert "hand-search" in runner.REBUILD_HELP and "discard" in runner.REBUILD_HELP
    with pytest.raises(SystemExit) as usage:
        runner.main([])
    assert "--rebuild" in str(usage.value) and "discard" in str(usage.value)
