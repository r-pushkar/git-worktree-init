"""Running commands, and a small wrapper around a bare repo + worktrees."""

from __future__ import annotations

import subprocess
from pathlib import Path


def run(*cmd: str, cwd: Path | None = None, capture: bool = False) -> str:
    """Run a command, raising CalledProcessError on failure.

    With capture=True, returns stripped stdout; otherwise output goes to the terminal.
    """
    result = subprocess.run(
        cmd,
        cwd=cwd,
        text=True,
        check=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
    )
    return result.stdout.strip() if capture else ""


def succeeds(*cmd: str) -> bool:
    """Run a command silently and report whether it exited 0."""
    return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def can_access(url: str) -> bool:
    return succeeds("git", "ls-remote", url)


def config(key: str) -> str:
    try:
        return run("git", "config", key, capture=True)
    except subprocess.CalledProcessError:
        return ""


class BareRepo:
    """ROOT/.bare (the repository), ROOT/.git (pointer file), ROOT/<branch>/ (worktrees)."""

    def __init__(self, root: Path):
        self.root = root
        self.bare = root / ".bare"

    def git(self, *args: str, capture: bool = False) -> str:
        return run("git", f"--git-dir={self.bare}", *args, capture=capture)

    # --- creating -----------------------------------------------------------

    def init(self, branch: str, origin: str) -> None:
        run("git", "init", "--quiet", "--bare", "-b", branch, str(self.bare))
        self.git("remote", "add", "origin", origin)
        self._finish()

    def clone(self, url: str) -> None:
        run("git", "clone", "--quiet", "--bare", url, str(self.bare))
        self._finish()
        self.git("fetch", "--quiet", "origin")

    def _finish(self) -> None:
        # The .git file lets plain `git` commands in ROOT find the bare repo.
        (self.root / ".git").write_text("gitdir: ./.bare\n")
        # Bare clones don't track remote branches by default; make origin/* work.
        self.git("config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")

    # --- querying -----------------------------------------------------------

    def branches(self) -> list[str]:
        out = self.git("for-each-ref", "--format=%(refname:short)", "refs/heads", capture=True)
        return out.splitlines()

    def has_branch(self, name: str, remote: bool = False) -> bool:
        ref = f"refs/remotes/origin/{name}" if remote else f"refs/heads/{name}"
        return succeeds("git", f"--git-dir={self.bare}", "show-ref", "--verify", "--quiet", ref)

    def default_branch(self) -> str:
        try:
            return self.git("symbolic-ref", "--short", "HEAD", capture=True)
        except subprocess.CalledProcessError:
            return "main"

    def set_default_branch(self, name: str) -> None:
        self.git("symbolic-ref", "HEAD", f"refs/heads/{name}")

    # --- worktrees ----------------------------------------------------------

    def worktree(self, branch: str) -> Path:
        return self.root / branch

    def add_worktree(self, branch: str, *, new_from: str | None = None, orphan: bool = False) -> Path:
        """Check out `branch` into ROOT/<branch>.

        new_from: create the branch from this start point.
        orphan:   create the branch with no history (for the first commit).
        """
        path = self.worktree(branch)
        args = ["worktree", "add", "--quiet"]
        if orphan:
            args += ["--orphan", "-b", branch, branch]
        elif new_from:
            args += ["-b", branch, branch, new_from]
        else:
            args += [branch, branch]
        run("git", *args, cwd=self.root)
        if not orphan and not new_from and self.has_branch(branch, remote=True):
            run("git", "branch", "--quiet", f"--set-upstream-to=origin/{branch}", branch, cwd=path)
        return path

    def push(self, branch: str) -> None:
        run("git", "push", "-u", "origin", branch, cwd=self.worktree(branch))
