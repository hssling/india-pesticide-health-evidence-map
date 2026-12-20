"""Task 28: DEV-24 (the backward arm's reconcile) is held to the committed `_backward` tables.

DEV-24 states the figures of the arm's reconcile on the real data: 91 papers and 1 top-up paper, 28 included, 34 association records, 16 provisional holds,
the india-basis split, the PRISMA column and the reader agreement. As for DEV-22 (e) (`test_reconcile_committed_figures.py`), a figure in the entry is held to
a file by a test. These tests read ONLY committed files, so they run on a clean checkout; each figure is recounted from the tables, the counts file is checked
against the recount, and the entry is checked for each figure."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EXTRACTION = ROOT / "data" / "extraction"
DOC = (ROOT / "docs" / "DEVIATIONS.md").read_text(encoding="utf-8")


def table(name, folder=EXTRACTION):
    return pd.read_csv(folder / name, dtype=str, keep_default_na=False)


def dev24():
    return next(line for line in DOC.splitlines() if line.startswith("| DEV-24 |"))


def counts():
    frame = table("reconcile_counts_backward.csv")
    assert not frame.duplicated(["source", "measure"]).any()
    return {(s, m): v for s, m, v in zip(frame["source"], frame["measure"], frame["value"])}


def status():
    return table("paper_status_backward.csv")


def test_the_recount_of_the_arm_tables_is_what_the_counts_file_says():
    stat, records, said = status(), table("records_backward.csv"), counts()
    for source, frame in stat.groupby("source"):
        part = records[records["source"] == source] if "source" in records.columns else records.iloc[0:0]
        assert said[(source, "papers")] == str(len(frame))
        assert said[(source, "included_papers")] == str((frame["status"] == "included").sum())
        assert said[(source, "excluded")] == str((frame["status"] == "excluded").sum())
        assert said[(source, "retracted")] == str((frame["status"] == "retracted").sum())
        assert said[(source, "records")] == str(len(part))
        assert said[(source, "records_main_layer")] == str((part["layer"] == "main").sum())
        assert said[(source, "records_biomarker_layer")] == str((part["layer"] == "biomarker").sum())
        assert said[(source, "provisional_overrides_applied")] == str(frame["decided_by"].str.contains("PROVISIONAL").sum())
    assert said[("all", "papers")] == str(len(stat)) and said[("all", "records")] == str(len(records))
    assert set(stat["source"]) == {"backward", "backward_topup"}


def test_the_records_belong_to_included_papers_and_one_zero_row_include_remains():
    stat, records = status().set_index("paper"), table("records_backward.csv")
    included = set(stat.index[stat["status"] == "included"])
    assert set(records["paper"]) <= included and set(records["layer"]) == {"main", "biomarker"}
    assert len(included - set(records["paper"])) == int(counts()[("backward", "zero_row_included_papers")]) == 1
    assert list(table("zero_row_includes_backward.csv")["paper"]) == ["doi:10.9790/3008-09545563"]
    assert "doi:10.9790/3008-09545563" in included - set(records["paper"])


def test_every_paper_without_a_basis_is_held_and_no_hold_is_an_include():
    stat, held, basis = status().set_index("paper"), table("provisional_backward.csv"), table("india_basis_backward.csv")
    assert len(held) == int(counts()[("backward", "provisional_holds")]) == 16
    assert set(held["decision"]) == {"exclude"} and set(held["reason"]) == {"insufficient_information"} and held["author_question"].str.strip().ne("").all()
    assert all(stat.at[p, "status"] == "excluded" and "PROVISIONAL" in stat.at[p, "decided_by"] for p in held["paper"])
    states = held["state"].value_counts().to_dict()
    assert states == {"included_without_india_basis": 9, "eligibility_blank_without_india_basis": 5, "eligibility_blank_rule_cannot_decide": 2}
    # a paper held for want of a basis has none; the two the rule routes back may have one
    nobasis = held[held["state"] != "eligibility_blank_rule_cannot_decide"]["paper"]
    assert not set(nobasis) & set(basis["paper"]) and len(nobasis) == 14
    assert basis["basis"].value_counts().to_dict() == {"affiliation_only": 11, "nlm_mesh": 2, "paper_text": 1, "fulltext": 1}
    assert set(basis.loc[basis["basis"] == "affiliation_only", "india"]) == {"unresolved"}


def test_the_prisma_column_adds_up_and_matches_the_status_table():
    prisma, stat = table("prisma_backward.csv", ROOT / "outputs"), status()
    for source, frame in stat.groupby("source"):
        part = prisma[prisma["source"] == source].set_index("line")["n"].astype(int)
        assert part["assessed"] == len(frame)
        assert part["screened"] == part["excluded_at_title_abstract"] + part["kept"]
        assert part["kept"] == part["fulltext_not_obtained"] + part["assessed"]
        assert part["fulltext_abstract_only"] + part["fulltext_full"] == part["assessed"]
        reasons = {line.split(":", 1)[1]: n for line, n in part.items() if line.startswith("excluded:")}
        assert reasons == frame[frame["status"] == "excluded"]["reason"].value_counts().to_dict()
        assert part["retracted"] == int((frame["status"] == "retracted").sum())
        assert part["included_papers"] == int((frame["status"] == "included").sum())
        assert part["assessed"] == sum(reasons.values()) + part["retracted"] + part["included_papers"]


def test_deviation_24_states_the_figures_of_the_committed_tables():
    row, said, stat = dev24(), counts(), status()
    arm = stat[stat["source"] == "backward"]
    n_in, n_out = int((arm["status"] == "included").sum()), int((arm["status"] == "excluded").sum())
    assert f"{len(arm)} + {len(stat) - len(arm)} papers, {n_in} included, {n_out} excluded, 0 retracted" in row
    assert f"**{n_in} included**" in row and f"**{said[('backward', 'records')]} association records**" in row
    assert f"({said[('backward', 'records_main_layer')]} main layer, {said[('backward', 'records_biomarker_layer')]} biomarker layer)" in row
    assert f"{said[('backward', 'provisional_holds')]} papers held provisionally" in row
    reasons = arm[arm["status"] == "excluded"]["reason"].value_counts().to_dict()
    assert ", ".join(f"{k} {reasons[k]}" for k in sorted(reasons)) in row
    for key, form in [("paper_text", "paper_text 1"), ("nlm_mesh", "nlm_mesh 2"), ("fulltext", "fulltext 1"), ("affiliation_only", "affiliation_only 11")]:
        assert form in row and said[("backward", f"india_basis_{key}")] == form.split()[1]
    assert f"**{said[('backward', 'india_basis_rows')]} rows:" in row and "**14 papers have NO basis.**" in row
    assert f"**{said[('backward', 'held_included_without_india_basis')]} `included_without_india_basis`**" in row
    assert f"**{said[('backward', 'held_eligibility_blank_without_india_basis')]} `eligibility_blank_without_india_basis`**" in row
    assert f"**{said[('backward', 'held_eligibility_blank_rule_cannot_decide')]} `eligibility_blank_rule_cannot_decide`**" in row
    assert f"**{said[('backward', 'eligibility_overrides_applied')]} rows**" in row


def test_deviation_24_states_the_prisma_and_agreement_figures():
    row, said, prisma = dev24(), counts(), table("prisma_backward.csv", ROOT / "outputs")
    line = {(s, l): int(n) for s, l, n in zip(prisma["source"], prisma["line"], prisma["n"])}
    for name in ["references_identified", "candidates", "screened", "excluded_at_title_abstract", "kept"]:
        assert f"{line[('backward', name)]:,}" in row
    assert f"**{line[('backward', 'assessed')]} assessed**" in row and f"**{line[('backward_topup', 'assessed')]} assessed**" in row
    assert f"{line[('backward', 'fulltext_not_obtained')]} full texts not obtained, {line[('backward', 'fulltext_abstract_only')]} abstract-only, {line[('backward', 'fulltext_full')]} full" in row
    assert f"{line[('backward_topup', 'references_identified')]} references, {line[('backward_topup', 'candidates')]} candidates, {line[('backward_topup', 'screened')]} screened" in row
    a = {m: said[("backward", m)] for m in ["agreement_eligibility_agree", "agreement_eligibility_percent", "agreement_eligibility_kappa", "agreement_both_decided_n",
                                              "agreement_both_decided_percent", "agreement_both_decided_kappa", "agreement_fulltext_agree", "agreement_fulltext_n"]}
    assert f"**{a['agreement_eligibility_agree']} agree, {a['agreement_eligibility_percent']}%, kappa {a['agreement_eligibility_kappa']}**" in row
    assert f"**{a['agreement_both_decided_n']} papers, {a['agreement_both_decided_percent']}%, kappa {a['agreement_both_decided_kappa']}**" in row
    assert f"**{a['agreement_fulltext_agree']} of {a['agreement_fulltext_n']}**" in row
    assert f"{said[('backward', 'unresolved_rows')]} unresolved names" in row
    assert int(said[("backward", "unresolved_rows")]) == len(table("unresolved_backward.csv"))


def test_the_registered_round_tables_are_not_among_the_arms_outputs():
    arm = {p.name for p in EXTRACTION.glob("*_backward*.csv")}
    assert "records.csv" not in arm and "paper_status.csv" not in arm and "reconcile_counts.csv" not in arm
