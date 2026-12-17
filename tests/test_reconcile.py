import pandas as pd

import pytest

from pem.review import audit_sample, reconcile, ta_keep, ta_route


def test_reconcile_separates_agreement_from_disagreement_and_keeps_one_sided_rows():
    one = pd.DataFrame({"key": ["a", "b", "c"], "include": ["yes", "no", "yes"]})
    two = pd.DataFrame({"key": ["a", "b"], "include": ["YES ", "yes"]})
    agreed, differ = reconcile(one, two, ["key"], ["include"])
    assert agreed["key"].tolist() == ["a"] and agreed["include"].tolist() == ["yes"]
    assert sorted(differ["key"]) == ["b", "c"]
    assert differ.set_index("key").loc["c", "include_2"] == ""


def test_keep_if_either_pass_keeps_and_audit_sample_is_stable():
    assert ta_keep("Include ", "exclude") and not ta_keep("exclude", "exclude")
    keys = [f"k{i:03d}" for i in range(200)]
    sample = audit_sample(keys)
    assert len(sample) == 50 and sample == audit_sample(list(reversed(keys)))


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


def test_the_adjudicator_keeping_a_poisoning_record_is_an_ordinary_include_that_the_full_text_rule_can_still_stop():
    from pem.evidence import screen
    study = dict(india=True, design="cross_sectional", comparison=True, outcome="nerve conduction", review=False,
                 human=True, exposure="chronic pesticide poisoning among sprayers")
    assert ta_route("exclude", "exclude", "acute_poisoning", "acute_poisoning") == "adjudicate"
    out = screen(study)                      # at full text the rule applies independently and routes it again
    assert out["adjudicate"] is True and out["reason"] == "poisoning_to_adjudicate"
