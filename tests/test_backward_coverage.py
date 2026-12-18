"""Phase 2, Task 17 step 5: the included papers whose reference list was never read are looked up, classified and logged, and nothing found is screened."""
import importlib

import pandas as pd
import pytest

cov = importlib.import_module("14f_backward_coverage")
HELD = {"W1", "W2", "W3"}


def NO_PAPERS(root):
    return {}, None


def _getter(table):
    calls = []

    def get(url):
        calls.append(url)
        for part, answer in table.items():
            if part in url:
                return answer
        return None
    get.calls = calls
    return get


def test_a_preprint_that_openalex_resolves_to_its_published_twin_adds_nothing_and_says_so():
    work = {"id": "https://openalex.org/W9", "doi": "https://doi.org/10.1038/pub", "type": "article", "referenced_works": ["W1", "W2"],
            "ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/555"}}
    get = _getter({"api.openalex.org/works/https://doi.org/10.1/pre": work, "api.crossref.org": {"message": {"reference": []}}})
    row = cov.look_up("doi:10.1/pre", {"doi": "10.1/pre"}, HELD, get)
    assert (row["outcome"], row["openalex_references"], row["crossref_references"], row["new_references"]) == ("references_already_held", 2, 0, 0)
    assert row["resolved_pmid"] == "555" and "published version" in row["reason"] and "pmid:555" in row["reason"]
    assert row["lookup"] == "openalex:doi+crossref:doi"


def test_a_record_with_no_pmid_or_doi_is_looked_up_by_its_pmcid_and_an_empty_list_is_reported_as_empty():
    found = {"id": "https://openalex.org/W7", "doi": "https://doi.org/10.1/abs", "type": "conference-abstract", "referenced_works": []}
    get = _getter({"works/pmcid:PMC1": found})
    row = cov.look_up("title:x:2024", {"pmcid": "PMC1"}, HELD, get)
    assert (row["outcome"], row["lookup"], row["openalex_references"], row["new_references"]) == ("empty_list", "openalex:pmcid", 0, 0)
    assert "conference-abstract" in row["reason"]


def test_a_record_the_service_does_not_hold_is_not_found_not_empty():
    row = cov.look_up("pmid:1", {"pmid": "1"}, HELD, _getter({}))
    assert row["outcome"] == "not_found" and row["openalex_id"] == ""


def test_new_references_are_counted_not_screened_and_refuse_the_write(tmp_path):
    (tmp_path / "outputs").mkdir()
    (tmp_path / "data" / "search").mkdir(parents=True)
    (tmp_path / "data_raw" / "backward").mkdir(parents=True)
    pd.DataFrame({"paper": ["pmid:1", "pmid:2", "pmid:3"], "eligibility": ["include"] * 3, "route": ["adjudicated", "adjudicated", "agreed"]}).to_csv(tmp_path / "outputs" / "included_set.csv", index=False)
    pd.DataFrame({"source_key": ["pmid:1"], "ref_id": ["W1"]}).to_csv(tmp_path / "data_raw" / "backward" / "refs_included.csv", index=False)
    pd.DataFrame({"source_key": ["r"], "ref_id": ["W2"]}).to_csv(tmp_path / "data_raw" / "backward" / "refs_reviews.csv", index=False)
    pd.DataFrame({"key": ["pmid:1", "pmid:2", "pmid:3"], "pmid": ["1", "2", "3"], "doi": ["", "", ""], "pmcid": ["", "", ""]}).to_csv(tmp_path / "data" / "search" / "records.csv", index=False)
    get = _getter({"pmid:2": {"id": "https://openalex.org/W5", "type": "article", "referenced_works": ["W1", "W8", "W9"]}})
    with pytest.raises(RuntimeError, match="pmid:2 2"):
        cov.build(tmp_path, get, NO_PAPERS)
    assert not (tmp_path / "outputs" / "backward_unreached.csv").exists() and not (tmp_path / "outputs" / "backward_log.csv").exists()
    only_held = _getter({"pmid:2": {"id": "https://openalex.org/W5", "type": "article", "referenced_works": ["W1", "W2"]}})
    detail, counts = cov.build(tmp_path, only_held, NO_PAPERS)
    assert counts["included_papers"] == 3 and counts["included_reference_list_fetched"] == 1 and counts["included_unreached_references_already_held"] == 1
    assert counts["included_unreached_not_attempted_agreed_route"] == 1 and counts["included_papers_agreed_route"] == 1
    assert not any("pmid:3" in url for url in only_held.calls), "an agreed-route paper is counted, never looked up"
    log = pd.read_csv(tmp_path / "outputs" / "backward_log.csv", dtype=str).set_index("stage")["count"].to_dict()
    assert log["unreached:pmid:2:references_already_held"] == "0" and log["included_papers"] == "3" and log["unreached:pmid:3:not_attempted_agreed_route"] == "0"
    assert list(pd.read_csv(tmp_path / "outputs" / "backward_unreached.csv")["paper"]) == ["pmid:2", "pmid:3"]


def _twin_world():
    detail = pd.DataFrame([{"paper": "doi:10.1/pre", "lookup": "openalex:doi+crossref:doi", "resolved_pmid": "555"},
                           {"paper": "pmid:7", "lookup": "openalex:pmid", "resolved_pmid": "7"},
                           {"paper": "pmid:8", "lookup": "openalex:pmid", "resolved_pmid": "999"}])
    papers = {"doi:10.1/pre": {"report_type": "preprint", "n_total": "504", "population": "Pre label", "linked_reports": "", "source": "adj_full_01_rows.csv"},
              "pmid:555": {"report_type": "full_paper", "n_total": "455", "population": "Pub label", "linked_reports": "", "source": "adj_full_12_rows.csv"}}
    return detail, ["doi:10.1/pre", "pmid:555", "pmid:7", "pmid:8"], papers


def test_a_paper_that_resolves_to_another_included_paper_is_recorded_as_a_twin_pair():
    detail, included, papers = _twin_world()
    pairs = cov.twin_pairs(detail, included, papers)
    # pmid:7 resolves to itself and pmid:8 to a paper that is not included: neither is a pair
    assert list(pairs["paper"]) == ["doi:10.1/pre"] and list(pairs["twin"]) == ["pmid:555"]
    row = pairs.iloc[0]
    assert (row["paper_n_total"], row["twin_n_total"], row["paper_report_type"], row["twin_report_type"]) == ("504", "455", "preprint", "full_paper")
    assert (row["paper_source"], row["twin_source"]) == ("adj_full_01_rows.csv", "adj_full_12_rows.csv"), "adjudicated in different batches"
    assert (row["paper_linked_reports"], row["twin_linked_reports"], row["population_map"]) == ("", "", "not_built")


def test_the_pair_says_whether_the_population_map_already_groups_it():
    detail, included, papers = _twin_world()
    same = cov.twin_pairs(detail, included, papers, {"Pre label": "P1", "Pub label": "P1"})
    apart = cov.twin_pairs(detail, included, papers, {"Pre label": "P1", "Pub label": "P2"})
    assert list(same["population_map"]) == ["one_population"] and list(apart["population_map"]) == ["different_populations"]


def test_build_writes_the_pair_file_and_counts_the_pair(tmp_path):
    (tmp_path / "outputs").mkdir()
    (tmp_path / "data" / "search").mkdir(parents=True)
    (tmp_path / "data_raw" / "backward").mkdir(parents=True)
    pd.DataFrame({"paper": ["pmid:1", "pmid:2"], "eligibility": ["include"] * 2, "route": ["adjudicated"] * 2}).to_csv(tmp_path / "outputs" / "included_set.csv", index=False)
    pd.DataFrame({"source_key": ["pmid:1"], "ref_id": ["W1"]}).to_csv(tmp_path / "data_raw" / "backward" / "refs_included.csv", index=False)
    pd.DataFrame({"source_key": ["r"], "ref_id": ["W2"]}).to_csv(tmp_path / "data_raw" / "backward" / "refs_reviews.csv", index=False)
    pd.DataFrame({"key": ["pmid:1", "pmid:2"], "pmid": ["1", "2"], "doi": ["", ""], "pmcid": ["", ""]}).to_csv(tmp_path / "data" / "search" / "records.csv", index=False)
    get = _getter({"pmid:2": {"id": "https://openalex.org/W5", "type": "article", "referenced_works": ["W1"], "ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/1"}}})
    papers = {"pmid:1": {"n_total": "10", "source": "a.csv"}, "pmid:2": {"n_total": "12", "source": "b.csv"}}
    _, counts = cov.build(tmp_path, get, lambda root: (papers, None))
    assert counts["included_twin_report_pairs"] == 1
    pairs = pd.read_csv(tmp_path / "outputs" / "included_twin_reports.csv", dtype=str, keep_default_na=False)
    assert list(pairs["paper"]) == ["pmid:2"] and list(pairs["twin"]) == ["pmid:1"] and list(pairs["paper_source"]) == ["b.csv"]
