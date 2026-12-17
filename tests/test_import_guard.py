"""The reproducibility claim is that every number comes from this repository's code (`pem`), not from one of the other
projects' source trees that editable installs put on the import path of every Python process on the author's machine."""
import importlib
from pathlib import Path

import pytest

from import_guard import assert_pem_is_local

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ("02_search", "03_hand_search", "04_ta_batches")


def test_pem_resolves_inside_this_repository():
    assert assert_pem_is_local() is None


def test_the_guard_raises_a_clear_error_when_pem_lives_elsewhere(tmp_path):
    with pytest.raises(ImportError, match="outside the repository"):
        assert_pem_is_local(root=tmp_path)           # as if pem had come from another tree


def test_the_guard_names_where_pem_was_found_and_what_to_do(tmp_path):
    with pytest.raises(ImportError) as caught:
        assert_pem_is_local(root=tmp_path)
    import pem
    assert str(Path(pem.__file__).resolve()) in str(caught.value) and "sys.path" in str(caught.value)


@pytest.mark.parametrize("name", SCRIPTS)
def test_every_pipeline_script_calls_the_guard_before_it_does_anything(name, monkeypatch):
    source = (ROOT / "src" / f"{name}.py").read_text(encoding="utf-8")
    assert "assert_pem_is_local()" in source
    module = importlib.import_module(name)
    calls = []
    monkeypatch.setattr(module, "assert_pem_is_local", lambda: calls.append(name) or (_ for _ in ()).throw(ImportError("x")))
    with pytest.raises(ImportError):                  # main stops at the guard, before it reads arguments or touches a file
        module.main([])
    assert calls == [name]


@pytest.mark.parametrize("name", SCRIPTS)
def test_no_script_docstring_tells_the_reader_to_run_it_in_isolated_mode(name):
    # python -I implies -E, which ignores PYTHONPATH, and drops the script folder from sys.path: `import pem` then fails
    doc = importlib.import_module(name).__doc__
    assert "python -I" not in doc and "python.exe -I" not in doc
    assert f"python src/{name}.py" in doc
