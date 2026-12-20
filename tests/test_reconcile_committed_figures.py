"""Task 25, fix round 1 (important 1): DEV-22 (e) and `reconcile_counts.csv` are held to the committed tables.

DEV-22 (e) states the figures of the reconcile step on the real data: 127 included papers, 119 studies, 275 association records (178 main layer, 97
biomarker layer), S104. This repository's convention is that a DEV figure is held to its file by a test (`test_india_basis.py`, the figures of DEV-17). These
tests read ONLY committed files (`data/extraction/{records,paper_status,reconcile_counts}.csv`, `docs/DEVIATIONS.md`), so they run on a clean checkout. They
recount every figure from the tables, check `reconcile_counts.csv` against the recount, and check that DEV-22 (e) states each of them: if a later step changes a
status or re-runs 09, the entry and the tables cannot drift apart while the suite is green."""
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EXTRACTION = ROOT / "data" / "extraction"
DOC = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")


def table(name):
    return pd.read_csv(EXTRACTION / name, dtype=str, keep_default_na=False)


def counts():
    frame = table("reconcile_counts.csv")
    assert frame["measure"].is_unique
    return dict(zip(frame["measure"], frame["value"]))


def dev22_e():
    row = next(line for line in DOC.splitlines() if line.startswith("| DEV-22 |"))
    return row[row.index("(e) *The grouping and the counts.*"):row.index("(f) *Not changed.*")]


def recount():
    records, status = table("records.csv"), table("paper_status.csv")
    included = status[status["status"] == "included"]
    return {"included": len(included), "excluded": int((status["status"] == "excluded").sum()), "retracted": int((status["status"] == "retracted").sum()),
            "studies": included["study_id"].nunique(), "studies_with_records": records["study_id"].nunique(), "records": len(records),
            "main": int((records["layer"] == "main").sum()), "biomarker": int((records["layer"] == "biomarker").sum()),
            "conflicting": sorted(records.groupby("study_id")["design_group"].nunique().loc[lambda s: s > 1].index)}


def test_the_recount_of_the_committed_tables_is_what_reconcile_counts_says():
    got, said = recount(), counts()
    assert (said["included_papers"], said["excluded"], said["retracted"]) == (str(got["included"]), str(got["excluded"]), str(got["retracted"]))
    assert said["studies"] == str(got["studies"]) and said["records"] == str(got["records"])
    assert said["records_main_layer"] == str(got["main"]) and said["records_biomarker_layer"] == str(got["biomarker"])
    assert int(said["records_main_layer"]) + int(said["records_biomarker_layer"]) == int(said["records"])
    assert said["studies_with_conflicting_design_group"] == str(len(got["conflicting"])) and said["coded_include_papers"] == said["included_papers"]
    assert said["papers"] == str(len(table("paper_status.csv")))


def test_the_layers_of_the_records_are_main_or_biomarker_and_nothing_else():
    assert set(table("records.csv")["layer"]) == {"main", "biomarker"}


def test_deviation_22_e_states_the_figures_of_the_committed_tables():
    got, text = recount(), dev22_e()
    # each figure is stated in the form the entry uses, and the form carries the recounted number ((d) states the decision-stage figures, (e) the rest)
    row = next(line for line in DOC.splitlines() if line.startswith("| DEV-22 |"))
    assert f"**{got['included']} included**" in row and f"{got['excluded']} excluded, {got['retracted']} retracted" in row
    assert f"put the {got['included']} papers" in text
    assert f"**{got['studies']} studies**" in text and f"({got['studies_with_records']} with association records and the " in text
    assert f"**{got['records']} association records**" in text
    assert f"({got['main']} in the main layer, {got['biomarker']} in the biomarker layer;" in text
    assert len(got["conflicting"]) == 1 and got["conflicting"][0] in text and "1 study whose reports carry different design groups" in text
    assert int(counts()["records_sharing_a_key"]) == int(re.search(r"(\d+) records that share a key group", text).group(1))
    assert str(int(counts()["studies"]) - got["studies_with_records"]) + " zero-row includes" in text


def test_deviation_22_e_gives_the_actual_reason_the_adjudication_log_is_not_committed():
    text = dev22_e()
    assert "adjudication_log.csv" in text and "project rule against committing source text" in text and "shares a 15-word run" in text
    assert "own guard forbids" not in text


def test_deviation_22_e_names_the_two_reports_of_the_study_whose_designs_differ():
    records = table("records.csv")
    (study,) = recount()["conflicting"]
    rows = records[records["study_id"] == study]
    text = dev22_e()
    for design in sorted(set(rows["design_group"])):
        assert design.replace("_", "-") in text
    papers = {p.removeprefix("pmid:") for p in set(rows["primary_paper"])}
    assert papers and all(f"pmid:{p}" in text for p in papers)


def test_the_provisional_exclusion_is_visible_in_the_committed_paper_status():
    status = table("paper_status.csv").set_index("paper")
    # DEV-29 (20 Dec 2026): the author kept pmid:20565773 excluded (D001), so it is no longer provisional: a final override row (DEV-19's table)
    assert status.at["pmid:20565773", "decided_by"] == "eligibility override (DEV-19)" and status.at["pmid:20565773", "status"] == "excluded"
    assert counts()["provisional_overrides_applied"] == str(int(status["decided_by"].str.contains("PROVISIONAL").sum()))
