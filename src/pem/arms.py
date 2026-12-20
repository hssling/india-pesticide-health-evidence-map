"""Where the files of each backward-citation round live (Task 27).

There are two rounds. The ARM (Tasks 15-21) is the 178 records kept from the 1,652 screened candidates (DEV-14); the TOP-UP (Task 27, DEV-23) is the
records kept from the 21 later candidates of the agreed-route top-up (src/14g_backward_provenance.py `topup`). The top-up is a table of its own
beside the arm's, NOT rows appended to it: the arm's records, status, retraction, packs and log rows are the audit record of what the Task 21 readers
were given, and the committed tests pin their counts (178 records, 91 packs per pass, 87 not obtained). A step that reads or writes one round's
files asks `names(arm)` for them: `arm` is False for the registered round (not here), True (or "arm") for the arm and "topup" for the top-up.
The two rounds share no file, and the top-up's records are asserted disjoint from the registered pool AND from the arm's.
"""
from types import SimpleNamespace

ARM = SimpleNamespace(
    name="arm", suffix="_backward",
    records="data/search/records_backward.csv", status="data/fulltext/status_backward.csv",
    title_resolution="data/fulltext/title_resolution_backward.csv", epmc_control="data/fulltext/epmc_control_backward.csv",
    abstracts="data_raw/backward/abstracts.jsonl", fulltext_base="data_raw/fulltext/backward",
    retractions="outputs/retractions_backward.csv", log="outputs/backward_log.csv")
TOPUP = SimpleNamespace(
    name="topup", suffix="_backward_topup",
    records="data/search/records_backward_topup_kept.csv", status="data/fulltext/status_backward_topup.csv",
    title_resolution="data/fulltext/title_resolution_backward_topup.csv", epmc_control="data/fulltext/epmc_control_backward_topup.csv",
    abstracts="data_raw/backward/abstracts_backward_topup.jsonl", fulltext_base="data_raw/fulltext/backward_topup",
    retractions="outputs/retractions_backward_topup.csv", log="outputs/backward_topup_log.csv")


def names(arm):
    """The file names of one round: `arm` is True or "arm" for the arm, "topup" for the top-up. Anything else raises."""
    if arm == "topup":
        return TOPUP
    if arm is True or arm == "arm":
        return ARM
    raise ValueError(f"a backward round is True/'arm' or 'topup', not {arm!r}")
