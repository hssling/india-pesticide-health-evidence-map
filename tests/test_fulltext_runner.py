"""The full-text runner (src/06_fulltext.py) and the retraction runner (src/05_retractions.py), against fakes and a scratch repo."""
import importlib
import json

import pandas as pd
import pytest

fulltext = importlib.import_module("06_fulltext")
retractions = importlib.import_module("05_retractions")
status_of, run = fulltext.status_of, fulltext.run

BODY = "Mortality was 42 percent in the exposed group. " * 12
JATS = ("<article><front><article-meta><title-group><article-title>A study</article-title></title-group>"
        f"<abstract><p>Short.</p></abstract></article-meta></front><body><sec><title>Results</title><p>{BODY}</p></sec></body></article>")
POOL = [("pmid:1", "1", "10.1/a", "PMC11", "Abstract one."), ("pmid:007", "007", "", "", "Abstract two."),
        ("doi:10.2/b", "", "10.2/b", "", ""), ("pmid:4", "4", "10.1/d", "PMC44", "Abstract four.")]


def make_repo(tmp_path, kept=("pmid:1", "pmid:007", "doi:10.2/b", "pmid:4")):
    for sub in ("data/screening", "data/search", "data_raw/search"):
        (tmp_path / sub).mkdir(parents=True)
    pd.DataFrame({"key": list(kept), "batch_id": [f"R{i:04d}" for i in range(len(kept))], "route": "full_text"}).to_csv(
        tmp_path / "data/screening/ta_kept.csv", index=False)
    pd.DataFrame([{"key": k, "pmid": p, "doi": d, "pmcid": c, "title": "T", "year": "2020", "journal": "J", "language": "eng",
                   "pub_types": "", "sources": "pubmed"} for k, p, d, c, _ in POOL]).to_csv(tmp_path / "data/search/records.csv", index=False)
    with open(tmp_path / "data_raw/search/records.jsonl", "w", encoding="utf-8") as handle:
        for k, p, d, c, a in POOL:
            handle.write(json.dumps({"key": k, "pmid": p, "doi": d, "pmcid": c, "abstract": a}) + "\n")
    return tmp_path


def read_status(root):
    return pd.read_csv(root / "data/fulltext/status.csv", dtype=str, keep_default_na=False)


# ---- status_of ----------------------------------------------------------------------------------------------------

def test_a_record_with_no_open_copy_is_abstract_only():
    assert status_of({"text": None, "abstract": "We tested DDT."}) == "abstract_only"
    assert status_of({"text": "", "abstract": "We tested DDT."}) == "abstract_only"


def test_the_three_statuses():
    assert status_of({"text": "x" * 500, "abstract": ""}) == "full"
    assert status_of({"text": "x", "abstract": "a"}) == "full"
    assert status_of({"text": None, "abstract": "  "}) == "not_obtained_text"
    assert status_of({}) == "not_obtained_text"


# ---- the runner ----------------------------------------------------------------------------------------------------

def epmc_only(url):
    if "europepmc" in url and "PMC11" in url:
        return JATS
    raise TimeoutError("no copy")


def test_the_runner_writes_texts_outside_git_and_a_status_table(tmp_path):
    root = make_repo(tmp_path)
    counts = run(epmc_only, lambda u: b"", root)
    assert counts == {"already_on_disk": 0, "fetched": 1, "abstract_only": 2, "not_obtained_text": 1}
    table = read_status(root)
    assert list(table.columns) == ["key", "fulltext_status", "source", "path"]
    assert list(table["key"]) == ["pmid:1", "pmid:007", "doi:10.2/b", "pmid:4"]  # ids stay text: "007" is not 7
    assert list(table["fulltext_status"]) == ["full", "abstract_only", "not_obtained_text", "abstract_only"]
    assert list(table["source"]) == ["epmc_oa", "not_obtained", "not_obtained", "not_obtained"]
    path = root / table.iloc[0]["path"]
    assert table.iloc[0]["path"].startswith("data_raw/fulltext/") and "Mortality was 42" in path.read_text(encoding="utf-8")
    assert list(table["path"][1:]) == ["", "", ""]


def test_a_rerun_skips_texts_on_disk_retries_the_rest_and_reports_both(tmp_path):
    root = make_repo(tmp_path)
    run(epmc_only, lambda u: b"", root)
    calls = []

    def now_pmc44_works(url):
        calls.append(url)
        if "europepmc" in url and "PMC44" in url:
            return JATS
        raise TimeoutError("no copy")

    counts = run(now_pmc44_works, lambda u: b"", root)
    assert counts == {"already_on_disk": 1, "fetched": 1, "abstract_only": 1, "not_obtained_text": 1}
    assert not any("PMC11" in u for u in calls)  # the text already on disk was not asked for again
    table = read_status(root)
    assert list(table["fulltext_status"]) == ["full", "abstract_only", "not_obtained_text", "full"]
    assert list(table["source"])[0] == "epmc_oa"  # kept from the first run


def test_one_records_exception_does_not_stop_the_run_or_lose_the_rest(tmp_path):
    root = make_repo(tmp_path)

    def get(url):
        if "PMC11" in url:
            raise RuntimeError("unexpected")
        if "PMC44" in url:
            return JATS
        raise TimeoutError("no copy")

    counts = run(get, lambda u: b"", root)
    assert counts["fetched"] == 1 and counts["abstract_only"] == 2
    assert list(read_status(root)["fulltext_status"]) == ["abstract_only", "abstract_only", "not_obtained_text", "full"]


def test_a_stop_part_way_keeps_the_status_of_records_already_done(tmp_path):
    root = make_repo(tmp_path)

    def get(url):
        if "PMC44" in url:
            raise KeyboardInterrupt
        return JATS if "PMC11" in url else (_ for _ in ()).throw(TimeoutError("none"))

    with pytest.raises(KeyboardInterrupt):
        run(get, lambda u: b"", root)
    table = read_status(root)
    assert list(table["key"]) == ["pmid:1", "pmid:007", "doi:10.2/b"] and table.iloc[0]["fulltext_status"] == "full"


def test_a_kept_record_missing_from_the_pool_stops_the_run(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:1", "pmid:999"))
    with pytest.raises(RuntimeError, match="pmid:999"):
        run(epmc_only, lambda u: b"", root)


def test_the_author_pdf_folder_is_read_before_the_network(tmp_path):
    import fitz
    root = make_repo(tmp_path, kept=("pmid:007",))
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Author supplied results text. " * 5)
    folder = root / "data_raw" / "fulltext" / "author"
    folder.mkdir(parents=True)
    (folder / "pmid_007.pdf").write_bytes(doc.tobytes())
    counts = run(lambda u: pytest.fail("network used"), lambda u: b"", root)
    assert counts["fetched"] == 1 and read_status(root).iloc[0]["source"] == "author_pdf"


# ---- the retraction runner ------------------------------------------------------------------------------------------

CLEAN = "<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>1</PMID><Article><PublicationTypeList>" \
        "<PublicationType>Journal Article</PublicationType></PublicationTypeList></Article></MedlineCitation></PubmedArticle></PubmedArticleSet>"
CROSSREF_CLEAN = json.dumps({"message": {"type": "journal-article"}})


def retr_get(url):
    return CROSSREF_CLEAN if "crossref" in url else CLEAN


def test_the_retraction_runner_appends_a_dated_block_and_never_overwrites(tmp_path):
    root = make_repo(tmp_path)
    first = retractions.run(retr_get, "2026-12-18", root)
    assert list(first["verdict"]) == ["not_retracted", "not_retracted", "not_retracted", "not_retracted"]
    body_one = (root / "outputs/retractions.csv").read_bytes()
    retractions.run(lambda u: (_ for _ in ()).throw(TimeoutError("down")), "2026-12-31", root)
    table = pd.read_csv(root / "outputs/retractions.csv", dtype=str, keep_default_na=False)
    assert (root / "outputs/retractions.csv").read_bytes().startswith(body_one)  # the first block is untouched
    assert list(table["checked_on"]) == ["2026-12-18"] * 4 + ["2026-12-31"] * 4
    assert list(table["verdict"][4:]) == ["unreachable"] * 4 and list(table["pmid"][:4]) == ["1", "007", "", "4"]
    assert list(table.columns) == ["key", "pmid", "doi", "verdict", "checked_on", "source", "retry_round"]


def test_running_the_same_date_twice_writes_one_block_and_makes_no_calls(tmp_path):
    root = make_repo(tmp_path)
    retractions.run(retr_get, "2026-12-18", root)
    before = (root / "outputs/retractions.csv").read_bytes()
    assert retractions.run(lambda u: pytest.fail("called again"), "2026-12-18", root) is None
    assert (root / "outputs/retractions.csv").read_bytes() == before


def test_an_earlier_date_than_the_last_block_and_a_bad_date_are_refused(tmp_path):
    root = make_repo(tmp_path)
    retractions.run(retr_get, "2026-12-18", root)
    with pytest.raises(RuntimeError, match="date order"):
        retractions.run(retr_get, "2026-12-01", root)
    for bad in ("20261219", "2026-13-01", None):
        with pytest.raises(ValueError):
            retractions.run(retr_get, bad, root)


def test_the_retraction_runner_checks_every_kept_record_and_only_those(tmp_path):
    root = make_repo(tmp_path, kept=("pmid:4", "doi:10.2/b"))
    table = retractions.run(retr_get, "2026-12-18", root)
    assert list(table["key"]) == ["pmid:4", "doi:10.2/b"]


def test_an_interrupted_rerun_keeps_the_rows_of_the_earlier_run(tmp_path):
    root = make_repo(tmp_path)
    run(epmc_only, lambda u: b"", root)

    def get(url):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run(get, lambda u: b"", root)
    assert list(read_status(root)["key"]) == ["pmid:1", "pmid:007", "doi:10.2/b", "pmid:4"]


def test_abstract_only_and_not_obtained_text_are_told_apart_by_fulltext_status_alone(tmp_path):
    root = make_repo(tmp_path)
    run(epmc_only, lambda u: b"", root)
    table = read_status(root).set_index("key")
    assert list(table["source"][["pmid:007", "doi:10.2/b"]]) == ["not_obtained", "not_obtained"]  # source cannot tell them apart
    assert table.at["pmid:007", "fulltext_status"] == "abstract_only"  # the abstract is held
    assert table.at["doi:10.2/b", "fulltext_status"] == "not_obtained_text"  # nothing is held


# ---- --retry-unreachable --------------------------------------------------------------------------------------------

def down(url):
    raise TimeoutError("down")


def test_retry_rechecks_only_unreachable_records_in_place_and_counts_the_round(tmp_path):
    root = make_repo(tmp_path)
    retractions.run(down, "2026-12-18", root)  # every record unreachable
    asked = []

    def now_up(url):
        asked.append(url)
        return retr_get(url)

    out = retractions.run(now_up, "2026-12-18", root, retry_unreachable=True)
    table = pd.read_csv(root / "outputs/retractions.csv", dtype=str, keep_default_na=False)
    assert len(table) == 4 and list(table["checked_on"]) == ["2026-12-18"] * 4  # updated in place, not appended
    # pmid:1 and pmid:4 have a pmid; pmid:007 too; doi:10.2/b has a doi only; all four have an identifier
    assert list(table["verdict"]) == ["not_retracted"] * 4 and list(table["retry_round"]) == ["1"] * 4
    assert len(out) == 4 and asked


def test_retry_never_touches_a_resolved_record_and_makes_no_call_for_it(tmp_path):
    root = make_repo(tmp_path)

    def partly_down(url):
        if "id=4" in url or "id=1" in url and "crossref" not in url:
            raise TimeoutError("down")
        return retr_get(url)

    retractions.run(partly_down, "2026-12-18", root)
    first = pd.read_csv(root / "outputs/retractions.csv", dtype=str, keep_default_na=False)
    unresolved = set(first.loc[first["verdict"] == "unreachable", "key"])
    assert unresolved and unresolved != set(first["key"])
    asked = []
    retractions.run(lambda u: asked.append(u) or retr_get(u), "2026-12-18", root, retry_unreachable=True)
    after = pd.read_csv(root / "outputs/retractions.csv", dtype=str, keep_default_na=False)
    for key in set(first["key"]) - unresolved:
        assert after.set_index("key").loc[key].to_dict() == first.set_index("key").loc[key].to_dict()  # untouched, round 0
    assert unresolved == {"pmid:1", "pmid:4"} and not any("id=007" in u or "10.2/b" in u for u in asked)
    assert set(after.loc[after["retry_round"] == "1", "key"]) == unresolved


def test_retry_with_nothing_unreachable_makes_no_calls_and_writes_nothing(tmp_path):
    root = make_repo(tmp_path)
    retractions.run(retr_get, "2026-12-18", root)
    before = (root / "outputs/retractions.csv").read_bytes()
    assert retractions.run(lambda u: pytest.fail("called"), "2026-12-18", root, retry_unreachable=True) is None
    assert (root / "outputs/retractions.csv").read_bytes() == before


def test_a_second_retry_round_is_counted_and_earlier_blocks_are_untouched(tmp_path):
    root = make_repo(tmp_path)
    retractions.run(retr_get, "2026-12-10", root)
    retractions.run(down, "2026-12-18", root)
    retractions.run(down, "2026-12-18", root, retry_unreachable=True)  # round 1: still down
    table = pd.read_csv(root / "outputs/retractions.csv", dtype=str, keep_default_na=False)
    assert list(table["retry_round"][4:]) == ["1"] * 4 and list(table["verdict"][4:]) == ["unreachable"] * 4
    retractions.run(retr_get, "2026-12-18", root, retry_unreachable=True)  # round 2: up
    table = pd.read_csv(root / "outputs/retractions.csv", dtype=str, keep_default_na=False)
    assert list(table["retry_round"][4:]) == ["2"] * 4 and list(table["verdict"][4:]) == ["not_retracted"] * 4
    assert list(table["retry_round"][:4]) == ["0"] * 4 and list(table["checked_on"][:4]) == ["2026-12-10"] * 4


def test_retry_without_a_block_for_that_date_is_refused(tmp_path):
    root = make_repo(tmp_path)
    retractions.run(down, "2026-12-18", root)
    with pytest.raises(RuntimeError, match="no block"):
        retractions.run(retr_get, "2026-12-19", root, retry_unreachable=True)
