"""Guard for the pipeline scripts: `pem` must be this repository's code.

Five editable installs on the author's machine put other projects' source trees on the import path of EVERY Python
process, `python -I` included, and one of them exposes top-level modules of its own. This study's reproducibility claim
is that its numbers come from its own code, so each pipeline script calls `assert_pem_is_local()` before it does
anything. It lives beside the scripts (in src/, not in pem) because a shadowed `pem` could not vouch for itself.

Run the scripts as `PYTHONPATH=src python src/<script>.py` and NOT with `-I`: isolated mode implies `-E` (PYTHONPATH is
ignored) and removes the script's folder from sys.path, so `import pem` then fails outright."""
from pathlib import Path


def assert_pem_is_local(root=None):
    """Raise ImportError unless the imported `pem` package lies inside the repository root (`root`, default: this
    repository). Returns None when it does."""
    import pem
    root = Path(root if root is not None else Path(__file__).resolve().parents[1]).resolve()
    where = Path(pem.__file__).resolve()
    if root not in where.parents:
        raise ImportError(f"`pem` was imported from {where}, outside the repository {root}: another project's source tree "
                          "is ahead of this one on sys.path (an editable install or PYTHONPATH). Put this repository's "
                          "src/ first on sys.path; the numbers must come from this repository's code")
