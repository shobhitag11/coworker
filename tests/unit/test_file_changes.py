"""Safe application of model-proposed file changes."""

import pytest

from coworker_contracts.capabilities import FileChange
from coworker_execution import UnsafeChangeError, apply_changes

ALLOWED = ("app/", "requirements.txt")


def change(path, content="x = 1\n", action="create"):
    return FileChange(path=path, action=action, content=content)


@pytest.mark.parametrize("path", ["../escape.py", "/etc/passwd", "app/../../x.py", "app\\win.py", ".git/config",
                                  ".github/workflows/ci.yml", "tests/test_x.py", "app/run.sh", "app/bin.exe",
                                  "app/.hidden.py"])
def test_rejected_paths(tmp_path, path):
    with pytest.raises(UnsafeChangeError):
        apply_changes(tmp_path, [change(path)], ALLOWED)
    assert list(tmp_path.iterdir()) == []


def test_secret_content_is_rejected_and_nothing_written(tmp_path):
    with pytest.raises(UnsafeChangeError, match="secrets"):
        apply_changes(tmp_path, [change("app/a.py"), change("app/b.py", 'token = "ghp_' + "z" * 36 + '"')], ALLOWED)
    assert not (tmp_path / "app").exists()


def test_duplicate_and_missing_content(tmp_path):
    with pytest.raises(UnsafeChangeError, match="duplicate"):
        apply_changes(tmp_path, [change("app/a.py"), change("app/a.py")], ALLOWED)
    with pytest.raises(UnsafeChangeError, match="no content"):
        apply_changes(tmp_path, [FileChange(path="app/a.py", action="update", content=None)], ALLOWED)


def test_symlink_write_is_refused(tmp_path):
    (tmp_path / "app").mkdir()
    outside = tmp_path.parent / "outside-target.py"
    (tmp_path / "app" / "link.py").symlink_to(outside)
    with pytest.raises(UnsafeChangeError):
        apply_changes(tmp_path, [change("app/link.py")], ALLOWED)
    assert not outside.exists()


def test_valid_changes_are_applied(tmp_path):
    applied = apply_changes(tmp_path, [change("app/x.py", "a = 1"), change("requirements.txt", "fastapi==0.115.6")],
                            ALLOWED)
    assert [a.path for a in applied] == ["app/x.py", "requirements.txt"]
    assert (tmp_path / "app" / "x.py").read_text() == "a = 1\n"
    apply_changes(tmp_path, [FileChange(path="app/x.py", action="delete")], ALLOWED)
    assert not (tmp_path / "app" / "x.py").exists()
