import pandas as pd

import pytest

from pem.review import reconcile, ta_keep, ta_route


def test_reconcile_separates_agreement_from_disagreement_and_keeps_one_sided_rows():
    one = pd.DataFrame({"key": ["a", "b", "c"], "include": ["yes", "no", "yes"]})
    two = pd.DataFrame({"key": ["a", "b"], "include": ["YES ", "yes"]})
    agreed, differ = reconcile(one, two, ["key"], ["include"])
    assert agreed["key"].tolist() == ["a"] and agreed["include"].tolist() == ["yes"]
    assert sorted(differ["key"]) == ["b", "c"]
    assert differ.set_index("key").loc["c", "include_2"] == ""


def test_keep_if_either_pass_keeps():
    assert ta_keep("Include ", "exclude", "", "review") and not ta_keep("exclude", "exclude", "review", "review")
    with pytest.raises(TypeError):                     # the reasons are required: no call can drop a poisoning record silently
        ta_keep("exclude", "exclude")
    with pytest.raises(TypeError):
        ta_route("exclude", "exclude")


# D-12 (deferred 6): the study 31 audit sample (seed 20261215, a tenth with a minimum of 50) contradicted the frozen
# author-check rule (seed 27, 60 + 20, `pem.check.draw_sample`); there must be one sampling rule in the repository.
def test_the_study_31_audit_sample_is_gone_so_there_is_one_sampling_rule():
    import pem.review
    assert not hasattr(pem.review, "audit_sample") and not hasattr(pem.review, "SEED")
    from pem.check import draw_sample
    assert callable(draw_sample)


@pytest.mark.parametrize("p1,p2,r1,r2,route", [
    ("include", "exclude", "", "acute_poisoning", "full_text"),                      # either pass keeps it: full text
    ("exclude", "exclude", "acute_poisoning", "acute_poisoning", "adjudicate"),     # both say poisoning
    ("exclude", "exclude", "acute_poisoning", "review", "adjudicate"),              # one says poisoning, one another reason
    ("exclude", "exclude", "no_comparison", "poisoning_sequelae", "adjudicate"),
    ("Exclude ", "exclude", "Acute poisoning (self-harm)", "", "adjudicate"),        # reasons are read as words
    ("exclude", "exclude", "review", "review", "exclude"),                          # no poisoning reason: excluded
    ("exclude", "exclude", "", "", "exclude"),
])
def test_a_title_abstract_record_both_passes_exclude_goes_to_the_adjudicator_if_either_gave_a_poisoning_reason(
        p1, p2, r1, r2, route):
    assert ta_route(p1, p2, r1, r2) == route
    assert ta_keep(p1, p2, r1, r2) == (route != "exclude")     # an adjudication is never a silent drop


def test_pass_csvs_carry_the_reasons_through_to_the_route(tmp_path):
    import csv
    from pem.screen import collect_with_reasons, routes
    one, two = tmp_path / "p1", tmp_path / "p2"
    one.mkdir(), two.mkdir()
    rows1 = [["E1", "include", ""], ["E2", "exclude", "acute_poisoning"], ["E3", "exclude", "review"],
             ["E4", "exclude", "no_comparison"], ["E5", "exclude", "review"]]
    rows2 = [["E1", "exclude", "review"], ["E2", "exclude", "acute_poisoning"], ["E3", "exclude", "review"],
             ["E4", "exclude", "poisoning_sequelae"], ["E5", "include", ""]]
    for folder, rows in ((one, rows1), (two, rows2)):
        with open(folder / "b1.csv", "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["id", "decision", "reason"])
            w.writerows(rows)
    ids = ["E1", "E2", "E3", "E4", "E5"]
    assert collect_with_reasons(one, ids)["E2"] == ("exclude", "acute_poisoning")
    assert routes(one, two, ids) == {"E1": "full_text", "E2": "adjudicate", "E3": "exclude", "E4": "adjudicate",
                                     "E5": "full_text"}
    with pytest.raises(ValueError, match="missing"):
        routes(one, two, ids + ["E6"])


def test_the_adjudicator_keeping_a_poisoning_record_is_an_ordinary_include_that_the_full_text_rule_can_still_stop():
    from pem.evidence import screen
    study = dict(india=True, design="cross_sectional", comparison=True, outcome="nerve conduction", review=False,
                 human=True, exposure="chronic pesticide poisoning among sprayers")
    assert ta_route("exclude", "exclude", "acute_poisoning", "acute_poisoning") == "adjudicate"
    out = screen(study)                      # at full text the rule applies independently and routes it again
    assert out["adjudicate"] is True and out["reason"] == "poisoning_to_adjudicate"


# Task 4: the pre-specified title-and-abstract agreement (percent agreement and Cohen's kappa; plan, "Agreement").
def test_kappa_is_one_on_perfect_agreement_and_minus_one_on_perfect_disagreement():
    from pem.agreement import agreement
    assert agreement({"a": "include", "b": "exclude"}, {"a": "include", "b": "exclude"})["kappa"] == 1.0
    assert agreement({"a": "include", "b": "exclude"}, {"a": "exclude", "b": "include"})["kappa"] == -1.0


def test_agreement_refuses_two_passes_over_different_records():
    from pem.agreement import agreement
    with pytest.raises(ValueError):
        agreement({"a": "include"}, {"b": "include"})
    with pytest.raises(ValueError):                    # a pass that has an extra record is not the same set either
        agreement({"a": "include", "b": "exclude"}, {"a": "include"})


def test_agreement_matches_a_hand_computed_kappa_and_ignores_case_and_spaces():
    from pem.agreement import agreement
    one = {str(i): "include" if i <= 6 else "exclude" for i in range(1, 11)}          # 6 include, 4 exclude
    two = {str(i): "include" if i in (1, 2, 3, 4, 5, 7) else "exclude" for i in range(1, 11)}   # 6 include, 4 exclude
    result = agreement(one, {k: v.upper() + " " for k, v in two.items()})
    # observed 8/10; expected by chance 0.6*0.6 + 0.4*0.4 = 0.52; kappa = (0.8 - 0.52) / 0.48
    assert result["n"] == 10 and result["percent"] == pytest.approx(80.0)
    assert result["kappa"] == pytest.approx(0.28 / 0.48)


def test_agreement_says_kappa_is_undefined_when_both_passes_used_one_category_for_everything():
    import math
    from pem.agreement import agreement
    result = agreement({"a": "include", "b": "include"}, {"a": "include", "b": "include"})
    assert result["percent"] == 100.0 and math.isnan(result["kappa"])   # chance agreement is 1: kappa has no value


def test_agreement_refuses_a_decision_that_is_neither_include_nor_exclude_and_an_empty_pool():
    from pem.agreement import agreement
    with pytest.raises(ValueError, match="include or exclude"):
        agreement({"a": "maybe"}, {"a": "include"})
    with pytest.raises(ValueError, match="no records"):
        agreement({}, {})
