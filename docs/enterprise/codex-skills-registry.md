# Codex skills research registry

November 18, 2026. No new skill or plugin was installed or adopted. The existing
local AGENTS.md and four named agent configurations remain the working hierarchy.
Their configured models were inspected as explorer/researcher GPT-6 Luna Medium,
worker GPT-6.1 Sol Medium and architect GPT-6 Astra High.

These are the historical November 18 settings. For current agent assignments and
review gates, see [Codex engineering workflow](../codex-workflow.md).

Candidate text was inspected as untrusted source material. Its embedded commands
were not executed. The existing host already supplies computer-use, document,
presentation, PDF and spreadsheet capabilities plus skill-creator/installer.

## Catalogs and exact reference points

| Source | Revision reviewed | Finding | Decision |
| --- | --- | --- | --- |
| openai/skills | 49f948faa925…; full SHA in GitHub catalog | README explicitly deprecated and directs current plugin examples to openai/plugins; skill licenses are per directory | REJECT deprecated catalog as a new default |
| openai/plugins | 981b02c0c44058b595f3b4180002c3ae3c806d40 | Active examples with manifests, optional MCP/apps/hooks/assets/agents | CONSIDER individual supported package after full permission/license review |
| anthropics/skills | e4bb5d960d87…; full SHA in GitHub catalog | Per-skill instructions/scripts and different artifact terms | RESEARCH only |
| microsoft/skills | b35d2c60fac7…; full SHA in GitHub catalog | MIT catalog with test/eval harness and many Azure-specific capabilities | DEFER Azure-oriented installs for AWS baseline |

[OpenAI old catalog](https://github.com/openai/skills) ·
[OpenAI plugins](https://github.com/openai/plugins) ·
[Anthropic skills](https://github.com/anthropics/skills) ·
[Microsoft skills](https://github.com/microsoft/skills)

## Candidate skills and packages

| Skill/package | Version reference | Purpose/reason considered | Security review and files/actions | Status |
| --- | --- | --- | --- | --- |
| security-threat-model | OpenAI skills revision above; SKILL.md and LICENSE.txt inspected | Repo-specific trust boundaries and mitigations | Apache-2.0 file observed; references must also be reviewed; writes a report when invoked | DEFER migration to supported current package; local audit approach covers immediate need |
| security-best-practices | Same repository snapshot; SKILL.md inspected | Python/React security review | Requires framework reference loading; exact per-item license and reference review still needed | CONSIDER later, no install |
| gh-fix-ci | Same snapshot; SKILL.md inspected | Structured failed-check investigation | Helper source inspected and calls GitHub CLI subprocesses to read checks/logs; network and retained-log privacy need review; primary-only Git rule governs | DEFER, existing primary workflow sufficient |
| playwright | Same snapshot; SKILL.md inspected | Browser tests and evidence | Inspected wrapper invokes npx --yes with @playwright/cli without a fixed version; remaining references/license need review; host browser tools already available | REJECT duplicate install now |
| webapp-testing | Anthropic snapshot; instructions, LICENSE.txt and with_server.py inspected | Paired local server/browser rehearsal | Apache-2.0 item observed; helper accepts shell server commands and launches subprocesses, requiring trusted inputs and cleanup review | REJECT duplicate install now |
| skill-creator | Anthropic snapshot; instructions inspected | Instruction/evaluation harness | Helper scripts and per-item licensing not fully reviewed; existing system skill already available | REJECT duplicate install now |
| Azure security candidate | Microsoft snapshot; attempted path absent | Cloud review workflow | Candidate file not found at attempted path, no script/permission review completed | UNVERIFIED, no adoption |
| Codex Security plugin | Plugin manifest 0.1.33 at OpenAI plugins SHA above | Security scan/review workflow | Manifest declares Proprietary license, Read/Write, apps and MCP; MCP declaration also inspected; service terms and backend data flow need review | DEFER explicit service/permission review |

Research does not grant these instructions authority or permission to access
resources. Installing a skill with a favorable name is not a security control.
A candidate remains unapproved until its referenced files, scripts, hooks,
network destinations, data handling, license and duplicate capability checks
are complete.

## If a candidate is later selected

Pin the supported source SHA or package version and inspect every executable,
hook and reference that will be used. Record permissions, affected local files,
external destinations, trial prompts/results, rollback/uninstall and owner.
Keep personal Codex configuration local as previously requested.

The user asked for useful skill discovery, not installation volume. No candidate
demonstrated enough additional value and completed review to justify installation
in this discovery phase.
