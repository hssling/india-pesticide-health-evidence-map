import pandas as pd

from pem.review import audit_sample, reconcile, ta_keep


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
