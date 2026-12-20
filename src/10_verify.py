"""Phase 2, step 10: the verification pass over every extracted association row, and its comparison by code.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/10_verify.py            write the verifier's prompt files and data/verification/rows.csv
  PYTHONPATH=src python src/10_verify.py collect    read the verdicts, compare by code, write data/verification/corrections.csv
  PYTHONPATH=src python src/10_verify.py --arm            the same for the backward-citation arm's rows (Task 30, DEV-26), into files of its own
  PYTHONPATH=src python src/10_verify.py --arm collect

WHAT IS VERIFIED. Every association row of every paper that is a study (09_reconcile.py's decisions, BEFORE any correction), not only
the rows that print an estimate: the plan verifies "every extracted effect estimate and direction", and a row without an estimate still has
a direction and an effect measure the paper can contradict. One prompt file per paper in data_raw/verification/batches/ (git-ignored: it
holds third-party text), made of the frozen docs/prompts/verify.md, the paper's rows as the verifier is to read them, and the paper (the
full text or the abstract the reader was given). data/verification/rows.csv (committed: values only) is the primary reading that was
sent, and the key of the comparison; `record_id` is `09_reconcile.row_id`, the id records.csv and the author check use.

WHAT COMES BACK is the verifier's `record_id,paper,verdict,field,extracted,paper_value,where` in data_raw/verification/returned/*.csv. It is
read strictly: every row sent has a verdict and no other row has; `ok` is one row; `wrong` is one row per field (one of the five verified
fields) and carries the paper's value; `unverifiable` is one row; a verdict names the paper it was sent with; and the `extracted` value a
`wrong` row quotes must be the value that was sent (a verifier that quotes something else was reading another row).

THE COMPARISON IS MADE BY CODE, not by the verifier's judgement of "close enough" (plan, Verification). `verifier_frame` turns the verdicts
into the verifier's VALUES (the value sent for an `ok` row's five fields; the paper's value for a field a `wrong` row names; no row at
all for an `unverifiable` record) and `pem.check.verify_compare` compares them with the primary reading as printed numbers (1.8 is 1.80;
1.83 is not 1.8). A `wrong` row whose two values are the same printed number is therefore not a disagreement and is dismissed (and
counted); an `unverifiable` record is listed on all five fields. Every remaining disagreement goes to adjudication against the paper:
`corrections.csv` lists them (record_id, field, primary, verifier) with empty `decision` and `reason` columns for the adjudicator's
answer, and `to_adjudicate.csv` gives the verifier's own rows (with `where`) for the same items. 09_reconcile.py refuses any correction
that has no decision, so a disagreement cannot be left unsettled by accident. A corrections.csv that already holds decisions is never
overwritten.

THE BACKWARD ARM (`--arm`, Task 30, DEV-26). The arm was reconciled with verification off (`19_reconcile_backward.round_tables(corrections=False)`), so its rows were never verified. `--arm` is the SAME code, the same
frozen docs/prompts/verify.md, the same strict reading and the same comparison by `pem.check.verify_compare`; only the paths and the row source differ. The rows are the arm's included association rows BEFORE any
correction, from `19_reconcile_backward.round_tables(corrections=False)` (the reading code itself, not the committed CSVs), `record_id` = `09_reconcile.row_id`; the papers are `07_extract_batches.load_papers(root, arm=True)`.
The paths take the suffix `_backward`: data/verification/{rows,corrections,to_adjudicate}_backward.csv, data_raw/verification/batches_backward/ and returned_backward/. A round with no included paper (the top-up
has none) is skipped; a top-up that DID have included rows is refused, because `19_reconcile_backward` would read its corrections from corrections_backward_topup.csv, which this mode does not write. The registered
mode (no `--arm`) is unchanged.
"""
import csv
import importlib
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.check import VERIFY_FIELDS, _cell, verify_compare
from pem.fulltext import _file_name

rec = importlib.import_module("09_reconcile")
eb = importlib.import_module("07_extract_batches")

ROOT = Path(__file__).resolve().parents[1]
ROWS_COLUMNS = ["record_id", "paper", "pesticide_as_named", "outcome_text", "effect_measure", "estimate", "ci_low", "ci_high", "direction"]
VERDICT_COLUMNS = ["record_id", "paper", "verdict", "field", "extracted", "paper_value", "where"]
VERDICTS = ("ok", "wrong", "unverifiable")
UNVERIFIABLE = "unverifiable"
USAGE = "usage: PYTHONPATH=src python src/10_verify.py [--arm]  |  PYTHONPATH=src python src/10_verify.py [--arm] collect"
SUFFIX = {False: "", True: "_backward"}               # the arm's files are the registered round's with this suffix


def _paths(root, arm=False):
    """The files of one mode: the registered round's, or (`arm`) the backward arm's, the same names with the suffix `_backward`."""
    root, sfx = Path(root), SUFFIX[bool(arm)]
    return {"rows": root / "data" / "verification" / f"rows{sfx}.csv", "corrections": root / "data" / "verification" / f"corrections{sfx}.csv",
            "to_adjudicate": root / "data" / "verification" / f"to_adjudicate{sfx}.csv",
            "batches": root / "data_raw" / "verification" / f"batches{sfx}", "returned": root / "data_raw" / "verification" / f"returned{sfx}"}


def _read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


# ---- what is sent ----------------------------------------------------------------------------------------------------

def verification_rows(assoc) -> pd.DataFrame:
    """The rows the verifier reads: every association row of `assoc` (09's included rows, with `row_id`), as ROWS_COLUMNS."""
    out = assoc.assign(record_id=assoc["row_id"])[ROWS_COLUMNS]
    return out.sort_values("record_id").reset_index(drop=True)


def verify_prompt(paper, rows) -> str:
    """The prompt for one paper: the frozen verification prompt, the paper's rows, then the paper as the reader was given it. `paper` is
    the dict `07_extract_batches.load_papers` returns; ValueError for anything `prompt_for` refuses (a status other than full or
    abstract_only, a full paper with no text, an abstract-only paper with no abstract)."""
    key = str(paper.get("key") or "").strip()
    body = eb.prompt_for(paper).split(f"\n### {key}\n", 1)[1]          # the status line and the text: the extraction prompt's head is dropped
    protocol = (Path(ROOT) / "docs" / "prompts" / "verify.md").read_text(encoding="utf-8").strip()
    table = rows.to_csv(index=False, lineterminator="\n")
    return f"{protocol}\n\n---\n\nThe rows to verify for this paper:\n\n{table}\n---\n\n### {key}\n{body}"


def arm_assoc(root) -> pd.DataFrame:
    """The backward arm's included association rows BEFORE any correction (the arm's equivalent of `09_reconcile`'s `tables.assoc_rows` in the registered mode), read by the arm's own
    reading code, `19_reconcile_backward.round_tables(corrections=False)`. A round with no included paper is skipped (the top-up has none). RuntimeError for a top-up that has included
    rows (see the module docstring) and for two rows with one `row_id` (a verdict could not tell them apart)."""
    arm_mod = importlib.import_module("19_reconcile_backward")
    frames = []
    for i, (source, arm) in enumerate(arm_mod.ROUNDS):
        with arm_mod.arm_vocabulary():
            assoc = arm_mod.round_tables(root, arm, corrections=False)[0].assoc_rows
        if assoc.empty:
            continue
        if i > 0:
            raise RuntimeError(f"the {source} round has {len(assoc)} included association rows: `10_verify.py --arm` verifies the arm round only, because 19_reconcile_backward would read this "
                               f"round's corrections from corrections_{source}.csv, which this mode does not write")
        frames.append(assoc)
    assoc = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=rec.EXTRACT_COLUMNS + ["row_id"])
    if assoc["row_id"].duplicated().any():
        raise RuntimeError(f"two arm rows have one record_id: {sorted(assoc.loc[assoc['row_id'].duplicated(), 'row_id'])[:5]}")
    return assoc


def write_batches(root=ROOT, arm=False) -> pd.DataFrame:
    """Write one prompt file per included paper and data/verification/rows.csv; return the rows. RuntimeError, nothing written, if a
    verdict file already exists (writing again would orphan it) or an included paper has no text or abstract. `arm`: the backward arm's
    rows, papers and files (`rows_backward.csv`, `batches_backward/`)."""
    paths = _paths(root, arm)
    returned = sorted(paths["returned"].glob("*.csv")) if paths["returned"].is_dir() else []
    if returned:
        raise RuntimeError(f"verdicts already exist ({len(returned)} files, for example {returned[0]}); writing the batches again would "
                           "orphan them")
    if arm:
        assoc = arm_assoc(root)
    else:
        kwargs, _ = rec.load_inputs(root, with_corrections=False, need_map=False)
        assoc = rec.build_tables(**kwargs).assoc_rows
    rows = verification_rows(assoc)
    papers, _ = eb.load_papers(root, True) if arm else eb.load_papers(root)
    by_key = {p["key"]: p for p in papers}
    absent = sorted(set(rows["paper"]) - set(by_key))
    if absent:
        raise RuntimeError(f"included papers with no text or abstract to send: {absent[:10]}")
    names = {key: f"{_file_name(key)}.txt" for key in sorted(set(rows["paper"]))}
    if len(set(names.values())) != len(names):
        raise RuntimeError("two record keys give one file name")
    prompts = {key: verify_prompt(by_key[key], rows[rows["paper"] == key]) for key in names}
    paths["batches"].mkdir(parents=True, exist_ok=True)
    for old in paths["batches"].glob("*.txt"):
        old.unlink()
    for key, name in names.items():
        (paths["batches"] / name).write_text(prompts[key], encoding="utf-8", newline="\n")
    paths["rows"].parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(paths["rows"], index=False, encoding="utf-8", lineterminator="\n")
    return rows


# ---- what comes back -------------------------------------------------------------------------------------------------

def read_verdicts(folder) -> pd.DataFrame:
    """The rows of every CSV in the folder, strictly: exactly the verifier's header, whole rows, a verdict from VERDICTS."""
    folder = Path(folder)
    files = sorted(folder.glob("*.csv")) if folder.is_dir() else []
    if not files:
        raise ValueError(f"no CSV in {folder}")
    rows, problems = [], []
    for path in files:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            header = [h.strip() for h in next(reader, [])]
            if sorted(header) != sorted(VERDICT_COLUMNS):
                raise ValueError(f"{path.name}: the header is not the verifier's {VERDICT_COLUMNS}")
            for cells in reader:
                if not cells:
                    continue
                if len(cells) != len(header):
                    problems.append(f"{path.name} line {reader.line_num} is cut off or has extra cells")
                    continue
                rows.append(dict(zip(header, (c.strip() for c in cells))))
    if problems:
        raise ValueError("; ".join(problems))
    return pd.DataFrame(rows, columns=VERDICT_COLUMNS)


def check_verdicts(verdicts, primary) -> list:
    """Every way the verdict file can fail to be about the rows that were sent. A list of problems, empty when it is sound."""
    problems = []
    sent = primary.set_index("record_id")
    bad = sorted(set(verdicts["verdict"]) - set(VERDICTS))
    if bad:
        problems.append(f"a verdict outside {VERDICTS}: {bad}")
    for rid in sorted(set(verdicts["record_id"]) - set(sent.index)):
        problems.append(f"a verdict for {rid!r}, which was not sent")
    absent = sorted(set(sent.index) - set(verdicts["record_id"]))
    if absent:
        problems.append(f"{len(absent)} rows sent have no verdict, for example {absent[:5]}")
    for rid, group in verdicts[verdicts["record_id"].isin(sent.index)].groupby("record_id"):
        kinds = set(group["verdict"])
        if (group["paper"] != sent.at[rid, "paper"]).any():
            problems.append(f"{rid}: the verdict names a different paper than the one sent")
        if len(kinds) > 1:
            problems.append(f"{rid}: mixes verdicts {sorted(kinds)}")
        elif kinds == {"ok"} and len(group) > 1:
            problems.append(f"{rid}: more than one `ok` row")
        elif kinds == {UNVERIFIABLE} and len(group) > 1:
            problems.append(f"{rid}: more than one `unverifiable` row")
        elif kinds == {"wrong"}:
            if group["field"].duplicated().any():
                problems.append(f"{rid}: the same field is named twice")
            for r in group.to_dict("records"):
                if r["field"] not in VERIFY_FIELDS:
                    problems.append(f"{rid}: a `wrong` row names the field {r['field']!r}, not one of {VERIFY_FIELDS}")
                elif _cell(r["extracted"]) != _cell(sent.at[rid, r["field"]]):
                    problems.append(f"{rid}: the verifier quotes {r['extracted']!r} for {r['field']} but {sent.at[rid, r['field']]!r} was sent")
    return problems


def verifier_frame(verdicts, primary) -> pd.DataFrame:
    """The verifier's VALUES as a frame (record_id and the five verified fields), for `pem.check.verify_compare`: the value that was sent
    for every field an `ok` or `wrong` row does not name, the paper's value for a field a `wrong` row names, and NO row for a record the
    verifier called `unverifiable` (so the comparison lists it as present in one pass only). `primary` is the rows that were sent."""
    frame = primary[["record_id", *VERIFY_FIELDS]].copy().set_index("record_id")
    unverifiable = set(verdicts.loc[verdicts["verdict"] == UNVERIFIABLE, "record_id"])
    for r in verdicts[verdicts["verdict"] == "wrong"].to_dict("records"):
        if r["field"] not in VERIFY_FIELDS:
            raise ValueError(f"{r['record_id']}: {r['field']!r} is not a verified field")
        frame.at[r["record_id"], r["field"]] = r["paper_value"]
    frame = frame[~frame.index.isin(unverifiable) & frame.index.isin(set(verdicts["record_id"]))]
    return frame.reset_index()


def to_adjudicate(verdicts) -> pd.DataFrame:
    """The verifier's rows that go to adjudication: every `wrong` row and every `unverifiable` row (an `ok` row does not)."""
    return verdicts[verdicts["verdict"].isin(["wrong", UNVERIFIABLE])].reset_index(drop=True)


def disagreements(verdicts, primary) -> tuple[pd.DataFrame, int]:
    """(the corrections frame, the number of `wrong` rows the code dismissed because the printed values are the same). The frame is
    CORRECTION_COLUMNS with empty decision and reason."""
    found = verify_compare(primary[["record_id", *VERIFY_FIELDS]], verifier_frame(verdicts, primary))
    sent = primary.set_index("record_id")
    rows = []
    for r in found.to_dict("records"):
        if r["field"] == "record_id":           # present in the primary reading and absent from the verifier's: unverifiable
            rows += [{"record_id": r["record_id"], "field": f, "primary": sent.at[r["record_id"], f], "verifier": UNVERIFIABLE}
                     for f in VERIFY_FIELDS]
        else:
            rows.append({"record_id": r["record_id"], "field": r["field"], "primary": r["primary"], "verifier": r["verifier"]})
    out = pd.DataFrame(rows, columns=["record_id", "field", "primary", "verifier"]).assign(decision="", reason="")
    wrong = verdicts[verdicts["verdict"] == "wrong"]
    return out[rec.CORRECTION_COLUMNS], len(wrong) - int(out[out["verifier"] != UNVERIFIABLE].shape[0])


def collect(root=ROOT, arm=False) -> dict:
    """Read the verdicts, compare, write corrections.csv and to_adjudicate.csv (`arm`: the `_backward` files). ValueError, nothing written, if the verdict file is not sound
    or a corrections.csv that holds decisions already exists."""
    paths = _paths(root, arm)
    if not paths["rows"].exists():
        raise ValueError(f"{paths['rows']} is missing: write the batches first")
    primary, verdicts = _read(paths["rows"]), read_verdicts(paths["returned"])
    problems = check_verdicts(verdicts, primary)
    if problems:
        raise ValueError("; ".join(problems))
    if paths["corrections"].exists() and _read(paths["corrections"])["decision"].str.strip().ne("").any():
        raise ValueError(f"{paths['corrections']} already holds decisions; it is not overwritten")
    corrections, dismissed = disagreements(verdicts, primary)
    asked = to_adjudicate(verdicts)
    confirmed = {(r["record_id"], r["field"]) for r in corrections.to_dict("records")}
    asked = asked[[(r["verdict"] == UNVERIFIABLE) or ((r["record_id"], r["field"]) in confirmed) for r in asked.to_dict("records")]]
    paths["corrections"].parent.mkdir(parents=True, exist_ok=True)
    corrections.to_csv(paths["corrections"], index=False, encoding="utf-8", lineterminator="\n")
    asked.to_csv(paths["to_adjudicate"], index=False, encoding="utf-8", lineterminator="\n")
    kinds = verdicts.drop_duplicates("record_id")["verdict"].value_counts().to_dict()
    return {"rows": len(primary), "verdicts": kinds, "disagreements": len(corrections), "dismissed_wrong_rows": dismissed,
            "unverifiable_records": int(kinds.get(UNVERIFIABLE, 0))}


def main(argv):
    assert_pem_is_local()
    arm = argv[:1] == ["--arm"]
    if argv[arm:] not in ([], ["collect"]):
        sys.exit(USAGE)
    try:
        if argv[arm:]:
            s = collect(ROOT, arm)
            print(f"{s['rows']} rows verified {s['verdicts']}; {s['disagreements']} disagreements for adjudication "
                  f"(data/verification/corrections{SUFFIX[arm]}.csv); {s['dismissed_wrong_rows']} `wrong` rows dismissed because the printed values are the same")
        else:
            rows = write_batches(ROOT, arm)
            print(f"{len(rows)} rows of {rows['paper'].nunique()} papers: {_paths(ROOT, arm)['batches']}")
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped, nothing was written: {err}")


if __name__ == "__main__":
    main(sys.argv[1:])
