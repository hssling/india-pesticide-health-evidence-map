"""The backward arm's PRISMA column and its reader-agreement figures, computed from the arm's own files (Task 28, DEV-24). A NEW module: nothing deposited is changed.

THE FLOW (`flow`) is one row per line and per round, `source` being `backward` (the 178-record arm) or `backward_topup` (the 5-record top-up of DEV-23), the top-up shown as rows of its
own and never folded into the arm's. EVERY FIGURE COMES FROM A FILE, none is typed: the identification and screening stages are the stage counts of the round's log
(`outputs/backward_log.csv`, `outputs/backward_topup_log.csv`), the later stages are RECOUNTED from the round's records, retrieval status, not-obtained list, manifest and the reconcile
step's paper status and records. Each row says which file its number is from (`from`). The lines must add up, and the log's own figures must equal the recount, or `flow` raises
ValueError and nothing is written (`check`): a flow that does not add up is an error, never a diagram.

THE LINES, in order: `references_identified` (the unique references of the included papers and reviews), `removed_before_screening` (identified minus candidates, with a line `removed:<reason>`
for each of the three filters: `country_filter`, `already_held` and `not_topical`, each from the round's own log stages: PRISMA 2020's "records removed before screening", final review I-1),
`candidates` (what was to be screened), `duplicates_removed` (candidates minus screened: the key duplicates), `screened`, `excluded_at_title_abstract`
(screened minus kept: computed), `kept` (full text sought), `fulltext_not_obtained` (the settled absences, `not_obtained_text`), `fulltext_abstract_only`, `fulltext_full`,
`assessed` (sent to the two readers: the manifest), `excluded:<reason>` (one line per exclusion code, the provisional `insufficient_information` holds on a line of its own),
`retracted`, `included_papers`, `included_papers_provisional_hold` is NOT a line (a hold is an exclusion), `included_records_main_layer`, `included_records_biomarker_layer`,
`included_papers_main_layer`, `included_papers_biomarker_layer`, `included_papers_no_records` (the zero-row includes).

AGREEMENT (`agreement3`, `both_decided`). The eligibility of each paper, as each reader coded it on the paper row, with BLANK counted as a category (a reader who left eligibility empty
agreed with the other only if the other left it empty too), and again where both readers decided (include or exclude): the second reuses `pem.agreement.agreement`, the function that
computed the registered round's figures.
"""
import pandas as pd

from pem.agreement import agreement

FLOW_COLUMNS = ["section", "line", "source", "n", "from", "note"]
CATEGORIES = ("include", "exclude", "")
# the stage of each round's log that is the screening figures (the two logs name them differently: the arm de-duplicates by key after `to_screen`, the top-up has nothing to remove)
LOG_STAGES = {"backward": {"identified": "unique_references", "candidates": "to_screen", "screened": "after_key_dedup", "kept": "kept"},
              "backward_topup": {"identified": "unique_references", "candidates": "to_screen", "screened": "screened", "kept": "kept_either"}}
# the removals before screening, from each round's log: reason -> the stages whose difference or sum it is (a stage name alone is a count; ("a", "b") is a minus b). The reasons must add up to
# identified minus candidates, or `flow` raises: identification closes (final review I-1). The arm's first round: references not kept by the country filter, then those already held, then the topical
# filter; the top-up's log counts the same three groups directly.
REMOVAL_REASONS = ("country_filter", "already_held", "not_topical")
LOG_REMOVALS = {"backward": {"country_filter": [("unique_references", "after_country_filter")], "already_held": [("after_country_filter", "new_not_in_pool")],
                             "not_topical": [("new_not_in_pool", "to_screen")]},
                "backward_topup": {"country_filter": ["country_foreign"], "already_held": ["already_held_by_arm", "already_in_pool_or_arm"], "not_topical": ["drop_not_topical"]}}


def _removed_by_reason(log, source) -> dict:
    """{reason: n} of `REMOVAL_REASONS` for one round's log, from `LOG_REMOVALS[source]`: a plain stage name is read directly, a (a, b) pair is log[a] - log[b]."""
    out = {}
    for reason, terms in LOG_REMOVALS[source].items():
        out[reason] = sum(log[a] - log[b] if isinstance(term, tuple) else log[term] for term in terms for a, b in ([term] if isinstance(term, tuple) else [(None, None)]))
    return out


def _removed_from(terms) -> str:
    """One readable stage name, or `a - b`, per term, joined by ' + ': the `from` cell of a `removed:<reason>` line."""
    return " + ".join(f"{a} - {b}" if isinstance(t, tuple) else t for t in terms for a, b in ([t] if isinstance(t, tuple) else [(None, None)]))
LOG_RECOUNT = {"backward": {"fulltext_records": "fulltext_records", "fulltext_status_abstract_only": "abstract_only", "fulltext_status_full": "full",
                            "fulltext_status_not_obtained_text": "not_obtained_text"},
               "backward_topup": {"fulltext_records": "fulltext_records", "fulltext_status_abstract_only": "abstract_only",
                                  "fulltext_status_not_obtained_text": "not_obtained_text"}}


def agreement3(pass1, pass2) -> dict:
    """{"n", "agree", "percent", "kappa"} for `pass1`, `pass2` (id -> eligibility `include`, `exclude` or blank), BLANK a third category. Kappa is NaN, not 1, where chance agreement
    is 1. ValueError if the passes cover different ids, none, or a value that is not include, exclude or blank."""
    if set(pass1) != set(pass2):
        raise ValueError(f"the two passes cover different papers: {len(set(pass1) ^ set(pass2))} are in only one")
    if not pass1:
        raise ValueError("no papers to compare")
    clean = lambda value: str(value).strip().lower()  # noqa: E731
    pairs = [(clean(pass1[k]), clean(pass2[k])) for k in pass1]
    for value in {v for pair in pairs for v in pair}:
        if value not in CATEGORIES:
            raise ValueError(f"eligibility must be include, exclude or blank, not {value!r}")
    n = len(pairs)
    observed = sum(a == b for a, b in pairs) / n
    chance = sum((sum(a == c for a, _ in pairs) / n) * (sum(b == c for _, b in pairs) / n) for c in CATEGORIES)
    kappa = float("nan") if chance == 1 else (observed - chance) / (1 - chance)
    return {"n": n, "agree": sum(a == b for a, b in pairs), "percent": 100 * observed, "kappa": kappa}


def both_decided(pass1, pass2) -> dict:
    """`pem.agreement.agreement` on the papers BOTH readers decided (include or exclude): {"n", "percent", "kappa"}; n is 0 and the rest None where none."""
    clean = lambda value: str(value).strip().lower()  # noqa: E731
    keep = [k for k in pass1 if clean(pass1[k]) in ("include", "exclude") and clean(pass2[k]) in ("include", "exclude")]
    if not keep:
        return {"n": 0, "percent": None, "kappa": None}
    return agreement({k: pass1[k] for k in keep}, {k: pass2[k] for k in keep})


def eligibility_of(pass_rows) -> dict:
    """{paper: eligibility as the reader coded it} from a collected pass table (`pass1_backward.csv`): the paper rows only; ValueError for a paper with not exactly one."""
    papers = pass_rows[pass_rows["row_type"] == "paper"]
    if papers["paper"].duplicated().any():
        raise ValueError("a paper has more than one paper row")
    return dict(zip(papers["paper"], papers["eligibility"].str.strip()))


def log_figures(log) -> dict:
    """{stage: count} of a round's log (`outputs/backward_log.csv`: stage, count, ...), ints; ValueError for a repeated stage."""
    if log["stage"].duplicated().any():
        raise ValueError("a stage is in the log twice")
    return {s: int(c) for s, c in zip(log["stage"], log["count"])}


def _count(frame, **where) -> int:
    for column, value in where.items():
        frame = frame[frame[column] == value]
    return len(frame)


def flow(rounds) -> pd.DataFrame:
    """The PRISMA column (FLOW_COLUMNS) of the arm and its top-up. `rounds` is a list of dicts with `source` (`backward` or `backward_topup`), `log` (`log_figures`), `kept` (the
    round's kept-records table), `status` (retrieval status), `not_obtained`, `manifest`, `paper_status` and `records` (the reconcile step's, for this round), and `files`, a dict
    naming the file of each (`log`, `kept`, `status`, `not_obtained`, `manifest`, `paper_status`, `records`). ValueError, naming every problem, if the lines do not add up or the log
    disagrees with the recount.

    `retractions` (optional; `outputs/retractions<suffix>.csv`, final review M-5) adds one line, `retraction_check_unreachable`, the records whose retraction
    verdict is `unreachable` (stream A shows its own 2; stream B showed none, which a reader could misread as "every record was checked"). A round without it
    draws no such line, as before."""
    out, problems = [], []
    for rnd in rounds:
        source, log, files = rnd["source"], rnd["log"], rnd["files"]
        if source not in LOG_STAGES:
            raise ValueError(f"unknown round {source!r}")
        stages = LOG_STAGES[source]
        for name in stages.values():
            if name not in log:
                problems.append(f"{source}: the log has no stage {name!r}")
        for terms in LOG_REMOVALS[source].values():
            for term in terms:
                for name in (term if isinstance(term, tuple) else (term,)):
                    if name not in log:
                        problems.append(f"{source}: the log has no stage {name!r}")
        if problems:
            continue
        removed = _removed_by_reason(log, source)
        status, notobt, manifest, ps, records = rnd["status"], rnd["not_obtained"], rnd["manifest"], rnd["paper_status"], rnd["records"]
        sought = len(rnd["kept"])
        abstract_only, full = _count(status, fulltext_status="abstract_only"), _count(status, fulltext_status="full")
        not_obtained, assessed = len(notobt), len(manifest)
        recount = {"fulltext_records": len(status), "abstract_only": abstract_only, "full": full, "not_obtained_text": _count(status, fulltext_status="not_obtained_text")}
        for stage, key in LOG_RECOUNT[source].items():
            if log.get(stage) != recount[key]:
                problems.append(f"{source}: the log says {stage} {log.get(stage)} and the status table holds {recount[key]}")
        if log[stages["kept"]] != sought:
            problems.append(f"{source}: the log says kept {log[stages['kept']]} and the kept-records table has {sought}")
        if sought != len(status):
            problems.append(f"{source}: {sought} records kept but {len(status)} in the retrieval status")
        if recount["not_obtained_text"] != not_obtained:
            problems.append(f"{source}: {recount['not_obtained_text']} not obtained in the status, {not_obtained} in the not-obtained list")
        if abstract_only + full != assessed:
            problems.append(f"{source}: {abstract_only + full} retrieved (abstract-only + full) but {assessed} papers sent to the readers")
        if set(ps["paper"]) != set(manifest["key"]):
            problems.append(f"{source}: the paper status and the manifest do not name the same papers")
        screened, excluded_screen = log[stages["screened"]], log[stages["screened"]] - sought
        if excluded_screen < 0:
            problems.append(f"{source}: more kept ({sought}) than screened ({screened})")
        candidates, identified = log[stages["candidates"]], log[stages["identified"]]
        removed_total = sum(removed.values())
        if removed_total != identified - candidates:                     # identification closes (final review I-1): identified - removed = candidates
            problems.append(f"{source}: identified {identified} minus candidates {candidates} is {identified - candidates}, but the removals add to {removed_total}")
        duplicates = candidates - screened                                # candidates - duplicates = screened (the key duplicates of the arm's de-duplication step)
        if duplicates < 0:
            problems.append(f"{source}: more screened ({screened}) than candidates ({candidates})")
        decided = {s: _count(ps, status=s) for s in ("included", "excluded", "retracted")}
        if sum(decided.values()) != assessed:
            problems.append(f"{source}: {sum(decided.values())} papers decided but {assessed} assessed")
        in_study = records[records["paper"].isin(set(ps.loc[ps["status"] == "included", "paper"]))]
        if len(in_study) != len(records):
            problems.append(f"{source}: a record belongs to a paper that is not included")
        by_layer = {layer: _count(records, layer=layer) for layer in ("main", "biomarker")}
        if sum(by_layer.values()) != len(records):
            problems.append(f"{source}: a record is in neither the main nor the biomarker layer")
        with_main, with_bio = records.loc[records["layer"] == "main", "paper"].nunique(), records.loc[records["layer"] == "biomarker", "paper"].nunique()
        no_records = decided["included"] - records["paper"].nunique()

        def add(section, line, n, file, note=""):
            out.append({"section": section, "line": line, "source": source, "n": int(n), "from": file, "note": note})

        add("identification", "references_identified", identified, f"{files['log']}: {stages['identified']}")
        for reason, n in removed.items():
            add("identification", f"removed:{reason}", n, f"{files['log']}: {_removed_from(LOG_REMOVALS[source][reason])}", "removed before screening (PRISMA 2020)")
        add("identification", "removed_before_screening", removed_total, f"{files['log']}: {stages['identified']} minus {stages['candidates']}", "computed; final review I-1")
        add("identification", "candidates", candidates, f"{files['log']}: {stages['candidates']}")
        add("identification", "duplicates_removed", duplicates, f"{files['log']}: {stages['candidates']} minus {stages['screened']}", "the key duplicates; computed")
        add("screening", "screened", screened, f"{files['log']}: {stages['screened']}")
        add("screening", "excluded_at_title_abstract", excluded_screen, f"{files['log']}: {stages['screened']} minus {files['kept']} rows", "computed")
        add("screening", "kept", sought, f"{files['kept']}: rows", "full text sought")
        add("retrieval", "fulltext_not_obtained", not_obtained, f"{files['not_obtained']}: rows", "settled absence (not_obtained_text)")
        add("retrieval", "fulltext_abstract_only", abstract_only, f"{files['status']}: fulltext_status")
        add("retrieval", "fulltext_full", full, f"{files['status']}: fulltext_status")
        if "retractions" in rnd:
            retractions, rfile = rnd["retractions"], files.get("retractions", "retractions.csv")
            unreachable = int(retractions["verdict"].eq("unreachable").sum())
            add("retrieval", "retraction_check_unreachable", unreachable, f"{rfile}: verdict",
                "the check could not reach a required service, almost always because the record carries no PMID and no DOI; not treated as retracted")
        add("assessment", "assessed", assessed, f"{files['manifest']}: rows", "sent to both readers")
        for reason, n in ps[ps["status"] == "excluded"].groupby("reason").size().items():
            held = int(ps[(ps["status"] == "excluded") & (ps["reason"] == reason) & ps["decided_by"].str.contains("PROVISIONAL")].shape[0])
            add("assessment", f"excluded:{reason}", n, f"{files['paper_status']}: status, reason",
                f"{held} of them provisional, held for the author" if held else "")
        add("assessment", "retracted", decided["retracted"], f"{files['paper_status']}: status")
        add("included", "included_papers", decided["included"], f"{files['paper_status']}: status")
        add("included", "included_papers_main_layer", with_main, f"{files['records']}: layer", "papers with at least one main-layer record")
        add("included", "included_papers_biomarker_layer", with_bio, f"{files['records']}: layer", "papers with at least one biomarker-layer record")
        add("included", "included_papers_no_records", no_records, f"{files['paper_status']}, {files['records']}", "zero-row includes")
        add("included", "included_records_main_layer", by_layer["main"], f"{files['records']}: layer")
        add("included", "included_records_biomarker_layer", by_layer["biomarker"], f"{files['records']}: layer")
    if problems:
        raise ValueError("; ".join(problems))
    return pd.DataFrame(out, columns=FLOW_COLUMNS)
