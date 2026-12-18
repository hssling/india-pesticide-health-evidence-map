"""Shared test material for Task 12 (PRISMA, tables, figures): one small, fully worked pipeline state.

Nine pool records:
  k1 eng      title-and-abstract exclusion
  k2 fre      title-and-abstract exclusion (non-English)
  k3 (blank)  title-and-abstract exclusion, settled by the poisoning adjudication (language unknown)
  k4 eng      full text, included: study S1 (main-layer and biomarker records)
  k5 eng      abstract only, included: study S2 (main layer only), came through the poisoning route and was kept
  k6 eng      full text, excluded at full text (no_comparison)
  k7 eng;por  abstract only, retracted
  k8 eng      full text not obtained
  k9 fre      full text, excluded as acute_poisoning (poisoning route, settled as an exclusion)
"""
import pandas as pd

from pem.linkage import RECORD_COLUMNS

POOL = pd.DataFrame({
    "key": [f"k{i}" for i in range(1, 10)],
    "language": ["eng", "fre", "", "eng", "eng", "eng", "eng;por", "eng", "fre"],
    "title": [f"title {i}" for i in range(1, 10)], "year": ["2010"] * 9, "journal": ["J"] * 9,
    "sources": ["pubmed", "pubmed", "europepmc;pubmed", "pubmed", "europepmc", "handsearch", "pubmed", "pubmed", "pubmed"]})

ROUTES = pd.DataFrame({
    "key": [f"k{i}" for i in range(1, 10)],
    "route": ["exclude", "exclude", "exclude"] + ["full_text"] * 6,
    "route_note": [""] * 9,
    "reason1": ["animal_or_in_vitro", "not_india", "acute_poisoning", "", "poisoning_sequelae", "", "", "", ""],
    "reason2": ["animal_or_in_vitro", "not_india", "acute_poisoning", "", "acute_poisoning", "", "", "", ""],
    "adjudication_decision": ["", "", "exclude", "", "include", "", "", "", ""],
    "no_abstract": ["no", "no", "yes", "no", "no", "no", "no", "no", "no"]})

FULLTEXT = pd.DataFrame({"key": ["k4", "k5", "k6", "k7", "k8", "k9"],
                         "fulltext_status": ["full", "abstract_only", "full", "abstract_only", "not_obtained_text", "full"]})

PAPER_STATUS = pd.DataFrame({
    "paper": ["k4", "k5", "k6", "k7", "k9"],
    "status": ["included", "included", "excluded", "retracted", "excluded"],
    "reason": ["include", "include", "no_comparison", "retracted", "acute_poisoning"],
    "decided_by": ["rule", "adjudicator", "rule", "retraction check", "adjudicator"],
    "matched_phrase": ["", "chronic poisoning", "", "", "acute poisoning"],
    "study_id": ["S1", "S2", "", "", ""]})

RETRACTIONS = pd.DataFrame({
    "key": ["k4", "k5", "k6", "k7", "k8", "k9"],
    "verdict": ["not_retracted", "not_retracted", "not_retracted", "retracted", "unreachable", "not_retracted"],
    "checked_on": ["2026-12-18"] * 6, "retry_round": ["0"] * 6})

SEARCH_LOG = pd.DataFrame({
    "source": ["pubmed", "europepmc"], "query_key": ["main_pubmed", "main_europepmc"],
    "search_date": ["2026-12-17", "2026-12-17"], "hit_count": ["8", "3"], "retrieved": ["8", "3"],
    "count_provenance": ["registered", "registered"]})

HANDSEARCH_LOG = pd.DataFrame({"journal": ["IJMR", "IJMR"], "volume": ["1", "1"], "issue": ["1", "2"],
                               "source": ["PubMed, by ISSN"] * 2, "date_listed": ["2026-12-17"] * 2, "n_items": ["1", "2"]})

EXTRA = ["record_id", "paper", "primary_paper", "pesticide_as_named", "outcome_text", "comparison", "effect_measure",
         "estimate", "ci_low", "ci_high", "direction_rule", "notes", "population", "population_id", "state", "period",
         "n_participants", "exposure_route", "exposure_method", "fulltext_status", "language", "report_type", "year",
         "linked_reports", "bm_comparison", "bm_lab_blinded", "bm_n_adequate", "bm_smoking_age", "key_group", "key_group_size"]


def rec(study, paper, level, active="", cls="", group="haem_cancer", direction="positive", rob="2", design="case_control",
        outcome_text="leukaemia", fulltext="full", name=None, **extra):
    layer = "biomarker" if group in ("genotoxicity", "cholinesterase") else "main"
    row = {c: "" for c in RECORD_COLUMNS + EXTRA}
    row.update(study_id=study, layer=layer, design_group=design, level=level, active=active, cls=cls, outcome_group=group,
               direction=direction, rob_tier="checklist" if layer == "biomarker" else rob,
               record_id=f"{paper} | {name or active or cls or 'pesticides'} | {group}", paper=paper, primary_paper=paper,
               pesticide_as_named=name or active or cls or "pesticides", outcome_text=outcome_text, state="Kerala",
               period="2008-2010", n_participants="200", exposure_route="occupational", exposure_method="questionnaire",
               fulltext_status=fulltext, year="2010", key_group=f"{study} | {level} | {active or cls} | {group}",
               key_group_size="1", bm_comparison="yes", bm_lab_blinded="no", bm_n_adequate="yes", bm_smoking_age="unclear")
    row.update(extra)
    return row


def records_frame(rows):
    return pd.DataFrame(rows, columns=RECORD_COLUMNS + EXTRA)


RECORDS = records_frame([
    rec("S1", "k4", "molecule", "ddt", group="haem_cancer", outcome_text="leukaemia"),
    rec("S1", "k4", "molecule", "chlorpyrifos", group="dementia_cognitive", outcome_text="MMSE score; MoCA", direction="null", rob="3"),
    rec("S1", "k4", "molecule", "ddt", group="genotoxicity", outcome_text="micronucleus frequency"),
    rec("S2", "k5", "class", cls="organochlorine", group="parkinson", rob="not_assessable", fulltext="abstract_only",
        outcome_text="Parkinson's disease", direction="inverse"),
])
