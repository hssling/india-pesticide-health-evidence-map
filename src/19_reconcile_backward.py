"""Phase 2, Task 28 (DEV-24): the backward-citation arm, and its top-up, reconciled to tables of their own, the way `09_reconcile.py` reconciles the registered round.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/19_reconcile_backward.py basis     the basis of each empty `india` (one PubMed request, saved under data_raw/), and the holds
  PYTHONPATH=src python src/19_reconcile_backward.py           reconcile: read the adjudication, write the arm's tables

NOTHING OF THE REGISTERED ROUND IS READ OR WRITTEN. The arm is a table of its own beside the registered round's (`pem.arms`): data/extraction/records.csv, paper_status.csv, exclusions.csv,
unresolved.csv, reconcile_counts.csv and outputs/log_normalisation.csv are never touched. The reading code IS `09_reconcile.py`'s (`load_inputs`, `build_tables`, `_records`, `clean_log`,
`check_log_against_rows`, with `pem.rereadmerge` underneath), called with the arm's paths: two edits to it, both behaviour-preserving for the registered round, are `load_inputs(paths=,
held=)` and the acceptance of a blank eligibility the adjudicator left on purpose (standing rule 16), each pinned by a test and by a byte-for-byte rerun of the registered round.

WHERE THE ARM'S FILES ARE (the one list is `pem.arms.names`; this step adds the reconcile's own, for each round, `<suffix>` being `_backward` for the arm and `_backward_topup` for the top-up):
  READS   data/extraction/{manifest,agreed,disagreements,rule_unrunnable,pass1,pass2}<suffix>.csv          07_extract_batches.py --arm / --topup
          data_raw/extraction/adjudication<suffix>/returned/*_rows.csv, *_log.csv                         the adjudicators' rows and log (byte-frozen audit record, standing rule 23)
          data/extraction/india_basis<suffix>.csv        the basis of each EMPTY `india` (this script's `basis` step; `pem.indiabasis` is the reader, as in DEV-17)
          data/extraction/provisional<suffix>.csv        the papers HELD for the author (`pem.armhold`): neither included nor excluded on a guess about India
          data/extraction/zero_row_includes<suffix>.csv  an included paper with no association row, by name and by the log line that says so (`pem.zerorowinclude`, DEV-22)
          outputs/retractions<suffix>.csv, data/search/records<suffix>.csv (the year), data/fulltext/status<suffix>.csv, data/extraction/not_obtained<suffix>.csv,
          outputs/backward_log.csv, outputs/backward_topup_log.csv      the round's stage counts
  WRITES  data/extraction/paper_status_backward.csv, records_backward.csv, exclusions_backward.csv, unresolved_backward.csv, reconcile_counts_backward.csv,
          outputs/prisma_backward.csv, outputs/log_normalisation_backward.csv                               (committed: values, no source text); the TOP-UP is folded in with a `source` column
          data/extraction/adjudication_log_backward.csv                                                      NOT committed (git-ignored): the adjudicators' sentences share a run with a source text
          data/extraction/adjudication_log_backward_public.csv                                               committed (final review M-7): the same log, minus that one column (`pem.adjudicationlog.public_log`)
THE RECORDS carry no `study_id`: the grouping of the arm's papers into populations, and its join with the registered round's, is Task 29. `paper_key_group` and `paper_key_group_size`
are `09_reconcile._records`' key group computed with each paper as its own study, so that rows of ONE paper that resolve to the same molecule (DEV-7) can be collapsed.
"""
import contextlib
import datetime
import importlib
import json
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem import armbasis, armflow, armhold, arms, armzero, authorapply, correctionnotice, eligibilityoverride, fulltext, indiabasis, rereadmerge
from pem.adjudicationlog import public_log
from pem.fetch import EUTILS, http_get

rec = importlib.import_module("09_reconcile")

ROOT = Path(__file__).resolve().parents[1]
ROUNDS = (("backward", True), ("backward_topup", "topup"))            # (the `source` value, `pem.arms.names` argument)
PUBMED_DIR = Path("data_raw") / "india_basis"
CANDIDATES = {"backward": Path("data_raw") / "backward" / "candidates.csv", "backward_topup": Path("data_raw") / "backward" / "candidates_topup.csv"}
# ^ each round's candidates with OpenAlex's `india_signal` (DEV-14, DEV-15): the country filter's own flag
PUBMED_GLOB = "backward_pubmed_efetch_*.xml"          # NOT `pubmed_efetch_*`: 17_india_basis.pubmed_file takes the latest of that glob for the registered round
LOG_FILES = {"backward": "outputs/backward_log.csv", "backward_topup": "outputs/backward_topup_log.csv"}
STATUS_COLUMNS = [c for c in rec.STATUS_COLUMNS if c != "study_id"] + ["source"]
EXCLUSION_COLUMNS = rec.EXCLUSION_COLUMNS + ["source"]
UNRESOLVED_COLUMNS = rec.UNRESOLVED_COLUMNS + ["source"]
NORMALISATION_COLUMNS = rec.NORMALISATION_COLUMNS + ["source"]
# the registered record columns minus what only a population grouping can fill (Task 29), the key group renamed for what it is here
STUDY_COLUMNS = ("study_id", "population_id", "primary_paper", "linked_reports", "key_group", "key_group_size")
RECORD_COLUMNS = [c for c in rec.RECORD_FILE_COLUMNS if c not in STUDY_COLUMNS] + ["paper_key_group", "paper_key_group_size", "source"]
OUT = Path("data") / "extraction"
OUTPUTS = Path("outputs")
FILES = {"paper_status": OUT / "paper_status_backward.csv", "records": OUT / "records_backward.csv", "exclusions": OUT / "exclusions_backward.csv",
         "unresolved": OUT / "unresolved_backward.csv", "counts": OUT / "reconcile_counts_backward.csv", "prisma": OUTPUTS / "prisma_backward.csv",
         "normalisation": OUTPUTS / "log_normalisation_backward.csv", "log": OUT / "adjudication_log_backward.csv",
         "log_public": OUT / "adjudication_log_backward_public.csv"}          # committed (final review M-7): the log, minus the one column that is not


SOURCES_COLUMNS = ["paper", "id_kind", "pubmed_address", "openalex_address", "basis", "checked_on"]
# ^ `data/extraction/india_basis_backward_sources.csv`: for every paper that needed a basis, WHERE a recorded Indian address came from (a category, never the address text) and what
#   the basis became (`none` = held). A table of its own because `pem.indiabasis.TABLE_COLUMNS` is strict and `09_reconcile` reads `india_basis_backward.csv` through it.

EXTRA_EXCLUSION_CODES = ("no_pesticide_exposure",)       # standing rule 21 and DEV-4: the tenth exclusion reason, which the arm's adjudicators used for four papers


@contextlib.contextmanager
def arm_vocabulary():
    """`09_reconcile.EXCLUSION_CODES` with the arm's extra code (`no_pesticide_exposure`) for the duration of the block, restored on exit. The registered round never uses the word in
    a final decision (DEV-19 carries it to a frozen code for the one paper that has it), and adding it for good would make that table's carrying a re-coding of a reader, which it
    refuses. Every function that reads the vocabulary looks the module's name up when it is called, so rebinding it here is what `load_inputs`, `paper_decisions` and
    `check_log_against_rows` see."""
    saved = rec.EXCLUSION_CODES
    rec.EXCLUSION_CODES = saved + tuple(c for c in EXTRA_EXCLUSION_CODES if c not in saved)
    try:
        yield rec.EXCLUSION_CODES
    finally:
        rec.EXCLUSION_CODES = saved


def round_paths(root, arm) -> dict:
    """The key set `09_reconcile.load_inputs` reads, for one round: the arm's files (`pem.arms.names`), no re-read, no name settlements. `corrections` is the round's verification corrections
    (`data/verification/corrections<suffix>.csv`, written by `10_verify.py --arm collect`, settled by the adjudicator, Task 30, DEV-26): read when the file exists, as the registered round's is."""
    root, names = Path(root), arms.names(arm)
    sfx, ex = names.suffix, Path(root) / OUT
    return {"manifest": ex / f"manifest{sfx}.csv", "agreed": ex / f"agreed{sfx}.csv", "disagreements": ex / f"disagreements{sfx}.csv",
            "unrunnable": ex / f"rule_unrunnable{sfx}.csv", "returned": root / "data_raw" / "extraction" / f"adjudication{sfx}" / "returned",
            "rounds": [], "overrides": ex / f"eligibility_overrides{sfx}.csv", "overrides_provisional": ex / f"eligibility_overrides_provisional{sfx}.csv",
            "zero_rows": ex / f"zero_row_includes{sfx}.csv", "map": ex / f"population_map{sfx}.csv", "settlements": ex / f"name_settlements{sfx}.csv",
            "corrections": root / "data" / "verification" / f"corrections{sfx}.csv", "retractions": root / names.retractions,
            "india_basis": root / ("data/extraction/india_basis" + sfx + ".csv"), "log_exceptions": ex / f"log_exceptions{sfx}.csv",
            "held": armhold.table_path(root, sfx), "pool": root / names.records, "out": ex}


def read_held(paths):
    """(the hold table or None, {paper: row} or None) of one round, read strictly."""
    if not paths["held"].exists():
        return None, None
    table = armhold.read_table(paths["held"], rec.EXCLUSION_CODES)
    return table, armhold.as_lookup(table)


def merged_rows(root, arm):
    """(every row of the round, both routes, as `rereadmerge.EXTRACT_COLUMNS`) read as `17_india_basis.merged_rows` reads the registered round: the adjudicated rows, and the agreed
    rows without a paper the rule routes and the adjudicator then read (`rereadmerge.settle_agreed`, the one place that is decided)."""
    paths = round_paths(root, arm)
    adjudicated, _ = rereadmerge.merge_reread(paths["returned"], [])
    agreed = rereadmerge.settle_agreed(adjudicated, rereadmerge.read_agreed(paths["agreed"]))
    return pd.concat([adjudicated, agreed], ignore_index=True)[rereadmerge.EXTRACT_COLUMNS].astype(str)


def blocked_papers(rows) -> pd.DataFrame:
    """The paper rows whose `india` is EMPTY, not excluded on a coded reason, coded `include` or left blank (`pem.armhold.state_of`), sorted by paper."""
    papers = rows[rows["row_type"] == "paper"]
    mask = [armhold.state_of(r, rec.EXCLUSION_CODES) is not None for r in papers.to_dict("records")]
    return papers[mask].sort_values("paper").reset_index(drop=True)


def pubmed_file(root, pmids):
    """The PubMed efetch XML for `pmids` (ONE request, `nexus-studies-search/1.0`, no contact details), from data_raw/india_basis/ if fetched before, else fetched and saved there."""
    folder = Path(root) / PUBMED_DIR
    found = sorted(folder.glob(PUBMED_GLOB)) if folder.is_dir() else []
    if found:
        return found[-1].read_bytes()
    if not pmids:
        return b"<PubmedArticleSet/>"
    xml = http_get(EUTILS + "efetch.fcgi?db=pubmed&retmode=xml&id=" + ",".join(pmids), raw=True)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"backward_pubmed_efetch_{datetime.date.today().isoformat()}.xml").write_bytes(xml)
    return xml


def question_for(state, has_pmid, routing="") -> str:
    """The question put to the author for a held paper. No source text: the state, what was looked at, the rule's routing code and the rule that applies."""
    ask = ("Is this paper human research in India that belongs in the evidence map? Provisional answer: excluded, insufficient information. "
           "Say include (with where the paper states its people live) or exclude (not_india).")
    if state == "eligibility_blank_rule_cannot_decide":
        return ("The adjudicator left eligibility blank for the rule-level decision (the abstract names no place, standing rule 16). India now has a basis, but the eligibility rule "
                f"routes the paper back to the adjudicator (routing code {routing}), so no one has decided it. Does it meet the inclusion criteria (an outcome in the ten main groups or a "
                "biomarker, with a comparison)? Provisional answer: excluded, insufficient information. Say include or exclude with one reason code.")
    looked = ("its PubMed title, abstract, MeSH headings and authors' addresses and the OpenAlex institutions" if has_pmid else
              "the title and abstract held locally (the paper has no PMID) and the OpenAlex institutions")
    coded = ("The adjudicator coded it include" if state == "included_without_india_basis" else "The adjudicator left eligibility blank for the rule-level decision")
    return (f"{coded}, but the abstract names no place where the people live (standing rule 16) and {looked} show no India term and no Indian institution, "
            f"so the eligibility rule cannot run and no basis for India can be established. {ask}")


def build_basis(root, checked_on=None):
    """(the india-basis table, the hold table, the address-source table) of the arm and its top-up; nothing is written."""
    with arm_vocabulary():
        return _build_basis(root, checked_on)


def sources_path(root, suffix="_backward") -> Path:
    return Path(root) / OUT / f"india_basis{suffix}_sources.csv"


def _build_basis(root, checked_on=None):
    """(the india-basis table, the hold table) for the arm and its top-up together; nothing is written. A paper with a PMID that PubMed does not return is an error."""
    root, checked_on = Path(root), checked_on or datetime.date.today().isoformat()
    terms = indiabasis.load_terms(root)
    per_round = [(source, merged_rows(root, arm), arms.names(arm)) for source, arm in ROUNDS]
    blocked = {source: blocked_papers(rows) for source, rows, _ in per_round}
    pmids = [p[5:] for frame in blocked.values() for p in frame["paper"] if p.startswith("pmid:")]
    xml = pubmed_file(root, pmids) if pmids else b"<PubmedArticleSet/>"
    records, hits = indiabasis.pubmed_records(xml), armbasis.affiliation_hits(xml, terms)
    table, held, sources = [], [], []
    signals, blank_with_basis = {}, []
    for source, rows, names in per_round:
        kept = pd.read_csv(root / names.records, dtype=str, keep_default_na=False)
        local = kept.set_index("key")
        path = root / CANDIDATES[source]
        candidates = pd.read_csv(path, dtype=str, keep_default_na=False) if path.exists() else pd.DataFrame(columns=["pmid", "doi", "india_signal"])
        signals[source] = armbasis.openalex_signals(candidates, kept)
        abstracts = {}
        path = root / names.abstracts
        if path.exists():
            abstracts = {r["key"]: r["abstract"] for r in map(json.loads, path.read_text(encoding="utf-8").splitlines() if path.stat().st_size else [])}
        for row in blocked[source].to_dict("records"):
            paper, state = row["paper"], armhold.state_of(row, rec.EXCLUSION_CODES)
            if paper.startswith("pmid:"):
                if paper[5:] not in records:
                    raise ValueError(f"{paper}: PubMed returned no record")
                record, pubmed_address = records[paper[5:]], bool(hits[paper[5:]])
            else:
                record, pubmed_address = armbasis.local_record(local.at[paper, "title"], abstracts.get(paper, "")), False
            indian_address = pubmed_address or signals[source].get(paper) == "india"
            text = None
            if row["fulltext_status"].strip() == "full":
                stored = root / names.fulltext_base / "text" / f"{fulltext._file_name(paper)}.txt"
                text = stored.read_text(encoding="utf-8") if stored.exists() else None
            found = armbasis.derive_arm(record, terms, text, indian_address)
            sources.append({"paper": paper, "id_kind": "pmid" if paper.startswith("pmid:") else "no_pmid", "pubmed_address": "yes" if pubmed_address else "no",
                            "openalex_address": "yes" if signals[source].get(paper) == "india" else "no", "basis": found[0] if found else "none", "checked_on": checked_on})
            if found is None:
                held.append({"paper": paper, "state": state, "decision": armhold.DECISION, "reason": armhold.REASON,
                             "author_question": question_for(state, paper.startswith("pmid:")), "checked_on": checked_on})
            else:
                table.append({"paper": paper, "basis": found[0], "india": found[1], "evidence": found[2], "checked_on": checked_on})
                if state == "eligibility_blank_without_india_basis":
                    blank_with_basis.append((source, row))
    lookup = indiabasis.as_lookup(pd.DataFrame(table, columns=indiabasis.TABLE_COLUMNS))
    for source, row in blank_with_basis:       # a blank eligibility the rule still cannot decide, now that india is known: it routes the paper back to the adjudicator
        result, error = rec._rule(row, lookup)
        if result is None or result["adjudicate"]:
            held.append({"paper": row["paper"], "state": "eligibility_blank_rule_cannot_decide", "decision": armhold.DECISION, "reason": armhold.REASON,
                         "author_question": question_for("eligibility_blank_rule_cannot_decide", True, result["reason"] if result else "rule error"), "checked_on": checked_on})
    return (pd.DataFrame(table, columns=indiabasis.TABLE_COLUMNS), pd.DataFrame(held, columns=armhold.TABLE_COLUMNS),
            pd.DataFrame(sources, columns=SOURCES_COLUMNS).sort_values("paper").reset_index(drop=True))


def write_basis(root=ROOT, checked_on=None):
    """Write the arm's india-basis table and hold table (`data/extraction/india_basis_backward.csv`, `provisional_backward.csv`); return both. ValueError, nothing written, on a problem."""
    root = Path(root)
    table, held, sources = build_basis(root, checked_on)
    terms = indiabasis.load_terms(root)
    problems = indiabasis.table_problems(table, terms) + armhold.table_problems(held, rec.EXCLUSION_CODES + EXTRA_EXCLUSION_CODES)
    if problems:
        raise ValueError("; ".join(problems))
    sfx = arms.names(True).suffix
    table.to_csv(root / OUT / f"india_basis{sfx}.csv", index=False, encoding="utf-8", lineterminator="\n")
    held.to_csv(armhold.table_path(root, sfx), index=False, encoding="utf-8", lineterminator="\n")
    sources.to_csv(sources_path(root, sfx), index=False, encoding="utf-8", lineterminator="\n")
    return table, held


# ---- the reconcile ----------------------------------------------------------------------------------------------------

def _linked_alone(paper_rows) -> pd.DataFrame:
    """The frame `09_reconcile._records` reads, with each paper its own study (`study_id` = the paper, `primary` True): the arm has no population grouping yet (Task 29)."""
    linked = paper_rows.copy()
    linked["study_id"], linked["primary"], linked["population_id"], linked["linked_reports"] = linked["paper"], True, "", ""
    return linked.set_index("paper")


def reconcile_round(root, arm, source):
    with arm_vocabulary():
        return _reconcile_round(root, arm, source)


def round_tables(root, arm, notices=True, corrections=True):
    """(tables, kwargs, notes, held) of one round, before any record is built: `09_reconcile.build_tables` over the round's rows without its provisional holds. The
    `tables.included_papers` are the arm's included papers (Task 29 lists them for the union grouping); `_reconcile_round` builds the arm's tables from the same call. `notices`: apply `data/extraction/correction_notices_backward.csv` (DEV-25: an included paper that is a correction notice is excluded); False for the che
    `corrections` (Task 30, DEV-26): apply `data/verification/corrections<suffix>.csv` when it exists, through `09_reconcile._apply_corrections` exactly as the registered round does (a stale or undecided correction stops the run); with the file absent the tables are what they were
    before Task 30. False gives the rows BEFORE any correction, which is what `10_verify.py --arm` sends to the verifier and what a correction is checked against (`assoc_rows`).

    THE AUTHOR'S ANSWERS TO THE HOLDS (Task 32, DEV-29, `pem.authorapply`). A hold the author answered `exclude_<code>` is a row of `eligibility_overrides<suffix>.csv` for a paper that is NOT in the
    conflict state that table settles (its readers left eligibility blank or coded it include and the rule could not run): it is recognised by the scored decision and read as a FINAL exclusion
    under the author's code, `notes["author_exclusions"]`. A hold answered `include` is an `author` row of the india-basis table and the paper is read again by the rule; where the readers left
    eligibility blank and the rule still routes the paper to an adjudicator who did not decide (`author_includes<suffix>.csv`), the author's include stands in for that decision, the paper is included
    and, having no association row, is admitted by the author's decision (`notes["author_includes"]`). With no decisions file and no includes table nothing here changes anything."""
    root = Path(root)
    paths = round_paths(root, arm)
    held_table, held = read_held(paths)
    sfx = arms.names(arm).suffix
    over_table = eligibilityoverride.read_table(paths["overrides"], rec.EXCLUSION_CODES) if paths["overrides"].exists() else None
    resolved = authorapply.resolved_exclusions(root, over_table)
    author_inc = authorapply.includes_lookup(root, suffix=sfx) if (root / authorapply.INCLUDES_PATH.parent / f"author_includes{sfx}.csv").exists() else {}
    out_of_rows = set(held or ()) | set(resolved)
    kwargs, notes = rec.load_inputs(root, with_corrections=corrections, need_map=False, paths=paths, held=out_of_rows,
                                    zero_evidence=armzero.evidence_problems, sole_row=True)
    rows = kwargs["rows"]
    papers = rows[rows["row_type"] == "paper"].drop_duplicates("paper")
    problems = armhold.coverage_problems(papers[~papers["paper"].isin(set(resolved))], kwargs["india_basis"], held, rec.EXCLUSION_CODES)
    coded = dict(zip(papers["paper"], papers["eligibility"].str.strip().str.lower()))
    for p in sorted(resolved):
        if p not in coded:
            problems.append(f"{p}: the author's exclusion names a paper that is not in the study (a stale row)")
        elif coded[p] == "exclude":
            problems.append(f"{p}: an author-resolved exclusion for a paper the readers coded exclude: that is a conflict row, not a hold")
    problems += [f"{p}: the author's include names a paper that is not in the study, or one the readers did not leave blank" for p in sorted(author_inc) if coded.get(p) != ""]
    if problems:
        raise ValueError("; ".join(problems))
    keep = ~rows["paper"].isin(out_of_rows)
    rows = rows[keep].reset_index(drop=True)
    zero_rows = dict(kwargs["zero_rows"] or {})
    if author_inc:
        has_rows = set(rows.loc[rows["row_type"] == "association", "paper"])
        rows.loc[(rows["row_type"] == "paper") & rows["paper"].isin(set(author_inc)), ["eligibility", "reason"]] = ["include", "include"]
        zero_rows.update({p: f"author decision {e['decision_id']}" for p, e in author_inc.items() if p not in has_rows})
    kwargs = {**kwargs, "rows": rows, "adjudicated": set(kwargs["adjudicated"]) - out_of_rows,
              "overrides": {p: e for p, e in (kwargs["overrides"] or {}).items() if p not in resolved} or None, "zero_rows": zero_rows or None}
    kwargs.pop("population_map")
    lookup = correctionnotice.read_optional(root) if notices else None
    if lookup is not None:                       # the table covers the arm and its top-up: each round is given the rows of its own papers (build() refuses a row in neither)
        here = set(kwargs["rows"]["paper"])
        lookup = {p: e for p, e in lookup.items() if p in here}
    tables = rec.build_tables(population_map=None, notices=lookup, **kwargs)
    if author_inc:
        mine = tables.status["paper"].isin(set(author_inc)) & tables.status["status"].eq("included")
        tables.status.loc[mine, "decided_by"] = authorapply.DECIDED_BY
    notes = {**notes, "author_exclusions": resolved, "author_includes": author_inc}
    return tables, kwargs, notes, held


def included_papers(root=None, notices=True) -> pd.DataFrame:
    """The arm's included papers (the arm and its top-up), the `09_reconcile` paper rows with a `source` column, in round order: what is a study at this point, with
    the provisional holds left out. Never read from the committed tables. Read without the verification corrections, as `08_population_map.py` reads the registered round's: a correction never changes which papers are included."""
    root = Path(ROOT if root is None else root)
    frames = []
    for source, arm in ROUNDS:
        with arm_vocabulary():
            tables = round_tables(root, arm, notices, corrections=False)[0]
        frames.append(tables.included_papers.assign(source=source))
    return pd.concat(frames, ignore_index=True)


def _reconcile_round(root, arm, source):
    """(status, exclusions, unresolved, records, normalisation, log, counts) of one round, each a frame with a `source` column except `counts` (a dict). ValueError, naming
    every problem, rather than a guess."""
    tables, kwargs, notes, held = round_tables(root, arm)
    status = tables.status
    extra = [armhold.decision_row(p, e) | {"retraction_signal": "", "india_basis": ""} for p, e in (held or {}).items()]
    extra += [{"paper": p, "status": "excluded", "reason": e["reason"], "decided_by": authorapply.DECIDED_BY, "matched_phrase": "", "retraction_signal": "", "india_basis": ""}
              for p, e in notes["author_exclusions"].items()]
    for row in extra:
        if row["paper"] in kwargs["retracted"]:
            row.update(status="retracted", reason="retracted", decided_by="retraction check", retraction_signal=kwargs["retracted"][row["paper"]])
    status = pd.concat([status, pd.DataFrame(extra, columns=list(status.columns))], ignore_index=True).sort_values("paper").reset_index(drop=True)
    status["rule_unrunnable"] = ["yes" if p in notes["unrunnable"] else "no" for p in status["paper"]]
    status = status.reindex(columns=STATUS_COLUMNS[:-1]).assign(source=source)
    exclusions = status[status["status"] == "excluded"][["paper", "reason", "matched_phrase"]].assign(stage="full_text")[rec.EXCLUSION_COLUMNS].assign(source=source)
    assoc = tables.assoc_rows
    unresolved = assoc[assoc["level"] == rec.UNRESOLVED]
    unresolved = unresolved.assign(record_id=unresolved["row_id"])[rec.UNRESOLVED_COLUMNS].assign(source=source).reset_index(drop=True)
    problems = []
    records, _ = rec._records(assoc, _linked_alone(tables.included_papers), problems, rob=kwargs.get("rob_redo"))
    if problems:
        raise ValueError("; ".join(problems))
    rec.check_records(records)
    records = records.rename(columns={"key_group": "paper_key_group", "key_group_size": "paper_key_group_size"}).assign(source=source)[RECORD_COLUMNS]
    log = notes["log"][rec.LOG_COLUMNS + ["kind"]].assign(source=source)
    normalisation = notes["normalisation"].assign(source=source)
    routes = notes["routes"]
    blank = set(routes.loc[routes["eligibility"] == "", "paper"])
    held_set = set(held or ())
    by_author = set(notes["author_exclusions"]) | set(notes["author_includes"])          # papers the author's answer decided (DEV-29): not the rule's
    state = status.set_index("paper")["status"]
    counts = {**tables.counts, "records": len(records), "records_main_layer": int((records["layer"] == "main").sum()),
              "records_biomarker_layer": int((records["layer"] == "biomarker").sum()), "unresolved_rows": len(unresolved),
              "provisional_holds": len(held or ()), "provisional_overrides_applied": int(status["decided_by"].map(eligibilityoverride.is_provisional).sum()),
              "coded_include_papers": int((notes["routes"]["eligibility"] == "include").sum()),
              "coded_exclude_papers": int((notes["routes"]["eligibility"] == "exclude").sum()),
              "coded_blank_papers": len(blank), "coded_blank_included_by_rule": sum(state[p] == "included" and p not in held_set and p not in by_author for p in blank),
              "coded_blank_excluded_by_rule": sum(state[p] == "excluded" and p not in held_set and p not in by_author for p in blank), "coded_blank_held": len(blank & held_set),
              "coded_blank_included_by_author": len(blank & set(notes["author_includes"])), "coded_blank_excluded_by_author": len(blank & set(notes["author_exclusions"])),
              "author_exclusions": len(notes["author_exclusions"]), "author_includes": len(notes["author_includes"]),
              "adjudicated_papers": len(kwargs["adjudicated"]) + len(held or ()) + len(notes["author_exclusions"]), "log_rows": len(notes["log"]),
              "papers": len(status), "included_papers": int((status["status"] == "included").sum()),
              "excluded": int((status["status"] == "excluded").sum()), "retracted": int((status["status"] == "retracted").sum()),
              "zero_row_included_papers": int((status["status"].eq("included") & ~status["paper"].isin(set(records["paper"]))).sum())}
    return status, exclusions, unresolved, records, normalisation, log, counts


def agreement_counts(root, arm) -> dict:
    """The round's reader-agreement figures on the paper rows of pass1 and pass2 (`pem.armflow`): eligibility with blank a category, where both decided, and on the full texts."""
    root, sfx = Path(root), arms.names(arm).suffix
    p1 = armflow.eligibility_of(pd.read_csv(root / OUT / f"pass1{sfx}.csv", dtype=str, keep_default_na=False))
    p2 = armflow.eligibility_of(pd.read_csv(root / OUT / f"pass2{sfx}.csv", dtype=str, keep_default_na=False))
    manifest = pd.read_csv(root / OUT / f"manifest{sfx}.csv", dtype=str, keep_default_na=False)
    full = set(manifest.loc[manifest["fulltext_status"] == "full", "key"])
    every, decided = armflow.agreement3(p1, p2), armflow.both_decided(p1, p2)
    full_n = len(full)
    full_agree = sum(p1[k] == p2[k] for k in full)
    out = {"agreement_eligibility_n": every["n"], "agreement_eligibility_agree": every["agree"], "agreement_eligibility_percent": f"{every['percent']:.1f}",
           "agreement_eligibility_kappa": f"{every['kappa']:.2f}", "agreement_both_decided_n": decided["n"], "agreement_fulltext_n": full_n,
           "agreement_fulltext_agree": full_agree}
    if decided["n"]:
        out.update(agreement_both_decided_percent=f"{decided['percent']:.1f}", agreement_both_decided_kappa="nan" if decided["kappa"] != decided["kappa"] else f"{decided['kappa']:.2f}")
    return out


def source_counts(root, sfx, table) -> dict:
    """The figures of the address-source table (`SOURCES_COLUMNS`), under names that say what they count. `india_needs_basis_papers` are the papers whose adjudicated `india` was empty
    and that were not excluded on a coded reason; `india_no_basis_papers` are those the basis step could not give a basis (they are held); `provisional_holds` (the status counts) also
    holds the papers that HAVE a basis but whose eligibility the rule routes back. A table that is not there counts nothing; one that disagrees with `india_basis` is an error."""
    path = sources_path(root, sfx)
    keys = [f"{kind}_{where}" for kind in ("pmid", "no_pmid") for where in ("pubmed_only", "openalex_only", "both")]
    out = {"india_needs_basis_papers": 0, "india_needs_basis_pmid_papers": 0, "india_needs_basis_no_pmid_papers": 0, "india_no_basis_papers": 0, "india_no_basis_pmid_papers": 0,
           "india_no_basis_no_pmid_papers": 0, **{f"india_affiliation_only_{k}": 0 for k in keys},
           **{f"india_basis_{kind}_{b}": 0 for kind in ("pmid", "no_pmid") for b in indiabasis.TABLE_BASES}}
    if not path.exists():
        return out
    sources = pd.read_csv(path, dtype=str, keep_default_na=False)
    if list(sources.columns) != SOURCES_COLUMNS or sources["paper"].duplicated().any():
        raise ValueError(f"{path.name}: the columns must be {SOURCES_COLUMNS} and each paper once")
    given = dict(zip(sources["paper"], sources["basis"]))
    if {p: b for p, b in given.items() if b != "none"} != dict(zip(table["paper"], table["basis"])):
        raise ValueError(f"{path.name} and india_basis{sfx}.csv disagree on which papers have a basis, or on which")
    out["india_needs_basis_papers"] = len(sources)
    for kind in ("pmid", "no_pmid"):
        part = sources[sources["id_kind"] == kind]
        out[f"india_needs_basis_{kind}_papers"] = len(part)
        out[f"india_no_basis_{kind}_papers"] = int((part["basis"] == "none").sum())
        for b in indiabasis.TABLE_BASES:
            out[f"india_basis_{kind}_{b}"] = int((part["basis"] == b).sum())
        only = part[part["basis"] == "affiliation_only"]
        pubmed, alex = only["pubmed_address"] == "yes", only["openalex_address"] == "yes"
        out[f"india_affiliation_only_{kind}_pubmed_only"] = int((pubmed & ~alex).sum())
        out[f"india_affiliation_only_{kind}_openalex_only"] = int((~pubmed & alex).sum())
        out[f"india_affiliation_only_{kind}_both"] = int((pubmed & alex).sum())
    out["india_no_basis_papers"] = out["india_no_basis_pmid_papers"] + out["india_no_basis_no_pmid_papers"]
    # against the brief's literal wording (every PMID paper gets a basis; a no-PMID paper only from its text):
    out["literal_wording_pmid_papers_held_here"] = out["india_no_basis_pmid_papers"]
    out["literal_wording_no_pmid_papers_given_a_basis_here_on_openalex"] = out["india_affiliation_only_no_pmid_openalex_only"] + out["india_affiliation_only_no_pmid_both"]
    out["literal_wording_papers_held"] = (out["india_no_basis_papers"] - out["literal_wording_pmid_papers_held_here"]
                                          + out["literal_wording_no_pmid_papers_given_a_basis_here_on_openalex"])
    return out


def basis_counts(root, arm) -> dict:
    """How the empty `india` of the round was settled: the table's bases, the holds, and the count of papers whose adjudicated `india` was empty."""
    root, sfx = Path(root), arms.names(arm).suffix
    path = root / OUT / f"india_basis{sfx}.csv"
    table = indiabasis.read_table(path) if path.exists() else pd.DataFrame(columns=indiabasis.TABLE_COLUMNS)
    held = armhold.read_table(armhold.table_path(root, sfx), rec.EXCLUSION_CODES) if armhold.table_path(root, sfx).exists() else pd.DataFrame(columns=armhold.TABLE_COLUMNS)
    rows = merged_rows(root, arm)
    papers = rows[rows["row_type"] == "paper"]
    empty = papers[papers["india"].map(indiabasis.is_empty)]
    out = {"india_empty_papers": len(empty), "india_empty_coded_include": int((empty["eligibility"].str.strip() == "include").sum()),
           "india_empty_coded_blank": int((empty["eligibility"].str.strip() == "").sum()),
           "india_empty_coded_exclude": int((empty["eligibility"].str.strip() == "exclude").sum()), "india_basis_rows": len(table)}
    for basis in indiabasis.TABLE_BASES:
        out[f"india_basis_{basis}"] = int((table["basis"] == basis).sum())
    out["held_included_without_india_basis"] = int((held["state"] == "included_without_india_basis").sum())
    out["held_eligibility_blank_without_india_basis"] = int((held["state"] == "eligibility_blank_without_india_basis").sum())
    out.update(source_counts(root, sfx, table))
    out["held_eligibility_blank_rule_cannot_decide"] = int((held["state"] == "eligibility_blank_rule_cannot_decide").sum())
    return out


def _write(root, name, frame):
    path = Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


def build(root=None) -> dict:
    """Run the whole step and write the arm's tables. Returns the counts of the arm and its top-up together. ValueError, nothing written, on any problem."""
    root = Path(ROOT if root is None else root)
    parts, counts = {k: [] for k in ("status", "exclusions", "unresolved", "records", "normalisation", "log")}, {}
    for source, arm in ROUNDS:
        status, exclusions, unresolved, records, normalisation, log, round_counts = reconcile_round(root, arm, source)
        for name, frame in zip(parts, (status, exclusions, unresolved, records, normalisation, log)):
            parts[name].append(frame)
        counts[source] = {**round_counts, **agreement_counts(root, arm), **basis_counts(root, arm)}
    known = set(pd.concat(parts["status"])["paper"])
    stale = sorted(set(correctionnotice.read_optional(root) or {}) - known)
    if stale:
        raise ValueError(f"correction_notices_backward.csv has rows for papers that are in neither round: {stale}: stale rows")
    sfx = {s: arms.names(a).suffix for s, a in ROUNDS}
    frames = {name: pd.concat(frames, ignore_index=True) for name, frames in parts.items()}
    rec.check_names_placed(frames["unresolved"])          # DEV-13's guard, which the registered round has always had: an unplaced name would drop its molecule out of the map (DEV-28, M-3)
    flow_rounds = []
    for (source, arm), status, records in zip(ROUNDS, parts["status"], parts["records"]):
        n = arms.names(arm)
        flow_rounds.append({"source": source, "log": armflow.log_figures(pd.read_csv(root / LOG_FILES[source], dtype=str, keep_default_na=False)),
                            "kept": pd.read_csv(root / n.records, dtype=str, keep_default_na=False),
                            "status": pd.read_csv(root / n.status, dtype=str, keep_default_na=False),
                            "not_obtained": pd.read_csv(root / OUT / f"not_obtained{sfx[source]}.csv", dtype=str, keep_default_na=False),
                            "manifest": pd.read_csv(root / OUT / f"manifest{sfx[source]}.csv", dtype=str, keep_default_na=False),
                            "paper_status": status, "records": records,
                            "retractions": pd.read_csv(root / OUTPUTS / f"retractions{sfx[source]}.csv", dtype=str, keep_default_na=False),      # final review M-5
                            "files": {"log": LOG_FILES[source], "kept": n.records, "status": n.status, "not_obtained": f"data/extraction/not_obtained{sfx[source]}.csv",
                                      "manifest": f"data/extraction/manifest{sfx[source]}.csv", "paper_status": FILES["paper_status"].as_posix(),
                                      "records": FILES["records"].as_posix(), "retractions": f"outputs/retractions{sfx[source]}.csv"}})
    prisma = armflow.flow(flow_rounds)
    names = sorted({m for c in counts.values() for m in c})
    long = [{"source": s, "measure": m, "value": str(counts[s][m])} for s in counts for m in names if m in counts[s]]
    for m in names:
        values = [counts[s][m] for s in counts if m in counts[s]]
        if not m.startswith("agreement_") and all(isinstance(v, int) for v in values) and len(values) == len(counts):      # a sum of percentages or kappas is no figure
            long.append({"source": "all", "measure": m, "value": str(sum(values))})
    for key, frame, columns in (("paper_status", frames["status"], STATUS_COLUMNS), ("exclusions", frames["exclusions"], EXCLUSION_COLUMNS),
                                ("unresolved", frames["unresolved"], UNRESOLVED_COLUMNS), ("records", frames["records"], RECORD_COLUMNS),
                                ("normalisation", frames["normalisation"], NORMALISATION_COLUMNS), ("log", frames["log"], rec.LOG_COLUMNS + ["kind", "source"])):
        _write(root, FILES[key], frame[columns])
    _write(root, FILES["log_public"], public_log(frames["log"][rec.LOG_COLUMNS + ["kind", "source"]]))
    _write(root, FILES["prisma"], prisma)
    _write(root, FILES["counts"], pd.DataFrame(long, columns=["source", "measure", "value"]))
    return counts


def main(argv):
    assert_pem_is_local()
    if argv not in ([], ["basis"]):
        sys.exit("usage: PYTHONPATH=src python src/19_reconcile_backward.py [basis]")
    try:
        if argv:
            table, held = write_basis()
            print(table["basis"].value_counts().to_string(), f"\nheld {len(held)}")
        else:
            counts = build()
            for source, c in counts.items():
                print(source, ", ".join(f"{k} {v}" for k, v in c.items()))
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")


if __name__ == "__main__":
    main(sys.argv[1:])
