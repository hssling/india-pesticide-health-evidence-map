import csv

import pytest

from pem.screen import collect, make_batches

REC = lambda i, title, abstract: {"key": f"pmid:{i}", "title": title, "abstract": abstract}  # noqa: E731


def test_batches_cover_every_record_once_within_the_size_limit():
    records = [REC(i, "t" * 100, "a" * 900) for i in range(25)]
    batches = make_batches(records, "E", max_chars=3500)
    ids = [i for b in batches for i, _ in b]
    assert len(ids) == len(set(ids)) == 25 and ids[0] == "E0001"
    assert all(sum(len(r["title"]) + len(r["abstract"]) for _, r in b) <= 3500 for b in batches)


def write(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "decision", "reason"])
        w.writerows(rows)


def test_decisions_are_refused_if_any_record_is_missing_repeated_or_unclear(tmp_path):
    write(tmp_path / "b1.csv", [["E0001", "include", "ok"], ["E0002", "Exclude ", "review"]])
    assert collect(tmp_path, ["E0001", "E0002"]) == {"E0001": ("include", "ok"), "E0002": ("exclude", "review")}
    with pytest.raises(ValueError, match="missing"):
        collect(tmp_path, ["E0001", "E0002", "E0003"])
    with pytest.raises(ValueError, match="unknown"):
        collect(tmp_path, ["E0001"])
    write(tmp_path / "b2.csv", [["E0001", "include", "ok"]])
    with pytest.raises(ValueError, match="twice"):
        collect(tmp_path, ["E0001", "E0002"])
    (tmp_path / "b2.csv").unlink()
    write(tmp_path / "b1.csv", [["E0001", "maybe", "?"], ["E0002", "exclude", "x"]])
    with pytest.raises(ValueError, match="decision"):
        collect(tmp_path, ["E0001", "E0002"])


# D-4 (final review I-4): `collect` is the only reader of the pass CSVs, so it must carry the reason through; otherwise
# `ta_route` never sees a poisoning reason and every double exclusion is dropped without adjudication.
def test_collect_returns_the_reason_and_refuses_an_exclusion_without_one(tmp_path):
    write(tmp_path / "b1.csv", [["E0001", "exclude", "acute_poisoning"], ["E0002", "include", ""]])
    assert collect(tmp_path, ["E0001", "E0002"]) == {"E0001": ("exclude", "acute_poisoning"), "E0002": ("include", "")}
    for blank in ("", "   "):
        write(tmp_path / "b1.csv", [["E0001", "exclude", blank], ["E0002", "include", ""]])
        with pytest.raises(ValueError, match="E0001.*reason"):
            collect(tmp_path, ["E0001", "E0002"])


def test_a_pass_csv_with_a_missing_reason_column_is_refused(tmp_path):
    with open(tmp_path / "b1.csv", "w", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows([["id", "decision"], ["E0001", "exclude"]])
    with pytest.raises(ValueError, match="reason"):
        collect(tmp_path, ["E0001"])


def test_poisoning_reasons_written_to_the_pass_csvs_reach_adjudication_through_collect(tmp_path):
    from pem.review import ta_route
    one, two = tmp_path / "p1", tmp_path / "p2"
    one.mkdir(), two.mkdir()
    write(one / "b.csv", [["E1", "exclude", "acute_poisoning"], ["E2", "exclude", "review"], ["E3", "exclude", "review"]])
    write(two / "b.csv", [["E1", "exclude", "acute_poisoning"], ["E2", "exclude", "poisoning_sequelae"],
                          ["E3", "exclude", "no_comparison"]])
    ids = ["E1", "E2", "E3"]
    a, b = collect(one, ids), collect(two, ids)
    got = {i: ta_route(a[i][0], b[i][0], a[i][1], b[i][1]) for i in ids}   # collect alone, no helper in between
    assert got == {"E1": "adjudicate", "E2": "adjudicate", "E3": "exclude"}


# Coordinator ruling after bundle D: an exclusion reason is one of the nine title-and-abstract codes, never free text, so a
# misspelt poisoning reason cannot slip past the poisoning route and drop the record.
def test_the_reason_codes_are_exactly_the_nine_in_the_title_and_abstract_prompt():
    import re
    from pathlib import Path
    from pem.screen import TA_REASONS
    prompt = (Path(__file__).resolve().parents[1] / "docs/prompts/ta_screen.md").read_text(encoding="utf-8")
    assert set(TA_REASONS) == set(re.findall(r"^- `(\w+)`", prompt, re.M)) and len(TA_REASONS) == 9


@pytest.mark.parametrize("reason", ["acute_poision", "poisoning", "not india", "other", "x", "ok", "poison"])
def test_an_exclusion_reason_outside_the_nine_codes_is_refused(tmp_path, reason):
    write(tmp_path / "b1.csv", [["E0001", "exclude", reason]])
    with pytest.raises(ValueError, match="E0001.*reason"):
        collect(tmp_path, ["E0001"])


def test_every_code_is_accepted_and_a_duplicate_may_name_the_record_it_duplicates(tmp_path):
    from pem.screen import TA_REASONS
    rows = [[f"E{i:04d}", "exclude", code] for i, code in enumerate(TA_REASONS, 1)]
    rows.append(["E0100", "exclude", "duplicate_text E0003"])
    write(tmp_path / "b1.csv", rows)
    got = collect(tmp_path, [r[0] for r in rows])
    assert got["E0100"] == ("exclude", "duplicate_text E0003") and got["E0003"] == ("exclude", TA_REASONS[2])


def test_an_inclusion_may_carry_a_note_that_is_not_a_code(tmp_path):
    write(tmp_path / "b1.csv", [["E0001", "include", "in doubt, kept"]])
    assert collect(tmp_path, ["E0001"]) == {"E0001": ("include", "in doubt, kept")}


def test_a_code_written_in_capitals_is_the_same_code(tmp_path):
    write(tmp_path / "b1.csv", [["E0001", "exclude", " Acute_Poisoning "]])
    assert collect(tmp_path, ["E0001"]) == {"E0001": ("exclude", "Acute_Poisoning")}


# E-4 (final review M-3): the adjudicator's title-and-abstract output must be readable by `collect`.
def test_the_adjudicator_prompt_writes_the_decisions_and_reasons_that_collect_accepts(tmp_path):
    import re
    from pathlib import Path
    from pem.screen import DECISIONS, TA_REASONS
    text = (Path(__file__).resolve().parents[1] / "docs/prompts/adjudicate.md").read_text(encoding="utf-8")
    section = text[text.index("**Records routed at title and abstract.**"):text.index("**Papers routed on poisoning.**")]
    flat = " ".join(section.split())
    assert "`id,decision,reason`" in flat
    written = set(re.findall(r"`decision` is `(\w+)`[^.]*? or `(\w+)`", flat)[0])
    assert written == set(DECISIONS), written                       # `include` and `exclude`, never `keep`
    for code in re.findall(r"carries\s+`(\w+)` or `(\w+)`", flat)[0]:
        assert code in TA_REASONS, code
    # and a file written as the prompt says is read without error
    write(tmp_path / "adj.csv", [["R1", "include", "chronic exposure of tested sprayers"],
                                 ["R2", "exclude", "acute_poisoning: one episode, per the abstract"]])
    assert collect(tmp_path, ["R1", "R2"])["R2"][0] == "exclude"
