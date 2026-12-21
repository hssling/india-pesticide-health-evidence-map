"""Phase 2, Task 32 (DEV-29): apply the author's scored decisions, once, as committed override rows.

Run (NOT with -I: isolated mode ignores PYTHONPATH and drops the script folder from sys.path, so `import pem` fails):
  PYTHONPATH=src python src/14_apply_decisions.py          write the override rows (re-running changes nothing)

READS   outputs/author_decisions.csv (`13_author_check.py score`; read strictly by `pem.authorapply.read_decisions`: an unanswered applicable decision is an error, never defaulted)
        the committed tables the decisions are about, and the arm's returned rows (for the paper's outcome words and eligibility) through `19_reconcile_backward.merged_rows`
WRITES  data/extraction/eligibility_overrides.csv              + the final row of the registered round's confirmed exclusion (D001); its provisional row leaves eligibility_overrides_provisional.csv
        data/extraction/eligibility_overrides_backward.csv     + one final row per `exclude_<code>` answer to a hold (13 papers), the frozen code the author gave
        data/extraction/india_basis_backward.csv(+_sources)    + an `author` basis row per `include` answer to a hold that has no basis row (basis taken from the author's note)
        data/extraction/author_includes_backward.csv           an `include` the rule cannot decide on its own (blank eligibility, routed back to an adjudicator who did not decide)
        data/extraction/provisional_backward.csv               every answered row removed: the holds are resolved (a hold the author left BLANK keeps its row: it stays held, DEV-33)
        data/extraction/population_overrides.csv               the `split` (D022, D026) and `merge` (D029) answers, and one `add` per paper the grouper never saw
        data/verification/corrections.csv                      one `direction` correction per answered direction question (D037-D041)
NOTHING IS ADDED TO THE ARM'S AND REGISTERED TABLES THEMSELVES: `09`, `19`, `20`, `11` and `12` read these rows and are rerun afterwards (the delta of each step is the report's).
"""
import importlib
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem import armhold, authorapply, eligibilityoverride, indiabasis, popoverride

rec = importlib.import_module("09_reconcile")
arm_mod = importlib.import_module("19_reconcile_backward")
pm = importlib.import_module("08_population_map")

ROOT = Path(__file__).resolve().parents[1]
EX = Path("data") / "extraction"
FILES = {"final": EX / "eligibility_overrides.csv", "provisional": EX / "eligibility_overrides_provisional.csv", "overrides_arm": EX / "eligibility_overrides_backward.csv",
         "basis": EX / "india_basis_backward.csv", "sources": EX / "india_basis_backward_sources.csv", "held": EX / "provisional_backward.csv",
         "includes": authorapply.INCLUDES_PATH, "population": popoverride.TABLE_PATH, "corrections": Path("data") / "verification" / "corrections.csv",
         "corrections_arm": Path("data") / "verification" / "corrections_backward.csv"}


def _read(root, rel, columns=None):
    path = Path(root) / rel
    if not path.exists():
        if columns is None:
            raise ValueError(f"{rel} is missing")
        return pd.DataFrame(columns=columns)
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")


def _same(a, b) -> bool:
    return list(a.columns) == list(b.columns) and a.reset_index(drop=True).equals(b.reset_index(drop=True))


class Plan:
    """The files as they will be: `frames` holds each file's new content, `changed` the keys that differ from what is committed."""

    def __init__(self, root):
        self.root = Path(root)
        self.frames, self.old = {}, {}

    def load(self, key, columns=None):
        frame = _read(self.root, FILES[key], columns)
        self.old[key] = frame.copy()
        self.frames[key] = frame.copy()
        return self.frames[key]

    def changed(self) -> list:
        return [k for k in self.frames if not _same(self.frames[k], self.old[k])]

    def write(self):
        for key in self.changed():
            path = self.root / FILES[key]
            path.parent.mkdir(parents=True, exist_ok=True)
            self.frames[key].to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


def _paper_rows(root) -> dict:
    """{paper: its paper row (a dict)} over the arm and its top-up, from the returned rows."""
    out = {}
    for source, arm in arm_mod.ROUNDS:
        rows = arm_mod.merged_rows(root, arm)
        for r in rows[rows["row_type"] == "paper"].drop_duplicates("paper").to_dict("records"):
            out.setdefault(r["paper"], r)
    return out


def apply_registered(plan, decisions):
    """D001 and its kind: the provisional row becomes a final row (same frozen code, no question)."""
    final, provisional = plan.load("final"), plan.load("provisional")
    for paper, decision in authorapply.registered_kept_excluded(decisions).items():
        if paper in set(final["paper"]):
            if paper in set(provisional["paper"]):
                raise ValueError(f"{paper}: in both eligibility_overrides.csv and its provisional twin")
            continue
        mine = provisional[provisional["paper"] == paper]
        if mine.empty:
            raise ValueError(f"{decision} {paper}: no provisional row to confirm and no final row (a stale decision)")
        row = mine.iloc[0].to_dict()
        row.pop("author_question")
        plan.frames["final"] = pd.concat([plan.frames["final"], pd.DataFrame([row], columns=eligibilityoverride.TABLE_COLUMNS)], ignore_index=True)
        plan.frames["provisional"] = plan.frames["provisional"][plan.frames["provisional"]["paper"] != paper]
    plan.frames["final"] = plan.frames["final"].sort_values("paper").reset_index(drop=True)
    with arm_mod.arm_vocabulary() as codes:
        problems = eligibilityoverride.table_problems(plan.frames["final"], codes)
        problems += eligibilityoverride.table_problems(plan.frames["provisional"], codes, eligibilityoverride.PROVISIONAL_COLUMNS)
    if problems:
        raise ValueError("; ".join(problems))


def apply_holds(plan, decisions):
    """D002-D017: the holds are resolved."""
    root = plan.root
    held, over, basis, sources = plan.load("held", armhold.TABLE_COLUMNS), plan.load("overrides_arm"), plan.load("basis"), plan.load("sources")
    includes = plan.load("includes", authorapply.INCLUDES_COLUMNS)
    papers = _paper_rows(root)
    excl, inc = authorapply.hold_exclusions(decisions), authorapply.hold_includes(decisions)
    stays = authorapply.hold_held(decisions)             # a blank answer: the paper stays held (DEV-33)
    decided = set(excl) | set(inc)
    still = sorted(set(held["paper"]) - decided - set(stays))
    if still:
        raise ValueError(f"provisional_backward.csv holds {still} that no decision answers: the author has not answered them")
    lost = sorted(set(stays) - set(held["paper"]))
    if lost:
        raise ValueError(f"{lost}: the author left the hold blank but provisional_backward.csv has no row for the paper to stay held on (a stale decision)")
    for paper in sorted(set(stays) & set(over["paper"])):
        raise ValueError(f"{paper}: held by the author's blank answer but eligibility_overrides_backward.csv holds a final row for it")
    for paper in sorted(decided | set(stays)):
        if paper not in papers:
            raise ValueError(f"{paper}: the decision names a paper that is not in the arm's returned rows (a stale decision)")
    terms = indiabasis.load_terms(root)
    new = []
    for paper, code in sorted(excl.items()):
        have = over[over["paper"] == paper]
        if have.empty:
            new.append(authorapply.exclusion_row(paper, code, papers[paper]["outcome"]))
        elif have.iloc[0]["reason"] != code:
            raise ValueError(f"{paper}: the committed override says {have.iloc[0]['reason']!r}, the author's decision {code!r}")
    if new:
        plan.frames["overrides_arm"] = pd.concat([over, pd.DataFrame(new, columns=eligibilityoverride.TABLE_COLUMNS)], ignore_index=True)
    plan.frames["overrides_arm"] = plan.frames["overrides_arm"].sort_values("paper").reset_index(drop=True)
    for paper, (decision, note) in sorted(inc.items()):
        if paper not in set(plan.frames["basis"]["paper"]):
            row = authorapply.basis_row(paper, note, terms)
            plan.frames["basis"] = pd.concat([plan.frames["basis"], pd.DataFrame([row], columns=indiabasis.TABLE_COLUMNS)], ignore_index=True)
            hit = plan.frames["sources"]["paper"] == paper
            if not hit.any():
                raise ValueError(f"{paper}: no row in india_basis_backward_sources.csv to say where its basis came from")
            plan.frames["sources"].loc[hit, "basis"] = authorapply.AUTHOR_BASIS
    plan.frames["basis"] = plan.frames["basis"].sort_values("paper").reset_index(drop=True)
    lookup = indiabasis.as_lookup(plan.frames["basis"])
    ground = []
    for paper, (decision, note) in sorted(inc.items()):
        row = papers[paper]
        result, error = rec._rule(row, lookup)
        blank = not str(row["eligibility"]).strip()
        if blank and (result is None or result["adjudicate"]):
            ground.append({"paper": paper, "decision_id": decision, "ground": result["reason"] if result else f"rule error: {error}", "checked_on": authorapply.APPLIED_ON})
        elif result is None:
            raise ValueError(f"{paper}: the rule cannot run on it even with the author's basis: {error}")
    plan.frames["includes"] = pd.DataFrame(ground, columns=authorapply.INCLUDES_COLUMNS)
    plan.frames["held"] = plan.frames["held"][~plan.frames["held"]["paper"].isin(decided)].reset_index(drop=True)
    with arm_mod.arm_vocabulary() as codes:
        problems = eligibilityoverride.table_problems(plan.frames["overrides_arm"], codes)
        problems += indiabasis.table_problems(plan.frames["basis"], indiabasis.load_terms(root))
    if problems:
        raise ValueError("; ".join(problems))


def apply_corrections(plan, decisions):
    """D037-D041: a correction row for each answered direction question whose answer differs from what the table reads now."""
    root = plan.root
    recheck = _read(root, "data/verification/direction_recheck.csv").set_index("record_id")
    registered = set(_read(root, "data/verification/rows.csv")["record_id"])
    arm = set(_read(root, "data/verification/rows_backward.csv")["record_id"])
    tables = {"corrections": plan.load("corrections"), "corrections_arm": plan.load("corrections_arm")}
    for record, (decision, answer) in authorapply.direction_answers(decisions).items():
        if record not in recheck.index:
            raise ValueError(f"{decision} {record}: not a row of direction_recheck.csv (a stale decision)")
        if record in registered and record not in arm:
            key = "corrections"
        elif record in arm and record not in registered:
            key = "corrections_arm"
        else:
            raise ValueError(f"{decision} {record}: the record is in neither verification file, or in both")
        current = recheck.at[record, "applied"]
        have = tables[key][(tables[key]["record_id"] == record) & (tables[key]["field"] == "direction")]
        if not have.empty:
            if have.iloc[0]["decision"] != answer:
                raise ValueError(f"{decision} {record}: corrected already, to {have.iloc[0]['decision']!r}, not {answer!r}")
            continue
        if current == answer:
            continue                                   # the table already reads the author's answer: nothing to correct
        row = authorapply.correction_row(record, current, recheck.at[record, "adjudicator"], answer, decision)
        plan.frames[key] = pd.concat([plan.frames[key], pd.DataFrame([row], columns=list(tables[key].columns))], ignore_index=True)


def apply_population(plan, decisions):
    """D022, D026 (split), D029 (merge) and one `add` per included paper of an `include` hold that the union map does not hold. Needs the arm's included papers, so it runs last."""
    root = plan.root
    plan.load("population", popoverride.COLUMNS)
    plan.frames["population"] = pd.DataFrame(columns=popoverride.COLUMNS)           # rebuilt from the decisions, so a rerun gives the same rows
    label_map = _read(root, EX / "population_map_union.csv")
    listed = pm.list_union(root)
    by_label = {pm._n(a): b for a, b in zip(label_map["label"], label_map["population_id"])}
    group_of = {p: by_label.get(pm._n(l)) for p, l in zip(listed["paper"], listed["label"])}
    report_type = {r["paper"]: r["report_type"] for r in listed.to_dict("records")}
    groups = _read(root, "outputs/population_union_author_check.csv").set_index("group")["papers"]
    info = _read(root, EX / "author_hold_informational.csv").set_index("item")["papers"]
    rows = []
    for r in authorapply.answered(decisions, "population_group").to_dict("records"):
        if r["answer"] != "split":
            continue
        if r["record"] not in groups.index:
            raise ValueError(f"{r['decision_id']}: the group {r['record']} is not in population_union_author_check.csv")
        members = sorted(p.strip() for p in groups[r["record"]].split(";"))
        rows += [{"decision_id": r["decision_id"], "action": "split", "paper": p, "population_id": f"{r['record']}{chr(ord('a') + i)}"} for i, p in enumerate(members)]
    for r in authorapply.answered(decisions, "kept_apart").to_dict("records"):
        if r["answer"] != "merge":
            continue
        if r["record"] not in info.index:
            raise ValueError(f"{r['decision_id']}: the item {r['record']} is not in author_hold_informational.csv")
        members = [p.strip() for p in info[r["record"]].split(";")]
        keep = next((p for p in members if report_type.get(p) != "preprint"), members[0])
        rows += [{"decision_id": r["decision_id"], "action": "merge", "paper": p, "population_id": group_of[keep]} for p in members]
    fresh = sorted(p for p, g in group_of.items() if g is None)
    inc = authorapply.hold_includes(decisions)
    unexplained = [p for p in fresh if p not in inc]
    if unexplained:
        raise ValueError(f"papers in the union that the grouping did not see and no `include` decision explains: {unexplained}")
    rows += [{"decision_id": inc[p][0], "action": "add", "paper": p, "population_id": f"A{i:03d}"} for i, p in enumerate(fresh, start=1)]
    plan.frames["population"] = pd.DataFrame(rows, columns=popoverride.COLUMNS)


def build(root=None) -> list:
    """Apply every decision and write the override rows; return the files that changed (none on a rerun). ValueError, nothing written for the step that failed, on any problem.
    Two phases, because the population rows read the arm's included papers through the reading code, which must first see the rows written by the others."""
    root = Path(ROOT if root is None else root)
    decisions = authorapply.read_decisions(root)
    plan = Plan(root)
    apply_registered(plan, decisions)
    apply_holds(plan, decisions)
    apply_corrections(plan, decisions)
    changed = plan.changed()
    plan.write()
    plan = Plan(root)
    apply_population(plan, decisions)
    changed += plan.changed()
    plan.write()
    return changed


def main(argv):
    assert_pem_is_local()
    if argv:
        sys.exit("usage: PYTHONPATH=src python src/14_apply_decisions.py")
    try:
        changed = build(ROOT)
    except (ValueError, RuntimeError) as err:
        sys.exit(f"stopped: {err}")
    print("changed: " + (", ".join(FILES[k].as_posix() for k in changed) if changed else "nothing"))


if __name__ == "__main__":
    main(sys.argv[1:])
