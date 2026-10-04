# RestroPilot Codex backend workflow

- Use GPT-6.1 Sol High as the primary backend engineer. The primary agent owns
  planning, implementation decisions, integration and final verification.
- Delegate useful code exploration to explorer (GPT-6 Luna Medium).
- Delegate bounded implementation to worker (GPT-6.1 Sol Medium) where useful.
- Delegate narrow official-documentation research to researcher (GPT-6 Luna Medium).
- Call architect (GPT-6 Astra High) before committing to a large architectural
  plan ("Is this the right approach?"), when the same failure returns after a
  reasonable fix ("Are we investigating the wrong layer or assumption?"), and
  before declaring a substantial task complete ("What did we miss?").
- The architect reviews and recommends corrections; the primary agent implements.
- Use the named agent configurations and verify their model and reasoning settings.
  If a role or requested model is unavailable, report it; do not silently substitute.
- Do not spawn every agent for trivial tasks. Give each worker a bounded task and
  explicit file ownership; never let multiple writing agents edit the same files
  concurrently.
- Primary implementation scope is backend/, backend-related tests and backend-owned
  database/migration files. Other areas may be inspected for interface compatibility;
  modifying teammates' work requires explicit user authorization.
- Preserve the existing RestroPilot milestones, architecture, feature order and
  Git workflow. Read the relevant project guidance and inspect current code first;
  report conflicting or stale guidance rather than silently rewriting the plan.
- Git/GitHub synchronization is part of normal backend development.
- Only the PRIMARY GPT-6.1 Sol High agent may perform Git operations or GitHub
  mutations. Explorer, worker, researcher and architect must not run Git
  commands or perform GitHub mutations, even when delegated by the primary agent.
- Preserve current sandbox, approval and database boundaries. Agent delegation
  does not grant new permissions. Leave docs/backend-progress.md and
  docs/presentations/ untouched unless the user explicitly authorizes changes.

## Before starting a new backend task

1. Inspect the current branch and working tree.
2. Do not discard or overwrite uncommitted work.
3. If the previous feature is complete and safely committed and pushed:
   - Switch to main.
   - Pull latest origin/main.
4. Inspect teammates' newly merged work before continuing.
5. Flag conflicts, duplicated work or architectural inconsistencies.
6. Create a descriptive task-specific feature branch.

Examples:

- feature/order-cancellation
- feature/inventory-write-api
- fix/order-completion-idempotency
- docs/order-cancellation-design

## During implementation

- Subagents may inspect or edit according to their assigned permissions.
- Only the primary Sol High agent coordinates repository state.
- Explorer, worker, researcher and architect must not perform Git operations.
- Do not commit incomplete or failing work unless explicitly requested.
- Preserve teammates' compatible changes.
- Flag and report conflicts, duplicated functionality or incompatible interfaces
  before changing teammates' work.

## Before committing

1. Run relevant tests.
2. If the task is substantial, invoke the Astra architect final review.
3. Inspect git status.
4. Inspect the diff.
5. Ensure only task-related files are included.
6. Exclude secrets, environment files and unrelated generated files.

## When a task is complete

After relevant tests pass, substantial-task architect review is complete, and
git status and diff have been inspected, the primary Sol High agent:

- Stages only task-related files.
- Creates a clear conventional commit.
- Pushes the current feature branch to origin.

Examples:

- feat: implement order cancellation
- fix: preserve inventory on cancellation retry
- docs: define order cancellation contract
- test: add cancellation concurrency coverage

## After pushing

Report:

- Branch name.
- Commit hash.
- Commit message.
- Files committed.
- Tests run.
- Remote branch pushed.

Do not automatically perform any of the following unless the user explicitly
authorizes it:

- Merge the PR.
- Force push.
- Rewrite history.
- Delete local or remote branches.
- Reset teammates' work.

## After a PR is merged

When continuing work after a merged PR:

1. Switch to main.
2. Pull origin main.
3. Review newly merged teammate changes.
4. Create the next feature branch from updated main.
