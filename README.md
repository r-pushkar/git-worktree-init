# git-worktree-init

Set up a bare git repo with `main`/`dev` worktrees, linked to GitHub.

```
DIR/
├── .bare/   bare git repository
├── .git     "gitdir: ./.bare"
├── main/    worktree
└── dev/     worktree
```

## Usage

```sh
uv run git-worktree-init --help          # from this directory
uv tool install .                        # or install it as a tool
```

```sh
git-worktree-init myproj                 # new repo <you>/myproj (prompts for details)
git-worktree-init --repo cli/cli         # clone someone else's repo into ./cli
git-worktree-init -r https://gitlab.com/group/project.git
```

Requires `git`, and an authenticated `gh` for anything on GitHub.

## Layout

| Module | Purpose |
|---|---|
| `cli.py` | argument parsing, plan → confirm → execute → summary |
| `bootstrap.py` | the setup steps |
| `repo.py` | parsing `owner/name`, GitHub URLs, other git URLs |
| `git.py` | running commands, `BareRepo` helper |
| `github.py` | `gh` wrappers |
| `ui.py` | output and prompts |
