import re
from pathlib import Path

import pytest

import pem.fetch
from pem.queries import build_queries

YAML = Path(__file__).resolve().parents[1] / "data" / "search" / "evidence_map.yaml"
KEYS = ["main_pubmed", "main_europepmc", "biomarker_pubmed", "biomarker_europepmc"]
PESTICIDE = ["pesticide", "insecticide", "herbicide", "fungicide", "organochlorine", "organophosph", "carbamate",
             "pyrethroid"]
STATES = ["andhra pradesh", "bihar", "kerala", "punjab", "tamil nadu", "uttar pradesh", "west bengal", "maharashtra",
          "delhi", "jammu", "ladakh", "puducherry", "andaman"]
MAIN_OUTCOMES = ["cancer", "neoplasm", "leukaemia", "lymphoma", "parkinson", "dementia", "alzheimer", "motor neuron",
                 "neuropath", "neurodevelopment", "autis", "adhd", "cogniti", "nerve conduction", "neurodegenerat",
                 "tremor", "mental retardation", "cerebral palsy", "psychomotor", "hodgkin", "mesothelioma", "neurotoxic"]
BIOMARKERS = ["micronucle", "comet", "chromosomal aberration", "sister chromatid", "cholinesterase"]
JOURNALS = ["Indian Journal of Occupational and Environmental Medicine", "Indian Journal of Medical Research",
            "Indian Journal of Community Medicine", "Asian Pacific Journal of Cancer Prevention", "Neurology India"]


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("no query may be sent in Phase 1")
    monkeypatch.setattr(pem.fetch, "http_get", refuse)


@pytest.fixture(scope="module")
def built():
    return build_queries(YAML)


@pytest.fixture(scope="module")
def queries(built):
    return {k: built[k] for k in KEYS}


def test_four_queries_and_the_hand_search_list(built):
    assert sorted(built) == sorted(KEYS + ["handsearch_targets"])


def test_every_query_has_the_pesticide_block_and_the_india_block(queries):
    for key, query in queries.items():
        low = query.lower()
        for term in PESTICIDE + STATES + ["india", "indian"]:
            assert term in low, (key, term)
    assert '"Pesticides"[Mesh]' in queries["main_pubmed"] and '"Pesticides"[Mesh]' in queries["biomarker_pubmed"]
    assert 'MESH:"Pesticides"' in queries["main_europepmc"] and 'MESH:"Pesticides"' in queries["biomarker_europepmc"]


def test_main_queries_name_the_outcomes_and_not_the_biomarkers(queries):
    for key in ("main_pubmed", "main_europepmc"):
        low = queries[key].lower()
        for term in MAIN_OUTCOMES:
            assert term in low, (key, term)
        for term in BIOMARKERS[:4]:
            assert term not in low, (key, term)  # the layers stay separable


def test_biomarker_queries_name_the_markers_and_not_the_disease_outcomes(queries):
    for key in ("biomarker_pubmed", "biomarker_europepmc"):
        low = queries[key].lower()
        for term in BIOMARKERS:
            assert term in low, (key, term)
        for term in ("parkinson", "dementia", "leukaemia", "autism"):
            assert term not in low, (key, term)


def test_poisoning_and_suicide_are_never_search_terms(queries):
    for key, query in queries.items():
        assert not re.search(r"suicid|poison", query, re.I), key


def test_no_language_filter(queries):
    for key, query in queries.items():
        assert not re.search(r"\[la\]|\[lang\]|LANG:|language|english", query, re.I), key


def test_pubmed_uses_tiab_and_europepmc_uses_title_abs(queries):
    for key in ("main_pubmed", "biomarker_pubmed"):
        assert "[tiab]" in queries[key] and "TITLE_ABS:" not in queries[key], key
    for key in ("main_europepmc", "biomarker_europepmc"):
        assert "TITLE_ABS:" in queries[key] and "[tiab]" not in queries[key], key
        assert "AFF:India" in queries[key]


def test_no_unfilled_placeholder_and_balanced_brackets(queries):
    for key, query in queries.items():
        assert "{" not in query and "}" not in query, key
        assert query.count("(") == query.count(")"), key


def test_no_wildcard_inside_a_quoted_phrase(queries):
    # PubMed ignores a wildcard in a phrase, so a phrase with one would silently search the wrong thing
    for key, query in queries.items():
        assert query.count('"') % 2 == 0, key
        assert not [p for p in re.findall(r'"([^"]*)"', query) if "*" in p], key


def test_a_wildcard_phrase_in_the_term_list_is_refused(tmp_path):
    spec = tmp_path / "spec.yaml"
    spec.write_text("pesticides: ['motor neuron*']\nmain_pubmed: '{pesticides:tiab}'\nmain_europepmc: '{pesticides:epmc}'\n"
                    "biomarker_pubmed: '{pesticides:tiab}'\nbiomarker_europepmc: '{pesticides:epmc}'\n"
                    "handsearch_targets: []\n", encoding="utf-8")
    with pytest.raises(ValueError, match="wildcard"):
        build_queries(spec)


def _issn_valid(issn):
    digits = issn.replace("-", "")
    total = sum((8 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(digits))
    return bool(re.fullmatch(r"\d{4}-\d{3}[\dX]", issn)) and total % 11 == 0


def test_hand_search_targets_are_the_five_journals_with_checked_issns(built):
    targets = built["handsearch_targets"]
    assert [t["journal"] for t in targets] == JOURNALS
    for t in targets:
        assert _issn_valid(t["issn_print"]), t
        assert t["issn_online"] == "" or _issn_valid(t["issn_online"]), t
        assert t["issn_source"].strip(), t   # where each ISSN was read is recorded, never left implicit
    assert len({t["issn_print"] for t in targets}) == 5


def test_hand_search_issns_are_the_ones_read_from_the_sources(built):
    got = {t["journal"]: (t["issn_print"], t["issn_online"]) for t in built["handsearch_targets"]}
    assert got["Indian Journal of Medical Research"] == ("0971-5916", "2839-7185")
    assert got["Asian Pacific Journal of Cancer Prevention"] == ("1513-7368", "2476-762X")
    assert got["Indian Journal of Occupational and Environmental Medicine"] == ("0973-2284", "1998-3670")
    assert got["Indian Journal of Community Medicine"] == ("0970-0218", "1998-3581")
    assert got["Neurology India"] == ("0028-3886", "1998-4022")


# D-1 (final review I-1): a missed plural or site term silently removes an includable study and raises the
# "no Indian study" count, which is the headline direction.
def _spec():
    import yaml
    return yaml.safe_load(YAML.read_text(encoding="utf-8"))


def test_every_single_word_outcome_term_has_a_wildcard_or_a_written_reason():
    spec = _spec()
    reasons = spec["no_wildcard_reason"]
    seen = set()
    for block in ("cancers", "neurological", "biomarkers"):
        for term in map(str, spec[block]):
            if " " in term or "-" in term:
                continue  # a phrase cannot take a wildcard in PubMed, so its variants are listed out
            seen.add(term)
            assert "*" in term or term in reasons, f"{block}: {term!r} has no wildcard and no written reason"
    stale = set(reasons) - seen
    assert not stale, f"a reason for a term that is not in an outcome block: {sorted(stale)}"
    for term, why in reasons.items():
        assert "*" not in term and len(str(why).strip()) > 10, term


def test_the_cancer_and_neuro_terms_the_review_found_missing_are_searched(queries):
    for key in ("main_pubmed", "main_europepmc"):
        q = queries[key]
        for stem in ("leukaemia*", "leukemia*", "sarcoma*", "glioma*", "dementia*", "neuropath*", "polyneuropath*"):
            assert stem in q, (key, stem)


def test_plural_forms_are_reachable_by_the_stems_in_the_query(queries):
    # PubMed [tiab] does no stemming: a plural is found only if a wildcard stem covers it
    q = queries["main_pubmed"]
    stems = {m.rstrip("*").lower() for m in re.findall(r"([\w]+\*)\[tiab\]", q)}
    for word in ("leukaemias", "leukemias", "sarcomas", "gliomas", "dementias", "neuropathies", "polyneuropathies",
                 "tremors", "autistic", "malignancies", "malignant", "neurotoxicity", "cognition"):
        assert any(word.lower().startswith(s) for s in stems), word


# E-1 (final review N-2): the claim is "no Indian study names molecule X", so a paper that names X must be retrieved
# whether or not its abstract also says "pesticide". The molecule arm is checked against the name resolver and the register.
def _molecule_terms():
    return [str(t) for t in _spec()["molecules"]]


def _required_actives():
    import csv
    import pandas as pd
    from pem.linkage import gap_targets
    pinned = Path(__file__).resolve().parents[1] / "data/pinned"
    targets = gap_targets(pd.read_csv(pinned / "pesticide_hazard.csv", dtype=str, keep_default_na=False),
                          pd.read_csv(pinned / "census_pairs.csv", dtype=str, keep_default_na=False))
    tax = list(csv.DictReader(open(Path(__file__).resolve().parents[1] / "data/class_taxonomy.csv", encoding="utf-8")))
    syn = pd.read_csv(pinned / "pesticide_synonyms.csv").dropna(subset=["iso_name"])
    children = {i.lower() for i, p in zip(syn["iso_name"], syn["parent_for_mrl"]) if i.lower() != p.lower()}
    biological = {"cymbopogon", "helicoverpa armigera nucleopolyhedrovirus", "spodoptera litura nucleopolyhedrovirus",
                  "lecanicillium lecanii"}
    classed = {r["active"] for r in tax if r["cls"] != "other"}
    extras = {r["active"] for r in tax if r["register_flag"] == "not_in_register"}
    return (set(targets["active"]) | classed | extras) - children - biological, set(targets["active"]), extras


def test_every_molecule_term_resolves_to_a_molecule_through_the_name_resolver():
    from pem.names import resolve
    unresolved = [t for t in _molecule_terms() if resolve(t).level != "molecule"]
    assert not unresolved, unresolved
    assert len(_molecule_terms()) == len(set(t.casefold() for t in _molecule_terms()))


def test_every_gap_list_target_every_extra_register_molecule_and_every_classed_active_is_searched_by_name():
    from pem.names import resolve
    required, targets, extras = _required_actives()
    pesticide_block = [str(t).rstrip("*") for t in _spec()["pesticides"]]
    reached = {resolve(t).active for t in _molecule_terms() + pesticide_block if resolve(t).level == "molecule"}
    assert len(targets) == 126 and len(extras) == 6
    missing = sorted(required - reached)
    assert not missing, missing


def test_the_molecule_arm_is_in_all_four_queries_and_the_register_names_are_in_the_strings(queries):
    for key, query in queries.items():
        for name in ("carbendazim", "abamectin", "chlorothalonil", "propiconazole", "rotenone", "hexachlorobenzene",
                     "Bavistin", '"chlorpyrifos-methyl"', '"2,4-D acid"'):
            assert name in query, (key, name)


def test_the_new_cancer_terms_and_the_outcome_mesh_headings_are_in_the_main_queries_only(queries, built):
    for key in ("main_pubmed", "main_europepmc"):
        for stem in ("carcinogen*", "retinoblastoma*", "hepatoblastoma*", "astrocytoma*", "meningioma*", "medulloblastoma*"):
            assert stem in queries[key], (key, stem)
    for heading in ("Neoplasms", "Parkinson Disease", "Dementia", "Motor Neuron Disease", "Neurodegenerative Diseases",
                    "Neurodevelopmental Disorders", "Peripheral Nervous System Diseases", "Cognitive Dysfunction"):
        assert f'"{heading}"[Mesh]' in queries["main_pubmed"], heading
        assert f'MESH:"{heading}"' in queries["main_europepmc"], heading
        assert heading not in queries["biomarker_pubmed"] and heading not in queries["biomarker_europepmc"], heading


# G-4 (independent check): spellings the Indian literature uses that the arm lacked. BHC and benzene hexachloride are the older
# Indian organochlorine literature's names for HCH. Each must resolve to the active it spells and sit in all four queries.
G4 = {"copper sulphate": "copper sulfate", "epoxyconazole": "epoxiconazole", "profenophos": "profenofos",
      "thiomethoxam": "thiamethoxam", "decamethrin": "deltamethrin", "BHC": "hch", "benzene hexachloride": "hch"}


def test_the_spellings_added_after_the_independent_check_are_searched_and_resolve(queries):
    from pem.names import resolve
    terms = {str(t).casefold() for t in _spec()["molecules"]} | {str(t).casefold() for t in _spec()["pesticides"]}
    for spelling, active in G4.items():
        assert spelling.casefold() in terms, spelling
        assert resolve(spelling).level == "molecule" and resolve(spelling).active == active, spelling
        for key, query in queries.items():
            assert (f'"{spelling}"' if " " in spelling else spelling) in query, (key, spelling)


# G-1 follow-up, found by the live count: in Europe PMC an unparenthesised `OR MESH:"X"` discards the OR chain before it, so
# the registered main string returned 74 records (1,796 after the fix). In isolation the bare form WIDENS the count (4.56
# million); it narrows only when the discarded chain sits inside a larger AND. Every MESH term of a Europe PMC string is
# therefore wrapped in its own parentheses. The mechanism is pinned by a live test in test_fetch.py (PEM_LIVE=1).
def test_every_europepmc_mesh_term_is_wrapped_in_its_own_parentheses(queries):
    for key in ("main_europepmc", "biomarker_europepmc"):
        q = queries[key]
        assert q.count("MESH:") == len(re.findall(r'OR \(MESH:"[^"]+"\)', q)), key
        assert not re.search(r'(?<!\()MESH:', q), key
    assert queries["main_europepmc"].count("MESH:") == 9 and queries["biomarker_europepmc"].count("MESH:") == 1

