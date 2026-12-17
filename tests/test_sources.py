import csv
import datetime
import subprocess
from pathlib import Path

import pytest

from pem.sources import sha256_file, sha256_raw

ROOT = Path(__file__).resolve().parents[1]
ROWS = list(csv.DictReader(open(ROOT / "data" / "source_register.csv", encoding="utf-8")))
PINNED = {"registered_pesticides.csv", "banned_pesticides.csv", "pesticide_synonyms.csv", "census_pairs.csv",
          "pesticide_hazard.csv", "hazard_table.csv"}
ORIGINS = {"registered_pesticides.csv": ("india-pesticide-label-mrl-census", "v1.0.2"),
           "banned_pesticides.csv": ("india-pesticide-label-mrl-census", "v1.0.2"),
           "pesticide_synonyms.csv": ("india-pesticide-label-mrl-census", "v1.0.2"),
           "census_pairs.csv": ("india-pesticide-label-mrl-census", "v1.0.2"),
           "pesticide_hazard.csv": ("india-pesticide-mrl-priority", "v1.0.0"),
           "hazard_table.csv": ("india-highly-hazardous-pesticides", "v1.0.0")}


def test_pinned_copies_match_manifest():
    rows = list(csv.DictReader(open(ROOT / "data" / "pinned" / "MANIFEST.csv", encoding="utf-8")))
    assert {r["file"] for r in rows} == PINNED
    assert all(sha256_file(ROOT / "data" / "pinned" / r["file"]) == r["sha256"] for r in rows)
    assert {r["file"]: (r["origin_repo"], r["tag"]) for r in rows} == ORIGINS
    # the second hash is of the raw tag blob (git show <tag>:<path> | sha256sum); it differs only where CRLF was read as LF
    assert all(len(r["sha256_tag_blob"]) == 64 for r in rows)


def test_every_register_row_has_hash_and_date():
    assert len({r["source_id"] for r in ROWS}) == len(ROWS)
    for r in ROWS:
        assert r["url"].startswith("https://"), r["source_id"]
        datetime.date.fromisoformat(r["accessed"])  # a real ISO date, not just ten characters
        if r["file"]:
            assert len(r["sha256"]) == 64, r["source_id"]
        else:  # a document that could not be obtained says why, and has no hash
            assert r["note"].startswith(("not obtainable:", "access check:")) and not r["sha256"], r["source_id"]


def test_register_names_required_sources():
    ids = {r["source_id"] for r in ROWS}
    assert {"iarc_list", "epa_carc", "echa_annex_vi", "who_hazard_2019", "irac_moa", "ohat_rob_handbook",
            "prisma_2020"} <= ids


@pytest.mark.parametrize("row", [r for r in ROWS if r["file"]], ids=lambda r: r["source_id"])
def test_registered_files_present_match_their_hash(row):
    path = ROOT / row["file"]
    if not path.exists():
        pytest.skip("raw source not on this machine")
    assert sha256_raw(path) == row["sha256"]


def test_sources_copied_from_study_25_keep_its_hashes():
    study25 = {"iarc_list": "22e0d9d392928e471e52d0025ac3f6344966b09aab5a25df1fd064586364bef9",
               "epa_carc": "7b63e1ebed3d9932fabb3bb008199238978f4a23bc6dccd97712ffb93966c1cc",
               "echa_annex_vi": "2a273b00c0bb97c58989964cfce1a622e5a6129fd04e5455e050a8939b6fce8f",
               "who_hazard_2019": "2af7e8a4344ef1ab60f153a899e6759c25ba50652140e94a998d16de3d41e23b",
               "irac_moa": "505d1a0846adf3580be252b92156e66b998253592f174fef9570c6d0f0c401a7"}
    assert {r["source_id"]: r["sha256"] for r in ROWS if r["source_id"] in study25} == study25


def test_no_third_party_document_is_tracked():
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files"], check=True, capture_output=True,
                             text=True).stdout.splitlines()
    assert tracked, "not a git checkout with tracked files"
    assert not [f for f in tracked if f.startswith("data_raw/") or f.lower().endswith((".pdf", ".xlsx"))]
