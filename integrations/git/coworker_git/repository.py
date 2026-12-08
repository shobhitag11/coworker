"""Allowlisted Git operations.

The co-worker never runs arbitrary git commands. Each method below maps to one
fixed command line with validated arguments. Repository hooks are disabled so
that content inside a repository cannot cause code to run on the host.

The "approved source repository" (README section 5.1) is an open decision
(README section 16). The MVP uses a local bare repository per project as the
system of record; ``GitRepository`` is written so that a remote URL for an
approved GitHub Enterprise / Azure DevOps repository can replace the local
path without changing callers.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess  # nosec B404 - fixed argument vectors only, never shell=True
from dataclasses import dataclass
from pathlib import Path

_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/\-]{0,99}$")
_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")

COWORKER_AUTHOR_NAME = "EY Digital Co-worker"
COWORKER_AUTHOR_EMAIL = "coworker@localhost"


class GitError(RuntimeError):
    pass


@dataclass(frozen=True)
class NumstatEntry:
    path: str
    additions: int
    deletions: int
    change_type: str  # added | modified | deleted


def _git_binary() -> str:
    binary = shutil.which("git")
    if binary is None:
        raise GitError("git executable not found on PATH")
    return binary


def _validate_branch(name: str) -> str:
    if not _BRANCH_RE.match(name) or ".." in name or name.endswith(".lock"):
        raise GitError(f"invalid branch name: {name!r}")
    return name


def _validate_ref(ref: str) -> str:
    if _SHA_RE.match(ref):
        return ref
    return _validate_branch(ref)


class GitRepository:
    """A working copy cloned from the project's system-of-record repository."""

    def __init__(self, workdir: Path, author_name: str = COWORKER_AUTHOR_NAME,
                 author_email: str = COWORKER_AUTHOR_EMAIL) -> None:
        self.workdir = workdir
        self._author = (author_name, author_email)

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _run(args: list[str], cwd: Path | None = None, input_bytes: bytes | None = None) -> str:
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": os.environ.get("HOME", "/tmp"),  # noqa: S108  # nosec B108 - fallback only
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
            "LC_ALL": "C",
        }
        command = [_git_binary(), "-c", "core.hooksPath=/dev/null", "-c", "init.defaultBranch=main", *args]
        completed = subprocess.run(  # noqa: S603  # nosec B603 - argument vector built from validated values
            command, cwd=cwd, env=env, input=input_bytes, capture_output=True, timeout=120, check=False
        )
        if completed.returncode != 0:
            subcommand = next((a for a in args if not a.startswith("-") and "=" not in a), "?")
            raise GitError(
                f"git {subcommand} failed ({completed.returncode}): "
                f"{completed.stderr.decode('utf-8', 'replace')[:2000]}"
            )
        return completed.stdout.decode("utf-8", "replace")

    def _git(self, *args: str) -> str:
        name, email = self._author
        return self._run(["-c", f"user.name={name}", "-c", f"user.email={email}", *args], cwd=self.workdir)

    # ------------------------------------------------------------------ lifecycle

    @classmethod
    def init_origin(cls, origin: Path) -> None:
        """Create the bare system-of-record repository if it does not exist."""
        if (origin / "HEAD").is_file():
            return
        origin.mkdir(parents=True, exist_ok=True)
        cls._run(["init", "--bare", "--quiet", str(origin)])

    @classmethod
    def clone(cls, origin: Path, workdir: Path) -> GitRepository:
        if workdir.exists():
            shutil.rmtree(workdir)
        workdir.parent.mkdir(parents=True, exist_ok=True)
        cls._run(["clone", "--quiet", "--no-hardlinks", str(origin), str(workdir)])
        return cls(workdir)

    def has_commits(self) -> bool:
        try:
            self._git("rev-parse", "--verify", "HEAD")
            return True
        except GitError:
            return False

    def remote_branch_exists(self, branch: str) -> bool:
        _validate_branch(branch)
        output = self._git("ls-remote", "--heads", "origin", branch)
        return bool(output.strip())

    def checkout_new_branch(self, branch: str, start_point: str | None = None) -> None:
        args = ["checkout", "--quiet", "-B", _validate_branch(branch)]
        if start_point:
            args.append(_validate_ref(start_point))
        self._git(*args)

    def checkout_remote_branch(self, branch: str) -> None:
        _validate_branch(branch)
        self._git("checkout", "--quiet", "-B", branch, f"origin/{branch}")

    def commit_all(self, message: str, allow_empty: bool = False) -> str | None:
        """Stage all changes and commit. Returns the new SHA, or None if nothing changed."""
        self._git("add", "--all")
        status = self._git("status", "--porcelain")
        if not status.strip() and not allow_empty:
            return None
        args = ["commit", "--quiet", "-F", "-"]
        if allow_empty:
            args.append("--allow-empty")
        name, email = self._author
        self._run(
            ["-c", f"user.name={name}", "-c", f"user.email={email}", *args],
            cwd=self.workdir,
            input_bytes=message.encode("utf-8"),
        )
        return self.head_sha()

    def head_sha(self) -> str:
        return self._git("rev-parse", "HEAD").strip()

    def push(self, branch: str) -> None:
        self._git("push", "--quiet", "--force-with-lease", "origin", f"{_validate_branch(branch)}:{branch}")

    def show_numstat(self, sha: str) -> list[NumstatEntry]:
        _validate_ref(sha)
        status_output = self._git("show", "--format=", "--name-status", sha)
        statuses: dict[str, str] = {}
        for line in status_output.splitlines():
            if not line.strip():
                continue
            code, _, path = line.partition("\t")
            statuses[path] = {"A": "added", "D": "deleted"}.get(code[:1], "modified")
        entries = []
        for line in self._git("show", "--format=", "--numstat", sha).splitlines():
            if not line.strip():
                continue
            additions, deletions, path = line.split("\t", 2)
            entries.append(
                NumstatEntry(
                    path=path,
                    additions=int(additions) if additions.isdigit() else 0,
                    deletions=int(deletions) if deletions.isdigit() else 0,
                    change_type=statuses.get(path, "modified"),
                )
            )
        return entries

    def show_patch(self, sha: str) -> str:
        return self._git("show", "--format=fuller", "--patch", _validate_ref(sha))

    def diff(self, base: str, head: str) -> str:
        return self._git("diff", f"{_validate_ref(base)}...{_validate_ref(head)}")

    def merge_no_ff(self, branch: str, message: str) -> str:
        """Merge the remote branch ``origin/<branch>`` into the checked-out branch."""
        self._git("merge", "--no-ff", "--quiet", "-m", message, f"origin/{_validate_branch(branch)}")
        return self.head_sha()

    def tag(self, name: str, ref: str, message: str) -> None:
        """Create (or move) an annotated release tag on ``ref``."""
        self._git("tag", "-f", "-a", _validate_branch(name), "-m", message, _validate_ref(ref))

    def push_tag(self, name: str) -> None:
        self._git("push", "--quiet", "--force", "origin", f"refs/tags/{_validate_branch(name)}")

    def archive(self, ref: str, output: Path) -> None:
        output.parent.mkdir(parents=True, exist_ok=True)
        self._git("archive", "--format=tar.gz", f"--output={output}", _validate_ref(ref))

    def tracked_files(self) -> list[str]:
        return [line for line in self._git("ls-files").splitlines() if line.strip()]


# ---------------------------------------------------------------------- read-only access to an origin


def origin_ref(origin: Path, *candidates: str) -> str | None:
    """Return the first candidate branch that exists in the bare repository."""
    if not (origin / "HEAD").is_file():
        return None
    for ref in candidates:
        for namespace in ("heads", "tags"):
            try:
                GitRepository._run(["--git-dir", str(origin), "rev-parse", "--verify", "--quiet",
                                    f"refs/{namespace}/{_validate_branch(ref)}"])
                return ref
            except GitError:
                continue
    return None


def origin_tags(origin: Path) -> list[str]:
    """Release tags (``v*``), newest version first."""
    if not (origin / "HEAD").is_file():
        return []
    out = GitRepository._run(["--git-dir", str(origin), "tag", "--list", "v*", "--sort=-v:refname"])
    return [line.strip() for line in out.splitlines() if line.strip()]


def origin_list_files(origin: Path, ref: str) -> list[str]:
    output = GitRepository._run(["--git-dir", str(origin), "ls-tree", "-r", "--name-only", _validate_ref(ref)])
    return [line for line in output.splitlines() if line.strip()]


def origin_read_file(origin: Path, ref: str, path: str) -> str:
    if path.startswith("/") or ".." in path.split("/") or ":" in path:
        raise GitError(f"invalid path {path!r}")
    return GitRepository._run(["--git-dir", str(origin), "show", f"{_validate_ref(ref)}:{path}"])


def origin_diff(origin: Path, base: str, head: str, max_patch_bytes: int = 200_000) -> dict:
    """Files changed between two refs of the origin (e.g. two release tags) and a size-limited patch."""
    git_dir = ["--git-dir", str(origin)]
    base, head = _validate_ref(base), _validate_ref(head)
    statuses: dict[str, str] = {}
    for line in GitRepository._run([*git_dir, "diff", "--name-status", base, head]).splitlines():
        code, _, path = line.partition("\t")
        if path:
            statuses[path.split("\t")[-1]] = {"A": "added", "D": "deleted"}.get(code[:1], "modified")
    files = []
    for line in GitRepository._run([*git_dir, "diff", "--numstat", base, head]).splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            path = parts[2].split(" => ")[-1]
            files.append({"path": path, "status": statuses.get(path, "modified"),
                          "additions": int(parts[0]) if parts[0].isdigit() else 0,
                          "deletions": int(parts[1]) if parts[1].isdigit() else 0})
    patch = GitRepository._run([*git_dir, "diff", "--no-color", base, head])
    truncated = len(patch.encode()) > max_patch_bytes
    return {"files": files, "patch": patch.encode()[:max_patch_bytes].decode("utf-8", "replace"), "truncated": truncated}


def origin_archive(origin: Path, ref: str, output: Path, fmt: str = "zip", prefix: str = "app/") -> None:
    if fmt not in {"zip", "tar.gz"}:
        raise GitError(f"unsupported archive format {fmt}")
    output.parent.mkdir(parents=True, exist_ok=True)
    GitRepository._run(["--git-dir", str(origin), "archive", f"--format={fmt}", f"--prefix={prefix}",
                        f"--output={output}", _validate_ref(ref)])
