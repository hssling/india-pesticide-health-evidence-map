"""Phase 2, Task 33 (DEV-30): the risk-of-bias redo. The author check found `rob_tier` wrong on 4 of 60 records (6.7%, above the plan's 5%); the plan says the field is then redone across all records and the redo logged.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/21_rob_redo.py packs      freeze the scope (data/extraction/rob_redo_scope.csv) and write one pack per paper, the reader groups and the reader brief (data_raw/rob_redo/)
  PYTHONPATH=src python src/21_rob_redo.py compare    collect readers A and B strictly, compare them by code, print the agreement, and write the adjudicator's packs for the items they differ on
  PYTHONPATH=src python src/21_rob_redo.py apply      collect the adjudicator, write data/extraction/rob_redo_items.csv and rob_redo_tiers.csv (then re-run 09, 19, 20, 11 and 12)
  PYTHONPATH=src python src/21_rob_redo.py check      after the rebuild: every scope record carries its `tier_after` in records_combined.csv (and in records.csv / records_backward.csv where it is)

SCOPE. Every paper with a tiered (1, 2 or 3) record in data/extraction/records_combined.csv: a main-layer full-text paper (26 papers, 95 records at the start). Not the biomarker records (`checklist`) and not an
abstract-only paper (`not_assessable` by rule, whatever the ratings: that stays by rule and is reported as a limitation). The scope is written once, from the tables as they stand BEFORE the redo, and is
frozen: `tier_before` is read from it afterwards, never from tables the redo itself changes.

WHAT A READER IS GIVEN. One pack per paper (data_raw/rob_redo/packs/, git-ignored: it holds third-party text): the frozen `docs/prompts/rob_redo.md`, then the paper's text exactly as `07_extract_batches.prompt_for`
renders it for the extraction (the repaired text for the four papers that were read again). Readers A (sonnet) and B (haiku) are given the SAME files and nothing else: no earlier rating, no extraction output,
no other reader's rating, no author-check answer. The packs are grouped into batches of consecutive papers (`groups.json`), one reader session per batch per reader. Each session writes one CSV
`paper,item,rating,evidence` (three rows per paper) to data_raw/rob_redo/returned/reader{A,B}/<group>.csv.

THE COMPARISON IS BY CODE: the two readers' rating codes are compared item by item (`pem.robredo.compare`). Items that differ, and only those, go to ONE adjudicator session (sonnet): a pack per paper with the same
prompt, the paper, and both readers' ratings and sentences (as Reader 1 and Reader 2, in an order that depends on the paper and item). The adjudicator rates each listed item once. No third state: an item the
readers agree on is final as they rated it; an item they differ on is final as the adjudicator rated it.

WHERE THE RATINGS ARE APPLIED. `data/extraction/rob_redo_items.csv` is read by `09_reconcile.load_inputs` (`rob_redo` in its kwargs) and laid over each paper's `rob_confounding`, `rob_exposure` and `rob_outcome` by
`09_reconcile._records` before the tier is computed (`pem.evidence.ohat_tier`, deposited, unchanged), in 09, in `19_reconcile_backward.py` and in `20_combine.py`. No records*.csv is edited by hand.
"""
import importlib
import json
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem import robredo
from pem.fulltext import _file_name

ROOT = Path(__file__).resolve().parents[1]
N_BATCHES = 6
USAGE = "usage: PYTHONPATH=src python src/21_rob_redo.py packs | compare | apply | check"
READER_MODELS = {"A": "sonnet", "B": "haiku"}
BRIEF = """# Reader session: risk of bias of three key items (study 27, Task 33), reader {reader}

You rate three risk-of-bias items for each paper of one batch, from the paper's text alone.

1. Open {groups_path} and find, under `readers.{reader}`, the entry whose `group` is yours. Its `files` are your packs, one paper each: the instructions first, then the paper. Read each file IN FULL (never
   truncate; if a read is cut off, read the rest with offset/limit) and follow the instructions inside it.
2. Take everything from the paper's text. Do not look at any other file in the repository: nothing in data/, outputs/, docs/, data_raw/extraction/, any returned/ or adjudication folder, and not the other
   reader's files. Do not search for the paper elsewhere. Do not dispatch subagents.
3. Write ONE CSV for your whole group to the `returned` path of your entry, with the exact header `paper,item,rating,evidence` and three rows per paper (confounding, exposure, outcome), using a short Python
   script with the csv module (UTF-8); then re-read it and confirm every row has exactly 4 cells and every paper has exactly 3 rows. `paper` is the key on the `###` line, exactly as written.

Return only: the group id and the number of rows written.
"""
ADJUDICATOR_BRIEF = """# Adjudicator session: risk of bias of the items two readers differ on (study 27, Task 33)

1. Open {groups_path}. Its `files` are your packs, one paper each: the instructions first, then the items to settle and the two readers' ratings and sentences, then the paper.
2. Read each file IN FULL (never truncate) and follow the instructions inside it. The paper's text decides; the readers' sentences are their reasons and may be wrong.
3. Do not look at any other file in the repository. Do not dispatch subagents.
4. Write ONE CSV to {returned} with the exact header `paper,item,rating,evidence` and ONE row for each item listed in a pack and for no other item, using a short Python script with the csv module (UTF-8);
   re-read it and confirm every row has exactly 4 cells. `paper` is the key on the `###` line, exactly as written.

Return only: the number of rows written.
"""


def _dirs(root):
    base = Path(root) / robredo.RAW
    return {"base": base, "packs": base / "packs", "groups": base / "groups.json", "brief": {"A": base / "READER_BRIEF_A.md", "B": base / "READER_BRIEF_B.md"},
            "returned": {"A": base / "returned" / "readerA", "B": base / "returned" / "readerB"},
            "adj": base / "adjudication", "adj_packs": base / "adjudication" / "packs", "adj_groups": base / "adjudication" / "groups.json",
            "adj_brief": base / "adjudication" / "ADJUDICATOR_BRIEF.md", "adj_returned": base / "adjudication" / "returned"}


def _csvs(folder) -> list:
    return sorted(Path(folder).glob("*.csv")) if Path(folder).is_dir() else []


def _body(pack_text, key) -> str:
    """The paper as the pack gives it: everything after its `### key` line."""
    marker = f"\n### {key}\n"
    if marker not in pack_text:
        raise ValueError(f"{key}: the pack has no `### {key}` line")
    return pack_text.split(marker, 1)[1]


def pack_texts(root, papers) -> dict:
    """paper -> the text the readers were given (the pack's body), for the verbatim check on the evidence sentences. ValueError if a pack is missing."""
    folder = _dirs(root)["packs"]
    out = {}
    for key in papers:
        path = folder / f"{_file_name(key)}.txt"
        if not path.is_file():
            raise ValueError(f"{path} is missing: build the packs first")
        out[key] = _body(path.read_text(encoding="utf-8"), key)
    return out


# ---- packs ------------------------------------------------------------------------------------------------------------

def scope_for(root) -> pd.DataFrame:
    """The frozen scope, written from the combined records the first time and read back afterwards."""
    path = Path(root) / robredo.SCOPE_PATH
    if path.exists():
        return robredo.read_scope(root)
    if (Path(root) / robredo.ITEMS_PATH).exists():
        raise ValueError(f"{robredo.ITEMS_PATH} exists but the scope does not: the redo was applied and the pre-redo tiers can no longer be read")
    records = pd.read_csv(Path(root) / "data" / "extraction" / "records_combined.csv", dtype=str, keep_default_na=False, encoding="utf-8")
    scope = robredo.scope_from_records(records)
    robredo.write_csv(scope, path)
    return scope


def build_packs(root, scope, papers_by_key, n_batches=N_BATCHES) -> dict:
    """Write one pack per scope paper, `groups.json` and the brief; return {"papers": n, "groups": n}. `papers_by_key` is key -> the dict `07_extract_batches.load_papers` gives (key,
    fulltext_status, text, abstract, title). ValueError, nothing written, if a reader's rows already exist (writing again would orphan them), a scope paper has no full text, or two keys share a file name."""
    eb = importlib.import_module("07_extract_batches")
    d = _dirs(root)
    existing = [p for k in ("A", "B") for p in _csvs(d["returned"][k])] + _csvs(d["adj_returned"])
    if existing:
        raise ValueError(f"reader rows already exist ({len(existing)} files, for example {existing[0]}); writing the packs again would orphan them")
    papers = robredo.papers_of(scope)
    problems = []
    for key, _source in papers:
        paper = papers_by_key.get(key)
        if paper is None or paper.get("fulltext_status") != "full" or not str(paper.get("text") or "").strip():
            problems.append(f"{key}: no full text to send")
    if problems:
        raise ValueError("; ".join(problems))
    names = {key: f"{_file_name(key)}.txt" for key, _ in papers}
    if len(set(names.values())) != len(names):
        raise ValueError("two paper keys give one file name")
    prompt = (Path(root) / robredo.PROMPT_PATH).read_text(encoding="utf-8")
    packs = {}
    for key, _source in papers:
        body = eb.prompt_for(papers_by_key[key]).split(f"\n### {key}\n", 1)[1]
        packs[key] = robredo.reader_pack(prompt, key, body)
    d["packs"].mkdir(parents=True, exist_ok=True)
    for old in d["packs"].glob("*.txt"):
        old.unlink()
    for key, text in packs.items():
        (d["packs"] / names[key]).write_text(text, encoding="utf-8", newline="\n")
    groups = robredo.batches([k for k, _ in papers], n_batches)
    posix = lambda p: Path(p).resolve().as_posix()  # noqa: E731
    spec = {"prompt": posix(Path(root) / robredo.PROMPT_PATH), "readers": {}}
    for reader in ("A", "B"):
        spec["readers"][reader] = {"model": READER_MODELS[reader], "brief": posix(d["brief"][reader]), "groups": [
            {"group": g, "papers": keys, "files": [posix(d["packs"] / names[k]) for k in keys], "returned": posix(d["returned"][reader] / f"{g}.csv")} for g, keys in groups]}
    for reader in ("A", "B"):
        d["returned"][reader].mkdir(parents=True, exist_ok=True)
    d["groups"].write_text(json.dumps(spec, indent=1), encoding="utf-8", newline="\n")
    for reader in ("A", "B"):
        d["brief"][reader].write_text(BRIEF.format(reader=reader, groups_path=posix(d["groups"])), encoding="utf-8", newline="\n")
    return {"papers": len(papers), "groups": len(groups)}


# ---- compare ----------------------------------------------------------------------------------------------------------

def collect_readers(root, scope) -> tuple:
    """(readers A's frame, readers B's frame), each strictly collected for every item of every scope paper."""
    d = _dirs(root)
    keys = [k for k, _ in robredo.papers_of(scope)]
    texts, expected = pack_texts(root, keys), robredo.expected_pairs(keys)
    try:
        a = robredo.read_returned(d["returned"]["A"], expected, texts)
    except ValueError as err:
        raise ValueError(f"reader A: {err}") from err
    try:
        b = robredo.read_returned(d["returned"]["B"], expected, texts)
    except ValueError as err:
        raise ValueError(f"reader B: {err}") from err
    return a, b


def compare_step(root) -> dict:
    """Collect both readers, compare them, write the adjudicator's packs (one per paper with a differing item) and `groups.json`; return the agreement statistics and the counts. ValueError, nothing
    written, if a reader's file is not sound or the adjudicator has already returned rows."""
    d = _dirs(root)
    scope = robredo.read_scope(root)
    a, b = collect_readers(root, scope)
    comparison = robredo.compare(a, b)
    stats = robredo.agreement_stats(comparison)
    diff = robredo.differing(comparison, a, b)
    if _csvs(d["adj_returned"]):
        raise ValueError("the adjudicator has already returned rows; writing the packs again would orphan them")
    d["adj_packs"].mkdir(parents=True, exist_ok=True)
    for old in d["adj_packs"].glob("*.txt"):
        old.unlink()
    prompt = (Path(root) / robredo.PROMPT_PATH).read_text(encoding="utf-8")
    texts = pack_texts(root, sorted(set(diff["paper"])))
    posix = lambda p: Path(p).resolve().as_posix()  # noqa: E731
    files = []
    for key in sorted(set(diff["paper"])):
        path = d["adj_packs"] / f"{_file_name(key)}.txt"
        path.write_text(robredo.adjudication_pack(prompt, key, texts[key], diff[diff["paper"] == key]), encoding="utf-8", newline="\n")
        files.append(posix(path))
    d["adj_returned"].mkdir(parents=True, exist_ok=True)
    spec = {"model": "sonnet", "papers": sorted(set(diff["paper"])), "files": files, "returned": posix(d["adj_returned"] / "adjudication.csv"), "items_to_settle": len(diff)}
    d["adj_groups"].write_text(json.dumps(spec, indent=1), encoding="utf-8", newline="\n")
    d["adj_brief"].write_text(ADJUDICATOR_BRIEF.format(groups_path=posix(d["adj_groups"]), returned=spec["returned"]), encoding="utf-8", newline="\n")
    return {**stats, "differing_items": len(diff), "papers_to_adjudicate": len(spec["papers"])}


# ---- apply ------------------------------------------------------------------------------------------------------------

def apply_step(root) -> dict:
    """Collect everything, write `rob_redo_items.csv` and `rob_redo_tiers.csv`; return the counts. The same inputs give the same bytes (run it twice: nothing changes). ValueError, nothing written, on any
    problem, including an adjudicator file that is not exactly the differing items."""
    d = _dirs(root)
    scope = robredo.read_scope(root)
    a, b = collect_readers(root, scope)
    comparison = robredo.compare(a, b)
    differ = comparison[comparison["agree"] == "no"]
    adjudicated = None
    if len(differ):
        keys = sorted(set(differ["paper"]))
        try:
            adjudicated = robredo.read_returned(d["adj_returned"], set(zip(differ["paper"], differ["item"])), pack_texts(root, keys))
        except ValueError as err:
            raise ValueError(f"adjudicator: {err}") from err
    elif _csvs(d["adj_returned"]):
        raise ValueError("the readers agree on every item but the adjudicator returned rows: nothing was asked of the adjudicator")
    items = robredo.final_items(comparison, adjudicated)
    tier_table = robredo.tiers(scope, items)
    robredo.write_csv(items, Path(root) / robredo.ITEMS_PATH)
    robredo.write_csv(tier_table, Path(root) / robredo.TIERS_PATH)
    moved = tier_table[tier_table["tier_before"] != tier_table["tier_after"]]
    return {"items": len(items), "papers": int(items["paper"].nunique()), "records": len(tier_table), "records_changed_tier": len(moved),
            "papers_changed_tier": int(scope[scope["record_id"].isin(moved["record_id"])]["paper"].nunique()), "differing_items": len(differ),
            "items_final_differs_from_both_readers": int(((items["adjudicated"] != "") & (items["adjudicated"] != items["readerA"]) & (items["adjudicated"] != items["readerB"])).sum())}


def check_step(root) -> list:
    """Every way the rebuilt tables fail to carry the redo: a list of problems, empty when it is fully applied."""
    root = Path(root)
    tier_table = pd.read_csv(root / robredo.TIERS_PATH, dtype=str, keep_default_na=False, encoding="utf-8")
    problems = []
    for name in ("records_combined.csv", "records.csv", "records_backward.csv"):
        records = pd.read_csv(root / "data" / "extraction" / name, dtype=str, keep_default_na=False, encoding="utf-8")
        mine = tier_table if name == "records_combined.csv" else tier_table[tier_table["record_id"].isin(set(records["record_id"]))]
        problems += [f"{name}: {p}" for p in robredo.rebuild_problems(records, mine)]
    return problems


def main(argv):
    assert_pem_is_local()
    if len(argv) != 1 or argv[0] not in ("packs", "compare", "apply", "check"):
        sys.exit(USAGE)
    try:
        if argv[0] == "packs":
            scope = scope_for(ROOT)
            eb = importlib.import_module("07_extract_batches")
            by_key = {}
            for arm in (False, True):
                papers, _ = eb.load_papers(ROOT, arm)
                by_key.update({p["key"]: p for p in papers})
            counts = build_packs(ROOT, scope, by_key)
            print(f"scope: {len(scope)} records of {scope['paper'].nunique()} papers; packs for {counts['papers']} papers in {counts['groups']} groups per reader, in {_dirs(ROOT)['base']}")
        elif argv[0] == "compare":
            print(", ".join(f"{k} {v:.3f}" if isinstance(v, float) else f"{k} {v}" for k, v in compare_step(ROOT).items()))
        elif argv[0] == "apply":
            print(", ".join(f"{k} {v}" for k, v in apply_step(ROOT).items()))
            print("now re-run: 09_reconcile.py, 19_reconcile_backward.py, 20_combine.py, 11_tables.py, 12_figures.py, then `21_rob_redo.py check`")
        else:
            problems = check_step(ROOT)
            if problems:
                sys.exit("the redo is not fully applied: " + "; ".join(problems[:10]))
            print("every scope record carries its tier_after")
    except (ValueError, RuntimeError, OSError) as err:
        sys.exit(f"stopped, nothing was written: {err}")


if __name__ == "__main__":
    main(sys.argv[1:])
