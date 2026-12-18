"""Phase 2, step 13: the author-check workbook, and its scoring. The study's ONE human audit.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/13_author_check.py                     draw the sample; write the workbook and the key
  PYTHONPATH=src python src/13_author_check.py score RETURNED.xlsx  read the author's returned workbook; write the result

INPUTS (09_reconcile.py's tables, after verification and adjudication):
  data/extraction/records.csv       the association records: `record_id`, `layer` and the columns of `pem.check.AUTHOR_FIELD_COLUMNS`
  data/extraction/exclusions.csv    the papers excluded at full text (`paper`, `stage`, `reason`, `matched_phrase`)

THE DRAW (plan, "Verification and the author check"): seed 27, 60 association records stratified by layer (`pem.check.draw_sample`) and 20
papers excluded at full text (`pem.check.draw_excluded`); fewer than that in a pool gives all of them. Both draws are made HERE and the
frames are handed to `pem.check.write_sample`, which does not draw: it writes the frames it is given and repeats `n` and `n_excluded` on its
`draw` sheet, so handing it a whole pool would write a workbook of every record whose own audit sheet claims 60. The drawn ids are written
into the workbook at draw time, so the sample is a deposited fact and never depends on re-running `random.sample` on another Python
version. A draw is never repeated: an existing workbook or key stops the run.

An excluded paper has no `record_id` in exclusions.csv; its id is its `paper` key, in the workbook and in the key. Only full-text exclusions
are audited (plan: title-and-abstract exclusions are NOT audited; that is the study's largest standing weakness and is disclosed). The pool is
therefore refused, not filtered, if it holds any other stage: a quiet widening of the sample would be a different audit.

WRITES (outputs/): author_check_workbook.xlsx (sheets `instructions`, `sample`, `draw`) and author_check_key.csv.
  `sample` is what the author fills in. It shows each record's id, paper, pesticide as printed and layer, and NOTHING the extraction found:
  one blank answer column per checked field (named as the field) for a record, and `exclusion_correct` (yes or no) for an excluded paper,
  beside the rule that fired. The key (record_id, check_set, the twelve fields) is the value after verification, with `n/a` where a field
  cannot apply (`pem.check.author_key`); it holds no values for the excluded papers, only their ids.

SCORE reads the author's returned workbook and writes outputs/author_check_result.csv (scope overall / field / exclusions) and
outputs/author_check_disagreements.csv (every cell on which the author and the key differ: record_id, field, key, answer). Per field it gives
the three denominators (records checked, blank in both, `n/a` in both, so the records where the field applies) and the rate over the records
where it applies; `redo` is `pem.check.fields_to_redo`: a field whose rate is strictly above 5% with at least 20 applicable records, or, if
none qualifies and the overall rate is above 5%, every field with a disagreement. The exclusions row counts the papers the author says should
not have been excluded; it is reported and never enters a field rate or the redo (a wrong exclusion is a screening finding, not an
extraction error). Nothing is written unless the whole workbook can be scored: a record with no answer in any field is REFUSED (it would
score as twelve errors), as is an exclusion not answered yes or no, an id that was not drawn, or a drawn id that is missing.
"""
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.check import (AUTHOR_CHECK_FIELDS, MIN_APPLICABLE, author_key, draw_excluded, draw_sample, error_rate,
                       error_rate_by_field, fields_to_redo, needs_redo, write_sample)

ROOT = Path(__file__).resolve().parents[1]
SEED, N_RECORDS, N_EXCLUDED = 27, 60, 20          # the registered values (plan, "Verification and the author check")
RECORD = "association_record"
EXCLUSION = "full_text_exclusion"
VERDICT = "exclusion_correct"
SAMPLE_COLUMNS = ["record_id", "paper", "pesticide_as_named", "layer", "reason", "matched_phrase", *AUTHOR_CHECK_FIELDS, VERDICT]
RESULT_COLUMNS = ["scope", "name", "n_checked", "n_blank_both", "n_na_both", "n_applicable", "n_disagree", "rate", "rate_applicable", "redo"]
USAGE = "usage: PYTHONPATH=src python src/13_author_check.py  |  PYTHONPATH=src python src/13_author_check.py score RETURNED.xlsx"
INSTRUCTIONS = [
    "Author check. One hold: do not change the ids in column A, and do not add, delete or re-sort rows.",
    "check_set = association_record: read the paper and write, in each of the twelve answer columns, what the paper says for that record "
    "(the record is the pesticide as printed in the paper, for the outcome group named in the id).",
    "Write n/a (exactly) in `molecule` where the record names only a class or does not name a pesticide, and in `class` where it names "
    "neither. Anywhere else a blank is an error.",
    "effect_estimate, ci_low and ci_high may be left blank when the paper gives none; a blank there is an answer.",
    "design is the design GROUP (for example case_control, cohort, cross_sectional, ecological), not the free-text design.",
    "check_set = full_text_exclusion: read the paper and write yes in exclusion_correct if the exclusion (the rule shown) was right, "
    "no if the paper should have been included. Do not fill the twelve fields for these rows.",
    "A record with no answer in any of its twelve fields is treated as not done and the workbook is refused.",
]


def _read(path) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise ValueError(f"{path} is missing")
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _paths(root, out=None) -> dict:
    out = Path(out) if out is not None else Path(root) / "outputs"
    return {"workbook": out / "author_check_workbook.xlsx", "key": out / "author_check_key.csv",
            "result": out / "author_check_result.csv", "disagreements": out / "author_check_disagreements.csv"}


# ---- the draw ----------------------------------------------------------------------------------------------------------

def load_pools(root) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(association records, full-text exclusions with `record_id` set from `paper`). ValueError, nothing drawn, for a pool that cannot
    be audited as it stands."""
    records, exclusions = _read(Path(root) / "data/extraction/records.csv"), _read(Path(root) / "data/extraction/exclusions.csv")
    if records.empty:
        raise ValueError("data/extraction/records.csv has no association records: nothing to check")
    unresolved = pd.Series(False, index=records.index)
    for column in ("level", "active"):
        if column in records.columns:
            unresolved |= records[column].eq("unresolved")
    if unresolved.any():
        raise ValueError(f"{int(unresolved.sum())} records are unresolved (09_reconcile.py lists them); the author cannot answer a "
                         "pesticide that was never placed")
    if exclusions.empty:
        raise ValueError("data/extraction/exclusions.csv has no full-text exclusions: the wrong-exclusion check has nothing to draw from")
    if "stage" not in exclusions.columns or "paper" not in exclusions.columns:
        raise ValueError("exclusions.csv lacks the column 'stage' or 'paper'")
    other = sorted(set(exclusions["stage"]) - {"full_text"})
    if other:
        raise ValueError(f"exclusions.csv holds stages other than full_text ({other}); only full-text exclusions are audited, and the "
                         "sample is not widened to the others")
    if exclusions["paper"].str.strip().eq("").any():
        raise ValueError("exclusions.csv has an exclusion with no paper key")
    return records, exclusions.assign(record_id=exclusions["paper"])


def sample_frames(records: pd.DataFrame, exclusions: pd.DataFrame):
    """(included, excluded): the drawn rows as `SAMPLE_COLUMNS` (answers blank, the key's values nowhere), and the drawn records as the
    `pem.check` frames the key is made from."""
    drawn = draw_sample(records, N_RECORDS, SEED)
    dropped = draw_excluded(exclusions, N_EXCLUDED, SEED)
    blank = {c: "" for c in SAMPLE_COLUMNS}
    included = pd.DataFrame([{**blank, "record_id": r.record_id, "paper": r.paper, "pesticide_as_named": r.pesticide_as_named,
                              "layer": r.layer} for r in drawn.itertuples()], columns=SAMPLE_COLUMNS)
    excluded = pd.DataFrame([{**blank, "record_id": r.record_id, "paper": r.paper, "reason": r.reason,
                              "matched_phrase": r.matched_phrase} for r in dropped.itertuples()], columns=SAMPLE_COLUMNS)
    return included, excluded, drawn, dropped


def _add_instructions(path) -> None:
    from openpyxl import load_workbook
    book = load_workbook(path)
    sheet = book.create_sheet("instructions", 0)
    for line in INSTRUCTIONS:
        sheet.append([line])
    sheet.column_dimensions["A"].width = 160
    book.save(path)


def _read_back(path, included: pd.DataFrame, excluded: pd.DataFrame, drawn) -> None:
    """The workbook as written must hold exactly the drawn ids and its own audit sheet must say so; RuntimeError otherwise."""
    sample = pd.read_excel(path, sheet_name="sample", dtype=str, keep_default_na=False)
    audit = pd.read_excel(path, sheet_name="draw", dtype=str, keep_default_na=False).set_index("item")["value"]
    got = {k: set(sample.loc[sample["check_set"] == k, "record_id"]) for k in (RECORD, EXCLUSION)}
    if got[RECORD] != set(included["record_id"]) or got[EXCLUSION] != set(excluded["record_id"]) or len(sample) != len(got[RECORD]) + len(got[EXCLUSION]):
        raise RuntimeError("the workbook does not hold the drawn ids")
    said = (audit["n_association_records_drawn"], audit["n_full_text_exclusions_drawn"], audit["seed"])
    if said != (str(len(got[RECORD])), str(len(got[EXCLUSION])), str(drawn)):
        raise RuntimeError(f"the workbook's audit sheet {said} disagrees with its rows")


def draw(root=None, out=None) -> dict:
    """Draw the sample, write the workbook and the key, return {"records": n, "exclusions": n}. RuntimeError if either file exists (a draw
    is never repeated); ValueError for a pool that cannot be audited. Nothing is left behind if the workbook is not what was drawn."""
    root = Path(ROOT if root is None else root)
    paths = _paths(root, out)
    present = [str(p) for k, p in paths.items() if k in ("workbook", "key") and p.exists()]
    if present:
        raise RuntimeError(f"{' and '.join(present)} already exists: the draw is a deposited fact and is never repeated (the author may hold the workbook)")
    records, exclusions = load_pools(root)
    included, excluded, drawn, dropped = sample_frames(records, exclusions)
    key = author_key(drawn).assign(check_set=RECORD)
    key = pd.concat([key, pd.DataFrame({"record_id": dropped["record_id"].to_numpy(), "check_set": EXCLUSION})], ignore_index=True)
    key = key.fillna("")[["record_id", "check_set", *AUTHOR_CHECK_FIELDS]]
    paths["workbook"].parent.mkdir(parents=True, exist_ok=True)
    write_sample(included, excluded, paths["workbook"], n=N_RECORDS, n_excluded=N_EXCLUDED, seed=SEED)
    try:
        _add_instructions(paths["workbook"])
        _read_back(paths["workbook"], included, excluded, SEED)
    except Exception:
        paths["workbook"].unlink(missing_ok=True)
        raise
    key.to_csv(paths["key"], index=False, encoding="utf-8", lineterminator="\n")
    return {"records": len(included), "exclusions": len(excluded)}


# ---- the score ---------------------------------------------------------------------------------------------------------

def _blank(column: pd.Series) -> pd.Series:
    return column.astype(str).str.strip().eq("")


def score(root, returned, out=None) -> pd.DataFrame:
    """The author's returned workbook against the key: the result table (RESULT_COLUMNS), also written, with the disagreements. ValueError,
    nothing written, if the workbook cannot be scored as it stands."""
    root = Path(ROOT if root is None else root)
    paths = _paths(root, out)
    key = _read(paths["key"])
    if not Path(returned).exists():
        raise ValueError(f"{returned} is missing")
    sample = pd.read_excel(returned, sheet_name="sample", dtype=str, keep_default_na=False)
    missing = [c for c in ("record_id", "check_set", *AUTHOR_CHECK_FIELDS, VERDICT) if c not in sample.columns]
    if missing:
        raise ValueError(f"the returned workbook lacks columns {missing}")
    unknown = sorted(set(sample["check_set"]) - {RECORD, EXCLUSION})
    if unknown:
        raise ValueError(f"the returned workbook has check_set values {unknown}")
    fields = list(AUTHOR_CHECK_FIELDS)
    answers, key_records = (sample[sample["check_set"] == RECORD][["record_id", *fields]],
                            key[key["check_set"] == RECORD][["record_id", *fields]])
    unanswered = sorted(answers.loc[answers[fields].apply(_blank).all(axis=1), "record_id"])
    if unanswered:
        raise ValueError(f"records with no answer in any field (not done, not twelve errors): {unanswered}")
    rate, bad = error_rate(key_records, answers)             # refuses a record missing from either side
    by_field, redo = error_rate_by_field(key_records, answers), set(fields_to_redo(key_records, answers))
    verdicts = sample[sample["check_set"] == EXCLUSION]
    expected = set(key.loc[key["check_set"] == EXCLUSION, "record_id"])
    if len(verdicts) != len(set(verdicts["record_id"])) or set(verdicts["record_id"]) != expected:
        raise ValueError("the excluded papers in the returned workbook are not the ones drawn "
                         f"(missing {sorted(expected - set(verdicts['record_id']))}, extra {sorted(set(verdicts['record_id']) - expected)})")
    said = verdicts[VERDICT].astype(str).str.strip().str.lower()
    badly = sorted(verdicts.loc[~said.isin(["yes", "no"]), "record_id"])
    if badly:
        raise ValueError(f"{VERDICT} must be yes or no for every excluded paper: {badly}")
    n_wrong = int(said.eq("no").sum())
    table = by_field.reset_index().rename(columns={"field": "name"}).assign(scope="field")
    table["redo"] = table["name"].isin(redo)
    overall = {"scope": "overall", "name": "all fields", "n_checked": len(key_records), "n_disagree": len(bad), "rate": rate,
               "redo": bool(needs_redo(rate))}
    exclusions = {"scope": "exclusions", "name": VERDICT, "n_checked": len(verdicts), "n_disagree": n_wrong,
                  "rate": n_wrong / len(verdicts) if len(verdicts) else 0.0, "redo": False}
    result = pd.concat([pd.DataFrame([overall]), table, pd.DataFrame([exclusions])], ignore_index=True)[RESULT_COLUMNS]
    result["redo"] = result["redo"].astype(bool)
    paths["result"].parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(paths["result"], index=False, encoding="utf-8", lineterminator="\n")
    bad.to_csv(paths["disagreements"], index=False, encoding="utf-8", lineterminator="\n")
    return result


def main(argv):
    assert_pem_is_local()
    try:
        if not argv:
            counts = draw()
            print(f"drew {counts['records']} association records and {counts['exclusions']} full-text exclusions at seed {SEED}; "
                  "workbook and key are in outputs/")
        elif len(argv) == 2 and argv[0] == "score":
            result = score(ROOT, argv[1])
            overall = result[result["scope"] == "overall"].iloc[0]
            print(f"overall error rate {overall['rate']:.3f} ({int(overall['n_disagree'])} cells); fields to redo: "
                  f"{result.loc[(result['scope'] == 'field') & result['redo'], 'name'].tolist() or 'none'}")
        else:
            sys.exit(USAGE)
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")


if __name__ == "__main__":
    main(sys.argv[1:])
