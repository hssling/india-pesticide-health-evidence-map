"""Hazard of a named molecule: the study 25 tier where one exists, otherwise the published classifications.

Study 25 graded the 226 pesticides that have at least one food pair without a residue limit. Any other molecule is not
tiered here: its IARC, US EPA, ECHA and WHO classifications are read from the archived source documents and no tier is
assigned. The classifications are published facts about named molecules, not outcome data.
"""
import csv
import logging
from contextlib import contextmanager
from functools import cache
from pathlib import Path

import pandas as pd

from pem.hazard_sources import (echa_clp_records, epa_records, iarc_records, match_source, who_records)
from pem.names import class_of
from pem.sources import sha256_raw

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
FLAGS = ("iarc_group", "epa_descriptor", "clp_carc", "clp_stot_re_ns", "who_class")
GRADED, UNGRADED = "study 25 tier", "not tiered by study 25"
# A published flag is "" when the source was queried and has no classification for the molecule, and NOT_MATCHED when the
# source could not be queried for it (no CAS number for a CAS-keyed source, no unambiguous name hit), so a blank is never
# mistaken for "classified and found nothing".
NOT_MATCHED = "not matched"
# source id -> reader of the archived document; _FIELD_SOURCE says which source gives which flag
_SOURCES = {"iarc_list": iarc_records, "epa_carc": epa_records, "echa_annex_vi": echa_clp_records,
            "who_hazard_2019": who_records}
_FIELD_SOURCE = {"iarc_group": "iarc_list", "epa_descriptor": "epa_carc", "clp_carc": "echa_annex_vi",
                 "clp_stot_re_ns": "echa_annex_vi", "who_class": "who_hazard_2019"}
_NOT_AN_EPA_ASSESSMENT = ("see:", "classification not available", "not required", "data are inadequate",
                          "not evaluated")


def merge_values(values) -> str:
    """One value from the records a source matched. Blanks (cross-reference rows) are ignored; if the records disagree
    the values are all kept, sorted and joined with " | ", so the disagreement stays visible."""
    return " | ".join(sorted({v for v in values if v}))


@cache
def _graded() -> dict[str, dict[str, str]]:
    table = pd.read_csv(DATA / "pinned/pesticide_hazard.csv", dtype=str, keep_default_na=False)
    return {row["pesticide_key"]: row for row in table.to_dict("records")}


@cache
def _ids() -> dict[str, tuple[str, str]]:
    with open(DATA / "molecule_ids.csv", encoding="utf-8", newline="") as fh:
        return {r["active"]: (r["cas"], r["name_in_sources"]) for r in csv.DictReader(fh)}


@contextmanager
def _quiet_pdfminer():
    """Silence the PDF reader's font and colour warnings while a document is read, and restore the level after."""
    log = logging.getLogger("pdfminer")
    before = log.level
    log.setLevel(logging.ERROR)
    try:
        yield
    finally:
        log.setLevel(before)


@cache
def _source(source_id: str):
    """Records of one archived source document, after its hash is checked against data/source_register.csv."""
    with open(DATA / "source_register.csv", encoding="utf-8", newline="") as fh:
        row = next(r for r in csv.DictReader(fh) if r["source_id"] == source_id)
    path = ROOT / row["file"]
    if not path.exists():
        raise FileNotFoundError(f"{path} is not on this machine; fetch it from {row['url']}")
    if sha256_raw(path) != row["sha256"]:
        raise ValueError(f"{path} differs from the SHA-256 in data/source_register.csv")
    with _quiet_pdfminer():
        return _SOURCES[source_id](path)


def _has_epa_assessment(record) -> bool:
    text = record.values["epa_descriptor"].casefold()
    return bool(text) and not text.startswith(_NOT_AN_EPA_ASSESSMENT)


def _matched(active: str, source_id: str):
    """(queried, records): queried is False when the source could not be searched for this molecule."""
    cas, name = _ids().get(active, ("", ""))
    records = _source(source_id)
    cas_only = source_id == "epa_carc"  # EPA names are not reliable identifiers
    status, found = match_source(active, cas, records, cas_only=cas_only)
    if status == "unmatched" and name and not cas_only:
        status, found = match_source(name, "", records)  # a source that lists the substance by name only
    if status in ("exact_cas", "exact_name", "ambiguous"):
        return True, [r for r in found if source_id != "epa_carc" or _has_epa_assessment(r)]
    # Not listed. That is a finding only if the molecule was searched for by CAS number.
    return (status == "unmatched" and bool(cas)), []


def _published_flags(active: str) -> dict[str, str]:
    matched = {s: _matched(active, s) for s in _SOURCES}
    flags = {}
    for f in FLAGS:
        queried, records = matched[_FIELD_SOURCE[f]]
        flags[f] = merge_values(r.values.get(f, "") for r in records) if queried else NOT_MATCHED
    return flags


def _ache(active: str):
    try:
        return class_of(active) in ("organophosphate", "carbamate")
    except KeyError:
        return ""  # class unknown: cannot say


def hazard_of(active: str) -> dict:
    """tier, published flags, AChE flag and basis for one active.

    A study 25 tier ("1", "2", "3" or "data_poor") comes with basis "study 25 tier". Any other molecule has tier None,
    basis "not tiered by study 25" and the flags read from the archived IARC, US EPA, ECHA and WHO documents: "" where the
    source was searched and has no classification, "not matched" where it could not be searched for this molecule (no CAS
    number in data/molecule_ids.csv and no unambiguous name hit). ache_inhibitor is True for organophosphates and
    carbamates (the class taxonomy), and "" for a name the taxonomy does not know.
    """
    row = _graded().get(active)
    if row is not None:
        return {"tier": row["tier"], **{f: row[f] for f in FLAGS}, "ache_inhibitor": _ache(active), "basis": GRADED}
    return {"tier": None, **_published_flags(active), "ache_inhibitor": _ache(active), "basis": UNGRADED}
