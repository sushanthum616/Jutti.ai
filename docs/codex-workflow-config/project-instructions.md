# Jutti.ai Codex engineering workflow

Luna explores. Sol builds. GPT-6.3 Astra designs, challenges, and approves.
Astra reviews. Sol ships. A review GO does not authorize a merge or live access.

## Agent assignments

| Role | Exact model | Reasoning | Responsibility |
| --- | --- | --- | --- |
| Main engineer / shipper | `gpt-6.2-sol` | high | Plan, implement, integrate, verify and ship |
| explorer | `gpt-6-luna` | medium | Read-only repository/dependency/test discovery |
| researcher | `gpt-6-luna` | medium | Official documentation and compatibility evidence |
| worker | `gpt-6.2-sol` | medium | Bounded implementation with explicit file ownership |
| architect | `gpt-6.3-astra` | high | Design, security, difficult debugging and final review |

- Configurations live in `.codex/config.toml` and `.codex/agents/*.toml`.
  Read `docs/codex-workflow.md` for escalation, review and
  validation. One architect handles design and final review; do not add redundant
  reviewer agents or make Astra the default implementation model.
- Verify the installed catalog and actual role settings before delegation. Never
  invent model availability or silently substitute. A running session may retain
  old role settings; new project defaults do not change its current model.
- Astra XHIGH is for difficult architecture/security/debugging. Its role file
  pins HIGH; an explicit spawn effort cannot be assumed to override that file.
  Use a supported, verified selection as documented. MAX is exceptional after
  XHIGH is insufficient, for unusually complex decisions, or explicit user request.
- Only the PRIMARY Sol engineer may run Git commands or perform GitHub mutations.
  All delegated roles are forbidden from ALL Git operations, including reads,
  and all GitHub mutations, even when a delegated task asks. Supply sanitized
  diffs and repository state to reviewers. These are behavioral rules, not a
  tool-level Git firewall. Child agents inherit parent permissions; do not weaken
  the parent sandbox/approval controls or claim child read-only isolation.
- Primary implementation scope remains backend/, backend-related tests and
  backend-owned database/migration files. Inspect teammate areas for compatibility;
  modifying them requires explicit user authorization. Preserve the RestroPilot /
  Jutti.ai milestones, architecture, feature order and Git workflow.
- Do not spawn every agent for trivial work. Each delegation must contain
  OBJECTIVE, SCOPE, FILES/AREAS TO INSPECT, CONSTRAINTS, EXPECTED OUTPUT,
  DO NOT MODIFY and VALIDATION REQUIRED. Assign disjoint file ownership to writers.
- Preserve current approval, database, privacy and live-provider boundaries.
  Delegation/review grants no additional permissions. Leave
  docs/backend-progress.md and docs/presentations/ untouched unless authorized.

## Risk-based escalation

- LEVEL 1 / normal: small endpoint/component, documentation, straightforward fix
  or test. Explorer if useful, then Sol and relevant checks. No Astra required
  unless a sensitive boundary is touched.
- LEVEL 2 / substantial: new service, significant API/inventory/data workflow or
  cross-layer integration. Explorer, Sol design/implementation, relevant tests,
  Astra final review, then Sol resolves findings. Seek design review where
  architecture/consistency risk exists. Sensitive work is Level 3 regardless of size.
- LEVEL 3 / high risk: auth/authz, restaurant isolation, Cognito, POS, payment facts,
  privacy, credentials, migrations, inventory ledger, idempotency, concurrency,
  transaction boundaries, AWS/deployment or major architecture changes.
  Explorer + official research as needed -> Astra DESIGN -> Sol -> tests ->
  Astra FINAL -> Sol corrections -> tests -> renewed final GO / NO-GO.
- If the same failure returns after a reasonable fix, ask Astra in DEBUG mode
  whether the layer/assumption is wrong before continuing trial-and-error fixes.
- Missing required reviews or unresolved CRITICAL/HIGH findings block completion.
  A material correction or scope change requires relevant revalidation and a fresh
  verdict. Lower-severity residual risks must be reported; GO is scope-specific.
- POS: Researcher verifies official provider docs; Explorer maps current boundaries;
  Astra reviews architecture/security/privacy before Sol builds, and reviews final
  normalization, privacy, replay, failure and idempotency evidence afterward.
  Keep provider schemas at adapters; do not ingest raw provider payloads, credentials,
  customer PII, banking/card data or unnecessary sensitive fields. Research queries
  use sanitized examples. Offline evidence never proves live permissions/freshness.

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
- Only the primary Sol engineer coordinates repository state.
- Explorer, worker, researcher and architect must not run any Git command or
  perform any GitHub mutation. Delegation cannot override this rule.
- Do not commit incomplete or failing work unless explicitly requested.
- Preserve teammates' compatible changes.
- Flag and report conflicts, duplicated functionality or incompatible interfaces
  before changing teammates' work.

## Before committing

1. Run relevant tests.
2. For substantial work, invoke the Astra final review. High-risk work also
   requires Astra design review before implementation. Repeated failures require
   a DEBUG review after a reasonable fix fails again.
3. Inspect git status.
4. Inspect the diff.
5. Ensure only task-related files are included.
6. Exclude secrets, environment files and unrelated generated files.

## When a task is complete

After relevant tests pass, required Astra reviews are complete with GO and no unresolved CRITICAL/HIGH
findings, and
git status and diff have been inspected, the primary Sol engineer:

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
