"""The `decisions` sheet of the author-check workbook (Task 31, DEV-27): every OTHER decision the author must make, each row built from a committed file.

The sample sheet audits the extraction and stays blind (DEV-11). The decisions are not an audit: they are open questions the pipeline held for the author. Five kinds:

  eligibility_registered   a provisional eligibility row of the registered round (data/extraction/eligibility_overrides*.csv with an `author_question`)   keep_excluded / include
  hold_backward            a provisional hold of the arm (data/extraction/provisional_backward.csv, its `author_question`)                                 keep_excluded / include
  population_group         a multi-paper group of the union grouping (outputs/population_union_author_check.csv)                                           confirm / split
  unresolved_name          a record whose pesticide could not be placed (data/extraction/records_combined.csv, level `unresolved`)                         free text: the registry parent, a class, or unspecified
  direction                a direction judgement flagged for the author check (data/verification/direction_recheck.csv, its `ground` says so)             not_reported / inverse / positive / null / mixed

`build_decisions` returns one row per decision (`DECISION_COLUMNS`), the question in plain words, ids `D001...` in the order above. `held_back` says which records and papers the decisions are
ABOUT: they are kept out of the sample's pools, so that the author is never shown, on this sheet, an extracted value of an item that is also a blind sample item (DEV-11), and is never asked
the same thing twice. `read_answers` reads the author's returned sheet (text cells only), checks it is the sheet that was issued and that every answer is on its list, and reports a missing
answer as missing: nothing is defaulted and nothing is applied.
"""
import re
from pathlib import Path

import pandas as pd

DECISION_COLUMNS = ["decision_id", "kind", "record", "question", "choices", "from_file", "author_answer", "author_note"]
ELIGIBILITY = ("keep_excluded", "include")
GROUP = ("confirm", "split")
DIRECTION = ("not_reported", "inverse", "positive", "null", "mixed")
FREE = None                                                          # a kind whose answer is free text (with a dropdown that only warns)
CHOICES = {"eligibility_registered": ELIGIBILITY, "hold_backward": ELIGIBILITY, "population_group": GROUP, "unresolved_name": FREE, "direction": DIRECTION}
KINDS = tuple(CHOICES)
FILES = {"eligibility_registered": "data/extraction/eligibility_overrides_provisional.csv", "hold_backward": "data/extraction/provisional_backward.csv",
         "population_group": "outputs/population_union_author_check.csv", "unresolved_name": "data/extraction/records_combined.csv",
         "direction": "data/verification/direction_recheck.csv"}
# the ground sentences of data/verification/direction_recheck.csv that send a row to the author check: "flagged for the author check", or a sentence ending "..., flagged"
_FLAGGED = re.compile(r"for the author check|, flagged\s*$")
UNRESOLVED_HELP = "the registry parent active (lower case), a chemical class, or the word unspecified"


def _read(root, rel) -> pd.DataFrame:
    path = Path(root) / rel
    if not path.exists():
        raise ValueError(f"{path} is missing")
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _need(frame, columns, name):
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise ValueError(f"{name} lacks the columns {missing}")


def _provisional_eligibility(root) -> pd.DataFrame:
    """The rows of every data/extraction/eligibility_overrides*.csv that carries an `author_question` (the provisional twin of the table): (paper, author_question, from_file)."""
    rows = []
    for path in sorted((Path(root) / "data" / "extraction").glob("eligibility_overrides*.csv")):
        table = pd.read_csv(path, dtype=str, keep_default_na=False)
        if "author_question" not in table.columns:
            continue
        _need(table, ["paper", "decision", "reason"], path.name)
        rows += [{"paper": r["paper"], "author_question": r["author_question"], "decision": r["decision"], "reason": r["reason"],
                  "from_file": f"data/extraction/{path.name}"} for r in table.to_dict("records")]
    return pd.DataFrame(rows, columns=["paper", "author_question", "decision", "reason", "from_file"])


def direction_rows(root) -> pd.DataFrame:
    """The rows of direction_recheck.csv whose ground sends them to the author check."""
    table = _read(root, FILES["direction"])
    _need(table, ["record_id", "extracted", "adjudicator", "applied", "ground"], "direction_recheck.csv")
    return table[[bool(_FLAGGED.search(g)) for g in table["ground"]]].reset_index(drop=True)


def _status_phrase(paper_status, paper) -> str:
    row = paper_status[paper_status["paper"] == paper]
    if row.empty:
        return ""
    status, reason = row["status"].iloc[0], row["reason"].iloc[0]
    held = f"The paper is held now as {status} ({reason})."
    if status == "retracted":
        held += " It is retracted, so a retraction keeps it out of the evidence map whatever you answer here."
    return held


def build_decisions(root) -> pd.DataFrame:
    """One row per decision (`DECISION_COLUMNS`), `author_answer` and `author_note` blank. ValueError, naming the file, for a missing file or column."""
    status = _read(root, "data/extraction/paper_status_combined.csv")
    rows = []

    def add(kind, record, question):
        rows.append({"kind": kind, "record": record, "question": question, "choices": " / ".join(CHOICES[kind]) if CHOICES[kind] else UNRESOLVED_HELP,
                     "from_file": FILES[kind], "author_answer": "", "author_note": ""})

    for r in _provisional_eligibility(root).to_dict("records"):
        add("eligibility_registered", r["paper"], f"{r['author_question']} {_status_phrase(status, r['paper'])} Answer keep_excluded (the paper stays out) or include.".strip())
        rows[-1]["from_file"] = r["from_file"]
    hold = _read(root, FILES["hold_backward"])
    _need(hold, ["paper", "author_question"], "provisional_backward.csv")
    for r in hold.to_dict("records"):
        add("hold_backward", r["paper"], f"{r['author_question']} Answer keep_excluded or include (and, if include, write in author_note where the paper states its people live).")
    groups = _read(root, FILES["population_group"])
    _need(groups, ["group", "papers", "n_papers", "n_values", "n_differ", "registered_map_kept_apart", "run1_kept_apart"], "population_union_author_check.csv")
    for r in groups.to_dict("records"):
        extra = []
        if r["n_differ"] == "yes":
            extra.append("The sample sizes the papers list differ, which the grouping rule says keeps populations apart.")
        if r["registered_map_kept_apart"] == "yes":
            extra.append("The registered round's own grouping kept some of them apart.")
        if r["run1_kept_apart"] == "yes":
            extra.append("The first grouping run kept some of them apart.")
        add("population_group", r["group"], f"The grouping step put {r['n_papers']} reports into ONE study population: {r['papers']}. Sample sizes listed: {r['n_values']}. "
            + " ".join(extra) + " Answer confirm (they are one study) or split (they are separate studies).")
    records = _read(root, FILES["unresolved_name"])
    _need(records, ["record_id", "level", "paper", "pesticide_as_named", "outcome_group"], "records_combined.csv")
    for r in records[records["level"] == "unresolved"].to_dict("records"):
        add("unresolved_name", r["record_id"], f"The pesticide printed as '{r['pesticide_as_named']}' in {r['paper']} (outcome group {r['outcome_group']}) could not be placed in the "
            f"registry. What is it? Write {UNRESOLVED_HELP}.")
    for r in direction_rows(root).to_dict("records"):
        add("direction", r["record_id"], f"For {r['record_id']}: which direction does the paper report? The extraction coded {r['applied']}; the verification re-read suggested "
            f"{r['adjudicator']}. Why it is a judgement: {r['ground']}. Answer not_reported, inverse, positive, null or mixed.")
    out = pd.DataFrame(rows)
    out.insert(0, "decision_id", [f"D{i:03d}" for i in range(1, len(out) + 1)])
    return out[DECISION_COLUMNS]


def held_back(root) -> dict:
    """What the decisions are about, to keep out of the sample's pools: {"papers": the eligibility and hold papers (their exclusions are the author's call, not a sample item), "records": the record ids
    of every record of a direction-row paper or of its study (the unresolved records are not in the pool either, `13_author_check.load_pools`), "direction_papers"}."""
    status = _read(root, "data/extraction/paper_status_combined.csv")
    records = _read(root, FILES["unresolved_name"])
    excluded = set(_provisional_eligibility(root)["paper"]) | set(_read(root, FILES["hold_backward"])["paper"])
    direction = direction_rows(root)
    direction_papers = {r.split(" | ")[0] for r in direction["record_id"]}
    studies = set(status.loc[status["paper"].isin(direction_papers), "study_id"]) - {""}
    held = records[records["paper"].isin(direction_papers) | records["study_id"].isin(studies)]
    return {"papers": excluded, "records": set(held["record_id"]), "direction_papers": direction_papers}


def vocabulary(kind) -> tuple | None:
    """The closed list of a kind, None for free text."""
    return CHOICES[kind]


def read_answers(issued: pd.DataFrame, returned: pd.DataFrame) -> pd.DataFrame:
    """The author's answers: `issued` is `build_decisions`, `returned` the returned `decisions` sheet as strings. ValueError (nothing written) if the sheet is not the one issued (the decision, kind
    and record of every row must match, none missing or added) or an answer is not on its kind's list. Returns `issued` with `author_answer`, `author_note` and `status` (`answered`
    or `missing`); a missing answer stays blank."""
    _need(returned, ["decision_id", "kind", "record", "author_answer"], "the returned decisions sheet")
    if returned["decision_id"].duplicated().any():
        raise ValueError("the returned decisions sheet lists a decision twice")
    key = ["decision_id", "kind", "record"]
    mine = issued[key].apply(tuple, axis=1).tolist()
    theirs = returned[key].apply(tuple, axis=1).tolist()
    if sorted(mine) != sorted(theirs):
        gone = sorted(set(mine) - set(theirs))[:3]
        extra = sorted(set(theirs) - set(mine))[:3]
        raise ValueError(f"the returned decisions sheet is not the one issued (missing {gone}, not issued {extra})")
    got = returned.set_index("decision_id")
    out = issued.copy()
    problems = []
    for i, row in out.iterrows():
        answer = str(got.at[row["decision_id"], "author_answer"]).strip()
        allowed = CHOICES[row["kind"]]
        if answer and allowed and answer not in allowed:
            problems.append(f"{row['decision_id']} ({row['kind']}): {answer!r} is not one of {', '.join(allowed)}")
        out.at[i, "author_answer"] = answer
        out.at[i, "author_note"] = str(got.at[row["decision_id"], "author_note"]).strip() if "author_note" in got.columns else ""
    if problems:
        raise ValueError(f"{len(problems)} decisions are answered outside their list: " + "; ".join(problems[:6]))
    out["status"] = ["answered" if a else "missing" for a in out["author_answer"]]
    return out
