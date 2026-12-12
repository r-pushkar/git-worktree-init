"""Thin wrappers around the GitHub CLI (`gh`)."""

from __future__ import annotations

import json
import shutil
import subprocess
from functools import cache

from .git import run, succeeds
from .ui import Abort


@cache
def ensure_gh() -> None:
    if not shutil.which("gh"):
        raise Abort("the GitHub CLI 'gh' is required for this (https://cli.github.com).")
    if not succeeds("gh", "auth", "status"):
        raise Abort("'gh' is not authenticated. Run: gh auth login")


def gh(*args: str) -> str:
    ensure_gh()
    return run("gh", *args, capture=True)


@cache
def user() -> dict:
    return json.loads(gh("api", "user"))


def login() -> str:
    return user()["login"]


def clone_url(slug: str) -> str:
    """Clone URL honouring the user's `gh config git_protocol` (https or ssh)."""
    try:
        protocol = gh("config", "get", "git_protocol", "-h", "github.com")
    except subprocess.CalledProcessError:
        protocol = "https"
    return f"git@github.com:{slug}.git" if protocol == "ssh" else f"https://github.com/{slug}.git"


def permission(slug: str) -> str | None:
    """The viewer's permission on a repo (ADMIN, WRITE, READ, ...), or None if it doesn't exist."""
    try:
        return gh("repo", "view", slug, "--json", "viewerPermission", "--jq", ".viewerPermission")
    except subprocess.CalledProcessError:
        return None


def create_repo(slug: str, *, public: bool, description: str) -> None:
    # Note: `gh repo create --source` doesn't understand worktrees (.git is a
    # file), so we only create the empty repo here and push with plain git.
    args = ["repo", "create", slug, "--public" if public else "--private"]
    if description:
        args += ["--description", description]
    gh(*args)


@cache
def licenses() -> dict[str, str]:
    """License key -> name, e.g. {"mit": "MIT License", ...}."""
    try:
        data = json.loads(gh("api", "/licenses"))
    except subprocess.CalledProcessError:
        raise Abort("could not fetch the license list from GitHub.") from None
    return {item["key"]: item["name"] for item in data}


def license_text(key: str) -> str:
    return json.loads(gh("api", f"/licenses/{key}"))["body"]
