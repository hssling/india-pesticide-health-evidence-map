"""Phase 2, Task 12: the PRISMA flow."""
import pandas as pd
import pytest
from p12_fixtures import FULLTEXT, HANDSEARCH_LOG, PAPER_STATUS, POOL, RECORDS, RETRACTIONS, ROUTES, SEARCH_LOG

from pem.prisma import flow, stage_counts, stage_pool


def _flow(**over):
    args = dict(pool=POOL, ta_routes=ROUTES, fulltext=FULLTEXT, paper_status=PAPER_STATUS, records=RECORDS,
                retractions=RETRACTIONS, search_log=SEARCH_LOG, handsearch_log=HANDSEARCH_LOG)
    args.update(over)
    return flow(**args)


def _line(table, name):
    return table.set_index("line").loc[name]


def test_every_prisma_stage_reports_non_english_and_language_unknown_apart():
    three = pd.DataFrame({"key": ["a", "b", "c"], "language": ["eng", "fre", ""]})
    assert stage_counts(three, "identified") == {"n": 3, "non_english": 1, "language_unknown": 1}
    sp = stage_pool(POOL, ROUTES, FULLTEXT, PAPER_STATUS, RECORDS, RETRACTIONS)
    assert stage_counts(sp, "excluded_title_abstract") == {"n": 3, "non_english": 1, "language_unknown": 1}
    assert stage_counts(sp, "retracted") == {"n": 1, "non_english": 0, "language_unknown": 0}   # "eng;por" is English
    # the flow carries the three numbers on every counted line, not only in stage_counts
    table = _flow()
    for name in ("identified", "excluded_title_abstract", "full_text_sought", "included_papers", "included_studies"):
        row = _line(table, name)
        assert {"non_english", "language_unknown"} <= set(row.index) and row["non_english"] + row["language_unknown"] <= row["n"]


def test_a_missing_language_is_unknown_not_non_english():
    # a NaN language (a blank cell read without keep_default_na) must not become the string "nan", which is not "eng"
    pool = pd.DataFrame({"key": ["a", "b"], "language": [float("nan"), None]})
    assert stage_counts(pool, "identified") == {"n": 2, "non_english": 0, "language_unknown": 2}


def test_an_unknown_stage_is_an_error_not_zero():
    with pytest.raises(ValueError, match="no stage"):
        stage_counts(POOL, "typo_stage")


def test_a_stage_column_must_be_boolean():
    pool = POOL.assign(sought=["False", "True"] + ["False"] * 7)   # strings are all truthy: refuse them
    with pytest.raises(ValueError, match="boolean"):
        stage_counts(pool, "sought")


def test_the_flow_carries_the_abstract_only_retracted_and_poisoning_lines():
    lines = set(_flow()["line"])
    assert {"abstract_only", "retracted", "poisoning_total", "poisoning_included", "poisoning_acute_poisoning",
            "poisoning_poisoning_sequelae", "poisoning_ta_adjudicated"} <= lines


def test_the_flow_arithmetic_on_the_fixture():
    t = _flow()
    n = lambda name: int(_line(t, name)["n"])  # noqa: E731
    assert (n("identified"), n("screened"), n("excluded_title_abstract"), n("full_text_sought")) == (9, 9, 3, 6)
    assert (n("full_text_open"), n("abstract_only"), n("not_obtained_text"), n("retrieval_failed")) == (3, 2, 1, 0)
    assert n("sent_to_readers") == 5 and n("retracted") == 1 and n("excluded_full_text") == 2
    assert (n("excluded:no_comparison"), n("excluded:acute_poisoning")) == (1, 1)
    assert (n("included_papers"), n("included_papers_abstract_only"), n("included_studies")) == (2, 1, 2)
    assert (n("included_studies_main_layer"), n("included_studies_biomarker_layer"), n("included_studies_both_layers")) == (2, 1, 1)
    assert (n("poisoning_total"), n("poisoning_included"), n("poisoning_acute_poisoning"), n("poisoning_poisoning_sequelae")) == (2, 1, 1, 0)
    assert (n("poisoning_ta_adjudicated"), n("poisoning_ta_kept"), n("poisoning_ta_excluded")) == (2, 1, 1)
    assert n("retraction_check_unreachable") == 1 and n("title_only_screened") == 1


def test_identification_lines_carry_the_raw_source_counts_and_the_duplicates_removed():
    t = _flow()
    assert int(_line(t, "identified:main_pubmed")["n"]) == 8 and int(_line(t, "identified:main_europepmc")["n"]) == 3
    assert int(_line(t, "identified:handsearch")["n"]) == 3
    assert int(_line(t, "identified_raw_total")["n"]) == 14 and int(_line(t, "duplicates_removed")["n"]) == 5
    assert "2026-12-17" in _line(t, "identified:main_pubmed")["note"]
    # the raw counts are before de-duplication, where the language field is not held per record
    assert pd.isna(_line(t, "identified:main_pubmed")["non_english"])


def test_poisoning_lines_partition_the_poisoning_records():
    t = _flow()
    parts = ["poisoning_included", "poisoning_acute_poisoning", "poisoning_poisoning_sequelae", "poisoning_other"]
    assert sum(int(_line(t, p)["n"]) for p in parts) == int(_line(t, "poisoning_total")["n"])
    # a poisoning-flagged paper that is retracted or excluded for another reason sits in "other", never vanishes
    ps = PAPER_STATUS.copy()
    ps.loc[ps["paper"] == "k6", "matched_phrase"] = "chronic poisoning"
    t2 = _flow(paper_status=ps)
    assert int(_line(t2, "poisoning_other")["n"]) == 1 and int(_line(t2, "poisoning_total")["n"]) == 3


def test_a_record_in_the_flow_that_is_not_in_the_pool_is_refused():
    with pytest.raises(ValueError, match="not in the pool"):
        _flow(fulltext=pd.concat([FULLTEXT, pd.DataFrame({"key": ["zz"], "fulltext_status": ["full"]})]))


def test_every_sought_record_needs_a_retrieval_status():
    with pytest.raises(ValueError, match="no full-text status"):
        _flow(fulltext=FULLTEXT[FULLTEXT["key"] != "k8"])


def test_an_unsettled_title_and_abstract_route_is_refused():
    routes = ROUTES.assign(route=["adjudicate"] + ["exclude"] * 2 + ["full_text"] * 6)
    with pytest.raises(ValueError, match="adjudicate"):
        _flow(ta_routes=routes)


def test_every_sent_paper_has_a_decision_and_the_decisions_add_up():
    with pytest.raises(ValueError, match="no decision"):
        _flow(paper_status=PAPER_STATUS[PAPER_STATUS["paper"] != "k6"])
    extra = pd.concat([PAPER_STATUS, pd.DataFrame({"paper": ["k8"], "status": ["excluded"], "reason": ["review"],
                                                    "decided_by": ["rule"], "matched_phrase": [""], "study_id": [""]})])
    with pytest.raises(ValueError, match="were not sent"):       # k8 was never sent to the readers
        _flow(paper_status=extra)


def test_a_retraction_verdict_the_status_table_does_not_know_is_refused():
    r = RETRACTIONS.assign(verdict=["retracted"] + list(RETRACTIONS["verdict"][1:]))   # k4 retracted by the check, included in status
    with pytest.raises(ValueError, match="retract"):
        _flow(retractions=r)


def test_the_records_and_the_status_table_must_name_the_same_studies():
    with pytest.raises(ValueError, match="studies"):
        _flow(records=RECORDS[RECORDS["study_id"] != "S2"])


def test_a_retrieval_failed_record_is_counted_and_never_hidden():
    ft = FULLTEXT.assign(fulltext_status=["full", "abstract_only", "full", "abstract_only", "retrieval_failed", "full"])
    assert int(_line(_flow(fulltext=ft), "retrieval_failed")["n"]) == 1


def test_the_searches_cannot_have_retrieved_fewer_records_than_the_pool_holds():
    small = SEARCH_LOG.assign(retrieved=["1", "1"])
    with pytest.raises(ValueError, match="more records than the searches"):
        _flow(search_log=small, handsearch_log=HANDSEARCH_LOG.assign(n_items=["0", "0"]))


@pytest.mark.parametrize("which", ["ta_routes", "paper_status", "retractions"])
def test_every_file_is_checked_for_records_that_are_not_in_the_pool(which):
    base = {"ta_routes": ROUTES, "paper_status": PAPER_STATUS, "retractions": RETRACTIONS}[which]
    key = "paper" if which == "paper_status" else "key"
    stray = base.iloc[[0]].copy()
    stray[key] = "zz"
    with pytest.raises(ValueError, match="not in the pool"):
        _flow(**{which: pd.concat([base, stray], ignore_index=True)})


def test_the_pool_cannot_list_a_key_twice_nor_the_routes_miss_a_record():
    with pytest.raises(ValueError, match="twice"):
        _flow(pool=pd.concat([POOL, POOL.iloc[[0]]], ignore_index=True))
    with pytest.raises(ValueError, match="no title-and-abstract route"):
        _flow(ta_routes=ROUTES.iloc[:-1])


def test_unknown_statuses_are_refused():
    with pytest.raises(ValueError, match="unknown full-text statuses"):
        _flow(fulltext=FULLTEXT.assign(fulltext_status=["full", "abstract_only", "full", "abstract_only", "gone", "full"]))
    with pytest.raises(ValueError, match="unknown paper statuses"):
        _flow(paper_status=PAPER_STATUS.assign(status=["included", "included", "excluded", "withdrawn", "excluded"]))


def test_an_adjudication_that_is_neither_a_duplicate_nor_poisoning_is_refused_and_a_duplicate_is_not_poisoning():
    odd = ROUTES.copy()
    odd.loc[odd["key"] == "k1", ["adjudication_decision", "reason1", "reason2"]] = ["exclude", "animal_or_in_vitro", "animal_or_in_vitro"]
    with pytest.raises(ValueError, match="neither a duplicate nor a poisoning"):
        _flow(ta_routes=odd)
    dup = odd.copy()
    dup.loc[dup["key"] == "k1", "route_note"] = "duplicate_text_without_a_kept_record"
    t = _flow(ta_routes=dup)
    assert int(_line(t, "poisoning_ta_adjudicated")["n"]) == 2            # the duplicate adjudication is not a poisoning record


def test_an_included_paper_without_a_study_id_is_refused():
    with pytest.raises(ValueError, match="no study_id"):
        _flow(paper_status=PAPER_STATUS.assign(study_id=["S1", "", "", "", ""]))


@pytest.mark.parametrize("line", ["excluded_title_abstract", "full_text_sought", "full_text_open", "abstract_only", "not_obtained_text",
                                  "sent_to_readers", "included_papers", "retracted", "excluded_full_text", "excluded:no_comparison",
                                  "poisoning_included", "poisoning_other", "poisoning_ta_kept", "included_studies_both_layers",
                                  "included_studies_main_layer"])
def test_the_arithmetic_check_fails_when_any_line_it_uses_is_off_by_one(line):
    from pem.prisma import _check_arithmetic
    t = _flow()
    _check_arithmetic(t)                                                    # the genuine flow passes
    t.loc[t["line"] == line, "n"] += 1
    with pytest.raises(ValueError, match="does not add up"):
        _check_arithmetic(t)


# ---- fix round 1: unequal groups, and the two guards that no test reached ---------------------------------------------------

def _three_included_papers():
    """The fixture plus a third included paper k10 (full text, study S3, its own record): included papers 3, of which abstract only 1
    and open full text 2, so a line that counts the wrong group cannot hide behind the fixture's 1 and 1."""
    pool = pd.concat([POOL, pd.DataFrame({"key": ["k10"], "language": ["eng"], "title": ["title 10"], "year": ["2010"], "journal": ["J"],
                                          "sources": ["pubmed"]})], ignore_index=True)
    routes = pd.concat([ROUTES, pd.DataFrame({"key": ["k10"], "route": ["full_text"], "route_note": [""], "reason1": [""], "reason2": [""],
                                              "adjudication_decision": [""], "no_abstract": ["no"]})], ignore_index=True)
    fulltext = pd.concat([FULLTEXT, pd.DataFrame({"key": ["k10"], "fulltext_status": ["full"]})], ignore_index=True)
    status = pd.concat([PAPER_STATUS, pd.DataFrame({"paper": ["k10"], "status": ["included"], "reason": ["include"], "decided_by": ["rule"],
                                                    "matched_phrase": [""], "study_id": ["S3"]})], ignore_index=True)
    from p12_fixtures import rec, records_frame
    records = pd.concat([RECORDS, records_frame([rec("S3", "k10", "molecule", "ddt", group="breast_cancer")])], ignore_index=True)
    retractions = pd.concat([RETRACTIONS, pd.DataFrame({"key": ["k10"], "verdict": ["not_retracted"], "checked_on": ["2026-12-18"],
                                                        "retry_round": ["0"]})], ignore_index=True)
    return dict(pool=pool, ta_routes=routes, fulltext=fulltext, paper_status=status, records=records, retractions=retractions)


def test_the_included_split_is_right_when_the_groups_are_not_the_same_size():
    t = _flow(**_three_included_papers())
    n = lambda name: int(_line(t, name)["n"])  # noqa: E731
    assert (n("included_papers"), n("included_papers_abstract_only"), n("full_text_open"), n("abstract_only")) == (3, 1, 4, 2)
    assert n("included_papers") - n("included_papers_abstract_only") == 2           # the full-text included papers, not 1
    assert (n("included_studies"), n("sent_to_readers"), n("full_text_sought")) == (3, 6, 7)


def test_a_flow_that_claims_more_studies_than_papers_is_refused_by_that_guard_alone():
    from pem.prisma import _check_arithmetic
    t = _flow()
    t.loc[t["line"] == "included_studies", "n"] = 3                                   # papers: 2
    t.loc[t["line"] == "included_studies_main_layer", "n"] = 3                        # keep the layer equation true: both = 3 + 1 - 3
    with pytest.raises(ValueError, match="more studies than included papers") as err:
        _check_arithmetic(t)
    assert "!=" not in str(err.value)                                                  # no other equation fails: this guard is what raised


def test_a_line_whose_language_counts_exceed_its_records_is_refused():
    from pem.prisma import _check_arithmetic
    t = _flow()
    _check_arithmetic(t)
    t.loc[t["line"] == "retracted", ["non_english", "language_unknown"]] = [1, 1]       # n is 1: 2 > 1
    with pytest.raises(ValueError, match="retracted: language counts exceed n"):
        _check_arithmetic(t)
