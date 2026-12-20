"""Phase 2, step 7: extraction batches for the two reader passes, and their strict collection.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/07_extract_batches.py            write one prompt file per paper, for each pass
  PYTHONPATH=src python src/07_extract_batches.py collect    read both passes back, reconcile, write the four tables
  PYTHONPATH=src python src/07_extract_batches.py --arm              the same for the backward-citation arm (Task 18)
  PYTHONPATH=src python src/07_extract_batches.py collect --arm
  PYTHONPATH=src python src/07_extract_batches.py --topup            the same for the backward arm's top-up (Task 27), into files of its own
  PYTHONPATH=src python src/07_extract_batches.py collect --topup

WHAT IS SENT. Every record of data/screening/ta_kept.csv (route full_text) goes to both readers, whether or not the retraction
check has flagged it: a retraction is applied in code and checked again on the day the tables are fixed, so extraction does
not depend on a verdict that can change. Each paper is one file, `data_raw/extraction/batches/pass1|pass2/<key>.txt` (git-ignored:
they hold third-party text and abstracts), made of `docs/prompts/extract.md` and `docs/EXTRACTION_FORM.md` verbatim (both frozen,
never edited here) and then the paper: a `### <key>` line, a `fulltext: full` or `fulltext: abstract_only` line, and the text (or
the title and abstract). The two passes get identical files: they differ in the reader, not in what it is shown.

TWO VOCABULARIES. Retrieval (`data/fulltext/status.csv`) knows four statuses; `pem.evidence` accepts two (`full`, `abstract_only`;
`link_reports` and `ohat_tier` raise on anything else, and that raise stays). The extraction form's `fulltext_status` records what
the reader was GIVEN, never the retrieval outcome:
  full, abstract_only   sent, and written on the paper row as such
  not_obtained_text     neither a usable text nor an abstract: never sent, never in the papers frame; listed with that reason in
                        data/extraction/not_obtained.csv for the PRISMA box and the exclusion table
  retrieval_failed      must not reach this script (06_fulltext.py exits 1 while any record holds it): a pipeline fault, raised
                        with the records named, never skipped and never turned into another status
Anything else, a kept record with no status row (retrieval unfinished), a `full` record whose text is missing or empty, an
`abstract_only` record with no abstract, a `not_obtained_text` record that has an abstract (a stale status), and a kept record not
routed `full_text` (adjudication unresolved) are refused too. Nothing is written unless all of it is consistent.

WHAT COMES BACK. A reader writes the rows of its paper (header = `pem.evidence.EXTRACT_COLUMNS`) to a CSV in its own folder,
`data_raw/extraction/returned/pass1|pass2/` (any file name; a pass may use one file per paper or one for all). `collect_extraction`
reads a folder strictly: the exact header, whole rows, one paper row per expected paper and nothing for any other paper, a
pesticide and an outcome group on every association row, one association row per paper x pesticide x outcome group, and a
`fulltext_status` that is `full` or `abstract_only` and is the one the reader was given (data/extraction/manifest.csv, written with
the batches, is the record of what each was given; `status.csv` may change later and is not consulted). The slip is refused, not
repaired: a reader that wrote `full` over an abstract would otherwise corrupt the ranking and the not-assessable rating.

RECONCILIATION. `pem.review.reconcile` runs on the keys `paper`, `pesticide_as_named`, `outcome_group` (a paper row has the other
two empty), on the fields in PAPER_FIELDS and ASSOCIATION_FIELDS. The keys are compared without case or spacing, and numbers as
numbers (1.8 is 1.80; 1,200 is 1200; exact, no rounding), State lists without order. Wording is not compared: the free-text
columns (population, design, exposure, outcome, outcome_text, notes) differ in words between any two readers, which would send
every paper to the adjudicator for nothing (population labels have their own reconciling pass, docs/prompts/population_group.md);
`level`, `active`, `cls` and `linked_reports` are set by code; `fulltext_status` is checked against the manifest. A test fails if
a column is in neither list. The wording of those free-text columns has one reader (pass 1's is kept; DEV-6), EXCEPT where it
matters to the code: `pem.evidence.screen` reads `exposure` and `outcome`, so it is run on each pass's paper row and the two verdicts
(keep, reason, layer, also_biomarker) are compared (`rule_disagreements`); a DIFFERENCE routes the paper to adjudication even if every
compared field agrees, and the paper then has NO row in agreed.csv. An error is a verdict: the same error on both passes is no difference.
The rule checks design_group and the yes/no fields before any exclusion, so it cannot run on a paper whose readers left them blank.
Such a paper is routed to adjudication (it has no row in agreed.csv) UNLESS both readers excluded it with the same, non-blank
coded reason: that exclusion does not depend on the rule (it is still sent if the two readers disagree on ANY field: `routed` in rule_unrunnable.csv says only whether the rule routed it). An included paper the rule cannot run on is routed, because nothing else
decides its eligibility. rule_unrunnable.csv lists every such paper, routed or not (column `routed`), for the PRISMA counts. `collect` writes, in data/extraction/ (committed: values, no source text):
  pass1.csv, pass2.csv   each reader's rows as read
  agreed.csv             ALL the rows of every paper that is not routed to adjudication, as the primary reader (pass 1) wrote them (so the
                         free text is its wording). A paper with any line in disagreements.csv, whatever sent it there, has no row here
  rule_unrunnable.csv    the papers the rule cannot run on in either pass, with the errors and the coded eligibility and reason
  disagreements.csv      key, paper, pesticide_as_named, outcome_group, row_type, field, pass1, pass2: one line per differing field,
                         or field `row` (present / absent) where only one reader wrote the row, or `rule_verdict` / `rule:<part>` for the rule check: the input of docs/prompts/adjudicate.md

THE BACKWARD ARM (`--arm`, Task 18) is read by the same two passes, with the same strictness, into files of its own that are never shared
with the registered round (a reader cannot tell which arm it is reading; the pack is byte-for-byte the same shape):
  packs        data_raw/extraction/batches_backward/pass1|pass2/      returned  data_raw/extraction/returned_backward/pass1|pass2/
  manifest     data/extraction/manifest_backward.csv                  not obtained  data/extraction/not_obtained_backward.csv
  collected    data/extraction/{pass1,pass2,agreed,disagreements,rule_unrunnable}_backward.csv
What is read is data/search/records_backward.csv (every row is kept by construction: no ta_kept.csv, no route), the status of
data/fulltext/status_backward.csv and the abstracts of data_raw/backward/abstracts.jsonl (records_backward.csv has no abstract column).
The two-vocabulary rule above applies unchanged, and every refusal listed there applies to the arm, with `status_backward.csv` for `status.csv`.
THE ARM IS DISJOINT FROM THE REGISTERED ROUND, and a build that finds otherwise stops before it writes anything: an arm record that shares
a key, a PMID or a DOI with data/search/records.csv (`14_backward_arm.assert_disjoint`), or a key with the registered round's
data/extraction/manifest.csv, raises. The arm writes only into its own folders and never deletes a file of the registered round's.
OWED TOP-UP. `pem.armgate.read_arm_status` refuses while any arm record is owed a Europe PMC top-up (source `*_unavailable`). That refusal
protects a SETTLED-ABSENCE claim (a record counted as having no open copy); it does not forbid extracting from an abstract that is on disk.
So the arm is read with `carry_forward=True` and the flag is carried, as that module requires: `owed_top_up` (yes/no) is a column of
manifest_backward.csv and of not_obtained_backward.csv. An owed `abstract_only` record is extracted now, from its abstract; if the top-up
later finds a full text, the record's pack is stale: `collect --arm` compares manifest_backward.csv and not_obtained_backward.csv with the
CURRENT status_backward.csv and refuses, naming the records, when a record's status has improved since its pack was written (an
abstract_only record now full, or a not-obtained record now abstract_only or full): it needs a fresh pack and a re-read by both readers. A
status that got worse changes nothing: the reader was shown what the manifest says, and that is what is checked.
An owed `not_obtained_text` record is NOT a settled absence, so it is listed with its own `reason`, `not_obtained_text_owed_top_up`, apart
from the settled `not_obtained_text`: a consumer that counts or groups by `reason` cannot fold it into the settled absences. `owed_top_up`
(yes/no) stays beside it, for it also marks the owed records that were sent. Retrieval_failed is still a pipeline fault, raised.

THE TOP-UP (`--topup`, Task 27, DEV-23) is the records kept from the 21 later candidates of the agreed-route top-up (data/search/records_backward_topup_kept.csv,
`sources` = backward_topup). It is read by the same code, with every refusal above, into files that share none with the arm's (the suffix `_backward_topup`):
  packs        data_raw/extraction/batches_backward_topup/pass1|pass2/      returned  data_raw/extraction/returned_backward_topup/pass1|pass2/
  manifest     data/extraction/manifest_backward_topup.csv                  not obtained  data/extraction/not_obtained_backward_topup.csv
  collected    data/extraction/{pass1,pass2,agreed,disagreements,rule_unrunnable}_backward_topup.csv
status from data/fulltext/status_backward_topup.csv and abstracts from data_raw/backward/abstracts_backward_topup.jsonl (`pem.arms.names` is the one list).
WHY A SEPARATE FOLDER AND NOT MORE PACKS IN THE ARM'S: `write_batches` for the arm wipes the *.txt of its folders and rewrites manifest_backward.csv, and it
refuses once reader rows exist (the 182 packs were read by the Task 21 readers and are the audit record of what they were given). A top-up run touches only the
`_backward_topup` files, so the arm's 182 packs, manifest_backward.csv and not_obtained_backward.csv are byte for byte what the readers were given (a test checks
it). The instruction prefix of a top-up pack is the arm's: both come from `prompt_for`. The top-up must also be disjoint from the 178-record arm (a shared key,
PMID or DOI raises), as the arm is from the registered pool. Reader rows for the top-up (`returned_backward_topup`) are collected by `collect --topup`; nothing
merges them into the arm's collected files, which is the reconcile step's decision.

WHERE THE ARM'S ADJUDICATION AND RECONCILE ARE (Task 28, DEV-24; each line is for `--arm` and `--topup`):
  adjudicators' rows and log   data_raw/extraction/adjudication_backward/returned/adj_b*_{rows,log}.csv                  (the arm: 11 abstract groups and 3 full-text groups, 91 papers)
                               data_raw/extraction/adjudication_backward_topup/returned/adj_btopup_*_{rows,log}.csv       (the top-up: 1 paper)
                               byte-frozen audit record (standing rule 23); `pem.arms` has no entry for them because the suffix is the whole rule: `adjudication<suffix>/returned`
  read by                      `src/19_reconcile_backward.py` through `09_reconcile.load_inputs` (`pem.rereadmerge.read_returned`, `merge_reread` with no re-read, and
                               `settle_agreed`, which resolves a paper both readers agreed on that the rule routed: pmid:16967829 and pmid:37570770 are on the adjudicated route only)
  written to                   data/extraction/{paper_status,records,exclusions,unresolved,reconcile_counts}_backward.csv, outputs/{prisma,log_normalisation}_backward.csv (both rounds in
                               one file, a `source` column telling them apart: `backward` or `backward_topup`); data/extraction/adjudication_log_backward.csv is NOT committed
  its own tables               data/extraction/{india_basis,provisional,zero_row_includes,eligibility_overrides}_backward.csv (the arm only: the top-up has none)
The registered round's records.csv, paper_status.csv, exclusions.csv, unresolved.csv and reconcile_counts.csv are never read or written by the arm's reconcile.
"""
import csv
import math
import re
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.armgate import read_arm_status
from pem.arms import names
from pem.evidence import ASSOCIATION_COLUMNS, EXTRACT_COLUMNS, PAPER_COLUMNS, screen
from pem.fulltext import _file_name
from pem.review import reconcile

ROOT = Path(__file__).resolve().parents[1]
PASSES = (1, 2)
SENT_STATUSES = ("full", "abstract_only")                      # what `pem.evidence._FULLTEXT_RANK` accepts, and so all a reader is given
KNOWN_STATUSES = SENT_STATUSES + ("not_obtained_text", "retrieval_failed")
KEYS = ["paper", "pesticide_as_named", "outcome_group"]
MANIFEST_COLUMNS = ["key", "file", "fulltext_status"]
ARM_MANIFEST_COLUMNS = MANIFEST_COLUMNS + ["owed_top_up"]
OWED_REASON = "not_obtained_text_owed_top_up"    # the arm's owed not-obtained records: not a settled absence, so not `not_obtained_text`
STATUS_RANK = {"not_obtained_text": 0, "abstract_only": 1, "full": 2}   # what a reader can be given, worst to best
COLLECTED = ("pass1", "pass2", "agreed", "disagreements", "rule_unrunnable")
DISAGREEMENT_COLUMNS = ["key", "paper", "pesticide_as_named", "outcome_group", "row_type", "field", "pass1", "pass2"]
USAGE = ("usage: PYTHONPATH=src python src/07_extract_batches.py [collect] [--arm | --topup]  (no `collect`: write the packs; `--arm`: the "
         "backward-citation arm instead of the registered round; `--topup`: the arm's top-up, into files of its own)")

PAPER_FIELDS = ["language", "report_type", "india", "diaspora", "human", "review", "multi_country", "india_separable",
                "design_group", "comparison", "state", "period", "n_total", "exposure_route", "exposure_method", "layer",
                "eligibility", "reason", "rob_confounding", "rob_exposure", "rob_outcome", "bm_comparison", "bm_lab_blinded",
                "bm_n_adequate", "bm_smoking_age"]
ASSOCIATION_FIELDS = ["effect_measure", "estimate", "ci_low", "ci_high", "direction", "direction_rule"]
NOT_COMPARED = {  # column -> why two readers' values for it are not tested for equality
    "paper": "a key", "row_type": "decides which fields are compared", "pesticide_as_named": "a key", "outcome_group": "a key",
    "fulltext_status": "what the reader was given: checked against the manifest",
    "population": "free text; the population-label pass reconciles it", "design": "free text (design_group is compared)",
    "exposure": "free text", "outcome": "free text", "outcome_text": "free text", "notes": "free text",
    "linked_reports": "filled by code (pem.evidence.link_reports)", "active": "filled by code (pem.names.resolve)",
    "cls": "filled by code (pem.names.resolve)", "level": "overwritten by code (pem.names.resolve)"}
NUMERIC = ("n_total", "estimate", "ci_low", "ci_high")


# ---- the prompt ------------------------------------------------------------------------------------------------------

def _protocol_text():
    docs = ROOT / "docs"
    return ((docs / "prompts" / "extract.md").read_text(encoding="utf-8").strip(),
            (docs / "EXTRACTION_FORM.md").read_text(encoding="utf-8").strip())


def _defuse(text):
    """A line of a paper's text that begins with `#` cannot start a line that looks like a `### key` header."""
    return re.sub(r"(?m)^([ \t]*)#", r"\1\\#", text)


def prompt_for(paper: dict) -> str:
    """The text sent to a reader for one paper: the frozen extraction prompt and form, then the paper.

    `paper` has `key`, `fulltext_status` (`full` or `abstract_only`, nothing else), `text` (the full text, for `full`),
    `abstract` and optionally `title` (shown with the abstract of an abstract-only paper). ValueError for any other status
    (a retrieval_failed one is named as a pipeline fault), for a `full` paper with no text and an `abstract_only` paper with no
    abstract: a prompt must never describe what the reader was not given."""
    key, status = str(paper.get("key") or "").strip(), str(paper.get("fulltext_status") or "").strip()
    if not key:
        raise ValueError("a paper needs a key")
    if status == "retrieval_failed":
        raise ValueError(f"{key}: retrieval_failed reached the extraction step: a pipeline fault (06_fulltext.py must finish "
                         "first); the record is not sent and is not given another status")
    if status not in SENT_STATUSES:
        raise ValueError(f"{key}: a paper is sent as full or abstract_only, not {status!r}")
    protocol, form = _protocol_text()
    head = f"{protocol}\n\n---\n\n{form}\n\n---\n\nThe paper to read follows; its key is on the `###` line.\n\n### {key}\nfulltext: {status}\n"
    if status == "full":
        text = str(paper.get("text") or "").strip()
        if not text:
            raise ValueError(f"{key}: marked full but there is no text to send")
        return head + _defuse(text) + "\n"
    abstract = " ".join(str(paper.get("abstract") or "").split())
    if not abstract:
        raise ValueError(f"{key}: marked abstract_only but there is no abstract to send")
    title = " ".join(str(paper.get("title") or "").split())
    return head + (f"TITLE: {title}\n" if title else "") + f"ABSTRACT: {abstract}\n"


# ---- what is sent ----------------------------------------------------------------------------------------------------

def _paths(root, arm=False):
    """Every path of one round. The arm's are parallel to the registered round's and share none of them (`_backward` suffix)."""
    root = Path(root)
    sfx = names(arm).suffix if arm else ""
    out = root / "data" / "extraction"
    paths = {"kept": root / "data" / "screening" / "ta_kept.csv", "status": root / "data" / "fulltext" / "status.csv",
             "table": root / "data" / "search" / "records.csv", "raw": root / "data_raw" / "search" / "records.jsonl",
             "out": out, "manifest": out / f"manifest{sfx}.csv", "not_obtained": out / f"not_obtained{sfx}.csv",
             "collected": {name: out / f"{name}{sfx}.csv" for name in COLLECTED},
             "batches": {n: root / "data_raw" / "extraction" / f"batches{sfx}" / f"pass{n}" for n in PASSES},
             "returned": {n: root / "data_raw" / "extraction" / f"returned{sfx}" / f"pass{n}" for n in PASSES}}
    if arm:   # the arm has no ta_kept.csv: all of its records table is kept (records_backward.csv; the top-up's: records_backward_topup_kept.csv)
        files = names(arm)
        paths.update(kept=root / files.records, table=root / files.records, status=root / files.status, raw=root / files.abstracts)
    return paths


def _read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _assert_arm_disjoint(root, arm_table, arm=True):
    """Raise RuntimeError unless the arm shares no key, PMID or DOI with the registered pool (data/search/records.csv, which
    `14_backward_arm.assert_disjoint` compares) and no key with the registered round's manifest (what was actually sent). The top-up
    (`arm` = "topup") must also share none with the 178-record arm (records_backward.csv) nor a key with its manifest."""
    import importlib
    registered = _paths(root)
    if not registered["table"].exists():
        raise RuntimeError(f"{registered['table']} is missing: the arm cannot be checked against the registered pool. Nothing was written")
    importlib.import_module("14_backward_arm").assert_disjoint(arm_table, _read(registered["table"]))
    if registered["manifest"].exists():
        shared = sorted(set(arm_table["key"]) & set(_read(registered["manifest"])["key"]))
        if shared:
            raise RuntimeError(f"{len(shared)} arm record(s) are already in the registered round's manifest, e.g. {shared[:3]}: the arm "
                               "is disjoint from the registered round. Nothing was written")
    if arm == "topup":
        theirs = _paths(root, arm=True)
        importlib.import_module("14_backward_arm").assert_disjoint(arm_table, _read(theirs["table"]), "178-record arm")
        if theirs["manifest"].exists():
            shared = sorted(set(arm_table["key"]) & set(_read(theirs["manifest"])["key"]))
            if shared:
                raise RuntimeError(f"{len(shared)} top-up record(s) are already in the arm's manifest, e.g. {shared[:3]}: the top-up is "
                                   "disjoint from the arm. Nothing was written")


def _load(root, arm=False):
    """(papers, not_obtained, owed): see `load_papers`; `owed` is the set of keys owed a Europe PMC top-up (arm only; empty otherwise)."""
    import json
    paths = _paths(root, arm)
    root = Path(root)
    for name in ("kept", "status", "table", "raw"):
        if not paths[name].exists():
            raise RuntimeError(f"{paths[name]} is missing; the earlier steps must finish first. Nothing was written")
    kept = _read(paths["kept"])
    owed = set()
    if arm:
        if kept["key"].duplicated().any():
            raise RuntimeError(f"{paths['kept'].name} lists a record twice: {sorted(kept[kept['key'].duplicated()]['key'])[:5]}")
        _assert_arm_disjoint(root, kept, arm)
        status = read_arm_status(root, carry_forward=True, status_file=names(arm).status)       # carry_forward: see THE BACKWARD ARM, OWED TOP-UP, in the docstring
        owed = set(status.loc[status["owed_top_up"], "key"])
    else:
        status = _read(paths["status"])
        bad_route = kept[kept["route"] != "full_text"]
        if len(bad_route):
            raise RuntimeError("records kept but not routed full_text (the adjudication is unresolved): "
                               + ", ".join(f"{k} ({r})" for k, r in zip(bad_route["key"], bad_route["route"])))
    if status["key"].duplicated().any():
        raise RuntimeError(f"{paths['status'].name} lists a record twice: {sorted(status[status['key'].duplicated()]['key'])[:5]}")
    by_key = status.set_index("key").to_dict("index")
    absent = [k for k in kept["key"] if k not in by_key]
    if absent:
        raise RuntimeError(f"{len(absent)} kept records have no row in {paths['status'].name} (full-text retrieval is not "
                           f"finished), for example {absent[:10]}. Nothing was written")
    failed = [k for k in kept["key"] if by_key[k]["fulltext_status"] == "retrieval_failed"]
    if failed:
        raise RuntimeError(f"PIPELINE FAULT: retrieval_failed for {len(failed)} records, {', '.join(failed)}. 06_fulltext.py "
                           f"{'--arm ' if arm else ''}exits 1 while any record holds it: run it again until none does. They are not sent and not "
                           "given another status. Nothing was written")
    unknown = [(k, by_key[k]["fulltext_status"]) for k in kept["key"] if by_key[k]["fulltext_status"] not in KNOWN_STATUSES]
    if unknown:
        raise RuntimeError("a fulltext_status outside " + "/".join(KNOWN_STATUSES) + ": " + ", ".join(f"{k} is {s!r}" for k, s in unknown))
    titles = dict(zip(*(_read(paths["table"])[c] for c in ("key", "title"))))
    abstracts = {}
    with open(paths["raw"], encoding="utf-8") as handle:
        for row in (json.loads(line) for line in handle if line.strip()):
            abstracts[row["key"]] = row.get("abstract") or ""
    papers, not_obtained, faults = [], [], []
    for key in kept["key"]:
        state, abstract = by_key[key]["fulltext_status"], abstracts.get(key, "")
        if state == "not_obtained_text":
            if abstract.strip():
                faults.append(f"{key}: status not_obtained_text but an abstract is held (re-run 06_fulltext.py: it would be abstract_only)")
            else:
                not_obtained.append(key)
            continue
        text = ""
        if state == "full":
            path = by_key[key]["path"]
            file = root / path if path else None
            text = file.read_text(encoding="utf-8") if file is not None and file.is_file() else ""
            if not text.strip():
                faults.append(f"{key}: status full but its text ({path or 'no path'}) is missing or empty")
        elif not abstract.strip():
            faults.append(f"{key}: status abstract_only but no abstract is held")
        papers.append({"key": key, "fulltext_status": state, "text": text, "abstract": abstract, "title": titles.get(key, "")})
    if faults:
        raise RuntimeError("; ".join(faults) + ". Nothing was written")
    return papers, not_obtained, owed


def load_papers(root, arm=False):
    """(papers, not_obtained): the papers to send, in ta_kept order (the arm: records_backward.csv order), each {key,
    fulltext_status, text, abstract, title} with fulltext_status `full` or `abstract_only` only, and the keys that have neither text
    nor abstract (excluded before extraction as `not_obtained_text`). RuntimeError, naming the records, on anything inconsistent
    (see the module docstring); `arm=True` reads the backward-citation arm instead and refuses an arm that is not disjoint from the
    registered round."""
    papers, not_obtained, _ = _load(root, arm)
    return papers, not_obtained


def _returned_files(paths):
    return sorted(p for folder in paths["returned"].values() if folder.exists() for p in folder.glob("*.csv"))


def write_batches(root=ROOT, arm=False):
    """Write one prompt file per paper for each pass, the manifest (key, file, fulltext_status: what each reader was given,
    no text) and not_obtained.csv; return the manifest. RuntimeError, nothing written, if a reader's rows already exist (writing
    again would orphan them) or load_papers finds a fault. `arm=True` writes the backward-citation arm's files (the `_backward`
    paths), whose manifest and not_obtained.csv also carry `owed_top_up` (yes/no, see the module docstring)."""
    paths = _paths(root, arm)
    papers, not_obtained, owed = _load(root, arm)
    returned = _returned_files(paths)
    if returned:
        raise RuntimeError(f"reader rows already exist ({len(returned)} files, for example {returned[0]}); writing the batches "
                           "again would orphan them. Nothing was written")
    files = {p["key"]: f"{_file_name(p['key'])}.txt" for p in papers}
    if len(set(files.values())) != len(files):
        raise RuntimeError("two record keys give one file name; nothing was written")
    prompts = {p["key"]: prompt_for(p) for p in papers}
    flag = lambda key: "yes" if key in owed else "no"  # noqa: E731
    if arm:
        manifest = pd.DataFrame([(p["key"], files[p["key"]], p["fulltext_status"], flag(p["key"])) for p in papers],
                                columns=ARM_MANIFEST_COLUMNS)
    else:
        manifest = pd.DataFrame([(p["key"], files[p["key"]], p["fulltext_status"]) for p in papers], columns=MANIFEST_COLUMNS)
    for folder in paths["batches"].values():
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.txt"):
            old.unlink()
        for key, name in files.items():
            (folder / name).write_text(prompts[key], encoding="utf-8", newline="\n")
    paths["out"].mkdir(parents=True, exist_ok=True)
    manifest.to_csv(paths["manifest"], index=False, encoding="utf-8", lineterminator="\n")
    missing = pd.DataFrame({"key": not_obtained, "reason": "not_obtained_text"}, columns=["key", "reason"])
    if arm:
        missing["reason"] = [OWED_REASON if k in owed else "not_obtained_text" for k in not_obtained]
        missing["owed_top_up"] = [flag(k) for k in not_obtained]
    missing.to_csv(paths["not_obtained"], index=False, encoding="utf-8", lineterminator="\n")
    return manifest


# ---- what comes back -------------------------------------------------------------------------------------------------

def _norm(value):
    return " ".join(str(value).split()).lower()


def collect_extraction(folder, expected, fulltext_status=None) -> pd.DataFrame:
    """The rows of every CSV in a pass folder as one frame (columns EXTRACT_COLUMNS, text, paper rows first within a paper,
    papers in `expected` order). ValueError, naming file, paper or line, unless: the folder holds a CSV; each CSV has exactly the
    columns of the form and whole rows; every row is `paper` or `association` for an expected paper; every expected paper has
    exactly one paper row; association rows name a pesticide and an outcome group and do not repeat one (case and spacing
    aside); every paper row's fulltext_status is `full` or `abstract_only` and, where `fulltext_status` (paper -> what the
    reader was given) is passed, that one. All the problems found are reported together."""
    folder = Path(folder)
    files = sorted(folder.glob("*.csv")) if folder.is_dir() else []
    if not files:
        raise ValueError(f"no CSV in {folder}")
    expected = list(expected)
    if not expected:
        raise ValueError("no papers are expected")
    problems, rows = [], []
    for path in files:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            header = [h.strip() for h in next(reader, [])]
            if sorted(header) != sorted(EXTRACT_COLUMNS):
                lacking, extra = [c for c in EXTRACT_COLUMNS if c not in header], [c for c in header if c not in EXTRACT_COLUMNS]
                raise ValueError(f"{path.name}: the header is not the extraction form: missing columns {lacking}, "
                                 f"extra columns {extra}")
            for cells in reader:
                if not cells:
                    continue
                if len(cells) != len(header):
                    problems.append(f"{path.name} line {reader.line_num} is cut off or has extra cells "
                                    f"({len(cells)} cells, the header has {len(header)}; first cell {cells[0]!r})")
                    continue
                rows.append({**dict(zip(header, (c.strip() for c in cells))), "_file": path.name})
    papers, seen = {}, set()
    for row in rows:
        paper, kind = row["paper"], row["row_type"]
        if kind not in ("paper", "association"):
            problems.append(f"{row['_file']}: row_type must be paper or association, not {kind!r} (paper {paper!r})")
            continue
        if not paper or paper not in expected:
            problems.append(f"{row['_file']}: unexpected paper {paper!r}, not one of the {len(expected)} sent")
            continue
        if kind == "paper":
            papers[paper] = papers.get(paper, 0) + 1
            state = row["fulltext_status"].lower()
            row["fulltext_status"] = state
            if state not in SENT_STATUSES:
                problems.append(f"{paper}: fulltext_status must be full or abstract_only (what the reader was given), not {state!r}")
            elif fulltext_status is not None and fulltext_status.get(paper) != state:
                problems.append(f"{paper}: fulltext_status is {state!r} but the reader was given {fulltext_status.get(paper)!r}")
        else:
            for name in ("pesticide_as_named", "outcome_group"):
                if not row[name]:
                    problems.append(f"{paper}: an association row has an empty {name}")
            key = (paper, _norm(row["pesticide_as_named"]), _norm(row["outcome_group"]))
            if key in seen:
                problems.append(f"{paper}: two association rows for {key[1]} x {key[2]}")
            seen.add(key)
    for paper, count in papers.items():
        if count > 1:
            problems.append(f"{paper}: more than one paper row ({count})")
    absent = [p for p in expected if p not in papers]
    if absent:
        problems.append(f"{len(absent)} papers missing a paper row, for example {absent[:5]}")
    if problems:
        raise ValueError("; ".join(problems))
    order = {p: i for i, p in enumerate(expected)}
    frame = pd.DataFrame(rows)
    frame["_order"] = frame["paper"].map(order)
    frame["_assoc"] = (frame["row_type"] == "association").astype(int)
    frame = frame.sort_values(["_order", "_assoc"], kind="stable")
    return frame[EXTRACT_COLUMNS].reset_index(drop=True)


# ---- reconciling the two passes --------------------------------------------------------------------------------------

def _number(text):
    try:
        value = float(text.replace(",", ""))
    except ValueError:
        return text
    return repr(value) if math.isfinite(value) else text


def _canonical(field, value):
    text = " ".join(str(value).split())
    if field in NUMERIC:
        return _number(text)
    if field == "state":
        return "; ".join(sorted(p for p in (s.strip().lower() for s in re.split(r"[;,]", text)) if p))
    return text


def _prepared(frame, fields):
    """The frame the comparison runs on: keys without case or spacing, the compared fields in canonical form."""
    out = frame[["row_type"] + KEYS].copy()
    for name in ("pesticide_as_named", "outcome_group"):
        out[name] = out[name].map(_norm)
    out["paper"] = frame["paper"]
    for name in fields:
        out[name] = frame[name].map(lambda v, n=name: _canonical(n, v))
    return out


def _tuple(row):
    return (row["paper"], _norm(row["pesticide_as_named"]), _norm(row["outcome_group"]))


RULE_PARTS = ("keep", "reason", "layer", "also_biomarker")


def rule_verdict(row):
    """The verdict of `pem.evidence.screen` on one reader's paper row, as {keep, reason, layer, also_biomarker} text, or
    {"error": message} if the rule cannot run on the row (a required yes/no field that is neither, an unknown design group).
    The rule reads the free-text `exposure` and `outcome` (poisoning words, outcome classification) and the coded
    `design_group` (the rule's `design`), so two readers who code alike can still land in different places (DEV-6)."""
    try:
        out = screen({**row, "design": row["design_group"]})
    except (ValueError, KeyError, TypeError) as err:
        return {"error": f"{type(err).__name__}: {err}"}
    return {part: str(out[part]) for part in RULE_PARTS}


def _verdict_text(verdict):
    return f"error: {verdict['error']}" if "error" in verdict else " ".join(f"{p}={verdict[p]}" for p in RULE_PARTS)


def _excluded_alike(one, two):
    """Both readers coded the paper `exclude` with the same, non-blank reason: an exclusion that stands on their own coded
    reason and does not depend on the rule's verdict."""
    a, b = (_norm(one["eligibility"]), _norm(one["reason"])), (_norm(two["eligibility"]), _norm(two["reason"]))
    return a == b and a[0] == "exclude" and a[1] != ""


def _rule_routes(first, second, one, two):
    """Whether a paper goes to adjudication on the rule: the verdicts differ, or the rule could not run on it (an error is a
    verdict, and the same error twice is no difference) UNLESS both readers excluded it alike. An included paper the rule cannot
    run on is routed because nothing else decides its eligibility."""
    if first != second:
        return True
    return "error" in first and not _excluded_alike(one, two)


def rule_disagreements(pass1, pass2):
    """Lines (DISAGREEMENT_COLUMNS) for each paper the rule routes (`_rule_routes`): one `rule_verdict` line carrying both whole
    verdicts, then one `rule:<part>` line for each part that differs. Two identical verdicts do not route, and neither do two
    identical errors on a paper both readers excluded alike; the same error on a paper either reader included, or whose codes
    differ or are blank, does (the error is named in the line)."""
    lines = []
    two = {r["paper"]: r for r in pass2[pass2["row_type"] == "paper"].to_dict("records")}
    for row in pass1[pass1["row_type"] == "paper"].to_dict("records"):
        first, second = rule_verdict(row), rule_verdict(two[row["paper"]])
        if not _rule_routes(first, second, row, two[row["paper"]]):
            continue
        base = {"key": row["paper"], "paper": row["paper"], "pesticide_as_named": "", "outcome_group": "", "row_type": "paper"}
        lines.append({**base, "field": "rule_verdict", "pass1": _verdict_text(first), "pass2": _verdict_text(second)})
        if "error" not in first and "error" not in second:
            lines += [{**base, "field": f"rule:{part}", "pass1": first[part], "pass2": second[part]}
                      for part in RULE_PARTS if first[part] != second[part]]
    return lines


UNRUNNABLE_COLUMNS = ["paper", "pass1_error", "pass2_error", "eligibility1", "reason1", "eligibility2", "reason2", "routed"]


def unrunnable_papers(pass1, pass2):
    """Every paper on which the eligibility rule cannot run in EITHER pass (a required yes/no field or the design group is not
    usable: `eligible` checks them before any exclusion), routed or not, as a frame of UNRUNNABLE_COLUMNS: the error of each pass
    (empty where the rule ran), the readers' coded eligibility and reason, and `routed` (yes: the eligibility rule routed it, so it
    is in disagreements.csv for adjudication; no: the rule did not route it, because both readers excluded it alike. A `no` paper is still sent to adjudication, and so
    is in disagreements.csv, if the readers disagree on ANY field; 09_reconcile.py `check_sources` allows that). The PRISMA flow needs the total, and `routed`
    keeps the two uses apart."""
    two = {r["paper"]: r for r in pass2[pass2["row_type"] == "paper"].to_dict("records")}
    rows = []
    for row in pass1[pass1["row_type"] == "paper"].to_dict("records"):
        other = two[row["paper"]]
        first, second = rule_verdict(row), rule_verdict(other)
        if "error" in first or "error" in second:
            rows.append({"paper": row["paper"], "pass1_error": first.get("error", ""), "pass2_error": second.get("error", ""),
                         "eligibility1": row["eligibility"], "reason1": row["reason"],
                         "eligibility2": other["eligibility"], "reason2": other["reason"],
                         "routed": "yes" if _rule_routes(first, second, row, other) else "no"})
    return pd.DataFrame(rows, columns=UNRUNNABLE_COLUMNS)


def reconcile_passes(pass1, pass2):
    """(agreed, disagreements) for two collected frames: `agreed` every row, as the primary reader wrote it, of each paper with no disagreement line at all (EXTRACT_COLUMNS,
    in the order the reader wrote them), `disagreements` the long frame of DISAGREEMENT_COLUMNS."""
    untreated = [c for c in EXTRACT_COLUMNS if c not in NOT_COMPARED and c not in PAPER_FIELDS and c not in ASSOCIATION_FIELDS]
    if untreated:                                    # a raise, not an assert: this is the guard that every column was decided
        raise ValueError(f"extraction columns neither compared nor deliberately left out: {untreated}")
    originals = {n: {(r["row_type"],) + _tuple(r): r for r in f.to_dict("records")} for n, f in ((1, pass1), (2, pass2))}
    agreed_keys, lines = set(), []
    for kind, fields in (("paper", PAPER_FIELDS), ("association", ASSOCIATION_FIELDS)):
        one, two = (_prepared(f[f["row_type"] == kind], fields) for f in (pass1, pass2))
        agreed, disputed = reconcile(one, two, KEYS, fields)
        agreed_keys |= {(kind, *tuple(r)) for r in agreed[KEYS].itertuples(index=False, name=None)}
        for rec in disputed.to_dict("records"):
            tup = (rec["paper"], rec["pesticide_as_named"], rec["outcome_group"])
            first, second = originals[1].get((kind,) + tup), originals[2].get((kind,) + tup)
            source = first or second
            base = {"key": " | ".join(p for p in (source["paper"], source["pesticide_as_named"], source["outcome_group"]) if p),
                    "paper": source["paper"], "pesticide_as_named": source["pesticide_as_named"],
                    "outcome_group": source["outcome_group"], "row_type": kind}
            if first is None or second is None:
                lines.append({**base, "field": "row", "pass1": "present" if first else "absent", "pass2": "present" if second else "absent"})
                continue
            for name in fields:
                if _norm(rec[name]) != _norm(rec[name + "_2"]):
                    lines.append({**base, "field": name, "pass1": first[name], "pass2": second[name]})
    by_rule = rule_disagreements(pass1, pass2)          # a paper whose rule verdicts differ is not agreed, whatever its coded fields say
    lines += by_rule
    # The invariant, kept here with the producer: a paper with ANY line in the disagreements (a coded field, a missing row, a rule
    # verdict, an unrunnable rule) is going to adjudication, which rewrites ALL its rows, so it contributes no row at all to the
    # agreed set until it is adjudicated. agreed.csv therefore means "settled" by construction.
    routed = {line["paper"] for line in lines}
    keep = [i for i, r in enumerate(pass1.to_dict("records"))
            if r["paper"] not in routed and (r["row_type"],) + _tuple(r) in agreed_keys]
    return pass1.iloc[keep].reset_index(drop=True), pd.DataFrame(lines, columns=DISAGREEMENT_COLUMNS)


# The pointers of the stale-pack refusal are DECLARED here and the message is formatted from them: name -> (kind, value). A test resolves every
# declared pointer (a module attribute, a file, a deviation row, an identifier of this module) and requires that the template uses each one
# and that its prose, which is everything outside the `{fields}`, carries no path, file name, identifier, digit or backtick of its own. So a
# pointer reaches the message only through this table; the one thing that can still slip into prose is a single bare word.
REREAD_POINTERS = {
    "status_file": ("file", "data/fulltext/status_backward.csv"),
    "not_obtained_file": ("file", "data/extraction/not_obtained_backward.csv"),
    "folder": ("planned_folder", "data_raw/extraction/reread_backward/"),
    "registered_folder": ("registered_folder", "data_raw/extraction/reread/"),
    "merge": ("attribute", "pem.rereadmerge.merge_reread"),
    "runner": ("hardwired_file", "src/15_reread_merge.py"),
    "coverage": ("hardwired_file", "src/14f_backward_coverage.py"),
    "precedent": ("deviation", "DEV-11"),
    "deviations": ("file", "docs/DEVIATIONS.md"),
    "write": ("identifier", "write_batches"),
}
STALE_PACK_TEMPLATE = (
    "{count} arm record(s) have a better status in {status_file} than when their packs were written: {records}. "
    "Each was read from less than is now held (or never read, if listed in {not_obtained_file}), so each needs a FRESH PACK and a "
    "RE-READ by both readers. Nothing was collected. "
    "WHAT TO DO: leave the returned rows where they are (never edit or delete them: they are the audit record); put the fresh pack for "
    "just these records in {folder} (not {registered_folder}, the registered round's); adjudicate that re-read on its own; {merge} then "
    "supersedes the original rows at READ time, never in place. The precedent is {precedent} in {deviations}. "
    "NOT YET WIRED FOR THE ARM: no command writes that pack ({write} refuses while returned rows exist), and {runner} and {coverage} "
    "hard-code the registered folders.")


def stale_pack_message(records):
    """The refusal text for `records`, a list of (key, was, now), formatted from REREAD_POINTERS: no pointer is typed into the prose."""
    shown = "; ".join(f"{k} was {was!r}, is now {state!r}" for k, was, state in records[:10]) + (" ..." if len(records) > 10 else "")
    return STALE_PACK_TEMPLATE.format(count=len(records), records=shown, **{n: v for n, (_, v) in REREAD_POINTERS.items()})


def assert_arm_packs_not_stale(root, manifest, arm=True):
    """ValueError, naming the records and what to do, if the arm's CURRENT status_backward.csv is better than what the packs were
    written from: a record the manifest sent as abstract_only that is now `full`, or one listed in not_obtained_backward.csv (never
    sent) that is now abstract_only or full. A worse status is not drift (the manifest is the record of what each reader was given)."""
    paths = _paths(root, arm=arm)
    if not paths["status"].exists():
        raise ValueError(f"{paths['status']} is missing: whether the arm's packs are stale cannot be checked, so nothing is collected")
    now = dict(zip(*(read_arm_status(root, carry_forward=True, status_file=names(arm).status)[c] for c in ("key", "fulltext_status"))))
    given = dict(zip(manifest["key"], manifest["fulltext_status"]))
    if paths["not_obtained"].exists():
        given.update({k: "not_obtained_text" for k in _read(paths["not_obtained"])["key"]})
    better = sorted((k, was, now[k]) for k, was in given.items()
                    if k in now and STATUS_RANK.get(now[k], -1) > STATUS_RANK.get(was, -1))
    if better:
        raise ValueError(stale_pack_message(better))


def collect_passes(root=ROOT, arm=False):
    """Read both passes strictly against the manifest, reconcile, and write data/extraction/pass1.csv, pass2.csv, agreed.csv and
    disagreements.csv (and rule_unrunnable.csv). Nothing is written unless both passes are complete and well formed (ValueError
    naming the pass). Returns the counts. `arm=True` does the same for the backward-citation arm: its returned folders, its
    manifest_backward.csv, and outputs named `<name>_backward.csv` (the registered round's files are never touched)."""
    paths = _paths(root, arm)
    if not paths["manifest"].exists():
        raise ValueError(f"the batch manifest {paths['manifest']} does not exist; write the batches first")
    manifest = _read(paths["manifest"])
    if arm:
        assert_arm_packs_not_stale(root, manifest, arm)
    sent = dict(zip(manifest["key"], manifest["fulltext_status"]))
    frames = {}
    for number in PASSES:
        try:
            frames[number] = collect_extraction(paths["returned"][number], list(manifest["key"]), fulltext_status=sent)
        except ValueError as err:
            raise ValueError(f"pass {number}: {err}") from err
    agreed, disagreements = reconcile_passes(frames[1], frames[2])
    unrunnable = unrunnable_papers(frames[1], frames[2])
    paths["out"].mkdir(parents=True, exist_ok=True)
    for name, frame in (("pass1", frames[1]), ("pass2", frames[2]), ("agreed", agreed),
                        ("disagreements", disagreements), ("rule_unrunnable", unrunnable)):
        frame.to_csv(paths["collected"][name], index=False, encoding="utf-8", lineterminator="\n")
    disputed_rows = len(disagreements.drop_duplicates(["key", "row_type"]))
    return {"papers": len(manifest), "rows": {n: len(f) for n, f in frames.items()}, "agreed": len(agreed),
            "disputed_rows": disputed_rows, "rule_disputed_papers": int((disagreements["field"] == "rule_verdict").sum()), "rule_unrunnable": len(unrunnable), "disagreement_lines": len(disagreements),
            "by_field": disagreements["field"].value_counts().to_dict()}


def main(argv):
    assert_pem_is_local()
    if sorted(argv) not in ([], ["collect"], ["--arm"], ["--arm", "collect"], ["--topup"], ["--topup", "collect"]):
        sys.exit(USAGE)
    arm, collect = ("topup" if "--topup" in argv else "--arm" in argv), "collect" in argv
    try:
        if collect:
            summary = collect_passes(ROOT, arm=arm)
            print(f"{summary['papers']} papers; rows pass1 {summary['rows'][1]}, pass2 {summary['rows'][2]}; agreed {summary['agreed']}; "
                  f"{summary['disputed_rows']} rows disputed ({summary['disagreement_lines']} lines) {summary['by_field']}; rule could not run on "
                  f"{summary['rule_unrunnable']} ({_paths(ROOT, arm)['collected']['rule_unrunnable'].relative_to(ROOT).as_posix()})")
        else:
            paths = _paths(ROOT, arm)
            manifest = write_batches(ROOT, arm=arm)
            not_obtained = pd.read_csv(paths["not_obtained"], dtype=str, keep_default_na=False)
            counts = manifest["fulltext_status"].value_counts().to_dict()
            print(f"{len(manifest)} papers sent to each pass ({counts}); {len(not_obtained)} not obtained (neither text nor "
                  f"abstract), excluded before extraction: {paths['not_obtained'].relative_to(ROOT).as_posix()}")
            if arm:
                print(f"{int((manifest['owed_top_up'] == 'yes').sum())} sent and {int((not_obtained['owed_top_up'] == 'yes').sum())} "
                      "not obtained are owed a Europe PMC top-up (owed_top_up = yes): not settled absences; of the "
                      f"{len(not_obtained)} not obtained, {int((not_obtained['reason'] == 'not_obtained_text').sum())} are settled "
                      f"(reason not_obtained_text) and {int((not_obtained['reason'] == OWED_REASON).sum())} are owed (reason {OWED_REASON})")
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")


if __name__ == "__main__":
    main(sys.argv[1:])
