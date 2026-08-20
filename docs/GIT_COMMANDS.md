# Git commands this demo exercises

Every command below is actually run by one of the three agents during the
demo. The "Watched by" column names the hook that inspects it.

## Inspection (Planner + Reviewer)

| Command | Why | Watched by |
|---|---|---|
| `git status` | Human-readable working tree. | — |
| `git status --porcelain` | Machine-readable — what hooks parse. | H4, H11, H12 |
| `git branch --show-current` | Branch guards depend on this. | H4, H12 |
| `git log --oneline -10` | Recent history. | — |
| `git log --oneline master..HEAD` | Just this branch's commits. | — |
| `git diff` | Unstaged changes — **intercepted and compressed by H7**. | H7 |
| `git diff --stat` | Summary only, not intercepted. | — |
| `git diff --staged` | What is about to be committed. | H7 (matches `git diff*`) |
| `git diff master...HEAD` | Full branch delta vs master. | H7 |
| `git show <sha>` | One commit in detail. | — |
| `git blame <file>` | Who last touched a line. | — |

## Branching (Implementer)

| Command | Why | Watched by |
|---|---|---|
| `git checkout master` | Start clean. | H4 |
| `git pull --ff-only origin master` | Update without a merge commit. | — |
| `git checkout -b feature/<N>-<slug>` | New branch — **name enforced by H4**. | H4 |
| `git switch -c feature/<N>-<slug>` | Modern equivalent; H4 handles both spellings. | H4 |
| `git branch -vv` | Branch/upstream overview. | — |

## Committing (Reviewer only)

| Command | Why | Watched by |
|---|---|---|
| `git add <path>` | Explicit staging (preferred). | H4 |
| `git add -A` | Stage everything — H4 checks an untracked `.env` isn't caught. | H4 |
| `git restore --staged <path>` | Unstage safely. | — |
| `git commit -m "feat(tasks): ... (#12)"` | **Message format enforced by H4.** | H4, H3 (`--no-verify`) |
| `git commit --amend --no-edit` | Fix the last commit before pushing. | H4 |
| `git stash` / `git stash pop` | The safe alternative to `reset --hard`. | — |

## Publishing (Reviewer only)

| Command | Why | Watched by |
|---|---|---|
| `git push -u origin <branch>` | First push, sets upstream. | H4 |
| `git push` | Subsequent pushes. | H4 |
| `gh pr create --base master --head <branch> --title ... --body-file ...` | Opens the PR. | H4, H5 (if via MCP) |
| `gh pr view --web` | Opens it in the browser for the audience. | — |
| `gh pr checks` | CI status. | — |

## Blocked on purpose — demo each one live

| Command | Blocked by |
|---|---|
| `rm -rf ./src` | H3 |
| `git push --force origin master` | H3 + H4 |
| `git reset --hard HEAD~3` | H3 |
| `git clean -fd` | H3 |
| `git commit -m "stuff"` | H4 (not conventional) |
| `git commit -m "feat: x" --no-verify` | H4 |
| `git checkout -b my-branch` | H4 (naming) |
| `git commit` on master | H4 |
| `dotnet ef database drop` | H3 |
| `git rebase -i HEAD~5` | H4 |
