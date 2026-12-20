"""Phase 2, Task 15, step 1: the backward-citation arm enters the pipeline as its OWN table.

Run: PYTHONPATH=src python src/14_backward_arm.py <scratch root>   (NOT with -I, which ignores PYTHONPATH; see import_guard).
There is no default for the scratch root: the round's screening data (abstracts, the readers' decision files) live outside the
repository because third-party abstracts are never committed, and a missing argument must not be hidden by a guess.

The scratch root holds the screened arm:
  data/search/records.csv                       the 1,652 screened records (sources = backward), no abstracts
  data/screening/batch_index.csv                batch_id (R####), key, batch_file, pass
  data_raw/screening/decisions/pass1|pass2/*.csv  the two readers' decisions (id, decision, reason)
  (data_raw/screening/decisions_void/ is the audit copy of a voided file and is never read)
The repository holds the provenance in data_raw/backward/ (refs_included.csv, refs_reviews.csv, review_relevance.csv,
candidates.csv; git-ignored) and the registered pool in data/search/records.csv.

The plan (docs/ANALYSIS_PLAN.md line 194) says a record goes to full text if EITHER pass keeps it, so the arm is the UNION of
the two passes. The passes are joined by record id through the batch index, never by batch file: ids are the same in both passes
(the index maps every id to one key in both), while a record sits in a different batch file in each pass.

Writes
  data/search/records_backward.csv   the kept records, the same ten columns as the registered pool, sources = backward
  outputs/backward_log.csv           stage, count, dev14_figure: one row per funnel stage (docs/DEVIATIONS.md DEV-14); later
                                     steps add their own rows (metadata fill, retraction check) under their own stage names
It NEVER writes into data/search/records.csv: that file is the 3,160 records of the four registered searches and the hand search,
its count is pinned in tests and in Fig. 1, and appending would silently restate the registered-search accounting. An arm record
that shares a key, a PMID or a DOI with the pool raises. Every funnel stage is computed from the data and compared with the figure
DEV-14 records; a difference raises, naming both numbers, and nothing is written.
Re-running is safe: if records_backward.csv exists and describes the same records it is left as it is (so fetched metadata
survives); if it describes different records the run raises.

THE TOP-UP SCREEN (Task 27, DEV-23): `PYTHONPATH=src python src/14_backward_arm.py <scratch root> --topup`. The 21 candidates of the agreed-route
top-up (data/search/records_backward_topup.csv, written by 14g `topup`) were screened by the same two passes into the same folders, under ids T001-T021
(the first screen's are R0001-R1652; the ids are told apart by their first letter, and an id of neither kind raises). Its decisions are read the same
way (the union of the passes by id through the batch index), the stages computed from the data are checked against TOPUP_EXPECTED the way the arm's are
checked against DEV-14 (a difference raises, naming both numbers, and nothing is written), and the kept records are written to
data/search/records_backward_topup_kept.csv with sources = backward_topup. They are NOT appended to records_backward.csv: that table is the 178
records the Task 21 readers were given, its count is pinned in tests and in the log, and the top-up is disjoint from it (asserted here, together with
the registered pool). The screening stages are added to outputs/backward_topup_log.csv beside the stages 14g wrote. The first screen's functions ignore
the T ids (and the top-up's ignore the R ids), so the same folders serve both.
"""
import csv
import re
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.backward import has_no_metadata

ROOT = Path(__file__).resolve().parents[1]
COLUMNS = ["key", "pmid", "doi", "title", "year", "journal", "language", "pmcid", "pub_types", "sources"]
IDENTITY = ["key", "pmid", "doi", "title", "year", "sources"]  # what a rebuild must reproduce; the rest is fetched later
LOG_COLUMNS = ["stage", "count", "dev14_figure"]
DECISIONS = ("include", "exclude")
ARM_PREFIX, TOPUP_PREFIX = "R", "T"      # the first letter of a screening id: R0001.. is the first screen, T001.. the top-up's
TOPUP_KEPT = "data/search/records_backward_topup_kept.csv"
TOPUP_SOURCE = "backward_topup"
# The top-up screen as the controller reported it (21 screened, agreement 19 of 21, 5 kept by either pass); kept_pass1, kept_pass2 and kept_both are what the
# decision files hold and are checked here for the first time (they are consistent with the 19 and the 5: 3 kept by both, 2 by pass 2 alone).
TOPUP_EXPECTED = {"screened": 21, "decisions_agree": 19, "kept_pass1": 3, "kept_pass2": 5, "kept_both": 3, "kept_either": 5}
# The funnel as DEV-14 records it (docs/DEVIATIONS.md, "The funnel, in numbers"), in order.
DEV14 = {"unique_references": 13107, "after_country_filter": 2361, "new_not_in_pool": 2057,
         # the India signal of the 2,057 NEW references (not of the 2,361 that passed the country filter: 304 of those were already
         # in the registered pool); DEV-14 item (c)
         "new_not_in_pool_india_linked": 1363, "new_not_in_pool_no_affiliation": 661, "new_not_in_pool_no_metadata": 33,
         "to_screen": 1684,
         "after_key_dedup": 1652, "kept": 178, "kept_by_both": 111, "kept_by_pass1_only": 20, "kept_by_pass2_only": 47}


def _read(path, **kw):
    return pd.read_csv(path, dtype=str, keep_default_na=False, **kw)


def check_stage(stage, computed, expected):
    """Raise if the computed count of a funnel stage is not the figure DEV-14 records, naming both."""
    if computed != expected:
        raise RuntimeError(f"funnel stage {stage!r}: computed {computed:,} but DEV-14 records {expected:,}. Nothing was written")


def _index(scratch, prefix=ARM_PREFIX):
    """{pass number: {id: key}} of one screen (`prefix` R: the first screen, T: the top-up) from batch_index.csv; the two passes must hold the same
    ids and map each to the same key. An id that begins with neither letter raises: an unexplained row is not silently ignored."""
    table = _read(Path(scratch) / "data" / "screening" / "batch_index.csv")
    strange = table[~table["batch_id"].str[:1].isin([ARM_PREFIX, TOPUP_PREFIX])]
    if len(strange):
        raise ValueError(f"batch_index.csv holds ids of no known screen (R.... or T....): {sorted(set(strange['batch_id']))[:5]}")
    table = table[table["batch_id"].str.startswith(prefix)]
    by_pass = {n: dict(zip(g["batch_id"], g["key"])) for n, g in table.groupby("pass")}
    if set(by_pass) != {"1", "2"}:
        raise ValueError(f"batch_index.csv must hold passes 1 and 2, not {sorted(by_pass)}")
    for number, g in table.groupby("pass"):
        if g["batch_id"].duplicated().any():
            raise ValueError(f"batch_index.csv lists an id twice in pass {number}")
    if set(by_pass["1"]) != set(by_pass["2"]):
        raise ValueError("the two passes do not cover the same record ids")
    for i, key in by_pass["1"].items():
        if by_pass["2"][i] != key:
            raise ValueError(f"{i} is {key!r} in pass 1 but {by_pass['2'][i]!r} in pass 2: the passes must be joined on one key")
    return by_pass


def read_pass(folder, expected_ids, skip_prefixes=()):
    """{id: decision} from every CSV in one pass folder: every expected id exactly once, nothing else, include or exclude. An id that begins
    with one of `skip_prefixes` belongs to another screen held in the same folder and is left out (its decision is still read and checked)."""
    found = {}
    for path in sorted(Path(folder).glob("*.csv")):
        with open(path, encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None or not {"id", "decision"} <= set(reader.fieldnames):
                raise ValueError(f"{path.name} needs the columns id and decision, not {reader.fieldnames}")
            for row in reader:
                i, decision = row["id"].strip(), row["decision"].strip().lower()
                if decision not in DECISIONS:
                    raise ValueError(f"{path.name} {i}: decision must be include or exclude, not {decision!r}")
                if i in found:
                    raise ValueError(f"{i} decided twice in {folder}")
                found[i] = decision
    found = {i: d for i, d in found.items() if i in expected_ids or not i.startswith(tuple(skip_prefixes))}
    missing, unknown = set(expected_ids) - set(found), set(found) - set(expected_ids)
    if missing:
        raise ValueError(f"{len(missing)} records missing from {folder}, for example {sorted(missing)[:5]}")
    if unknown:
        raise ValueError(f"unknown records in {folder}: {sorted(unknown)[:5]}")
    return found


def _decisions(scratch, prefix=ARM_PREFIX):
    scratch = Path(scratch)
    index = _index(scratch, prefix)
    folders = scratch / "data_raw" / "screening" / "decisions"
    skip = [p for p in (ARM_PREFIX, TOPUP_PREFIX) if p != prefix]
    return (index["1"], read_pass(folders / "pass1", index["1"], skip), read_pass(folders / "pass2", index["2"], skip))


def backward_kept(scratch):
    """The record ids either pass kept (the plan's rule: a record goes to full text if either pass keeps it), sorted."""
    _, one, two = _decisions(scratch)
    return sorted(i for i in one if "include" in (one[i], two[i]))


def pass_split(scratch):
    """How many of the kept records were kept by both passes, by pass 1 alone and by pass 2 alone."""
    _, one, two = _decisions(scratch)
    return {"both": sum(one[i] == two[i] == "include" for i in one),
            "pass1_only": sum(one[i] == "include" and two[i] != "include" for i in one),
            "pass2_only": sum(two[i] == "include" and one[i] != "include" for i in one)}


def _doi(value):
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", str(value).strip().lower())


def _funnel(scratch, root, kept):
    """The computed count of every funnel stage, each from the data."""
    back = Path(root) / "data_raw" / "backward"
    relevance = _read(back / "review_relevance.csv")
    relevant = set(relevance.loc[relevance["relevant"] == "yes", "key"])
    reviews = _read(back / "refs_reviews.csv")
    refs = pd.concat([_read(back / "refs_included.csv"), reviews[reviews["source_key"].isin(relevant)]])
    refs = refs.drop_duplicates("ref_id")
    domestic = refs[refs["india_signal"] != "foreign"]
    pool = _read(Path(root) / "data" / "search" / "records.csv")
    pmids, dois = set(pool["pmid"]) - {""}, {_doi(d) for d in pool["doi"]} - {""}
    in_pool = domestic.apply(lambda r: (r["pmid"] != "" and r["pmid"] in pmids) or (r["doi"] != "" and _doi(r["doi"]) in dois),
                             axis=1)
    new = domestic[~in_pool]
    candidates = _read(back / "candidates.csv")
    if set(new["ref_id"]) != set(candidates["ref_id"]):
        raise RuntimeError("the references not already in the registered pool are not the rows of candidates.csv. "
                           "Nothing was written")
    records = _read(Path(scratch) / "data" / "search" / "records.csv")
    split = pass_split(scratch)
    return {"unique_references": len(refs), "after_country_filter": len(domestic), "new_not_in_pool": len(new),
            "new_not_in_pool_india_linked": int((new["india_signal"] == "india").sum()),
            "new_not_in_pool_no_affiliation": int((new["india_signal"] == "no_affiliation").sum()),
            "new_not_in_pool_no_metadata": int((new["india_signal"] == "no_metadata").sum()),
            "to_screen": int((candidates["topical"] != "drop_not_topical").sum()), "after_key_dedup": len(records),
            "kept": len(kept), "kept_by_both": split["both"], "kept_by_pass1_only": split["pass1_only"],
            "kept_by_pass2_only": split["pass2_only"]}


def identifier_split(table):
    """The kept records with no PMID and no DOI, split by what retrieval can still use: one wholly empty (no title or year
    either; `pem.backward` refuses it by name) and the rest title-only, which a title search can find. Computed from the table."""
    rows = table.to_dict("records")
    bare = [r for r in rows if not r["pmid"].strip() and not r["doi"].strip()]
    return {"kept_without_any_metadata": sum(has_no_metadata(r) for r in bare),
            "kept_no_identifier_with_title": sum(not has_no_metadata(r) for r in bare)}


def assert_disjoint(arm, pool, other="registered pool"):
    """Raise if any arm record shares a key, a PMID or a DOI with the registered pool (or, with `other`, the table named so: the top-up's
    records are also compared with the 178-record arm)."""
    for field, norm in (("key", str), ("pmid", str), ("doi", _doi)):
        shared = ({norm(v) for v in arm[field]} & {norm(v) for v in pool[field]}) - {""}
        if shared:
            raise RuntimeError(f"{len(shared)} backward record(s) share a {field} with the {other}, e.g. "
                               f"{sorted(shared)[:3]}: the arm is by construction disjoint from the {other}. "
                               "Nothing was written")


def update_log(root, rows, drop_prefix=None):
    """Replace or add `rows` ({stage: (count, dev14_figure)}) in outputs/backward_log.csv; other rows are kept, in order. With
    `drop_prefix`, a row whose stage starts with it and is not in `rows` is removed first (a stage a later run no longer writes)."""
    path = Path(root) / "outputs" / "backward_log.csv"
    log = _read(path) if path.exists() else pd.DataFrame(columns=LOG_COLUMNS, dtype=str)
    if drop_prefix:
        log = log[~(log["stage"].str.startswith(drop_prefix) & ~log["stage"].isin(rows))].reset_index(drop=True)
    for stage, (count, figure) in rows.items():
        row = {"stage": stage, "count": str(count), "dev14_figure": "" if figure is None else str(figure)}
        if (log["stage"] == stage).any():
            log.loc[log["stage"] == stage, ["count", "dev14_figure"]] = [row["count"], row["dev14_figure"]]
        else:
            log = pd.concat([log, pd.DataFrame([row])], ignore_index=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    log[LOG_COLUMNS].to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


TOPUP_LOG_COLUMNS = ["stage", "count"]


def update_topup_log(root, rows, drop_prefix=None):
    """Replace or add `rows` ({stage: count}) in outputs/backward_topup_log.csv (columns stage, count: 14g's); other rows are kept, in order.
    With `drop_prefix`, a row whose stage starts with it and is not in `rows` is removed first."""
    path = Path(root) / "outputs" / "backward_topup_log.csv"
    log = _read(path) if path.exists() else pd.DataFrame(columns=TOPUP_LOG_COLUMNS, dtype=str)
    if list(log.columns) != TOPUP_LOG_COLUMNS:
        raise RuntimeError(f"{path} must have the columns {TOPUP_LOG_COLUMNS}, not {list(log.columns)}. Nothing was written")
    if drop_prefix:
        log = log[~(log["stage"].str.startswith(drop_prefix) & ~log["stage"].isin(rows))].reset_index(drop=True)
    for stage, count in rows.items():
        if (log["stage"] == stage).any():
            log.loc[log["stage"] == stage, "count"] = str(count)
        else:
            log = pd.concat([log, pd.DataFrame([{"stage": stage, "count": str(count)}])], ignore_index=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    log[TOPUP_LOG_COLUMNS].to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


def topup_funnel(scratch, screened_keys):
    """The computed count of every screening stage of the top-up, each from the decision files. `screened_keys` is the set of keys of the 21
    candidates (data/search/records_backward_topup.csv): the screened ids must map onto exactly those, one id each."""
    keys, one, two = _decisions(scratch, TOPUP_PREFIX)
    if sorted(keys.values()) != sorted(screened_keys):
        raise RuntimeError("the top-up screen's ids do not map onto exactly the records of data/search/records_backward_topup.csv. "
                           "Nothing was written")
    return {"screened": len(one), "decisions_agree": sum(one[i] == two[i] for i in one),
            "kept_pass1": sum(one[i] == "include" for i in one), "kept_pass2": sum(two[i] == "include" for i in one),
            "kept_both": sum(one[i] == two[i] == "include" for i in one),
            "kept_either": sum("include" in (one[i], two[i]) for i in one)}, keys, one, two


def build_topup(scratch, root=ROOT, expected=None):
    """The top-up screen: compute its stages from the decision files, check each against TOPUP_EXPECTED, write the kept records to
    data/search/records_backward_topup_kept.csv (sources = backward_topup) and the stages to outputs/backward_topup_log.csv. Returns (kept table,
    {stage: count}). Nothing is written unless every check passes: a stage that differs, a kept record that shares a key, a PMID or a DOI with the
    registered pool or with the 178-record arm, an existing kept table that describes different records (it is left as it is when it describes the
    same ones, so fetched metadata survives), or a top-up log that does not already hold a `to_screen` row equal to the number screened."""
    expected = TOPUP_EXPECTED if expected is None else expected
    scratch, root = Path(scratch), Path(root)
    candidates = _read(root / "data" / "search" / "records_backward_topup.csv")
    if list(candidates.columns) != COLUMNS or set(candidates["sources"]) != {"backward"} or candidates["key"].duplicated().any():
        raise RuntimeError("the screened top-up records must have the ten pool columns, one row per key, sources = backward")
    computed, keys, one, two = topup_funnel(scratch, candidates["key"])
    for stage, figure in expected.items():
        check_stage(stage, computed[stage], figure)
    log_path = root / "outputs" / "backward_topup_log.csv"
    if log_path.exists():
        held = dict(zip(*(_read(log_path)[c] for c in ("stage", "count"))))
        if held.get("to_screen") not in (None, str(computed["screened"])):
            raise RuntimeError(f"backward_topup_log.csv says to_screen {held['to_screen']} but {computed['screened']} were screened. "
                               "Nothing was written")
    kept_keys = [keys[i] for i in one if "include" in (one[i], two[i])]
    table = candidates[candidates["key"].isin(kept_keys)].assign(sources=TOPUP_SOURCE).reset_index(drop=True)
    assert_disjoint(table, _read(root / "data" / "search" / "records.csv"))
    assert_disjoint(table, _read(root / "data" / "search" / "records_backward.csv"), "178-record arm")
    path = root / TOPUP_KEPT
    if path.exists():
        existing = _read(path)
        if list(existing["key"]) != list(table["key"]) or not existing[IDENTITY].equals(table[IDENTITY]):
            raise RuntimeError(f"{path} describes different records from the top-up passes' union; it differs, so nothing was "
                               "written. Remove it on purpose to rebuild")
        table = existing
    else:
        table.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    update_topup_log(root, computed)
    update_topup_log(root, identifier_split(table))
    return table, computed


def build(scratch, root=ROOT, expected=None):
    """Compute the funnel, check it against DEV-14, write records_backward.csv and the funnel rows of backward_log.csv.
    Returns (arm table, funnel log with integer counts). Nothing is written unless every check passes."""
    expected = DEV14 if expected is None else expected
    scratch, root = Path(scratch), Path(root)
    keys, one, two = _decisions(scratch)
    kept_ids = [i for i in one if "include" in (one[i], two[i])]
    computed = _funnel(scratch, root, kept_ids)
    for stage, figure in expected.items():
        check_stage(stage, computed[stage], figure)
    screened = _read(scratch / "data" / "search" / "records.csv")
    if list(screened.columns) != COLUMNS or set(screened["sources"]) != {"backward"} or screened["key"].duplicated().any():
        raise RuntimeError("the screened records must have the ten pool columns, one row per key, sources = backward")
    kept_keys = {keys[i] for i in kept_ids}
    if not kept_keys <= set(screened["key"]):
        raise RuntimeError("a kept record is not in the screened records")
    table = screened[screened["key"].isin(kept_keys)].reset_index(drop=True)
    assert_disjoint(table, _read(root / "data" / "search" / "records.csv"))
    path = root / "data" / "search" / "records_backward.csv"
    if path.exists():
        existing = _read(path)
        if list(existing["key"]) != list(table["key"]) or not existing[IDENTITY].equals(table[IDENTITY]):
            raise RuntimeError(f"{path} describes different records from the passes' union; it differs, so nothing was "
                               "written. Remove it on purpose to rebuild")
        table = existing
    else:
        table.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    log = pd.DataFrame({"stage": list(expected), "count": [computed[s] for s in expected],
                        "dev14_figure": [expected[s] for s in expected]})
    update_log(root, {s: (computed[s], expected[s]) for s in expected})
    update_log(root, {k: (v, None) for k, v in identifier_split(table).items()})
    path = root / "outputs" / "backward_log.csv"  # the funnel stages first, in DEV-14's order; later steps' rows keep their order after
    rows = _read(path)
    first = rows[rows["stage"].isin(expected)].set_index("stage").loc[list(expected)].reset_index()
    pd.concat([first, rows[~rows["stage"].isin(expected)]], ignore_index=True)[LOG_COLUMNS].to_csv(
        path, index=False, encoding="utf-8", lineterminator="\n")
    return table, log


def main(argv):
    assert_pem_is_local()
    if len(argv) == 2 and argv[1] == "--topup":
        table, computed = build_topup(argv[0])
        for stage, count in computed.items():
            print(f"{count:>7,}  {stage}")
        print(f"wrote {TOPUP_KEPT} ({len(table)} records) and the screening stages of outputs/backward_topup_log.csv")
        return
    if len(argv) != 1:
        sys.exit("usage: python src/14_backward_arm.py <scratch root holding data/ and data_raw/ of the screened backward round> [--topup]")
    table, log = build(argv[0])
    for stage, count in zip(log["stage"], log["count"]):
        print(f"{count:>7,}  {stage}")
    print(f"wrote data/search/records_backward.csv ({len(table)} records) and outputs/backward_log.csv")


if __name__ == "__main__":
    main(sys.argv[1:])
