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


# THE ADDENDUM (20 December 2026, Task 29). DEV-24's own text is as it was written: 28 included, 63 excluded, 34 records (12 main, 22 biomarker). The correction-notice check then found one
# included arm paper that is a notice (docs/ANALYSIS_PLAN.md L211), and the committed tables now exclude it: 27 / 64 / 33 (12 / 21). The tables are held to the addendum, the original
# row to the figures it was written with, and the difference is exactly the notice paper(s) and their records (`as_first_written`).
NOTICES = table("correction_notices_backward.csv")
NOTICE_RECORDS = {"main": 0, "biomarker": 1}                    # the records of the notice paper in the first run; the addendum states them


def as_first_written(included, excluded, records=None, layer=None):
    """The figure DEV-24's original text gives: the notice papers counted as included again (their records back in)."""
    k = len(NOTICES)
    return (included + k, excluded - k) if records is None else records + NOTICE_RECORDS[layer]


def addendum():
    return next(line for line in DOC.splitlines() if line.startswith("**20 December 2026 (DEV-24 addendum, Task 29)"))


# DEV-29 (20 December 2026): the author answered the 16 held papers, so the committed arm tables moved on from the state DEV-24 and its Task 29 addendum describe (30 included, 0 holds,
# 12 papers with no basis, 2 `author` bases, 2 zero-row includes). DEV-24's and the addendum's own prose is held to the state it was written about: those tables, as committed just
# before the answers were applied, are tests/fixtures/dev24_state. The tests of the committed tables as they are now, and the answers' effect on them, follow the DEV-29 helpers below.
WRITTEN = ROOT / "tests" / "fixtures" / "dev24_state"


def wtable(name, folder=None):
    """The table as DEV-24 and its addendum describe it (the fixture), else the committed file where the answers did not touch it."""
    for base in (WRITTEN / ("outputs" if folder is not None else "extraction"), folder or EXTRACTION):
        if (base / name).exists():
            return pd.read_csv(base / name, dtype=str, keep_default_na=False)
    raise FileNotFoundError(name)


def wcounts():
    frame = wtable("reconcile_counts_backward.csv")
    return {(s, m): v for s, m, v in zip(frame["source"], frame["measure"], frame["value"])}


def wstatus():
    return wtable("paper_status_backward.csv")


def wsources():
    return wtable("india_basis_backward_sources.csv")


def wn(measure, source="backward"):
    return int(wcounts()[(source, measure)])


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


def test_the_records_belong_to_included_papers_and_two_zero_row_includes_remain():
    """One zero-row include (`zero_row_includes_backward.csv`) when DEV-24 was written; DEV-29 (20 Dec 2026) added the author's inclusion of pmid:33103993 (`author_includes_backward.csv`)."""
    stat, records = status().set_index("paper"), table("records_backward.csv")
    included = set(stat.index[stat["status"] == "included"])
    assert set(records["paper"]) <= included and set(records["layer"]) == {"main", "biomarker"}
    assert len(included - set(records["paper"])) == int(counts()[("backward", "zero_row_included_papers")]) == 2
    assert list(table("zero_row_includes_backward.csv")["paper"]) == ["doi:10.9790/3008-09545563"]
    assert list(table("author_includes_backward.csv")["paper"]) == ["pmid:33103993"]
    assert included - set(records["paper"]) == {"doi:10.9790/3008-09545563", "pmid:33103993"}


def test_every_paper_without_a_basis_is_held_and_no_hold_is_an_include():
    stat, held, basis = wstatus().set_index("paper"), wtable("provisional_backward.csv"), wtable("india_basis_backward.csv")
    assert len(held) == int(wcounts()[("backward", "provisional_holds")]) == 16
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
    row, said, stat = dev24(), wcounts(), wstatus()
    arm = stat[stat["source"] == "backward"]
    n_in, n_out = int((arm["status"] == "included").sum()), int((arm["status"] == "excluded").sum())
    first_in, first_out = as_first_written(n_in, n_out)
    first_records = as_first_written(0, 0, int(said[("backward", "records")]), "main") + NOTICE_RECORDS["biomarker"]
    first_main, first_bio = as_first_written(0, 0, int(said[("backward", "records_main_layer")]), "main"), as_first_written(0, 0, int(said[("backward", "records_biomarker_layer")]), "biomarker")
    assert (first_in, first_out, first_records, first_main, first_bio) == (28, 63, 34, 12, 22)
    assert f"{len(arm)} + {len(stat) - len(arm)} papers, {first_in} included, {first_out} excluded, 0 retracted" in row
    assert f"**{first_in} included**" in row and f"**{first_records} association records**" in row
    assert f"({first_main} main layer, {first_bio} biomarker layer)" in row
    # the addendum states the committed tables as they are now
    add = addendum()
    assert f"{n_in} included, {n_out} excluded" in add and f"{said[('backward', 'records')]} association records" in add
    assert f"({said[('backward', 'records_main_layer')]} main layer, {said[('backward', 'records_biomarker_layer')]} biomarker layer)" in add
    assert all(p in add for p in NOTICES["paper"]) and all(w in add for w in NOTICES["corrected_work"])
    assert f"{said[('backward', 'provisional_holds')]} papers held provisionally" in row
    reasons = arm[arm["status"] == "excluded"]["reason"].value_counts().to_dict()
    assert reasons.pop("duplicate_text") == len(NOTICES)         # the arm's one more exclusion since DEV-24 was written; the addendum states it
    assert ", ".join(f"{k} {reasons[k]}" for k in sorted(reasons)) in row
    for key, form in [("paper_text", "paper_text 1"), ("nlm_mesh", "nlm_mesh 2"), ("fulltext", "fulltext 1"), ("affiliation_only", "affiliation_only 11")]:
        assert form in row and said[("backward", f"india_basis_{key}")] == form.split()[1]
    assert f"**{said[('backward', 'india_basis_rows')]} rows:" in row and f"**{said[('backward', 'india_no_basis_papers')]} papers have NO basis**" in row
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
    assert "3 unresolved names" in row                           # the entry is as it was written (20 Dec, Task 28); DEV-28 (M-3) then placed the three names by DEV-13's rules
    assert int(said[("backward", "unresolved_rows")]) == len(table("unresolved_backward.csv")) == 0


def test_the_registered_round_tables_are_not_among_the_arms_outputs():
    arm = {p.name for p in EXTRACTION.glob("*_backward*.csv")}
    assert "records.csv" not in arm and "paper_status.csv" not in arm and "reconcile_counts.csv" not in arm


# ---- Task 28 fix 1 (I1, I2): every remaining figure of DEV-24 is held to a committed file ------------------------------------------------------

def sources():
    frame = table("india_basis_backward_sources.csv")
    assert list(frame.columns) == ["paper", "id_kind", "pubmed_address", "openalex_address", "basis", "checked_on"] and frame["paper"].is_unique
    assert set(frame["id_kind"]) <= {"pmid", "no_pmid"} and set(frame["pubmed_address"]) | set(frame["openalex_address"]) <= {"yes", "no"}
    return frame


def n(measure, source="backward"):
    return int(counts()[(source, measure)])


def test_the_sources_table_is_the_basis_table_plus_the_papers_with_no_basis_and_says_where_each_address_came_from():
    src, basis, held, stat = wsources(), wtable("india_basis_backward.csv"), wtable("provisional_backward.csv"), wstatus().set_index("paper")
    assert {p: b for p, b in zip(src["paper"], src["basis"]) if b != "none"} == dict(zip(basis["paper"], basis["basis"]))
    no_basis = set(src.loc[src["basis"] == "none", "paper"])
    assert no_basis == set(held.loc[held["state"] != "eligibility_blank_rule_cannot_decide", "paper"])
    assert set(held.loc[held["state"] == "eligibility_blank_rule_cannot_decide", "paper"]) <= set(basis["paper"])
    assert (src["id_kind"] == "pmid").eq(src["paper"].str.startswith("pmid:")).all()
    # an affiliation_only basis always rests on a recorded address, from at least one source; a paper with no basis has neither
    only = src[src["basis"] == "affiliation_only"]
    assert ((only["pubmed_address"] == "yes") | (only["openalex_address"] == "yes")).all()
    assert ((src["basis"] == "none") <= ((src["pubmed_address"] == "no") & (src["openalex_address"] == "no"))).all()
    assert set(src["paper"]) <= set(stat.index)


def test_the_counts_file_carries_each_figure_of_the_basis_split_under_a_name_that_says_what_it_counts():
    src = wsources()
    assert "india_no_basis_held" not in {m for _, m in wcounts()}                     # the old name counted the 14 and the 2 rule-routed papers together
    assert wn("india_needs_basis_papers") == len(src) == 29
    for kind in ("pmid", "no_pmid"):
        part = src[src["id_kind"] == kind]
        assert wn(f"india_needs_basis_{kind}_papers") == len(part) and wn(f"india_no_basis_{kind}_papers") == int((part["basis"] == "none").sum())
        for basis in ("paper_text", "nlm_mesh", "fulltext", "affiliation_only"):
            assert wn(f"india_basis_{kind}_{basis}") == int((part["basis"] == basis).sum())
        only = part[part["basis"] == "affiliation_only"]
        pm, oa = only["pubmed_address"] == "yes", only["openalex_address"] == "yes"
        assert wn(f"india_affiliation_only_{kind}_pubmed_only") == int((pm & ~oa).sum())
        assert wn(f"india_affiliation_only_{kind}_openalex_only") == int((~pm & oa).sum())
        assert wn(f"india_affiliation_only_{kind}_both") == int((pm & oa).sum())
    assert wn("india_no_basis_papers") == 14 == wn("india_no_basis_pmid_papers") + wn("india_no_basis_no_pmid_papers")
    # 16 provisional holds = 14 with no basis + 2 with a basis that the rule routes back; the two names count different things
    assert wn("provisional_holds") == 16 == wn("india_no_basis_papers") + wn("held_eligibility_blank_rule_cannot_decide")
    assert wn("held_included_without_india_basis") + wn("held_eligibility_blank_without_india_basis") == wn("india_no_basis_papers")
    assert wn("india_basis_rows") == wn("india_needs_basis_papers") - wn("india_no_basis_papers") == 15


def test_deviation_24_c_states_the_basis_split_and_the_cost_of_the_departure_in_both_directions():
    row, src, stat = dev24(), wsources(), wstatus().set_index("paper")
    assert f"The {wn('india_needs_basis_papers')} that are not excluded on a coded reason ({wn('india_needs_basis_pmid_papers')} with a PMID, {wn('india_needs_basis_no_pmid_papers')} without)" in row
    assert f"the {wn('india_needs_basis_pmid_papers')} PMIDs" in row
    assert (f"**{wn('india_no_basis_papers')} papers have NO basis** ({wn('india_no_basis_pmid_papers')} with a PMID, {wn('india_no_basis_no_pmid_papers')} without)") in row
    assert f"`india_no_basis_papers` {wn('india_no_basis_papers')}, `provisional_holds` {wn('provisional_holds')}" in row
    assert (f"with a PMID, affiliation_only {wn('india_basis_pmid_affiliation_only')} ({wn('india_affiliation_only_pmid_openalex_only')} by OpenAlex alone, "
            f"{wn('india_affiliation_only_pmid_both')} by a PubMed affiliation and OpenAlex, {wn('india_affiliation_only_pmid_pubmed_only')} by PubMed alone), "
            f"fulltext {wn('india_basis_pmid_fulltext')}, nlm_mesh {wn('india_basis_pmid_nlm_mesh')}, no basis {wn('india_no_basis_pmid_papers')}") in row
    assert (f"without a PMID, paper_text {wn('india_basis_no_pmid_paper_text')}, affiliation_only {wn('india_basis_no_pmid_affiliation_only')} (both by OpenAlex alone), "
            f"no basis {wn('india_no_basis_no_pmid_papers')}") in row
    assert wn("india_affiliation_only_no_pmid_openalex_only") == wn("india_basis_no_pmid_affiliation_only")
    # direction 1: PMID papers held here that the literal wording would have given a basis
    held_pmid = src[(src["id_kind"] == "pmid") & (src["basis"] == "none")]["paper"]
    assert wn("literal_wording_pmid_papers_held_here") == len(held_pmid) and f"**{len(held_pmid)} PMID papers are held here**" in row
    assert all("PROVISIONAL" in stat.at[p, "decided_by"] for p in held_pmid)
    # direction 2: no-PMID papers given a basis here on an OpenAlex address that the literal wording would have held (they are INCLUDED)
    gained = src[(src["id_kind"] == "no_pmid") & (src["basis"] == "affiliation_only")]["paper"]
    assert wn("literal_wording_no_pmid_papers_given_a_basis_here_on_openalex") == len(gained)
    assert all(stat.at[p, "status"] == "included" and p in row for p in gained)
    assert f"**{len(gained)} no-PMID papers are INCLUDED here**" in row
    net = wn("india_no_basis_papers") - len(held_pmid) + len(gained)
    assert wn("literal_wording_papers_held") == net == 7
    assert f"{wn('india_no_basis_papers')} - {len(held_pmid)} + {len(gained)} = **{net} holds under the literal wording instead of {wn('india_no_basis_papers')}**" in row
    assert "the 7 extra holds are PMID papers" not in row


def test_deviation_24_states_the_empty_india_split_and_the_blank_eligibilities_from_the_counts_file():
    row = dev24()
    assert f"{wn('india_empty_papers')} of the {wn('papers')} papers ({wn('india_empty_coded_include')} coded include, {wn('india_empty_coded_blank')} coded blank, {wn('india_empty_coded_exclude')} coded exclude on a reason)" in row
    assert (wn("india_empty_papers"), wn("india_empty_coded_include"), wn("india_empty_coded_blank"), wn("india_empty_coded_exclude")) == (39, 19, 10, 10)
    assert wn("coded_blank_papers") == wn("india_empty_coded_blank") == 10      # every blank eligibility is a paper whose india is empty
    held = wtable("provisional_backward.csv")
    blank_states = held["state"].isin(["eligibility_blank_without_india_basis", "eligibility_blank_rule_cannot_decide"]).sum()
    assert wn("coded_blank_held") == int(blank_states) == 7
    assert wn("coded_blank_included_by_rule") + wn("coded_blank_excluded_by_rule") + wn("coded_blank_held") == wn("coded_blank_papers")
    assert (f"The {wn('coded_blank_papers')} blank eligibilities settle as: {wn('coded_blank_included_by_rule')} included by the rule, "
            f"{wn('held_eligibility_blank_without_india_basis')} + {wn('held_eligibility_blank_rule_cannot_decide')} held, {wn('coded_blank_excluded_by_rule')} excluded by the rule") in row
    assert f"{wn('coded_include_papers')} include" not in row or wn("coded_include_papers") == 34
    assert (wn("coded_include_papers"), wn("coded_exclude_papers"), wn("coded_blank_papers")) == (34, 47, 10) and wn("adjudicated_papers") == 91


def test_deviation_24_states_the_included_layer_lines_and_every_top_up_stage_line_of_the_prisma_column():
    row, prisma, stat = dev24(), wtable("prisma_backward.csv", ROOT / "outputs"), wstatus()
    line = {(s, l): int(v) for s, l, v in zip(prisma["source"], prisma["line"], prisma["n"])}
    first = as_first_written(line[("backward", "included_papers")], 0)[0], line[("backward", "included_papers_biomarker_layer")] + NOTICE_RECORDS["biomarker"]
    assert first == (28, 22)
    assert (f"**{first[0]} included** ({line[('backward', 'included_papers_main_layer')]} papers with a main-layer record, "
            f"{first[1]} with a biomarker-layer record, {line[('backward', 'included_papers_no_records')]} with none)") in row
    assert (f"**{line[('backward', 'included_papers')]} included** ({line[('backward', 'included_papers_main_layer')]} papers with a main-layer record, "
            f"{line[('backward', 'included_papers_biomarker_layer')]} with a biomarker-layer record, {line[('backward', 'included_papers_no_records')]} with none)") in addendum()
    records = wtable("records_backward.csv")
    included = set(stat.loc[stat["status"] == "included", "paper"])
    assert line[("backward", "included_papers_main_layer")] == records[records["layer"] == "main"]["paper"].nunique()
    assert line[("backward", "included_papers_biomarker_layer")] == records[records["layer"] == "biomarker"]["paper"].nunique()
    assert line[("backward", "included_papers_no_records")] == len(included - set(records["paper"]))
    t = "backward_topup"
    assert (f"{line[(t, 'references_identified')]} references, {line[(t, 'candidates')]} candidates, {line[(t, 'screened')]} screened, {line[(t, 'excluded_at_title_abstract')]} excluded at title and abstract, "
            f"{line[(t, 'kept')]} kept, {line[(t, 'fulltext_not_obtained')]} not obtained, {line[(t, 'fulltext_abstract_only')]} abstract-only, {line[(t, 'fulltext_full')]} full, "
            f"**{line[(t, 'assessed')]} assessed**") in row
    assert line[(t, "included_papers")] == 0 and "0 included" in row
    top = stat[stat["source"] == t]
    assert list(top["paper"]) == ["pmid:18775594"] and list(top["reason"]) == ["out_of_scope_outcome"] and "pmid:18775594" in row
    assert not (records["source"] == t).any() if "source" in records.columns else True


def test_deviation_24_states_the_normalisation_counts_the_unresolved_names_the_overrides_and_the_held_papers_it_names():
    row = dev24()
    norm = wtable("log_normalisation_backward.csv", ROOT / "outputs")
    by = norm["rule"].value_counts().to_dict()
    assert by == {"N1": 3, "N3": 8, "N4": 7, "N9": 7, "N10": 1}
    assert f"({by['N9']} N9, {by['N10']} N10, plus N1 {by['N1']}, N3 {by['N3']}, N4 {by['N4']})" in row
    unresolved = wtable("unresolved_backward.csv")
    assert unresolved.empty                                      # DEV-28 (M-3) placed the three names; the entry still names them as it was written
    for paper in ("doi:10.31901/24566330.2002/02.01.05", "doi:10.5530/ijmedph.2.2011.5", "pmid:28115022"):
        assert paper in row
    assert "3 unresolved names" in row
    over = wtable("eligibility_overrides_backward.csv")
    assert len(over) == wn("eligibility_overrides_applied") == 3 and all(p in row for p in over["paper"])
    held = wtable("provisional_backward.csv").set_index("paper")
    for paper, state in (("pmid:33103993", "eligibility_blank_rule_cannot_decide"), ("pmid:40271925", "eligibility_blank_rule_cannot_decide")):
        assert held.at[paper, "state"] == state and paper in row
    assert "Coded and final reasons differ" not in row        # not derivable from a committed file (the adjudicated rows are in git-ignored data_raw/), so it is not stated


# ---- DEV-29: the committed arm tables as the author's answers left them -----------------------------------------------------------------------

def test_after_the_authors_answers_one_paper_is_held_and_each_other_hold_went_where_the_answer_put_it():
    """DEV-29 (20 Dec 2026) said no paper was held; DEV-33 (21 Dec 2026): the author's re-check left D017 (pmid:40271925) blank, so it is the one held paper."""
    held, stat, decisions = table("provisional_backward.csv"), status().set_index("paper"), pd.read_csv(ROOT / "outputs" / "author_decisions.csv", dtype=str, keep_default_na=False)
    assert list(held["paper"]) == ["pmid:40271925"] and n("provisional_holds") == 1
    assert list(stat.index[stat["decided_by"].str.contains("PROVISIONAL")]) == ["pmid:40271925"]
    assert stat.at["pmid:40271925", "status"] == "excluded" and stat.at["pmid:40271925", "reason"] == "insufficient_information"
    before = wtable("provisional_backward.csv")
    assert len(before) == 16
    answers = decisions[decisions["kind"] == "hold_backward"].set_index("record")["answer"].to_dict()
    assert set(before["paper"]) == set(answers) and len(answers) == 16
    for paper, answer in answers.items():
        if answer == "":
            assert paper == "pmid:40271925", paper                                  # the blank answer: held, tested above
        elif answer == "include":
            assert stat.at[paper, "status"] == "included", paper
        else:
            assert answer.startswith("exclude_") and stat.at[paper, "status"] == "excluded" and stat.at[paper, "reason"] == answer.removeprefix("exclude_"), paper
            assert stat.at[paper, "decided_by"] == "author decision (DEV-29)", paper
    arm = stat[stat["source"] == "backward"]
    assert (int((arm["status"] == "included").sum()), int((arm["status"] == "excluded").sum())) == (30, 61)
    assert arm[arm["status"] == "excluded"]["reason"].value_counts().to_dict().get("insufficient_information", 0) == 1


def test_the_two_included_papers_without_an_india_basis_rest_on_the_authors_word():
    basis, src = table("india_basis_backward.csv"), table("india_basis_backward_sources.csv")
    mine = basis[basis["basis"] == "author"]
    assert sorted(mine["paper"]) == ["doi:10.4172/2157-7609.1000156", "title:epidemiologicalstudiesofpesticideexposedindividualsandtheirc:2007"]
    assert set(mine["india"]) == {"yes"} and mine["evidence"].str.contains("India").all()
    assert set(src.loc[src["paper"].isin(mine["paper"]), "basis"]) == {"author"}
    assert n("india_no_basis_papers") == 12 and n("eligibility_overrides_applied") == 3 and n("author_exclusions") == 12 and n("author_includes") == 1       # 13 exclusions until DEV-33 (21 Dec 2026): D017 is held again
