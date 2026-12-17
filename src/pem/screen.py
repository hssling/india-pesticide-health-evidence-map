"""Screening batches and strict reading of decisions (ported from study 31 v1.0.2)."""
import csv
from pathlib import Path

DECISIONS = ("include", "exclude")


def make_batches(records, prefix, max_chars):
    """[[(id, record), ...], ...] in the order given, each batch within max_chars of title and abstract."""
    batches, size = [], max_chars + 1
    for number, record in enumerate(records, 1):
        length = len(record["title"]) + len(record["abstract"])
        if size + length > max_chars:
            batches.append([])
            size = 0
        batches[-1].append((f"{prefix}{number:04d}", record))
        size += length
    return batches


def collect(folder, expected):
    """id -> decision from every CSV in a pass folder; every expected record exactly once, nothing else."""
    found = {}
    for path in sorted(Path(folder).glob("*.csv")):
        with open(path, encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                key, decision = row["id"].strip(), row["decision"].strip().lower()
                if decision not in DECISIONS:
                    raise ValueError(f"{path.name} {key}: decision must be include or exclude, not {decision!r}")
                if key in found:
                    raise ValueError(f"{key} decided twice")
                found[key] = decision
    missing, unknown = set(expected) - set(found), set(found) - set(expected)
    if missing:
        raise ValueError(f"{len(missing)} records missing, for example {sorted(missing)[:5]}")
    if unknown:
        raise ValueError(f"unknown records: {sorted(unknown)[:5]}")
    return found


def collect_with_reasons(folder, expected):
    """id -> (decision, reason) from a pass folder, under the same checks as `collect`. The reason is what the reader
    wrote for an exclusion (empty for an inclusion); `pem.review.ta_route` needs it."""
    decisions = collect(folder, expected)
    reasons = {}
    for path in sorted(Path(folder).glob("*.csv")):
        with open(path, encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                reasons[row["id"].strip()] = (row.get("reason") or "").strip()
    return {key: (decision, reasons.get(key, "")) for key, decision in decisions.items()}


def routes(folder1, folder2, expected):
    """id -> where each title-and-abstract record goes ("full_text", "adjudicate" or "exclude"), from the two pass
    folders and the reasons the readers wrote. No poisoning-worded exclusion is dropped silently."""
    from pem.review import ta_route
    one, two = collect_with_reasons(folder1, expected), collect_with_reasons(folder2, expected)
    return {key: ta_route(one[key][0], two[key][0], one[key][1], two[key][1]) for key in expected}
