# RestroPilot repository instructions

These instructions apply to all work in this repository. Preserve existing
instructions when updating this file.

## Branch workflow

Before editing files for a new feature, milestone, or focused task:

1. Inspect the current branch and working-tree status, including relevant
   untracked files. Check recent commits and upstream state when needed to
   understand what work is already present.
2. Decide whether the task continues the current unit of work. If an appropriate
   feature branch is already active and its pull request has not been merged,
   continue on that branch. Otherwise, create a suitably named feature branch
   for the new unit of work, following the repository's existing `feature/...`
   convention. Do not invent an issue number or create an issue just to name a
   branch.
3. Verify the active branch and tell the user its name **before editing files**.
   This is a status confirmation, not an approval gate; do not pause for approval.
4. Never begin implementation directly on `main`. Apply the same branch discipline
   to tests, fixes, configuration, and documentation changes.

Use one branch for all related implementation, fixes, tests, and documentation
within a feature or task. A new prompt or small follow-up step is not, by itself,
a reason to create another branch. Start a new branch when beginning a genuinely
new unit of work or follow-up work after the previous branch's PR has merged.

## Synchronization, commits, and pull requests

- Fetch or synchronize with `main` when needed, such as before starting a new
  branch or preparing a PR. Inspect local changes first and preserve them.
  Do not pull, commit, or push mechanically after every prompt or small step.
- Review the actual files and diff being committed, including untracked files.
  Exclude secrets, private environment files, dependencies, caches, generated
  build output, and local test reports. Safe example environment files and
  dependency lockfiles may be committed. Leave excluded local files intact.
- Make focused commits at meaningful checkpoints. Run checks appropriate to the
  changed behavior and repository requirements; report failures, skipped checks,
  and unverified behavior honestly. Do not claim mocked tests prove a live
  backend/database integration.
- Once the agreed unit of work is complete and relevant checks pass, push its
  feature branch and open or update the branch's PR against `main`. Describe the
  resulting behavior, validation, and remaining tasks. Use a draft PR when review
  or integration work remains, and make unfinished work explicit.
- Do not merge a PR, force-push, or rewrite shared history without the user's
  explicit instruction. Never push feature work directly to `main`.

## Recovering work accidentally started on main

Inspect instructions, the working tree, branches, remotes, and recent commits;
fetch the latest remote state before classifying the work. Preserve all current
work, including relevant untracked files, before changing branch pointers or
restoring `main`.

- **Uncommitted changes:** Create or select an appropriate feature branch and
  carry the changes onto it. If switching could conflict with local files, first
  make a recoverable backup or stash that includes relevant untracked files, and
  verify restoration afterward. Do not discard changes to make a switch succeed.
- **Commits only on local main:** Preserve those commits on a feature branch
  before restoring local `main` to `origin/main`. Preserve any additional
  uncommitted work as well, and verify the feature branch retains it.
- **Commits already on origin/main:** Explain what was published. Do not rewrite
  shared history or force-push. Use a feature branch for remaining work and ask
  before reverting any shared commits.

Avoid destructive cleanup. Do not use `git reset --hard`, `git clean`, forced
checkout, or similar operations to discard work or merely make the tree look
clean. After recovery, report the active branch, what was preserved, the state of
local and remote `main`, what was committed/pushed, and the PR link when applicable.
