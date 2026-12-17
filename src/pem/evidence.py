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
                     r"lymphoma|myeloma|myelodysplas|hodgkin|mesothelioma|oncogen", re.I)
_CHILD = re.compile(r"\b(?:school)?child(?![- ]?bearing)|\binfan|\badolescen|\bp(?:a)?ediatric|\bunder (?:15|5)\b|<\s?15", re.I)
# a covariate, not a population: "breast cancer and number of children"
# or a relation: "women with children", "mothers whose children ..."
_CHILDREN_AS_COVARIATE = re.compile(r"\b(?:number|no\.?|numbers) of (?:living )?children|children ever born|\bparity\b|"
                                    r"\b(?:women|mothers?|parents?|couples?|families|men|fathers?) (?:with|of) children|"
                                    r"\bwhose children", re.I)
_CHILD_ONLY_TUMOUR = re.compile(r"neuroblastoma|wilms|retinoblastoma|medulloblastoma|hepatoblastoma", re.I)
_HAEM = re.compile(r"leuk(a)?emia|lymphoma|myeloma|hodgkin|myelodysplas|lymphatic (?:and|cancer|malignan|system|tissue)|"
                   r"h(?:a)?emato(?:poietic|logic)", re.I)
_BREAST = re.compile(r"breast", re.I)
_PARKINSON = re.compile(r"parkinson", re.I)
_MND = re.compile(r"motor neuron|amyotrophic|\bals\b", re.I)
_NEURODEV = re.compile(r"autis|\badhd\b|attention[- ]deficit|intellectual disab|mental retardation|cerebral palsy|"
                       r"neurodevelopment|developmental delay|developmental disorder|psychomotor|motor development|"
                       r"learning disab|\biq\b|intelligence quotient", re.I)
_CHILD_FUNCTION = re.compile(r"cognit|neurobehavio|neuropsycholog|neurotox|neurolog|motor (?:function|development)|"
                             r"(?:cognitive|mental|language|neuro)\s*development|behaviou?r|attention|memory", re.I)
_NEUROPATHY = re.compile(r"neuropath|peripheral nerve|nerve damage", re.I)
_DEMENTIA = re.compile(r"dementia|alzheimer|cognit|mini[- ]mental|\bmmse\b|\bmoca\b|memory", re.I)
_FUNCTION = re.compile(r"nerve conduction|neurobehavio|neuropsycholog|vibration perception|reaction time|"
                       r"neurological (?:function|examination|symptom|disorder|deficit|disease)|motor (?:function|deficit)|postural|"
                       r"tremor|neurodegenerat|neurotox|"
                       # symptoms and signs: not named as a disease, so they sit with measured function
                       r"neurological (?:impairment|abnormalit)|\bataxi|\bgait\b|par(?:a)?esthesi|numbness|epilep|"
                       r"(?:muscle|muscular) weakness", re.I)
# psychiatric, reproductive and endocrine outcomes: out of scope by name (a cancer of these organs is a cancer, and
# outcome_group sees it first). An outcome in neither list is "unclassified", never "out of scope".
_OUT_OF_SCOPE = re.compile(r"depress|anxiety|suicid|psychiatr|schizophren|bipolar|psychosis|mood|stress disorder|"
                           r"infertil|fertility|sperm|semen|abortion|miscarriage|stillbirth|preterm|birth weight|"
                           r"birth defect|congenital|malformation|menstrua|pregnan|gestation|pubert|sex ratio|"
                           r"cryptorchid|hypospadias|anogenital|menarche|menopaus|"
                           r"thyroid|diabet|insulin|obes|hormon|testosterone|oestrogen|estrogen|cortisol|goit|"
                           r"metabolic syndrome|polycystic", re.I)
_BIOMARKER = re.compile(r"micronucle|comet|chromosom|sister[- ]chromatid|cholinesterase|genotoxic|dna damage|"
                        r"cytogenetic", re.I)
_POISONING = re.compile(r"poison|intoxicat", re.I)
# "no history of poisoning", "without any poisoning episode", "non-poisoned" describe people who were not poisoned
# ("excluded", "not included", "were not" after the word: "poisoning cases were excluded", "participants not poisoned")
# The gap between the two words may not hold a negation or a conjunction: "poisoning cases were not excluded" and
# "poisoning patients and controls excluded" do not say that poisoning was absent.
_GAP = r"(?:\s+(?!(?:not|no|nor|and|or|but)\b)\w+){0,3}?"
_NOT_POISONED = re.compile(
    r"\b(?:no|not|without|never|non|excluding|excluded|free of|absence of)\b[\s-]+(?:(?!(?:not|no|and|or|but)\b)\w+\s+){0,3}?"
    r"(?:poison|intoxicat)\w*|"
    r"(?:poison|intoxicat)\w*" + _GAP + r"\s+(?:(?:were|was|are|is|been|being|also|all)\s+)*"
    r"(?:excluded|not included|not eligible|not enrolled|not recruited|ruled out|absent|not studied|omitted)", re.I)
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
                       "estimate", "ci_low", "ci_high", "direction", "direction_rule", "notes"]
# Which rule decided `direction` on a row (docs/prompts/extract.md): the confidence interval where one is printed, else the
# authors' stated significance; `not_applicable` where there is no finding (`not_reported`) or the row pools opposite findings
# (`mixed`). Recorded on every association row so that a reader can see what decided it.
DIRECTION_RULES = ("interval", "authors", "not_applicable")
EXTRACT_COLUMNS = ["paper", "row_type"] + PAPER_COLUMNS + ASSOCIATION_COLUMNS

_REPORT_RANK = {"full_paper": 0, "preprint": 1, "short_report": 2, "conference_abstract": 3}
_FULLTEXT_RANK = {"full": 0, "abstract_only": 1}
_KEY_DOMAINS = ("confounding", "exposure", "outcome")
_RATINGS = {"definitely_low": 0, "probably_low": 1, "probably_high": 2, "definitely_high": 3}


def _blank(value) -> bool:
    """None, NaN, an empty or whitespace string, or the words "nan", "none" and "unclear"."""
    return value is None or bool(pd.isna(value)) or str(value).strip().lower() in ("", "nan", "none", "unclear")


def _norm(text):
    return "" if _blank(text) else " ".join(str(text).split()).lower()


def direction_rule_problem(row: dict) -> str | None:
    """Why an association row's `direction_rule` is not consistent with its `direction` and interval, or None if it is.

    `interval` needs both ends of a printed interval, `authors` needs none (an interval that exists always decides, so a row
    that has one cannot say `authors`), and `not_applicable` goes with `not_reported` and `mixed` and with nothing else."""
    rule = str(row.get("direction_rule") or "").strip()
    direction = str(row.get("direction") or "").strip()
    if rule not in DIRECTION_RULES:
        return f"direction_rule must be one of {DIRECTION_RULES}, not {rule!r}"
    low, high = (not _blank(row.get("ci_low"))), (not _blank(row.get("ci_high")))
    if low != high:
        return "ci_low and ci_high must both be given or both empty"
    if (direction in ("not_reported", "mixed")) != (rule == "not_applicable"):
        return "direction_rule is not_applicable exactly when direction is not_reported or mixed"
    if rule == "interval" and not low:
        return "direction_rule is interval but no confidence interval is given"
    if rule == "authors" and low:
        return "an interval is given, so the interval decides: direction_rule is interval, not authors"
    return None


def outcome_group(text: str) -> str | None:
    """The outcome group of an outcome as written, or None when it is not one of the ten groups (psychiatric,
    reproductive, endocrine and biomarker outcomes among them). Childhood cancer comes before the site groups, and
    haematological before breast before other solid sites; Parkinson and motor neurone disease come before the
    general neurodevelopmental and cognitive groups, neuropathy before objective function."""
    text = "" if _blank(text) else str(text)
    child = _CHILD.search(_CHILDREN_AS_COVARIATE.sub(" ", text))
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
    if not isinstance(value, bool) and _blank(value) and not required:
        return False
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


def poisoning_phrase(exposure: str, outcome: str) -> str:
    """The words the poisoning rule matched, with a little context, so that whoever settles the record can see them
    ("" when the rule matched nothing). A sequelae word that tipped the code is named after the phrase."""
    text = " ".join(_NOT_POISONED.sub(" ", f"{exposure}; {outcome}").split())
    hit = _POISONING.search(text)
    if not hit:
        return ""
    phrase = text[max(0, hit.start() - 40):hit.end() + 40].strip()
    late = _SEQUELAE.search(text)
    return phrase + (f" | sequelae word: {late.group(0)!r}" if late else "")


def _abstract_only(study: dict) -> bool:
    return str(study.get("fulltext_status", "")).strip().lower() == "abstract_only"


def _comparison_unknown(value) -> bool:
    return _blank(value) or str(value).strip().lower() in ("not stated", "not_stated")


def eligible(study: dict) -> tuple[bool, str, str | None]:
    """(keep, reason_code, layer): Indian human studies of repeated or chronic pesticide exposure with a comparison and
    an in-scope outcome. layer is "main" (disease or measured function; wins when a study has both kinds of outcome) or
    "biomarker" (genotoxicity or cholinesterase only), and None for an exclusion. Poisoning, acute or as survivors'
    sequelae, is out; people with repeated occupational exposure are in, whenever they were tested. Language is not
    read.

    Three codes keep the study and send it to adjudication, because the rule cannot tell: `outcome_unclassified` (the
    outcome is blank or matches neither an in-scope group nor the named psychiatric, reproductive and endocrine list;
    layer None), `india_separability_unclear` (a multi-country paper with no answer on separable Indian results) and
    `comparison_not_stated` (an abstract-only paper that is silent about a comparison group). Only outcomes named as out
    of scope are excluded as `out_of_scope_outcome`. The poisoning codes returned here are the rule's provisional
    verdict: `screen` turns them into an adjudication, and no poisoning exclusion is final without one."""
    missing = [k for k in REQUIRED if k not in study]
    if missing:
        raise ValueError(f"study lacks fields {missing}")
    if study["design"] not in DESIGNS:
        raise ValueError(f"design must be one of {DESIGNS}, not {study['design']!r}")
    if _flag(study, "diaspora", required=False):
        return False, "diaspora", None
    if not _flag(study, "india"):
        return False, "not_india", None
    pending = None  # a question for adjudication: the study is kept, never dropped for what was not read
    if _flag(study, "multi_country", required=False):
        if _blank(study.get("india_separable")):
            pending = "india_separability_unclear"
        elif not _flag(study, "india_separable"):
            return False, "india_not_separable", None
    if not _flag(study, "human"):
        return False, "animal_or_in_vitro", None
    if _flag(study, "review"):
        return False, "review", None
    poisoning = _poisoning(str(study["exposure"]), str(study["outcome"]))
    if poisoning:
        return False, poisoning, None
    outcome = study["outcome"]
    layer = None
    if not _blank(outcome) and outcome_group(outcome):
        layer = "main"
    elif not _blank(outcome) and _BIOMARKER.search(str(outcome)):
        layer = "biomarker"
    elif not _blank(outcome) and _OUT_OF_SCOPE.search(str(outcome)):
        return False, "out_of_scope_outcome", None
    else:
        pending = pending or "outcome_unclassified"  # not recognised or not given: not the same as out of scope
    if study["design"] in ("case_report", "case_series"):
        return False, "no_comparison", None
    if study["design"] not in _COMPARISON_BUILT_IN:
        if _comparison_unknown(study["comparison"]) and _abstract_only(study):
            pending = pending or "comparison_not_stated"  # an abstract silent about controls is not a "no"
        elif not _flag(study, "comparison"):
            return False, "no_comparison", None
    return True, pending or "include", layer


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


# Routing codes: the study is kept and goes to adjudication. Included studies are counted by reason == "include" only.
ROUTING_CODES = ("outcome_unclassified", "india_separability_unclear", "comparison_not_stated", "poisoning_to_adjudicate")
POISONING_CODES = ("acute_poisoning", "poisoning_sequelae")
BIOMARKER_GROUPS = ("genotoxicity", "cholinesterase")


def record_layer(group: str) -> str:
    """The layer of one association record, from its outcome group: genotoxicity and cholinesterase are the biomarker
    layer, everything else the main layer. A study with both kinds of outcome therefore has records in both layers."""
    return "biomarker" if group in BIOMARKER_GROUPS else "main"


def screen(study: dict) -> dict:
    """The screening layer: `eligible` plus what the rest of the pipeline needs on the record.

    Keys: keep, reason, layer, adjudicate, provisional_reason, matched_phrase, also_biomarker.
    - A poisoning exclusion by the rule is never final: keep is True, reason is `poisoning_to_adjudicate`, the rule's
      code is in provisional_reason and the words it matched are in matched_phrase. A paper on "chronic pesticide
      poisoning" in sprayers, or on long-term outcomes in a chronically exposed group, can only be settled by reading it.
    - adjudicate is True for every routing code, and False for an include and for an exclusion the rule can make.
    - also_biomarker is True for a main-layer study that also reports a genotoxicity or cholinesterase outcome: both are
      extracted, the study sits in the main layer, and its biomarker records count in the biomarker layer."""
    keep, reason, layer = eligible(study)
    provisional, phrase = "", ""
    if reason in POISONING_CODES:
        provisional, phrase = reason, poisoning_phrase(str(study["exposure"]), str(study["outcome"]))
        keep, reason = True, "poisoning_to_adjudicate"
    outcome = study["outcome"]
    also = layer == "main" and not _blank(outcome) and bool(_BIOMARKER.search(str(outcome)))
    return {"keep": keep, "reason": reason, "layer": layer, "adjudicate": reason in ROUTING_CODES,
            "provisional_reason": provisional, "matched_phrase": phrase, "also_biomarker": also}
