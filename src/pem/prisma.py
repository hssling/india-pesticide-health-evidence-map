"""The PRISMA 2020 flow (Fig. 1), computed from the pipeline's own files, with the language counts at every stage.

A STAGE is a set of pool records. `stage_pool` builds one frame, the de-duplicated pool, with a boolean column per stage,
and `stage_counts` counts any stage as `n`, `non_english` and `language_unknown`. Language is never an exclusion in this study:
the three numbers are descriptive, and a record whose language field is empty or undetermined is counted as language unknown,
never as English or non-English (`pem.search.is_non_english`).

`flow` returns one row per line of the diagram (`section`, `line`, `n`, `non_english`, `language_unknown`, `note`). Before it
returns it checks that the lines add up (what was screened is what was excluded plus what was sought; what was sought is what
was retrieved, abstract-only, not obtained or failed; what was sent to the readers is what was included, excluded or retracted),
that no file names a record that is not in the pool, and that the records and the status table name the same studies. A flow
that does not add up is an error, never a diagram.

Units: lines about the pool and about papers count RECORDS and PAPERS (reports); the `included_studies*` lines count STUDIES
(one study population, several reports linked into one, `pem.evidence.link_reports`). A study is placed in the pool by its
primary paper, so the language of a study is the language of its primary report.
"""
import re

import pandas as pd

from pem.search import is_non_english

LANGUAGE_COLUMNS = ["n", "non_english", "language_unknown"]
FLOW_COLUMNS = ["section", "line", "n", "non_english", "language_unknown", "note"]
FULLTEXT_STATUSES = ("full", "abstract_only", "not_obtained_text", "retrieval_failed")
PAPER_STATUSES = ("included", "excluded", "retracted")
POISONING_EXCLUSIONS = ("acute_poisoning", "poisoning_sequelae")
_POISON = re.compile(r"poison|intoxicat", re.I)


def stage_counts(pool: pd.DataFrame, stage: str) -> dict:
    """{"n", "non_english", "language_unknown"} for the records of `pool` in `stage`.

    `stage` is "identified" (every record of the pool) or the name of a boolean column of `pool` (see `stage_pool`). A name that
    is neither raises ValueError: a typo must not come back as a stage of zero records. A missing language (NaN, None) is
    language unknown, never the string "nan", which is not "eng"."""
    if "language" not in pool.columns:
        raise ValueError("the pool has no language column")
    if stage == "identified":
        members = pool
    else:
        if stage not in pool.columns:
            raise ValueError(f"no stage {stage!r} in the pool (stages: {sorted(c for c in pool.columns if pool[c].dtype == bool)})")
        if pool[stage].dtype != bool:
            raise ValueError(f"stage column {stage!r} must be boolean, not {pool[stage].dtype}")
        members = pool[pool[stage]]
    flags = [is_non_english("" if pd.isna(v) else v) for v in members["language"]]
    return {"n": len(members), "non_english": sum(f is True for f in flags), "language_unknown": sum(f is None for f in flags)}


def _clean(frame: pd.DataFrame, name: str, columns) -> pd.DataFrame:
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise ValueError(f"{name} lacks columns {missing}")
    return frame.copy()


def _keys_in_pool(frame, column, pool_keys, name):
    values = frame[column]
    if values.duplicated().any():
        raise ValueError(f"{name} lists a record twice: {sorted(values[values.duplicated()])[:5]}")
    stray = sorted(set(values) - pool_keys)
    if stray:
        raise ValueError(f"{name} names records that are not in the pool: {stray[:5]}")


def stage_pool(pool, ta_routes, fulltext, paper_status, records, retractions) -> pd.DataFrame:
    """The de-duplicated pool with one boolean column per stage (see the module docstring)."""
    pool = _clean(pool, "the pool", ["key", "language"])
    ta_routes = _clean(ta_routes, "ta_routes", ["key", "route", "route_note", "reason1", "reason2", "adjudication_decision", "no_abstract"])
    fulltext = _clean(fulltext, "the full-text status", ["key", "fulltext_status"])
    paper_status = _clean(paper_status, "paper_status", ["paper", "status", "reason", "matched_phrase", "study_id"])
    records = _clean(records, "the records", ["study_id", "layer", "primary_paper"])
    retractions = _clean(retractions, "the retraction check", ["key", "verdict", "checked_on"])
    if "retry_round" not in retractions.columns:
        retractions["retry_round"] = "0"
    keys = set(pool["key"])
    if len(keys) != len(pool):
        raise ValueError("the pool lists a key twice")
    for frame, column, name in ((ta_routes, "key", "ta_routes.csv"), (fulltext, "key", "the full-text status"),
                                (paper_status, "paper", "paper_status.csv")):
        _keys_in_pool(frame, column, keys, name)
    stray = sorted(set(retractions["key"]) - keys)
    if stray:
        raise ValueError(f"the retraction check names records that are not in the pool: {stray[:5]}")
    stray = sorted(set(records["primary_paper"]) - keys)
    if stray:
        raise ValueError(f"the records name primary papers that are not in the pool: {stray[:5]}")

    if set(ta_routes["key"]) != keys:
        raise ValueError(f"{len(keys ^ set(ta_routes['key']))} pool records have no title-and-abstract route (or the reverse)")
    bad = sorted(set(ta_routes["route"]) - {"exclude", "full_text"})
    if bad:
        raise ValueError(f"routes {bad} are not settled: only exclude and full_text can be drawn (a record routed to adjudicate "
                         "has not been adjudicated yet)")
    bad = sorted(set(fulltext["fulltext_status"]) - set(FULLTEXT_STATUSES))
    if bad:
        raise ValueError(f"unknown full-text statuses {bad}")
    bad = sorted(set(paper_status["status"]) - set(PAPER_STATUSES))
    if bad:
        raise ValueError(f"unknown paper statuses {bad}")

    routes = ta_routes.set_index("key")
    sought = {k for k, r in routes["route"].items() if r == "full_text"}
    no_status = sorted(sought - set(fulltext["key"]))
    if no_status:
        raise ValueError(f"{len(no_status)} records sought at full text have no full-text status, for example {no_status[:5]}")
    unsought = sorted(set(fulltext["key"]) - sought)
    if unsought:
        raise ValueError(f"full-text status for records that were not sought: {unsought[:5]}")
    ft = fulltext.set_index("key")["fulltext_status"]
    sent = {k for k in sought if ft[k] in ("full", "abstract_only")}
    decided = set(paper_status["paper"])
    if decided - sent:
        raise ValueError(f"paper_status decides papers that were not sent to the readers: {sorted(decided - sent)[:5]}")
    if sent - decided:
        raise ValueError(f"{len(sent - decided)} papers were sent to the readers and have no decision in paper_status, for example "
                         f"{sorted(sent - decided)[:5]}")

    # the retraction check: the latest verdict of a record for `unreachable`, any block for `retracted` (09_reconcile's rule)
    latest = retractions.sort_values(["checked_on", "retry_round"], kind="stable").drop_duplicates("key", keep="last").set_index("key")["verdict"]
    by_check = set(retractions.loc[retractions["verdict"] == "retracted", "key"])
    in_status = set(paper_status.loc[paper_status["status"] == "retracted", "paper"])
    if (by_check & sent) != in_status:
        raise ValueError(f"the retraction check and paper_status disagree about which sent papers are retracted: only the check "
                         f"{sorted((by_check & sent) - in_status)[:5]}, only paper_status {sorted(in_status - (by_check & sent))[:5]}")
    unreachable = {k for k, v in latest.items() if v == "unreachable" and k in sought}

    study_ids = set(paper_status.loc[paper_status["status"] == "included", "study_id"])
    if "" in study_ids:
        raise ValueError("an included paper has no study_id")
    if study_ids != set(records["study_id"]):
        raise ValueError(f"the records and paper_status name different studies: only in records "
                         f"{sorted(set(records['study_id']) - study_ids)[:5]}, only in paper_status {sorted(study_ids - set(records['study_id']))[:5]}")

    out = pool[["key", "language"]].reset_index(drop=True)
    flag = lambda members: out["key"].isin(set(members))  # noqa: E731  (a boolean column)
    out["excluded_title_abstract"] = flag(k for k in keys if k not in sought)
    out["title_only_screened"] = flag(routes.index[routes["no_abstract"].astype(str).str.lower().eq("yes")])
    adjudicated = routes[routes["adjudication_decision"].astype(str).str.strip().ne("")]
    duplicate = adjudicated["route_note"].astype(str).str.startswith("duplicate_text")
    poison = adjudicated[~duplicate]
    unexplained = [k for k, r in poison.iterrows() if not (_POISON.search(str(r["reason1"])) or _POISON.search(str(r["reason2"])))]
    if unexplained:
        raise ValueError(f"records adjudicated at title and abstract that are neither a duplicate nor a poisoning reason: {unexplained[:5]}")
    decision = poison["adjudication_decision"].astype(str).str.strip().str.lower()
    out["poisoning_ta_adjudicated"] = flag(poison.index)
    out["poisoning_ta_kept"] = flag(decision.index[decision == "include"])
    out["poisoning_ta_excluded"] = flag(decision.index[decision == "exclude"])
    out["full_text_sought"] = flag(sought)
    out["retraction_check_unreachable"] = flag(unreachable)
    out["retracted_by_check"] = flag(by_check & sought)
    out["full_text_open"] = flag(k for k in sought if ft[k] == "full")
    out["abstract_only"] = flag(k for k in sought if ft[k] == "abstract_only")
    out["not_obtained_text"] = flag(k for k in sought if ft[k] == "not_obtained_text")
    out["retrieval_failed"] = flag(k for k in sought if ft[k] == "retrieval_failed")
    out["sent_to_readers"] = flag(sent)
    ps = paper_status.set_index("paper")
    out["retracted"] = flag(in_status)
    out["excluded_full_text"] = flag(ps.index[ps["status"] == "excluded"])
    for reason in sorted(set(ps.loc[ps["status"] == "excluded", "reason"])):
        out[f"excluded:{reason}"] = flag(ps.index[(ps["status"] == "excluded") & (ps["reason"] == reason)])
    included = ps.index[ps["status"] == "included"]
    out["included_papers"] = flag(included)
    out["included_papers_abstract_only"] = flag(k for k in included if ft[k] == "abstract_only")
    phrased = ps.index[ps["matched_phrase"].astype(str).str.strip().ne("")]
    out["poisoning_total"] = flag(phrased)
    out["poisoning_included"] = flag(k for k in phrased if ps.at[k, "status"] == "included")
    for code in POISONING_EXCLUSIONS:
        out[f"poisoning_{code}"] = flag(k for k in phrased if ps.at[k, "status"] == "excluded" and ps.at[k, "reason"] == code)
    out["poisoning_other"] = flag(k for k in phrased if ps.at[k, "status"] == "retracted"
                                  or (ps.at[k, "status"] == "excluded" and ps.at[k, "reason"] not in POISONING_EXCLUSIONS))
    primary = records.drop_duplicates("study_id").set_index("study_id")["primary_paper"]
    layers = records.groupby("study_id")["layer"].agg(set)
    out["included_studies"] = flag(primary)
    out["included_studies_main_layer"] = flag(primary[s] for s in layers.index if "main" in layers[s])
    out["included_studies_biomarker_layer"] = flag(primary[s] for s in layers.index if "biomarker" in layers[s])
    out["included_studies_both_layers"] = flag(primary[s] for s in layers.index if {"main", "biomarker"} <= layers[s])
    for column in out.columns[2:]:
        out[column] = out[column].astype(bool)
    return out


def _source_lines(search_log, handsearch_log, n_pool):
    search_log = _clean(search_log, "the search log", ["source", "query_key", "search_date", "hit_count", "retrieved", "count_provenance"])
    handsearch_log = _clean(handsearch_log, "the hand-search log", ["journal", "n_items"])
    rows, raw = [], 0
    for r in search_log.to_dict("records"):
        n = int(r["retrieved"])
        raw += n
        rows.append(("identification", f"identified:{r['query_key']}", n,
                     f"{r['source']}, searched {r['search_date']}; {r['hit_count']} hits, {n} retrieved; count {r['count_provenance']}"))
    n_hand = int(pd.to_numeric(handsearch_log["n_items"]).sum())
    raw += n_hand
    rows.append(("identification", "identified:handsearch", n_hand,
                 f"{len(handsearch_log)} journal issues listed, pesticide-matching items only (DEV-1)"))
    if raw < n_pool:
        raise ValueError(f"the pool ({n_pool}) holds more records than the searches retrieved ({raw})")
    rows.append(("identification", "identified_raw_total", raw, "before de-duplication"))
    rows.append(("identification", "duplicates_removed", raw - n_pool, "PMID, DOI, or title and year (pem.search.dedupe)"))
    return rows


def flow(pool, ta_routes, fulltext, paper_status, records, retractions, search_log, handsearch_log) -> pd.DataFrame:
    """The lines of Fig. 1 (columns FLOW_COLUMNS). ValueError if the files are inconsistent or the lines do not add up."""
    sp = stage_pool(pool, ta_routes, fulltext, paper_status, records, retractions)
    rows = []
    for section, line, n, note in _source_lines(search_log, handsearch_log, len(sp)):
        rows.append({"section": section, "line": line, "n": n, "non_english": None, "language_unknown": None, "note": note})

    def add(section, line, stage=None, note=""):
        rows.append({"section": section, "line": line, **stage_counts(sp, stage or line), "note": note})

    add("identification", "identified", "identified", "unique records, after de-duplication")
    add("screening", "screened", "identified", "every unique record is screened twice")
    add("screening", "title_only_screened", note="no abstract held: screened on the title (a subset of screened)")
    add("screening", "excluded_title_abstract", note="both passes excluded it, and no adjudication kept it")
    add("screening", "poisoning_ta_adjudicated", note="both passes excluded it and one named poisoning: read by the adjudicator")
    add("screening", "poisoning_ta_kept", note="adjudicator kept it, so it went to full text")
    add("screening", "poisoning_ta_excluded", note="adjudicator confirmed the exclusion")
    add("retrieval", "full_text_sought", note="either pass kept it, or the adjudicator did")
    add("retrieval", "retraction_check_unreachable", note="the check could not reach a required service; not treated as retracted")
    add("retrieval", "full_text_open", note="open full text obtained")
    add("retrieval", "abstract_only", note="no open full text: extracted from the abstract, rated not_assessable, kept in the counts")
    add("retrieval", "not_obtained_text", note="neither a usable text nor an abstract; never judged from its title")
    add("retrieval", "retrieval_failed", note="a service failed during retrieval: a pipeline fault until it is zero")
    add("assessment", "sent_to_readers", note="full text or abstract read by both readers")
    add("assessment", "retracted", note="retraction check; a retracted paper is not a study")
    add("assessment", "retracted_by_check", note="retracted by the check, among the records sought (includes any not sent to the readers)")
    add("assessment", "excluded_full_text", note="excluded by the eligibility rule or a reader's code (not retracted)")
    for column in [c for c in sp.columns if c.startswith("excluded:")]:
        add("assessment", column, note="reason for exclusion")
    add("assessment", "poisoning_total", note="papers the poisoning rule flagged and the adjudicator read")
    add("assessment", "poisoning_included", note="settled as included")
    add("assessment", "poisoning_acute_poisoning", note="settled as acute_poisoning")
    add("assessment", "poisoning_poisoning_sequelae", note="settled as poisoning_sequelae")
    add("assessment", "poisoning_other", note="retracted, or excluded for another reason")
    add("included", "included_papers", note="reports")
    add("included", "included_papers_abstract_only", note="reports extracted from the abstract only")
    add("included", "included_studies", note="studies (linked reports counted once); language of the primary report")
    add("included", "included_studies_main_layer", note="at least one main-layer record")
    add("included", "included_studies_biomarker_layer", note="at least one biomarker-layer record")
    add("included", "included_studies_both_layers", note="records in both layers (pem.linkage.layer_overlap)")
    table = pd.DataFrame(rows, columns=FLOW_COLUMNS)
    _check_arithmetic(table)
    return table


def _check_arithmetic(table: pd.DataFrame) -> None:
    n = table.set_index("line")["n"]
    problems = []

    def need(left, right, what):
        if left != right:
            problems.append(f"{what}: {left} != {right}")
    need(n["screened"], n["excluded_title_abstract"] + n["full_text_sought"], "screened = excluded at title and abstract + sought")
    need(n["full_text_sought"], n["full_text_open"] + n["abstract_only"] + n["not_obtained_text"] + n["retrieval_failed"],
         "sought = open + abstract only + not obtained + failed")
    need(n["sent_to_readers"], n["full_text_open"] + n["abstract_only"], "sent = open + abstract only")
    need(n["sent_to_readers"], n["included_papers"] + n["excluded_full_text"] + n["retracted"], "sent = included + excluded + retracted")
    need(n["excluded_full_text"], sum(v for k, v in n.items() if k.startswith("excluded:")), "excluded = the sum of its reasons")
    need(n["poisoning_total"], n["poisoning_included"] + n["poisoning_acute_poisoning"] + n["poisoning_poisoning_sequelae"]
         + n["poisoning_other"], "poisoning records = their settlements")
    need(n["poisoning_ta_adjudicated"], n["poisoning_ta_kept"] + n["poisoning_ta_excluded"], "title-and-abstract poisoning = kept + excluded")
    need(n["included_studies_both_layers"], n["included_studies_main_layer"] + n["included_studies_biomarker_layer"] - n["included_studies"],
         "studies in both layers = main + biomarker - all (every study is in at least one layer)")
    if n["included_studies"] > n["included_papers"]:
        problems.append("more studies than included papers")
    for row in table.dropna(subset=["non_english"]).itertuples():
        if row.non_english + row.language_unknown > row.n:
            problems.append(f"{row.line}: language counts exceed n")
    if problems:
        raise ValueError("the PRISMA flow does not add up: " + "; ".join(problems))
