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
                 "docs/prompts/adjudicate.md", "docs/prompts/population_group.md", "data/source_register.csv"):
        assert path in PLAN
        assert (ROOT / path).exists(), path


def test_the_plan_states_who_decides_what_changes_after_the_freeze():
    assert "docs/DEVIATIONS.md" in PLAN
    assert re.search(r"results seen", PLAN, re.I)


def test_deviations_log_starts_with_its_header_and_the_convention():
    assert DEVIATIONS.startswith("# Deviations")
    assert "| id | date | change | results seen (yes/no) | reason |" in DEVIATIONS
    assert "convention" in DEVIATIONS.lower()
    # empty at registration; since then one row per change, with running ids and no gaps (DEV-1, DEV-2, ...)
    rows = [line for line in DEVIATIONS.splitlines() if line.startswith("| DEV-")]
    assert [line.split("|")[1].strip() for line in rows] == [f"DEV-{n}" for n in range(1, len(rows) + 1)]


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


# ---- tests that pin a number or a cross-document fact (bundle C fix round) ----
from pem import names  # noqa: E402
from pem.evidence import ohat_tier  # noqa: E402


def test_the_placeholder_for_review_entries_is_gone_and_the_section_is_filled():
    assert "(none yet)" not in PLAN and "none yet" not in PLAN.lower()
    section = _section("Changed before registration, after independent review")
    assert section.count("\n- ") >= 12


def test_72_molecules_is_what_the_file_holds_and_none_is_graded_by_study_25():
    ids = pd.read_csv(ROOT / "data/molecule_ids.csv", dtype=str)
    graded = set(pd.read_csv(ROOT / "data/pinned/pesticide_hazard.csv", dtype=str)["pesticide_key"])
    assert len(ids) == 72 + 6 and "72 molecules" in " ".join(PLAN.split())  # 72 register molecules + 6 never registered
    assert not set(ids["active"]) & graded and "none is one of study 25's 226" in " ".join(PLAN.split())


def test_the_plans_ohat_rule_is_what_ohat_tier_does():
    low, high, dh = "probably_low", "probably_high", "definitely_high"
    keys = ("confounding", "exposure", "outcome")
    tier = lambda *r: ohat_tier(dict(zip(keys, r)), "full")  # noqa: E731
    assert tier(low, low, "definitely_low") == "1"                       # tier 1: all three low
    assert tier(low, low, dh) == "3" and tier(dh, low, low) == "3"      # tier 3: any one definitely high
    assert tier(high, high, low) == "3"                                  # or two or more high
    assert tier(high, low, low) == "2"                                   # everything else
    assert ohat_tier(dict(zip(keys, (dh, dh, dh))), "abstract_only") == "not_assessable"
    flat = " ".join(PLAN.split())
    assert "all three low" in flat and "any one definitely high or at least two high" in flat
    assert "tier 1" in flat and "most other applicable items" in flat and "handbook example 3" in flat


def test_every_one_of_the_35_has_a_food_pair_without_a_limit_and_85_of_91_pass_the_flag_filter():
    hazard_table = pd.read_csv(ROOT / "data/pinned/pesticide_hazard.csv", dtype=str, keep_default_na=False)
    census = pd.read_csv(ROOT / "data/pinned/census_pairs.csv")
    gap = linkage.gap_targets(hazard_table, census)
    assert (gap.loc[gap["tier"] == "3", "n_food_pairs_no_mrl"] >= 1).all() and (gap["tier"] == "3").sum() == 35
    tier2 = hazard_table[hazard_table["tier"] == "2"]
    flagged = (tier2[["iarc_group", "epa_descriptor", "clp_carc", "clp_stot_re_ns"]] != "").any(axis=1) | (
        tier2["ache_inhibitor"] == "yes")
    assert int(flagged.sum()) == 85 and len(tier2) == 91 and "would pass 85 of 91" in " ".join(PLAN.split())


def test_ddt_and_fenitrothion_are_the_only_agriculture_banned_actives_and_are_the_only_two_remapped():
    notes = pd.read_csv(ROOT / "data/restriction_notes.csv", dtype=str)
    assert set(notes.loc[notes["agriculture_banned"] == "True", "active"]) == {"ddt", "fenitrothion"}
    for active in notes["active"]:
        group = names.fig3_group("restricted_registered", "molecule", active=active)
        assert (group == "banned_or_withdrawn") == (active in ("ddt", "fenitrothion")), active


def test_the_model_names_in_the_plan_are_the_ones_in_the_prompts_and_the_screening_protocol():
    pattern = re.compile(r"claude-[a-z]+-\d+-\d+")
    in_docs = set()
    for path in [ROOT / "docs/SCREENING_PROTOCOL.md", *(ROOT / "docs/prompts").glob("*.md")]:
        in_docs |= set(pattern.findall(path.read_text(encoding="utf-8")))
    assert set(pattern.findall(PLAN)) == in_docs == {"claude-sonnet-5-5", "claude-haiku-5-5"}


def _empty_targets():
    return pd.DataFrame({"active": ["ddt"], "tier": ["3"], "cls": ["organochlorine"], "n_food_pairs_no_mrl": [1]})


def test_the_primary_measure_the_refutation_and_the_three_sensitivity_analyses_are_stated_and_match_the_code():
    flat = " ".join(PLAN.split())
    assert linkage.REFUTED_AT == 18 and linkage.HEADLINE_TIER == "3"
    for phrase in ("zero** included main-layer, individual-level, molecule-level Indian studies",
                   "18 or more of the 35 having at least one such study refutes it",
                   "(a) class-level studies counted as evidence", "(b) biomarker-layer studies counted",
                   "(c) ecological studies counted", "35 of the 226", "Most of the 35 have no such study"):
        assert phrase in flat, phrase
    assert {"n_no_study", "sensitivity_class", "sensitivity_biomarker", "sensitivity_ecological"} <= set(
        linkage.headline(pd.DataFrame(columns=linkage.RECORD_COLUMNS), _empty_targets()))


def test_the_author_check_frame_in_the_plan_is_the_one_in_the_code():
    flat = " ".join(PLAN.split())
    for name in check.AUTHOR_CHECK_FIELDS:
        assert name in flat, name
    for phrase in ("The unit is the association record", "The key is the value after verification", "fixed list of twelve fields",
                   "20 papers excluded at full text", "all of them if there are fewer than 20",
                   "up to 80 items", "all of them", "seed 27"):
        assert phrase in flat, phrase
    assert len(check.AUTHOR_CHECK_FIELDS) == 12 and check.OPTIONAL_FIELDS == ("effect_estimate", "ci_low", "ci_high")


def test_the_outcome_group_order_in_the_plan_is_the_order_the_code_tests():
    flat = " ".join(PLAN.split())
    assert evidence.outcome_group("childhood breast cancer") == "childhood_cancer"
    assert flat.index("`childhood_cancer` first") < flat.index("then `haem_cancer`") < flat.index("then `breast_cancer`")
    assert evidence.outcome_group("MMSE score in adults") == "dementia_cognitive" and "Adult cognitive test scores" in flat


def _backticked_codes(text):
    return set(re.findall(r"`([a-z]+(?:_[a-z]+)*)`", text))


def test_every_reason_code_the_prompts_and_protocol_allow_is_in_the_plan_and_the_documents_agree():
    docs = ROOT / "docs"
    extract = (docs / "prompts" / "extract.md").read_text(encoding="utf-8")
    ta = (docs / "prompts" / "ta_screen.md").read_text(encoding="utf-8")
    protocol = (docs / "SCREENING_PROTOCOL.md").read_text(encoding="utf-8")
    line = next(row for row in extract.splitlines() if row.startswith("| eligibility, reason |"))
    full_text_codes = {c.strip() for c in re.sub(r"\(.*?\)", "", line.split("one of:")[1].split("|")[0]).split(",")}
    exclude_block = ta.split("**Exclude**")[1].split("When in doubt")[0]
    ta_codes = set(re.findall(r"^- `([a-z_]+)` ", exclude_block, re.M))
    assert len(full_text_codes) == 11 and len(ta_codes) >= 8, (full_text_codes, ta_codes)
    # the title-and-abstract list is a subset of the full-text list, except the one code folded into another
    assert ta_codes <= full_text_codes, ta_codes - full_text_codes
    assert full_text_codes - ta_codes <= {"india_not_separable", "not_obtained_text"}, full_text_codes - ta_codes
    assert "`india_not_separable` into `not_india`" in " ".join(PLAN.split())
    exclude_items = protocol.split("7. **Exclude**")[1].split("Poisoning and suicide are never search terms")[0]
    protocol_codes = _backticked_codes(exclude_items) - {"include"}
    protocol_codes = {c for c in protocol_codes if "." not in c and c not in {"provisional_reason", "matched_phrase", "keep"}}
    assert full_text_codes <= protocol_codes | {"india_not_separable"}, full_text_codes - protocol_codes
    for code in sorted(full_text_codes | ta_codes | protocol_codes | set(evidence.ROUTING_CODES)):
        assert f"`{code}`" in PLAN, code
    assert "`retracted`" in PLAN
    assert set(evidence.ROUTING_CODES) == {"outcome_unclassified", "india_separability_unclear",
                                           "comparison_not_stated", "poisoning_to_adjudicate"}
    for code in full_text_codes - {"duplicate_text", "not_obtained_text"}:      # the rules in code produce the others
        assert code in inspect.getsource(evidence), code


def test_zenodo_metadata_cites_study_30_as_a_source_and_study_31_as_the_pipeline():
    meta = json.loads((ROOT / "zenodo_meta_v0.1.0.json").read_text(encoding="utf-8"))
    related = {r["identifier"]: r["relation"] for r in meta["related_identifiers"]}
    assert related["10.5281/zenodo.25126447"] == "isDerivedFrom" and related["10.5281/zenodo.25299761"] == "references"
    assert "10.5281/zenodo.25126447" in PLAN and "10.5281/zenodo.25299761" in PLAN


def test_the_feasibility_disclosure_states_what_was_read_and_the_registered_count():
    flat = " ".join(PLAN.split())
    for phrase in ("`rettype=count`", "No titles were retrieved for any of those counts", "Titles were read for roughly 10 to 20", "PMID 39717852", "10.1016/j.toxrep.2024.101840", "does not search PubMed or Europe PMC", "one abstract",
                   "is **not** the registered `main_pubmed` string", "**1,178**", "PMID 41658654", "10.7759/cureus.101061",
                   "The hypothesis was formed from those counts", "candidate_interventions_ranked.csv"):
        assert phrase in flat, phrase
    assert "ROADMAP" not in PLAN and "no record\n  was read beyond" not in PLAN and "no record was read beyond" not in flat


def test_the_plan_does_not_overstate_novelty():
    flat = " ".join(PLAN.split())
    assert not re.search(r"no (?:indian )?systematic review (?:of indian studies )?exists|no systematic review exists", flat, re.I)
    assert "restricted to studies of people living in India" in flat and "links the evidence to India's pesticide register" in flat


def test_the_feasibility_pesticide_block_is_printed_and_the_counts_are_said_not_to_be_reproducible():
    flat = " ".join(PLAN.split())
    block = ('(pesticid*[tiab] OR insecticid*[tiab] OR herbicid*[tiab] OR organophosph*[tiab] OR organochlor*[tiab] OR '
             'pyrethroid*[tiab] OR "Pesticides"[Mesh])')
    assert block in flat
    for phrase in ("later widened with `fungicid*[tiab]` and then `carbamate*[tiab]`", "did not come from an identical string",
                   "The India block and the cancer-or-neurological outcome block were not retained",
                   "are **not reproducible**", "nothing in the analysis depends on them",
                   "The reproducible figures are counts of the registered string", "**1,206**", "**1,810**", "**1,178**"):
        assert phrase in flat, phrase
    assert "not reconstruct" not in flat.lower()


def test_the_author_check_frame_maps_fields_to_columns_and_states_the_placeholder_and_the_floor():
    flat = " ".join(PLAN.split())
    for column in check.AUTHOR_FIELD_COLUMNS.values():
        assert f"`{column}`" in flat or column in ("comparison", "outcome_group", "effect_measure", "ci_low", "ci_high",
                                                   "direction", "rob_tier"), column
    for phrase in ("design (`design_group`, the design group and not the free-text design", "the key writes the placeholder `n/a`",
                   "`molecule` for a class-only or unspecified record", "`class` for an unspecified record",
                   "at least 20 records in the sample have that field applicable", "The overall rate still applies regardless"):
        assert phrase in flat, phrase
    assert check.MIN_APPLICABLE == 20 and check.NOT_APPLICABLE == "n/a"


def test_the_title_abstract_poisoning_route_is_stated_in_its_three_cases_and_matches_the_code():
    from pem.review import ta_route
    flat = " ".join(PLAN.split())
    for phrase in ("`pem.review.ta_route`", "both passes saying poisoning, or one saying poisoning and the other a different "
                   "exclusion reason", "never dropped silently", "proceeds to full text as an ordinary include",
                   "the full-text poisoning rule above applies there independently"):
        assert phrase in flat, phrase
    assert ta_route("exclude", "exclude", "acute_poisoning", "review") == "adjudicate"


def test_retracted_is_not_listed_as_a_reader_code_and_the_update_search_and_relevant_reviews_are_defined():
    flat = " ".join(PLAN.split())
    assert "`retracted` is not a reader's code" in flat and "`not_obtained_text` and `retracted`" not in flat
    assert "**No update search is planned.**" in flat and "one run before publication" not in flat
    assert '"The relevant reviews" are the three reviews named under' in flat
    assert "The Cureus review and the novelty claim" in flat and "PMID 41658654" in flat


def test_round_three_rules_are_in_the_plan_and_the_prompts_and_agree_with_the_code():
    flat = " ".join(PLAN.split())
    for phrase in ("What is counted is **main-layer association records**",
                   "names a molecule only in a biomarker record does **not** count for that molecule in the primary measure",
                   "**All reports of a linked study keep their association records.**",
                   "taken from the primary report",
                   "A molecule named only in a non-primary report still counts",
                   "**Title-and-abstract exclusions are not audited by the author check.**",
                   "both go to adjudication", "`unverifiable`", "converted to a verifier value frame",
                   "**The code writes `level`, not the reader.**", "returns more records", "both reasons and the abstract"):
        assert phrase in flat, phrase
    assert "which is broader" not in flat and "the reasons and the matched phrase" not in flat
    docs = ROOT / "docs"
    verify = " ".join((docs / "prompts" / "verify.md").read_text(encoding="utf-8").split())
    assert "round only" not in verify
    adjudicate = (docs / "prompts" / "adjudicate.md").read_text(encoding="utf-8")
    assert "**Records routed at title and abstract.**" in adjudicate and "`id,decision,reason`" in adjudicate
    protocol = " ".join((docs / "SCREENING_PROTOCOL.md").read_text(encoding="utf-8").split())
    assert "at least 20 sampled records" in protocol and "overall rate" in protocol and "the three reviews" in protocol
    for name in ("prompts/extract.md", "EXTRACTION_FORM.md"):
        assert "pem.names.resolve" in (docs / name).read_text(encoding="utf-8")


def test_the_plan_names_the_closed_list_of_molecules_india_never_registered():
    flat = " ".join(PLAN.split())
    for name in ("hexachlorobenzene", "methoxychlor", "mirex", "chlordecone", "rotenone", "diquat"):
        assert name in flat, name
    assert "`not_in_register`" in flat and "The list is closed" in flat


# D-11 (final review, out-of-surface finding): a concept DOI resolves to the latest version and so pins nothing.
def test_every_pinned_study_is_cited_by_its_version_doi_never_by_the_concept_doi():
    flat = " ".join(PLAN.split())
    meta = json.loads((ROOT / "zenodo_meta_v0.1.0.json").read_text(encoding="utf-8"))
    related = {r["identifier"] for r in meta["related_identifiers"]}
    for version_doi in ("10.5281/zenodo.25091533", "10.5281/zenodo.25086158", "10.5281/zenodo.25126447"):
        assert version_doi in flat and version_doi in related, version_doi
    # study 30's concept DOI may be named, but only as the concept, and never as the DOI a pin is given by
    assert "doi 10.5281/zenodo.25123228" not in flat
    assert "10.5281/zenodo.25123228" not in related
    assert re.search(r"v1\.0\.0, doi 10\.5281/zenodo\.25126447 \(concept 10\.5281/zenodo\.25123228\)", flat)


def test_plan_discloses_the_class_na_rule_the_915_quirk_and_the_single_population_for_fig3():
    flat = " ".join(PLAN.split())
    for phrase in ("24 of the 35 tier 3", "83 of all 126", "prints **n/a**, never 0", "11 of the 35 whose class is a chemical class",
                   "1,689 registered food pairs", "would give 908", "Ecological studies are in neither half of the figure"):
        assert phrase in flat, phrase


def test_plan_gives_the_three_counts_each_labelled_and_pins_them_and_says_a_trade_name_maps_to_its_active_at_molecule_level():
    flat = " ".join(PLAN.split())
    assert "**First form** (generic pesticide words, with the cancer and neurological terms as first written): **1,178**" in flat
    assert "**Second form**" in flat and "**1,206** records" in flat
    assert "**Registered form**, the one printed in the appendix" in flat and "**1,810** records" in flat
    assert flat.count("17 December 2026, on the same day") == 1
    assert "has not been counted" not in flat
    assert "A trade name maps to its active ingredient at molecule level" in flat
    for example in ("Roundup to glyphosate", "Gramoxone to paraquat", "Thiodan to endosulfan"):
        assert example in flat, example


# E-5 (final review M-1): provenance of the two CIB&RC lists. They are study 24's files (v1.0.2, `data/`): the pinned bytes
# match that tag, its source register dates them 31.03.2026 and 31.10.2026, and study 30 holds copies that are identical
# once line endings are normalised (its `data/study24/`). The plan, MANIFEST.csv and the README must say the same.
def test_the_register_lists_are_said_to_come_from_study_24_everywhere():
    import csv
    flat = " ".join(PLAN.split())
    assert "as archived for study 30" not in flat
    assert ("CIB&RC registered list (31 March 2026) and list of banned, refused, withdrawn and restricted pesticides "
            "(31 October 2026), both from the study 24 archive (`data/registered_pesticides.csv`, "
            "`data/banned_pesticides.csv`") in flat
    rows = {r["file"]: r for r in csv.DictReader(open(ROOT / "data/pinned/MANIFEST.csv", encoding="utf-8"))}
    for name in ("registered_pesticides.csv", "banned_pesticides.csv"):
        assert rows[name]["origin_repo"] == "india-pesticide-label-mrl-census" and rows[name]["tag"] == "v1.0.2"
    assert "study 30 holds byte-identical copies" in flat


def test_plan_states_the_lower_bound_the_non_english_rule_the_trade_names_and_the_census_status_rule():
    flat = " ".join(PLAN.split())
    # E-2: abstract-only extraction can only lower the count of molecules named
    assert "Abstract-only extraction can only lower the count of molecules named" in flat
    assert "lower bounds" in flat and "reported beside the headline" in flat
    # E-6: non-English
    assert "has no `eng` token" in flat and "language unknown" in flat
    # E-3: the census status rule, beside the 915 note
    assert "never labelled `not_on_register`" in flat and "carbon tetrachloride" in flat
    assert "systematic evidence map" not in json.loads((ROOT / "zenodo_meta_v0.1.0.json").read_text(encoding="utf-8"))["description"]


def test_the_plan_states_the_size_of_the_molecule_arm_it_registers():
    import yaml
    spec = yaml.safe_load((ROOT / "data/search/evidence_map.yaml").read_text(encoding="utf-8"))
    assert len(spec["molecules"]) == 272 and "(272 names" in " ".join(PLAN.split()) and "272 names added" in " ".join(PLAN.split())


def test_plan_says_how_the_counts_were_obtained_what_the_europepmc_counts_are_and_gates_phase_2_on_the_preflight():
    flat = " ".join(PLAN.split())
    assert "The PubMed count of 1,810 was obtained live on 17 December 2026" in flat
    assert "The Europe PMC transport was also verified live that day" in flat
    assert "the main string **1,796** records and the biomarker string **1,142**" in flat
    assert "first returned **74** records, against PubMed's 1,810, and returns 1,796" in flat
    assert "wrapped in its own parentheses" in flat and "a test enforces it" in flat
    for number in ("4,561,780", "3,017,038", "3,089,629"):
        assert number in flat, number
    assert flat.count("4,561,780") == 2 and "returns exactly the same 4,561,780" in flat
    assert "In isolation the unparenthesised form widens the count" in flat and "narrows only when" in flat
    assert "(`TITLE_ABS:cancer*` returns 2,984,072" not in flat   # the old example showed the fix working, not the fault
    assert "No record of either Europe PMC search has been retrieved" in flat
    assert "`pem.fetch.europepmc_post_smoke_test`" in flat and "Phase 2 does not start until both pass" in flat


def test_plan_says_trade_names_carry_a_source_and_are_matched_whole():
    flat = " ".join(PLAN.split())
    assert "records, in its `source` column, the authority that identifies the active" in flat
    assert "Ripcord is cypermethrin, Ripcord Plus is alpha-cypermethrin and has its own row" in flat
    assert "Roundup is read as glyphosate, a judgement call" in flat


def test_plan_gates_phase_2_on_the_registered_europepmc_count_as_well_as_the_smoke_test():
    flat = " ".join(PLAN.split())
    assert "also POSTs the real `main_europepmc` string count-only (`pageSize=1`) and requires an integer `hitCount`" in flat
    assert "records it as the Europe PMC count before any search runs" in flat
    assert "`pem.fetch.europepmc_preflight`" in flat


def test_plan_discloses_the_expected_noise_from_the_molecule_arm():
    flat = " ".join(PLAN.split())
    assert "The molecule arm is expected to bring in non-human and non-pesticide records" in flat
    for term in ("rotenone", "carbon tetrachloride", "`epn`", "ependymoma", "`HCB`", "hot cross bun sign", "copper sulfate"):
        assert term in flat, term
    assert "Every term is kept" in flat and "can only add records" in flat
    assert "PRISMA" in flat.split("The molecule arm is expected")[1][:1200]


def test_plan_says_study_30_copies_are_byte_identical():
    flat = " ".join(PLAN.split())
    assert "study 30 holds byte-identical copies in its `data/study24/`" in flat
    assert "once line endings are normalised" not in flat
