"""The prefilter figures published in docs/DEVIATIONS.md (DEV-14, DEV-15) are pinned to committed files, on every checkout.

WHY THIS FILE EXISTS. The figures were asserted in a test that needs `data_raw/` (git-ignored), so on a clean checkout, and in CI, nothing compared the
document with the code: either could change and every test stay green. Here the chain is closed in two links that cannot silently disagree.

  document  <->  outputs/backward_topical_ablation.csv, outputs/included_country_check.csv     (runs on a CLEAN checkout: the pin)
  those files  <->  what the code computes from the data                                       (needs data_raw/ and, for the country file, only
                                                                                                its paper list: SKIPS on a clean checkout)

The first link reads the figures OUT OF THE PROSE of docs/DEVIATIONS.md with regular expressions and requires every occurrence to equal the file; a
sentence that is reworded so that a pattern no longer matches fails the test (it never skips), which is the intended price of the pin. The country
file is not trusted for its own `india_signal` and `kept` columns: each row's signal is recomputed from its country codes by the repository's filter.
The files hold counts, identifiers, country codes and yes/no flags only, no third-party title or abstract."""
import importlib
import re
from pathlib import Path

import pandas as pd
import pytest

prov = importlib.import_module("14g_backward_provenance")
ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")
NEEDS_DATA_RAW = pytest.mark.skipif(not (ROOT / "data_raw" / "screening" / "batches" / "pass1").exists() or not (ROOT / "data_raw" / "extraction").exists(),
                                    reason="data_raw/ is git-ignored: absent from a clean checkout, so this test does not run in CI")


def _int(text):
    return int(text.replace(",", ""))


def _ablation():
    table = pd.read_csv(ROOT / prov.ABLATION, dtype={"measure": str, "value": int})
    assert table["measure"].is_unique
    return dict(zip(table["measure"], table["value"]))


def _country():
    return pd.read_csv(ROOT / prov.COUNTRY_CHECK, dtype=str, keep_default_na=False)


def _each(pattern, expected_groups, minimum=1):
    """Every match of `pattern` in the document must carry exactly `expected_groups` (ints); there must be at least `minimum` matches."""
    found = [tuple(_int(g) for g in m.groups()) for m in re.finditer(pattern, DOC)]
    assert len(found) >= minimum, f"the document no longer states this figure ({pattern!r}); update the test with the document"
    assert all(f == tuple(expected_groups) for f in found), f"{pattern!r}: the document says {found}, the committed file says {tuple(expected_groups)}"


# --- the topical ablation --------------------------------------------------------------------------------------------------------------------
def test_the_ablation_file_is_internally_consistent():
    a = _ablation()
    assert a["included_papers"] == a["tested_on_abstract"] + a["no_abstract_kept_untested"]
    assert a["candidates_kept_by_rule"] <= a["candidates_testable"]
    assert {"included_papers", "tested_on_abstract", "no_abstract_kept_untested", "dropped_full_vocabulary", "candidates_testable", "candidates_kept_by_rule",
            "dropped_and_title_abstract", "dropped_and_title_only", "dropped_or_title_only"} <= set(a)
    for g in prov.TOPICAL_GROUPS:
        assert f"dropped_without_{g}" in a and f"dropped_only_{g}" in a


def test_the_document_states_the_ablation_the_file_holds():
    a = _ablation()
    # DEV-14, the correction: the whole ablation in one sentence, in the order the file lists the groups.
    _each(r"Ablation on the (\d+) \(abstract-less papers kept untested\): the full vocabulary drops (\d+); without the pesticide group (\d+); "
          r"without the neurological group (\d+); without the biomarker group (\d+); without the cancer group (\d+); the pesticide group alone drops (\d+), "
          r"the cancer group alone (\d+), the neurological group alone (\d+) and the biomarker group alone (\d+)\.",
          (a["included_papers"], a["dropped_full_vocabulary"], a["dropped_without_pesticides"], a["dropped_without_neurological"],
           a["dropped_without_biomarkers"], a["dropped_without_cancers"], a["dropped_only_pesticides"], a["dropped_only_cancers"],
           a["dropped_only_neurological"], a["dropped_only_biomarkers"]))
    # DEV-15 (a): the same, shorter.
    _each(r"without the pesticide, neurological or biomarker group it is still (\d+); without the cancer group, (\d+)\)",
          (a["dropped_without_pesticides"], a["dropped_without_cancers"]))
    assert a["dropped_without_pesticides"] == a["dropped_without_neurological"] == a["dropped_without_biomarkers"], "the DEV-15 sentence groups these three"
    # The headline: the shipped rule drops 0 of the 129 (127 tested, 2 untested), and keeps 1,219 of the 1,584 testable candidates (stated twice).
    _each(r"drops (\d+) of the (\d+) included papers \((\d+) tested on a stored abstract, (\d+) with no abstract kept untested\)",
          (a["dropped_full_vocabulary"], a["included_papers"], a["tested_on_abstract"], a["no_abstract_kept_untested"]))
    _each(r"drops (\d+) of 129 \((\d+) tested, (\d+) without an abstract kept untested\)",
          (a["dropped_full_vocabulary"], a["tested_on_abstract"], a["no_abstract_kept_untested"]))
    _each(r"keeps ([\d,]+) of the ([\d,]+) testable candidates", (a["candidates_kept_by_rule"], a["candidates_testable"]), minimum=2)
    # The AND and title-only readings the correction reports (and that DEV-14 cites for the 58).
    _each(r"title and abstract with AND drops (\d+) of the (\d+) that have an abstract", (a["dropped_and_title_abstract"], a["tested_on_abstract"]))
    _each(r"title only with AND drops (\d+) of (\d+)", (a["dropped_and_title_only"], a["included_papers"]))
    _each(r"title only with OR drops (\d+) of (\d+)", (a["dropped_or_title_only"], a["included_papers"]))
    _each(r"drops (\d+) of the (\d+) included papers on the title alone", (a["dropped_and_title_only"], a["included_papers"]), minimum=2)


@NEEDS_DATA_RAW
def test_the_committed_ablation_is_what_the_code_computes_from_the_stored_text():
    """The recomputation. SKIPS on a clean checkout; the pin above is what runs there. Together they make document -> file -> data one chain."""
    fresh = prov.topical_ablation(ROOT)
    assert dict(zip(fresh["measure"], fresh["value"])) == _ablation()


# --- the country filter on the included papers -----------------------------------------------------------------------------------------------
def test_the_filter_keeps_every_committed_included_paper_and_the_signals_are_the_filters_own():
    table = _country()
    assert list(table.columns) == prov.COUNTRY_COLUMNS
    assert len(table) == 129 and table["paper"].is_unique
    assert table["route"].value_counts().to_dict() == {"adjudicated": 122, "agreed": 7}
    assert set(table["has_metadata"]) <= {"yes", "no"} and set(table["title_names_india"]) <= {"yes", "no"}
    # Recomputed through the repository's filter from the codes: the file's own `india_signal` and `kept` columns are not believed.
    signals = table.apply(prov.country_signal_of, axis=1)
    assert (signals == table["india_signal"]).all(), "the file's signals are not the filter's"
    kept = signals.map(prov.keep_country)
    assert kept.all(), f"the country filter DROPS included papers: {list(table.loc[~kept, 'paper'])}"
    assert (table["kept"] == "yes").all()
    # What kept them: a country code IN on an institution, or (one paper) no affiliation data at all. Not a title, not an absence of metadata.
    has_in = table["countries"].str.split(";").map(lambda codes: "IN" in codes)
    assert has_in.sum() == (signals == "india").sum() == 128
    assert list(table.loc[~has_in, "paper"]) == ["pmid:1918869"] and list(signals[~has_in]) == ["no_affiliation"]


def test_the_document_states_the_country_figures_the_file_holds():
    table = _country()
    signals = table.apply(prov.country_signal_of, axis=1).value_counts().to_dict()
    kept = int(table.apply(prov.country_signal_of, axis=1).map(prov.keep_country).sum())
    _each(r"the country filter keeps (\d+) of (\d+) included papers \((\d+) by an Indian institution, (\d+) with no affiliation data, (\d+) foreign, "
          r"(\d+) with no metadata\)",
          (kept, len(table), signals.get("india", 0), signals.get("no_affiliation", 0), signals.get("foreign", 0), signals.get("no_metadata", 0)))
    assert "the one with no affiliation data is pmid:1918869" in DOC
    # The route split the document states for the set it ran on.
    _each(r"122 by adjudication \(the (\d+) the adjudicated files include plus pmid:37508933 after the re-read merge flips it to include\) and (\d+) by the readers' agreement",
          (121, 7))
    assert (table["route"] == "adjudicated").sum() == 122 and (table["route"] == "agreed").sum() == 7


@NEEDS_DATA_RAW
def test_the_committed_country_check_covers_exactly_the_included_set_over_both_routes():
    """With data_raw/ present: the file's papers are the included set `load_included` names (adjudicated + agreed, re-read merged), route by route.
    SKIPS on a clean checkout, where the test above still holds the file to the filter and to the document."""
    included = prov.load_included(ROOT)
    table = _country()
    assert sorted(table["paper"]) == prov.source_papers(included) and len(table) == 129
    assert sorted(table.loc[table["route"] == "agreed", "paper"]) == prov.source_papers(included, "agreed")
    assert sorted(table.loc[table["route"] == "adjudicated", "paper"]) == prov.source_papers(included, "adjudicated")


# --- the check's own code ----------------------------------------------------------------------------------------------------------------------
def _stub_work(countries, title="A study"):
    return {"id": "https://openalex.org/W1", "ids": {}, "doi": None, "title": title, "publication_year": 2001, "type": "article",
            "authorships": [{"institutions": [{"country_code": c}] if c else []} for c in countries], "abstract_inverted_index": None,
            "referenced_works": []}


def test_country_check_classifies_each_included_paper_with_the_repositorys_filter_and_keeps_no_title():
    included = pd.DataFrame({"paper": ["pmid:1", "pmid:2", "pmid:3", "pmid:4", "pmid:5"], "eligibility": ["include"] * 4 + ["exclude"],
                             "route": ["adjudicated", "adjudicated", "agreed", "adjudicated", "adjudicated"]})
    pool = pd.DataFrame({"key": ["pmid:1", "pmid:2", "pmid:3", "pmid:4", "pmid:5"], "pmid": ["1", "2", "3", "4", "5"], "doi": [""] * 5, "pmcid": [""] * 5})
    answers = {"pmid:1": _stub_work(["IN", "US"]), "pmid:2": _stub_work(["US"]), "pmid:3": _stub_work([None], "Pesticides in India"),
               "pmid:4": None, "pmid:5": _stub_work(["IN"])}
    table = prov.country_check(included, pool, get=lambda url: answers["pmid:" + re.search(r"pmid:(\d+)", url)[1]])
    by = table.set_index("paper")
    assert list(table["paper"]) == ["pmid:1", "pmid:2", "pmid:3", "pmid:4"], "the included papers only (pmid:5 is excluded), in sorted order"
    assert by["india_signal"].to_dict() == {"pmid:1": "india", "pmid:2": "foreign", "pmid:3": "india", "pmid:4": "no_metadata"}
    assert by["kept"].to_dict() == {"pmid:1": "yes", "pmid:2": "no", "pmid:3": "yes", "pmid:4": "yes"}, "foreign is dropped, no metadata is carried forward"
    assert by["title_names_india"]["pmid:3"] == "yes" and by["countries"]["pmid:1"] == "IN;US"
    assert "A study" not in table.to_csv() and "Pesticides" not in table.to_csv(), "no third-party title is kept"
    assert by["route"]["pmid:3"] == "agreed"


def test_a_check_row_is_classified_from_its_codes_whatever_its_own_signal_column_says():
    """`country_signal_of` must RUN the filter: a row whose recorded signal contradicts its codes gets the filter's answer, not the recorded one."""
    def row(countries, title_flag="no", meta="yes", recorded="india"):
        return {"countries": countries, "title_names_india": title_flag, "has_metadata": meta, "india_signal": recorded, "kept": "yes"}

    assert prov.country_signal_of(row("US")) == "foreign" and not prov.keep_country(prov.country_signal_of(row("US")))
    assert prov.country_signal_of(row("IN;US", recorded="foreign")) == "india"
    assert prov.country_signal_of(row("US", title_flag="yes")) == "india"
    assert prov.country_signal_of(row("", recorded="india")) == "no_affiliation" and prov.keep_country("no_affiliation")
    assert prov.country_signal_of(row("", meta="no", recorded="india")) == "no_metadata"
