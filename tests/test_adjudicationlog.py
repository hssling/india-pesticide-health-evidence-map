"""Final review M-7: pem.adjudicationlog.public_log, the adjudication log without its one source-text-bearing column."""
import pandas as pd
import pytest

from pem.adjudicationlog import public_log


def test_the_public_adjudication_log_drops_the_adjudicators_own_sentences_and_nothing_else():
    log = pd.DataFrame([{"key": "pmid:1", "field": "comparison", "pass1": "no", "pass2": "unclear", "decision": "unclear",
                         "reason": "a sentence quoting the abstract", "kind": "disagreement"}])
    out = public_log(log)
    assert list(out.columns) == ["key", "field", "pass1", "pass2", "decision", "kind"]
    assert out.iloc[0].to_dict() == {"key": "pmid:1", "field": "comparison", "pass1": "no", "pass2": "unclear", "decision": "unclear", "kind": "disagreement"}
    with pytest.raises(ValueError, match="reason"):
        public_log(log.drop(columns=["reason"]))
