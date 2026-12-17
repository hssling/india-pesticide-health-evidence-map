import pandas as pd
import pytest

from pem.evidence import eligible, link_reports, ohat_tier, outcome_group

BASE = dict(india=True, english=True, design="cross_sectional", comparison=True,
            outcome="nerve conduction", exposure="occupational spraying", review=False, human=True)
COLS = ["paper_id", "population", "report_type", "fulltext_status", "year"]
papers_fx = pd.DataFrame([
    # P1 and P2 are one cohort: the summary is listed first on purpose, so "first row" cannot be what picks the primary
    ("P2", "Kerala sprayers cohort", "conference_abstract", "abstract_only", 2014),
    ("P1", "Kerala sprayers cohort", "full_paper", "full", 2016),
], columns=COLS)
three_fx = pd.concat([papers_fx, pd.DataFrame([("P3", "Punjab cotton belt", "full_paper", "full", 2012)], columns=COLS)],
                     ignore_index=True)


def test_poisoning_survivors_out_sprayers_in():
    base = dict(india=True, english=True, design="cross_sectional", comparison=True,
                outcome="nerve conduction", exposure="occupational spraying", review=False, human=True)
    assert eligible(base) == (True, "include", "main")
    assert eligible({**base, "exposure": "organophosphate poisoning survivors"})[1] == "poisoning_sequelae"
    assert eligible({**base, "outcome": "depression"})[1] == "out_of_scope_outcome"
    assert eligible({**base, "outcome": "micronucleus frequency"})[2] == "biomarker"
    assert eligible({**base, "design": "ecological", "comparison": False})[0] is True
    assert eligible({**base, "language": "Hindi"}) == (True, "include", "main")


@pytest.mark.parametrize("exposure", [
    "occupational pesticide spraying", "farm workers examined during the spraying season",
    "sprayers tested within a week of the end of the spraying season", "residence near cotton fields",
    "serum organochlorine levels", "chronic exposure; no history of poisoning", "pesticide applicators without any poisoning episode"])
def test_repeated_exposure_stays_in_whenever_tested(exposure):
    assert eligible({**BASE, "exposure": exposure}) == (True, "include", "main")


@pytest.mark.parametrize("exposure,outcome,code", [
    ("survivors of organophosphate poisoning", "cognitive deficit", "poisoning_sequelae"),
    ("previous pesticide poisoning episode", "peripheral neuropathy", "poisoning_sequelae"),
    ("patients who recovered from acute pesticide intoxication", "nerve conduction", "poisoning_sequelae"),
    ("occupational spraying", "delayed neuropathy after organophosphate poisoning", "poisoning_sequelae"),
    ("acute organophosphate poisoning", "cholinesterase depression", "acute_poisoning"),
    ("pesticide ingestion (poisoning) admissions", "intermediate syndrome", "acute_poisoning"),
    ("occupational spraying", "organophosphate poisoning", "acute_poisoning"),
])
def test_poisoning_is_out_acute_and_sequelae_alike(exposure, outcome, code):
    assert eligible({**BASE, "exposure": exposure, "outcome": outcome})[:2] == (False, code)


@pytest.mark.parametrize("outcome", ["depression", "anxiety", "suicide", "male infertility", "sperm count",
                                     "hypothyroidism", "birth weight", "diabetes"])
def test_excluded_outcomes_are_out(outcome):
    assert eligible({**BASE, "outcome": outcome})[:2] == (False, "out_of_scope_outcome")


def test_one_in_scope_outcome_keeps_the_study():
    assert eligible({**BASE, "outcome": "depression and Parkinson's disease"}) == (True, "include", "main")
    assert eligible({**BASE, "outcome": "micronucleus frequency and breast cancer"}) == (True, "include", "main")


@pytest.mark.parametrize("change,code", [
    ({"india": False}, "not_india"),
    ({"india": False, "diaspora": True}, "diaspora"),
    ({"human": False}, "animal_or_in_vitro"),
    ({"review": True}, "review"),
    ({"design": "case_report"}, "no_comparison"),
    ({"design": "case_series", "comparison": False}, "no_comparison"),
    ({"comparison": False}, "no_comparison"),
    ({"design": "cohort", "comparison": False}, "no_comparison"),
    ({"multi_country": True, "india_separable": False}, "india_not_separable"),
])
def test_exclusion_reason_codes(change, code):
    assert eligible({**BASE, **change})[:2] == (False, code)


def test_a_reason_is_never_a_language_and_inclusion_cases_are_kept():
    assert eligible({**BASE, "english": False, "language": "Marathi"})[1] == "include"
    assert eligible({**BASE, "multi_country": True, "india_separable": True})[0] is True
    assert eligible({**BASE, "design": "case_control", "comparison": False})[0] is True  # cases and controls are the comparison
    assert eligible({**BASE, "design": "cohort"})[0] is True


def test_exclusions_return_no_layer():
    assert eligible({**BASE, "review": True}) == (False, "review", None)


def test_missing_fields_and_unknown_designs_are_refused_not_defaulted():
    with pytest.raises(ValueError, match="comparison"):
        eligible({k: v for k, v in BASE.items() if k != "comparison"})
    with pytest.raises(ValueError, match="design"):
        eligible({**BASE, "design": "qualitative"})


def test_outcome_groups():
    assert outcome_group("acute lymphoblastic leukaemia in children") == "childhood_cancer"
    assert outcome_group("non-Hodgkin lymphoma") == "haem_cancer"
    assert outcome_group("Parkinson's disease") == "parkinson"
    assert outcome_group("Mini-Mental State Examination score") == "dementia_cognitive"
    assert outcome_group("IQ at age 7") == "neurodevelopment"
    assert outcome_group("anxiety") is None


@pytest.mark.parametrize("text,group", [
    ("breast cancer", "breast_cancer"), ("carcinoma of the breast", "breast_cancer"),
    ("multiple myeloma", "haem_cancer"), ("leukemia", "haem_cancer"), ("Hodgkin lymphoma", "haem_cancer"),
    ("prostate cancer", "other_solid_cancer"), ("thyroid cancer", "other_solid_cancer"),
    ("gallbladder carcinoma", "other_solid_cancer"), ("cancer (all sites)", "other_solid_cancer"),
    ("neuroblastoma", "childhood_cancer"), ("breast cancer in adolescents", "childhood_cancer"),
    ("childhood leukaemia", "childhood_cancer"), ("paediatric brain tumours", "childhood_cancer"),
    ("parkinsonism", "parkinson"),
    ("Alzheimer's disease", "dementia_cognitive"), ("dementia", "dementia_cognitive"), ("MMSE", "dementia_cognitive"),
    ("cognitive impairment in farmers", "dementia_cognitive"),
    ("amyotrophic lateral sclerosis", "mnd"), ("motor neurone disease", "mnd"), ("ALS", "mnd"),
    ("peripheral neuropathy", "neuropathy"), ("polyneuropathy", "neuropathy"),
    ("autism spectrum disorder", "neurodevelopment"), ("ADHD", "neurodevelopment"),
    ("intellectual disability", "neurodevelopment"), ("cognitive scores in school children", "neurodevelopment"),
    ("neurobehavioural performance in children", "neurodevelopment"),
    ("nerve conduction velocity", "adult_function"), ("neurobehavioural test battery", "adult_function"),
    ("vibration perception threshold", "adult_function"),
    ("depression", None), ("suicide", None), ("anxiety", None), ("infertility", None), ("hypothyroidism", None),
    ("micronucleus frequency", None), ("serum cholinesterase", None), ("", None),
])
def test_outcome_group_table(text, group):
    assert outcome_group(text) == group


def test_childhood_takes_precedence_over_site_groups_and_neuropathy_over_function():
    assert outcome_group("childhood breast cancer") == "childhood_cancer"
    assert outcome_group("lymphoma in children") == "childhood_cancer"
    assert outcome_group("neuropathy assessed by nerve conduction") == "neuropathy"


def test_one_population_two_papers():
    out = link_reports(papers_fx)        # P1 full case-control, P2 conference summary, same cohort label
    assert out.study_id.nunique() == 1 and out.loc[out.primary, "paper_id"].item() == "P1"


def test_link_reports_primary_is_the_most_complete_and_the_linked_list_is_the_others():
    out = link_reports(three_fx).set_index("paper_id")
    assert out.loc["P1", "primary"] and not out.loc["P2", "primary"] and out.loc["P3", "primary"]
    assert out.loc["P1", "linked_reports"] == "P2" and out.loc["P2", "linked_reports"] == "P1"
    assert out.loc["P3", "linked_reports"] == ""
    assert out.loc["P1", "study_id"] == out.loc["P2", "study_id"] != out.loc["P3", "study_id"]


def test_link_reports_labels_match_without_case_or_spacing_and_ids_are_stable():
    messy = three_fx.assign(population=["kerala  sprayers cohort ", "Kerala Sprayers Cohort", "Punjab cotton belt"])
    a, b = link_reports(messy), link_reports(messy.iloc[::-1].reset_index(drop=True))
    assert a.study_id.nunique() == 2
    assert dict(zip(a.paper_id, a.study_id)) == dict(zip(b.paper_id, b.study_id))   # input order does not move ids


def test_link_reports_report_type_beats_year_and_fulltext_breaks_a_tie():
    papers = pd.DataFrame([
        ("A", "X", "full_paper", "abstract_only", 2010), ("B", "X", "full_paper", "full", 2010),
        ("C", "X", "short_report", "full", 2020), ("D", "Y", "full_paper", "full", 2010),
        ("E", "Y", "full_paper", "full", 2012)], columns=COLS)
    out = link_reports(papers).set_index("paper_id")
    assert out["primary"].to_dict() == {"A": False, "B": True, "C": False, "D": False, "E": True}  # D/E: later follow-up


def test_link_reports_refuses_a_paper_with_no_population_label_and_leaves_the_input_alone():
    blank = three_fx.assign(population=["Kerala sprayers cohort", "  ", "Punjab cotton belt"])
    with pytest.raises(ValueError, match="population"):
        link_reports(blank)
    before = three_fx.copy()
    link_reports(three_fx)
    pd.testing.assert_frame_equal(three_fx, before)
    with pytest.raises(ValueError, match="report_type"):
        link_reports(three_fx.assign(report_type="blog"))


def test_ohat_tier():
    low = dict(confounding="probably_low", exposure="definitely_low", outcome="probably_low")
    assert ohat_tier(low, "full") == "1"
    assert ohat_tier({**low, "exposure": "definitely_high"}, "full") == "3"
    assert ohat_tier(low, "abstract_only") == "not_assessable"


def test_ohat_tier_middle_and_edges():
    low = dict(confounding="probably_low", exposure="definitely_low", outcome="probably_low")
    assert ohat_tier({**low, "confounding": "probably_high"}, "full") == "2"          # one probable concern: neither tier
    assert ohat_tier({**low, "outcome": "definitely_low", "confounding": "definitely_low"}, "full") == "1"
    assert ohat_tier({**low, "confounding": "probably_high", "outcome": "probably_high"}, "full") == "3"
    assert ohat_tier(dict(confounding="probably_high", exposure="probably_high", outcome="probably_high"), "full") == "3"
    assert ohat_tier({**low, "confounding": "definitely_high"}, "abstract_only") == "not_assessable"  # abstract wins


def test_ohat_tier_refuses_what_it_cannot_rate():
    low = dict(confounding="probably_low", exposure="definitely_low", outcome="probably_low")
    with pytest.raises(ValueError, match="outcome"):
        ohat_tier({k: v for k, v in low.items() if k != "outcome"}, "full")
    with pytest.raises(ValueError, match="low"):
        ohat_tier({**low, "exposure": "low"}, "full")
    with pytest.raises(ValueError, match="fulltext_status"):
        ohat_tier(low, "paywalled")


def test_what_this_module_produces_satisfies_the_linkage_record_checks():
    from pem.linkage import RECORD_COLUMNS, register_to_studies
    low = dict(confounding="probably_low", exposure="probably_low", outcome="probably_low")
    rows = []
    for study, text, layer, tier in (("S001", "Parkinson's disease", "main", ohat_tier(low, "full")),
                                     ("S002", "non-Hodgkin lymphoma", "main", ohat_tier(low, "abstract_only")),
                                     ("S003", "micronucleus frequency", "biomarker", "checklist")):
        keep, reason, got = eligible({**BASE, "outcome": text})
        assert (keep, got) == (True, layer), (text, reason)
        group = outcome_group(text) or "genotoxicity"   # biomarker records name their marker family instead
        rows.append((study, got, "cross_sectional", "molecule", "chlorpyrifos", "organophosphate", group, "positive", tier))
    out = register_to_studies(pd.DataFrame(rows, columns=RECORD_COLUMNS),
                              pd.DataFrame({"active": ["chlorpyrifos"], "tier": ["3"], "cls": ["organophosphate"]}))
    assert out.set_index("active").loc["chlorpyrifos", ["n_molecule_studies", "n_biomarker_studies"]].tolist() == [2, 1]


def test_yes_no_strings_from_the_extraction_csv_are_read_as_booleans():
    # "no" is a non-empty string and would be truthy if read as is
    assert eligible({**BASE, "india": "no"})[1] == "not_india"
    assert eligible({**BASE, "comparison": "No"})[1] == "no_comparison"
    assert eligible({**BASE, "human": "no"})[1] == "animal_or_in_vitro"
    assert eligible({**BASE, "review": "yes"})[1] == "review"
    assert eligible({**BASE, "diaspora": "no", "multi_country": "no", "india_separable": "no"}) == (True, "include", "main")
    assert eligible({**BASE, "multi_country": "yes", "india_separable": "no"})[1] == "india_not_separable"
    assert eligible({**{k: ("yes" if v is True else "no" if v is False else v) for k, v in BASE.items()}}) == (
        True, "include", "main")


def test_a_blank_or_unrecognised_flag_is_refused_when_required():
    with pytest.raises(ValueError, match="india"):
        eligible({**BASE, "india": ""})
    with pytest.raises(ValueError, match="review"):
        eligible({**BASE, "review": "maybe"})
