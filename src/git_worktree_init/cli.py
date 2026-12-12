"""Command-line entry point."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import __version__, bootstrap, github, repo, ui
from .bootstrap import Plan
from .ui import Abort

DESCRIPTION = """\
Set up a bare git repo with worktrees, linked to GitHub:

    DIR/
    ├── .bare/   bare git repository
    ├── .git     file containing "gitdir: ./.bare"
    ├── main/    worktree for the main branch
    └── dev/     worktree for the dev branch

Without --repo, the repo is <your-github-user>/<basename of DIR>.
With --repo, the given repository is used (it may belong to anyone).

Existing repos are cloned. A GitHub repo that doesn't exist is created,
with an initial commit containing a README and a LICENSE. An existing but
empty repo also gets the initial commit.
"""

EPILOG = """\
examples:
  git-worktree-init myproj                       # new repo <you>/myproj
  git-worktree-init -y -d "My tool" -l mit --public myproj
  git-worktree-init --repo cli/cli               # someone else's repo → ./cli
  git-worktree-init -r https://gitlab.com/group/project.git ~/src/project
  git-worktree-init --owner my-org --name api ./api
"""


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="git-worktree-init",
        description=DESCRIPTION,
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("dir", nargs="?", metavar="DIR",
                   help="target directory (default: current dir, or ./<repo-name> with --repo)")
    p.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")

    src = p.add_argument_group("source")
    src.add_argument("-r", "--repo", metavar="REPO",
                     help="owner/name, a GitHub URL, or any git URL / local path")
    src.add_argument("-o", "--owner", help="GitHub user/org for the repo (default: you)")
    src.add_argument("-n", "--name", help="GitHub repo name (default: basename of DIR)")

    new = p.add_argument_group("new repository")
    new.add_argument("-d", "--description", metavar="TEXT", help="short description (README + GitHub)")
    new.add_argument("-l", "--license", metavar="KEY",
                     help="license key (mit, apache-2.0, ...) or 'none'; see --list-licenses")
    vis = new.add_mutually_exclusive_group()
    vis.add_argument("--public", dest="public", action="store_true", default=None,
                     help="create the GitHub repo as public")
    vis.add_argument("--private", dest="public", action="store_false",
                     help="create the GitHub repo as private (default)")

    br = p.add_argument_group("branches")
    br.add_argument("-b", "--branch", metavar="NAME",
                    help="main branch (default: remote's default branch, or 'main')")
    br.add_argument("--dev-branch", metavar="NAME", default="dev", help="dev branch name (default: dev)")
    br.add_argument("--no-dev", action="store_true", help="don't create a dev branch/worktree")

    beh = p.add_argument_group("behaviour")
    beh.add_argument("--no-push", action="store_true",
                     help="local only: don't create a GitHub repo or push anything")
    beh.add_argument("-y", "--yes", action="store_true", help="don't prompt; use flags/defaults")
    beh.add_argument("--list-licenses", action="store_true", help="print license keys and exit")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    ui.assume_yes = args.yes
    sys.stdout.reconfigure(line_buffering=True)  # keep output in order when piped
    try:
        if args.list_licenses:
            bootstrap.print_licenses()
            return
        plan = make_plan(args)
        show_plan(plan)
        if ui.interactive() and not ui.confirm("Proceed?"):
            raise Abort("aborted.")
        main_branch = execute_with_cleanup_hint(plan)
        show_summary(plan, main_branch)
    except Abort as e:
        ui.error(str(e))
        sys.exit(1)
    except subprocess.CalledProcessError as e:
        ui.error(f"command failed: {' '.join(map(str, e.cmd))}")
        if e.stderr:
            print(e.stderr.strip(), file=sys.stderr)
        sys.exit(e.returncode or 1)
    except KeyboardInterrupt:
        print()
        sys.exit(130)


def make_plan(args: argparse.Namespace) -> Plan:
    """Turn arguments into a Plan, validating everything before touching disk."""
    if args.license:
        args.license = args.license.lower()
        if args.license != "none" and args.license not in github.licenses():
            raise Abort(f"unknown license '{args.license}' (see --list-licenses).")

    if args.repo:
        if args.owner or args.name:
            ui.warn("--owner/--name are ignored when --repo is given.")
        target = repo.parse(args.repo)
        root = Path(args.dir or target.name)
    else:
        root = Path(args.dir or ".")
    root = root.expanduser().resolve()

    if not args.repo:
        owner = args.owner or github.login()
        target = repo.from_github(f"{owner}/{args.name or root.name}")

    dev = None if args.no_dev else args.dev_branch
    for name in (".bare", ".git", args.branch, dev):
        if name and (root / name).exists():
            raise Abort(f"'{root / name}' already exists.")
    if args.branch and args.branch == dev:
        raise Abort(f"main and dev branch can't both be '{dev}'.")

    create, can_push, reason = bootstrap.inspect_remote(target, push=not args.no_push)
    return Plan(
        root=root, repo=target, create=create, can_push=can_push, no_push_reason=reason,
        push=not args.no_push, main_branch=args.branch, dev_branch=dev,
        description=args.description, license=args.license, public=args.public,
    )


def show_plan(plan: Plan) -> None:
    if plan.create:
        action = "create new GitHub repo, init, push" if plan.push else \
                 "init locally (GitHub repo NOT created: --no-push)"
    else:
        action = "clone existing repo"
    worktrees = plan.main_branch or "<default branch>"
    if plan.dev_branch:
        worktrees += f", {plan.dev_branch}"

    print()
    print(f"  {'Directory:':<12} {plan.root}")
    print(f"  {'Repository:':<12} {plan.repo}")
    print(f"  {'Action:':<12} {action}")
    if plan.can_push is False and plan.push:
        print(f"  {'Note:':<12} read-only: {plan.no_push_reason}")
    print(f"  {'Worktrees:':<12} {worktrees}")
    print()


def execute_with_cleanup_hint(plan: Plan) -> str:
    existed = plan.root.exists()
    try:
        return bootstrap.execute(plan)
    except (Exception, KeyboardInterrupt):
        if (plan.root / ".bare").exists():
            leftovers = [plan.root] if not existed else \
                [plan.root / n for n in (".bare", ".git", plan.main_branch or "main", plan.dev_branch) if n]
            print(file=sys.stderr)
            ui.warn("setup failed. To clean up and retry:")
            print("    rm -rf " + " ".join(f"'{p}'" for p in leftovers), file=sys.stderr)
        raise


def show_summary(plan: Plan, main_branch: str) -> None:
    trees = [main_branch] + ([plan.dev_branch] if plan.dev_branch else [])
    print()
    ui.ok(ui.bold("Done."))
    print(f"\n  {plan.root}/")
    print("  ├── .bare/")
    print("  ├── .git        → gitdir: ./.bare")
    for i, tree in enumerate(trees):
        print(f"  {'└──' if i == len(trees) - 1 else '├──'} {tree}/")
    print(f"\n  Next: cd '{plan.root / trees[-1]}'")
    print(f"  More worktrees: git -C '{plan.root}' worktree add <dir> -b <branch>")
