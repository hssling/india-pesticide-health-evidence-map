"""Evidence-map rules: eligibility, outcome groups, the unit of a study and risk of bias (spec 6.2, 6.3 and 12).

Language is recorded and is never a reason to exclude. A paper's reader supplies the structured fields below; the rules
here turn them into decisions, so the same rule is applied to every paper.
"""
import re

import pandas as pd

DESIGNS = ("cohort", "case_control", "cross_sectional", "ecological", "case_report", "case_series")
_COMPARISON_BUILT_IN = ("ecological", "case_control")  # an ecological unit is the area; cases and controls are the pair
REQUIRED = ("india", "design", "comparison", "outcome", "exposure", "review", "human")

OUTCOME_GROUPS = ("haem_cancer", "breast_cancer", "other_solid_cancer", "childhood_cancer", "parkinson",
                  "dementia_cognitive", "mnd", "neuropathy", "neurodevelopment", "adult_function")

_CANCER = re.compile(r"cancer|carcinoma|neoplas|tumou?r|malignan|sarcoma|melanoma|glioma|blastoma|leuk(a)?emia|"
                     r"lymphoma|myeloma|myelodysplas|oncogen", re.I)
_CHILD = re.compile(r"child|infant|adolescen|paediatric|pediatric|\bunder (?:15|5)\b|<\s?15", re.I)
_CHILD_ONLY_TUMOUR = re.compile(r"neuroblastoma|wilms|retinoblastoma|medulloblastoma|hepatoblastoma", re.I)
_HAEM = re.compile(r"leuk(a)?emia|lymphoma|myeloma|hodgkin|myelodysplas", re.I)
_BREAST = re.compile(r"breast", re.I)
_PARKINSON = re.compile(r"parkinson", re.I)
_MND = re.compile(r"motor neuron|amyotrophic|\bals\b", re.I)
_NEURODEV = re.compile(r"autis|\badhd\b|attention[- ]deficit|intellectual disab|neurodevelopment|developmental delay|"
                       r"\biq\b|intelligence quotient", re.I)
_CHILD_FUNCTION = re.compile(r"cognit|neurobehavio|neuropsycholog|motor (?:function|development)|development|"
                             r"behaviou?r|attention|memory", re.I)
_NEUROPATHY = re.compile(r"neuropath|peripheral nerve", re.I)
_DEMENTIA = re.compile(r"dementia|alzheimer|cognit|mini[- ]mental|\bmmse\b|\bmoca\b|memory", re.I)
_FUNCTION = re.compile(r"nerve conduction|neurobehavio|neuropsycholog|vibration perception|reaction time|"
                       r"neurological (?:function|examination)|motor function|postural", re.I)
_BIOMARKER = re.compile(r"micronucle|comet|chromosom|sister[- ]chromatid|cholinesterase|genotoxic|dna damage|"
                        r"cytogenetic", re.I)
_POISONING = re.compile(r"poison|intoxicat", re.I)
# "no history of poisoning", "without any poisoning episode", "non-poisoned" describe people who were not poisoned
_NOT_POISONED = re.compile(r"\b(?:no|without|never|non|excluding|excluded|free of|absence of)\b[\s-]+(?:\w+\s+){0,3}?"
                           r"(?:poison|intoxicat)\w*", re.I)
_SEQUELAE = re.compile(r"survivor|sequela|recovered|previous|prior|history of|delayed|long[- ]term|late effects?|"
                       r"\bafter\b.*(?:poison|intoxicat)", re.I)

# The extraction CSV: one `paper` row per paper (study-level fields), then one `association` row per pesticide x outcome
# group. docs/prompts/extract.md and docs/EXTRACTION_FORM.md carry the same list; tests/test_protocol_docs.py compares.
PAPER_COLUMNS = ["language", "report_type", "fulltext_status", "population", "india", "diaspora", "human", "review",
                 "multi_country", "india_separable", "design", "design_group", "comparison", "state", "period", "n_total",
                 "exposure", "exposure_route", "exposure_method", "outcome", "layer", "eligibility", "reason",
                 "rob_confounding", "rob_exposure", "rob_outcome", "bm_comparison", "bm_lab_blinded", "bm_n_adequate",
                 "bm_smoking_age", "linked_reports"]
ASSOCIATION_COLUMNS = ["pesticide_as_named", "active", "cls", "level", "outcome_text", "outcome_group", "effect_measure",
                       "estimate", "ci_low", "ci_high", "direction", "notes"]
EXTRACT_COLUMNS = ["paper", "row_type"] + PAPER_COLUMNS + ASSOCIATION_COLUMNS

_REPORT_RANK = {"full_paper": 0, "preprint": 1, "short_report": 2, "conference_abstract": 3}
_FULLTEXT_RANK = {"full": 0, "abstract_only": 1}
_KEY_DOMAINS = ("confounding", "exposure", "outcome")
_RATINGS = {"definitely_low": 0, "probably_low": 1, "probably_high": 2, "definitely_high": 3}


def _norm(text):
    return " ".join(str(text).split()).lower()


def outcome_group(text: str) -> str | None:
    """The outcome group of an outcome as written, or None when it is not one of the ten groups (psychiatric,
    reproductive, endocrine and biomarker outcomes among them). Childhood cancer comes before the site groups, and
    haematological before breast before other solid sites; Parkinson and motor neurone disease come before the
    general neurodevelopmental and cognitive groups, neuropathy before objective function."""
    text = str(text or "")
    child = _CHILD.search(text)
    if _CANCER.search(text):
        if child or _CHILD_ONLY_TUMOUR.search(text):
            return "childhood_cancer"
        if _HAEM.search(text):
            return "haem_cancer"
        return "breast_cancer" if _BREAST.search(text) else "other_solid_cancer"
    if _PARKINSON.search(text):
        return "parkinson"
    if _MND.search(text):
        return "mnd"
    if _NEURODEV.search(text) or (child and _CHILD_FUNCTION.search(text)):
        return "neurodevelopment"
    if _NEUROPATHY.search(text):
        return "neuropathy"
    if _DEMENTIA.search(text):
        return "dementia_cognitive"
    if _FUNCTION.search(text):
        return "adult_function"
    return None


def _flag(study: dict, name: str, required: bool = True) -> bool:
    """A yes/no field as a bool: the extraction CSV gives "yes" and "no", and "no" is a non-empty string. A blank optional
    field is no; a blank or unrecognised required field is refused."""
    value = study.get(name)
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("yes", "y", "true", "1"):
        return True
    if text in ("no", "n", "false", "0") or (not required and text in ("", "none", "nan")):
        return False
    raise ValueError(f"{name} must be yes or no, not {value!r}")


def _poisoning(exposure: str, outcome: str) -> str | None:
    """None, or the reason code: survivors and their sequelae, or acute poisoning itself."""
    text = _NOT_POISONED.sub(" ", f"{exposure}; {outcome}")
    if not _POISONING.search(text):
        return None
    return "poisoning_sequelae" if _SEQUELAE.search(text) else "acute_poisoning"


def eligible(study: dict) -> tuple[bool, str, str | None]:
    """(keep, reason_code, layer): Indian human studies of repeated or chronic pesticide exposure with a comparison and
    an in-scope outcome. layer is "main" (disease or measured function; wins when a study has both kinds of outcome) or
    "biomarker" (genotoxicity or cholinesterase only), and None for an exclusion. Poisoning, acute or as survivors'
    sequelae, is out; people with repeated occupational exposure are in, whenever they were tested. Language is not
    read."""
    missing = [k for k in REQUIRED if k not in study]
    if missing:
        raise ValueError(f"study lacks fields {missing}")
    if study["design"] not in DESIGNS:
        raise ValueError(f"design must be one of {DESIGNS}, not {study['design']!r}")
    if _flag(study, "diaspora", required=False):
        return False, "diaspora", None
    if not _flag(study, "india"):
        return False, "not_india", None
    if _flag(study, "multi_country", required=False) and not _flag(study, "india_separable", required=False):
        return False, "india_not_separable", None
    if not _flag(study, "human"):
        return False, "animal_or_in_vitro", None
    if _flag(study, "review"):
        return False, "review", None
    poisoning = _poisoning(str(study["exposure"]), str(study["outcome"]))
    if poisoning:
        return False, poisoning, None
    if outcome_group(study["outcome"]):
        layer = "main"
    elif _BIOMARKER.search(str(study["outcome"])):
        layer = "biomarker"
    else:
        return False, "out_of_scope_outcome", None
    if study["design"] in ("case_report", "case_series") or (
            study["design"] not in _COMPARISON_BUILT_IN and not _flag(study, "comparison")):
        return False, "no_comparison", None
    return True, "include", layer


def link_reports(papers: pd.DataFrame) -> pd.DataFrame:
    """Adds study_id, primary and linked_reports. Papers with the same population label (compared without case or extra
    spaces) are one study. The primary report is the most complete: report_type (full_paper, preprint, short_report,
    conference_abstract), then full text over abstract only (fulltext_status), then the later year. linked_reports
    lists the study's other paper_ids (";" separated). Study ids are numbered by the primary's paper_id, so they do not
    depend on input order."""
    for col, allowed in (("report_type", _REPORT_RANK), ("fulltext_status", _FULLTEXT_RANK)):
        bad = set(papers[col]) - set(allowed)
        if bad:
            raise ValueError(f"{col} has values outside {sorted(allowed)}: {sorted(map(str, bad))}")
    out = papers.copy()
    key = out["population"].map(_norm)
    if key.eq("").any():
        raise ValueError(f"papers without a population label: {sorted(out.loc[key.eq(''), 'paper_id'])}")
    rank = pd.DataFrame({"r": out["report_type"].map(_REPORT_RANK), "f": out["fulltext_status"].map(_FULLTEXT_RANK),
                         "y": -pd.to_numeric(out["year"], errors="coerce").fillna(0), "p": out["paper_id"]})
    best = rank.assign(key=key).sort_values(["key", "r", "f", "y", "p"]).drop_duplicates("key").set_index("key")["p"]
    out["primary"] = out["paper_id"].eq(key.map(best))
    ids = {k: f"S{n:03d}" for n, k in enumerate(sorted(best.index, key=lambda k: best[k]), start=1)}
    out["study_id"] = key.map(ids)
    members = out.groupby("study_id")["paper_id"].agg(list)
    out["linked_reports"] = [";".join(sorted(set(members[s]) - {p})) for s, p in zip(out["study_id"], out["paper_id"])]
    return out


def ohat_tier(ratings: dict[str, str], fulltext_status: str) -> str:
    """OHAT/NTP tier of a human observational study on its three key domains (confounding, exposure, outcome), each
    rated definitely_low, probably_low, probably_high or definitely_high. "1" when all three are low; "3" when any is
    definitely high or at least two are high; otherwise "2". Without full text the study is "not_assessable".
    The source rule and our adaptation of it are in docs/EXTRACTION_FORM.md."""
    if fulltext_status not in _FULLTEXT_RANK:
        raise ValueError(f"fulltext_status must be one of {sorted(_FULLTEXT_RANK)}, not {fulltext_status!r}")
    if fulltext_status == "abstract_only":
        return "not_assessable"
    missing = [d for d in _KEY_DOMAINS if d not in ratings]
    if missing:
        raise ValueError(f"ratings lack the key domains {missing}")
    bad = {d: ratings[d] for d in _KEY_DOMAINS if ratings[d] not in _RATINGS}
    if bad:
        raise ValueError(f"ratings must be one of {sorted(_RATINGS)}, not {bad}")
    scores = [_RATINGS[ratings[d]] for d in _KEY_DOMAINS]
    if max(scores) <= 1:
        return "1"
    if max(scores) == 3 or sum(s >= 2 for s in scores) >= 2:
        return "3"
    return "2"
