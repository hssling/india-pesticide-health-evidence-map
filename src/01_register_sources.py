"""Pin the sibling-study inputs and write data/source_register.csv and data/pinned/MANIFEST.csv from the files on disk.

Run: python src/01_register_sources.py. Pinned files are read from the sibling repositories at their release tags
(git show <tag>:<path>); the siblings are never edited. Third-party documents stay in data_raw/sources/ (git-ignored).
Five of them (IARC, US EPA, ECHA, WHO, IRAC) were copied from the study 25 archive and keep its hashes; the OHAT
handbook and the PRISMA 2020 statement were downloaded for this study on 17 Dec 2026.
"""
import csv
import hashlib
import subprocess
from pathlib import Path

from pem.sources import sha256_file, sha256_raw

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ["source_id", "title", "url", "file", "sha256", "accessed", "note"]
STUDY25_DATE, TODAY = "2026-12-11", "2026-12-17"
COPY_NOTE = "copy of the study 25 archive; hash as in its register"
PINNED = [  # (file, origin repository, tag, path inside that repository, Zenodo version DOI of that tag)
    ("registered_pesticides.csv", "india-pesticide-label-mrl-census", "v1.0.2", "data/registered_pesticides.csv", "10.5281/zenodo.25091533"),
    ("banned_pesticides.csv", "india-pesticide-label-mrl-census", "v1.0.2", "data/banned_pesticides.csv", "10.5281/zenodo.25091533"),
    ("pesticide_synonyms.csv", "india-pesticide-label-mrl-census", "v1.0.2", "data/pesticide_synonyms.csv", "10.5281/zenodo.25091533"),
    ("census_pairs.csv", "india-pesticide-label-mrl-census", "v1.0.2", "outputs/census_pairs.csv", "10.5281/zenodo.25091533"),
    ("pesticide_hazard.csv", "india-pesticide-mrl-priority", "v1.0.0", "data/pesticide_hazard.csv", "10.5281/zenodo.25086158"),
    ("hazard_table.csv", "india-highly-hazardous-pesticides", "v1.0.0", "outputs/hazard_table.csv", "10.5281/zenodo.25126447"),
]
# (source_id, title, url, file, accessed, note). All were obtained on the dates given.
DOCUMENTS = [
    ("iarc_list", "IARC Monographs list of classifications (official CSV export)",
     "https://monographs.iarc.who.int/list-of-classifications/", "iarc_list.csv", STUDY25_DATE, COPY_NOTE),
    ("epa_carc", "US EPA OPP Annual Cancer Report 2024 (available through July 2024; EPA-authored copy hosted by NPIC)",
     "https://npic.orst.edu/chemicals_evaluated.pdf", "epa_carc.pdf", STUDY25_DATE, COPY_NOTE),
    ("echa_annex_vi", "ECHA Annex VI to CLP: table of harmonised entries (latest ATP)",
     "https://echa.europa.eu/information-on-chemicals/annex-vi-to-clp", "echa_annex_vi.xlsx", STUDY25_DATE, COPY_NOTE),
    ("who_hazard_2019", "WHO Recommended Classification of Pesticides by Hazard 2019",
     "https://iris.who.int/server/api/core/bitstreams/36c193cd-2362-46d1-be00-fef570d80037/content",
     "who_hazard_2019.pdf", STUDY25_DATE, COPY_NOTE),
    ("irac_moa", "IRAC Mode of Action Classification Scheme v11.5 (February 2026)",
     "https://irac-online.org/documents/moa-classification./?ext=pdf", "irac_moa.pdf", STUDY25_DATE,
     COPY_NOTE + "; copyright IRAC, not redistributed"),
    ("ohat_rob_handbook", "NTP OHAT. Handbook for Conducting a Literature-Based Health Assessment Using OHAT Approach "
     "for Systematic Review and Evidence Integration (updated March 4, 2019)",
     "https://ntp.niehs.nih.gov/sites/default/files/ntp/ohat/pubs/handbookmarch2019_508.pdf", "ohat_rob_handbook.pdf",
     TODAY, "current version: the NTP handbook page (https://ntp.niehs.nih.gov/go/ohathandbook, last updated 17 March "
     "2026) still lists the 4 March 2019 handbook as the latest"),
    ("prisma_2020", "Page MJ et al. The PRISMA 2020 statement: an updated guideline for reporting systematic reviews. "
     "BMJ 2021;372:n71", "https://www.bmj.com/content/372/bmj.n71.full.pdf", "prisma_2020.pdf", TODAY,
     "open access (CC BY 4.0)"),
]
# A document that cannot be downloaded is still listed: (source_id, title, url attempted, date attempted, reason). The
# register row has an empty file and hash and the note "not obtainable: <reason>". None at 17 Dec 2026.
NOT_OBTAINABLE = []


def pin():
    """Copy each pinned file from its release tag and write the manifest.

    The file on disk is the tag blob as it is (bytes unchanged). Git here normalises line endings when a file is
    committed, so the committed copy can differ from the tag blob in CRLF only. The manifest therefore gives two
    hashes: `sha256`, of the content with CRLF read as LF (what `pem.sources.sha256_file` gives, and what the tests
    check), and `sha256_tag_blob`, of the raw bytes of the blob (`git show <tag>:<path> | sha256sum`).
    """
    folder = ROOT / "data" / "pinned"
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "MANIFEST.csv", "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["file", "sha256", "sha256_tag_blob", "origin_repo", "tag", "doi", "path_in_repo"])
        for name, repo, tag, path, doi in PINNED:
            blob = subprocess.run(["git", "-C", str(ROOT.parent / repo), "show", f"{tag}:{path}"], check=True,
                                  capture_output=True).stdout
            (folder / name).write_bytes(blob)
            writer.writerow([name, sha256_file(folder / name), hashlib.sha256(blob).hexdigest(), repo, tag, doi, path])


def register():
    rows = []
    for source_id, title, url, name, accessed, note in DOCUMENTS:
        rows.append(dict(zip(FIELDS, [source_id, title, url, f"data_raw/sources/{name}",
                                      sha256_raw(ROOT / "data_raw" / "sources" / name), accessed, note])))
    for source_id, title, url, accessed, reason in NOT_OBTAINABLE:
        rows.append(dict(zip(FIELDS, [source_id, title, url, "", "", accessed, f"not obtainable: {reason}"])))
    with open(ROOT / "data" / "source_register.csv", "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return rows


def main():
    pin()
    print(len(PINNED), "pinned files;", len(register()), "sources")


if __name__ == "__main__":
    main()
