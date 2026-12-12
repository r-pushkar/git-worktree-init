"""Set up a bare git repo with main/dev worktrees, linked to GitHub."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("git-worktree-init")
except PackageNotFoundError:  # running from a source checkout
    __version__ = "0.0.0"
