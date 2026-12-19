"""Phase 2, step 4: title-and-abstract screening batches for the two reader passes, and their strict collection.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  python src/04_ta_batches.py [--max-chars N]                       write the batches
  python src/04_ta_batches.py --pass N --only B07 [--max-chars N]   re-split ONE batch of one pass (a safety-filter retry)
  python src/04_ta_batches.py collect                               read the decisions back, route, measure agreement
(equivalently `PYTHONPATH=src python src/04_ta_batches.py ...`; every pipeline script first calls
`import_guard.assert_pem_is_local()`, so `pem` must be this repository's code.)

Writing the batches reads the pool (data/search/records.csv with data_raw/search/records.jsonl) and writes
  data_raw/screening/batches/pass1/B01.txt ...  and  .../pass2/B01.txt ...   (git-ignored: they hold abstracts)
The decisions are written elsewhere, so that inputs and outputs stay apart: data_raw/screening/decisions/pass1/B01.csv ... and
.../pass2/B01.csv (the ONE home of the decision CSVs; there is no fallback to the batch folder), and the poisoning adjudication in
data_raw/screening/adjudication/A01.csv ... (all git-ignored).
  data/screening/batch_index.csv                batch_id, key, batch_file, pass (committed: ids only, in file order)
A batch file carries the record id, title and abstract and nothing else: a reader that could see the PMID, journal, year or
source could look the paper up instead of reading it. Each record has ONE id (positional, `R0001`..., minted from the pass 1
order), the same in both passes, which `pem.screen.routes` needs and which lets a `duplicate_text` reason cite a record. The
passes are independent in everything else: separate folders, and each pass has its OWN order of the pool (PASS_SEEDS), so the
two readers see different batch neighbours and a stop of the model's safety filter does not hit the same records twice. A
reader writes its decisions as `id,decision,reason` into a CSV named after the batch file (`B01.csv`) in ITS OWN pass folder
under data_raw/screening/decisions/.
Batches hold up to MAX_CHARS characters of title and abstract; `--max-chars` makes them smaller for a retry. Writing is
refused once any decision CSV exists, and nothing is written if the pool is inconsistent.

`--pass N --only B07` re-splits that one batch of that pass into `B07a`, `B07b`, ... (smaller by `--max-chars`, default
half), keeping the ids, and changes nothing else: every other batch file and every existing decision stays. It is refused if
decisions for the batch exist (move that batch's own CSV aside first). `collect` reads by id, so the sub-batches cover B07.

The batch index is the only link from a reader id back to the record: `make_batches` mints positional ids that are not the
record key, so every later stage joins through it.

`collect` first writes a normalised copy of each pass's decisions (data_raw/screening/decisions_normalised/passN; the readers'
files in data_raw/screening/decisions/passN, which must exist and hold a CSV, are never edited) in which the one word of REASON_ALIASES (DEV-4: `no_pesticide_exposure`) is carried as `out_of_scope_outcome:
no_pesticide_exposure`, then reads the copies strictly (`pem.screen.collect`: every id once, nothing else, a reason from the code list),
routes each record (`pem.screen.routes`: full text if either pass keeps it, adjudication for a double exclusion that names
poisoning, else exclude), then applies the duplicate rule (`resolve_duplicate_routes`) and writes
  data/screening/ta_routes.csv   one row per record: both decisions and reasons, the route, route_note, the adjudicator's
                                 decision and reason (empty unless adjudicated), language status, no_abstract
  data/screening/ta_kept.csv     the records that go on (route full_text, or adjudicate while no adjudication has been applied)
  outputs/agreement.csv          percent agreement and Cohen's kappa between the two passes (an undefined kappa is `nan`)
Adjudication: if data_raw/screening/adjudication/ exists, `collect` reads its A*.csv files (`id,decision,reason`; any other CSV there is ignored) strictly and applies them
to the records routed `adjudicate`: include becomes route full_text, exclude becomes route exclude, and the adjudicator's decision
and reason go into their own columns (reason1 and reason2 keep the readers' words). It refuses an id not routed adjudicate, a
routed id with no row, an id decided twice, a decision word other than include/exclude, and an exclusion whose reason does not
start with acute_poisoning or poisoning_sequelae (duplicate_text too, but only for a record the duplicate rule sent to
adjudication, and only if it cites another record whose final route is full_text). A folder with no A*.csv raises; an absent folder means none was applied, and the summary says so.
Nothing is written unless both passes are complete and well formed. Every pass that came back short, or with a row cut off
(a safety-filter stop), is reported in one message with the batch and the ids it lacks. Language is never a reason: each
record carries `language_status` (english, non_english, language_unknown; `pem.search.is_non_english`) so every stage can
count the three groups apart.

The duplicate rule: a `duplicate_text` exclusion stands only if it names a record that goes on. If the cited id does not
exist, is the record itself, or is itself excluded (which includes two records citing each other), the record goes to
adjudication with route_note `duplicate_text_without_a_kept_record`, so a paper that appears twice is never dropped whole.
"""
import argparse
import csv
import io
import json
import random
import re
import string
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.agreement import agreement
from pem.screen import collect, make_batches, routes
from pem.search import is_non_english

ROOT = Path(__file__).resolve().parents[1]
MAX_CHARS = 170_000  # characters of title and abstract per batch (study 31); --max-chars lowers it for a retry
PASS_SEEDS = {1: 20261217, 2: 20261218}  # each pass's order: the pool sorted by key, then shuffled once with its own seed
PASSES = (1, 2)
INDEX_COLUMNS = ["batch_id", "key", "batch_file", "pass"]
USAGE = ("usage: python src/04_ta_batches.py [--max-chars N]  |  python src/04_ta_batches.py --pass N --only B07 "
         "[--max-chars N]  |  python src/04_ta_batches.py collect")
DUPLICATE_NOTE = "duplicate_text_without_a_kept_record"
# DEV-4 (docs/DEVIATIONS.md): the second reader wrote `no_pesticide_exposure` for four records that study no pesticide, a
# word outside the nine frozen codes of `pem.screen.TA_REASONS`. `collect` reads a code followed by a free note, so collection
# reads a NORMALISED COPY of each pass folder in which that word is carried by the nearest frozen code with the reader's own
# word kept as the note. This map is not an escape hatch: any other word outside the codes is still refused.
REASON_ALIASES = {"no_pesticide_exposure": "out_of_scope_outcome: no_pesticide_exposure"}
CODE_SPLIT = r"[\s:;,(]+"          # the first word of a reason is its code (the rule `pem.screen.collect` applies)


def _paths(root):
    root = Path(root)
    return {"table": root / "data" / "search" / "records.csv", "raw": root / "data_raw" / "search" / "records.jsonl",
            "index": root / "data" / "screening" / "batch_index.csv", "screening": root / "data" / "screening",
            "outputs": root / "outputs", "folders": {n: root / "data_raw" / "screening" / "batches" / f"pass{n}" for n in PASSES},
            "decisions": {n: root / "data_raw" / "screening" / "decisions" / f"pass{n}" for n in PASSES},
            "adjudication": root / "data_raw" / "screening" / "adjudication",
            "normalised": {n: root / "data_raw" / "screening" / "decisions_normalised" / f"pass{n}" for n in PASSES}}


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


def _batch_text(batch):
    """The text of one batch file: id, title, abstract, one line each, whitespace collapsed so that no title or abstract can
    imitate a `### id` header."""
    lines = []
    for batch_id, record in batch:
        lines += [f"### {batch_id}", "T: " + " ".join(record["title"].split()),
                  "A: " + (" ".join(record["abstract"].split()) or "(no abstract)")]
    return "\n".join(lines) + "\n"


def _write_index(paths, index):
    paths["screening"].mkdir(parents=True, exist_ok=True)
    index.to_csv(paths["index"], index=False, encoding="utf-8", lineterminator="\n")


def write_batches(root=ROOT, max_chars=MAX_CHARS):
    """Write the batch files for both passes and the batch index; return the index. Refuses (RuntimeError, nothing
    changed) if a reader's decisions already exist or the pool files disagree."""
    paths = _paths(root)
    table, abstracts = load_pool(root)
    returned = _decisions_exist(paths["decisions"])
    if returned:
        raise RuntimeError(f"reader decisions already exist ({len(returned)} files, for example {returned[0]}); writing the "
                           "batches again would orphan them. Nothing was written")
    records = sorted(({"key": k, "title": t, "abstract": abstracts[k]} for k, t in zip(table["key"], table["title"])),
                     key=lambda r: r["key"])
    orders = {}
    for number in PASSES:
        orders[number] = records[:]
        random.Random(PASS_SEEDS[number]).shuffle(orders[number])
    batches = {1: make_batches(orders[1], "R", max_chars)}
    id_of = {record["key"]: batch_id for batch in batches[1] for batch_id, record in batch}   # ids come from the pass 1 order
    batches[2] = [[(id_of[record["key"]], record) for _, record in batch] for batch in make_batches(orders[2], "R", max_chars)]
    files, rows = {n: {} for n in PASSES}, []
    for number in PASSES:
        for position, batch in enumerate(batches[number], 1):
            name = f"B{position:02d}.txt"
            files[number][name] = _batch_text(batch)
            rows += [(batch_id, record["key"], name, str(number)) for batch_id, record in batch]
    index = pd.DataFrame(rows, columns=INDEX_COLUMNS)   # pass by pass, in the order of the batch files
    for number, folder in paths["folders"].items():
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("B*.txt"):
            old.unlink()
        for name, text in files[number].items():
            (folder / name).write_text(text, encoding="utf-8", newline="\n")
    _write_index(paths, index)
    return index


def split_batch(root, number, batch, max_chars=None):
    """Re-split ONE batch of one pass into smaller batches `B07a`, `B07b`, ... keeping the record ids, for a batch the
    model's safety filter stopped. Every other batch file and every existing decision is left alone; the index is rewritten
    with the sub-batches in the old batch's place, and the old batch file is removed. `max_chars` defaults to half the
    batch. ValueError if the batch is unknown; RuntimeError (nothing changed) if decisions for it already exist (the
    operator moves that batch's own CSV aside first) or it cannot be split further."""
    paths = _paths(root)
    table, abstracts = load_pool(root)
    index = read_index(root, set(table["key"]))
    name = Path(batch).stem
    mine = (index["pass"] == str(number)) & (index["batch_file"] == f"{name}.txt")
    if not mine.any():
        raise ValueError(f"pass {number} has no batch {name}")
    ids = list(index[mine]["batch_id"])
    folder = paths["folders"][number]                              # the batch files; the decisions are in their own folder
    held = sorted(path.name for path, found in _ids_by_file(paths["decisions"][number]).items() if found & set(ids))
    if held:
        raise RuntimeError(f"pass {number} batch {name} already has decisions in {', '.join(held)}; move that file aside "
                           "first (nothing else in the folder is touched). Nothing was changed")
    title = dict(zip(table["key"], table["title"]))
    records = [{"key": key, "title": title[key], "abstract": abstracts[key]} for key in index[mine]["key"]]
    size = sum(len(r["title"]) + len(r["abstract"]) for r in records)
    parts = make_batches(records, "", max_chars if max_chars is not None else max(1, -(-size // 2)))
    if len(parts) < 2:
        raise RuntimeError(f"pass {number} batch {name} cannot be split further at {max_chars or 'half its size'} characters "
                           f"({len(records)} records, {size} characters); lower --max-chars")
    if len(parts) > len(string.ascii_lowercase):
        raise RuntimeError(f"splitting {name} would make {len(parts)} sub-batches; raise --max-chars")
    new_rows, texts = [], {}
    for letter, part in zip(string.ascii_lowercase, parts):
        part = [(ids[int(positional) - 1], record) for positional, record in part]     # back to the record's own id
        texts[f"{name}{letter}.txt"] = _batch_text(part)
        new_rows += [(batch_id, record["key"], f"{name}{letter}.txt", str(number)) for batch_id, record in part]
    first = int(mine.to_numpy().nonzero()[0][0])
    rows = index.to_dict("records")
    rows[first:first + len(ids)] = [dict(zip(INDEX_COLUMNS, row)) for row in new_rows]
    index = pd.DataFrame(rows, columns=INDEX_COLUMNS)
    (folder / f"{name}.txt").unlink(missing_ok=True)
    for file_name, text in texts.items():
        (folder / file_name).write_text(text, encoding="utf-8", newline="\n")
    _write_index(paths, index)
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


def _ids_by_file(folder):
    """path -> the ids found in that CSV, read leniently (the strict reader runs afterwards and names the file)."""
    found = {}
    for path in sorted(Path(folder).glob("*.csv")):
        try:
            with open(path, encoding="utf-8-sig", newline="") as fh:
                found[path] = {(row.get("id") or "").strip() for row in csv.DictReader(fh)}
        except (OSError, UnicodeDecodeError, csv.Error):
            found[path] = set()
    return found


def _problems(number, folder, index):
    """Lines describing what is wrong with one pass, [] if it is complete and every row has a decision: rows cut off after
    the id (a stop mid-row leaves `R0548` alone, which the strict reader would die on without naming it), then each batch
    that lacks ids. Returns (lines, the (pass, batch) pairs that are short or cut off)."""
    part = index[index["pass"] == str(number)]
    batch_of = dict(zip(part["batch_id"], part["batch_file"]))
    lines, shorts = [], []
    for path in sorted(Path(folder).glob("*.csv")):
        try:
            with open(path, encoding="utf-8-sig", newline="") as fh:
                reader = csv.reader(fh)
                header = [h.strip() for h in next(reader, [])]
                if not {"id", "decision", "reason"} <= set(header):
                    continue  # the strict reader refuses it, naming the columns
                for row in reader:
                    if row and len(row) < 2:
                        batch = Path(batch_of.get(row[0].strip(), "?")).stem
                        lines.append(f"pass {number}: {path.name} line {reader.line_num} is cut off after the id "
                                     f"{row[0].strip()!r} (batch {batch}): no decision")
                        if batch != "?":
                            shorts.append((number, batch))
        except (OSError, UnicodeDecodeError, csv.Error) as err:
            lines.append(f"pass {number}: {path.name} cannot be read ({err})")
    returned = set().union(*_ids_by_file(folder).values())
    missing = part[~part["batch_id"].isin(returned)]
    detail = []
    for batch_file, rows in missing.groupby("batch_file", sort=True):
        size = int((part["batch_file"] == batch_file).sum())
        ids = sorted(rows["batch_id"])
        shorts.append((number, Path(batch_file).stem))
        detail.append(f"batch {Path(batch_file).stem} lacks {len(ids)} of {size} ids: {', '.join(ids[:8])}"
                      + (" ..." if len(ids) > 8 else ""))
    if len(missing):
        lines.append(f"pass {number} is missing {len(missing)} records ({'; '.join(detail)})")
    return lines, shorts


def _advice(shorts):
    """What to do, with one exact command for every short or cut-off batch of either pass, so one recovery fixes all."""
    commands = "\n".join(f"  python src/04_ta_batches.py --pass {number} --only {stem} [--max-chars N]"
                         for number, stem in sorted(set(shorts)))
    return ("A reader that stopped partway (the model's safety filter can stop a batch about cancer) returns a short or "
            "cut-off file. Re-run each named batch in its own pass. If one stops again, re-split just that batch (new files "
            "<batch>a, <batch>b, ...; every other batch and decision stays; move that batch's own CSV aside first) and log the "
            "stop in docs/DEVIATIONS.md:\n" + commands)


def resolve_duplicate_routes(where, decided1, decided2):
    """(routes, changed): `where` (id -> route) with every record whose `duplicate_text` exclusion does not stand sent to
    "adjudicate". An exclusion stands only if the reason names (ids, R0007 style) only records that go on, i.e. whose route
    before this rule is not "exclude", and that is not the record itself; EVERY id the reason cites must pass. Two records citing each other, an id that is not
    in the pool, no id at all and a cited record that is itself excluded all fail. Either pass failing is enough: err towards
    keeping the paper. `decided1`/`decided2` are id -> (decision, reason). `changed` is the set of ids moved."""
    fixed, changed = dict(where), set()
    for record_id, route in where.items():
        if route != "exclude":
            continue
        for decided in (decided1, decided2):
            decision, reason = decided[record_id]
            if decision != "exclude" or re.split(r"[\s:;,(]+", reason.lower(), maxsplit=1)[0] != "duplicate_text":
                continue
            cited = re.findall(r"R\d+", reason)
            # EVERY cited id must exist, be another record and go on: a reader that names two ids and gets one wrong is unsure
            if not cited or any(other == record_id or where.get(other, "exclude") == "exclude" for other in cited):
                fixed[record_id] = "adjudicate"
                changed.add(record_id)
    return fixed, changed


def _alias_of(reason):
    """The alias map's key if the first word of an exclusion's reason is an aliased word, else None."""
    word = re.split(CODE_SPLIT, reason.strip().lower(), maxsplit=1)[0]
    return word if word in REASON_ALIASES else None


def normalise_folder(source, target):
    """Write a copy of every decision CSV of `source` into `target` (emptied of CSVs first), identical byte for byte except
    that, on an exclusion whose reason starts with a word of REASON_ALIASES, that word is replaced by its carrier text
    (code plus note). `source` is never written. Returns the aliases applied, a list of (file name, id, word)."""
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    for old in target.glob("*.csv"):
        old.unlink()
    applied = []
    for path in sorted(Path(source).glob("*.csv")):
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            (target / path.name).write_bytes(raw)          # unreadable: the strict reader names the file
            continue
        lines = io.StringIO(text, newline="").readlines()       # \n, \r\n or \r kept as written, as csv counts them
        spans, reader, last, header = [], csv.reader(lines), 0, None
        for row in reader:
            first, last = last + 1, reader.line_num
            if header is None:
                header = [h.strip().lstrip("\ufeff").lower() for h in row]
                continue
            if not {"id", "decision", "reason"} <= set(header) or len(row) != len(header):
                continue
            cell = dict(zip(header, row))
            word = _alias_of(cell["reason"]) if cell["decision"].strip().lower() == "exclude" else None
            if word:
                spans.append((first, last, word, cell["id"].strip()))
        for first, last, word, record_id in spans:
            block = "".join(lines[first - 1:last])
            replaced = re.sub(re.escape(word), lambda _m: REASON_ALIASES[word], block, count=1, flags=re.IGNORECASE)
            if replaced == block:
                raise RuntimeError(f"{path.name} {record_id}: could not apply the alias {word!r}")
            lines[first - 1:last] = [replaced] + [""] * (last - first)
            applied.append((path.name, record_id, word))
        (target / path.name).write_bytes("".join(lines).encode("utf-8"))
    return applied


def _decision_folder(paths, number):
    """data_raw/screening/decisions/passN, the one home of a pass's decision CSVs. ValueError naming the folder if it is
    missing or holds no CSV: there is no other place to look, so a pass with no decisions is never read as empty."""
    folder = paths["decisions"][number]
    if not folder.is_dir() or not any(folder.glob("*.csv")):
        raise ValueError(f"pass {number}: the decisions folder {folder} is missing or holds no CSV file")
    return folder


ADJUDICATION_GLOB = "A*.csv"      # only A01.csv, A02.csv ...: a stray or scratch CSV in the folder is never read as adjudication
ADJUDICATION_CODES = ("acute_poisoning", "poisoning_sequelae")   # what an adjudicated exclusion must name (docs/prompts/adjudicate.md)


def read_adjudication(folder, adjudicate, duplicates=()):
    """id -> (decision, reason) from every A*.csv in the adjudication folder, strictly: three columns, include or exclude, each id
    once, only ids routed `adjudicate`, every such id decided, and an exclusion whose reason starts with a poisoning code (a
    duplicate_text exclusion is also allowed, for an id in `duplicates` only, which the duplicate rule sent to adjudication;
    `check_duplicate_exclusions` then checks it against the final routes). ValueError otherwise; nothing is applied silently."""
    paths = sorted(Path(folder).glob(ADJUDICATION_GLOB))
    if not paths:
        raise ValueError(f"the adjudication folder {folder} holds no {ADJUDICATION_GLOB} file; remove the folder if there is no "
                         "adjudication")
    found = {}
    for path in paths:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None or not {"id", "decision", "reason"} <= set(reader.fieldnames):
                raise ValueError(f"{path.name} needs the columns id, decision and reason, not {reader.fieldnames}")
            for row in reader:
                key, decision, reason = (row["id"] or "").strip(), (row["decision"] or "").strip().lower(), (row["reason"] or "").strip()
                if decision not in ("include", "exclude"):
                    raise ValueError(f"adjudication {path.name} {key}: the decision must be include or exclude, not {decision!r}")
                if key not in adjudicate:
                    raise ValueError(f"adjudication {path.name} {key}: this id was not routed adjudicate")
                if key in found:
                    raise ValueError(f"adjudication {path.name} {key}: decided twice")
                allowed = ADJUDICATION_CODES + (("duplicate_text",) if key in duplicates else ())
                if decision == "exclude" and re.split(CODE_SPLIT, reason.lower(), maxsplit=1)[0] not in allowed:
                    raise ValueError(f"adjudication {path.name} {key}: an exclusion must start with {' or '.join(allowed)}, "
                                     f"not {reason!r}")
                found[key] = (decision, reason)
    undecided = sorted(set(adjudicate) - set(found))
    if undecided:
        raise ValueError(f"{len(undecided)} records routed adjudicate have no adjudication row, for example {undecided[:5]}")
    return found


def check_duplicate_exclusions(judged, final):
    """ValueError unless every adjudicated `duplicate_text` exclusion cites at least one id that exists, is not the record
    itself and whose FINAL route is full_text: the standard `resolve_duplicate_routes` applies to the readers, checked after the
    adjudication is applied so that two records excluding each other cannot both be dropped (the paper would vanish)."""
    for record_id, (decision, reason) in sorted(judged.items()):
        if decision != "exclude" or re.split(CODE_SPLIT, reason.lower(), maxsplit=1)[0] != "duplicate_text":
            continue
        if not any(other != record_id and final.get(other) == "full_text" for other in re.findall(r"R\d+", reason)):
            raise ValueError(f"adjudication {record_id}: a duplicate_text exclusion must cite another record that goes on "
                             f"(final route full_text); {reason!r} cites none, so the paper would be dropped")


def collect_passes(root=ROOT):
    """Read both passes strictly, route every record, measure agreement, and only then write the three outputs. Returns a
    summary dict. ValueError/RuntimeError (nothing written) if anything is missing, cut off, extra, doubled or unreasoned;
    a short or cut-off pass is reported for every pass at once."""
    paths = _paths(root)
    table, abstracts = load_pool(root)
    index = read_index(root, set(table["key"]))
    ids = list(index[index["pass"] == "1"]["batch_id"])
    problems, shorts, aliased = [], [], []
    for number in PASSES:                       # read the normalised copy; the readers' own files are never touched
        aliased += normalise_folder(_decision_folder(paths, number), paths["normalised"][number])
        lines, short = _problems(number, paths["normalised"][number], index)
        problems, shorts = problems + lines, shorts + short
    if problems:
        raise ValueError("\n".join(problems) + "\n" + _advice(shorts))
    decided = {}
    for number in PASSES:
        try:
            decided[number] = collect(paths["normalised"][number], ids)
        except ValueError as err:
            raise ValueError(f"pass {number}: {err}") from err
    where = routes(paths["normalised"][1], paths["normalised"][2], ids)
    where, redone = resolve_duplicate_routes(where, decided[1], decided[2])
    adjudicate = {i for i in ids if where[i] == "adjudicate"}
    judged = {}
    if paths["adjudication"].exists():             # an absent folder means no adjudication yet; a folder without CSVs raises
        judged = read_adjudication(paths["adjudication"], adjudicate, duplicates=redone)
        where = {i: (("full_text" if judged[i][0] == "include" else "exclude") if i in judged else route)
                 for i, route in where.items()}
        check_duplicate_exclusions(judged, where)
    key_of = index[index["pass"] == "1"].set_index("batch_id")["key"].to_dict()
    language = dict(zip(table["key"], table["language"]))
    status = {None: "language_unknown", False: "english", True: "non_english"}
    rows = [{"key": key_of[i], "batch_id": i, "pass1": decided[1][i][0], "pass2": decided[2][i][0],
             "reason1": decided[1][i][1], "reason2": decided[2][i][1], "route": where[i],
             "route_note": DUPLICATE_NOTE if i in redone else "",
             "adjudication_decision": judged[i][0] if i in judged else "", "adjudication_reason": judged[i][1] if i in judged else "",
             "language_status": status[is_non_english(language[key_of[i]])],
             "no_abstract": "yes" if not abstracts[key_of[i]].strip() else "no"} for i in ids]
    frame = pd.DataFrame(rows)
    kept = frame.loc[frame["route"] != "exclude", ["key", "batch_id", "route"]]
    result = agreement({i: decided[1][i][0] for i in ids}, {i: decided[2][i][0] for i in ids})
    paths["screening"].mkdir(parents=True, exist_ok=True)
    paths["outputs"].mkdir(parents=True, exist_ok=True)
    frame.to_csv(paths["screening"] / "ta_routes.csv", index=False, encoding="utf-8", lineterminator="\n")
    kept.to_csv(paths["screening"] / "ta_kept.csv", index=False, encoding="utf-8", lineterminator="\n")
    # na_rep: an undefined kappa is the word nan, which float() and pandas read back; the default is an empty cell
    pd.DataFrame([{"stage": "title_abstract", **result}]).to_csv(paths["outputs"] / "agreement.csv", index=False,
                                                                  encoding="utf-8", lineterminator="\n", na_rep="nan")
    return {"routes": dict(sorted(Counter(frame["route"]).items())), "agreement": result,
            "by_language": {r: dict(Counter(frame.loc[frame["route"] == r, "language_status"])) for r in sorted(set(frame["route"]))},
            "no_abstract": int((frame["no_abstract"] == "yes").sum()), "duplicate_adjudications": len(redone),
            "adjudication": {"applied": paths["adjudication"].exists(), "read": len(judged),
                            "full_text": sum(d == "include" for d, _ in judged.values()),
                            "exclude": sum(d == "exclude" for d, _ in judged.values()), "kept": len(kept),
                            "still_adjudicate": len(adjudicate) - len(judged)},
            "aliases": {"applied": len(aliased), "by_word": dict(sorted(Counter(word for _, _, word in aliased).items()))}}


def main(argv):
    assert_pem_is_local()
    parser = argparse.ArgumentParser(prog="04_ta_batches.py", usage=USAGE)
    parser.add_argument("mode", nargs="?", choices=["collect"])
    parser.add_argument("--max-chars", type=int)
    parser.add_argument("--pass", dest="number", type=int, choices=PASSES)
    parser.add_argument("--only")
    args = parser.parse_args(argv)
    if args.max_chars is not None and args.max_chars < 1:
        parser.error("--max-chars must be a positive number")
    if args.mode == "collect" and (args.only or args.number or args.max_chars):
        parser.error("collect takes no other option")
    if bool(args.only) != bool(args.number):
        parser.error("--only B07 needs --pass N (the passes have their own batches), and --pass needs --only")
    try:
        if args.mode == "collect":
            summary = collect_passes(ROOT)
            result = summary["agreement"]
            print(f"routes {summary['routes']}; by language {summary['by_language']}; title-only {summary['no_abstract']}; "
                  f"duplicate_text sent to adjudication {summary['duplicate_adjudications']}")
            adj = summary["adjudication"]
            print(f"adjudication: read {adj['read']}, became full_text {adj['full_text']}, became exclude {adj['exclude']}; "
                  f"ta_kept {adj['kept']}" if adj["applied"] else
                  f"adjudication: no adjudication folder, none applied; {adj['still_adjudicate']} records still routed adjudicate; "
                  f"ta_kept {adj['kept']}")
            print(f"reason aliases applied {summary['aliases']['applied']} {summary['aliases']['by_word']} "
                  "(DEV-4: the reader's word is kept as the note after the carrier code)")
            print(f"agreement {result['percent']:.2f}% (n={result['n']}), Cohen's kappa {result['kappa']:.4f}")
        elif args.only:
            index = split_batch(ROOT, args.number, args.only, args.max_chars)
            print(f"pass {args.number}: {Path(args.only).stem} split into "
                  f"{sorted(f[:-4] for f in index[index['pass'] == str(args.number)]['batch_file'].unique() if f.startswith(Path(args.only).stem) and f != Path(args.only).stem + '.txt')}")
        else:
            index = write_batches(ROOT, args.max_chars or MAX_CHARS)
            print(f"{index['batch_id'].nunique()} records in {index['batch_file'].nunique()} batches per pass "
                  f"(max {args.max_chars or MAX_CHARS} characters); index {len(index)} rows")
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")


if __name__ == "__main__":
    main(sys.argv[1:])
