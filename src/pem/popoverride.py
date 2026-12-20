"""The author's population answers, applied over the union grouping (Task 32, DEV-29). A NEW module: nothing deposited at v0.1.0 is changed.

`data/extraction/population_map_union.csv` is the grouper's returned map (label -> population) and is never edited. `data/extraction/population_overrides.csv` (COLUMNS) is what the author
decided over it, read at READ time (`20_combine.py`) and applied here, so that the grouper's record and the author's answer stay two files:

  split   `population_group` answer `split`: the group's reports become one population EACH. The rows must name every report of the group (and no other) and give each its own id.
  merge   `kept_apart` answer `merge`: the named reports become ONE population, under the id one of them already has.
  add     a paper the grouper never saw (the author's `include` of a held paper, DEV-29): it is its own population, under a new id, because the frozen grouping rule keeps apart what it has no
          evidence to join (a different sample size, place or years).

The map is keyed by label, so a rule that gives two reports with the SAME label different populations cannot be carried and is refused. `apply` never changes its inputs.
"""
from pathlib import Path

import pandas as pd

TABLE_PATH = Path("data") / "extraction" / "population_overrides.csv"
COLUMNS = ["decision_id", "action", "paper", "population_id"]
ACTIONS = ("split", "merge", "add")
MAP_COLUMNS = ["label", "population_id", "reason"]


def _n(value):
    return " ".join(str(value).split()).lower()


def table_problems(table) -> list:
    """Every problem with a loaded table, as text: the columns, an action outside ACTIONS, a blank cell, a repeated paper, a decision that mixes actions."""
    if list(table.columns) != COLUMNS:
        return [f"the columns are {list(table.columns)}, not {COLUMNS}"]
    problems = []
    for paper in sorted(table.loc[table["paper"].duplicated(), "paper"].unique()):
        problems.append(f"{paper}: more than one row")
    for r in table.to_dict("records"):
        if r["action"] not in ACTIONS:
            problems.append(f"{r['paper']}: action {r['action']!r} is not one of {ACTIONS}")
        if not all(r[c].strip() for c in COLUMNS):
            problems.append(f"{r['paper']!r}: a cell is blank")
    for decision, part in table.groupby("decision_id"):
        if part["action"].nunique() > 1:
            problems.append(f"{decision}: more than one action")
    return problems


def read_table(root) -> pd.DataFrame:
    """The committed table, strictly (ValueError naming every problem); an empty frame when there is none."""
    path = Path(root) / TABLE_PATH
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    problems = table_problems(table)
    if problems:
        raise ValueError(f"{path.name}: " + "; ".join(problems))
    return table


def apply(label_map, papers, table) -> pd.DataFrame:
    """The union map (MAP_COLUMNS) with the author's answers over it. `papers` is a frame with `paper` and `population` (the label of each included paper of the combined set); `table` is
    `read_table`'s. ValueError, naming every problem, for a stale row (a paper that is not included; a split that does not name exactly the reports sharing one population; a merge that does
    not join two populations or whose id is no member's; an add for a label the map already holds), an id that is already in use, or two reports of one label sent to different populations."""
    if table is None or table.empty:
        return label_map.copy()
    problems = table_problems(table)
    if problems:
        raise ValueError("population_overrides: " + "; ".join(problems))
    label = {p: l for p, l in zip(papers["paper"], papers["population"])}
    by_label = {_n(a): b for a, b in zip(label_map["label"], label_map["population_id"])}
    group_of = {p: by_label.get(_n(l)) for p, l in label.items()}
    ids_in_use = set(by_label.values())
    new = dict(by_label)                                  # _n(label) -> population id
    added = {}                                            # _n(label) -> the label as written
    given = {}                                            # paper -> the population id a row gives it
    problems = []
    for decision, part in table.groupby("decision_id", sort=False):
        action, rows = part["action"].iloc[0], part.to_dict("records")
        absent = [r["paper"] for r in rows if r["paper"] not in label]
        if absent:
            problems.append(f"{decision}: {absent} are not included papers of the combined set (a stale row)")
            continue
        named = [r["paper"] for r in rows]
        if action == "split":
            current = {group_of[p] for p in named}
            if len(current) != 1 or None in current:
                problems.append(f"{decision}: a split names reports that are not in one population now ({sorted(map(str, current))})")
                continue
            group = current.pop()
            members = sorted(p for p, g in group_of.items() if g == group)
            if sorted(named) != members:
                problems.append(f"{decision}: a split must name every report of {group} and no other (names {sorted(named)}, the population holds {members})")
                continue
            ids = [r["population_id"] for r in rows]
            if len(set(ids)) != len(ids) or set(ids) & ids_in_use:
                problems.append(f"{decision}: a split gives each report an id of its own that no population has (given {ids})")
                continue
            for r in rows:
                new[_n(label[r["paper"]])] = given[r["paper"]] = r["population_id"]
        elif action == "merge":
            ids = {r["population_id"] for r in rows}
            current = {group_of[p] for p in named}
            if len(named) < 2 or len(current) < 2 or None in current:
                problems.append(f"{decision}: a merge joins two or more populations (these reports are in {sorted(map(str, current))})")
                continue
            if len(ids) != 1 or not ids <= current:
                problems.append(f"{decision}: a merge gives every report ONE id, the id one of them has now ({sorted(map(str, current))}), not {sorted(ids)}")
                continue
            for r in rows:
                new[_n(label[r["paper"]])] = given[r["paper"]] = r["population_id"]
        else:                                             # add
            for r in rows:
                key = _n(label[r["paper"]])
                if key in by_label:
                    problems.append(f"{decision}: {r['paper']} is already in the map under its label (an add is for a paper the grouper never saw)")
                elif r["population_id"] in ids_in_use or r["population_id"] in new.values():
                    problems.append(f"{decision}: the id {r['population_id']} is already in use")
                else:
                    new[key] = given[r["paper"]] = r["population_id"]
                    added[key] = label[r["paper"]]
    clash = {}
    for p, l in label.items():
        clash.setdefault(_n(l), set()).add(p)
    for key, members in clash.items():
        if len({given[p] for p in members if p in given}) > 1:
            problems.append(f"reports with one label cannot go to different populations: {sorted(members)}")
    if problems:
        raise ValueError("population_overrides: " + "; ".join(problems))
    out = []
    for r in label_map.to_dict("records"):
        out.append({**r, "population_id": new[_n(r["label"])]})
    for key, text in sorted(added.items(), key=lambda kv: new[kv[0]]):
        out.append({"label": text, "population_id": new[key], "reason": "author decision (DEV-29): a paper the grouping did not see, kept as a population of its own"})
    return pd.DataFrame(out, columns=MAP_COLUMNS)
