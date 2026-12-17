"""The registered analysis plan must carry what the spec requires and must agree with the code it describes.

The plan is deposited with a DOI before any search is run, and a referee will hold the paper against it: a figure or a
rule that the plan states differently from the code is a defect found after the freeze, so it is found here.
"""
import inspect
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from pem import check, evidence, hazard, linkage, queries
from pem.evidence import OUTCOME_GROUPS

ROOT = Path(__file__).resolve().parents[1]
PLAN = (ROOT / "docs" / "ANALYSIS_PLAN.md").read_text(encoding="utf-8")
DEVIATIONS = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")


def _section(title: str) -> str:
    match = re.search(rf"^##+ {re.escape(title)}\s*$(.*?)(?=^## |\Z)", PLAN, re.S | re.M)
    assert match, f"no section headed {title!r}"
    return match.group(1)


@pytest.mark.parametrize("item", [
    "Fig. 1", "Table 1", "Fig. 2", "Table 2", "Table 3", "Fig. 3", "Table 4", "Supplement"])
def test_every_output_of_the_spec_is_named(item):
    assert item in PLAN


@pytest.mark.parametrize("name", list(OUTCOME_GROUPS) + ["genotoxicity", "cholinesterase"])
def test_every_outcome_group_is_named(name):
    assert f"`{name}`" in PLAN


def test_poisoning_sequelae_are_excluded_and_say_so():
    assert "poisoning_sequelae" in PLAN and "acute_poisoning" in PLAN
    assert re.search(r"survivors", PLAN, re.I)


def test_no_language_restriction_and_the_standing_hand_search():
    assert re.search(r"no language restriction", PLAN, re.I)
    for journal in ("Indian Journal of Occupational and Environmental Medicine", "Indian Journal of Medical Research",
                    "Indian Journal of Community Medicine", "Asian Pacific Journal of Cancer Prevention",
                    "Neurology India"):
        assert journal in " ".join(PLAN.split())  # the plan wraps lines
    assert re.search(r"standard, not conditional|run as standard", PLAN)


def test_units_and_the_three_linkage_levels():
    assert re.search(r"\*\*study\*\*|A study is", PLAN) and re.search(r"association record", PLAN)
    for level in ("molecule", "class", "unspecified"):
        assert f"`{level}`" in PLAN
    assert "studies_to_register" in PLAN and "register_to_studies" in PLAN


def test_the_gap_list_figures_are_stated_and_are_what_the_pinned_data_give():
    assert "35 tier 3" in PLAN and "91 tier 2" in PLAN and "915" in PLAN and "226" in PLAN
    hazard_table = pd.read_csv(ROOT / "data/pinned/pesticide_hazard.csv", dtype=str)
    census = pd.read_csv(ROOT / "data/pinned/census_pairs.csv")
    gap = linkage.gap_targets(hazard_table, census)
    assert gap["tier"].value_counts().to_dict() == {"3": 35, "2": 91}
    assert int((census["category"] == "registered_no_mrl").sum()) == 915
    assert len(hazard_table) == 226
    assert hazard_table["tier"].value_counts().to_dict() == {"3": 35, "2": 91, "1": 75, "data_poor": 25}


def test_hazard_labels_and_the_unmatched_distinction():
    assert "not tiered by study 25" in PLAN and hazard.UNGRADED == "not tiered by study 25"
    assert "not_assessable" in PLAN
    assert f'"{hazard.NOT_MATCHED}"' in PLAN or f"`{hazard.NOT_MATCHED}`" in PLAN
    assert "no tier is ever assigned" in PLAN.lower() or "no tier is assigned" in PLAN.lower()


def test_pinned_models_and_the_author_check():
    assert "claude-sonnet-5-5" in PLAN and "claude-haiku-5-5" in PLAN
    assert re.search(r"60 records", PLAN) and "5%" in PLAN and "seed 27" in PLAN
    assert "strictly" in PLAN
    sig = inspect.signature(check.draw_sample)
    assert sig.parameters["n"].default == 60 and sig.parameters["seed"].default == 27
    assert inspect.signature(check.needs_redo).parameters["threshold"].default == 0.05


def test_what_had_been_seen_before_registration():
    seen = _section("What had been seen before registration")
    for fact in ("229", "158", "38 reviews", "organochlorines 42", "organophosphates 32", "pyrethroids 4",
                 "30411285", "Cureus", "226 pesticides", "35", "91", "75", "25 data-poor", "Parkinson"):
        assert fact in seen, fact
    assert re.search(r"not a data source|not used as (?:a )?data|never a data source", seen, re.I)


def test_deviations_and_adaptations_are_disclosed_in_their_own_section():
    section = _section("Deviations and adaptations")
    for needed in ("OHAT", "Table 6", "p. 39", "outcome_unclassified", "india_separability_unclear",
                   'reason == "include"', "adult_function", "ecological", "fenitrothion", "DDT", "agriculture_banned",
                   "biomarker", "not matched"):
        assert needed.lower() in section.lower(), needed
    assert re.search(r"example 3", section, re.I)


def test_the_anti_goals_are_in_the_plans_own_words():
    assert re.search(r"absence of Indian evidence[^.]*gap in knowledge[^.]*never evidence of safety", PLAN, re.I | re.S)
    assert re.search(r"hazard classification beside the study count", PLAN, re.I)
    assert re.search(r"banned.*current risk|current risk.*banned", PLAN, re.I | re.S)


def test_no_causal_wording_for_the_findings():
    body = re.sub(r"\*\*Wording[^\n]*\n(?:[^\n]+\n)*", "", PLAN)  # the wording rule itself names the forbidden word
    body = re.sub(r"no causal claim", "", body, flags=re.I)
    assert not re.search(r"\bcauses?\b|\bcausal(ly)?\b", body), \
        "the plan must not use causal wording except to disclaim it"


def test_every_reason_code_and_search_block_in_the_plan_exists_in_code():
    for code in re.findall(r"`((?:not_india|diaspora|india_not_separable|animal_or_in_vitro|review|acute_poisoning|"
                           r"poisoning_sequelae|out_of_scope_outcome|no_comparison|outcome_unclassified|"
                           r"india_separability_unclear))`", PLAN):
        assert code in inspect.getsource(evidence)
    built = queries.build_queries(ROOT / "data/search/evidence_map.yaml")
    for key in queries.QUERY_KEYS:
        assert key in PLAN and built[key]  # each search string is registered by key, and the YAML builds


def test_the_registered_query_files_and_prompts_are_cited():
    for path in ("data/search/evidence_map.yaml", "docs/SCREENING_PROTOCOL.md", "docs/EXTRACTION_FORM.md",
                 "docs/prompts/ta_screen.md", "docs/prompts/extract.md", "docs/prompts/verify.md",
                 "docs/prompts/adjudicate.md", "data/source_register.csv"):
        assert path in PLAN
        assert (ROOT / path).exists(), path


def test_the_plan_states_who_decides_what_changes_after_the_freeze():
    assert "docs/DEVIATIONS.md" in PLAN
    assert re.search(r"results seen", PLAN, re.I)


def test_deviations_log_starts_with_its_header_and_the_convention():
    assert DEVIATIONS.startswith("# Deviations")
    assert "| id | date | change | results seen (yes/no) | reason |" in DEVIATIONS
    assert "convention" in DEVIATIONS.lower()
    rows = [line for line in DEVIATIONS.splitlines() if line.startswith("| DEV-")]
    assert rows == []


def test_zenodo_metadata_follows_study_31s_pattern():
    meta = json.loads((ROOT / "zenodo_meta_v0.1.0.json").read_text(encoding="utf-8"))
    assert meta["version"] == "0.1.0" and meta["upload_type"] == "software" and meta["license"] == "mit"
    assert meta["access_right"] == "open"
    assert meta["creators"][0]["orcid"] == "0000-0002-4771-8285"
    assert "CC BY 4.0" in meta["description"] and "before" in meta["description"]
    related = {r["identifier"]: r["relation"] for r in meta["related_identifiers"]}
    assert related["https://github.com/hssling/india-pesticide-health-evidence-map/tree/v0.1.0"] == "isSupplementTo"
    assert related["10.5281/zenodo.25091533"] == "isDerivedFrom"
    assert related["10.5281/zenodo.25086158"] == "isDerivedFrom"
    assert "publication_date" in meta


def test_the_registered_search_strings_are_printed_in_full_and_match_the_yaml():
    built = queries.build_queries(ROOT / "data/search/evidence_map.yaml")
    for key in queries.QUERY_KEYS:
        assert built[key] in PLAN, f"{key} in the plan differs from the YAML"


def test_the_plan_does_not_name_the_internal_process_or_say_pending():
    assert not re.search(r"\bbuilder\b|\bdesigner\b|bundle [A-D]\b|\bTODO\b|\bTBD\b", PLAN, re.I)


def test_the_hand_search_issns_are_in_the_yaml_the_plan_cites():
    built = queries.build_queries(ROOT / "data/search/evidence_map.yaml")
    assert len(built["handsearch_targets"]) == 5
    assert all("bundle" not in t["issn_source"].lower() and "reviewer" not in t["issn_source"].lower()
               for t in built["handsearch_targets"])
