"""pem.completeness (does a stored text carry its tables?) and the repair runner (src/06b_fulltext_repair.py)."""
import importlib

import pandas as pd
import pytest

from pem.completeness import (coverage, floats_text, image_tables, is_incomplete, numeric_tokens, repair_text, table_bodies,
                              table_numbers)
from pem.fulltext import sections

repair = importlib.import_module("06b_fulltext_repair")
run_orig = repair.run

TABLE = ("<table-wrap><label>Table 1</label><caption><p>Odds ratios, 9.99 and 8.88 in the caption</p></caption>"
         "<table><thead><tr><th>Pesticide</th><th>OR (95% CI)</th></tr></thead><tbody>"
         "<tr><td>Dieldrin</td><td>2.566 (1.683-3.912)</td></tr><tr><td>DDE</td><td>1.45 [0.98-2.10]</td></tr>"
         "<tr><td>n</td><td>12</td></tr></tbody></table><table-wrap-foot><p>Footnote 7.77</p></table-wrap-foot></table-wrap>")


def jats(tables=TABLE, body_text="Results text."):
    return (f"<article><front><article-meta><title-group><article-title>A study</article-title></title-group>"
            f"<abstract><p>Short.</p></abstract></article-meta></front><body><sec><title>Results</title><p>{body_text}</p>"
            f"{tables}</sec></body></article>").encode()


def test_tokens_are_runs_with_one_decimal_point_of_four_characters_or_more():
    text = "p=0.001; (1.683-3.912); 45.5%; 1.5; 12; 1.2.3; 3.; v2.10"
    assert numeric_tokens(text) == {"0.001", "1.683", "3.912", "45.5", "2.10"}


def test_numbers_in_the_table_bodies_only():
    assert table_numbers(jats()) == {"2.566", "1.683", "3.912", "1.45", "0.98", "2.10"}  # not the caption's or the footnote's


def test_a_text_that_holds_the_table_numbers_scores_high():
    stored = "Dieldrin OR 2.566 (1.683-3.912); DDE 1.45 [0.98-2.10]"
    assert coverage(stored, jats()) == (6, 6)
    assert not is_incomplete(stored, jats())


def test_a_text_without_the_table_bodies_scores_zero_and_is_incomplete():
    stored = "Results text. Table 1 shows odds ratios, 9.99 and 8.88 in the caption."
    assert coverage(stored, jats()) == (0, 6)
    assert is_incomplete(stored, jats())


def test_tokens_in_a_caption_do_not_count():
    xml = jats("<table-wrap><caption><p>Mean 12.34 and 56.78</p></caption><table><tr><td>3.45</td></tr></table></table-wrap>")
    assert table_numbers(xml) == {"3.45"}


def test_a_document_with_tables_but_no_numeric_tokens_is_inapplicable_not_incomplete():
    xml = jats("<table-wrap><table><tr><td>Dieldrin</td><td>12</td><td>1.5</td></tr></table></table-wrap>")
    assert coverage("anything", xml) == (0, 0)
    assert not is_incomplete("anything", xml)
    assert not is_incomplete("anything", jats(tables=""))  # no tables at all


def test_coverage_returns_the_pair_not_a_ratio():
    result = coverage("2.566 1.45", jats())
    assert isinstance(result, tuple) and result == (2, 6)


def jats_floats(body_text="Results text."):
    """A PMC file whose tables sit in <floats-group>, outside <body>: what pem.fulltext.sections never reads."""
    return jats(tables="", body_text=body_text).replace(b"</article>", f"<floats-group>{TABLE}<fig><label>Fig 1</label>"
                                                        "<caption><p>A map</p></caption></fig></floats-group></article>".encode())


def test_sections_alone_loses_floats_group_tables_and_repair_text_keeps_them():
    xml = jats_floats()
    assert coverage(sections(xml), xml) == (0, 6)  # the defect: the project's extractor reads <body> only
    text = repair_text(xml)
    assert coverage(text, xml) == (6, 6) and not is_incomplete(text, xml)
    assert text.startswith(sections(xml)) and "A map" in text  # sections first, then the floats, nothing of sections changed


def test_floats_text_is_empty_when_there_is_no_floats_group():
    assert floats_text(jats()) == "" and repair_text(jats()) == sections(jats())


def test_the_threshold_is_exclusive_at_exactly_ten_percent():
    cells = "".join(f"<tr><td>{i}.{i}5</td></tr>" for i in range(1, 11))  # ten tokens 1.15 ... 10.105
    xml = jats(f"<table-wrap><table>{cells}</table></table-wrap>")
    wanted = sorted(table_numbers(xml))
    assert len(wanted) == 10
    assert coverage(wanted[0], xml) == (1, 10) and not is_incomplete(wanted[0], xml)  # exactly 10%: not incomplete
    assert coverage("", xml) == (0, 10) and is_incomplete("", xml)
    assert not is_incomplete("", xml, threshold=0.0)  # strictly below 0% is impossible


def test_a_namespaced_table_is_read():
    xml = (b'<article xmlns:mml="http://www.w3.org/1998/Math/MathML"><body><table-wrap><table><tr><td>7.654</td></tr></table>'
           b"</table-wrap></body></article>")
    assert table_numbers(xml) == {"7.654"}


# ---- the runner ---------------------------------------------------------------------------------------------------

LOST = "Results text. Dieldrin OR was not in the text."
ALL = "Dieldrin 2.566 (1.683-3.912); DDE 1.45 [0.98-2.10]"
BODYLESS = b"<article><front/></article>"


def make_repo(tmp_path, rows):
    """rows: (key, status, source, pmcid, stored text or None)."""
    for sub in ("data/fulltext", "data/search", "data_raw/fulltext/text"):
        (tmp_path / sub).mkdir(parents=True)
    status, pool = [], []
    for key, state, source, pmcid, text in rows:
        name = key.replace(":", "_")
        path = f"data_raw/fulltext/text/{name}.txt"
        if text is not None:
            (tmp_path / path).write_text(text, encoding="utf-8")
        status.append({"key": key, "fulltext_status": state, "source": source, "path": path if text is not None else ""})
        pool.append({"key": key, "pmid": key.split(":")[1], "doi": "", "pmcid": pmcid})
    pd.DataFrame(status).to_csv(tmp_path / "data/fulltext/status.csv", index=False)
    pd.DataFrame(pool).to_csv(tmp_path / "data/search/records.csv", index=False)
    return tmp_path


class Ncbi:
    def __init__(self, replies):
        self.replies, self.urls = replies, []

    def __call__(self, url):
        self.urls.append(url)
        reply = self.replies[url.rsplit("id=", 1)[1]]
        if isinstance(reply, Exception):
            raise reply
        return reply


def go(root, replies):
    ncbi, naps = Ncbi(replies), []
    rows, failed = repair.run(ncbi, root, sleep=naps.append, clock=lambda: 0.0)
    return rows, failed, ncbi, naps


def test_an_incomplete_text_is_replaced_and_the_original_is_kept(tmp_path):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", LOST)])
    rows, failed, _, _ = go(root, {"11": jats()})
    assert failed == [] and [r["action"] for r in rows] == ["repaired"]
    assert (rows[0]["tokens_present"], rows[0]["tokens_total"]) == (0, 6)
    assert (root / "data_raw/fulltext/text_superseded/pmid_1.txt").read_text(encoding="utf-8") == LOST
    new = (root / "data_raw/fulltext/text/pmid_1.txt").read_text(encoding="utf-8")
    assert "2.566" in new and "1.683" in new and new.startswith("TITLE: A study")
    report = pd.read_csv(root / "outputs/fulltext_completeness.csv", dtype=str, keep_default_na=False)
    assert list(report.columns) == ["key", "pmcid", "source", "tokens_total", "tokens_present", "share", "share_after", "image_tables",
                                      "action"]
    assert report.at[0, "action"] == "repaired" and report.at[0, "share"] == "0.0000" and report.at[0, "share_after"] == "1.0000"


def test_a_floats_group_record_is_repaired(tmp_path):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", LOST)])
    rows, failed, _, _ = go(root, {"11": jats_floats()})
    assert failed == [] and rows[0]["action"] == "repaired"
    assert "2.566 (1.683-3.912)" in (root / "data_raw/fulltext/text/pmid_1.txt").read_text(encoding="utf-8")


def test_every_record_checked_is_in_the_report_and_only_the_incomplete_one_is_touched(tmp_path):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", ALL), ("pmid:2", "full", "pmc", "PMC22", LOST),
                                ("pmid:3", "full", "epmc_oa", "PMC33", LOST)])
    no_numbers = jats("<table-wrap><table><tr><td>Dieldrin</td></tr></table></table-wrap>")
    rows, _, _, _ = go(root, {"11": jats(), "22": jats(), "33": no_numbers})
    assert [r["action"] for r in rows] == ["ok", "repaired", "inapplicable_no_numbers"]
    assert [r["tokens_total"] for r in rows] == [6, 6, 0]
    assert (root / "data_raw/fulltext/text/pmid_1.txt").read_text(encoding="utf-8") == ALL
    assert (root / "data_raw/fulltext/text/pmid_3.txt").read_text(encoding="utf-8") == LOST
    assert sorted(p.name for p in (root / "data_raw/fulltext/text_superseded").iterdir()) == ["pmid_2.txt"]


def test_only_full_texts_from_europe_pmc_or_pmc_with_a_pmcid_are_checked(tmp_path):
    root = make_repo(tmp_path, [("pmid:1", "full", "author_pdf", "PMC11", LOST), ("pmid:2", "abstract_only", "not_obtained", "PMC22", None),
                                ("pmid:3", "full", "epmc_oa", "", LOST), ("pmid:4", "full", "openalex_oa", "PMC44", LOST),
                                ("pmid:5", "full", "pmc", "PMC55", ALL)])
    rows, _, ncbi, _ = go(root, {"55": jats()})
    assert [r["key"] for r in rows] == ["pmid:5"] and len(ncbi.urls) == 1
    assert ncbi.urls[0].startswith("https://eutils.ncbi.nlm.nih.gov/") and "id=55" in ncbi.urls[0]


def test_a_failed_fetch_is_named_changes_nothing_and_does_not_stop_the_others(tmp_path):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", LOST), ("pmid:2", "full", "epmc_oa", "PMC22", LOST),
                                ("pmid:3", "full", "epmc_oa", "PMC33", LOST)])
    rows, failed, _, _ = go(root, {"11": OSError("down"), "22": jats(), "33": BODYLESS})
    assert failed == ["pmid:1", "pmid:3"]
    assert [r["action"] for r in rows] == ["fetch_failed", "repaired", "fetch_failed"]
    assert (root / "data_raw/fulltext/text/pmid_1.txt").read_text(encoding="utf-8") == LOST
    assert (root / "data_raw/fulltext/text/pmid_3.txt").read_text(encoding="utf-8") == LOST
    report = pd.read_csv(root / "outputs/fulltext_completeness.csv", dtype=str, keep_default_na=False)
    assert list(report["action"]) == ["fetch_failed", "repaired", "fetch_failed"]


def test_main_exits_non_zero_naming_the_records_when_a_fetch_failed(tmp_path, monkeypatch):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", LOST)])
    monkeypatch.setattr(repair, "ROOT", root)
    monkeypatch.setattr(repair, "assert_pem_is_local", lambda: None)
    monkeypatch.setattr(repair, "http_get", lambda url, raw=False: (_ for _ in ()).throw(OSError("down")))
    monkeypatch.setattr(repair.time, "sleep", lambda s: None)
    monkeypatch.setattr(repair, "run", lambda get: run_orig(get, root=root))
    with pytest.raises(SystemExit) as stop:
        repair.main([])
    assert "pmid:1" in str(stop.value)



def test_an_existing_superseded_text_is_never_overwritten(tmp_path):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", LOST)])
    (root / "data_raw/fulltext/text_superseded").mkdir(parents=True)
    (root / "data_raw/fulltext/text_superseded/pmid_1.txt").write_text("the first original", encoding="utf-8")
    rows, failed, _, _ = go(root, {"11": jats()})
    assert failed == ["pmid:1"] and rows[0]["action"] == "fetch_failed"
    assert (root / "data_raw/fulltext/text_superseded/pmid_1.txt").read_text(encoding="utf-8") == "the first original"
    assert (root / "data_raw/fulltext/text/pmid_1.txt").read_text(encoding="utf-8") == LOST


def test_a_second_run_does_not_erase_the_record_of_the_repair(tmp_path):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", LOST)])
    go(root, {"11": jats()})
    rows, failed, _, _ = go(root, {"11": jats()})
    assert failed == [] and rows[0]["action"] == "repaired"  # the report keeps what the repair did, with the counts before it
    assert (rows[0]["tokens_present"], rows[0]["tokens_total"]) == ("0", "6")
    assert len(list((root / "data_raw/fulltext/text_superseded").iterdir())) == 1  # nothing superseded twice


def test_requests_are_spaced_by_at_least_a_second(tmp_path):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", ALL), ("pmid:2", "full", "epmc_oa", "PMC22", ALL)])
    ncbi, naps = Ncbi({"11": jats(), "22": jats()}), []
    repair.run(ncbi, root, sleep=naps.append, clock=lambda: 0.0)
    assert naps == [1.0]  # none before the first request, one second before the second


# ---- review round 1 (R1 to R4) ------------------------------------------------------------------------------------

def many(n, shown):
    """A document with n distinct table tokens, and a stored text that holds `shown` of them."""
    tokens = [f"{i}.5{i}" for i in range(1, n + 1)]
    cells = "".join(f"<tr><td>{t}</td></tr>" for t in tokens)
    return jats(f"<table-wrap><table>{cells}</table></table-wrap>"), " ".join(tokens[:shown])


def test_six_percent_is_incomplete_under_the_default_threshold():
    xml, stored = many(100, 6)  # pmid:27688820 was at 5.8% and pmid:29576811 at 5.3%: a 5% line would have missed both
    assert coverage(stored, xml) == (6, 100) and is_incomplete(stored, xml)
    assert not is_incomplete(stored, xml, threshold=0.05)  # what the lower line would have said


def test_images_and_bodies_are_counted_apart():
    xml = jats("<table-wrap id='A'><graphic xlink:href='a'/></table-wrap><table-wrap id='B'><graphic/></table-wrap>"
               "<table-wrap id='C'><table><tr><td>1</td></tr></table></table-wrap>").replace(b"<article>", b"<article xmlns:xlink='x'>")
    assert image_tables(xml) == 2 and table_bodies(xml) == 1


def test_image_only_tables_are_named_not_called_inapplicable(tmp_path):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", LOST), ("pmid:2", "full", "epmc_oa", "PMC22", LOST),
                                ("pmid:3", "full", "epmc_oa", "PMC33", LOST)])
    images = jats("<table-wrap><graphic/></table-wrap><table-wrap><graphic/></table-wrap>")
    rows, failed, _, _ = go(root, {"11": images, "22": jats(tables=""), "33": jats()})
    assert [r["action"] for r in rows] == ["image_tables_unreadable", "inapplicable_no_table", "repaired"]
    assert [r["image_tables"] for r in rows] == [2, 0, 0]
    assert failed == [] and (root / "data_raw/fulltext/text/pmid_1.txt").read_text(encoding="utf-8") == LOST


def test_image_tables_are_counted_on_ok_records_too(tmp_path):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", ALL)])
    rows, _, _, _ = go(root, {"11": jats(TABLE + "<table-wrap><graphic/></table-wrap>")})
    assert rows[0]["action"] == "ok" and rows[0]["image_tables"] == 1


def test_a_failed_rerun_keeps_the_repaired_row(tmp_path):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", LOST)])
    go(root, {"11": jats()})
    rows, failed, _, _ = go(root, {"11": OSError("down")})
    assert failed == ["pmid:1"]  # the failure is still named, and the run would exit 1
    assert rows[0]["action"] == "repaired" and (rows[0]["tokens_present"], rows[0]["tokens_total"]) == ("0", "6")
    assert rows[0]["share_after"] == "1.0000"
    report = pd.read_csv(root / "outputs/fulltext_completeness.csv", dtype=str, keep_default_na=False)
    assert report.at[0, "action"] == "repaired"


def test_a_changed_copy_that_makes_the_repaired_text_incomplete_again_keeps_the_repaired_row(tmp_path):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", LOST)])
    go(root, {"11": jats()})
    other = jats("<table-wrap><table><tr><td>9.876</td><td>8.765</td></tr></table></table-wrap>")
    rows, failed, _, _ = go(root, {"11": other})  # superseded already exists: refused, row survives
    assert failed == ["pmid:1"] and rows[0]["action"] == "repaired"


def test_a_table_in_both_body_and_floats_group_is_emitted_once():
    both = jats(TABLE.replace("<table-wrap>", "<table-wrap id='T1'>", 1))
    both = both.replace(b"</article>", ("<floats-group>" + TABLE.replace("<table-wrap>", "<table-wrap id='T1'>", 1) +
                                        "</floats-group></article>").encode())
    assert floats_text(both) == "" and repair_text(both).count("2.566") == 1


def test_a_figure_inside_a_floats_table_wrap_is_emitted_once():
    xml = jats(tables="").replace(b"</article>", b"<floats-group><table-wrap id='T9'><table><tr><td>4.321</td></tr></table>"
                                                  b"<fig id='F9'><caption><p>Inner caption</p></caption></fig></table-wrap>"
                                                  b"</floats-group></article>")
    assert floats_text(xml).count("Inner caption") == 1


def test_a_floats_item_without_an_id_is_kept():
    xml = jats(tables="").replace(b"</article>", b"<floats-group><table-wrap><table><tr><td>4.321</td></tr></table></table-wrap>"
                                                  b"</floats-group></article>")
    assert "4.321" in floats_text(xml)


def test_a_replacement_holding_under_ninety_percent_of_the_table_numbers_is_refused(tmp_path, monkeypatch):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", LOST)])
    xml, partial = many(100, 50)
    monkeypatch.setattr(repair, "repair_text", lambda x: "Body text. " * 30 + partial)  # 50% of the numbers: above 10%, below 90%
    rows, failed, _, _ = go(root, {"11": xml})
    assert failed == ["pmid:1"] and rows[0]["action"] == "fetch_failed"
    assert (root / "data_raw/fulltext/text/pmid_1.txt").read_text(encoding="utf-8") == LOST
    assert not (root / "data_raw/fulltext/text_superseded").exists()


def test_a_replacement_at_ninety_percent_is_accepted(tmp_path, monkeypatch):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", LOST)])
    xml, partial = many(100, 90)
    monkeypatch.setattr(repair, "repair_text", lambda x: "Body text. " * 30 + partial)
    rows, failed, _, _ = go(root, {"11": xml})
    assert failed == [] and rows[0]["action"] == "repaired" and rows[0]["share_after"] == "0.9000"


def test_a_replacement_of_two_hundred_characters_or_fewer_is_refused(tmp_path, monkeypatch):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", LOST)])
    xml, short = many(3, 3)
    monkeypatch.setattr(repair, "repair_text", lambda x: short.ljust(200, "x"))  # exactly 200, every number present
    rows, failed, _, _ = go(root, {"11": xml})
    assert failed == ["pmid:1"] and (root / "data_raw/fulltext/text/pmid_1.txt").read_text(encoding="utf-8") == LOST
    monkeypatch.setattr(repair, "repair_text", lambda x: short.ljust(201, "x"))
    rows, failed, _, _ = go(root, {"11": xml})
    assert failed == [] and rows[0]["action"] == "repaired"


def test_the_runner_repairs_a_record_at_six_percent(tmp_path):
    root = make_repo(tmp_path, [("pmid:1", "full", "epmc_oa", "PMC11", "Results text. 1.51 2.52 3.53 4.54 5.55 6.56")])
    xml, _ = many(100, 6)
    rows, failed, _, _ = go(root, {"11": xml})
    assert failed == [] and rows[0]["action"] == "repaired" and rows[0]["tokens_present"] == 6
