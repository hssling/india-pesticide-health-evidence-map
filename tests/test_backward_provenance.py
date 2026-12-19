"""Phase 2, Task 19, part A: the backward arm's fetch-and-prefilter step is in the repository (src/14g_backward_provenance.py).

WHICH OF THESE RUN ON A CLEAN CHECKOUT. Every test that builds its own world in tmp_path runs there: all but two. The exceptions,
`test_the_rebuild_reproduces_the_committed_candidates_file` and `test_the_shipped_rule_drops_none_of_the_129_included_papers`, read data_raw/ (git-ignored) and SKIP on a clean checkout: they do not protect CI. The published ablation and country figures are pinned on a clean checkout by tests/test_prefilter_figures_pinned.py.
The topical rule was NOT recovered: the shipped one is the registered vocabulary, unedited, and disagrees with the record on 90 rows; the replay test pins how far it agrees (1,967 of 2,057). The top-up (part B)
is tested in tests/test_backward_topup.py, which also uses this file's fixtures."""
import importlib
from pathlib import Path

import pandas as pd
import pytest

from pem.evidence import EXTRACT_COLUMNS

prov = importlib.import_module("14g_backward_provenance")
arm = importlib.import_module("14_backward_arm")
ROOT = Path(__file__).resolve().parents[1]
BACK = ROOT / "data_raw" / "backward"
NEEDS_DATA_RAW = pytest.mark.skipif(not (BACK / "candidates.csv").exists() or not (BACK / "candidate_abstracts.jsonl").exists(),
                                    reason="data_raw/ is git-ignored: absent from a clean checkout, so this test does not run in CI")


# --- fixtures -------------------------------------------------------------------------------------------------------------------------------
def _row(paper, row_type, **given):
    row = {c: "" for c in EXTRACT_COLUMNS}
    row.update(paper=paper, row_type=row_type, **given)
    return row


def _paper(paper, eligibility):
    return _row(paper, "paper", eligibility=eligibility, reason="" if eligibility == "include" else "review", population=f"{paper} population")


def _write(path, rows, columns=EXTRACT_COLUMNS):
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=columns).to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


POOL = ["key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources"]
REFS = ["source_key", "ref_id", "pmid", "doi", "year", "type", "countries", "india_signal", "title"]


def _pool_row(key, pmid="", doi="", title="", year="2000", pmcid=""):
    return [key, pmid, doi, title, year, "", "", pmcid, "article", "pubmed"]


def _world(tmp_path):
    """pmid:1 and pmid:4 are included by adjudication (pmid:4 only through the re-read), pmid:2 is excluded, pmid:3 is included by the readers' AGREEMENT
    and is in no adjudication file."""
    root = tmp_path / "repo"
    _write(root / "data_raw" / "extraction" / "adjudication" / "returned" / "adj_rows.csv",
           [_paper("pmid:1", "include"), _paper("pmid:2", "exclude"), _paper("pmid:4", "exclude")])
    _write(root / "data_raw" / "extraction" / "reread" / "adjudication" / "reread_adj_rows.csv", [_paper("pmid:4", "include")])
    _write(root / "data" / "extraction" / "agreed.csv", [_paper("pmid:3", "include")])
    _write(root / "data" / "extraction" / "manifest.csv", [["pmid:1"], ["pmid:2"], ["pmid:3"], ["pmid:4"]], ["key"])
    _write(root / "data" / "search" / "records.csv",
           [_pool_row("pmid:1", "1"), _pool_row("pmid:2", "2"), _pool_row("pmid:3", "3"), _pool_row("pmid:4", "4"),
            _pool_row("pmid:50", "50", "10.5/inpool", "Already in the registered pool"),
            _pool_row("title:nobodyknowsme:1990", "", "", "Nobody knows me", "1990")], POOL)
    _write(root / "data" / "search" / "records_backward.csv",
           [["pmid:60", "60", "10.6/inarm", "Already in the arm", "1999", "", "", "", "article", "backward"]], POOL)
    _write(root / "data_raw" / "backward" / "refs_included.csv", [["pmid:1", "https://openalex.org/W100", "", "", "", "", "", "", ""]], REFS)
    _write(root / "data_raw" / "backward" / "refs_reviews.csv", [], REFS)
    (root / "outputs").mkdir(parents=True)
    return root


def _work(wid, title, countries=("IN",), abstract=None, pmid=None, doi=None, year=2001, refs=()):
    index = {w: [i] for i, w in enumerate(abstract.split())} if abstract else None
    return {"id": f"https://openalex.org/{wid}", "ids": {"pmid": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}"} if pmid else {},
            "doi": f"https://doi.org/{doi}" if doi else None, "title": title, "publication_year": year, "type": "article",
            "authorships": [{"countries": [c], "institutions": [{"country_code": c}]} for c in countries],
            "abstract_inverted_index": index, "referenced_works": [f"https://openalex.org/{r}" for r in refs]}


def _getter(answers):
    calls = []

    def get(url):
        calls.append(url)
        for part, answer in answers.items():
            if part in url:
                return answer
        return None
    get.calls = calls
    return get


# --- A1: the included set is read over BOTH routes -----------------------------------------------------------------------------------------
def test_the_candidate_set_is_rebuilt_from_the_included_set(tmp_path):
    root = _world(tmp_path)
    included = prov.load_included(root)
    both = prov.source_papers(included)
    assert both == ["pmid:1", "pmid:3", "pmid:4"], "pmid:3 is in no adjudication file; pmid:4 is included only by the re-read"
    assert prov.source_papers(included, "agreed") == ["pmid:3"]
    assert prov.source_papers(included, "adjudicated") == ["pmid:1", "pmid:4"], "the adjudication route alone misses the agreed paper"
    get = _getter({})
    prov.topup(root, get, route=None, pubmed=lambda ids: {}, write=False)
    asked = [u for u in get.calls if "/pmid:" in u]
    assert any("/pmid:3?" in u for u in asked) and any("/pmid:1?" in u for u in asked) and any("/pmid:4?" in u for u in asked)
    assert not any("/pmid:2?" in u for u in asked), "an excluded paper is not a source"


# --- A1: the country filter ----------------------------------------------------------------------------------------------------------------
def test_the_country_filter_keeps_india_and_no_affiliation_and_drops_foreign():
    assert prov.india_signal("IN", "x") == "india" and prov.india_signal("IN;US", "x") == "india"
    assert prov.india_signal("", "Cancer in rural India") == "india", "an affiliation-less title that names India is Indian"
    assert prov.india_signal("US;GB", "Indian children") == "india", "the title names India even though every affiliation is foreign"
    assert prov.india_signal("", "x") == "no_affiliation"
    assert prov.india_signal("US;GB", "x") == "foreign"
    assert prov.india_signal("", "", has_metadata=False) == "no_metadata"
    assert [prov.keep_country(s) for s in ("india", "no_affiliation", "no_metadata", "foreign")] == [True, True, True, False]
    refs = pd.DataFrame([["W1", "", "", "2000", "article", "IN", "india", "a"], ["W2", "", "", "2000", "article", "US", "foreign", "b"],
                         ["W3", "", "", "2000", "article", "", "no_affiliation", "c"]],
                        columns=["ref_id", "pmid", "doi", "year", "type", "countries", "india_signal", "title"])
    candidates, counts = prov.to_candidates(refs, pd.DataFrame(columns=POOL), {})
    assert sorted(candidates["ref_id"]) == ["W1", "W3"] and counts["country_foreign"] == 1 and counts["after_country_filter"] == 2


# --- A1: the topical filter ----------------------------------------------------------------------------------------------------------------
def test_the_topical_filter_reads_title_AND_abstract():
    # the title names neither a pesticide nor an outcome; the abstract names both: KEPT (a title-only filter dropped 6 of 122 known-included papers)
    title = "Simple radioactive assay for the estimation of breaks"
    abstract = "Workers exposed to organophosphate insecticides were studied for DNA damage and cancer risk."
    assert prov.topical_verdict(title, abstract) == prov.KEEP_TOPICAL
    assert prov.topical_verdict(title, "A study of road traffic in a city.") == prov.DROP
    # and the title counts too: a term in the title alone is enough when the abstract is silent
    assert prov.topical_verdict("Endosulfan and cancer in Kasaragod", "An abstract about nothing in particular.") == prov.KEEP_TOPICAL
    # a word is matched as a word: `stem*` is a prefix, any other term is whole-word
    assert prov.topical_verdict("Pesticides in soil", "x y z") == prov.KEEP_TOPICAL
    assert prov.topical_verdict("A DDTX analogue", "x y z") == prov.DROP


def test_a_record_with_no_abstract_is_kept_not_dropped():
    for empty in ("", "   ", None):
        assert prov.topical_verdict("An unrelated title about bridges", empty) == prov.KEEP_NO_ABSTRACT
    refs = pd.DataFrame([["W1", "", "", "2000", "article", "IN", "india", "An unrelated title about bridges"]],
                        columns=["ref_id", "pmid", "doi", "year", "type", "countries", "india_signal", "title"])
    candidates, counts = prov.to_candidates(refs, pd.DataFrame(columns=POOL), {})
    assert list(candidates["topical"]) == ["keep_no_abstract"] and list(candidates["abstract_source"]) == [""] and counts["to_screen"] == 1


def _deposited_yaml():
    """The registered search vocabulary as deposited at tag v0.1.0 (`git show`), parsed; None when git or the tag is unavailable. A `git show` that
    fails for any OTHER reason (the tag is reachable but the file is not in it, a broken call) raises: only an unreachable tag is a reason to stand
    down, and only outside CI (see `test_the_vocabulary_equals_the_deposited_one_not_the_working_tree_file`)."""
    import subprocess
    import yaml
    try:
        if subprocess.run(["git", "rev-parse", "--verify", "--quiet", "v0.1.0^{commit}"], cwd=ROOT, capture_output=True, check=False).returncode != 0:
            return None
        shown = subprocess.run(["git", "show", "v0.1.0:data/search/evidence_map.yaml"], cwd=ROOT, capture_output=True, check=False)
    except FileNotFoundError:
        return None
    assert shown.returncode == 0, f"the tag is reachable but `git show v0.1.0:data/search/evidence_map.yaml` failed: {shown.stderr.decode()[:200]}"
    return yaml.safe_load(shown.stdout.decode("utf-8"))


def test_the_shipped_vocabulary_is_the_registered_one_unedited():
    # F-1: a fitted variant (remove atrazine, carcinogen*, ...; add agricultur*, farm*) was tried and REJECTED. These checks do not need git: they pin
    # named terms, so they run on every checkout.
    terms = prov.topical_terms()
    for kept in ("atrazine", "carcinogen*", "neonicotinoid*", "neurobehavio*", "nerve conduction"):
        assert kept in terms, f"{kept} is a registered term and must not be edited out of the rule"
    assert "agricultur*" not in terms and "farm*" not in terms, "no term was added to fit the committed verdicts"
    assert "imidacloprid" not in terms, "the 272 molecule names are not part of the rule"
    assert prov.topical_verdict("Atrazine in water", "plain text here") == prov.KEEP_TOPICAL
    assert prov.topical_verdict("A study", "Evidence on carcinogenic risk") == prov.KEEP_TOPICAL, "carcinogen* is a word-initial stem"


def test_the_vocabulary_equals_the_deposited_one_not_the_working_tree_file():
    # compared with `git show v0.1.0:data/search/evidence_map.yaml`, so the test pins the DEPOSIT and not whatever is on disk (they are identical
    # today, which is when to fix it). Where the tag is unreachable it SKIPS and protects nothing, EXCEPT when the CI environment variable is set:
    # there it FAILS, because a guard that stands down in the one environment meant to enforce it is a hollow guard wearing a skip marker.
    import os
    spec = _deposited_yaml()
    if spec is None:
        if os.environ.get("CI"):
            pytest.fail("CI is set but tag v0.1.0 is not reachable: the workflow must fetch tags; the deposit comparison cannot stand down here")
        pytest.skip("tag v0.1.0 is not reachable here (a shallow clone, or no git): the deposit is not checked")
    deposited = [str(t) for group in ("pesticides", "cancers", "neurological", "biomarkers") for t in spec[group]]
    assert prov.topical_terms() == deposited


# --- A1: reading an OpenAlex work ----------------------------------------------------------------------------------------------------------
def test_a_work_is_read_into_the_committed_schema():
    parsed = prov.parse_work(_work("W9", " A title ", ("US", "IN", "GB"), "word two three", pmid="123", doi="10.1/x", year=1999))
    assert (parsed["ref_id"], parsed["pmid"], parsed["doi"], parsed["year"], parsed["type"]) == ("https://openalex.org/W9", "123", "https://doi.org/10.1/x", "1999", "article")
    assert parsed["countries"] == "GB;IN;US" and parsed["title"] == "A title" and parsed["abstract"] == "word two three" and parsed["has_metadata"]
    # an author-level country with no institution is NOT an affiliation: the work has none, so it is carried forward (3 of the top-up's 130)
    bare = _work("W8", "Paraquat and Parkinson's disease", ("CA",))
    bare["authorships"] = [{"countries": ["CA"], "institutions": []}]
    assert prov.parse_work(bare)["countries"] == ""
    missing = prov.parse_work(None, "https://openalex.org/W5")
    assert missing["ref_id"] == "https://openalex.org/W5" and not missing["has_metadata"]
    assert prov.india_signal(missing["countries"], missing["title"], missing["has_metadata"]) == "no_metadata"


# --- A: real-data tests (SKIP on a clean checkout) ----------------------------------------------------------------------------------------
@NEEDS_DATA_RAW
def test_the_rebuild_reproduces_the_committed_candidates_file():
    """SKIPS on a clean checkout (needs data_raw/): it does not protect CI. The country and pool steps reproduce the committed file EXACTLY; the
    topical step (the registered vocabulary, unedited, as an OR) does NOT: it agrees for 1,967 of 2,057 rows and disagrees for 90. The test pins both,
    so a change to either shows."""
    rebuilt, committed, cmp = prov.replay(ROOT)
    assert (cmp["rebuilt"], cmp["committed"], cmp["only_rebuilt"], cmp["only_committed"]) == (2057, 2057, 0, 0), "the same 2,057 references"
    assert cmp["column_differences"] == {c: 0 for c in ("pmid", "doi", "year", "type", "countries", "india_signal", "abstract_source", "title")}
    assert cmp["topical_agree"] == 1967 and len(cmp["topical_disagree"]) == 90
    # the 473 untestable rows agree exactly: there is no vocabulary in that rule
    joined = rebuilt.merge(committed, on="ref_id", suffixes=("", "_c"))
    untestable = joined[joined["topical_c"] == "keep_no_abstract"]
    assert len(untestable) == 473 and (untestable["topical"] == "keep_no_abstract").all()
    # the disagreements run both ways: 41 the rule drops that the record kept, 49 the rule keeps that the record dropped
    off = cmp["topical_disagree"]
    assert set(zip(off["topical"], off["topical_committed"])) == {("keep_topical", "drop_not_topical"), ("drop_not_topical", "keep_topical")}
    assert ((off["topical"] == "keep_topical").sum(), (off["topical"] == "drop_not_topical").sum()) == (49, 41)
    # the rebuilt totals differ from the record's (1,219 / 473 / 365 against 1,211 / 473 / 373), as 90 differing verdicts must
    assert rebuilt["topical"].value_counts().to_dict() == {"keep_topical": 1219, "keep_no_abstract": 473, "drop_not_topical": 365}


def test_the_committed_list_of_the_ninety_disagreements_is_the_list_replay_writes():
    """Tracked file only: runs on a clean checkout. The list is titles and verdicts, so a reader can interpret each of the 90."""
    off = pd.read_csv(ROOT / "outputs" / "backward_topical_disagreements.csv", dtype=str, keep_default_na=False)
    assert list(off.columns) == ["ref_id", "title", "rule_verdict", "committed_verdict"]
    assert len(off) == 90 and not off["ref_id"].duplicated().any()
    assert set(zip(off["rule_verdict"], off["committed_verdict"])) == {("keep_topical", "drop_not_topical"), ("drop_not_topical", "keep_topical")}
    assert (off["rule_verdict"] == "keep_topical").sum() == 49 and (off["rule_verdict"] == "drop_not_topical").sum() == 41


@pytest.mark.skipif(not (ROOT / "data_raw" / "screening" / "batches" / "pass1").exists() or not (ROOT / "data_raw" / "extraction").exists(),
                    reason="data_raw/ is git-ignored: absent from a clean checkout, so this test does not run in CI")
def test_the_shipped_rule_drops_none_of_the_129_included_papers():
    """SKIPS on a clean checkout, where tests/test_prefilter_figures_pinned.py pins the same numbers (document <-> committed outputs/backward_topical_ablation.csv)
    and this test is the recomputation behind them. The one reproducible figure for the prefilter's recall (DEV-14, DEV-15), and a weak one: low power and partly circular
    (the 129 were found by searches built on the same vocabulary), insensitive to removing three of the four term groups, and near-guaranteed by the
    rule's permissiveness. It is the only measurement there is, and it does not validate the filter."""
    import glob
    import re
    from measured_on_129 import with_left
    included = with_left(prov.source_papers(prov.load_included(ROOT)))          # the 129 DEV-14 and DEV-15 measured: the two the targeted round excluded are put back
    index = pd.read_csv(ROOT / "data" / "screening" / "batch_index.csv", dtype=str, keep_default_na=False)
    key_of = dict(zip(index.loc[index["pass"] == "1", "batch_id"], index.loc[index["pass"] == "1", "key"]))
    stored = {}
    for path in sorted(glob.glob(str(ROOT / "data_raw" / "screening" / "batches" / "pass1" / "*.txt"))):
        for m in re.finditer(r"### (R\d+)\nT: ([^\n]*)\nA: (.*?)(?=\n### R|\Z)", Path(path).read_text(encoding="utf-8"), re.S):
            stored[key_of[m[1]]] = (m[2], "" if m[3].strip() == "(no abstract)" else m[3])
    assert len(included) == 129 and all(p in stored for p in included), "every included paper has a stored title and abstract"
    verdicts = [prov.topical_verdict(*stored[p]) for p in included]
    assert verdicts.count(prov.DROP) == 0
    assert verdicts.count(prov.KEEP_NO_ABSTRACT) == 2 and verdicts.count(prov.KEEP_TOPICAL) == 127, "127 tested on an abstract, 2 kept untested"
    # ... and HOW LITTLE that 0 says: removing any one of three of the four term groups still gives 0, and the cancer group alone drops 88. The figure is
    # insensitive to losing the pesticide, neurological or biomarker group, and the rule's permissiveness makes a 0 near-guaranteed (it keeps 1,219 of
    # 1,584 testable candidates). The named-term tests and the deposit comparison, not this figure, guard the vocabulary.
    import yaml
    with open(ROOT / "data" / "search" / "evidence_map.yaml", encoding="utf-8") as handle:
        spec = yaml.safe_load(handle)
    groups = ("pesticides", "cancers", "neurological", "biomarkers")

    def dropped(use):
        pattern = prov.topical_pattern([str(t) for g in use for t in spec[g]])
        return sum(1 for p in included if stored[p][1].strip() and not pattern.search(f"{stored[p][0]} {stored[p][1]}"))

    assert {g: dropped([x for x in groups if x != g]) for g in groups} == {"pesticides": 0, "cancers": 2, "neurological": 0, "biomarkers": 0}
    assert {g: dropped([g]) for g in groups} == {"pesticides": 2, "cancers": 88, "neurological": 93, "biomarkers": 52}
