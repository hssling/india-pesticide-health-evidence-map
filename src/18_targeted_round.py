"""Phase 2, Task 24: the packs of the targeted round (DEV-21): a second re-read (`reread_02`) of two papers, by a fresh pair of readers and an adjudicator.

Run (NOT with -I: isolated mode ignores PYTHONPATH):
  PYTHONPATH=src python src/18_targeted_round.py readers        build the two readers' packs (before the readers run)
  PYTHONPATH=src python src/18_targeted_round.py adjudication   build the adjudicator's pack (AFTER both readers' CSVs are saved)

LAYOUT, as the first re-read's (data_raw/extraction/reread/), all under the git-ignored data_raw/ (third-party text is never committed):
  data_raw/extraction/reread_02/pass1/<paper>.txt, pass2/<paper>.txt      the readers' packs: `07_extract_batches.prompt_for` on the paper as the registered
                                                                           round was given it (the frozen docs/prompts/extract.md and docs/EXTRACTION_FORM.md, then the paper)
  data_raw/extraction/reread_02/readers.json                              the papers the two readers were given; the adjudication must cover exactly these
  data_raw/extraction/reread_02/returned/pass1/*.csv, pass2/*.csv         the two readers' outputs (saved by the controller; never edited)
  data_raw/extraction/reread_02/packs_adj/<paper>.txt + reread_02.json    the adjudicator's pack: the frozen docs/prompts/adjudicate.md, extract.md and the form, a note on
                                                                           why the paper is here, the two readers' disagreements and rows, and the paper
  data_raw/extraction/reread_02/adjudication/reread_adj_rows.csv, reread_adj_log.csv   the adjudicator's output (saved by the controller; read by `pem.rereadmerge`)

The first re-read's packs were made by running `07_extract_batches.write_batches` against a scratch root (progress ledger, 18 Dec); no builder of it was committed.
This one is committed. It calls the same `load_papers` and `prompt_for` as `write_batches`, so a pack of a paper whose text has not changed is byte for byte the
registered round's batch file (the real-data test checks it). The adjudicator's pack had no committed builder either; this one follows the packs of Task 23
(adj_gap_01): the frozen prompts unedited, then a "why this paper is in your pack" paragraph and the readers' rows. The adjudicator's standing rules
(.superpowers/.../adjudicator_standing_rules.md) are not in the pack; the controller adds them at dispatch, as for every earlier batch.

Nothing is run here but string assembly and file writing: no reader and no adjudicator.
"""
import csv
import importlib
import io
import json
import re
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem import rereadmerge
from pem.evidence import screen
from pem.fulltext import _file_name

eb = importlib.import_module("07_extract_batches")

ROOT = Path(__file__).resolve().parents[1]
ROUND = "reread_02"
KEYS = ("pmid:23543683", "pmid:29450776")
EXTRACTION = Path("data_raw") / "extraction"
MANIFEST = Path("data") / "extraction" / "manifest.csv"

# Blind by design (Task 24 fix 0, 0b): the second reading exists because the study's record of these papers is in doubt, so the paragraphs say only WHY the paper is read
# again, never what an earlier adjudication decided or wrote.
_JUDGE = ("A fresh pair of readers has read the paper, each without seeing any earlier output. Judge the two readings against the paper on the standard prompt: decide its "
          "eligibility from the text, and write ALL its rows. If the paper reports no exposure-outcome association you can record, write no association row and say so in a "
          "log row with `field` = `agreed:row` and the reason.")
WHY = {
    "pmid:23543683": ("This paper is read again by two fresh readers because the study's record of it is incomplete: no result was ever extracted from it. The paper is "
                      "abstract-only (you have its title and abstract). " + _JUDGE),
    "pmid:29450776": ("This paper is read again by two fresh readers because the study's record of it is incomplete: no result was ever extracted from it. The paper is "
                      "abstract-only (you have its title and abstract). " + _JUDGE),
}
GENERIC_WHY = ("This paper is read a second time by a fresh pair of readers because the study's record of it is incomplete. " + _JUDGE)
OUTPUT_NOTE = (f"Write your rows to `reread_adj_rows.csv` and your log to `reread_adj_log.csv` (the header of `docs/prompts/extract.md` for the rows; `key,field,pass1,pass2,"
               "decision,reason` for the log). In the log, write a key as the paper alone (`pmid:...`) for a paper-level line, and as `paper | pesticide | outcome group` "
               "for an association line.")


def _read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def _folders(root):
    base = Path(root) / EXTRACTION / ROUND
    return {"pass1": base / "pass1", "pass2": base / "pass2", "returned1": base / "returned" / "pass1", "returned2": base / "returned" / "pass2",
            "packs_adj": base / "packs_adj", "adjudication": base / "adjudication"}


def write_reader_packs(root, keys=KEYS, papers=None) -> pd.DataFrame:
    """Write one reader pack per key into reread_02/pass1/ and pass2/ and return (key, file, fulltext_status, bytes). `papers` (default: `07.load_papers(root)`)
    is the list of {key, fulltext_status, text, abstract, title}. ValueError if a key is not among them, or if either reader's output folder already holds a CSV
    (writing again would orphan it)."""
    folders = _folders(root)
    held = [p for n in ("returned1", "returned2") if folders[n].exists() for p in folders[n].glob("*.csv")]
    if held:
        raise ValueError(f"reader output already exists ({held[0]}): packs are not written again over a round that has been read (writing again would orphan it)")
    papers = eb.load_papers(root)[0] if papers is None else papers
    by_key = {p["key"]: p for p in papers}
    absent = [k for k in keys if k not in by_key]
    if absent:
        raise ValueError(f"not among the papers sent to the readers: {absent}")
    index = []
    for key in keys:
        text = eb.prompt_for(by_key[key])
        name = f"{_file_name(key)}.txt"
        for number in ("pass1", "pass2"):
            folders[number].mkdir(parents=True, exist_ok=True)
            (folders[number] / name).write_text(text, encoding="utf-8", newline="\n")
        index.append((key, name, by_key[key]["fulltext_status"], len((folders["pass1"] / name).read_bytes())))
    table = pd.DataFrame(index, columns=["key", "file", "fulltext_status", "bytes"])
    # the papers the readers were given: `pem.rereadmerge` refuses an adjudication of this round that leaves one out or adds one (Task 24 fix 1, I2)
    (Path(root) / EXTRACTION / ROUND / rereadmerge.ROUND_READERS).write_text(
        json.dumps({"round": ROUND, "papers": table.to_dict("records")}, indent=1), encoding="utf-8", newline="\n")
    return table


def _as_csv(frame, columns) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for record in frame.to_dict("records"):
        writer.writerow({c: record.get(c, "") for c in columns})
    return buffer.getvalue()


def _paper_text(pack, key) -> str:
    """The paper as the reader was given it: the pack after its own `### key` line (the line `prompt_for` writes, never one inside the frozen prompts)."""
    text = Path(pack).read_text(encoding="utf-8")
    marker = f"\n### {key}\n"
    if text.count(marker) != 1:
        raise ValueError(f"{Path(pack).name}: expected exactly one `### {key}` line, found {text.count(marker)}")
    return text[text.index(marker) + len(marker) - 1:].strip()


def write_adjudication_packs(root, keys=KEYS) -> pd.DataFrame:
    """Write the adjudicator's pack of each key into reread_02/packs_adj/ (+ reread_02.json) and return (key, file, fulltext_status, bytes). Reads both readers' CSVs
    through `07.collect_extraction` (the form's own checks, against the status each was given), compares them with `07.reconcile_passes`. The pack is BLIND to the first
    adjudication: its rows are not shown (the second reading exists because that adjudication is in doubt). ValueError if a reader's output is missing or malformed, or if the round has
    already been adjudicated."""
    root = Path(root)
    folders = _folders(root)
    if any((folders["adjudication"] / n).exists() for n in (rereadmerge.ROUND_ROWS, rereadmerge.ROUND_LOG)):
        raise ValueError(f"{folders['adjudication']} already holds the adjudicator's output: the pack is not written again over a round that has been adjudicated")
    manifest = _read(root / MANIFEST)
    sent = dict(zip(manifest["key"], manifest["fulltext_status"]))
    frames = {}
    for number in (1, 2):
        try:
            frames[number] = eb.collect_extraction(folders[f"returned{number}"], list(keys), fulltext_status=sent)
        except ValueError as err:
            raise ValueError(f"pass {number}: {err}") from err
    _, disagreements = eb.reconcile_passes(frames[1], frames[2])
    prompts = ROOT / "docs"
    adjudicate = (prompts / "prompts" / "adjudicate.md").read_text(encoding="utf-8")
    extract = (prompts / "prompts" / "extract.md").read_text(encoding="utf-8")
    form = (prompts / "EXTRACTION_FORM.md").read_text(encoding="utf-8")
    columns = list(rereadmerge.EXTRACT_COLUMNS)
    folders["packs_adj"].mkdir(parents=True, exist_ok=True)
    index = []
    for key in keys:
        one, two = (frames[n][frames[n]["paper"] == key] for n in (1, 2))
        lines = disagreements[(disagreements["paper"] == key) & ~disagreements["field"].str.startswith("rule")]
        prow = one[one["row_type"] == "paper"].iloc[0].to_dict()
        verdict = screen({**prow, "design": prow["design_group"]})
        shown = "".join(",".join('"%s"' % str(r[c] or "").replace('"', '""') for c in ("key", "field", "pass1", "pass2")) + "\n" for r in lines.to_dict("records"))
        parts = [adjudicate, "\n\n---\n\n## The extraction form these rows must follow\n\n", extract,
                 "\n\n---\n\n## The extraction form in full, including the risk-of-bias rules\n\n", form,
                 f"\n\n---\n\n## Paper: {key}  (fulltext_status: {sent[key]})\n",
                 f"\n### Why this paper is in your pack\n\n{WHY.get(key, GENERIC_WHY)}\n\n{OUTPUT_NOTE}\n",
                 f"\n- the eligibility rule's verdict on the readers' paper row: keep={verdict['keep']}, reason={verdict['reason']}, adjudicate={verdict['adjudicate']}, "
                 f"matched_phrase={verdict['matched_phrase']!r}\n",
                 f"\n### Disagreements to settle ({len(lines)})\n\n```\nkey,field,pass1,pass2\n{shown}```\n",
                 "\n### Reader 1 rows\n\n```\n" + _as_csv(one, columns) + "```\n\n### Reader 2 rows\n\n```\n" + _as_csv(two, columns) + "```\n"]
        parts.append(f"\n### The paper\n\n### {key}\n\n" + _paper_text(folders["pass1"] / f"{_file_name(key)}.txt", key) + "\n")
        path = folders["packs_adj"] / f"{_file_name(key)}.txt"
        path.write_text("".join(parts), encoding="utf-8", newline="\n")
        index.append({"key": key, "file": path.name, "status": sent[key], "bytes": len(path.read_bytes())})
    (folders["packs_adj"] / f"{ROUND}.json").write_text(
        json.dumps({"batch": ROUND, "expected_returns": [rereadmerge.ROUND_ROWS, rereadmerge.ROUND_LOG], "save_to": folders["adjudication"].relative_to(root).as_posix(),
                    "papers": index}, indent=1), encoding="utf-8", newline="\n")
    return pd.DataFrame(index).rename(columns={"status": "fulltext_status"})


USAGE = "usage: PYTHONPATH=src python src/18_targeted_round.py readers|adjudication"


def main(argv):
    assert_pem_is_local()
    if argv not in (["readers"], ["adjudication"]):
        sys.exit(USAGE)
    try:
        table = write_reader_packs(ROOT) if argv == ["readers"] else write_adjudication_packs(ROOT)
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped: {err}")
    print(table.to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1:])
