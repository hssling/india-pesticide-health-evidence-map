"""Phase 2, step 4: title-and-abstract screening batches for the two reader passes, and their strict collection.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  python src/04_ta_batches.py [--max-chars N]   write the batches
  python src/04_ta_batches.py collect           read the decisions back, route the records, measure agreement
(equivalently `PYTHONPATH=src python src/04_ta_batches.py ...`; every pipeline script first calls
`import_guard.assert_pem_is_local()`, so `pem` must be this repository's code.)

Writing the batches reads the pool (data/search/records.csv with data_raw/search/records.jsonl) and writes
  data_raw/screening/batches/pass1/B01.txt ...  and  .../pass2/B01.txt ...   (git-ignored: they hold abstracts)
  data/screening/batch_index.csv                batch_id, key, batch_file, pass (committed: ids only)
A batch file carries the record id, title and abstract and nothing else: a reader that could see the PMID, journal, year or
source could look the paper up instead of reading it. The two passes get the same batches (ids are positional, `R0001`...,
the same record in both passes, which `pem.screen.routes` needs) in two separate folders, and a reader writes its decisions
as `id,decision,reason` into a CSV beside the batch file (`B01.csv`) of ITS OWN pass folder, never the other's. Batches hold
up to MAX_CHARS characters of title and abstract; `--max-chars` makes them smaller for a safety-filter retry (the ids do not
change with it). Writing is refused once any decision CSV exists, and nothing is written if the pool is inconsistent.

The batch index is the only link from a reader id back to the record: `make_batches` mints positional ids that are not the
record key, so every later stage joins through it.

`collect` reads both pass folders strictly (`pem.screen.collect`: every id once, nothing else, a reason from the code list),
routes each record (`pem.screen.routes`: full text if either pass keeps it, adjudication for a double exclusion that names
poisoning, else exclude) and writes
  data/screening/ta_routes.csv   one row per record: both decisions and reasons, the route, language status, no_abstract
  data/screening/ta_kept.csv     the records that go on (route full_text or adjudicate: an adjudication is not a drop)
  outputs/agreement.csv          percent agreement and Cohen's kappa between the two passes
Nothing is written unless both passes are complete. A pass that came back short (a safety-filter stop) fails the run with
the batch and the ids it lacks. Language is never a reason: each record carries `language_status` (english, non_english,
language_unknown; `pem.search.is_non_english`) so every stage can count the three groups apart.
"""
import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.review import agreement
from pem.screen import collect, make_batches, routes
from pem.search import is_non_english

ROOT = Path(__file__).resolve().parents[1]
MAX_CHARS = 170_000  # characters of title and abstract per batch (study 31); --max-chars lowers it for a retry
SEED = 20261217  # fixes the batch order: the pool sorted by key, then shuffled once, so a batch is not one search's records
PASSES = (1, 2)
INDEX_COLUMNS = ["batch_id", "key", "batch_file", "pass"]
USAGE = "usage: python src/04_ta_batches.py [--max-chars N]  |  python src/04_ta_batches.py collect"


def _paths(root):
    root = Path(root)
    return {"table": root / "data" / "search" / "records.csv", "raw": root / "data_raw" / "search" / "records.jsonl",
            "index": root / "data" / "screening" / "batch_index.csv", "screening": root / "data" / "screening",
            "outputs": root / "outputs", "folders": {n: root / "data_raw" / "screening" / "batches" / f"pass{n}" for n in PASSES}}


def load_pool(root):
    """(table, abstracts): the committed table read as text, and key -> abstract from the git-ignored jsonl. RuntimeError if
    either file is missing or they do not list the same records (a pool screened on titles alone must not go unnoticed)."""
    paths = _paths(root)
    for name in ("table", "raw"):
        if not paths[name].exists():
            raise RuntimeError(f"{paths[name]} is missing; run 02_search.py and 03_hand_search.py first. Nothing was written")
    table = pd.read_csv(paths["table"], dtype=str, keep_default_na=False)
    with open(paths["raw"], encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle if line.strip()]
    abstracts = {row["key"]: row["abstract"] for row in rows}
    if len(abstracts) != len(rows) or table["key"].duplicated().any() or set(table["key"]) != set(abstracts):
        raise RuntimeError("records.csv and records.jsonl disagree (different records, or a repeated key). Nothing was "
                           "written; run 02_search.py to rebuild the pool")
    return table, abstracts


def _decisions_exist(folders):
    return sorted(p for folder in folders.values() if folder.exists() for p in folder.glob("*.csv"))


def write_batches(root=ROOT, max_chars=MAX_CHARS):
    """Write the batch files for both passes and the batch index; return the index. Refuses (RuntimeError, nothing
    changed) if a reader's decisions already exist or the pool files disagree."""
    paths = _paths(root)
    table, abstracts = load_pool(root)
    returned = _decisions_exist(paths["folders"])
    if returned:
        raise RuntimeError(f"reader decisions already exist ({len(returned)} files, for example {returned[0]}); writing the "
                           "batches again would orphan them. Nothing was written")
    records = sorted(({"key": k, "title": t, "abstract": abstracts[k]} for k, t in zip(table["key"], table["title"])),
                     key=lambda r: r["key"])
    random.Random(SEED).shuffle(records)
    batches = make_batches(records, "R", max_chars)
    files, rows = {}, []
    for number, batch in enumerate(batches, 1):
        name = f"B{number:02d}.txt"
        lines = []
        for batch_id, record in batch:
            lines += [f"### {batch_id}", "T: " + " ".join(record["title"].split()),
                      "A: " + (" ".join(record["abstract"].split()) or "(no abstract)")]
            rows += [(batch_id, record["key"], name, str(n)) for n in PASSES]
        files[name] = "\n".join(lines) + "\n"
    index = pd.DataFrame(rows, columns=INDEX_COLUMNS).sort_values(["pass", "batch_id"], kind="stable").reset_index(drop=True)
    paths["screening"].mkdir(parents=True, exist_ok=True)
    for n, folder in paths["folders"].items():
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("B*.txt"):
            old.unlink()
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8", newline="\n")
    index.to_csv(paths["index"], index=False, encoding="utf-8", lineterminator="\n")
    return index


def read_index(root, pool_keys):
    """The batch index, validated against the pool: ValueError unless each pass lists every pool record once, no batch id
    twice, and one id names the same record in both passes."""
    path = _paths(root)["index"]
    if not path.exists():
        raise ValueError(f"the batch index {path} does not exist; write the batches first")
    index = pd.read_csv(path, dtype=str, keep_default_na=False)
    if list(index.columns) != INDEX_COLUMNS:
        raise ValueError(f"the batch index needs the columns {INDEX_COLUMNS}, not {list(index.columns)}")
    by_pass = {}
    for number in PASSES:
        part = index[index["pass"] == str(number)]
        if part["batch_id"].duplicated().any() or part["key"].duplicated().any() or set(part["key"]) != set(pool_keys):
            raise ValueError(f"the batch index does not match the pool for pass {number} (the pool changed after the "
                             "batches were written, or the index was edited): rewrite the batches")
        by_pass[number] = part.set_index("batch_id")["key"].to_dict()
    if by_pass[1] != by_pass[2]:
        raise ValueError("the batch index gives different records to the same id in the two passes")
    return index


def _ids_returned(folder):
    """Every id found in any CSV of a folder, read leniently (the strict reader runs afterwards and names the file)."""
    found = set()
    for path in sorted(Path(folder).glob("*.csv")):
        try:
            with open(path, encoding="utf-8-sig", newline="") as fh:
                found |= {(row.get("id") or "").strip() for row in csv.DictReader(fh)}
        except (OSError, UnicodeDecodeError, csv.Error):
            continue
    return found


def _check_complete(number, folder, index):
    """ValueError naming each batch of a pass that came back short and the ids it lacks."""
    part = index[index["pass"] == str(number)]
    missing = part[~part["batch_id"].isin(_ids_returned(folder))]
    if missing.empty:
        return
    detail = []
    for batch_file, rows in missing.groupby("batch_file", sort=True):
        size = int((part["batch_file"] == batch_file).sum())
        ids = sorted(rows["batch_id"])
        detail.append(f"batch {Path(batch_file).stem} lacks {len(ids)} of {size} ids: {', '.join(ids[:8])}"
                      + (" ..." if len(ids) > 8 else ""))
    raise ValueError(f"pass {number} is missing {len(missing)} records ({'; '.join(detail)}). A reader that stopped partway "
                     "(the model's safety filter can stop a batch about cancer) returns a short file. Re-run that batch in "
                     f"pass {number}; if it stops again, rewrite smaller batches with --max-chars (the ids do not change; "
                     "possible only before decisions are collected, so move finished decisions aside) and log the stop in "
                     "docs/DEVIATIONS.md")


def collect_passes(root=ROOT):
    """Read both passes strictly, route every record, measure agreement, and only then write the three outputs. Returns a
    summary dict. ValueError/RuntimeError (nothing written) if anything is missing, extra, doubled or unreasoned."""
    paths = _paths(root)
    table, abstracts = load_pool(root)
    index = read_index(root, set(table["key"]))
    ids = list(index[index["pass"] == "1"]["batch_id"])
    decided = {}
    for number in PASSES:
        _check_complete(number, paths["folders"][number], index)
        try:
            decided[number] = collect(paths["folders"][number], ids)
        except ValueError as err:
            raise ValueError(f"pass {number}: {err}") from err
    where = routes(paths["folders"][1], paths["folders"][2], ids)
    key_of = index[index["pass"] == "1"].set_index("batch_id")["key"].to_dict()
    language = dict(zip(table["key"], table["language"]))
    status = {None: "language_unknown", False: "english", True: "non_english"}
    rows = [{"key": key_of[i], "batch_id": i, "pass1": decided[1][i][0], "pass2": decided[2][i][0],
             "reason1": decided[1][i][1], "reason2": decided[2][i][1], "route": where[i],
             "language_status": status[is_non_english(language[key_of[i]])],
             "no_abstract": "yes" if not abstracts[key_of[i]].strip() else "no"} for i in ids]
    frame = pd.DataFrame(rows)
    kept = frame.loc[frame["route"] != "exclude", ["key", "batch_id", "route"]]
    result = agreement({i: decided[1][i][0] for i in ids}, {i: decided[2][i][0] for i in ids})
    paths["screening"].mkdir(parents=True, exist_ok=True)
    paths["outputs"].mkdir(parents=True, exist_ok=True)
    frame.to_csv(paths["screening"] / "ta_routes.csv", index=False, encoding="utf-8", lineterminator="\n")
    kept.to_csv(paths["screening"] / "ta_kept.csv", index=False, encoding="utf-8", lineterminator="\n")
    pd.DataFrame([{"stage": "title_abstract", **result}]).to_csv(paths["outputs"] / "agreement.csv", index=False,
                                                                  encoding="utf-8", lineterminator="\n")
    return {"routes": dict(sorted(Counter(frame["route"]).items())), "agreement": result,
            "by_language": {r: dict(Counter(frame.loc[frame["route"] == r, "language_status"])) for r in sorted(set(frame["route"]))},
            "no_abstract": int((frame["no_abstract"] == "yes").sum())}


def main(argv):
    assert_pem_is_local()
    args = list(argv)
    max_chars = MAX_CHARS
    if "--max-chars" in args:
        at = args.index("--max-chars")
        try:
            max_chars = int(args[at + 1])
        except (IndexError, ValueError):
            sys.exit(USAGE)
        del args[at:at + 2]
    if args not in ([], ["collect"]) or (args == ["collect"] and max_chars != MAX_CHARS) or max_chars < 1:
        sys.exit(USAGE)
    try:
        if args == ["collect"]:
            summary = collect_passes(ROOT)
            result = summary["agreement"]
            print(f"routes {summary['routes']}; by language {summary['by_language']}; title-only {summary['no_abstract']}")
            print(f"agreement {result['percent']:.2f}% (n={result['n']}), Cohen's kappa {result['kappa']:.4f}")
        else:
            index = write_batches(ROOT, max_chars)
            print(f"{index['batch_id'].nunique()} records in {index['batch_file'].nunique()} batches per pass "
                  f"(max {max_chars} characters); index {len(index)} rows")
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")


if __name__ == "__main__":
    main(sys.argv[1:])
