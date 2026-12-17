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
    assert collect(tmp_path, ["E0001", "E0002"]) == {"E0001": "include", "E0002": "exclude"}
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
