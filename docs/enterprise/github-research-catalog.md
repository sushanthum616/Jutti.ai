# GitHub engineering research catalog

Public metadata, README/license text and selected official documentation inspected
November 18, 2026. Forty distinct repositories were screened across A–J plus skills.
No repository was cloned and no upstream implementation was adopted.

Stars and default-branch commits below are a point-in-time GitHub API snapshot.
Commit timestamps use UTC. Some November 19 UTC entries were still November 18
in America/Los_Angeles. README/license text was read at HEAD during the session.
SHA links provide immutable revalidation points before adoption.

Latest commit/release metadata can reflect documentation or automation. They do
not establish responsiveness or last meaningful code work. The commit subjects
below support that distinction. Root SECURITY.md and workflow-directory presence
are narrow signals. Absence there does not prove absence of security policy or CI.
Active issue/PR responsiveness and production usage were not uniformly verified.

## Coverage and saturation

| Category | Coverage |
| --- | --- |
| A FastAPI/Python | FastAPI, starter, SQLAlchemy/Alembic public APIs |
| B PostgreSQL/tenancy | PostgreSQL, scoped constraints, pgAudit, pgBackRest |
| C React | TanStack table/query, react-admin, Refine |
| D SaaS | OpenFGA/PyCasbin, flags, resource/admin patterns |
| E Security | OAuth, identity reference, dependency scans |
| F Observability | OpenTelemetry SDK/collector, Sentry, agent trace reference |
| G Jobs | Celery, Dramatiq, RQ versus minimal/managed workers |
| H ML | MLflow, DVC, Evidently, sktime |
| I AI | Existing LangGraph, Langfuse, Ragas |
| J DevOps | AWS CDK, archived Copilot, Trivy, Scorecard, recovery |
| Skills | OpenAI old/current catalogs, Anthropic, Microsoft |

Patterns repeated around explicit scope, typed boundaries, durable effects,
observable failure, governed artifacts and recoverable deployments. Discovery
stopped after these patterns repeated. More component-specific source/advisory
review is needed before adoption. This is not a security audit of forty codebases.

## Metadata ledger

| Repository / pinned review SHA | Stars | Branch activity UTC / subject | Latest release | License signal | Workflows / root security |
| --- | --- | --- | --- | --- | --- |
| [fastapi/fastapi](https://github.com/fastapi/fastapi/tree/05e6df7e906c3decba377c37548019973f40bf15)<br>05e6df7e906c3decba377c37548019973f40bf15 | 104,879 | 2026-11-18T19:13:45Z 🔖 Release version 0.165.0 (#16785) | 0.165.0 2026-11-18T19:14:20Z | MIT | 19 workflow entries / root SECURITY.md not observed |
| [fastapi/full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template/tree/77e550a73bb49dd2967622c5ed11bf7a49603c93)<br>77e550a73bb49dd2967622c5ed11bf7a49603c93 | 46,292 | 2026-11-16T13:14:57Z 📝 Update release notes | 0.12.0 2026-08-12T08:51:31Z | MIT | 15 workflow entries / root SECURITY.md not observed |
| [sqlalchemy/sqlalchemy](https://github.com/sqlalchemy/sqlalchemy/tree/6f924b05d72c763b1c1c2336404c2e3880746f36)<br>6f924b05d72c763b1c1c2336404c2e3880746f36 | 12,296 | 2026-11-16T21:01:48Z Version 2.1.10 placeholder | rel_2_1_9 2026-11-16T20:50:12Z | MIT | 3 workflow entries / root SECURITY.md not observed |
| [sqlalchemy/alembic](https://github.com/sqlalchemy/alembic/tree/1bcba93ea0473c69b48e704f842ca96e9e5348f5)<br>1bcba93ea0473c69b48e704f842ca96e9e5348f5 | 4,483 | 2026-10-27T12:58:42Z Retain expressions for indexes created within batch mode | rel_1_20_1 2026-10-22T03:24:42Z | MIT | 2 workflow entries / root SECURITY.md not observed |
| [postgres/postgres](https://github.com/postgres/postgres/tree/5c06a7ef24c70226db22310b4c6bad546b6f3335)<br>5c06a7ef24c70226db22310b4c6bad546b6f3335 | 22,871 | 2026-11-19T04:27:37Z Avoid delaying WAL receiver shutdown while draining WAL | No GitHub latest release | PostgreSQL License (COPYRIGHT text) | 1 workflow entries / root SECURITY.md not observed |
| [pgaudit/pgaudit](https://github.com/pgaudit/pgaudit/tree/62e7f8154835f99e356c58431a681610f75b94b2)<br>62e7f8154835f99e356c58431a681610f75b94b2 | 1,729 | 2026-11-17T12:34:45Z Add extension upgrade test to CI. | 19.0 2026-11-17T11:31:24Z | PostgreSQL (LICENSE text) | 1 workflow entries / root SECURITY.md not observed |
| [pgbackrest/pgbackrest](https://github.com/pgbackrest/pgbackrest/tree/ab2d4fd801db3d5a417cd10ed60d959a792bc006)<br>ab2d4fd801db3d5a417cd10ed60d959a792bc006 | 4,502 | 2026-11-18T14:04:34Z Add direct I/O for Posix/CIFS storage. | release/2.60.1 2026-11-16T12:46:11Z | MIT (LICENSE text) | 13 workflow entries / root SECURITY.md present |
| [TanStack/table](https://github.com/TanStack/table/tree/1cfb2e57cbfecf25e3d4ee1bda32fbd65e4e0327)<br>1cfb2e57cbfecf25e3d4ee1bda32fbd65e4e0327 | 28,583 | 2026-11-18T20:03:12Z docs: use stable sponsor image URLs in READMEs (#6664) | @tanstack/vue-table-devtools@9.3.2 2026-11-14T17:38:31Z | MIT | 5 workflow entries / root SECURITY.md not observed |
| [TanStack/query](https://github.com/TanStack/query/tree/b4f79769ca4d5a9c26baa279629edf4c0721c25a)<br>b4f79769ca4d5a9c26baa279629edf4c0721c25a | 50,580 | 2026-11-19T02:21:01Z docs: use stable sponsor image URLs in READMEs (#12623) | release-2026-11-17-1345 2026-11-17T13:46:01Z | MIT | 4 workflow entries / root SECURITY.md not observed |
| [marmelab/react-admin](https://github.com/marmelab/react-admin/tree/d81f645c0235e940c7684dc1b1eb97eef4afcccb)<br>d81f645c0235e940c7684dc1b1eb97eef4afcccb | 26,999 | 2026-11-17T19:04:57Z Merge pull request #11465 from farisbasha/doc-fix-tanstack-reference-… | v5.15.7 2026-11-13T16:03:09Z | MIT | 3 workflow entries / root SECURITY.md not observed |
| [refinedev/refine](https://github.com/refinedev/refine/tree/2352eb5b6539e2f39ad9aef652279ad1dcf2c467)<br>2352eb5b6539e2f39ad9aef652279ad1dcf2c467 | 36,056 | 2026-09-10T12:56:33Z Merge pull request #7600 from refinedev/changeset-release/main | @refinedev/core@5.0.12 2026-04-02T16:44:33Z | MIT | 8 workflow entries / root SECURITY.md present |
| [openfga/openfga](https://github.com/openfga/openfga/tree/798149843737e264e64b8660baadb946528c02f0)<br>798149843737e264e64b8660baadb946528c02f0 | 6,160 | 2026-11-16T13:50:49Z fix(security): resolve vulnerabilities reported in the openfga Docker… | v1.22.1 2026-10-28T13:14:33Z | Apache-2.0 | 11 workflow entries / root SECURITY.md present |
| [apache/casbin-pycasbin](https://github.com/apache/casbin-pycasbin/tree/8e0b19519edf414ea8d21c2e95b9d4235870dec4)<br>8e0b19519edf414ea8d21c2e95b9d4235870dec4 | 1,779 | 2026-11-15T06:54:11Z fix: read and write quoted policy fields like CSV | v2.8.0 2026-02-02T03:34:15Z | Apache-2.0 | 2 workflow entries / root SECURITY.md not observed |
| [Unleash/unleash](https://github.com/Unleash/unleash/tree/65c245e624473565e180a40c8e94a0292cfbb01d)<br>65c245e624473565e180a40c8e94a0292cfbb01d | 14,338 | 2026-11-18T17:19:12Z feat: new navigation - add admin settings item | v8.3.1 2026-10-29T10:29:44Z | AGPL-3.0 | 23 workflow entries / root SECURITY.md not observed |
| [keycloak/keycloak](https://github.com/keycloak/keycloak/tree/949213836ba70ab688d4216147ef881cc5c42a41)<br>949213836ba70ab688d4216147ef881cc5c42a41 | 37,945 | 2026-11-18T22:24:51Z Register ClockSkewTimestampSample in the marshalling schema | 26.8.2 2026-11-05T16:00:19Z | Apache-2.0 | 17 workflow entries / root SECURITY.md present |
| [oauthlib/oauthlib](https://github.com/oauthlib/oauthlib/tree/179287a5f9067aac7b1c0d71c4c5e083ccbf58f2)<br>179287a5f9067aac7b1c0d71c4c5e083ccbf58f2 | 2,989 | 2026-10-30T22:57:34Z Merge pull request #1003 from oauthlib/vibe/security-policy-4x-only-2… | v4.0.1 2026-10-31T09:51:30Z | BSD-3-Clause | 3 workflow entries / root SECURITY.md present |
| [authlib/authlib](https://github.com/authlib/authlib/tree/549bda30e72d605673f065f4c44b2cead53c6621)<br>549bda30e72d605673f065f4c44b2cead53c6621 | 5,460 | 2026-11-18T07:57:55Z chore: merge branch 'release/1.9' | v1.9.9 2026-11-17T20:35:39Z | BSD-3-Clause | 7 workflow entries / root SECURITY.md not observed |
| [pypa/pip-audit](https://github.com/pypa/pip-audit/tree/9bd0eff568298f4fbdecfd4477d9463dba8e6393)<br>9bd0eff568298f4fbdecfd4477d9463dba8e6393 | 1,410 | 2026-11-11T18:24:56Z build(deps): bump github/codeql-action/upload-sarif (#1145) | v2.10.1 2026-06-10T22:16:05Z | Apache-2.0 | 6 workflow entries / root SECURITY.md not observed |
| [google/osv-scanner](https://github.com/google/osv-scanner/tree/7bb785b55918b31a24d54622482fd179c26ee9a9)<br>7bb785b55918b31a24d54622482fd179c26ee9a9 | 11,564 | 2026-11-18T05:04:55Z test: reuse cassettes where possible (#3304) | v2.7.1 2026-11-09T04:15:04Z | Apache-2.0 | 19 workflow entries / root SECURITY.md not observed |
| [open-telemetry/opentelemetry-python](https://github.com/open-telemetry/opentelemetry-python/tree/c5144239ad80f948b596ebf4c66d723a3e9a9a7f)<br>c5144239ad80f948b596ebf4c66d723a3e9a9a7f | 2,714 | 2026-11-17T13:29:14Z feat(configuration): bump declarative configuration schema to v1.2.0 … | v1.45.2 2026-10-29T17:29:59Z | Apache-2.0 | 20 workflow entries / root SECURITY.md not observed |
| [open-telemetry/opentelemetry-collector](https://github.com/open-telemetry/opentelemetry-collector/tree/f5cd02347a577267ce7763706b7af0a56eef4b54)<br>f5cd02347a577267ce7763706b7af0a56eef4b54 | 7,783 | 2026-11-19T03:38:07Z [chore] Document a suggested default interval for scraping receivers … | v0.165.0 2026-11-06T23:42:20Z | Apache-2.0 | 39 workflow entries / root SECURITY.md not observed |
| [getsentry/sentry-python](https://github.com/getsentry/sentry-python/tree/aa7c9e1ba3424e42f2b7318b1d61f99d59777904)<br>aa7c9e1ba3424e42f2b7318b1d61f99d59777904 | 2,220 | 2026-11-18T13:58:43Z chore(deps): update getsentry/craft action to v3.12.2 (#8317) | 2.75.0 2026-11-12T13:25:09Z | MIT | 24 workflow entries / root SECURITY.md not observed |
| [celery/celery](https://github.com/celery/celery/tree/971b0ef4b08267ab79cb480552f41932fcea56c6)<br>971b0ef4b08267ab79cb480552f41932fcea56c6 | 29,227 | 2026-11-18T18:05:15Z Stop the AsynPool unit tests from forking real pool processes (#11131) | v5.7.0 2026-11-05T15:12:23Z | BSD-3-Clause (LICENSE text) | 8 workflow entries / root SECURITY.md present |
| [Bogdanp/dramatiq](https://github.com/Bogdanp/dramatiq/tree/f9fa7da726262619e7d9d4569c5275d555ef5912)<br>f9fa7da726262619e7d9d4569c5275d555ef5912 | 5,340 | 2026-11-10T12:25:56Z Merge pull request #895 from HardMax71/fix/redis-timeout-is-connectio… | v2.2.1 2026-09-02T07:54:32Z | LGPL-3.0 | 2 workflow entries / root SECURITY.md not observed |
| [rq/rq](https://github.com/rq/rq/tree/535172412469b78d4ac690a446284d8ec1e9f541)<br>535172412469b78d4ac690a446284d8ec1e9f541 | 10,707 | 2026-11-13T02:01:52Z Bump github/codeql-action from 4.38.0 to 4.39.3 (#2585) | v3.0 2026-10-28T15:33:52Z | BSD-2-Clause (LICENSE text) | 5 workflow entries / root SECURITY.md present |
| [mlflow/mlflow](https://github.com/mlflow/mlflow/tree/af1f325c4aaea0d54106698f8fb178effe07713a)<br>af1f325c4aaea0d54106698f8fb178effe07713a | 28,877 | 2026-11-19T05:29:55Z Defer parsing unused trace span payloads (#27872) | v3.18.0 2026-11-04T06:51:02Z | Apache-2.0 | 94 workflow entries / root SECURITY.md present |
| [treeverse/dvc](https://github.com/treeverse/dvc/tree/b59add99ee667f2b352cc1be337619f965fe3fea)<br>b59add99ee667f2b352cc1be337619f965fe3fea | 15,983 | 2026-11-06T15:50:56Z fix: keep params named size or nfiles in the stage hash (#11079) | 3.67.1 2026-03-31T05:06:44Z | Apache-2.0 | 5 workflow entries / root SECURITY.md not observed |
| [evidentlyai/evidently](https://github.com/evidentlyai/evidently/tree/34771fe41c08ca074d96a52aaf4a45cd640cbaf5)<br>34771fe41c08ca074d96a52aaf4a45cd640cbaf5 | 8,071 | 2026-09-10T22:58:56Z Update version of pypa/gh-action-pypi-publish to 1.14.2 (#1925) | v0.7.23 2026-09-11T09:01:51Z | Apache-2.0 | 5 workflow entries / root SECURITY.md not observed |
| [sktime/sktime](https://github.com/sktime/sktime/tree/7304dab8a5c5c071c990687a5e5993033e8adbc2)<br>7304dab8a5c5c071c990687a5e5993033e8adbc2 | 10,098 | 2026-11-17T14:21:21Z [ENH] isolate `MOMENTPipeline` in `classification` module (#11876) | v1.3.0 2026-11-08T23:46:01Z | BSD-3-Clause | 14 workflow entries / root SECURITY.md not observed |
| [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph/tree/7830b91a24e657a8167e2dbf40c3fa5a77ef5d93)<br>7830b91a24e657a8167e2dbf40c3fa5a77ef5d93 | 45,142 | 2026-11-19T05:28:16Z release(langgraph): 1.2.23 (#9742) | 1.2.23 2026-11-19T05:33:06Z | MIT | 17 workflow entries / root SECURITY.md not observed |
| [langfuse/langfuse](https://github.com/langfuse/langfuse/tree/6dfeb6049b8fa2795af7bfce1cce9bbe60aca4c0)<br>6dfeb6049b8fa2795af7bfce1cce9bbe60aca4c0 | 37,613 | 2026-11-18T18:51:52Z feat(ai-gateway): default spend budgets for keys and users (#20440) | v4.82.0 2026-11-17T14:28:42Z | MIT portions + enterprise terms | 43 workflow entries / root SECURITY.md present |
| [vibrantlabsai/ragas](https://github.com/vibrantlabsai/ragas/tree/8c63f10d500c44efbf24fdb9e2920de2104c321c)<br>8c63f10d500c44efbf24fdb9e2920de2104c321c | 16,377 | 2026-11-14T02:30:59Z fix: point deprecation warnings to correct collections metric names (… | v0.4.4 2026-11-14T03:06:20Z | Apache-2.0 | 6 workflow entries / root SECURITY.md present |
| [aws/aws-cdk](https://github.com/aws/aws-cdk/tree/3a2bc8e14e1129a0aafcf398f78cdb194512cd4d)<br>3a2bc8e14e1129a0aafcf398f78cdb194512cd4d | 12,986 | 2026-11-19T02:01:52Z chore: yarn upgrade dependencies requiring intervention (#38555) | v2.277.0 2026-11-13T11:00:09Z | Apache-2.0 | 43 workflow entries / root SECURITY.md not observed |
| [aws/copilot-cli](https://github.com/aws/copilot-cli/tree/a0dbe68908e55c4292e5838bd6cfbaea38364879)<br>a0dbe68908e55c4292e5838bd6cfbaea38364879 | 3,725 | 2026-03-06T21:28:31Z fix __inner override | v1.34.1 2025-04-10T15:57:54Z | Apache-2.0 | 7 workflow entries / root SECURITY.md not observed |
| [aquasecurity/trivy](https://github.com/aquasecurity/trivy/tree/b12cc9634756eb6e425c24c05e568473e4cf608e)<br>b12cc9634756eb6e425c24c05e568473e4cf608e | 39,519 | 2026-11-18T11:19:17Z feat(go): collect h1 checksums of Go modules as package digests (#11547) | v0.76.2 2026-11-05T12:50:25Z | Apache-2.0 | 21 workflow entries / root SECURITY.md present |
| [ossf/scorecard](https://github.com/ossf/scorecard/tree/b62c617675f5dd81ba2bf89a065040559f92f8d7)<br>b62c617675f5dd81ba2bf89a065040559f92f8d7 | 5,846 | 2026-11-19T05:50:46Z :seedling: Bump ossf/scorecard-action to v2.6.0 (#5488) | v5.7.0 2026-11-19T03:18:48Z | Apache-2.0 | 17 workflow entries / root SECURITY.md present |
| [openai/skills](https://github.com/openai/skills/tree/49f948faa9258a0c61caceaf225e179651397431)<br>49f948faa9258a0c61caceaf225e179651397431 | 28,830 | 2026-06-24T02:36:12Z [codex] Update skill installer post-install guidance (#507) | No GitHub latest release | Per-skill LICENSE.txt | 0 workflow entries / root SECURITY.md not observed |
| [anthropics/skills](https://github.com/anthropics/skills/tree/e4bb5d960d87126ff3b3a8af1a104b7db67560ba)<br>e4bb5d960d87126ff3b3a8af1a104b7db67560ba | 197,347 | 2026-11-16T14:22:47Z Update docx, pptx and xlsx skills: zipfile unpack, zip -y, validate.p… | No GitHub latest release | Per-skill terms | 0 workflow entries / root SECURITY.md not observed |
| [microsoft/skills](https://github.com/microsoft/skills/tree/b35d2c60fac796bfd2cfd14ad3f550c73e92d9bb)<br>b35d2c60fac796bfd2cfd14ad3f550c73e92d9bb | 3,224 | 2026-11-17T02:09:29Z Merge pull request #516 from microsoft/sync/copilot-for-azure-4399978… | No GitHub latest release | MIT | 6 workflow entries / root SECURITY.md present |
| [openai/plugins](https://github.com/openai/plugins/tree/981b02c0c44058b595f3b4180002c3ae3c806d40)<br>981b02c0c44058b595f3b4180002c3ae3c806d40 | 8,010 | 2026-11-18T19:14:24Z Assign GitHub code ownership for the Codex Security plugin (#420) | No GitHub latest release | Per-plugin terms | 0 workflow entries / root SECURITY.md not observed |

## Pattern decisions

| Repository | Category/purpose | Architecture idea | Risk / why it matters | Decision |
| --- | --- | --- | --- | --- |
| [fastapi/fastapi](https://github.com/fastapi/fastapi) | A — API framework | Typed dependencies and OpenAPI | Authorization explicit per exposed resource | EXISTING |
| [fastapi/full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template) | A/D — Starter | Cross-layer tests and reproducible setup | Template defaults differ from existing stack | PATTERN ONLY |
| [sqlalchemy/sqlalchemy](https://github.com/sqlalchemy/sqlalchemy) | A/B — ORM | Session and transaction ownership | Locks/pools depend on installed versions | EXISTING |
| [sqlalchemy/alembic](https://github.com/sqlalchemy/alembic) | B/J — Migrations | Versioned additive evolution | Autogeneration needs upgrade/lock review | EXISTING |
| [postgres/postgres](https://github.com/postgres/postgres) | B — Database | Constraints transactions and row policies | RLS bypass and pooled session context | EXISTING |
| [pgaudit/pgaudit](https://github.com/pgaudit/pgaudit) | B/E — DB audit | Privileged query audit complements business events | Privacy volume and extension operations | DEFER |
| [pgbackrest/pgbackrest](https://github.com/pgbackrest/pgbackrest) | B/J — Recovery | Backup and PITR workflow | Managed DB can duplicate capability | EVALUATE |
| [TanStack/table](https://github.com/TanStack/table) | C — Data table | Bounded sorting filtering pagination state | UI does not enforce permissions | DEFER |
| [TanStack/query](https://github.com/TanStack/query) | C/D — Server state | Scoped cache keys invalidation and errors | Wrong keys can retain foreign account data | EVALUATE PATTERN |
| [marmelab/react-admin](https://github.com/marmelab/react-admin) | C/D — Admin interface | Data-provider and resource UI | Enterprise modules use commercial terms | PATTERN ONLY |
| [refinedev/refine](https://github.com/refinedev/refine) | C/D — B2B UI | Resource forms and admin state | Adds a redundant framework | PATTERN ONLY |
| [openfga/openfga](https://github.com/openfga/openfga) | D/E — Permission service | Relationship authorization | Extra datastore/service and consistency | DEFER |
| [apache/casbin-pycasbin](https://github.com/apache/casbin-pycasbin) | D/E — RBAC/ABAC | Explicit policy evaluation | Does not replace tenant query predicates | DEFER |
| [Unleash/unleash](https://github.com/Unleash/unleash) | D — Feature flags | Tenant rollout and kill switch | AGPL-3.0 observed | LICENSE REVIEW REQUIRED |
| [keycloak/keycloak](https://github.com/keycloak/keycloak) | E — Identity server | OIDC recovery and lifecycle reference | Duplicates chosen Cognito provider | IGNORE REPLACEMENT |
| [oauthlib/oauthlib](https://github.com/oauthlib/oauthlib) | E — OAuth | Protocol boundary validation | Duplicates existing auth choices | DEFER |
| [authlib/authlib](https://github.com/authlib/authlib) | E — OAuth toolkit | Provider/client protocol handling | Duplicates Cognito verifier/browser client | DEFER |
| [pypa/pip-audit](https://github.com/pypa/pip-audit) | E/J — Python audit | Advisory-backed dependency checks | Results need dated triage | EVALUATE |
| [google/osv-scanner](https://github.com/google/osv-scanner) | E/J — Dependency scan | Lockfile vulnerability inventory | Advisory freshness and matching limits | EVALUATE |
| [open-telemetry/opentelemetry-python](https://github.com/open-telemetry/opentelemetry-python) | F — Telemetry SDK | Request/dependency correlation | Sensitive attributes exporter compatibility | EVALUATE |
| [open-telemetry/opentelemetry-collector](https://github.com/open-telemetry/opentelemetry-collector) | F — Collector | Sampling redaction routing | Adds running infrastructure and cost | DEFER |
| [getsentry/sentry-python](https://github.com/getsentry/sentry-python) | F — Errors | Release-linked exception diagnosis | Hosted terms and payload scrubbing | EVALUATE |
| [celery/celery](https://github.com/celery/celery) | G — Jobs | Durable task retry and scheduling | Broker/worker operations and duplicate effects | DEFER |
| [Bogdanp/dramatiq](https://github.com/Bogdanp/dramatiq) | G — Jobs | Smaller middleware/worker design | LGPL-3.0 requires approval | LICENSE REVIEW REQUIRED |
| [rq/rq](https://github.com/rq/rq) | G — Jobs | Simple queued work and job status | Redis/Valkey lifecycle and durability | DEFER |
| [mlflow/mlflow](https://github.com/mlflow/mlflow) | H — ML lifecycle | Artifact and evaluation lineage | Platform cost artifact trust and access | DEFER |
| [treeverse/dvc](https://github.com/treeverse/dvc) | H — Data versioning | Artifact hashes and reproducibility | Remote data rights/storage permissions | EVALUATE PATTERN |
| [evidentlyai/evidently](https://github.com/evidentlyai/evidently) | H — Model monitoring | Quality drift and coverage reports | Needs representative approved actuals | DEFER |
| [sktime/sktime](https://github.com/sktime/sktime) | H — Forecasting | Time-aware baseline evaluation | New model dependency without target proof | PATTERN ONLY |
| [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) | I — Agent graph | Bounded tools and evaluation seams | Graph does not enforce restaurant permissions | EXISTING |
| [langfuse/langfuse](https://github.com/langfuse/langfuse) | I/F — Agent tracing | Prompt/tool/version/cost visibility | Mixed license and sensitive trace contents | DEFER |
| [vibrantlabsai/ragas](https://github.com/vibrantlabsai/ragas) | I — RAG evaluation | Retrieval and answer-quality checks | Judge bias cost and tenant ground truth | PATTERN ONLY |
| [aws/aws-cdk](https://github.com/aws/aws-cdk) | J — Infrastructure code | Reproducible reviewed AWS infrastructure | Generated permissions and cloud cost | EVALUATE |
| [aws/copilot-cli](https://github.com/aws/copilot-cli) | J — Container deploy | Former guided AWS deployment | Archived and stated EOL June12 2026 | REJECT NEW ADOPTION |
| [aquasecurity/trivy](https://github.com/aquasecurity/trivy) | J/E — Artifact scanning | Image vulnerability/config/license checks | Triage and scanner data freshness | EVALUATE |
| [ossf/scorecard](https://github.com/ossf/scorecard) | J/E — Supply chain | Repository hygiene signals | Scores do not establish security | PATTERN ONLY |
| [openai/skills](https://github.com/openai/skills) | Skills — Old catalog | Task-scoped instructions | Deprecated and per-item licenses | REJECT OLD DEFAULT |
| [anthropics/skills](https://github.com/anthropics/skills) | Skills — Skill examples | Instructions and evaluation cases | Per-item terms and executable helpers | RESEARCH ONLY |
| [microsoft/skills](https://github.com/microsoft/skills) | Skills — Skills/evals | Acceptance scenarios and triggers | Azure breadth duplicates AWS direction | DEFER |
| [openai/plugins](https://github.com/openai/plugins) | Skills — Current examples | Manifest permissions and tool surfaces | Per-plugin terms include proprietary packages | RESEARCH ONLY |

## Tests, CI and source-review limits

Workflow-directory entries and README test/build badges were inspected as
maintenance signals. Upstream test suites and security scans were not executed.
Release tags in monorepos can identify a different package from the one considered.
The latest upstream release is not a recommendation to upgrade installed versions.

AWS Copilot was the sole archived candidate. The old OpenAI skills README
redirects current examples to openai/plugins. Unleash reports AGPL-3.0, Dramatiq
LGPL-3.0, and Langfuse directory-specific enterprise terms.

Production-usage logos or README claims were treated as publisher statements.
No dependency is approved solely on stars, recent commits, badges or a permissive
root license. See [remaining checks](research-blockers.md).
