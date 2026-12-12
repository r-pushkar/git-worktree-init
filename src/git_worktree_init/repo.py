"""Working out which repository the user means."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import github
from .ui import Abort

# Prefixes of GitHub URLs, and the URL style to reuse when cloning.
_GITHUB_PREFIXES = {
    "https://github.com/": "https",
    "http://github.com/": "https",
    "https://www.github.com/": "https",
    "git@github.com:": "ssh",
    "ssh://git@github.com/": "ssh",
}
_SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$")


@dataclass
class Repo:
    name: str
    url: str
    slug: str | None = None  # "owner/name" when the repo is on GitHub

    def __str__(self) -> str:
        return self.slug or self.url


def from_github(slug: str, style: str | None = None) -> Repo:
    if style == "https":
        url = f"https://github.com/{slug}.git"
    elif style == "ssh":
        url = f"git@github.com:{slug}.git"
    else:
        url = github.clone_url(slug)
    return Repo(name=slug.split("/")[1], url=url, slug=slug)


def parse(value: str) -> Repo:
    """Accepts owner/name, any GitHub URL form, or any other git URL / local path."""
    for prefix, style in _GITHUB_PREFIXES.items():
        if value.startswith(prefix):
            parts = value[len(prefix):].strip("/").split("/")
            if len(parts) < 2:
                raise Abort(f"can't parse a GitHub repo from '{value}'")
            owner, name = parts[0], parts[1].removesuffix(".git")  # drops /tree/main etc.
            return from_github(f"{owner}/{name}", style)

    if _SLUG.match(value) and not Path(value).exists():
        return from_github(value.removesuffix(".git"))

    # Some other git URL or a local path: name is the last path component.
    name = re.split(r"[/:]", value.rstrip("/"))[-1].removesuffix(".git")
    if not name:
        raise Abort(f"can't derive a repo name from '{value}'")
    return Repo(name=name, url=value)
