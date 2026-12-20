"""The prefilter figures published in docs/DEVIATIONS.md (DEV-14, DEV-15) are pinned to committed files, on every checkout.

WHY THIS FILE EXISTS. The figures were asserted in a test that needs `data_raw/` (git-ignored), so on a clean checkout, and in CI, nothing compared the
document with the code: either could change and every test stay green. Here the chain is closed in two links that cannot silently disagree.

  document  <->  outputs/backward_topical_ablation.csv, outputs/included_country_check.csv     (runs on a CLEAN checkout: the pin)
  those files  <->  what the code computes from the data                                       (needs data_raw/ and, for the country file, only
                                                                                                its paper list: SKIPS on a clean checkout)

The first link reads the figures OUT OF THE PROSE of docs/DEVIATIONS.md with regular expressions and requires every occurrence to equal the file; a
sentence that is reworded so that a pattern no longer matches fails the test (it never skips), which is the intended price of the pin. The country
file is not trusted for its own `india_signal` and `kept` columns: each row's signal is recomputed from its country codes by the repository's filter.
The files hold counts, identifiers, country codes and yes/no flags only, no third-party title or abstract.

TWO STATES, since the targeted round (DEV-21) excluded pmid:23543683 and pmid:29450776 (127 included papers, not 129; Task 26). The figures written on 18-19 December are
left as written in docs/DEVIATIONS.md and are pinned here to the files that hold the 129 state: outputs/backward_topical_ablation_on_129.csv (the 19 December file, kept) and
outputs/included_country_check.csv (129 rows: re-making it needs the network, `14g_backward_provenance.py country`; see the DEV-14 addendum of 20 December). The figures of the
dated addenda ("**20 December 2026 (DEV-22): the included set is now 127.**") are pinned to the 127 state: outputs/backward_topical_ablation.csv (re-measured offline) and the
country file less the two papers."""
import importlib
import re
from pathlib import Path

import pandas as pd
import pytest

prov = importlib.import_module("14g_backward_provenance")
ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")
ADDENDUM = "**20 December 2026 (DEV-22): the included set is now 127.**"
HISTORICAL, *_ADDENDA = DOC.split(ADDENDUM)          # what the entries said on 18-19 December (129 included), and the four dated addenda (127)
ADDENDA = "".join(_ADDENDA)
ABLATION_129 = "outputs/backward_topical_ablation_on_129.csv"          # the 19 December file, kept byte for byte (the figures in HISTORICAL are pinned to it)
LEFT_DEV21 = ("pmid:23543683", "pmid:29450776")          # excluded by the targeted round (DEV-21): in the two 129-state files, in neither state of the 127
NEEDS_DATA_RAW = pytest.mark.skipif(not (ROOT / "data_raw" / "screening" / "batches" / "pass1").exists() or not (ROOT / "data_raw" / "extraction").exists(),
                                    reason="data_raw/ is git-ignored: absent from a clean checkout, so this test does not run in CI")


def _int(text):
    return int(text.replace(",", ""))


def _ablation(path=None):
    table = pd.read_csv(ROOT / (path or prov.ABLATION), dtype={"measure": str, "value": int})
    assert table["measure"].is_unique
    return dict(zip(table["measure"], table["value"]))


def _departed_are_excluded():
    """The two papers of the 129-state files are `exclude` / `out_of_scope_outcome` on the adjudicated route in the committed included set, so the allowance cannot widen."""
    included = pd.read_csv(ROOT / "outputs" / "included_set.csv", dtype=str, keep_default_na=False).set_index("paper")
    for paper in LEFT_DEV21:
        row = included.loc[paper]
        assert (row["eligibility"], row["reason"], row["route"]) == ("exclude", "out_of_scope_outcome", "adjudicated"), (paper, row.to_dict())


def _country():
    return pd.read_csv(ROOT / prov.COUNTRY_CHECK, dtype=str, keep_default_na=False)


def _each(pattern, expected_groups, minimum=1, text=None):
    """Every match of `pattern` in `text` (default: what the document said on 18-19 December, HISTORICAL) must carry exactly `expected_groups` (ints); at least `minimum` matches."""
    found = [tuple(_int(g) for g in m.groups()) for m in re.finditer(pattern, HISTORICAL if text is None else text)]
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


def test_the_129_state_ablation_file_is_internally_consistent():
    a = _ablation(ABLATION_129)
    assert a["included_papers"] == 129 == a["tested_on_abstract"] + a["no_abstract_kept_untested"]


def test_the_document_states_the_ablation_the_file_holds_on_the_127():
    """The dated addenda (DEV-14, DEV-15) state the ablation on the 127 included papers: outputs/backward_topical_ablation.csv."""
    a = _ablation()
    assert a["included_papers"] == 127
    _each(r"drops (\d+) of the (\d+) included papers \((\d+) tested on a stored abstract, (\d+) with no abstract kept untested\)",
          (a["dropped_full_vocabulary"], a["included_papers"], a["tested_on_abstract"], a["no_abstract_kept_untested"]), text=ADDENDA)
    _each(r"Ablation on the (\d+): the full vocabulary drops (\d+); without the pesticide group (\d+); without the neurological group (\d+); "
          r"without the biomarker group (\d+); without the cancer group (\d+); the pesticide group alone drops (\d+), the cancer group alone (\d+), "
          r"the neurological group alone (\d+) and the biomarker group alone (\d+)\.",
          (a["included_papers"], a["dropped_full_vocabulary"], a["dropped_without_pesticides"], a["dropped_without_neurological"],
           a["dropped_without_biomarkers"], a["dropped_without_cancers"], a["dropped_only_pesticides"], a["dropped_only_cancers"],
           a["dropped_only_neurological"], a["dropped_only_biomarkers"]), text=ADDENDA)
    _each(r"without the cancer group it drops (\d+), the pesticide group alone drops (\d+), the cancer group alone (\d+), the neurological group alone (\d+), "
          r"the biomarker group alone (\d+)", (a["dropped_without_cancers"], a["dropped_only_pesticides"], a["dropped_only_cancers"],
                                                a["dropped_only_neurological"], a["dropped_only_biomarkers"]), text=ADDENDA)
    _each(r"registered vocabulary read as AND on the title alone drops (\d+) \(not 58 of 129\)", (a["dropped_and_title_only"],), text=ADDENDA)
    _each(r"title and abstract with AND drops (\d+) of the (\d+) that have an abstract", (a["dropped_and_title_abstract"], a["tested_on_abstract"]), text=ADDENDA)
    _each(r"title only with OR drops (\d+) of (\d+)", (a["dropped_or_title_only"], a["included_papers"]), text=ADDENDA)


def test_the_document_states_the_ablation_the_129_state_file_holds():
    """What was written on 18-19 December (everything before the first addendum) is held to the file kept from then, not to the 127-state file."""
    a = _ablation(ABLATION_129)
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
    """The recomputation, on the 127 included papers. SKIPS on a clean checkout; the pin above is what runs there. Together they make document -> file -> data one chain."""
    fresh = prov.topical_ablation(ROOT)
    assert dict(zip(fresh["measure"], fresh["value"])) == _ablation()


@NEEDS_DATA_RAW
def test_the_129_state_ablation_file_is_what_the_code_computes_with_the_two_departed_papers_put_back(monkeypatch):
    """The file kept from 19 December is a genuine measurement of the 129: put the two papers of the targeted round (DEV-21) back and the code gives it again."""
    _departed_are_excluded()
    original = prov.source_papers
    monkeypatch.setattr(prov, "source_papers",
                        lambda included, route=None: sorted(set(original(included, route)) | set(LEFT_DEV21)) if route is None else original(included, route))
    fresh = prov.topical_ablation(ROOT)
    assert dict(zip(fresh["measure"], fresh["value"])) == _ablation(ABLATION_129)


# --- the country filter on the included papers -----------------------------------------------------------------------------------------------
def test_the_filter_keeps_every_committed_included_paper_and_the_signals_are_the_filters_own():
    table = _country()          # 129 rows: made on 19 December, before the targeted round (DEV-21); re-making it needs the network (DEV-14 addendum of 20 December)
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


def test_the_addenda_state_the_country_figures_of_the_127_the_file_holds_less_the_two_departed_papers():
    """The country file is the 129-row file of 19 December. Without the two papers of the targeted round (DEV-21) it is the 127 the addenda speak of."""
    _departed_are_excluded()
    table = _country()
    assert set(LEFT_DEV21) <= set(table["paper"])
    table = table[~table["paper"].isin(LEFT_DEV21)]
    signals = table.apply(prov.country_signal_of, axis=1).value_counts().to_dict()
    kept = int(table.apply(prov.country_signal_of, axis=1).map(prov.keep_country).sum())
    included = pd.read_csv(ROOT / "outputs" / "included_set.csv", dtype=str, keep_default_na=False)
    assert sorted(table["paper"]) == sorted(included.loc[included["eligibility"] == "include", "paper"]), "the file less the two papers IS the committed included set"
    _each(r"on the 127 papers the filter keeps (\d+) of (\d+) \((\d+) by an Indian institution, (\d+) with no affiliation data, (\d+) foreign, (\d+) with no metadata\)",
          (kept, len(table), signals.get("india", 0), signals.get("no_affiliation", 0), signals.get("foreign", 0), signals.get("no_metadata", 0)), text=ADDENDA)
    _each(r"the country filter keeps (\d+) of (\d+) \((\d+) on an Indian institution, (\d+) on absent data, (\d+) foreign\)",
          (kept, len(table), signals.get("india", 0), signals.get("no_affiliation", 0), signals.get("foreign", 0)), text=ADDENDA)


def test_the_country_file_lists_exactly_the_committed_included_set_route_by_route():
    """ON EVERY CHECKOUT, data_raw/ or not: the paper list of outputs/included_country_check.csv equals the papers of outputs/included_set.csv whose
    eligibility is `include`, and each paper's route agrees. Without this, a change to the included set (a paper added, dropped or swapped) turned
    nothing red on a clean checkout: the data_raw test below skips there, and the file was held only to the filter and the document."""
    included = pd.read_csv(ROOT / "outputs" / "included_set.csv", dtype=str, keep_default_na=False)
    assert included["paper"].is_unique, "included_set.csv must list each paper once"
    included = included[included["eligibility"] == "include"]
    _departed_are_excluded()                         # the file was made on the 129: exactly the two papers the targeted round excluded (DEV-21) are still in it
    included = pd.concat([included, pd.DataFrame({"paper": list(LEFT_DEV21), "route": "adjudicated"})], ignore_index=True)
    table = _country()
    assert len(included) > 0, "the included set is empty: this test would pass on two empty lists"
    assert len(table) == len(included), f"{len(table)} papers in the country file, {len(included)} in the included set"
    assert set(table["paper"]) == set(included["paper"]), (
        f"only in the country file: {sorted(set(table['paper']) - set(included['paper']))}; only in the included set: {sorted(set(included['paper']) - set(table['paper']))}")
    assert dict(zip(table["paper"], table["route"])) == dict(zip(included["paper"], included["route"])), "a paper's route differs between the two files"


@NEEDS_DATA_RAW
def test_the_committed_country_check_covers_exactly_the_included_set_over_both_routes():
    """With data_raw/ present: the file's papers are the included set `load_included` names (adjudicated + agreed, re-read merged), route by route.
    SKIPS on a clean checkout, where the test above still holds the file to the filter and to the document."""
    included = prov.load_included(ROOT)
    table = _country()
    _departed_are_excluded()
    with_left = lambda papers: sorted(set(papers) | set(LEFT_DEV21))          # the file was made on the 129: the two papers of the targeted round (DEV-21) are put back
    assert sorted(table["paper"]) == with_left(prov.source_papers(included)) and len(table) == 129
    assert sorted(table.loc[table["route"] == "agreed", "paper"]) == prov.source_papers(included, "agreed")
    assert sorted(table.loc[table["route"] == "adjudicated", "paper"]) == with_left(prov.source_papers(included, "adjudicated"))


# --- what the document may claim about the country check (Task 19, fix round 5) ----------------------------------------------------------------
AFFILIATION_ALONE = (28, 129)  # included papers whose only evidence of being Indian is the authors' address (counted 19 Dec 2026; see DEV-14)


def test_the_affiliation_alone_figure_is_stated_the_same_wherever_it_appears():
    """28 of the 129 included papers rest on author affiliation alone. It is stated at every place the country filter's result is stated (the premise
    in DEV-14, the DEV-14 country bracket, DEV-15, the section's intro, the table row, the country paragraph): six sites, written on 18-19 December and left as
    written. This pins the figure the sites share; tests/test_india_basis.py derives it from the committed table and checks the addenda's 28 of the 127."""
    _each(r"(\d+) of the (\d+) included papers rest on author affiliation alone", AFFILIATION_ALONE, minimum=6)


def test_the_country_result_is_never_stated_without_the_affiliation_caveat_beside_it():
    """A caveat that appears only further down does not qualify a claim the reader meets earlier. Every statement that the filter keeps 129 carries
    `affiliation alone` within the next 1,000 characters, and the two DEV rows that make the reproducibility claim also carry the fetch limit
    (`live OpenAlex service`)."""
    sites = [m.start() for m in re.finditer(r"keeps (?:all )?129\b", DOC)]
    assert len(sites) >= 4, "the document no longer states the country result in the places this test guards"
    for at in sites:
        assert "affiliation alone" in DOC[at:at + 1000] or "affiliation alone" in DOC[max(0, at - 1500):at], f"no affiliation caveat beside: {DOC[at:at + 80]!r}"
    rows = [line for line in DOC.splitlines() if line.startswith("| DEV-14 |") or line.startswith("| DEV-15 |")]
    assert len(rows) == 2
    for row in rows:
        for m in re.finditer(r"keeps (?:all )?129\b", row):
            assert "affiliation alone" in row[m.start():m.start() + 1000], row[m.start():m.start() + 80]
            assert "live OpenAlex service" in row[m.start():m.start() + 1200], "the fetch limit is missing beside the reproducibility claim"
        assert re.search(r"keeps (?:all )?129\b", row), "each of DEV-14 and DEV-15 states the country result"


def test_the_document_does_not_overstate_reproducibility_or_assert_the_unproven_premise():
    for phrase in ("keeps 129 of 129, reproducibly", "reproducibly", "a figure anyone can re-run", "Every included paper is an Indian human study",
                   "every one of which is an Indian human study", "every one an Indian human study"):
        assert phrase not in DOC, f"the document still says {phrase!r}"
    # the absent-data paper is described as it is: a record that exists, with no country on any institution
    assert "has_metadata` yes) in which no institution carries a country" in DOC
    assert "128 kept on a recorded Indian institution, 1 kept on absent data and 0 foreign" in DOC


def test_the_table_row_for_the_country_filter_is_marked_as_the_historical_record_it_is():
    lines = DOC.splitlines()
    header = next(line for line in lines if line.startswith("| filter | result"))
    row = next(line for line in lines if line.startswith("| country: keep if affiliations name India"))
    cells = [c.strip() for c in header.strip("|").split("|")]
    assert "122 included papers" not in header and "as reported" in cells[1], "the header still presents 122 papers as the current result"
    cells = [c.strip() for c in row.strip("|").split("|")]
    assert len(cells) == 3
    assert "SUPERSEDED" in cells[1] and "keeps 120 of 120" in cells[1] and "keeps 129 of 129" in cells[1]
    assert cells[2] != "accepted" and "superseded" in cells[2], "the verdict cell reads as a current verdict on a superseded row"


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
