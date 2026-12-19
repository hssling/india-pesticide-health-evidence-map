"""Phase 2, Task 19, part A: the fetch-and-prefilter step of the backward arm, written down so that it can be run and checked.

Run: PYTHONPATH=src python src/14g_backward_provenance.py topup | replay | country | ablation      (NOT with -I, see import_guard; `topup` and `country` need the network)

WHY THIS FILE EXISTS, AND WHAT IT IS NOT. data_raw/backward/candidates.csv, refs_included.csv, refs_reviews.csv and review_relevance.csv were
written by throwaway scripts that were never kept. `14_backward_arm.py` reads candidates.csv and checks it against the pool, but nothing in the
repository could regenerate it, and the rule that computed its `topical` column was lost. THIS SCRIPT WAS WRITTEN AFTER THE ARM WAS BUILT. It is a
RECONSTRUCTION, not the original, and is not a record of how the 2,057 candidates were produced. docs/DEVIATIONS.md (DEV-15) says so.

THE THREE STEPS (the last two are pure functions of their input and are what `replay` re-runs offline):
  1. FETCH. For each included paper, its OpenAlex reference list (`referenced_works`), then each reference not already held, one by one. Only the
     SINGLE-ENTITY routes are used (`works/<id>`, `works/pmid:<PMID>`, `works/pmcid:<PMCID>`, `works/https://doi.org/<DOI>`), one request per
     second: the list route (`works?filter=ids...`) answers HTTP 429 persistently. The user agent is pem.fetch.AGENT, with no contact details.
  2. COUNTRY FILTER (`india_signal`, `keep_country`). A reference is kept if its OpenAlex affiliations name India, or its title names India or
     Indian, or it has no affiliation data at all; it is dropped only when it has affiliations and none is Indian ("foreign"). Verified against
     the committed record: this rule gives the committed `india_signal` for all 13,107 unique references (refs_included + refs_reviews).
  3. TOPICAL FILTER (`topical_verdict`). No abstract to test: `keep_no_abstract` (exact: 473 of 473). Otherwise the title and abstract are searched
     for the registered vocabulary, unedited, as an OR (see the note above `TOPICAL_GROUPS`). THE ORIGINAL RULE WAS NOT RECOVERED: this one disagrees
     with the committed `topical` column for 90 of 2,057 rows (1,967 agree; `replay` lists them). A fitted variant that agreed with 2,029 was tried
     and rejected (DEV-15).

`topup` is the agreed-route top-up (docs/ANALYSIS_PLAN.md lines 130-133 ask for the citations of EVERY included study; the arm was built from the
adjudicated includes only): the included set is read over BOTH routes with the Task 17 code (`pem.rereadmerge`), the papers on the `agreed` route
are fetched, and what is new is written to data_raw/backward/candidates_topup.csv (git-ignored), data/search/records_backward_topup.csv (committed:
no abstracts) and outputs/backward_topup_log.csv. NOTHING IS SCREENED. The top-up records are asserted disjoint from the registered pool AND from the
178-record arm before anything is written.
"""
import importlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
from pathlib import Path

import pandas as pd
import yaml

from import_guard import assert_pem_is_local
from pem import fetch, rereadmerge
from pem.search import parse_pubmed

ROOT = Path(__file__).resolve().parents[1]
OPENALEX = "https://api.openalex.org/works"
SELECT = "id,ids,doi,title,publication_year,type,authorships,abstract_inverted_index,referenced_works"
PAUSE = 1.0  # seconds between OpenAlex requests (single-entity routes)
CANDIDATE_COLUMNS = ["ref_id", "pmid", "doi", "year", "type", "countries", "india_signal", "abstract_source", "topical", "title"]
REFS_COLUMNS = ["source_key", "ref_id", "pmid", "doi", "year", "type", "countries", "india_signal", "title"]
POOL_COLUMNS = ["key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources"]
LOG_COLUMNS = ["stage", "count"]
COUNTRY_CHECK = "outputs/included_country_check.csv"
COUNTRY_COLUMNS = ["paper", "route", "openalex_id", "has_metadata", "countries", "title_names_india", "india_signal", "kept"]
ABLATION = "outputs/backward_topical_ablation.csv"
KEEP_NO_ABSTRACT, KEEP_TOPICAL, DROP = "keep_no_abstract", "keep_topical", "drop_not_topical"

# --- the topical vocabulary -----------------------------------------------------------------------------------------------------------------
# THE SHIPPED RULE IS THE REGISTERED VOCABULARY, UNEDITED, READ AS AN OR. It is the registered search's own vocabulary (data/search/evidence_map.yaml:
# the generic pesticide terms, the cancer terms, the neurological terms and the biomarker terms; NOT the 272 molecule names, which scored lower). A
# term ending in `*` matches a word beginning so; any other term matches as a whole word; case is ignored. A record is topical if its title or
# abstract holds ANY term. The committed verdicts are much closer to an OR than to the "pesticide AND outcome" that docs/DEVIATIONS.md DEV-14(d) says
# (an inference from the counts, not a measurement of the lost rule): the AND reading agrees with 499 of the 1,584 testable verdicts (at most 608 over
# the eight AND variants tried), the OR with 1,494, and 1,044 of the 1,211 keep_topical records name only one of the two classes while 41 name neither.
# THE RECALL OF THIS PREFILTER WAS NEVER MEASURED ON A REPRODUCIBLE SET (DEV-14, "The two prefilters"); the one reproducible figure is that this rule
# drops 0 of the 129 included papers, but that figure is insensitive to removing three of the four term groups and near-guaranteed by the rule's
# permissiveness (it keeps 1,219 of 1,584 testable candidates), and it is partly circular, since those papers were found by searches built on the same
# vocabulary: it does not validate the filter.
#
# IT DISAGREES WITH THE COMMITTED `topical` COLUMN ON 90 OF THE 2,057 ROWS (1,967 agree; the 473 without an abstract are exact). `replay` lists the 90,
# and DEV-15 lists them in the repository's record. The original rule was not recovered and this is not claimed to be it.
#
# A FITTED VARIANT WAS TRIED AND REJECTED (DEV-15). Seven edits chosen by a greedy search on the committed verdicts (remove neonicotinoid*, atrazine,
# carcinogen*, neurobehavio*, nerve conduction; add agricultur*, farm*) agreed with 2,029 of 2,057. It is not shipped: a rule that has to delete
# `atrazine` and `carcinogen*` from the vocabulary of a pesticide-and-cancer map is curve-fitting, not a reconstruction, and applied to new
# references it would drop records this study exists to find. A larger disagreement a reader can interpret beats a smaller one nobody can. The
# vocabulary is therefore NOT edited here, and a test fails if a registered term is removed or a term added.
TOPICAL_GROUPS = ("pesticides", "cancers", "neurological", "biomarkers")


def topical_terms(yaml_path=None):
    """The topical vocabulary: the registered terms of TOPICAL_GROUPS, in the registered order, with no edits."""
    path = Path(yaml_path) if yaml_path else ROOT / "data" / "search" / "evidence_map.yaml"
    with open(path, encoding="utf-8") as handle:
        spec = yaml.safe_load(handle)
    return [str(t) for group in TOPICAL_GROUPS for t in spec[group]]


def topical_pattern(terms):
    """One case-insensitive regex for a term list: `stem*` is a word-initial prefix, any other term a whole word."""
    return re.compile("|".join(r"\b" + re.escape(t[:-1]) if t.endswith("*") else r"\b" + re.escape(t) + r"\b" for t in terms), re.I)


_PATTERN = {}


def topical_verdict(title, abstract, terms=None):
    """`keep_no_abstract` when there is no abstract to test; else `keep_topical` if the title or the abstract holds a vocabulary term, else
    `drop_not_topical`. The title is searched as well as the abstract (the registered vocabulary read as AND on the title alone drops 58 of the 129 included papers; the earlier
    six-of-122 figure for a title-only filter is withdrawn, DEV-14/DEV-15)."""
    if not str(abstract or "").strip():
        return KEEP_NO_ABSTRACT
    if terms is None:
        if "default" not in _PATTERN:
            _PATTERN["default"] = topical_pattern(topical_terms())
        pattern = _PATTERN["default"]
    else:
        pattern = topical_pattern(terms)
    return KEEP_TOPICAL if pattern.search(f"{title or ''} {abstract}") else DROP


# --- the country filter ---------------------------------------------------------------------------------------------------------------------
def india_signal(countries, title, has_metadata=True):
    """`india` (an affiliation names India, or the title names India or Indian), `no_affiliation` (no affiliation country at all),
    `foreign` (affiliations, none Indian) or `no_metadata` (the service returned nothing about the work)."""
    codes = [c for c in str(countries).split(";") if c]
    if not has_metadata:
        return "no_metadata"
    if "IN" in codes or "india" in str(title or "").lower():
        return "india"
    return "foreign" if codes else "no_affiliation"


def keep_country(signal):
    """A reference is carried forward unless it is `foreign`."""
    return signal != "foreign"


# --- reading an OpenAlex work ---------------------------------------------------------------------------------------------------------------
def abstract_from_index(index):
    """The abstract text of an OpenAlex `abstract_inverted_index` ({word: [positions]}); empty when there is none."""
    if not index:
        return ""
    place = {}
    for word, positions in index.items():
        for p in positions:
            place[p] = word
    return " ".join(place[p] for p in sorted(place))


def parse_work(work, ref_id=None):
    """{ref_id, pmid, doi, year, type, countries, title, abstract, has_metadata} of an OpenAlex work (None = the service holds no such work)."""
    if not work:
        return {"ref_id": ref_id or "", "pmid": "", "doi": "", "year": "", "type": "", "countries": "", "title": "", "abstract": "",
                "has_metadata": False}
    ids = work.get("ids") or {}
    # The country codes of the INSTITUTIONS the authorships name, not the authorship-level `countries` field: on 130 references fetched on 19
    # December 2026 the two differ for 3 (an author-level country with no institution), and only the institution reading reproduces the
    # previously measured 24 / 106 split of the agreed-route top-up. (Task 19 report.)
    codes = set()
    for authorship in work.get("authorships") or []:
        codes.update(i["country_code"] for i in authorship.get("institutions") or [] if i.get("country_code"))
    year = work.get("publication_year")
    row = {"ref_id": work.get("id") or ref_id or "", "pmid": str(ids.get("pmid", "")).rsplit("/", 1)[-1], "doi": work.get("doi") or "",
           "year": "" if year is None else str(year), "type": work.get("type") or "", "countries": ";".join(sorted(codes)),
           "title": (work.get("title") or "").strip(), "abstract": abstract_from_index(work.get("abstract_inverted_index"))}
    row["has_metadata"] = bool(row["title"] or row["year"] or row["pmid"] or row["doi"])
    return row


def _bare_doi(doi):
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", str(doi).strip().lower())


def record_key(row):
    """The key a pool record gets (`pem.search.dedupe`): pmid, else doi, else `title:<letters and digits>:<year>`."""
    if row.get("pmid"):
        return "pmid:" + row["pmid"]
    if row.get("doi"):
        return "doi:" + _bare_doi(row["doi"])
    return f"title:{re.sub(r'[^a-z0-9]', '', str(row.get('title', '')).lower())}:{row.get('year', '')}"


# --- the included set, over BOTH routes (Task 17) --------------------------------------------------------------------------------------------
def load_included(root):
    """DataFrame (paper, eligibility, route) of the study's papers over BOTH routes: the adjudicated rows with the re-read merged at read time
    and the papers both readers agreed on (data/extraction/agreed.csv). Reads with `pem.rereadmerge`; nothing is written."""
    root = Path(root)
    runner = importlib.import_module("15_reread_merge")
    rows, _ = rereadmerge.merge_reread(root / runner.RETURNED, [(n, r) for n, r, _ in rereadmerge.present_rereads(root)])
    agreed = rereadmerge.read_agreed(root / runner.AGREED)
    manifest = pd.read_csv(root / runner.MANIFEST, dtype=str, keep_default_na=False)["key"]
    return rereadmerge.study_papers(rows, agreed, manifest, rereadmerge.load_india_basis(root))


def source_papers(included, route=None):
    """The included papers' keys (optionally those of one route: `adjudicated` or `agreed`), sorted."""
    table = included[included["eligibility"] == "include"]
    if route:
        table = table[table["route"] == route]
    return sorted(table["paper"])


# --- fetching -------------------------------------------------------------------------------------------------------------------------------
def get_json(url):
    """Parsed JSON of a GET, one request per PAUSE seconds; None on a 404 (the service does not hold the record); any other failure raises."""
    time.sleep(PAUSE)
    try:
        return json.loads(fetch.http_get(url))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def work_url(key, pool_row):
    """The single-entity URL for an included paper: by PMID, else DOI, else the PMCID its pool record holds; None if it has none of them."""
    pmid, doi, pmcid = pool_row.get("pmid", ""), _bare_doi(pool_row.get("doi", "")), pool_row.get("pmcid", "")
    if not pmid and key.startswith("pmid:"):
        pmid = key[5:]
    if pmid:
        return f"{OPENALEX}/pmid:{pmid}?select={SELECT}"
    if doi:
        return f"{OPENALEX}/https://doi.org/{urllib.parse.quote(doi, safe='/')}?select={SELECT}"
    if pmcid:
        return f"{OPENALEX}/pmcid:{pmcid}?select={SELECT}"
    return None


def reference_lists(papers, pool, get=get_json):
    """{paper: [referenced OpenAlex ids]} for each paper, by the single-entity route. A paper the service does not hold, or has no identifier,
    gets []."""
    out = {}
    for key in papers:
        url = work_url(key, pool.get(key, {}))
        work = get(url) if url else None
        out[key] = list((work or {}).get("referenced_works") or [])
    return out


def fetch_references(ref_ids, get=get_json):
    """{ref_id: parsed work} for each reference, one single-entity request each (404 -> a no-metadata row)."""
    out = {}
    for ref in ref_ids:
        out[ref] = parse_work(get(f"{OPENALEX}/{ref.rsplit('/', 1)[-1]}?select={SELECT}"), ref)
    return out


def pubmed_abstracts(pmids, get=fetch.http_get):
    """{pmid: abstract} from PubMed (efetch, 100 per request) for the PMIDs that have one."""
    found, ids = {}, [p for p in dict.fromkeys(pmids) if p]
    for start in range(0, len(ids), 100):
        batch = ids[start:start + 100]
        for record in parse_pubmed(get(f"{fetch.EUTILS}efetch.fcgi?db=pubmed&retmode=xml&id={','.join(batch)}")):
            if record.abstract and record.pmid in batch:
                found[record.pmid] = record.abstract
    return found


# --- the pure filters -----------------------------------------------------------------------------------------------------------------------
def classify(parsed):
    """A refs-file row (REFS_COLUMNS minus source_key) from a parsed work, with its `india_signal`."""
    row = {c: parsed[c] for c in ("ref_id", "pmid", "doi", "year", "type", "countries", "title")}
    row["india_signal"] = india_signal(parsed["countries"], parsed["title"], parsed["has_metadata"])
    return row


def in_table(row, table):
    """True when the row's PMID or DOI is held by a pool-schema table (the test `14_backward_arm._funnel` uses)."""
    pmids, dois = set(table["pmid"]) - {""}, {_bare_doi(d) for d in table["doi"]} - {""}
    return bool((row["pmid"] != "" and row["pmid"] in pmids) or (row["doi"] != "" and _bare_doi(row["doi"]) in dois))


def to_candidates(refs, pool, abstracts, arm=None):
    """The candidates of a set of classified references: the ones the country filter keeps, are in neither the registered pool nor `arm`, and
    carry the topical verdict. `abstracts` is {ref_id: (abstract, source)}; a reference without an entry has no abstract (source empty).
    Returns (candidates in CANDIDATE_COLUMNS order, counts of every stage)."""
    refs = refs.drop_duplicates("ref_id").reset_index(drop=True)
    signal = refs["india_signal"]
    domestic = refs[pd.Series([keep_country(x) for x in signal], index=refs.index, dtype=bool)]
    in_pool = pd.Series([in_table(r, pool) for r in domestic.to_dict("records")], index=domestic.index, dtype=bool)
    in_arm = pd.Series([arm is not None and in_table(r, arm) for r in domestic.to_dict("records")], index=domestic.index, dtype=bool)
    new = domestic[~(in_pool | in_arm)].copy()
    held = {k: abstracts.get(k, ("", "")) for k in new["ref_id"]}
    new["abstract_source"] = [held[k][1] if held[k][0].strip() else "" for k in new["ref_id"]]
    new["topical"] = [topical_verdict(t, held[k][0]) for k, t in zip(new["ref_id"], new["title"])]
    counts = {"unique_references": len(refs), "after_country_filter": len(domestic), "country_foreign": int((signal == "foreign").sum()),
              "country_india": int((domestic["india_signal"] == "india").sum()),
              "country_no_affiliation": int((domestic["india_signal"] == "no_affiliation").sum()),
              "country_no_metadata": int((domestic["india_signal"] == "no_metadata").sum()),
              "already_in_registered_pool": int(in_pool.sum()), "already_in_arm": int((in_arm & ~in_pool).sum()),
              "new_candidates": len(new), "to_topical_filter": len(new), "keep_topical": int((new["topical"] == KEEP_TOPICAL).sum()),
              "keep_no_abstract": int((new["topical"] == KEEP_NO_ABSTRACT).sum()), "drop_not_topical": int((new["topical"] == DROP).sum()),
              "to_screen": int((new["topical"] != DROP).sum())}
    return new[CANDIDATE_COLUMNS].reset_index(drop=True), counts


def pool_records(candidates):
    """The records of a candidate table that go to screening (not `drop_not_topical`), in the pool's ten columns, one row per key, sources =
    backward. Journal, language and PMCID are empty until `14b_backward_metadata.py` fills them; `pub_types` holds the OpenAlex type."""
    kept = candidates[candidates["topical"] != DROP]
    rows = [{"key": record_key(r), "pmid": r["pmid"], "doi": _bare_doi(r["doi"]), "title": r["title"], "year": r["year"], "journal": "",
             "language": "", "pmcid": "", "pub_types": r["type"], "sources": "backward"} for r in kept.to_dict("records")]
    return pd.DataFrame(rows, columns=POOL_COLUMNS).drop_duplicates("key").reset_index(drop=True)


def assert_topup_disjoint(records, pool, arm):
    """Raise if any top-up record shares a key, a PMID or a DOI with the registered pool or with the existing arm."""
    arm_module = importlib.import_module("14_backward_arm")
    for name, table in (("registered pool", pool), ("existing backward arm", arm)):
        try:
            arm_module.assert_disjoint(records, table)
        except RuntimeError as error:
            raise RuntimeError(f"the top-up records are not disjoint from the {name}: {error}") from None


# --- the offline replay of the committed candidates ------------------------------------------------------------------------------------------
def replay(root=ROOT):
    """Re-run the pure filters (country, pool, topical) over the committed references (data_raw/backward/refs_included.csv and the reviews judged
    relevant), with the abstracts in data_raw/backward/candidate_abstracts.jsonl, and compare with data_raw/backward/candidates.csv.
    Returns (rebuilt, committed, comparison) where comparison holds the counts and the rows that differ."""
    root = Path(root)
    back = root / "data_raw" / "backward"
    read = lambda p: pd.read_csv(p, dtype=str, keep_default_na=False)
    relevance = read(back / "review_relevance.csv")
    relevant = set(relevance.loc[relevance["relevant"] == "yes", "key"])
    reviews = read(back / "refs_reviews.csv")
    refs = pd.concat([read(back / "refs_included.csv"), reviews[reviews["source_key"].isin(relevant)]]).drop_duplicates("ref_id")
    committed = read(back / "candidates.csv")
    cached = [json.loads(line) for line in open(back / "candidate_abstracts.jsonl", encoding="utf-8")]
    abstracts = {c["ref_id"]: (c["abstract"] or "", c["source"]) for c in cached}
    rebuilt, counts = to_candidates(refs, read(root / "data" / "search" / "records.csv"), abstracts)
    both = rebuilt.merge(committed, on="ref_id", how="outer", suffixes=("", "_committed"), indicator=True)
    only_rebuilt, only_committed = both[both["_merge"] == "left_only"], both[both["_merge"] == "right_only"]
    shared = both[both["_merge"] == "both"]
    other = [c for c in CANDIDATE_COLUMNS if c not in ("ref_id", "topical")]
    differ = {c: int((shared[c] != shared[c + "_committed"]).sum()) for c in other}
    topical_off = shared[shared["topical"] != shared["topical_committed"]]
    return rebuilt, committed, {"rebuilt": len(rebuilt), "committed": len(committed), "only_rebuilt": len(only_rebuilt),
                                "only_committed": len(only_committed), "column_differences": differ, "topical_agree": len(shared) - len(topical_off),
                                "topical_disagree": topical_off[["ref_id", "title", "topical", "topical_committed"]]}


# --- the top-up ------------------------------------------------------------------------------------------------------------------------------
def topup(root=ROOT, get=get_json, route="agreed", pubmed=pubmed_abstracts, write=True):
    """Fetch the references of the included papers on `route` (default: the agreed route), screen NOTHING, and write the new candidates, records
    and log. Returns (candidates, records, log). RuntimeError, nothing written, if a top-up record is not disjoint from the registered pool or
    the existing arm."""
    root = Path(root)
    back = root / "data_raw" / "backward"
    read = lambda p: pd.read_csv(p, dtype=str, keep_default_na=False)
    papers = source_papers(load_included(root), route)
    pool_table = read(root / "data" / "search" / "records.csv")
    arm_table = read(root / "data" / "search" / "records_backward.csv")
    by_key = {r["key"]: r for r in pool_table.to_dict("records")}
    lists = reference_lists(papers, by_key, get)
    unique = list(dict.fromkeys(ref for refs in lists.values() for ref in refs))
    held = set(read(back / "refs_included.csv")["ref_id"]) | set(read(back / "refs_reviews.csv")["ref_id"])
    new_ids = [r for r in unique if r not in held]
    parsed = fetch_references(new_ids, get)
    refs = pd.DataFrame([classify(parsed[r]) for r in new_ids], columns=CANDIDATE_COLUMNS[:6] + ["india_signal", "title"])
    domestic = refs[pd.Series([keep_country(x) for x in refs["india_signal"]], index=refs.index, dtype=bool)]
    held_already = pd.Series([in_table(r, pool_table) or in_table(r, arm_table) for r in domestic.to_dict("records")], index=domestic.index, dtype=bool)
    fresh = domestic[~held_already]
    abstracts = {r: (parsed[r]["abstract"], "openalex") for r in fresh["ref_id"] if parsed[r]["abstract"].strip()}
    from_pubmed = pubmed([parsed[r]["pmid"] for r in fresh["ref_id"] if r not in abstracts and parsed[r]["pmid"]])
    for r in fresh["ref_id"]:
        if r not in abstracts and parsed[r]["pmid"] in from_pubmed:
            abstracts[r] = (from_pubmed[parsed[r]["pmid"]], "pubmed")
    candidates, counts = to_candidates(refs, pool_table, abstracts, arm_table)
    records = pool_records(candidates)
    assert_topup_disjoint(records, pool_table, arm_table)
    measured = {"unique_references": len(unique), "already_held_by_arm": len(unique) - len(new_ids), "new_references": len(new_ids),
                "after_country_filter": counts["after_country_filter"], "country_india": counts["country_india"],
                "country_no_affiliation": counts["country_no_affiliation"], "country_foreign": counts["country_foreign"],
                "already_in_pool_or_arm": counts["already_in_registered_pool"] + counts["already_in_arm"],
                "to_topical_filter": counts["to_topical_filter"]}
    stages = list(measured) + ["keep_topical", "keep_no_abstract", "drop_not_topical", "to_screen", "records_after_key_dedup"]
    values = {**measured, **{k: counts[k] for k in ("keep_topical", "keep_no_abstract", "drop_not_topical", "to_screen")},
              "records_after_key_dedup": len(records)}
    log = pd.DataFrame({"stage": stages, "count": [values[s] for s in stages]})
    if write:
        candidates.to_csv(back / "candidates_topup.csv", index=False, encoding="utf-8", lineterminator="\n")
        pd.DataFrame([{"source_key": k, **{c: parsed[r][c] for c in ("ref_id", "pmid", "doi", "year", "type", "countries", "title")},
                       "india_signal": classify(parsed[r])["india_signal"]} for k, refs_ in lists.items() for r in refs_ if r in parsed],
                     columns=REFS_COLUMNS).to_csv(back / "refs_topup.csv", index=False, encoding="utf-8", lineterminator="\n")
        with open(back / "abstracts_topup.jsonl", "w", encoding="utf-8") as handle:
            for ref, (text, source) in sorted(abstracts.items()):
                handle.write(json.dumps({"ref_id": ref, "source": source, "abstract": text}) + "\n")
        records.to_csv(root / "data" / "search" / "records_backward_topup.csv", index=False, encoding="utf-8", lineterminator="\n")
        log.to_csv(root / "outputs" / "backward_topup_log.csv", index=False, encoding="utf-8", lineterminator="\n")
    return candidates, records, log


# --- the country filter, run over the included papers (DEV-14: the figure that replaces "keeps 120 of 120 testable") ----------------------------
def country_check(included, pool, get=get_json):
    """Run the repository's own country filter (`india_signal`, `keep_country`) over every included paper: each paper's OpenAlex record is fetched by
    the single-entity route (as `topup` does) and classified exactly as a reference is. `included` is `load_included`'s table (paper, eligibility,
    route); `pool` the registered pool table. Returns one row per included paper in COUNTRY_COLUMNS: the country codes of its institutions, whether its
    title names India (a yes/no, NOT the title: no third-party text is kept), the signal, and whether the filter keeps it. The paper list is the
    INCLUDED SET OVER BOTH ROUTES (`source_papers`)."""
    by_key = {r["key"]: r for r in pool.to_dict("records")}
    route_of = dict(zip(included["paper"], included["route"]))
    rows = []
    for key in source_papers(included):
        url = work_url(key, by_key.get(key, {}))
        parsed = parse_work(get(url) if url else None, "")
        signal = india_signal(parsed["countries"], parsed["title"], parsed["has_metadata"])
        rows.append({"paper": key, "route": route_of[key], "openalex_id": parsed["ref_id"], "has_metadata": "yes" if parsed["has_metadata"] else "no",
                     "countries": parsed["countries"], "title_names_india": "yes" if "india" in parsed["title"].lower() else "no",
                     "india_signal": signal, "kept": "yes" if keep_country(signal) else "no"})
    return pd.DataFrame(rows, columns=COUNTRY_COLUMNS)


def country_signal_of(row):
    """The signal the country filter gives a committed check row, recomputed from its countries and its title flag (so a check on the file is a check
    on the filter, not on the file's own `india_signal` column)."""
    return india_signal(row["countries"], "india" if row["title_names_india"] == "yes" else "", row["has_metadata"] == "yes")


# --- the topical rule's ablation on the included papers (DEV-14 correction, DEV-15) -----------------------------------------------------------
def stored_title_abstract(root=ROOT):
    """{paper: (title, abstract)} for every paper the registered-pool screening readers saw, from data_raw/screening/batches/pass1 joined to the
    paper through data/screening/batch_index.csv. An abstract of '(no abstract)' is ''. Needs data_raw/."""
    root = Path(root)
    index = pd.read_csv(root / "data" / "screening" / "batch_index.csv", dtype=str, keep_default_na=False)
    key_of = dict(zip(index.loc[index["pass"] == "1", "batch_id"], index.loc[index["pass"] == "1", "key"]))
    stored = {}
    for path in sorted((root / "data_raw" / "screening" / "batches" / "pass1").glob("*.txt")):
        for m in re.finditer(r"### (R\d+)\nT: ([^\n]*)\nA: (.*?)(?=\n### R|\Z)", path.read_text(encoding="utf-8"), re.S):
            stored[key_of[m[1]]] = (m[2], "" if m[3].strip() == "(no abstract)" else m[3])
    return stored


def topical_ablation(root=ROOT):
    """The topical rule measured against the included papers, and with each term group removed or kept alone, as a `measure,value` table. Counts only.
    A paper with no stored abstract is kept untested (as the rule keeps it). Needs data_raw/. Rows: included_papers, tested_on_abstract,
    no_abstract_kept_untested, dropped_full_vocabulary, dropped_without_<group>, dropped_only_<group>, dropped_and_title_abstract, dropped_and_title_only, dropped_or_title_only, candidates_testable, candidates_kept_by_rule."""
    root = Path(root)
    included = source_papers(load_included(root))
    stored = stored_title_abstract(root)
    with open(root / "data" / "search" / "evidence_map.yaml", encoding="utf-8") as handle:
        spec = yaml.safe_load(handle)

    def dropped(use):
        pattern = topical_pattern([str(t) for g in use for t in spec[g]])
        return sum(1 for p in included if stored[p][1].strip() and not pattern.search(f"{stored[p][0]} {stored[p][1]}"))

    tested = sum(1 for p in included if stored[p][1].strip())
    # The operator and field variants DEV-14's correction reports (pesticide group AND any outcome group; OR is the shipped rule). `and_*` and `or_*`
    # count papers the variant would drop: with the abstract, only the papers that have one are tested; on the title alone, all of them are.
    pest = topical_pattern([str(t) for t in spec["pesticides"]])
    outcome = topical_pattern([str(t) for g in TOPICAL_GROUPS[1:] for t in spec[g]])
    anyterm = topical_pattern([str(t) for g in TOPICAL_GROUPS for t in spec[g]])
    and_ta = sum(1 for p in included if stored[p][1].strip() and not (pest.search(f"{stored[p][0]} {stored[p][1]}") and outcome.search(f"{stored[p][0]} {stored[p][1]}")))
    and_t = sum(1 for p in included if not (pest.search(stored[p][0]) and outcome.search(stored[p][0])))
    or_t = sum(1 for p in included if not anyterm.search(stored[p][0]))
    rebuilt, _, _ = replay(root)
    verdicts = rebuilt["topical"].value_counts().to_dict()
    rows = [("included_papers", len(included)), ("tested_on_abstract", tested), ("no_abstract_kept_untested", len(included) - tested),
            ("dropped_full_vocabulary", sum(1 for p in included if topical_verdict(*stored[p]) == DROP))]
    rows += [(f"dropped_without_{g}", dropped([x for x in TOPICAL_GROUPS if x != g])) for g in TOPICAL_GROUPS]
    rows += [(f"dropped_only_{g}", dropped([g])) for g in TOPICAL_GROUPS]
    rows += [("dropped_and_title_abstract", and_ta), ("dropped_and_title_only", and_t), ("dropped_or_title_only", or_t)]
    rows += [("candidates_testable", verdicts[KEEP_TOPICAL] + verdicts[DROP]), ("candidates_kept_by_rule", verdicts[KEEP_TOPICAL])]
    return pd.DataFrame(rows, columns=["measure", "value"]).astype({"value": int})


def main(argv):
    assert_pem_is_local()
    if len(argv) != 1 or argv[0] not in ("topup", "replay", "country", "ablation"):
        sys.exit("usage: PYTHONPATH=src python src/14g_backward_provenance.py topup|replay|country|ablation")
    if argv[0] == "country":
        pool = pd.read_csv(ROOT / "data" / "search" / "records.csv", dtype=str, keep_default_na=False)
        table = country_check(load_included(ROOT), pool)
        table.to_csv(ROOT / COUNTRY_CHECK, index=False, encoding="utf-8", lineterminator="\n")
        print(table["india_signal"].value_counts().to_string())
        print(f"the country filter keeps {(table['kept'] == 'yes').sum()} of {len(table)} included papers; wrote {COUNTRY_CHECK}")
        return
    if argv[0] == "ablation":
        table = topical_ablation()
        table.to_csv(ROOT / ABLATION, index=False, encoding="utf-8", lineterminator="\n")
        print(table.to_string(index=False))
        print(f"wrote {ABLATION}")
        return
    if argv[0] == "topup":
        _, records, log = topup()
        print(log.to_string(index=False))
        print(f"wrote data_raw/backward/candidates_topup.csv, data/search/records_backward_topup.csv ({len(records)} records), outputs/backward_topup_log.csv")
        return
    rebuilt, committed, comparison = replay()
    for key in ("rebuilt", "committed", "only_rebuilt", "only_committed", "column_differences", "topical_agree"):
        print(f"{key}: {comparison[key]}")
    off = comparison["topical_disagree"].rename(columns={"topical": "rule_verdict", "topical_committed": "committed_verdict"})
    off.sort_values(["rule_verdict", "title"]).to_csv(ROOT / "outputs" / "backward_topical_disagreements.csv", index=False, encoding="utf-8",
                                                      lineterminator="\n")
    print(f"wrote outputs/backward_topical_disagreements.csv ({len(off)} rows: the rule's verdict against the committed one, titles only)")


if __name__ == "__main__":
    main(sys.argv[1:])
