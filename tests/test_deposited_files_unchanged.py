"""Phase 2, Task 19, part D: the files deposited at tag v0.1.0 are byte-identical to their deposited blobs.

`src/pem/*.py` and `docs/` at v0.1.0 are the registered method and the registered plan: they may not be edited after the deposit (a NEW file under
src/pem/ is allowed). Until Task 19 nothing checked that, and `src/pem/review.py` carried a function added in commit 3e7bf53 through dozens of
commits. The source of truth is the tag itself (`git show v0.1.0:<path>`), not a copied fixture, so the test cannot drift from the deposit.

RUNS ON A CLEAN CHECKOUT only if the tag is reachable. GitHub's default checkout is shallow and carries no tags, so `.github/workflows/tests.yml`
fetches the full history and the tags; where the tag is still unreachable (a shallow clone elsewhere) every test here SKIPS with that reason and
protects nothing.

LINE ENDINGS. On a Windows machine with core.autocrlf=true the working tree holds CRLF where the blob holds LF; the working-tree side is read with
CRLF turned into LF before comparing, so that the same test passes on both. That is the only normalisation, and it means a change to line endings
alone is not caught. Any other byte difference, a single character, is.

docs/DEVIATIONS.md is EXEMPT: it was deposited at v0.1.0 as the deviations log, which exists to be appended to, and it is edited by design (Task 19
itself adds DEV-15 and DEV-16 to it). The registered plan, the extraction form, the screening protocol and the prompts are not exempt."""
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TAG = "v0.1.0"
EXEMPT = {"docs/DEVIATIONS.md": "the deviations log: deposited so that it can be appended to, and edited by design"}


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=False)


def _deposited():
    """The deposited paths (`git ls-tree -r --name-only v0.1.0 -- src/pem docs`), or [] if git or the tag is unavailable."""
    try:
        if _git("rev-parse", "--verify", "--quiet", f"{TAG}^{{commit}}").returncode != 0:
            return []
        listing = _git("ls-tree", "-r", "--name-only", TAG, "--", "src/pem", "docs")
    except FileNotFoundError:
        return []
    return sorted(line for line in listing.stdout.decode("utf-8").splitlines() if line) if listing.returncode == 0 else []


DEPOSITED = _deposited()
UNREACHABLE = f"tag {TAG} is not reachable here (a shallow clone, or no git): this test protects nothing in this checkout"


def test_in_ci_the_tag_must_be_reachable():
    """Where CI is set, an unreachable tag is a FAILURE, not a skip: the other tests here stand down when the listing is empty, and a guard that
    stands down in the one environment meant to enforce it is a hollow guard wearing a skip marker."""
    import os
    if os.environ.get("CI"):
        assert DEPOSITED, f"CI is set but {UNREACHABLE}: the workflow must fetch tags"


@pytest.mark.skipif(not DEPOSITED, reason=UNREACHABLE)
def test_the_deposit_lists_the_registered_method_and_plan():
    # a listing that came back short would let every check below pass over fewer files: pin what must be in it
    assert len(DEPOSITED) == 25
    for must in ("src/pem/review.py", "src/pem/evidence.py", "src/pem/screen.py", "docs/ANALYSIS_PLAN.md", "docs/EXTRACTION_FORM.md",
                 "docs/SCREENING_PROTOCOL.md", "docs/prompts/ta_screen.md", "docs/prompts/extract.md"):
        assert must in DEPOSITED
    assert set(EXEMPT) <= set(DEPOSITED) and set(EXEMPT) == {"docs/DEVIATIONS.md"}, "only the deviations log is exempt"


@pytest.mark.skipif(not DEPOSITED, reason=UNREACHABLE)
@pytest.mark.parametrize("path", [p for p in DEPOSITED if p not in EXEMPT])
def test_a_deposited_file_is_byte_identical_to_its_deposited_blob(path):
    blob = _git("show", f"{TAG}:{path}")
    assert blob.returncode == 0, f"git show {TAG}:{path} failed"
    working = ROOT / path
    assert working.exists(), f"{path} was deposited at {TAG} and is missing from the working tree"
    assert working.read_bytes().replace(b"\r\n", b"\n") == blob.stdout, (
        f"{path} differs from its deposited blob at {TAG}: a deposited file may not be edited (add a new file under src/pem/ instead). "
        f"See `git diff {TAG} -- {path}`")
