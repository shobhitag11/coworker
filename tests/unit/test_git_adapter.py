"""Allowlisted git adapter."""

import pytest

from coworker_git import GitError, GitRepository


def test_branch_names_are_validated(tmp_path):
    origin = tmp_path / "origin.git"
    GitRepository.init_origin(origin)
    repo = GitRepository.clone(origin, tmp_path / "wc")
    for bad in ("../x", "-x", "a..b", "x.lock", "a b"):
        with pytest.raises(GitError):
            repo.checkout_new_branch(bad)


def test_commit_push_merge_and_numstat(tmp_path):
    origin = tmp_path / "origin.git"
    GitRepository.init_origin(origin)
    repo = GitRepository.clone(origin, tmp_path / "wc")
    repo.checkout_new_branch("main")
    repo.commit_all("init", allow_empty=True)
    repo.push("main")
    repo.checkout_new_branch("feature/x", "origin/main")
    (repo.workdir / "a.txt").write_text("one\ntwo\n")
    sha = repo.commit_all("add a")
    assert repo.commit_all("nothing") is None
    assert [(e.path, e.change_type, e.additions) for e in repo.show_numstat(sha)] == [("a.txt", "added", 2)]
    repo.push("feature/x")

    other = GitRepository.clone(origin, tmp_path / "wc2")
    other.checkout_remote_branch("main")
    merged = other.merge_no_ff("feature/x", "merge")
    assert merged != sha and (other.workdir / "a.txt").exists()
    other.archive(merged, tmp_path / "out.tar.gz")
    assert (tmp_path / "out.tar.gz").stat().st_size > 0
