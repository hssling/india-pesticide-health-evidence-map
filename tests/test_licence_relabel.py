"""Task 20, Part B (DEV-18): seven arm records were labelled `epmc_unavailable` (an outage, a top-up owed); none was ever retrievable, and they are `licence_restricted`.

The probe (src/16_licence_probe.py) classifies a reply by WHAT THE BODY IS, because an outage and a licence refusal both answer HTTP 500. Layers: unit tests of
the classification on synthetic replies (run everywhere); committed-file tests that compare the probe result, the status file, the derived tables, the log and
DEVIATIONS.md with each other on a clean checkout; one raw-data test (skipped without data_raw/, the committed probe holds the same figures).
"""
import importlib
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from pem import armgate

probe = importlib.import_module("16_licence_probe")
ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")
KEYS = ["pmid:1088113", "pmid:1842579", "pmid:1842588", "pmid:20938028", "pmid:23105387", "pmid:4548390", "pmid:5294993"]
PMCIDS = ["PMC2366574", "PMC7682268", "PMC7681602", "PMC3013482", "PMC3453870", "PMC2481028", "PMC2475895"]
OUTAGE_PAGE = b"<!doctype html>\n<html lang=\"en\" class=\"vf-no-js\"><head></head><body>" + b"x" * 19_500 + b"</body></html>"
JSON_ERROR = json.dumps({"errCode": 500, "errMsg": "Internal Server Error"}).encode()
JATS = b"<?xml version=\"1.0\"?><!DOCTYPE article PUBLIC \"-//NLM//DTD JATS (Z39.96) Journal Archiving and Interchange DTD v1.1//EN\" \"x\"><article><front/><body><p>t</p></body></article>"
NCBI_RESTRICTED = b"<pmc-articleset><error>The publisher of this article does not allow downloading of the full text in XML form.</error></pmc-articleset>"


# ---- the classification ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("body,kind", [(OUTAGE_PAGE, "html"), (b"  \n<HTML><body>x</body></HTML>", "html"), (JSON_ERROR, "json"), (JATS, "jats"),
                                       (NCBI_RESTRICTED, "publisher_restricted"), (b"", "empty"), (b"   \n", "empty"), (b"plain text", "other"),
                                       (b"<article>no body element</article>", "other")])
def test_body_kind_says_what_a_reply_is_from_its_bytes(body, kind):
    assert probe.body_kind(body) == kind


def test_an_outage_page_and_a_licence_error_are_different_kinds_though_both_arrive_as_http_500():
    assert probe.body_kind(OUTAGE_PAGE) != probe.body_kind(JSON_ERROR)
    assert len(OUTAGE_PAGE) > 19_000 and len(JSON_ERROR) < 200


@pytest.mark.parametrize("role,hits,open_access,xml,ncbi,expected", [
    ("arm_record", 1, "N", "json", "publisher_restricted", "licence_restricted"),        # in Europe PMC, outside the open-access subset
    ("arm_record", 0, "", "json", "publisher_restricted", "licence_restricted"),         # no Europe PMC record at all
    ("arm_record", 1, "N", "html", "publisher_restricted", "inconclusive"),              # the outage page: this is NOT a licence finding
    ("arm_record", 1, "Y", "json", "publisher_restricted", "inconclusive"),              # open access yet no text: the probe cannot say licence
    ("arm_record", 1, "Y", "jats", "other", "retrievable"),
    ("arm_record", 1, "N", "json", "jats", "retrievable"),
    ("control", 1, "Y", "jats", "jats", "retrievable"),
    ("control", 1, "Y", "html", "other", "inconclusive"),                               # a control that fails means the probe itself is not trusted
    ("control", 0, "", "json", "publisher_restricted", "inconclusive"),                  # a control is never a licence finding
])
def test_the_verdict_names_a_licence_only_when_no_outage_and_no_open_access_is_in_the_evidence(role, hits, open_access, xml, ncbi, expected):
    assert probe.verdict(role, hits, open_access, xml, ncbi) == expected


def fake_services(epmc_hits, xml_status, xml_body, ncbi_body):
    def get(url):
        if "/search?" in url:
            result = [{"isOpenAccess": "N", "inEPMC": "Y", "inPMC": "N"}] if epmc_hits else []
            return 200, json.dumps({"resultList": {"result": result}}).encode()
        if "fullTextXML" in url:
            return xml_status, xml_body
        return 200, ncbi_body
    return get


def test_probe_one_asks_all_three_questions_and_writes_flags_sizes_and_codes_not_text():
    row = probe.probe_one("pmid:1", "PMC2366574", "arm_record", get=fake_services(1, 500, JSON_ERROR, NCBI_RESTRICTED), today="2026-12-19")
    assert list(row) == probe.COLUMNS
    assert (row["epmc_hits"], row["epmc_is_open_access"], row["epmc_in_epmc"], row["epmc_xml_http"], row["epmc_xml_bytes"], row["epmc_xml_kind"]) == (1, "N", "Y", 500, len(JSON_ERROR), "json")
    assert (row["ncbi_http"], row["ncbi_bytes"], row["ncbi_kind"], row["verdict"], row["probed_on"]) == (200, len(NCBI_RESTRICTED), "publisher_restricted", "licence_restricted", "2026-12-19")
    assert not any(isinstance(v, str) and ("publisher of this article" in v or "Internal Server" in v) for v in row.values())


def test_probe_one_reads_a_missing_europe_pmc_record_as_zero_hits_and_still_finds_the_licence():
    row = probe.probe_one("pmid:2", "PMC7682268", "arm_record", get=fake_services(0, 500, JSON_ERROR, NCBI_RESTRICTED), today="2026-12-19")
    assert (row["epmc_hits"], row["epmc_is_open_access"], row["epmc_in_epmc"], row["verdict"]) == (0, "", "", "licence_restricted")
    outage = probe.probe_one("pmid:2", "PMC7682268", "arm_record", get=fake_services(0, 500, OUTAGE_PAGE, NCBI_RESTRICTED), today="2026-12-19")
    assert outage["epmc_hits"] == 0 and outage["verdict"] == "inconclusive"
    control = probe.probe_one("", "PMC2927996", "control", get=fake_services(1, 200, JATS, JATS), today="2026-12-19")
    assert (control["epmc_hits"], control["epmc_xml_kind"], control["verdict"]) == (1, "jats", "retrievable")


def test_probe_one_does_not_call_an_outage_a_licence():
    row = probe.probe_one("pmid:1", "PMC2366574", "arm_record", get=fake_services(1, 500, OUTAGE_PAGE, NCBI_RESTRICTED), today="2026-12-19")
    assert row["epmc_xml_kind"] == "html" and row["verdict"] == "inconclusive"


def test_probe_one_strips_the_pmc_prefix_for_ncbi_and_keeps_it_for_europe_pmc():
    seen = []

    def get(url):
        seen.append(url)
        return fake_services(0, 500, JSON_ERROR, NCBI_RESTRICTED)(url)

    probe.probe_one("pmid:1", "PMC2366574", "arm_record", get=get)
    assert any("PMCID:PMC2366574" in u for u in seen) and any("/PMC2366574/fullTextXML" in u for u in seen) and any("db=pmc&id=2366574" in u and "PMC2366574" not in u for u in seen)


def test_the_probe_sends_the_contact_free_agent():
    assert probe.AGENT == {"User-Agent": "nexus-studies-search/1.0"}


# ---- the committed files, on a clean checkout --------------------------------------------------------------------------

def committed_probe():
    return pd.read_csv(ROOT / "outputs" / "backward_licence_probe.csv", dtype=str, keep_default_na=False)


def committed_status():
    return pd.read_csv(ROOT / "data" / "fulltext" / "status_backward.csv", dtype=str, keep_default_na=False)


def test_the_committed_probe_holds_the_seven_records_and_two_healthy_controls():
    table = committed_probe()
    assert list(table.columns) == probe.COLUMNS and len(table) == 9
    arm, controls = table[table["role"] == "arm_record"], table[table["role"] == "control"]
    assert list(arm["key"]) == KEYS and list(arm["pmcid"]) == PMCIDS
    assert list(controls["pmcid"]) == ["PMC2927996", "PMC6618179"] and set(controls["verdict"]) == {"retrievable"} and set(controls["epmc_xml_kind"]) == {"jats"}
    assert list(controls["epmc_xml_bytes"]) == ["121834", "82169"]
    assert set(table["probed_on"]) == {"2026-12-19"}


def test_every_one_of_the_seven_is_a_licence_finding_and_none_is_an_outage():
    arm = committed_probe().query("role == 'arm_record'")
    assert set(arm["verdict"]) == {"licence_restricted"}
    assert set(arm["epmc_xml_http"]) == {"500"} and set(arm["epmc_xml_kind"]) == {"json"} and set(arm["epmc_xml_bytes"]) == {"150"}   # the outage page was 19,606 bytes of HTML
    assert set(arm["ncbi_kind"]) == {"publisher_restricted"}
    in_epmc, absent = arm[arm["epmc_hits"] == "1"], arm[arm["epmc_hits"] == "0"]
    assert list(in_epmc["pmcid"]) == ["PMC2366574", "PMC3013482", "PMC3453870", "PMC2481028", "PMC2475895"]
    assert set(in_epmc["epmc_is_open_access"]) == {"N"} and set(in_epmc["epmc_in_epmc"]) == {"Y"}
    assert list(absent["pmcid"]) == ["PMC7682268", "PMC7681602"]


def test_the_status_file_labels_exactly_those_seven_licence_restricted_and_keeps_their_status():
    status = committed_status()
    labelled = status[status["source"] == "licence_restricted"]
    assert sorted(labelled["key"]) == sorted(KEYS)
    assert set(labelled["key"]) == set(committed_probe().query("role == 'arm_record'")["key"])
    assert dict(zip(labelled["key"], labelled["fulltext_status"])) == {"pmid:1088113": "abstract_only", "pmid:1842579": "not_obtained_text", "pmid:1842588": "not_obtained_text",
                                                                        "pmid:20938028": "abstract_only", "pmid:23105387": "abstract_only", "pmid:4548390": "abstract_only",
                                                                        "pmid:5294993": "abstract_only"}
    assert len(status) == 178 and not status["source"].str.endswith("_unavailable").any() and "epmc_unavailable" not in set(status["source"])


def test_no_arm_record_is_owed_a_top_up_now_and_the_gate_does_not_refuse():
    table = armgate.read_arm_status(ROOT)                                               # raises ArmRetrievalOwed if any record is owed
    assert not table["owed_top_up"].any()
    assert not armgate.is_owed({"source": "licence_restricted", "fulltext_status": "abstract_only"})
    assert armgate.is_owed({"source": "epmc_unavailable", "fulltext_status": "abstract_only"})              # a real outage still is owed


def test_the_derived_tables_say_no_record_is_owed():
    manifest = pd.read_csv(ROOT / "data" / "extraction" / "manifest_backward.csv", dtype=str, keep_default_na=False)
    not_obtained = pd.read_csv(ROOT / "data" / "extraction" / "not_obtained_backward.csv", dtype=str, keep_default_na=False)
    assert len(manifest) == 91 and set(manifest["owed_top_up"]) == {"no"}
    assert len(not_obtained) == 87 and set(not_obtained["owed_top_up"]) == {"no"} and set(not_obtained["reason"]) == {"not_obtained_text"}


def test_the_backward_log_counts_are_the_counts_of_the_status_file():
    log = pd.read_csv(ROOT / "outputs" / "backward_log.csv", dtype=str, keep_default_na=False)
    shown = {r["stage"]: int(r["count"]) for r in log.to_dict("records") if r["stage"].startswith("fulltext_")}
    status = committed_status()
    for name, n in status["source"].value_counts().items():
        assert shown[f"fulltext_source_{name}"] == n
    assert {k for k in shown if k.startswith("fulltext_source_")} == {f"fulltext_source_{s}" for s in set(status["source"])}
    assert shown["fulltext_source_licence_restricted"] == 7 and shown["fulltext_owed_top_up"] == 0 and "fulltext_source_epmc_unavailable" not in shown


def test_deviations_records_the_probe_its_date_and_its_evidence():
    row = next(line for line in DOC.splitlines() if line.startswith("| DEV-18 |"))
    table = committed_probe()
    assert all(re.search(rf"\b{k.split(chr(58))[1]}\b", row) for k in KEYS) and all(c in row for c in PMCIDS)
    controls = table[table["role"] == "control"]
    assert all(f"{int(n):,} bytes" in row for n in controls["epmc_xml_bytes"])                   # 121,834 and 82,169: the figures of the committed probe
    assert "19,606-byte HTML page" in row and "150-byte JSON error" in row and set(table["probed_on"]) == {"2026-12-19"} and "19 December 2026" in row
    assert "`licence_restricted`" in row and "`isOpenAccess` N" in row and "publisher_restricted" in row and "HTTP 500" in row
    assert "five (PMC2366574, PMC3013482, PMC3453870, PMC2481028, PMC2475895)" in row and "two (PMC7682268, PMC7681602)" in row
    assert "`fulltext_owed_top_up` 7 becomes 0" in row and "`fulltext_status` is unchanged" in row


def test_the_earlier_statements_that_the_seven_were_owed_are_marked_superseded_where_they_stand():
    claim = "a **top-up run is owed** when the REST endpoint recovers"
    assert DOC.count(claim) == 1
    at = DOC.index(claim)
    assert "Superseded 19 December 2026, DEV-18" in DOC[at:at + 400]
    count = "including `fulltext_owed_top_up` (7 when first written; **0 after DEV-18**"
    assert count in DOC


def test_the_probe_targets_are_the_seven_records_then_the_two_controls():
    targets = probe.targets(ROOT)
    assert [t[0] for t in targets[:7]] == sorted(KEYS) and [t[1] for t in targets[:7]] == [dict(zip(KEYS, PMCIDS))[k] for k in sorted(KEYS)]
    assert [t[2] for t in targets] == ["arm_record"] * 7 + ["control"] * 2


# ---- raw data (skipped on a clean checkout; the committed probe holds the same figures) --------------------------------

OUTAGE_FILE = ROOT / "data_raw" / "service_evidence" / "epmc_fulltextxml_500_2026-12-19.html"


@pytest.mark.skipif(not OUTAGE_FILE.exists(), reason="needs the saved outage page under data_raw/service_evidence/ (git-ignored): skipped on a clean checkout")
def test_the_saved_outage_page_is_html_of_19606_bytes_and_so_is_not_a_licence_error():
    body = OUTAGE_FILE.read_bytes()
    assert len(body) == 19_606 and probe.body_kind(body) == "html"
