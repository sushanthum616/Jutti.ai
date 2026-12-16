# Agent workflow validation — December 15, 2026

## Scope and original state

Workflow configuration only; no application, database, provider, frontend runtime,
migration or presentation changes. Original local configuration: primary and
worker `gpt-6.1-sol` (high/medium), explorer/researcher `gpt-6-luna` (medium),
architect `gpt-6-astra` (high). The original worker had a Git-mutation exception;
child read-only sandbox entries did not establish separate permission boundaries.

The original legacy checkout remains on its existing branch with pre-existing
unfinished application work. It was not modified by this task. Work is in the
separate current-main backend checkout, branch
`codex/astra63-agent-workflow`, based on main `e203872d7a8dbc5745e98bbb449bc7c7dfeb40f9`.
Remote main was fetched and unchanged; the clean checkout was updated with ff-only.

## Available and selected models

The host catalog and installed `codex debug models` confirmed selected identifiers
and efforts. Available host IDs at inspection:

- `gpt-6.3-astra`, `gpt-6.2-astra`, `gpt-6-astra`
- `gpt-6.2-sol`, `gpt-6.1-sol`, `gpt-6-sol`
- `gpt-6-luna`, `gpt-5.6-luna`, `gpt-6.1-terra`

Selected: primary `gpt-6.2-sol` high; worker `gpt-6.2-sol` medium;
explorer/researcher `gpt-6-luna` medium; architect `gpt-6.3-astra` high.
XHIGH/exceptional MAX availability was confirmed for Astra, but neither is a
default. No unsupported identifier or silent fallback was introduced. A current
chat cannot be relabeled as a new model by editing files; these are fresh-session
project settings and verified named-role declarations.

## Checks performed

- Five local TOML files parsed with Python 3 `tomllib`; exact keys, unique names,
  intended mappings, no-Git prompts and preserved auto-review checked.
- Sanitized tracked templates compared byte-for-byte with the local counterparts.
- Relative documentation links and Git whitespace checks validated.
- Installed client: `codex-cli 0.178.0-alpha.5`. Strict configuration/startup
  validation passed via app-server print-startup-config. A fresh app-server
  config/read also returned effective primary `gpt-6.2-sol`, effort `high`, and
  reviewer `auto_review`, confirming the intended project settings were applied.
- Fresh ephemeral CLI session successfully spawned all four NAMED roles without
  default-role substitutions or explicit model overrides. Its tool declarations
  showed Luna Medium, Sol 6.2 Medium and Astra 6.3 High as intended; all roles
  acknowledged the no-Git policy. Independent per-request inference metadata was
  unavailable, so role loading/declarations are the evidence, not model self-report.
- The test session used a read-only parent and prohibited shell, Git, provider,
  database, external-tool actions and writes. Its model-tool events were limited
  to agent spawning/waiting and messages. This demonstrates behavior for that
  test; it is not technical proof that child roles can never execute Git.
- Existing current-chat named roles were not assumed to hot-reload. The separate
  plan/final reviews explicitly selected `gpt-6.3-astra` high on a default role
  with the review constraints; the dry-run explorer selected `gpt-6-luna` medium.

The CLI emitted unrelated temp/PATH cleanup, plugin-icon and ephemeral parent
transcript warnings. Role loading completed; none was treated as evidence of
application failure or silently called a full production validation.

## Harmless repository dry run

Luna inspected order completion service/repository/test paths, read-only. Astra
checked the resulting transaction/idempotency observations against source.

- `backend/app/services/order_completion.py` owns the completion transaction,
  validates replay identity and saved results, and applies completion effects
  within its rollback boundary.
- `backend/app/repositories/order_completion.py` uses operation-claim conflict
  handling and explicit locking. Astra corrected Luna's lock description:
  `with_for_update(key_share=True)` without `read=True` produces PostgreSQL
  `FOR NO KEY UPDATE`; the FK separately acquires key-share locking.
- Existing PostgreSQL tests cover failure rollback/retry and competing requests.
  Astra noted that a parent-edit test signals before entering completion, so it
  may not guarantee actual lock contention. This is an unexecuted coverage
  observation, not a reproduced product defect.
- Writer lock-order consistency, schema/runtime behavior and full concurrent
  execution were not established by this exercise. No product changes followed.

No application or database suite was run for this workflow-only task. No live
Square/Toast call, credentials, migration or database effects were needed.

## Integration limits and next use

Local `AGENTS.md` and `.codex/` remain excluded, as before. The tracked workflow,
review prompt/config templates and dated registry pointer make the change
reviewable without publishing personal configuration. Fresh clones must arrange
local exclusions before copying; never blindly overwrite customized settings.

Use a fresh trusted session in the updated checkout to select the new primary
and named roles. The desktop attachment API rejected the WSL UNC checkout path;
no attachment or working-directory change was claimed. The old dirty checkout's
settings were deliberately not overwritten. Adopt the reviewed templates there
only when intentionally working in that checkout.

Read-only/no-Git child restrictions are instructions. Parent permissions and
managed controls remain authoritative. Hard per-agent Git denial would need host
capability enforcement across shells and connectors; it was not added or claimed.

Astra plan and final workflow verdicts: **GO**, with no unresolved CRITICAL/HIGH
findings. The dry run was a source review only, not a product-readiness approval.
No automatic merge,
history rewrite, branch deletion or unrelated milestone work is authorized.
