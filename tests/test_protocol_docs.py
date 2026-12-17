"""The written rules and the code must say the same thing: docs are checked against evidence.py, not trusted."""
import re
from pathlib import Path

import pytest

from pem.evidence import DESIGNS, EXTRACT_COLUMNS, OUTCOME_GROUPS
from pem.linkage import RECORD_COLUMNS

DOCS = Path(__file__).resolve().parents[1] / "docs"
PROMPTS = DOCS / "prompts"
REASONS = ["not_india", "diaspora", "india_not_separable", "animal_or_in_vitro", "review", "acute_poisoning",
           "poisoning_sequelae", "out_of_scope_outcome", "no_comparison", "include", "outcome_unclassified",
           "india_separability_unclear",
           "comparison_not_stated", "poisoning_to_adjudicate", "duplicate_text", "not_obtained_text", "retracted"]


def _text(path):
    return path.read_text(encoding="utf-8")


def test_extraction_form_has_the_fields_the_plan_requires():
    required = {"layer", "design_group", "exposure_route", "exposure_method", "effect_measure", "estimate", "ci_low",
                "ci_high", "direction", "fulltext_status", "linked_reports", "rob_confounding", "rob_exposure",
                "rob_outcome"}
    assert required <= set(EXTRACT_COLUMNS)
    assert len(EXTRACT_COLUMNS) == len(set(EXTRACT_COLUMNS))


def test_every_linkage_record_column_is_obtainable_from_the_extraction_columns():
    # study_id and rob_tier are computed (link_reports, ohat_tier); every other record column is extracted
    assert set(RECORD_COLUMNS) - {"study_id", "rob_tier", "level", "active", "cls"} <= set(EXTRACT_COLUMNS)
    assert {"active", "cls", "level"} <= set(EXTRACT_COLUMNS)


def test_extraction_form_lists_every_column_and_every_group_and_design():
    form = _text(DOCS / "EXTRACTION_FORM.md")
    for name in EXTRACT_COLUMNS + list(OUTCOME_GROUPS) + list(DESIGNS):
        assert f"`{name}`" in form, name


def test_extract_prompt_header_is_exactly_the_extraction_columns():
    header = [ln for ln in _text(PROMPTS / "extract.md").splitlines() if ln.startswith("paper,row_type,")]
    assert header == [",".join(EXTRACT_COLUMNS)]


def test_extraction_form_cites_the_ohat_rule_with_its_page():
    form = _text(DOCS / "EXTRACTION_FORM.md")
    assert "OHAT" in form and re.search(r"Table 6", form) and re.search(r"p\. ?39", form)
    assert "not_assessable" in form


def test_screening_protocol_states_the_decisions_that_bind_the_study():
    text = _text(DOCS / "SCREENING_PROTOCOL.md").lower()
    for phrase in ("no language restriction", "poisoning", "survivors", "hand search", "claude-sonnet-5-5",
                   "claude-haiku-5-5", "abstract only", "backward"):
        assert phrase in text, phrase
    for code in REASONS:
        assert f"`{code}`" in _text(DOCS / "SCREENING_PROTOCOL.md"), code
    assert "not_english" not in text


@pytest.mark.parametrize("name,models", [("ta_screen.md", ["claude-sonnet-5-5", "claude-haiku-5-5"]),
                                         ("extract.md", ["claude-sonnet-5-5", "claude-haiku-5-5"]),
                                         ("adjudicate.md", ["claude-sonnet-5-5"]),
                                         ("population_group.md", ["claude-sonnet-5-5"]),
                                         ("verify.md", ["claude-sonnet-5-5"])])
def test_prompts_pin_their_models(name, models):
    text = _text(PROMPTS / name)
    for model in models:
        assert model in text, (name, model)
    assert "gpt" not in text.lower() and "opus" not in text.lower()


@pytest.mark.parametrize("name", ["ta_screen.md", "extract.md", "adjudicate.md", "verify.md", "population_group.md"])
def test_prompts_never_claim_causation_and_never_exclude_on_language(name):
    text = _text(PROMPTS / name)
    assert not re.search(r"\bcaus(e|es|ed|ing|al)\b", text, re.I), name
    assert "not_english" not in text and "english[la]" not in text.lower(), name


def test_screening_prompt_keeps_the_documented_boundary():
    text = _text(PROMPTS / "ta_screen.md")
    for term in ("survivors", "spraying season", "any language"):
        assert term in text, term
    for code in ("not_india", "diaspora", "acute_poisoning", "poisoning_sequelae", "out_of_scope_outcome", "review",
                 "animal_or_in_vitro", "no_comparison"):
        assert code in text, code


def test_the_prompts_that_freeze_with_the_plan_carry_the_rules_the_plan_relies_on():
    extract, adjudicate = _text(PROMPTS / "extract.md"), _text(PROMPTS / "adjudicate.md")
    flat = " ".join(extract.split())
    assert "analysed exposure with a reported result" in flat and "sum" in flat       # what it is to "name" a molecule
    flat = " ".join(adjudicate.split())
    assert "`level` `class`" in flat and "`level` `unspecified`" in flat and "unresolved" in flat
    assert "population" in _text(PROMPTS / "population_group.md") and "group" in _text(PROMPTS / "population_group.md")


def test_retracted_is_not_a_code_a_reader_writes():
    extract = " ".join(_text(PROMPTS / "extract.md").split())
    assert "retracted" not in extract and "retracted" in _text(DOCS / "SCREENING_PROTOCOL.md")


# D-6 (final review I-6): the protocol must name the source the code uses; Unpaywall appears nowhere in the code.
def test_full_text_sources_named_in_the_protocol_and_the_plan_are_the_ones_the_code_calls():
    from pem import fulltext
    for name in ("SCREENING_PROTOCOL.md", "ANALYSIS_PLAN.md"):
        flat = " ".join((Path(__file__).resolve().parents[1] / "docs" / name).read_text(encoding="utf-8").split())
        assert "Unpaywall" not in flat, name
        assert "Europe PMC, PubMed Central and OpenAlex" in flat, name
    assert "openalex" in fulltext.OPENALEX and not hasattr(fulltext, "UNPAYWALL")


# D-13 (deferred 25): "positive" and "null" could both be satisfied by "no significant association" with an interval that
# excludes no difference. The ruling: the interval decides when it conflicts with the authors' wording; with no interval
# the authors' stated significance decides; the rule that fired is recorded on every association row.
def test_direction_tie_break_is_in_the_prompt_the_form_and_the_plan_and_the_rule_is_a_column():
    from pem.evidence import ASSOCIATION_COLUMNS, DIRECTION_RULES
    assert DIRECTION_RULES == ("interval", "authors", "not_applicable")
    assert ASSOCIATION_COLUMNS.index("direction_rule") == ASSOCIATION_COLUMNS.index("direction") + 1
    for path in (PROMPTS / "extract.md", DOCS / "EXTRACTION_FORM.md", DOCS / "ANALYSIS_PLAN.md"):
        flat = " ".join(_text(path).split())
        assert "confidence interval decides" in flat, path.name
        assert "stated significance decides" in flat, path.name
        for rule in DIRECTION_RULES:
            assert f"`{rule}`" in flat, (path.name, rule)
    assert "no significant association" in " ".join(_text(PROMPTS / "extract.md").split())
    assert "direction_rule" in _text(PROMPTS / "verify.md")


def test_direction_rule_problems_are_found_on_a_row():
    from pem.evidence import direction_rule_problem
    row = lambda **kw: {"direction": "positive", "direction_rule": "interval", "ci_low": "1.2", "ci_high": "2.4", **kw}  # noqa: E731
    assert direction_rule_problem(row()) is None
    assert direction_rule_problem(row(direction_rule="authors", ci_low="", ci_high="")) is None
    assert direction_rule_problem(row(direction="not_reported", direction_rule="not_applicable", ci_low="", ci_high="")) is None
    assert direction_rule_problem(row(direction="mixed", direction_rule="not_applicable")) is None
    assert "interval" in direction_rule_problem(row(ci_low="", ci_high=""))                 # rule says interval, none given
    assert "authors" in direction_rule_problem(row(direction_rule="authors"))               # an interval exists, so it decides
    assert "not_applicable" in direction_rule_problem(row(direction_rule="not_applicable"))
    assert "not_applicable" in direction_rule_problem(row(direction="not_reported", direction_rule="authors", ci_low="", ci_high=""))
    assert "direction_rule" in direction_rule_problem(row(direction_rule=""))
    assert "direction_rule" in direction_rule_problem(row(direction_rule="p-value"))
    assert direction_rule_problem(row(ci_high="")) is not None                              # half an interval is not one
