"""Search strings for the evidence map, filled from data/search/evidence_map.yaml (adapted from study 31)."""
import re

import yaml

QUERY_KEYS = ("main_pubmed", "main_europepmc", "biomarker_pubmed", "biomarker_europepmc")
_BLOCK = re.compile(r"\{(\w+):(tiab|epmc)\}")


def _term(text):
    """A term as it enters a query: a phrase (space or hyphen) is quoted; a wildcard inside a phrase is refused."""
    if " " in text and "*" in text:
        raise ValueError(f"wildcard inside a phrase is ignored by PubMed: {text!r}")
    return f'"{text}"' if " " in text or "-" in text else text


def build_queries(yaml_path):
    """The four searches by key, plus `handsearch_targets` (the Indian journals checked by hand, a list of dicts with
    journal, issn_print, issn_online and issn_source). {block:tiab} becomes PubMed title/abstract terms and
    {block:epmc} Europe PMC TITLE_ABS terms. Nothing is sent."""
    with open(yaml_path, encoding="utf-8") as handle:
        spec = yaml.safe_load(handle)

    def group(match):
        name, form = match[1], match[2]
        terms = [_term(str(t)) for t in spec[name]]
        return " OR ".join(t + "[tiab]" for t in terms) if form == "tiab" else " OR ".join(
            "TITLE_ABS:" + t for t in terms)

    out = {key: _BLOCK.sub(group, spec[key]) for key in QUERY_KEYS}
    out["handsearch_targets"] = [dict(t) for t in spec["handsearch_targets"]]
    return out
