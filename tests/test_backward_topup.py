"""Phase 2, Task 19, part B: the agreed-route top-up (the 7 included papers whose reference lists the backward arm never read).

WHICH OF THESE RUN ON A CLEAN CHECKOUT. The three that build a world in tmp_path run there, and so does
`test_the_committed_topup_records_are_disjoint_from_the_pool_and_the_arm` (tracked files only). `test_the_seven_agreed_route_papers...` reads
data_raw/ and SKIPS on a clean checkout. Nothing here screens a record: the top-up records are only written, not decided."""
import importlib
from pathlib import Path

import pandas as pd
import pytest

from test_backward_provenance import NEEDS_DATA_RAW, POOL, _getter, _pool_row, _work, _world

prov = importlib.import_module("14g_backward_provenance")
ROOT = Path(__file__).resolve().parents[1]


def test_the_topup_asks_only_for_the_agreed_route_papers(tmp_path):
    root = _world(tmp_path)
    get = _getter({})
    prov.topup(root, get, pubmed=lambda ids: {}, write=False)
    assert [u for u in get.calls if "/pmid:" in u and "?select" in u and "/pmid:3?" not in u] == []


# --- B: the top-up, its disjointness guard, and the guard's own test ---------------------------------------------------------------------------
def _topup_world(tmp_path):
    root = _world(tmp_path)
    answers = {"/pmid:3?": _work("W3", "The agreed paper", refs=("W100", "W201", "W202", "W203", "W204", "W205", "W206", "W207")),
               "/W201?": _work("W201", "Pesticide exposure and cancer in Punjab", ("IN",), "Cancer risk among pesticide sprayers", pmid="201"),
               "/W202?": _work("W202", "A foreign study", ("US",), "Pesticides and cancer"),
               "/W203?": _work("W203", "In the pool", ("IN",), "pesticide cancer", pmid="50", doi="10.5/inpool"),
               "/W204?": _work("W204", "In the arm", ("IN",), "pesticide cancer", pmid="999", doi="10.6/INARM"),
               "/W205?": _work("W205", "No abstract here", ("",)),
               "/W206?": _work("W206", "Bridges", ("IN",), "Concrete and steel in bridge design"),
               "/W207?": None}
    return root, _getter(answers)


def test_the_topup_counts_every_stage_and_screens_nothing(tmp_path):
    root, get = _topup_world(tmp_path)
    candidates, records, log = prov.topup(root, get, pubmed=lambda ids: {}, write=True)
    stages = dict(zip(log["stage"], log["count"]))
    assert stages["unique_references"] == 8 and stages["already_held_by_arm"] == 1 and stages["new_references"] == 7
    assert (stages["country_india"], stages["country_no_affiliation"], stages["country_foreign"]) == (4, 1, 1)
    assert stages["after_country_filter"] == 6 and stages["already_in_pool_or_arm"] == 2 and stages["to_topical_filter"] == 4
    assert dict(zip(candidates["ref_id"], candidates["topical"])) == {
        "https://openalex.org/W201": "keep_topical", "https://openalex.org/W205": "keep_no_abstract",
        "https://openalex.org/W206": "drop_not_topical", "https://openalex.org/W207": "keep_no_abstract"}
    assert sorted(records["key"]) == ["pmid:201", "title::", "title:noabstracthere:2001"]
    assert (root / "data" / "search" / "records_backward_topup.csv").exists() and (root / "data_raw" / "backward" / "candidates_topup.csv").exists()
    assert not (root / "data" / "search" / "records.csv").read_text().count("W201"), "the registered pool is untouched"
    assert list(log.columns) == prov.LOG_COLUMNS


def test_a_topup_record_that_shares_a_key_with_the_pool_or_the_arm_stops_the_run_and_writes_nothing(tmp_path):
    # `Nobody knows me` (1990) has no PMID or DOI, so the PMID/DOI test in `to_candidates` cannot see that the pool already holds it; only the key
    # check can. The guard is therefore load-bearing here, not decoration.
    root = _world(tmp_path)
    get = _getter({"/pmid:3?": _work("W3", "x", refs=("W300",)),
                   "/W300?": _work("W300", "Nobody knows me", ("IN",), "pesticide and cancer", year=1990)})
    with pytest.raises(RuntimeError, match="registered pool"):
        prov.topup(root, get, pubmed=lambda ids: {}, write=True)
    assert not (root / "data" / "search" / "records_backward_topup.csv").exists()
    assert not (root / "data_raw" / "backward" / "candidates_topup.csv").exists()
    # the same collision against the 178-record arm is refused too, and says which table it met
    pool, armt = pd.read_csv(root / "data" / "search" / "records.csv", dtype=str, keep_default_na=False), pd.read_csv(
        root / "data" / "search" / "records_backward.csv", dtype=str, keep_default_na=False)
    clash = pd.DataFrame([_pool_row("doi:10.6/other", "", "10.6/inarm")], columns=POOL)
    with pytest.raises(RuntimeError, match="existing backward arm"):
        prov.assert_topup_disjoint(clash, pool, armt)
    prov.assert_topup_disjoint(pd.DataFrame([_pool_row("pmid:777", "777")], columns=POOL), pool, armt)


def test_the_committed_topup_records_are_disjoint_from_the_pool_and_the_arm():
    # reads only tracked files: runs on a clean checkout. It recomputes the overlap itself rather than calling the guard it is checking.
    read = lambda name: pd.read_csv(ROOT / "data" / "search" / name, dtype=str, keep_default_na=False)
    topup, pool, existing = read("records_backward_topup.csv"), read("records.csv"), read("records_backward.csv")
    assert list(topup.columns) == POOL and set(topup["sources"]) == {"backward"} and len(topup) > 0
    assert not topup["key"].duplicated().any()
    for name, other in (("registered pool", pool), ("existing arm", existing)):
        for field, norm in (("key", str), ("pmid", str), ("doi", prov._bare_doi)):
            shared = ({norm(v) for v in topup[field]} & {norm(v) for v in other[field]}) - {""}
            assert not shared, f"{len(shared)} top-up {field}(s) are already in the {name}: {sorted(shared)[:3]}"
    assert len(existing) == 178 and len(pool) == 3160, "the two tables compared against are the registered 3,160 and the arm's 178"


@NEEDS_DATA_RAW
def test_the_seven_agreed_route_papers_are_the_ones_the_brief_names():
    """SKIPS on a clean checkout (needs data_raw/ and the extraction files)."""
    included = prov.load_included(ROOT)
    assert prov.source_papers(included, "agreed") == sorted(f"pmid:{n}" for n in (11574106, 21992855, 22899726, 24584466, 29027484, 33049096, 33894333))
    assert len(prov.source_papers(included)) == 127          # 129 before the targeted round excluded two (DEV-21)


# A table measured by hand BEFORE the top-up was run. It lives here, in the test, and not in the reusable `topup()`: it is a check on this one run.
PREVIOUSLY_MEASURED = {"unique_references": 225, "already_held_by_arm": 95, "new_references": 130, "after_country_filter": 24, "country_india": 14,
                       "country_no_affiliation": 10, "country_foreign": 106, "already_in_pool_or_arm": 3, "to_topical_filter": 21}


def test_the_committed_topup_log_reproduces_the_table_measured_before_the_run():
    """Tracked file only: runs on a clean checkout."""
    log = pd.read_csv(ROOT / "outputs" / "backward_topup_log.csv", dtype=str, keep_default_na=False)
    assert list(log.columns) == prov.LOG_COLUMNS == ["stage", "count"]
    counted = {s: int(n) for s, n in zip(log["stage"], log["count"])}
    assert {k: counted[k] for k in PREVIOUSLY_MEASURED} == PREVIOUSLY_MEASURED
    assert counted["to_screen"] == counted["records_after_key_dedup"] == 21 and counted["drop_not_topical"] == 0
