"""Task 29 (DEV-25, and the addendum to DEV-24): a correction notice is not a study (docs/ANALYSIS_PLAN.md L211).

Unit tests on synthetic replies (`pem.correctionnotice`, `09_reconcile.paper_decisions(notices=)`, `src/19b_correction_notice_check.py`), and committed-file tests that run on a clean
checkout. No test writes under the repository root, and none makes a request."""
import importlib
import json
from pathlib import Path

import pandas as pd
import pytest

from pem import correctionnotice as cn
from test_reconcile_runner import assoc_row, frame, paper_row

rec = importlib.import_module("09_reconcile")
check = importlib.import_module("19b_correction_notice_check")

ROOT = Path(__file__).resolve().parents[1]
EXTRACTION = ROOT / "data" / "extraction"
NOTICE = "doi:10.1371/annotation/b7bc0625-6200-4433-9971-f4e571203432"
CORRECTED = "pmid:23936093"


# ---- the readers of the two services ----------------------------------------------------------------------------------

def efetch(*articles):
    """articles: (pmid, [publication types], erratum_for_pmid or None)."""
    body = ""
    for pmid, types, erratum_for in articles:
        links = f'<CommentsCorrectionsList><CommentsCorrections RefType="ErratumFor"><PMID>{erratum_for}</PMID></CommentsCorrections></CommentsCorrectionsList>' if erratum_for else ""
        body += (f"<PubmedArticle><MedlineCitation><PMID>{pmid}</PMID><Article><PublicationTypeList>"
                 + "".join(f"<PublicationType>{t}</PublicationType>" for t in types) + f"</PublicationTypeList></Article>{links}</MedlineCitation></PubmedArticle>")
    return f"<PubmedArticleSet>{body}</PubmedArticleSet>"


def crossref(doi, title="A paper", update_to=()):
    return json.dumps({"message": {"DOI": doi, "title": [title], "update-to": [{"DOI": d, "type": t} for d, t in update_to]}})


def test_pubmed_published_erratum_is_a_notice_and_names_what_it_corrects():
    xml = efetch(("1", ["Journal Article"], None), ("2", ["Published Erratum"], "9"), ("3", ["Journal Article", "Published  Erratum"], None))
    assert cn.pubmed_notices(xml) == {"2": "pmid:9", "3": ""} and cn.answered(xml) == {"1", "2", "3"}


def test_a_paper_that_has_an_erratum_is_not_itself_a_notice():
    xml = efetch(("1", ["Journal Article"], None)).replace("</MedlineCitation>", '<CommentsCorrectionsList><CommentsCorrections RefType="ErratumIn"><PMID>5</PMID></CommentsCorrections></CommentsCorrectionsList></MedlineCitation>')
    assert cn.pubmed_notices(xml) == {}


def test_crossref_update_to_a_correction_or_erratum_is_a_notice_and_a_plain_update_is_not():
    assert cn.crossref_notice("10.1/n", crossref("10.1/n", update_to=[("10.1/orig", "correction")])) == (True, "doi:10.1/orig", "crossref_update_to_correction")
    assert cn.crossref_notice("10.1/n", crossref("10.1/n", update_to=[("10.1/orig", "Erratum")]))[0] is True
    assert cn.crossref_notice("10.1/n", crossref("10.1/n", update_to=[("10.1/orig", "new_version")]))[0] is False
    assert cn.crossref_notice("10.1/n", crossref("10.1/n", title="Correction: something", update_to=[]))[::2] == (True, "crossref_title_correction")
    assert cn.crossref_notice("10.1/n", crossref("10.1/n", title="Erratum to a study"))[0] is True
    assert cn.crossref_notice("10.1/n", crossref("10.1/n", title="Correctional facilities and health"))[0] is False
    with pytest.raises(ValueError, match="not about"):
        cn.crossref_notice("10.1/n", crossref("10.1/other"))


def test_the_check_covers_every_paper_and_never_calls_an_unanswered_one_clear():
    papers = [("pmid:1", "registered"), ("pmid:2", "backward"), ("doi:10.1/n", "backward"), ("doi:10.1/held", "registered"), ("doi:10.1/gone", "registered"),
              ("title:x:2024", "registered")]
    replies = {"10.1/n": crossref("10.1/n", update_to=[("10.1/orig", "correction")]), "10.1/held": crossref("10.1/held"), "10.1/gone": None}
    table = cn.check_rows(papers, efetch(("1", ["Journal Article"], None), ("2", ["Published Erratum"], "7")), replies.get, "2026-12-20")
    assert list(table.columns) == cn.CHECK_COLUMNS and list(table["paper"]) == [p for p, _ in papers]
    by = table.set_index("paper")
    assert by.at["pmid:2", "notice"] == "yes" and by.at["pmid:2", "corrected_work"] == "pmid:7"
    assert by.at["doi:10.1/n", "notice"] == "yes" and by.at["doi:10.1/n", "corrected_work"] == "doi:10.1/orig"
    assert (by.loc[["pmid:1", "doi:10.1/held", "doi:10.1/gone"], "notice"] == "no").all()
    assert by.at["doi:10.1/gone", "basis"] == "crossref_not_held" and by.at["title:x:2024", "notice"] == "unchecked" and by.at["title:x:2024", "basis"] == "unchecked"
    with pytest.raises(ValueError, match="no article"):
        cn.check_rows([("pmid:1", "registered"), ("pmid:5", "registered")], efetch(("1", ["Journal Article"], None)), replies.get, "2026-12-20")


def test_the_runner_writes_nothing_and_says_blocked_when_a_registered_paper_is_a_notice(tmp_path):
    papers = [("pmid:2", "registered"), ("pmid:3", "backward")]
    xml = efetch(("2", ["Published Erratum"], "9"), ("3", ["Journal Article"], None)).encode()
    with pytest.raises(ValueError, match="BLOCKED.*pmid:2"):
        check.run(tmp_path, "2026-12-20", papers, get=lambda url, raw=False: xml)
    assert not (tmp_path / cn.CHECK_PATH).exists()
    table = check.run(tmp_path, "2026-12-20", [("pmid:2", "backward"), ("pmid:3", "registered")], get=lambda url, raw=False: xml)
    assert (tmp_path / cn.CHECK_PATH).exists() and list(table["notice"]) == ["yes", "no"]
    assert list((tmp_path / "data_raw" / "correction_notice").glob("pubmed_efetch_*.xml"))      # the reply is kept; a rerun makes no request


# ---- the table and the reconcile ------------------------------------------------------------------------------------

def notice_row(paper="P002", corrected="pmid:23936093", **values):
    return {"paper": paper, "decision": "exclude", "reason": "duplicate_text", "corrected_work": corrected, "evidence": "crossref_update_to_correction",
            "checked_on": "2026-12-20", **values}


def test_the_table_is_read_strictly():
    assert cn.table_problems(pd.DataFrame([notice_row()], columns=cn.TABLE_COLUMNS)) == []
    for bad, word in [({"decision": "include"}, "can only exclude"), ({"reason": "review"}, "reason"), ({"corrected_work": "the paper"}, "corrected_work"),
                      ({"corrected_work": ""}, "corrected_work"), ({"evidence": "hunch"}, "evidence"), ({"checked_on": "today"}, "ISO")]:
        assert any(word in p for p in cn.table_problems(pd.DataFrame([notice_row(**bad)], columns=cn.TABLE_COLUMNS))), bad
    assert any("more than one" in p for p in cn.table_problems(pd.DataFrame([notice_row(), notice_row()], columns=cn.TABLE_COLUMNS)))
    assert "columns" in cn.table_problems(pd.DataFrame({"paper": []}))[0]


def decisions(rows, notices):
    problems = []
    out = rec.paper_decisions(frame(rows), set(), problems, notices=notices)
    return out.set_index("paper"), problems


def test_an_included_paper_named_as_a_notice_is_excluded_as_duplicate_text_naming_the_corrected_work():
    rows = [paper_row("P001"), assoc_row("P001"), paper_row("P002"), assoc_row("P002")]
    out, problems = decisions(rows, cn.as_lookup(pd.DataFrame([notice_row("P002")], columns=cn.TABLE_COLUMNS)))
    assert problems == [] and out.at["P001", "status"] == "included"
    assert out.loc["P002", ["status", "reason", "decided_by", "matched_phrase"]].tolist() == ["excluded", "duplicate_text", cn.DECIDED_BY, "pmid:23936093"]
    none, problems = decisions(rows, None)
    assert problems == [] and set(none["status"]) == {"included"}                         # no table (the registered round): nothing changes


def test_a_notice_row_for_a_paper_that_is_not_an_included_study_is_refused_as_stale():
    rows = [paper_row("P001", eligibility="exclude", reason="review", review="yes"), assoc_row("P001"), paper_row("P002"), assoc_row("P002")]
    _, problems = decisions(rows, cn.as_lookup(pd.DataFrame([notice_row("P001"), notice_row("P404")], columns=cn.TABLE_COLUMNS)))
    assert any("P001" in p and "stale" in p for p in problems) and any("P404" in p and "stale" in p for p in problems)


# ---- the committed files ----------------------------------------------------------------------------------------------

def committed(name, folder=EXTRACTION):
    return pd.read_csv(folder / name, dtype=str, keep_default_na=False)


def test_the_committed_check_covers_every_included_paper_of_both_rounds_and_finds_one_notice():
    # DEV-29 (20 Dec 2026): the author included three held papers, so the check grew from 155 to 158 papers (no 153->155, pubmed 136->137, crossref 18->19, unchecked 1->2); no new notice
    check_table = committed("correction_notice_check.csv", ROOT / "outputs")
    assert list(check_table.columns) == cn.CHECK_COLUMNS and check_table["paper"].is_unique
    reg = committed("paper_status.csv")
    arm = committed("paper_status_backward.csv")
    notices = cn.read_table(EXTRACTION / "correction_notices_backward.csv")
    expected = (set(reg.loc[reg["status"] == "included", "paper"]) | set(arm.loc[arm["status"] == "included", "paper"]) | set(notices["paper"]))
    assert set(check_table["paper"]) == expected and len(check_table) == 158
    assert dict(zip(check_table["paper"], check_table["source"])) == {**{p: "registered" for p in reg.loc[reg["status"] == "included", "paper"]},
                                                                      **{p: "backward" for p in arm.loc[arm["status"] == "included", "paper"]},
                                                                      **{p: "backward" for p in notices["paper"]}}
    assert check_table["notice"].value_counts().to_dict() == {"no": 155, "yes": 1, "unchecked": 2}
    assert check_table["basis"].value_counts().to_dict() == {"pubmed": 137, "crossref": 19, "unchecked": 2}
    assert check_table["id_kind"].value_counts().to_dict() == {"pmid": 137, "doi": 19, "title": 2} and set(check_table["checked_on"]) == {"2026-12-20"}
    assert list(check_table.loc[check_table["notice"] == "yes", "paper"]) == [NOTICE] == list(notices["paper"])
    assert not (check_table.loc[check_table["source"] == "registered", "notice"] == "yes").any()          # the registered round holds no notice
    assert check_table.loc[check_table["notice"] == "unchecked", "paper"].str.startswith("title:").all()


def test_the_notice_is_excluded_in_the_arms_tables_and_its_corrected_work_is_a_registered_included_paper():
    notices = cn.read_table(EXTRACTION / "correction_notices_backward.csv")
    assert notices.to_dict("records") == [notice_row(NOTICE, CORRECTED, checked_on="2026-12-20")]
    stat = committed("paper_status_backward.csv").set_index("paper")
    assert stat.loc[NOTICE, ["status", "reason", "decided_by", "matched_phrase"]].tolist() == ["excluded", "duplicate_text", cn.DECIDED_BY, CORRECTED]
    reg = committed("paper_status.csv").set_index("paper")
    assert reg.at[CORRECTED, "status"] == "included"
    assert NOTICE not in set(committed("records_backward.csv")["paper"])
    excl = committed("exclusions_backward.csv").set_index("paper")
    assert excl.loc[NOTICE, ["stage", "reason", "matched_phrase"]].tolist() == ["full_text", "duplicate_text", CORRECTED]
    check_table = committed("correction_notice_check.csv", ROOT / "outputs").set_index("paper")
    assert check_table.at[NOTICE, "corrected_work"] == "doi:10.1371/journal.pone.0069755"


def test_the_arms_included_papers_do_not_include_a_notice_and_the_registered_round_is_untouched():
    arm = committed("paper_status_backward.csv")
    assert NOTICE not in set(arm.loc[arm["status"] == "included", "paper"]) and (arm["decided_by"] == cn.DECIDED_BY).sum() == 1
    reg = committed("paper_status.csv")
    assert not (reg["decided_by"] == cn.DECIDED_BY).any()
