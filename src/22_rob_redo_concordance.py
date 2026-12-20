"""Phase 2, step 22: the rob_tier redo against the author's own rob_tier answers (DEV-30).

Run: PYTHONPATH=src python src/22_rob_redo_concordance.py

For every item of the author check whose record is in the redo's scope (data/extraction/rob_redo_tiers.csv) it lists the original tier, the redo's tier and the author's answer, and counts how
often each agrees with the author. The redo was triggered by that check, so this is a post-hoc concordance and not a validation: it is reported as the reason the redo's tiers were NOT adopted.
Inputs: outputs/author_check_key.csv, outputs/RETURNED.xlsx (the author's workbook), data/extraction/rob_redo_tiers.csv. Output: outputs/rob_redo_concordance.csv."""
import csv
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent


def concordance(root: Path = ROOT) -> list[dict]:
    with open(root / "outputs/author_check_key.csv", encoding="utf-8", newline="") as handle:
        key = list(csv.DictReader(handle))
    with open(root / "data/extraction/rob_redo_tiers.csv", encoding="utf-8", newline="") as handle:
        tiers = {r["record_id"]: r for r in csv.DictReader(handle)}
    sheet = openpyxl.load_workbook(root / "outputs/RETURNED.xlsx", read_only=True)["sample"]
    rows = list(sheet.iter_rows(values_only=True))
    head = list(rows[0])
    answers = {str(r[head.index("item")]): ("" if r[head.index("rob_tier")] is None else str(r[head.index("rob_tier")])) for r in rows[1:]}
    out = []
    for r in key:
        t = tiers.get(r["record_id"])
        if t is None:
            continue
        author = answers[str(r["item"])]
        out.append({"item": r["item"], "record_id": r["record_id"], "tier_original": t["tier_before"], "tier_redo": t["tier_after"], "author": author,
                    "original_agrees": t["tier_before"] == author, "redo_agrees": t["tier_after"] == author})
    return sorted(out, key=lambda x: int(x["item"]))


def by_paper(rows: list[dict]) -> dict:
    """The items cluster within papers (16 items, 8 papers): a paper agrees when every one of its items does."""
    papers: dict = {}
    for r in rows:
        paper = r["record_id"].split(" | ")[0]
        a = papers.setdefault(paper, {"original": True, "redo": True})
        a["original"] &= r["original_agrees"]
        a["redo"] &= r["redo_agrees"]
    return papers


def main() -> None:
    rows = concordance()
    path = ROOT / "outputs/rob_redo_concordance.csv"
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    papers = by_paper(rows)
    print(f"{len(papers)} papers; original agrees on {sum(a['original'] for a in papers.values())}, the redo on {sum(a['redo'] for a in papers.values())}")
    print(f"{len(rows)} items in the redo's scope; original agrees with the author on {sum(r['original_agrees'] for r in rows)}, the redo on {sum(r['redo_agrees'] for r in rows)}: {path.name}")


if __name__ == "__main__":
    main()
