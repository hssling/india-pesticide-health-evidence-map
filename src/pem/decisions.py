"""The `decisions` sheet of the author-check workbook (Task 31, DEV-27): every OTHER decision the author must make, each row built from a committed file.

The sample sheet audits the extraction and stays blind (DEV-11). The decisions are not an audit: they are open questions the pipeline held for the author. Seven kinds:

  eligibility_registered   a provisional eligibility row of the registered round (data/extraction/eligibility_overrides*.csv with an `author_question`; a RETRACTED paper is not asked: a
                           retraction keeps it out whatever the answer, final review M-2)                                                                keep_excluded / include
  hold_backward            a provisional hold of the arm (data/extraction/provisional_backward.csv, its `author_question`)                                 include / exclude_<frozen reason code> (HOLD)
  population_group         a multi-paper group of the union grouping (outputs/population_union_author_check.csv)                                           confirm / split
  kept_apart               a near-miss the grouping step kept as separate studies, incl. the preprint and its published version (data/extraction/author_hold_informational.csv)   keep_apart / merge
  design_groups            one study that holds two design groups (same file)                                                                              accept / veto
  comparison_flag          the arm adjudicator's flag on a paper's comparison (same file)                                                                  accept / veto
  unresolved_name          a record whose pesticide could not be placed (data/extraction/records_combined.csv, level `unresolved`; none since DEV-28)    free text: the registry parent, a class, or unspecified
  direction                a direction judgement flagged for the author check (data/verification/direction_recheck.csv, its `ground` says so)             not_reported / inverse / positive / null / mixed

A direction question about a record that is NOT in the combined set (DEV-7 collapsed it into another report's record) says which population-group answer it depends on, and the scored status is
`not_applicable` when that answer is `confirm`. WHERE EACH KIND'S ANSWER IS APPLIED (a later, recorded step; nothing is applied when the workbook is scored) is `APPLIED_TO`.

`build_decisions` returns one row per decision (`DECISION_COLUMNS`), the question in plain words, ids `D001...` in the order above. `held_back` says which records and papers the decisions are
ABOUT: they are kept out of the sample's pools, so that the author is never shown, on this sheet, an extracted value of an item that is also a blind sample item (DEV-11), and is never asked
the same thing twice. `read_answers` reads the author's returned sheet (text cells only), checks it is the sheet that was issued and that every answer is on its list, and reports a missing
answer as missing: nothing is defaulted and nothing is applied.
"""
import re
from pathlib import Path

import pandas as pd

DECISION_COLUMNS = ["decision_id", "kind", "record", "question", "choices", "from_file", "author_answer", "author_note"]
ELIGIBILITY = ("keep_excluded", "include")                           # the registered round's provisional rows already carry a frozen reason code, so keeping them excluded publishes it
# the arm's holds carry the NON-frozen word `insufficient_information`: a kept exclusion must therefore name a frozen reason code (`09_reconcile.EXCLUSION_CODES` less the two that say a text was
# not read: duplicate_text, not_obtained_text), or the paper would be published as excluded for a reason the plan does not know (final review I-4b). `include` needs `author_note`.
HOLD_REASONS = ("not_india", "diaspora", "india_not_separable", "animal_or_in_vitro", "review", "acute_poisoning", "poisoning_sequelae", "out_of_scope_outcome", "no_comparison")
HOLD = ("include", *(f"exclude_{c}" for c in HOLD_REASONS))
GROUP = ("confirm", "split")
KEPT = ("keep_apart", "merge")
ACCEPT = ("accept", "veto")
DIRECTION = ("not_reported", "inverse", "positive", "null", "mixed")
FREE = None                                                          # a kind whose answer is free text (with a dropdown that only warns)
CHOICES = {"eligibility_registered": ELIGIBILITY, "hold_backward": HOLD, "population_group": GROUP, "kept_apart": KEPT, "design_groups": ACCEPT, "comparison_flag": ACCEPT,
           "unresolved_name": FREE, "direction": DIRECTION}
KINDS = tuple(CHOICES)
INFORMATIONAL = "data/extraction/author_hold_informational.csv"
INFORMATIONAL_COLUMNS = ["item", "kind", "papers", "why"]
INFORMATIONAL_KINDS = ("kept_apart", "design_groups", "comparison_flag")
FILES = {"eligibility_registered": "data/extraction/eligibility_overrides_provisional.csv", "hold_backward": "data/extraction/provisional_backward.csv",
         "population_group": "outputs/population_union_author_check.csv", "kept_apart": INFORMATIONAL, "design_groups": INFORMATIONAL, "comparison_flag": INFORMATIONAL,
         "unresolved_name": "data/extraction/records_combined.csv", "direction": "data/verification/direction_recheck.csv"}
# where each kind of answer is applied, later and as a recorded deviation (final review M-10); nothing is applied when the workbook is scored
APPLIED_TO = {
    "eligibility_registered": "a final row in data/extraction/eligibility_overrides.csv (the final twin of eligibility_overrides_provisional.csv), with the frozen reason code already on the provisional row",
    "hold_backward": "the resolution of the paper's row in data/extraction/provisional_backward.csv: include writes an india_basis row (from author_note) and the paper is read again by the rule; "
                     "exclude_<code> writes a final row in data/extraction/eligibility_overrides_backward.csv with that frozen code",
    "population_group": "a population override table over data/extraction/population_map_union.csv (not built yet: a later recorded step)",
    "kept_apart": "the same population override table (a merge changes the number of studies; a keep_apart changes nothing)",
    "design_groups": "a note in the deviation log; a veto sends the study to the population override table (split)",
    "comparison_flag": "a veto writes a final row in data/extraction/eligibility_overrides_backward.csv (exclude, no_comparison); an accept changes nothing",
    "unresolved_name": "data/literature_aliases.csv (an alias row with a deviation entry)",
    "direction": "data/verification/corrections.csv (a correction row with a deviation entry)",
}
# the ground sentences of data/verification/direction_recheck.csv that send a row to the author check: "flagged for the author check", or a sentence ending "..., flagged"
_FLAGGED = re.compile(r"for the author check|, flagged\s*$")
HOLD_SENTENCE = ("Answer include (and write in author_note where the paper states its people live) or exclude_<code> with the ONE frozen reason code for the exclusion (exclude_not_india if the "
                 "people do not live in India; the list holds the others); a blank leaves the paper held, provisionally excluded as insufficient_information.")
INFORMATIONAL_SENTENCE = {
    "kept_apart": "They are counted as SEPARATE studies now. Answer keep_apart (they stay separate: the default until you answer) or merge (they are one study).",
    "design_groups": "Answer accept (one study, one design per layer as recorded) or veto (write the reason in author_note).",
    "comparison_flag": "Answer accept (it stays included) or veto (it is excluded for no_comparison; write the reason in author_note).",
}
APPLIES_PREFIX = "Answer this question only if you answer split to "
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
    """The rows of every data/extraction/eligibility_overrides*.csv that carries an `author_question` (the provisional twin of the table), except those of a paper the retraction check holds as
    RETRACTED (a retraction keeps it out of the evidence map whatever is answered, so the question has no effect: final review M-2): (paper, author_question, from_file)."""
    retracted = _retracted(root)
    rows = []
    for path in sorted((Path(root) / "data" / "extraction").glob("eligibility_overrides*.csv")):
        table = pd.read_csv(path, dtype=str, keep_default_na=False)
        if "author_question" not in table.columns:
            continue
        _need(table, ["paper", "decision", "reason"], path.name)
        rows += [{"paper": r["paper"], "author_question": r["author_question"], "decision": r["decision"], "reason": r["reason"],
                  "from_file": f"data/extraction/{path.name}"} for r in table.to_dict("records") if r["paper"] not in retracted]
    return pd.DataFrame(rows, columns=["paper", "author_question", "decision", "reason", "from_file"])


def _retracted(root) -> set:
    status = _read(root, "data/extraction/paper_status_combined.csv")
    return set(status.loc[status["status"] == "retracted", "paper"])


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
    return f"The paper is held now as {status} ({reason})."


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
        add("hold_backward", r["paper"], f"{r['author_question']} {HOLD_SENTENCE}")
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
    for r in _informational(root).to_dict("records"):
        add(r["kind"], r["item"], f"{r['why'][:1].upper()}{r['why'][1:]}. Reports: {r['papers']} (studies {r['studies']}). {INFORMATIONAL_SENTENCE[r['kind']]}")
    records = _read(root, FILES["unresolved_name"])
    _need(records, ["record_id", "level", "paper", "pesticide_as_named", "outcome_group"], "records_combined.csv")
    for r in records[records["level"] == "unresolved"].to_dict("records"):
        add("unresolved_name", r["record_id"], f"The pesticide printed as '{r['pesticide_as_named']}' in {r['paper']} (outcome group {r['outcome_group']}) could not be placed in the "
            f"registry. What is it? Write {UNRESOLVED_HELP}.")
    in_set = set(records["record_id"])
    pending = {}                                   # row index -> the paper whose record DEV-7 collapsed into another report's: the question depends on the group answer (final review I-4a)
    for r in direction_rows(root).to_dict("records"):
        add("direction", r["record_id"], f"For {r['record_id']}: which direction does the paper report? The extraction coded {r['applied']}; the verification re-read suggested "
            f"{r['adjudicator']}. Why it is a judgement: {r['ground']}. Answer not_reported, inverse, positive, null or mixed.")
        if r["record_id"] not in in_set:
            pending[len(rows) - 1] = r["record_id"].split(" | ")[0]
    out = pd.DataFrame(rows)
    out.insert(0, "decision_id", [f"D{i:03d}" for i in range(1, len(out) + 1)])
    for i, paper in pending.items():
        group = out[(out["kind"] == "population_group") & out["question"].str.contains(re.escape(paper) + r"(?:;|\.)", regex=True)]
        if len(group) == 1:                        # a record that is not in the set and whose paper is in no group is left as it was (nothing to say it depends on)
            g = group.iloc[0]
            out.at[i, "question"] += (f" This record is NOT in the combined evidence set: {paper} is in group {g['record']} ({g['decision_id']}), and under the one-record rule (DEV-7) its record "
                                      f"was held once, in the record of the other report of the same study. {APPLIES_PREFIX}{g['decision_id']}: if you answer confirm to {g['decision_id']}, "
                                      "this question falls away (it is reported as not_applicable).")
    return out[DECISION_COLUMNS]


def _informational(root) -> pd.DataFrame:
    """The informational rows (`INFORMATIONAL`), each checked against the combined paper status and given its study ids (`studies`). ValueError, naming the file, for a missing file or column, a
    kind or item that is not allowed, a paper that is not an included paper of the combined set, a `kept_apart` row whose papers are not in two or more studies, a `design_groups` row whose
    papers are not in ONE study with two design groups, or a `comparison_flag` row that does not name exactly one paper."""
    table = _read(root, INFORMATIONAL)
    _need(table, INFORMATIONAL_COLUMNS, Path(INFORMATIONAL).name)
    status = _read(root, "data/extraction/paper_status_combined.csv").set_index("paper")
    records = _read(root, FILES["unresolved_name"])
    problems, studies = [], []
    if table["item"].duplicated().any() or table["item"].str.strip().eq("").any():
        problems.append("an item is blank or repeated")
    for r in table.to_dict("records"):
        papers = [x.strip() for x in r["papers"].split(";") if x.strip()]
        if r["kind"] not in INFORMATIONAL_KINDS:
            problems.append(f"{r['item']}: kind {r['kind']!r} is not one of {INFORMATIONAL_KINDS}")
            studies.append("")
            continue
        absent = [p for p in papers if p not in status.index or status.at[p, "status"] != "included"]
        if absent:
            problems.append(f"{r['item']}: {absent} are not included papers of the combined set (a stale row)")
        ids = sorted({status.at[p, "study_id"] for p in papers if p in status.index})
        studies.append("; ".join(ids))
        if r["kind"] == "kept_apart" and (len(papers) < 2 or len(ids) < len(papers)):
            problems.append(f"{r['item']}: a kept_apart row names reports that are each in a study of their own ({len(papers)} reports, {len(ids)} studies)")
        if r["kind"] == "design_groups":
            designs = set(records.loc[records["study_id"].isin(ids), "design_group"]) - {""}
            if len(ids) != 1 or len(designs) < 2:
                problems.append(f"{r['item']}: the reports are in {len(ids)} studies with {len(designs)} design groups, not one study with two or more")
        if r["kind"] == "comparison_flag" and len(papers) != 1:
            problems.append(f"{r['item']}: a comparison_flag row names exactly one report")
    if problems:
        raise ValueError(f"{INFORMATIONAL} is not consistent with the combined tables: " + "; ".join(problems))
    return table.assign(studies=studies)


def informational_papers(root) -> set:
    """The papers of the design_groups and comparison_flag rows: the question names a design or a comparison, which are checked fields, so their records are kept out of the sample."""
    table = _informational(root)
    return {x.strip() for papers in table.loc[table["kind"].isin(("design_groups", "comparison_flag")), "papers"] for x in papers.split(";") if x.strip()}


def held_back(root) -> dict:
    """What the decisions are about, to keep out of the sample's pools: {"papers": the eligibility and hold papers (their exclusions are the author's call, not a sample item), "records": the record ids
    of every record of a direction-row paper, of a design_groups or comparison_flag paper, or of their studies (the unresolved records are not in the pool either, `13_author_check.load_pools`),
    "direction_papers": the papers whose extracted values those decisions name}."""
    status = _read(root, "data/extraction/paper_status_combined.csv")
    records = _read(root, FILES["unresolved_name"])
    excluded = set(_provisional_eligibility(root)["paper"]) | set(_read(root, FILES["hold_backward"])["paper"])
    direction = direction_rows(root)
    direction_papers = {r.split(" | ")[0] for r in direction["record_id"]} | informational_papers(root)       # the papers whose extracted values a decision names
    studies = set(status.loc[status["paper"].isin(direction_papers), "study_id"]) - {""}
    held = records[records["paper"].isin(direction_papers) | records["study_id"].isin(studies)]
    return {"papers": excluded, "records": set(held["record_id"]), "direction_papers": direction_papers}


def vocabulary(kind) -> tuple | None:
    """The closed list of a kind, None for free text."""
    return CHOICES[kind]


def read_answers(issued: pd.DataFrame, returned: pd.DataFrame) -> pd.DataFrame:
    """The author's answers: `issued` is `build_decisions`, `returned` the returned `decisions` sheet as strings. ValueError (nothing written) if the sheet is not the one issued (the decision, kind
    and record of every row must match, none missing or added) or an answer is not on its kind's list. Returns `issued` with `author_answer`, `author_note` and `status` (`answered`
    or `missing`, or `not_applicable` for a question whose group answer is `confirm`); a missing answer stays blank."""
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
    group_answer = dict(zip(out["decision_id"], out["author_answer"]))
    for i, row in out.iterrows():                  # a question that depends on a group answer (`APPLIES_PREFIX`) falls away when that group is confirmed
        m = re.search(re.escape(APPLIES_PREFIX) + r"(D\d{3})", row["question"])
        if m and group_answer.get(m.group(1)) == "confirm":
            out.at[i, "status"] = "not_applicable"
    return out
