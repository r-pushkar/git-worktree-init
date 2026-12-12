"""The setup steps: inspect the remote, create the bare repo, worktrees, first commit, push."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import git, github, ui
from .git import BareRepo
from .repo import Repo
from .ui import Abort

WRITE_PERMISSIONS = {"ADMIN", "MAINTAIN", "WRITE"}


@dataclass
class Plan:
    root: Path
    repo: Repo
    create: bool                   # repo doesn't exist yet: create it on GitHub
    can_push: bool | None          # None = unknown (non-GitHub): try, warn on failure
    no_push_reason: str = ""
    push: bool = True              # False with --no-push
    main_branch: str | None = None  # None = remote's default branch / "main"
    dev_branch: str | None = "dev"  # None with --no-dev
    description: str | None = None  # None = ask
    license: str | None = None      # None = ask
    public: bool | None = None      # None = ask


def inspect_remote(repo: Repo, *, push: bool) -> tuple[bool, bool | None, str]:
    """Returns (create, can_push, no_push_reason) for the repo."""
    if repo.slug:
        perm = github.permission(repo.slug)
        if perm is None:
            create, can_push, reason = True, True, ""
        elif perm in WRITE_PERMISSIONS:
            create, can_push, reason = False, True, ""
        else:
            create, can_push = False, False
            reason = f"you don't have push access to {repo.slug} (tip: gh repo fork {repo.slug})"
    else:
        ui.info(f"Checking {repo.url} ...")
        if not git.can_access(repo.url):
            raise Abort(f"can't access '{repo.url}' — check the URL and your credentials.")
        create, can_push, reason = False, None, ""

    if not push:
        can_push, reason = False, "--no-push"
    return create, can_push, reason


def execute(plan: Plan) -> str:
    """Do the setup. Returns the name of the main branch."""
    bare = BareRepo(plan.root)

    if plan.create:
        main = plan.main_branch or "main"
        check_free(plan, main)
        ask_details(plan)
        plan.root.mkdir(parents=True, exist_ok=True)
        ui.info("Initialising bare repository.")
        bare.init(main, origin=plan.repo.url)
        initial_commit(bare, main, plan)
        if plan.push:
            ui.info(f"Creating GitHub repo {plan.repo.slug} ({'public' if plan.public else 'private'}).")
            github.create_repo(plan.repo.slug, public=bool(plan.public), description=plan.description or "")
            ui.ok(f"Created https://github.com/{plan.repo.slug}")
        push(bare, main, plan)
    else:
        plan.root.mkdir(parents=True, exist_ok=True)
        ui.info(f"Cloning {plan.repo.url} (bare).")
        bare.clone(plan.repo.url)
        if not bare.branches():
            ui.info("Remote repository is empty.")
            main = plan.main_branch or "main"
            check_free(plan, main)
            ask_details(plan)
            bare.set_default_branch(main)
            initial_commit(bare, main, plan)
            push(bare, main, plan)
        else:
            main = plan.main_branch or bare.default_branch()
            if not bare.has_branch(main):
                raise Abort(f"branch '{main}' not found. Available: {', '.join(bare.branches())}")
            check_free(plan, main)
            ui.info(f"Creating '{main}' worktree.")
            bare.add_worktree(main)

    if plan.dev_branch:
        add_dev(bare, main, plan)
    return main


def check_free(plan: Plan, main: str) -> None:
    """Fail early if worktree names collide (main is only known after cloning)."""
    if plan.dev_branch == main:
        raise Abort(f"main and dev branch are both '{main}'; use --dev-branch or --no-dev.")
    if (plan.root / main).exists():
        raise Abort(f"'{plan.root / main}' already exists.")


def add_dev(bare: BareRepo, main: str, plan: Plan) -> None:
    dev = plan.dev_branch
    if bare.has_branch(dev):
        ui.info(f"Creating '{dev}' worktree (existing branch).")
        bare.add_worktree(dev)
    else:
        ui.info(f"Creating '{dev}' branch from '{main}' and its worktree.")
        bare.add_worktree(dev, new_from=main)
        push(bare, dev, plan)


def push(bare: BareRepo, branch: str, plan: Plan) -> None:
    if plan.can_push is False:
        ui.warn(f"not pushing '{branch}': {plan.no_push_reason}")
        return
    try:
        bare.push(branch)
    except Exception:
        if plan.can_push:  # we expected this to work: it's a real error
            raise
        ui.warn(f"could not push '{branch}' — it exists locally only.")


# --- new repo content -------------------------------------------------------

def ask_details(plan: Plan) -> None:
    """Prompt for whatever wasn't given on the command line."""
    if plan.description is None:
        plan.description = ui.ask("Short project description")

    if plan.license is None:
        plan.license = ask_license() if ui.interactive() else "none"

    if plan.create and plan.push and plan.public is None:
        plan.public = ui.ask("Visibility (private/public)", "private").lower() in ("public", "pub")


def ask_license() -> str:
    print("Available licenses:")
    print_licenses()
    while True:
        key = ui.ask("License key (or 'none')", "mit").lower()
        if key == "none" or key in github.licenses():
            return key
        ui.warn(f"unknown license '{key}'.")


def print_licenses() -> None:
    for key, name in github.licenses().items():
        print(f"  {key:<14} {name}")


def initial_commit(bare: BareRepo, branch: str, plan: Plan) -> None:
    ui.info(f"Creating '{branch}' worktree with initial commit.")
    wt = bare.add_worktree(branch, orphan=True)

    readme = f"# {plan.repo.name}\n"
    if plan.description:
        readme += f"\n{plan.description}\n"
    (wt / "README.md").write_text(readme)

    if plan.license and plan.license != "none":
        (wt / "LICENSE").write_text(render_license(plan.license))

    git.run("git", "add", "-A", cwd=wt)
    git.run("git", "commit", "--quiet", "-m", "Initial commit", cwd=wt)
    ui.ok("Initial commit created.")


def render_license(key: str) -> str:
    year = str(date.today().year)
    name = git.config("user.name") or github.user().get("name") or github.login()
    text = github.license_text(key)
    for placeholder, value in {
        "[year]": year,
        "[yyyy]": year,
        "[fullname]": name,
        "[name of copyright owner]": name,
    }.items():
        text = text.replace(placeholder, value)
    return text.rstrip("\n") + "\n"
