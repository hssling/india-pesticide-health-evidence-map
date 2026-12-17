"""Source identity rules (ported from study 25 v1.0.0) and the readers on the archived documents."""
from pathlib import Path

import pytest

from pem.hazard_sources import (SourceRecord, clp_fields, echa_clp_records, epa_records, iarc_records, irac_records,
                                match_source, who_records)

RAW = Path(__file__).resolve().parents[1] / "data_raw" / "sources"


def test_source_identity_cas_precedes_name_and_conflicts_remain_unresolved():
    exact_cas = SourceRecord("official synonym", ("135410-20-7",), "row 2", {})
    exact_name = SourceRecord("Acetamiprid", ("30560-19-1",), "row 3", {})
    assert match_source("acetamiprid", "135410-20-7", [exact_name, exact_cas]) == ("exact_cas", [exact_cas])
    assert match_source("acetamiprid", "135410-20-7", [exact_name]) == ("cas_conflict", [exact_name])
    assert match_source("acetamiprid", "", [exact_name, exact_name]) == ("ambiguous", [exact_name, exact_name])
    assert match_source("acetamiprid", "", []) == ("unmatched", [])


def test_clp_only_flags_nervous_system_for_repeated_exposure():
    assert clp_fields("Carc. 2\nSTOT RE 2", "H351\nH373 (eyes, nervous system)") == {
        "clp_carc": "2", "clp_stot_re_ns": "yes"}
    assert clp_fields("STOT SE 1\nSTOT RE 2", "H370 (nervous system)\nH373 (liver)") == {}


@pytest.mark.parametrize("reader, name, probe", [
    (iarc_records, "iarc_list.csv", "glyphosate"),
    (echa_clp_records, "echa_annex_vi.xlsx", "glyphosate"),
    (who_records, "who_hazard_2019.pdf", "1071-83-6"),
    (epa_records, "epa_carc.pdf", "glyphosate"),
    (irac_records, "irac_moa.pdf", "chlorpyrifos"),
])
def test_each_reader_finds_a_known_active_in_the_archived_source(reader, name, probe):
    path = RAW / name
    if not path.exists():
        pytest.skip("raw source not on this machine")
    records = reader(path)
    assert len(records) > 20
    assert any(probe in (r.name.lower(), *r.cas, *(a.lower() for a in r.aliases)) for r in records)
