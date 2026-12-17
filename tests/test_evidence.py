import re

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


# ---- review fixes: an includable study must never be dropped silently ----

IN_SCOPE_OUTCOMES = {
    "tremor": "adult_function", "neurodegenerative disease": "adult_function",
    "neurological symptoms": "adult_function", "neurological disorders": "adult_function",
    "neurotoxicity": "adult_function", "motor deficits": "adult_function",
    "mental retardation": "neurodevelopment", "cerebral palsy": "neurodevelopment",
    "psychomotor development": "neurodevelopment", "Hodgkin disease": "haem_cancer",
    "mesothelioma": "other_solid_cancer", "neurotoxicity in children": "neurodevelopment",
}


@pytest.mark.parametrize("text,group", IN_SCOPE_OUTCOMES.items())
def test_in_scope_outcomes_the_first_vocabulary_missed(text, group):
    assert outcome_group(text) == group
    assert eligible({**BASE, "outcome": text}) == (True, "include", "main")


@pytest.mark.parametrize("outcome", ["serum zinc and some novel marker", "unusual finding X", "xyzzy"])
def test_an_unrecognised_outcome_is_not_excluded(outcome):
    # the function must be able to say "I do not know" without dropping the study
    assert eligible({**BASE, "outcome": outcome}) == (True, "outcome_unclassified", None)


@pytest.mark.parametrize("outcome", ["", "  ", None, float("nan")])
def test_a_blank_or_missing_outcome_is_not_excluded(outcome):
    assert eligible({**BASE, "outcome": outcome}) == (True, "outcome_unclassified", None)


def test_an_unclassified_outcome_still_meets_the_other_exclusions():
    assert eligible({**BASE, "outcome": "xyzzy", "review": True})[:2] == (False, "review")
    assert eligible({**BASE, "outcome": "xyzzy", "comparison": False})[:2] == (False, "no_comparison")


@pytest.mark.parametrize("outcome", [
    "depression", "anxiety", "suicidal ideation", "schizophrenia", "male infertility", "sperm count", "semen quality",
    "spontaneous abortion", "stillbirth", "preterm birth", "low birth weight", "congenital malformations",
    "pubertal development in adolescent boys", "menstrual irregularity", "hypothyroidism", "thyroid function",
    "diabetes", "insulin resistance", "testosterone level", "obesity"])
def test_psychiatric_reproductive_and_endocrine_outcomes_are_named_and_out(outcome):
    assert eligible({**BASE, "outcome": outcome})[:2] == (False, "out_of_scope_outcome")


def test_a_cancer_of_an_endocrine_or_reproductive_organ_is_still_in():
    assert eligible({**BASE, "outcome": "thyroid cancer"}) == (True, "include", "main")
    assert eligible({**BASE, "outcome": "testicular cancer"}) == (True, "include", "main")


@pytest.mark.parametrize("exposure", [
    "sprayers; poisoning cases were excluded", "participants not poisoned", "poisoning cases not included",
    "farmers (those with poisoning were excluded)", "intoxication cases ruled out", "sprayers, never poisoned",
    "workers; no poisoning"])
def test_a_negation_after_the_word_keeps_the_study(exposure):
    assert eligible({**BASE, "exposure": exposure}) == (True, "include", "main")


def test_a_real_poisoning_study_with_a_nearby_negation_is_still_out():
    assert eligible({**BASE, "exposure": "acute poisoning cases; controls were not exposed"})[1] == "acute_poisoning"


def test_link_reports_treats_missing_labels_as_blank_not_as_one_population():
    for missing in (float("nan"), None, pd.NA):
        papers = three_fx.assign(population=["Kerala sprayers cohort", missing, missing]).astype({"population": object})
        with pytest.raises(ValueError, match="population"):
            link_reports(papers)


@pytest.mark.parametrize("text,group", [
    ("breast cancer and number of children", "breast_cancer"), ("lymphoma, no. of children as covariate", "haem_cancer"),
    ("cancer; children ever born", "other_solid_cancer"), ("cancer in schoolchildren", "childhood_cancer"),
    ("pubertal development in adolescent boys", None), ("growth and development of infants", None),
    ("cognitive development in infants", "neurodevelopment"),
])
def test_child_word_and_development_word_are_not_over_read(text, group):
    assert outcome_group(text) == group


@pytest.mark.parametrize("blank", ["", None, float("nan"), "unclear"])
def test_a_blank_india_separable_on_a_multi_country_paper_is_not_an_exclusion(blank):
    study = {**BASE, "multi_country": "yes", "india_separable": blank}
    assert eligible(study) == (True, "india_separability_unclear", "main")
    assert eligible({**study, "review": True})[:2] == (False, "review")


# ---- bundle C carry-over fixes (bundle B re-review) ----

@pytest.mark.parametrize("text", [
    "cancers of the lymphatic and haematopoietic system", "hematologic malignancies", "haematological malignancy",
    "lympho-haematopoietic cancers", "cancer of the hematopoietic system", "haematologic cancer"])
def test_blood_cancers_named_by_system_are_haematological_not_solid(text):
    assert outcome_group(text) == "haem_cancer"


def test_a_solid_cancer_with_a_lymphatic_word_is_not_over_read_as_blood_cancer_by_other_words():
    assert outcome_group("breast cancer") == "breast_cancer"
    assert outcome_group("gallbladder carcinoma") == "other_solid_cancer"


@pytest.mark.parametrize("text", ["cancer in women with children", "breast cancer in women whose children were studied",
                                  "cancer among mothers whose children attend school"])
def test_children_as_a_covariate_or_relation_are_not_a_child_population(text):
    assert outcome_group(text) != "childhood_cancer"


@pytest.mark.parametrize("exposure", [
    "patients with acute poisoning were not excluded", "poisoning cases were not excluded; controls healthy",
    "acute poisoning patients and controls excluded", "pesticide poisoning cases and controls were excluded"])
def test_a_double_negation_or_a_conjunction_does_not_cancel_the_poisoning(exposure):
    keep, reason, _ = eligible({**BASE, "exposure": exposure})
    assert (keep, reason) == (False, "acute_poisoning")


@pytest.mark.parametrize("text,group", [
    ("ataxia", "adult_function"), ("gait disturbance", "adult_function"), ("paraesthesia", "adult_function"),
    ("paresthesias in hands", "adult_function"), ("numbness of the feet", "adult_function"),
    ("epilepsy", "adult_function"), ("muscle weakness", "adult_function"),
    ("neurological impairment", "adult_function"), ("neurological abnormalities", "adult_function"),
    ("nerve damage", "neuropathy"),
    ("motor development", "neurodevelopment"), ("learning disability", "neurodevelopment"),
    ("developmental disorders", "neurodevelopment"), ("learning disabilities in school children", "neurodevelopment"),
    ("neurological impairment in children", "neurodevelopment")])
def test_commonest_in_scope_phrasings_are_classified_not_left_to_adjudication(text, group):
    assert outcome_group(text) == group
    assert eligible({**BASE, "outcome": text}) == (True, "include", "main")


# ---- bundle C fix round: poisoning goes to adjudication, both outcome kinds, abstract-only comparison ----
from pem.evidence import POISONING_CODES, ROUTING_CODES, poisoning_phrase, record_layer, screen  # noqa: E402


def test_chronic_pesticide_poisoning_among_sprayers_reaches_adjudication_not_exclusion():
    study = {**BASE, "exposure": "chronic pesticide poisoning among sprayers", "design": "cross_sectional",
             "comparison": "yes"}
    assert eligible(study)[:2] == (False, "acute_poisoning")        # the rule's provisional verdict
    out = screen(study)
    assert out["keep"] is True and out["adjudicate"] is True and out["reason"] == "poisoning_to_adjudicate"
    assert out["provisional_reason"] == "acute_poisoning" and "poisoning" in out["matched_phrase"]
    assert out["reason"] != "include"                               # counted as included only by reason == "include"


@pytest.mark.parametrize("exposure,outcome,code", [
    ("survivors of organophosphate poisoning", "cognitive deficit", "poisoning_sequelae"),
    ("long-term sprayers; chronic intoxication", "nerve conduction", "poisoning_sequelae"),
    ("acute organophosphate poisoning", "cholinesterase depression", "acute_poisoning")])
def test_every_poisoning_exclusion_carries_its_matched_phrase_to_adjudication(exposure, outcome, code):
    out = screen({**BASE, "exposure": exposure, "outcome": outcome})
    assert (out["keep"], out["adjudicate"], out["provisional_reason"]) == (True, True, code)
    assert re.search(r"poison|intoxicat", out["matched_phrase"])
    assert set(POISONING_CODES) == {"acute_poisoning", "poisoning_sequelae"}


def test_sequelae_phrase_names_the_word_that_tipped_the_code():
    assert "sequelae word: 'survivor'" in poisoning_phrase("survivors of organophosphate poisoning", "cognitive deficit")
    assert poisoning_phrase("occupational spraying", "nerve conduction") == ""


def test_screen_passes_includes_and_rule_exclusions_through_and_routes_the_codes_that_need_a_read():
    assert screen(BASE) == {"keep": True, "reason": "include", "layer": "main", "adjudicate": False,
                            "provisional_reason": "", "matched_phrase": "", "also_biomarker": False}
    assert screen({**BASE, "review": True})["adjudicate"] is False and screen({**BASE, "review": True})["keep"] is False
    for study, code in (({**BASE, "outcome": "xyzzy"}, "outcome_unclassified"),
                        ({**BASE, "multi_country": "yes", "india_separable": ""}, "india_separability_unclear")):
        out = screen(study)
        assert (out["keep"], out["reason"], out["adjudicate"]) == (True, code, True) and code in ROUTING_CODES


def test_a_study_with_both_kinds_of_outcome_is_main_and_also_biomarker():
    out = screen({**BASE, "outcome": "micronucleus frequency and breast cancer"})
    assert (out["layer"], out["also_biomarker"], out["reason"]) == ("main", True, "include")
    assert screen({**BASE, "outcome": "breast cancer"})["also_biomarker"] is False
    assert screen({**BASE, "outcome": "micronucleus frequency"})["layer"] == "biomarker"
    assert record_layer("genotoxicity") == record_layer("cholinesterase") == "biomarker"
    assert record_layer("breast_cancer") == "main"


@pytest.mark.parametrize("silent", ["", None, "unclear", "not stated", float("nan")])
def test_an_abstract_silent_about_a_comparison_is_routed_not_excluded(silent):
    study = {**BASE, "comparison": silent, "fulltext_status": "abstract_only"}
    assert eligible(study) == (True, "comparison_not_stated", "main")
    assert screen(study)["adjudicate"] is True


def test_a_full_text_without_a_comparison_is_still_excluded_and_a_stated_no_is_a_no():
    assert eligible({**BASE, "comparison": "no", "fulltext_status": "abstract_only"})[:2] == (False, "no_comparison")
    assert eligible({**BASE, "comparison": "no", "fulltext_status": "full"})[:2] == (False, "no_comparison")
    with pytest.raises(ValueError, match="comparison"):
        eligible({**BASE, "comparison": "", "fulltext_status": "full"})


@pytest.mark.parametrize("text,group", [("breast cancer in women of childbearing age", "breast_cancer"),
                                        ("cancer in women of child-bearing age", "other_solid_cancer"),
                                        ("cancer in women of child bearing age", "other_solid_cancer"),
                                        ("cancer in children", "childhood_cancer")])
def test_childbearing_is_not_a_child_population(text, group):
    assert outcome_group(text) == group
