"""The Phase 2 search runner (src/02_search.py). The module name starts with a digit, so it is loaded with importlib."""
import importlib
import json
import shutil
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import pytest

from pem.fetch import EPMC_POST
from pem.queries import build_queries
from pem.search import Record, dedupe

ROOT = Path(__file__).resolve().parents[1]
runner = importlib.import_module("02_search")  # src/ is on the path (pytest.ini); import_module accepts a digit-led name
records_table, run = runner.records_table, runner.run
QUERIES = build_queries(ROOT / "data" / "search" / "evidence_map.yaml")
OK = lambda query, post=None: {"smoke_hit_count": 1, "registered_hit_count": 1796}  # noqa: E731


def rec(pmid="", doi="", title="T", year="2020", sources=None, abstract="", **kw):
    return Record("", pmid, doi, title, year, "J", abstract, set(sources or ()), **kw)


def boom(query, post=None):
    raise RuntimeError("Europe PMC is down")


# What each registered search returns from the fake services (PMIDs). PMID 1 is in both main searches, PMID 2 is found by
# the PubMed main and biomarker searches, PMID 4 only by the biomarker PubMed search.
PUBMED = {"main_pubmed": ["1", "2"], "biomarker_pubmed": ["2", "4"]}
EPMC = {"main_europepmc": ["1", "3"], "biomarker_europepmc": ["3"]}


def pubmed_xml(pmids):
    return "<PubmedArticleSet>" + "".join(
        f'<PubmedArticle><MedlineCitation><PMID Version="1">{p}</PMID><Article><Journal><ISOAbbreviation>J</ISOAbbreviation>'
        f'<JournalIssue><PubDate><Year>2020</Year></PubDate></JournalIssue></Journal><ArticleTitle>Title {p}</ArticleTitle>'
        f'<Abstract><AbstractText>Abstract {p}.</AbstractText></Abstract><Language>eng</Language></Article></MedlineCitation>'
        f'</PubmedArticle>' for p in pmids) + "</PubmedArticleSet>"


class Services:
    """Fake transports: get(url) and post(url, body) answer as PubMed and Europe PMC would, and log every call."""

    def __init__(self):
        self.calls = []

    def _which(self, text, table):
        return next(ids for key, ids in table.items() if quote(QUERIES[key]) in text)

    def get(self, url):
        self.calls.append(url)
        if "efetch.fcgi" in url:
            return pubmed_xml(url.split("id=")[1].split("&")[0].split(","))
        raise AssertionError(f"unexpected GET {url[:80]}")

    def post(self, url, body):
        self.calls.append(url)
        if url == EPMC_POST:
            ids = self._which(body, EPMC)
            result = [{"id": p, "source": "MED", "pmid": p, "title": f"Title {p}", "pubYear": "2020",
                       "abstractText": f"Abstract {p}.", "language": "eng"} for p in ids]
            return json.dumps({"hitCount": len(ids), "nextCursorMark": "*", "resultList": {"result": result}})
        ids = self._which(body, PUBMED)
        return json.dumps({"esearchresult": {"count": str(len(ids)), "idlist": ids}})


@pytest.fixture
def root(tmp_path):
    (tmp_path / "data" / "search").mkdir(parents=True)
    shutil.copy(ROOT / "data" / "search" / "evidence_map.yaml", tmp_path / "data" / "search" / "evidence_map.yaml")
    return tmp_path


def go(root, today="2026-12-18", preflight=OK):
    services = Services()
    run(preflight=preflight, get=services.get, post=services.post, today=today, root=root)
    return services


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


def test_preflight_is_given_the_registered_europe_pmc_main_string_and_the_post_transport(root):
    seen = []
    services = Services()
    run(preflight=lambda q, post=None: seen.append((q, post)) or {"registered_hit_count": 1796}, get=services.get,
        post=services.post, today="2026-12-18", root=root)
    assert seen == [(QUERIES["main_europepmc"], services.post)]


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


def test_search_log_records_hit_count_and_retrieved_per_query(root):
    go(root)
    log = pd.read_csv(root / "outputs" / "search_log.csv", dtype={"search_date": str})
    assert list(log.columns) == ["source", "query_key", "search_date", "hit_count", "retrieved"] and len(log) == 4
    assert list(log["query_key"]) == ["main_pubmed", "main_europepmc", "biomarker_pubmed", "biomarker_europepmc"]
    assert list(log["source"]) == ["pubmed", "europepmc", "pubmed", "europepmc"]
    assert list(log["hit_count"]) == [2, 2, 2, 1] and list(log["retrieved"]) == [2, 2, 2, 1]


def test_one_search_date_on_every_row_of_the_log(root):
    go(root, today="2026-12-18")
    log = pd.read_csv(root / "outputs" / "search_log.csv", dtype={"search_date": str})
    assert set(log["search_date"]) == {"2026-12-18"}


def test_the_pool_is_deduplicated_across_all_four_searches_with_sources_unioned(root):
    go(root)
    table = pd.read_csv(root / "data" / "search" / "records.csv", dtype=str, keep_default_na=False)
    assert sorted(table["pmid"]) == ["1", "2", "3", "4"]
    assert dict(zip(table["pmid"], table["sources"])) == {
        "1": "europepmc;pubmed", "2": "pubmed", "3": "europepmc", "4": "pubmed"}
    assert "layer" not in table.columns and "abstract" not in table.columns


def test_abstracts_go_to_the_git_ignored_jsonl_not_the_committed_csv(root):
    go(root)
    assert "Abstract" not in (root / "data" / "search" / "records.csv").read_text(encoding="utf-8")
    rows = [json.loads(x) for x in (root / "data_raw" / "search" / "records.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 4 and all(r["abstract"].startswith("Abstract") for r in rows)
    assert {"key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources", "abstract"} <= set(rows[0])
    assert "layer" not in rows[0]
    assert next(r for r in rows if r["pmid"] == "1")["sources"] == "europepmc;pubmed"


def test_data_raw_is_git_ignored():
    assert "data_raw/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_nothing_is_written_if_a_search_fails_part_way(root):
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
