"""Screening batches and strict reading of decisions (ported from study 31 v1.0.2)."""
import csv
import re
from pathlib import Path

DECISIONS = ("include", "exclude")
# The nine title-and-abstract exclusion codes of docs/prompts/ta_screen.md (a test compares the two). An exclusion reason is
# one of these and never free text: a misspelt poisoning reason would otherwise escape the poisoning route in
# `pem.review.ta_route` and the record would be dropped without adjudication.
TA_REASONS = ("not_india", "diaspora", "acute_poisoning", "poisoning_sequelae", "out_of_scope_outcome", "review",
              "animal_or_in_vitro", "no_comparison", "duplicate_text")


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
    """id -> (decision, reason) from every CSV in a pass folder; every expected record exactly once, nothing else.

    The reason is what the reader wrote for an exclusion (one of `TA_REASONS`; anything else is refused) and a free note,
    or empty, for an inclusion. It is returned, and an exclusion without a code is refused, because `pem.review.ta_route` sends a double exclusion to the adjudicator only when a reason
    names poisoning: a reader that dropped the reason would otherwise drop the record without adjudication."""
    found = {}
    for path in sorted(Path(folder).glob("*.csv")):
        with open(path, encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None or not {"id", "decision", "reason"} <= set(reader.fieldnames):
                raise ValueError(f"{path.name} needs the columns id, decision and reason, not {reader.fieldnames}")
            for row in reader:
                key, decision = row["id"].strip(), row["decision"].strip().lower()
                reason = (row["reason"] or "").strip()
                if decision not in DECISIONS:
                    raise ValueError(f"{path.name} {key}: decision must be include or exclude, not {decision!r}")
                if decision == "exclude" and not reason:
                    raise ValueError(f"{path.name} {key}: an exclusion needs a reason")
                # the code is the first word; duplicate_text may go on to name the record it duplicates
                if decision == "exclude" and re.split(r"[\s:;,(]+", reason.lower(), maxsplit=1)[0] not in TA_REASONS:
                    raise ValueError(f"{path.name} {key}: the reason {reason!r} is not one of the title-and-abstract "
                                     f"codes {TA_REASONS}")
                if key in found:
                    raise ValueError(f"{key} decided twice")
                found[key] = (decision, reason)
    missing, unknown = set(expected) - set(found), set(found) - set(expected)
    if missing:
        raise ValueError(f"{len(missing)} records missing, for example {sorted(missing)[:5]}")
    if unknown:
        raise ValueError(f"unknown records: {sorted(unknown)[:5]}")
    return found


collect_with_reasons = collect  # the name the fix round used; `collect` itself now returns the reasons


def routes(folder1, folder2, expected):
    """id -> where each title-and-abstract record goes ("full_text", "adjudicate" or "exclude"), from the two pass
    folders and the reasons the readers wrote. No poisoning-worded exclusion is dropped silently."""
    from pem.review import ta_route
    one, two = collect_with_reasons(folder1, expected), collect_with_reasons(folder2, expected)
    return {key: ta_route(one[key][0], two[key][0], one[key][1], two[key][1]) for key in expected}
