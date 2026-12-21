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
    # The two workbooks of the author check (the sheet issued to the author and the sheet they returned) are the author's own files, committed by Phase 2's author-check tasks and frozen
    # (not third-party documents); noted 20 Dec 2026 (Task 32), when this test was found failing on them. `RETURNED_D017_recheck.xlsx` (21 Dec 2026, Task 37, DEV-33) is the author's re-check of one decision, the same workbook with two cells changed. Any other spreadsheet or PDF still fails it.
    author_own = {"outputs/author_check_workbook.xlsx", "outputs/RETURNED.xlsx", "outputs/RETURNED_D017_recheck.xlsx"}
    assert not [f for f in tracked if f.startswith("data_raw/") or (f.lower().endswith((".pdf", ".xlsx")) and f not in author_own)]


# D-9 (final review I-10): a stranger holding the repo and the DOIs must be able to tell which archive feeds which file
DOIS = {"india-pesticide-label-mrl-census": "10.5281/zenodo.25091533", "india-pesticide-mrl-priority": "10.5281/zenodo.25086158",
        "india-highly-hazardous-pesticides": "10.5281/zenodo.25126447"}
IN_REPO = {"registered_pesticides.csv": "data/registered_pesticides.csv", "banned_pesticides.csv": "data/banned_pesticides.csv",
           "pesticide_synonyms.csv": "data/pesticide_synonyms.csv", "census_pairs.csv": "outputs/census_pairs.csv",
           "pesticide_hazard.csv": "data/pesticide_hazard.csv", "hazard_table.csv": "outputs/hazard_table.csv"}


def test_manifest_gives_the_version_doi_and_the_path_inside_the_archive_for_every_file():
    rows = list(csv.DictReader(open(ROOT / "data" / "pinned" / "MANIFEST.csv", encoding="utf-8")))
    assert list(rows[0]) == ["file", "sha256", "sha256_tag_blob", "origin_repo", "tag", "doi", "path_in_repo"]
    for r in rows:
        assert r["doi"] == DOIS[r["origin_repo"]], r["file"]
        assert r["path_in_repo"] == IN_REPO[r["file"]], r["file"]


def test_the_pin_script_and_the_manifest_name_the_same_dois():
    import importlib.util
    spec = importlib.util.spec_from_file_location("register_sources", ROOT / "src" / "01_register_sources.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    manifest = {r["file"]: r for r in csv.DictReader(open(ROOT / "data" / "pinned" / "MANIFEST.csv", encoding="utf-8"))}
    assert {p[0] for p in module.PINNED} == set(manifest)
    for name, repo, tag, path, doi in module.PINNED:
        assert (manifest[name]["origin_repo"], manifest[name]["tag"], manifest[name]["path_in_repo"],
                manifest[name]["doi"]) == (repo, tag, path, doi)


def test_the_readme_says_which_archive_feeds_which_file():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for file, doi in ((f, DOIS[o]) for f, (o, _) in ORIGINS.items()):
        assert file in readme and doi in readme, (file, doi)
    assert "git show" in readme


def test_citation_readme_and_zenodo_metadata_agree_on_title_version_date_and_keywords():
    import json
    import re
    import yaml
    cff = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    meta = json.loads((ROOT / "zenodo_meta_v1.0.4.json").read_text(encoding="utf-8"))
    readme_title = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()[0].removeprefix("# ")
    assert cff["title"] == readme_title and meta["title"].startswith(cff["title"])
    assert "unregulated" not in cff["title"] and cff["title"].endswith("linked to the pesticide register")
    assert cff["version"] == meta["version"] == "1.0.4"  # the v0.1.0, v1.0.0, v1.0.1, v1.0.2 and v1.0.3 metadata stay as the records of those deposits
    assert str(cff["date-released"]) == meta["publication_date"]
    if "doi" in cff:  # added on deposit day, never invented before Zenodo issues it
        assert re.fullmatch(r"10\.5281/zenodo\.\d+", cff["doi"])
    # an evidence map is not registered as a systematic review (the plan's PROSPERO rationale)
    assert "systematic review" not in [k.lower() for k in cff["keywords"]]
    assert "systematic review" not in [k.lower() for k in meta["keywords"]]
    assert {r["doi"] for r in cff["references"]} == {"10.5281/zenodo.25091533", "10.5281/zenodo.25086158",
                                                      "10.5281/zenodo.25126447"}


def test_the_v1_0_1_metadata_is_a_new_version_of_v1_0_0_and_the_older_metadata_is_unchanged():
    import json
    new = json.loads((ROOT / "zenodo_meta_v1.0.1.json").read_text(encoding="utf-8"))
    old = json.loads((ROOT / "zenodo_meta_v1.0.0.json").read_text(encoding="utf-8"))
    assert (old["version"], new["version"], new["publication_date"]) == ("1.0.0", "1.0.1", "2026-12-21")
    rel = {(r["relation"], r["identifier"]) for r in new["related_identifiers"]}
    assert ("isNewVersionOf", "10.5281/zenodo.25463897") in rel and ("isNewVersionOf", "10.5281/zenodo.25323584") not in rel
    assert ("isSupplementTo", "https://github.com/hssling/india-pesticide-health-evidence-map/tree/v1.0.1") in rel
    assert "v1.0.0 = 10.5281/zenodo.25463897" in new["notes"] and "Version 1.0.1" in new["description"]
    assert {k: v for k, v in new.items() if k not in ("version", "description", "related_identifiers", "notes")} == {k: v for k, v in old.items() if k not in ("version", "description", "related_identifiers", "notes")}
    assert ("isNewVersionOf", "10.5281/zenodo.25323584") in {(r["relation"], r["identifier"]) for r in old["related_identifiers"]}      # the v1.0.0 record is as deposited


def test_the_v1_0_2_metadata_is_a_new_version_of_v1_0_1_and_v1_0_1_is_unchanged():
    import json
    new = json.loads((ROOT / "zenodo_meta_v1.0.2.json").read_text(encoding="utf-8"))
    old = json.loads((ROOT / "zenodo_meta_v1.0.1.json").read_text(encoding="utf-8"))
    assert (old["version"], new["version"], new["publication_date"]) == ("1.0.1", "1.0.2", "2026-12-21")
    rel = {(r["relation"], r["identifier"]) for r in new["related_identifiers"]}
    assert ("isNewVersionOf", "10.5281/zenodo.25472059") in rel and ("isNewVersionOf", "10.5281/zenodo.25463897") not in rel
    assert ("isSupplementTo", "https://github.com/hssling/india-pesticide-health-evidence-map/tree/v1.0.2") in rel
    assert "v1.0.1 = 10.5281/zenodo.25472059" in new["notes"] and "v1.0.0 = 10.5281/zenodo.25463897" in new["notes"]
    assert "Version 1.0.2" in new["description"] and new["description"].startswith(old["description"][:200]) and "Version 1.0.1" in new["description"]
    assert {k: v for k, v in new.items() if k not in ("version", "description", "related_identifiers", "notes")} == {k: v for k, v in old.items() if k not in ("version", "description", "related_identifiers", "notes")}
    assert ("isNewVersionOf", "10.5281/zenodo.25463897") in {(r["relation"], r["identifier"]) for r in old["related_identifiers"]}      # the v1.0.1 record is as deposited
    import yaml
    cff = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    assert {i["value"] for i in cff["identifiers"]} >= {"10.5281/zenodo.25472059", "10.5281/zenodo.25463897", "10.5281/zenodo.25323584", "10.5281/zenodo.25323583"}      # every earlier DOI is kept


# G-2: "build code for a evidence map" sat in the Zenodo description. The wrong article would be on a permanent record, so
# the public text files are checked for it, here and in the other places a reader meets the title.
def test_public_text_has_no_a_before_evidence():
    import re
    for name in ("zenodo_meta_v0.1.0.json", "zenodo_meta_v1.0.0.json", "zenodo_meta_v1.0.1.json", "zenodo_meta_v1.0.2.json", "README.md", "CITATION.cff", "docs/ANALYSIS_PLAN.md", "docs/SCREENING_PROTOCOL.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert not re.search(r"\ba evidence\b", text, re.I), name
