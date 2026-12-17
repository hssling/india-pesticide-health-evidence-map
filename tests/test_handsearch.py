"""The hand search of five Indian journals (src/pem/handsearch.py and src/03_hand_search.py; DEV-1 and DEV-2)."""
import importlib
import json
import re
import shutil
from pathlib import Path

import pandas as pd
import pytest

from pem.handsearch import (LOG_COLUMNS, SOURCE_LABEL, issue_rows, journal_query, log_table, pesticide_block,
                            search_journal)
from pem.queries import build_queries
from pem.search import Record

ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "data" / "search" / "evidence_map.yaml"
QUERIES = build_queries(YAML)
TARGETS = QUERIES["handsearch_targets"]
runner = importlib.import_module("02_search")  # Task 1's module: the pool layout is reused, never copied
hand = importlib.import_module("03_hand_search")


def article(pmid, journal="Indian J Med Res", volume="1", issue="2", title=None, abstract=None, year="2010"):
    vol = f"<Volume>{volume}</Volume>" if volume else ""
    iss = f"<Issue>{issue}</Issue>" if issue else ""
    return (f'<PubmedArticle><MedlineCitation><PMID Version="1">{pmid}</PMID><Article><Journal><JournalIssue CitedMedium="Print">'
            f'{vol}{iss}<PubDate><Year>{year}</Year></PubDate></JournalIssue><ISOAbbreviation>{journal}</ISOAbbreviation></Journal>'
            f'<ArticleTitle>{title or "Title " + pmid}</ArticleTitle><Abstract><AbstractText>{abstract or "Abstract " + pmid}.'
            f'</AbstractText></Abstract><Language>eng</Language></Article></MedlineCitation></PubmedArticle>')


def xml(*articles):
    return "<PubmedArticleSet>" + "".join(articles) + "</PubmedArticleSet>"


XML_AHEAD_OF_PRINT = xml(article("9", volume="", issue=""))
ROWS_TWO_ISSUES = [{"pmid": "1", "journal": "Indian J Med Res", "volume": "5", "issue": "2"},
                   {"pmid": "2", "journal": "Indian J Med Res", "volume": "5", "issue": "2"},
                   {"pmid": "3", "journal": "Indian J Med Res", "volume": "5", "issue": "3"}]


# ---- the pure functions -----------------------------------------------------------------------------------------------

def test_pesticide_block_is_the_first_and_block_of_the_registered_string():
    block = pesticide_block(QUERIES["main_pubmed"])
    assert '"Pesticides"[Mesh]' in block
    assert "India" not in block and "cancer" not in block  # the two blocks DEV-1 drops


def test_the_block_is_the_leading_group_of_the_registered_string_itself():
    # derived from the deposited string, not re-assembled from the YAML term lists, so it cannot drift from it
    main = QUERIES["main_pubmed"]
    assert main.startswith("(" + pesticide_block(main) + ") AND (")
    assert "Neoplasms" not in pesticide_block(main) and "[ad]" not in pesticide_block(main)
    assert "Parkinson" not in pesticide_block(main)
    assert pesticide_block(main).count("[tiab]") > 272  # the pesticide terms and all 272 molecule names are in it


def test_the_block_follows_whatever_string_it_is_given():
    assert pesticide_block("((a OR b) OR c[Mesh]) AND (d) AND (e)") == "(a OR b) OR c[Mesh]"
    # a ") AND (" nested inside the leading group, or inside a quoted phrase, is not the top-level split
    assert pesticide_block("((a) AND (b)) AND (c)") == "(a) AND (b)"
    assert pesticide_block('("x) AND (y" OR z) AND (c)') == '"x) AND (y" OR z'


@pytest.mark.parametrize("bad", ["", "no group at all", "(a OR b)", "(a OR b) OR (c)", "((a OR b) AND (c)"])
def test_a_string_with_no_top_level_and_group_is_refused(bad):
    with pytest.raises(ValueError):
        pesticide_block(bad)


def test_journal_query_pairs_both_issns_with_the_block():
    q = journal_query({"issn_print": "0973-2284", "issn_online": "1998-3670"}, "BLOCK")
    assert q == "(0973-2284[is] OR 1998-3670[is]) AND (BLOCK)"


def test_the_real_journal_queries_are_built_from_the_yaml_issns_and_the_registered_block():
    block = pesticide_block(QUERIES["main_pubmed"])
    assert [t["journal"] for t in TARGETS] == [
        "Indian Journal of Occupational and Environmental Medicine", "Indian Journal of Medical Research",
        "Indian Journal of Community Medicine", "Asian Pacific Journal of Cancer Prevention", "Neurology India"]
    for target in TARGETS:
        q = journal_query(target, block)
        assert f"{target['issn_print']}[is]" in q and f"{target['issn_online']}[is]" in q and q.endswith(f"({block})")
        assert q.count("(") == q.count(")")


def test_a_record_with_no_volume_or_issue_still_gets_a_row():
    assert issue_rows(XML_AHEAD_OF_PRINT) == [{"pmid": "9", "journal": "Indian J Med Res", "volume": "", "issue": ""}]


def test_issue_rows_read_volume_and_issue_from_the_same_efetch_xml():
    rows = issue_rows(xml(article("1", volume="138", issue="4"), article("2", journal="Neurol India", volume="60", issue="1")))
    assert rows == [{"pmid": "1", "journal": "Indian J Med Res", "volume": "138", "issue": "4"},
                    {"pmid": "2", "journal": "Neurol India", "volume": "60", "issue": "1"}]


def test_issue_rows_keep_a_supplement_issue_and_a_volume_without_an_issue():
    rows = issue_rows(xml(article("1", volume="12", issue="Suppl 1"), article("2", volume="13", issue="")))
    assert [(r["volume"], r["issue"]) for r in rows] == [("12", "Suppl 1"), ("13", "")]


def test_issue_rows_agree_with_parse_pubmed_on_pmid_and_journal():
    from pem.search import parse_pubmed
    body = xml(article("5"), article("6", volume="", issue=""), article("7", journal="Asian Pac J Cancer Prev"))
    assert [(r["pmid"], r["journal"]) for r in issue_rows(body)] == [(r.pmid, r.journal) for r in parse_pubmed(body)]


def test_issue_rows_ignore_a_cited_papers_volume_and_issue():
    cited = ('<PubmedData><ReferenceList><Reference><ArticleIdList><ArticleId IdType="pubmed">99</ArticleId></ArticleIdList>'
             '<Volume>77</Volume><Issue>8</Issue></Reference></ReferenceList></PubmedData>')
    body = article("3", volume="", issue="").replace("</PubmedArticle>", cited + "</PubmedArticle>")
    assert issue_rows(xml(body)) == [{"pmid": "3", "journal": "Indian J Med Res", "volume": "", "issue": ""}]


def test_log_counts_items_per_issue():
    table = log_table(ROWS_TWO_ISSUES, "PubMed, by ISSN", "2026-12-18")
    assert list(table["n_items"]) == [2, 1] and set(table["source"]) == {"PubMed, by ISSN"}
    assert list(table.columns) == ["journal", "volume", "issue", "source", "date_listed", "n_items"] == LOG_COLUMNS
    assert set(table["date_listed"]) == {"2026-12-18"}


def test_log_keeps_an_online_first_record_as_its_own_row_with_empty_strings():
    rows = ROWS_TWO_ISSUES + [{"pmid": "9", "journal": "Indian J Med Res", "volume": "", "issue": ""}]
    table = log_table(rows, SOURCE_LABEL, "2026-12-18")
    assert table.iloc[-1].to_dict() == {"journal": "Indian J Med Res", "volume": "", "issue": "", "source": SOURCE_LABEL,
                                        "date_listed": "2026-12-18", "n_items": 1}
    assert table["n_items"].sum() == 4


def test_log_separates_journals_that_share_a_volume_and_issue_number():
    rows = [{"pmid": "1", "journal": "A", "volume": "1", "issue": "1"}, {"pmid": "2", "journal": "B", "volume": "1", "issue": "1"}]
    assert list(log_table(rows, SOURCE_LABEL, "2026-12-18")["n_items"]) == [1, 1]


def test_an_empty_listing_gives_an_empty_log_with_its_columns():
    table = log_table([], SOURCE_LABEL, "2026-12-18")
    assert list(table.columns) == LOG_COLUMNS and len(table) == 0


# ---- searching one journal ---------------------------------------------------------------------------------------------

class Fake:
    """PubMed as a fake: every esearch for a journal's ISSN returns that journal's PMIDs; efetch returns their XML."""

    def __init__(self, journals):
        self.journals, self.calls, self.bodies = journals, [], []  # {issn_print: [(pmid, volume, issue), ...]}

    def _esearch(self, text):
        issn = next(i for i in self.journals if i in text)
        ids = [p for p, _, _ in self.journals[issn]]
        return json.dumps({"esearchresult": {"count": str(len(ids)), "idlist": ids}})

    def get(self, url):
        self.calls.append(url)
        if "efetch.fcgi" in url:
            wanted = url.split("id=")[1].split("&")[0].split(",")
            every = {p: (issn, v, i) for issn, rows in self.journals.items() for p, v, i in rows}
            return xml(*(article(p, journal="J " + every[p][0], volume=every[p][1], issue=every[p][2]) for p in wanted))
        return self._esearch(url)

    def post(self, url, body):
        self.calls.append(url)
        self.bodies.append(body)
        return self._esearch(body)


BLOCK = pesticide_block(QUERIES["main_pubmed"])


def test_search_journal_tags_records_handsearch_and_returns_a_row_for_each():
    fake = Fake({TARGETS[1]["issn_print"]: [("1", "5", "2"), ("2", "5", "2"), ("3", "", "")]})
    records, rows = search_journal(TARGETS[1], BLOCK, fake.get, fake.post)
    assert [r.pmid for r in records] == ["1", "2", "3"]
    assert records[0].sources == {"handsearch"} and all(r.sources == {"handsearch"} for r in records)
    assert [(r["pmid"], r["volume"], r["issue"]) for r in rows] == [("1", "5", "2"), ("2", "5", "2"), ("3", "", "")]
    assert records[0].abstract == "Abstract 1."  # the abstract is kept for screening


def test_search_journal_sends_the_journal_query_not_the_whole_registered_search():
    fake = Fake({TARGETS[0]["issn_print"]: [("1", "1", "1")]})
    search_journal(TARGETS[0], BLOCK, fake.get, fake.post)
    sent = fake.bodies[0]
    assert "India" not in sent.replace("Indian", "") and "Neoplasms" not in sent and "Parkinson" not in sent
    assert TARGETS[0]["issn_online"] in sent


def test_search_journal_stops_if_a_record_has_no_issue_row(monkeypatch):
    # the log must account for every record, so a record without a row is an error, never a silent drop
    import pem.handsearch as module
    fake = Fake({TARGETS[0]["issn_print"]: [("1", "1", "1"), ("2", "1", "1")]})
    monkeypatch.setattr(module, "issue_rows", lambda body: issue_rows(body)[:1])
    with pytest.raises(RuntimeError, match="2"):
        search_journal(TARGETS[0], BLOCK, fake.get, fake.post)


# ---- the script: merging into the pool, the log -------------------------------------------------------------------

FIVE = {t["issn_print"]: [] for t in TARGETS}


def five_journals(**extra):
    """One matching item in each of the five journals (PMIDs 101..105), plus `extra` rows per ISSN."""
    out = {t["issn_print"]: [(str(101 + n), str(n + 1), "1")] for n, t in enumerate(TARGETS)}
    for issn, rows in extra.items():
        out[issn] = out[issn] + rows
    return out


@pytest.fixture
def root(tmp_path):
    (tmp_path / "data" / "search").mkdir(parents=True)
    shutil.copy(YAML, tmp_path / "data" / "search" / "evidence_map.yaml")
    return tmp_path


def go(root, journals=None, today="2026-12-18", **kw):
    fake = Fake(journals if journals is not None else five_journals())
    hand.run(get=fake.get, post=fake.post, today=today, root=root, **kw)
    return fake


def pool(root):
    return pd.read_csv(root / "data" / "search" / "records.csv", dtype=str, keep_default_na=False)


def raw(root):
    path = root / "data_raw" / "search" / "records.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def seed(root, records):
    """A pool as 02_search.py leaves it: the committed table and the git-ignored jsonl."""
    (root / "data_raw" / "search").mkdir(parents=True)
    runner.records_table(records).to_csv(root / "data" / "search" / "records.csv", index=False, encoding="utf-8", lineterminator="\n")
    with open(root / "data_raw" / "search" / "records.jsonl", "w", encoding="utf-8", newline="\n") as handle:
        for r in records:
            handle.write(json.dumps(runner.raw_row(r), ensure_ascii=False) + "\n")


def existing(pmid, sources=("pubmed",), abstract="Old abstract.", **kw):
    doi = kw.pop("doi", "")
    return Record("pmid:" + pmid if pmid else "doi:" + doi, pmid, doi, f"Old title {pmid}", "2019", "J", abstract,
                  set(sources), **kw)


def test_an_absent_pool_is_created_with_the_runners_own_layout(root):
    go(root)
    table = pool(root)
    assert list(table.columns) == runner.TABLE_COLUMNS and "layer" not in table.columns and "abstract" not in table.columns
    assert sorted(table["pmid"]) == ["101", "102", "103", "104", "105"] and set(table["sources"]) == {"handsearch"}
    assert table.equals(runner.records_table([Record(r.key, r.pmid, r.doi, r.title, r.year, r.journal, "", {"handsearch"},
                                                      r.language, r.pmcid, tuple(r.pub_types)) for r in
                                              _records_from(table)]))


def _records_from(table):
    return [Record(r["key"], r["pmid"], r["doi"], r["title"], r["year"], r["journal"], "", set(r["sources"].split(";")),
                   r["language"], r["pmcid"], tuple(x for x in r["pub_types"].split(";") if x)) for _, r in table.iterrows()]


def test_abstracts_go_to_the_git_ignored_jsonl_through_raw_row(root):
    go(root)
    rows = raw(root)
    assert len(rows) == 5 and all(r["abstract"].startswith("Abstract 10") for r in rows)
    assert all(set(r) == set(runner.TABLE_COLUMNS) | {"abstract"} for r in rows)
    assert "Abstract" not in (root / "data" / "search" / "records.csv").read_text(encoding="utf-8")


def test_the_five_journals_come_from_the_yaml_not_from_the_code(root):
    # change an ISSN in the copy of the YAML: the search must follow it
    path = root / "data" / "search" / "evidence_map.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("0971-5916", "0000-0019"), encoding="utf-8")
    seen = Fake({"0973-2284": [("1", "1", "1")], "0000-0019": [("2", "1", "1")], TARGETS[2]["issn_print"]: [],
                 TARGETS[3]["issn_print"]: [], TARGETS[4]["issn_print"]: []})
    hand.run(get=seen.get, post=seen.post, today="2026-12-18", root=root)
    assert len(seen.bodies) == 5 and any("0000-0019" in b for b in seen.bodies) and not any("0971-5916" in b for b in seen.bodies)


def test_a_hand_search_record_is_merged_into_an_existing_pool_and_keeps_the_old_abstracts(root):
    seed(root, [existing("1"), existing("2", sources=("europepmc", "pubmed"))])
    go(root)
    table = pool(root)
    assert sorted(table["pmid"]) == ["1", "101", "102", "103", "104", "105", "2"]
    assert dict(zip(table["pmid"], table["sources"]))["2"] == "europepmc;pubmed"
    abstracts = {r["pmid"]: r["abstract"] for r in raw(root)}
    assert abstracts["1"] == "Old abstract." and abstracts["101"] == "Abstract 101."


def test_a_record_the_searches_already_found_gains_the_handsearch_source_and_is_not_duplicated(root):
    seed(root, [existing("101", sources=("pubmed",), abstract="Old abstract.")])
    go(root)
    table = pool(root)
    assert list(table["pmid"]).count("101") == 1 and len(table) == 5
    assert dict(zip(table["pmid"], table["sources"]))["101"] == "handsearch;pubmed"
    assert {r["pmid"]: r["abstract"] for r in raw(root)}["101"] == "Old abstract."


def test_a_hand_search_record_matching_a_pool_record_by_doi_is_merged(root):
    seed(root, [existing("", doi="10.1/x", sources=("europepmc",))])
    fake = Fake(five_journals())
    original = fake.get
    fake.get = lambda url: original(url).replace("<Language>eng</Language></Article></MedlineCitation></PubmedArticle>",
                                                  '<Language>eng</Language></Article></MedlineCitation><PubmedData><ArticleIdList>'
                                                  '<ArticleId IdType="doi">10.1/X</ArticleId></ArticleIdList></PubmedData></PubmedArticle>') \
        if "efetch" in url and "id=101" in url else original(url)
    hand.run(get=fake.get, post=fake.post, today="2026-12-18", root=root)
    table = pool(root)
    assert len(table) == 5 and dict(zip(table["pmid"], table["sources"]))["101"] == "europepmc;handsearch"


def test_the_pool_is_read_as_text_so_identifiers_survive_the_merge(root):
    seed(root, [existing("007"), existing("8", sources=("pubmed",), pmcid="PMC1")])
    go(root)
    table = pool(root)
    assert "007" in set(table["pmid"]) and set(table["doi"]) == {""}
    row = table[table["pmid"] == "8"].iloc[0]
    assert row["pmcid"] == "PMC1" and row["pub_types"] == "" and row["language"] == ""
    assert "007" in (root / "data" / "search" / "records.csv").read_text(encoding="utf-8")
    assert {r["pmid"] for r in raw(root)} >= {"007"}


def test_running_twice_gives_the_same_files(root):
    seed(root, [existing("1")])
    go(root)
    first = [(root / p).read_bytes() for p in ("data/search/records.csv", "data_raw/search/records.jsonl", "outputs/handsearch_log.csv")]
    go(root)
    assert first == [(root / p).read_bytes() for p in ("data/search/records.csv", "data_raw/search/records.jsonl",
                                                       "outputs/handsearch_log.csv")]


def test_a_record_with_no_volume_or_issue_still_gets_a_pool_entry_and_a_log_row(root):
    journals = five_journals(**{TARGETS[1]["issn_print"]: [("900", "", "")]})
    go(root, journals)
    assert "900" in set(pool(root)["pmid"]) and "900" in {r["pmid"] for r in raw(root)}
    log = pd.read_csv(root / "outputs" / "handsearch_log.csv", dtype=str, keep_default_na=False)
    row = log[(log["volume"] == "") & (log["issue"] == "")]
    assert len(row) == 1 and row.iloc[0]["n_items"] == "1"


def test_the_log_has_one_row_per_issue_with_the_source_and_the_date(root):
    journals = five_journals(**{TARGETS[3]["issn_print"]: [("500", "4", "1"), ("501", "4", "2")]})
    go(root, journals, today="2026-12-19")
    log = pd.read_csv(root / "outputs" / "handsearch_log.csv", dtype=str, keep_default_na=False)
    assert list(log.columns) == LOG_COLUMNS
    assert set(log["source"]) == {"PubMed, by ISSN"} and set(log["date_listed"]) == {"2026-12-19"}
    assert log["n_items"].astype(int).sum() == 7 and len(log) == 6  # 5 first issues + 1 new issue (vol 4 issue 1 is shared)


def test_every_pool_record_is_traced_to_the_log_by_its_count(root):
    go(root, five_journals(**{TARGETS[0]["issn_print"]: [("700", "1", "1")]}))
    log = pd.read_csv(root / "outputs" / "handsearch_log.csv", dtype=str, keep_default_na=False)
    assert log["n_items"].astype(int).sum() == len(pool(root)) == 6


def test_a_bad_search_date_stops_the_run_before_any_call(root):
    fake = Fake(five_journals())
    for bad in ("20261218", "2026-13-01", "18/12/2026", "", None):
        with pytest.raises(ValueError):
            hand.run(get=fake.get, post=fake.post, today=bad, root=root)
    assert fake.calls == [] and not (root / "outputs").exists()


def test_a_pool_with_only_one_of_its_two_files_is_refused(root):
    seed(root, [existing("1")])
    (root / "data_raw" / "search" / "records.jsonl").unlink()
    with pytest.raises(RuntimeError, match="records.jsonl"):
        go(root)
    assert not (root / "outputs").exists()


def test_a_pool_whose_two_files_disagree_is_refused(root):
    seed(root, [existing("1"), existing("2")])
    path = root / "data_raw" / "search" / "records.jsonl"
    path.write_text(path.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="disagree"):
        go(root)


def test_nothing_is_written_if_a_journal_fails_part_way(root):
    seed(root, [existing("1")])
    before = [(root / p).read_bytes() for p in ("data/search/records.csv", "data_raw/search/records.jsonl")]
    fake = Fake(five_journals())
    calls = []

    def get(url):
        calls.append(url)
        if len(calls) > 2:
            raise ConnectionError("PubMed is down")
        return fake.get(url)

    with pytest.raises(ConnectionError):
        hand.run(get=get, post=fake.post, today="2026-12-18", root=root)
    assert before == [(root / p).read_bytes() for p in ("data/search/records.csv", "data_raw/search/records.jsonl")]
    assert not (root / "outputs").exists()


def test_the_script_adds_no_layer_column_and_no_dependency():
    source = (ROOT / "src" / "03_hand_search.py").read_text(encoding="utf-8") + (ROOT / "src" / "pem" / "handsearch.py").read_text(encoding="utf-8")
    assert not re.search(r"""["']layer["']""", source)  # no layer column is built or written
    imports = set(re.findall(r"^(?:import|from) (\w+)", source, re.M))
    assert imports <= {"importlib", "json", "re", "sys", "datetime", "logging", "pathlib", "pandas", "pem", "yaml"}


# ---- the deviations log -----------------------------------------------------------------------------------------------

DEVIATIONS = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")


def _row(dev_id):
    return next(line for line in DEVIATIONS.splitlines() if line.startswith(f"| {dev_id} |"))


def test_the_three_deviations_have_one_table_row_each_and_a_full_statement_below():
    for n in (1, 2, 3):
        assert len([l for l in DEVIATIONS.splitlines() if l.startswith(f"| DEV-{n} |")]) == 1
        assert f"## DEV-{n} in full" in DEVIATIONS
        assert len(_row(f"DEV-{n}").split("|")) == 7  # id, date, change, results seen, reason, and the two outer bars
        assert "17 December 2026" in _row(f"DEV-{n}")
    assert DEVIATIONS.index("| DEV-3 |") < DEVIATIONS.index("## DEV-1 in full") < DEVIATIONS.index("## DEV-2 in full") \
        < DEVIATIONS.index("## DEV-3 in full")
    assert "convention" in DEVIATIONS.lower()  # the convention paragraph is kept


def test_dev_1_states_the_counts_and_the_direction_of_the_bias():
    full = DEVIATIONS.split("## DEV-1 in full")[1].split("## DEV-2 in full")[0]
    for fact in ("40,948", "807", "15,010", "2,367", "13,820", "8,944", "347", "27", "238", "58", "272"):
        assert fact in full, fact
    assert re.search(r"lower the number of included studies, which moves the\s+study.s primary measure \*\*towards\*\* its own hypothesis", full)
    assert "no" in _row("DEV-1").split("|")[4].lower()


def test_dev_2_and_dev_3_state_their_facts():
    dev2 = DEVIATIONS.split("## DEV-2 in full")[1].split("## DEV-3 in full")[0]
    assert "n_items" in dev2 and "ISSN" in dev2
    dev3 = DEVIATIONS.split("## DEV-3 in full")[1]
    for fact in ("1,810", "1,796", "1,142", "1,230", "rettype=count"):
        assert fact in dev3, fact
    assert re.search(r"not a registered", dev3)
    assert _row("DEV-2").split("|")[4].strip().lower().startswith("no")
    assert _row("DEV-3").split("|")[4].strip().lower().startswith("no")


def test_a_total_far_from_the_dev_1_count_is_warned_about_loudly(root, caplog):
    # the fakes return 5 records, not the 347 measured for DEV-1: the script says so
    with caplog.at_level("WARNING", logger="pem.hand_search"):
        go(root)
    assert any("347" in m and "DEV-1" in m for m in caplog.messages)
