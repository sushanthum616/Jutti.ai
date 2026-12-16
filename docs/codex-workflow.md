# Codex engineering workflow

Luna explores. Sol builds. GPT-6.3 Astra designs, challenges, and approves.
Astra reviews. Sol ships.

This changes agent workflow only. Existing product milestones, ownership,
POS phase gates, database permissions and deployment approvals still apply.
Local `AGENTS.md` is the repository entry point. The sanitized
[project instruction template](codex-workflow-config/project-instructions.md)
and [architect review prompt](codex-workflow-config/agents/architect.toml)
are tracked for team review; the live copies remain local.
See the [dated validation report](codex-workflow-validation.md) for actual checks,
dry-run observations and installation limitations.

## Roles and model selection

| Agent | Exact configured model | Effort | Use |
| --- | --- | --- | --- |
| Primary / shipper | `gpt-6.2-sol` | high | Plan, implementation, integration, tests, Git and delivery |
| explorer | `gpt-6-luna` | medium | Read-only code paths, dependencies, affected modules and tests |
| researcher | `gpt-6-luna` | medium | Official docs, API/version compatibility and provider facts |
| worker | `gpt-6.2-sol` | medium | An isolated implementation task and its tests |
| architect | `gpt-6.3-astra` | high | Design, security, difficult debugging and final review |

Keep one architect for both design and review. Do not route every fix through
Astra or replace Luna/Sol with Astra. Main owns decisions and ships the corrections.
Backend ownership remains the default; frontend and other teammate changes need
explicit authorization. Model settings do not expand anyone's task scope.

Verified December 15, 2026: the installed catalog exposes all three identifiers.
Astra supports low/medium/high/xhigh/max/ultra/persistent; Sol supports
low/medium/high/xhigh/max/ultra; Luna supports low/medium/high/xhigh/max. These are
availability facts, not permission to use every effort. Keep configured defaults
above. The catalog also contains prior-generation models; availability can change.

Before using a different environment, inspect its catalog (`codex debug models`
or the host's model-list tool). Report unavailable models and the difference;
never silently substitute. Prefer a supported Sol for coding. The previous
baseline was main/worker GPT-6.1 Sol, Luna Medium, and architect GPT-6 Astra High.
Historical project reviews retain their original dates and model labels.

## Risk and review sequence

| Level | Examples | Sequence |
| --- | --- | --- |
| 1 / normal | Documentation, small component/endpoint, obvious fix, focused test | Explorer only if useful -> Sol -> relevant checks |
| 2 / substantial | New service, significant API/inventory/data workflow, complex integration | Explorer -> Sol design/implementation -> tests -> Astra final -> Sol corrections |
| 3 / high risk | Auth/authz, tenant isolation, Cognito, POS, payment facts, privacy/secrets, migrations, ledger, concurrency/idempotency/transactions, AWS or production deployment | Explorer + research as needed -> Astra DESIGN -> Sol -> tests -> Astra FINAL -> corrections -> tests -> renewed verdict |

A sensitive boundary makes even a small change Level 3. At Level 2 ask Astra
before building when design/consistency risk exists, and preserve final review
for substantial tasks. If a reasonable fix fails again, use Astra DEBUG to
challenge the assumed layer and propose the next bounded investigation.
Do not wait for a third or fourth speculative fix before reconsidering assumptions.

Astra defaults to HIGH. Escalate to XHIGH only for difficult architecture,
security or debugging. MAX is exceptional when XHIGH is insufficient, the decision
is unusually complex, or the user explicitly requests it. Do not default to MAX,
Ultra or Persistent. Simple edits and routine tests do not need Astra review.

### Selecting an escalation correctly

A named role's explicit model/effort can take precedence over spawn arguments.
Because `architect.toml` pins HIGH, do not assume `architect` plus `xhigh` changes
its effort. If the host supports explicit model overrides, use a one-off `default`
agent with `gpt-6.3-astra`, `xhigh`, the complete architect developer instructions
and the bounded task envelope below; verify the returned settings before work.
Use this only for that escalation, not as a second permanent reviewer role.
If the host cannot verify the selection, report it and use a fresh supported
session/configuration rather than claiming escalation happened.

## Delegation envelope

Every delegated task includes these fields:

```text
OBJECTIVE: One concrete outcome, with DESIGN / DEBUG / FINAL mode if reviewing.
SCOPE: Approved behavior and boundaries; risk level.
FILES/AREAS TO INSPECT: Exact paths and symbols; sanitized diff supplied by primary.
CONSTRAINTS: Selected model/effort, no Git commands/GitHub mutations, permissions.
EXPECTED OUTPUT: Concise structured evidence, findings or owned file changes.
DO NOT MODIFY: Excluded paths/state; say all files for read-only roles.
VALIDATION REQUIRED: Exact tests/evidence required and known unavailable checks.
```

Give each worker disjoint file ownership. Primary resolves incompatible proposals
and integrates output. Do not ask multiple agents to redesign the same workflow
independently. Use researcher for official evidence, not implementation. Do not
send private payloads/identifiers or credentials in research/search queries.
Provide library/API versions and sanitized examples, and report evidence gaps.

## Astra review contract

The canonical prompt in `architect.toml` defines three modes:

- DESIGN: trust boundaries, proposed behavior, assumptions, failure/rollback plan
  and test plan before implementation.
- DEBUG: observed facts vs hypotheses, wrong-layer assumptions and bounded checks.
- FINAL: actual files, sanitized diff, test results, resolved design findings and
  new regressions. Primary supplies repository state because subagents cannot Git.

Inspect isolation, auth/authz, privacy/secrets, provider-data leakage, API contracts,
transaction ownership, partial commits, races, duplicates, replay/idempotency,
stale state, migrations, rollback, hidden coupling and production failures.

Findings use CRITICAL / HIGH / MEDIUM / LOW / INFORMATIONAL. Each needs path and
symbol/line, trigger, impact, evidence and a bounded correction/test. Separate
confirmed problems from hypotheses. Return scope/mode, findings, validation gaps,
residual risks and GO / NO-GO. Missing required evidence/reviews or unresolved
CRITICAL/HIGH findings prevent GO and completion. Report lower residual risks.
Material fixes or scope changes require relevant tests and a renewed verdict.
GO covers the reviewed revision/scope only; it does not authorize merge, live
provider access, credential handling, migration, account activation or deployment.

## POS workflow

1. Researcher checks official provider/API/version documentation using sanitized
   questions; identify uncertain permissions, completeness and revision semantics.
2. Explorer maps the existing provider-neutral contracts, adapters and consumers.
3. Astra DESIGN reviews security, privacy, normalized allowlists, tenant binding,
   identity/revisions, replay, transaction/effect boundaries and failure recovery.
4. Sol implements only the approved phase and bounded behavior.
5. Tests cover normalization, prohibited fields, privacy, replay, failures,
   idempotency and relevant transaction/tenant boundaries.
6. Astra FINAL checks actual boundary evidence; Sol resolves findings and retests,
   then obtains a renewed verdict where fixes are material.

Keep provider-specific schemas at adapters. Never allow raw provider payloads,
credentials, customer PII, banking/card information or unnecessary sensitive
fields into Jutti.ai operational data. Offline fixtures or schema metadata do not
establish effective permission, merchant/restaurant identity, completeness or
freshness. Live calls, database effects, synchronization and subsequent phases
still require their separate existing approvals. This workflow upgrade enables
none of those product behaviors.

## Git, permissions and enforcement limits

Only the primary runs any Git command or performs any GitHub mutation. This
includes status/log/diff as well as branches, stage/commit/push, merge/rebase/reset
and history edits. All four child prompts prohibit them even when a delegated
request asks. The old worker exception for user-requested Git was removed.
Primary supplies sanitized diffs and test evidence and checks final status.

The read-only roles prohibit edits and database changes; the worker writes only
owned authorized files. These are model instructions, not an independently
sandboxed Git firewall. Child agents inherit parent permissions. Current custom
agent files cannot override sandbox/approval settings; the prior child
`sandbox_mode = "read-only"` entries were ineffective and removed. Parent
`approvals_reviewer = "auto_review"` is preserved; no parent permission controls,
access or tool restrictions are loosened by this change.

Do not claim a hostile subagent is technically unable to execute Git. Hard
per-agent Git/process/connector denial would require host enforcement covering
shells and all equivalent tools, separately designed and tested. Do not install
partial wrappers, disable primary Git, or change global security settings here.

Before work inspect branch/status, preserve uncommitted changes, update main after
completed merged work, review teammate changes and create a descriptive branch.
Before commit run relevant checks, required reviews, inspect diff/status and stage
only task files. Follow the existing authorized commit/push workflow. Exclude
secrets, environments and unrelated artifacts. Never merge without explicit user
approval, force push, rewrite history, reset teammate work or delete branches
without separate authorization. Delegating cannot grant those permissions.

## Configuration and verification

### Local configuration and team templates

This repository locally excludes `AGENTS.md` and `.codex/` through Git info/exclude.
Preserve those exclusions. The tracked `docs/codex-workflow-config/` directory
contains only sanitized reusable templates: `config.toml`, four `agents/*.toml`
files and `project-instructions.md` (install as root `AGENTS.md`). Paths in the
project instructions are repository-relative. Do not publish global/personal
configuration or force-add excluded settings. Fresh clones do not inherit local
`info/exclude`: before copying templates, the primary must confirm local exclusions
for `AGENTS.md` and `.codex/` and inspect status so personal settings are not
accidentally staged. Do not change team-wide ignore rules as part of adoption.

To adopt in another checkout, compare the templates with its local files, preserve
existing permission controls and unrelated instructions, and apply only the
reviewed settings. Never overwrite customized files blindly. Validate the named
roles in a fresh trusted session afterward; no automatic installer is added.

Standalone `.codex/agents/*.toml` files define each named role. The root
`.codex/config.toml` selects the primary model/effort and preserves auto-review.
No global user config, new permanent role, model alias, provider endpoint or
application runtime is added. Project config applies in a trusted checkout;
managed policy and current-session overrides can take precedence.

Practical checks for an installed client:

1. Parse all five TOML files and verify required fields, unique role names,
   exact model/effort mapping and referenced documentation links.
2. Inspect the installed catalog for every model and supported effort. The
   catalog is evidence for this installation, not a permanent availability promise.
3. Use the installed CLI's strict configuration/startup validation. For the
   inspected `codex-cli 0.178.0-alpha.5`, `codex --strict-config -C <checkout>
   app-server --print-startup-config` is supported. Filter outputs; do not publish
   user config, credentials or environment values.
4. Start a fresh trusted session to verify role discovery and actual model/effort.
   A current chat's tool roster can retain previous role settings. A successful
   TOML parse or explicit `default` model override alone does not prove named-role
   reload. Do not change the original dirty checkout to make a test pass.
5. Harmless dry run: Luna inspects order completion files and returns transaction/
   idempotency risks; Astra reviews those findings. No Git, writes, database calls
   or provider calls. Verify worktree changes remain workflow-only.

No application test suite or migration execution is needed for this configuration
change. Record actual checks and limitations in the delivery report; never label
an unavailable check as passed. CLI startup warnings about temp/PATH cleanup are
separate from model inference or configuration validation.

## Official references

Inspected December 15, 2026; installed CLI behavior takes precedence if it differs.

- [Subagents and standalone role files](https://developers.openai.com/codex/subagents/)
- [Configuration reference](https://developers.openai.com/codex/config-reference/)

This document describes workflow configuration. It is not a security certification
or proof that the application is ready for production.
