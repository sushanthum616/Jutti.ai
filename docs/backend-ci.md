# Backend CI

Current registry setup is recorded in [the October 24 update](#registry-authentication-and-pull-recovery--october-24-2026). Earlier validation counts and pending-hosted statements describe their dated original checkpoint.

## Scope and trigger

[Backend quality](../.github/workflows/backend.yml) adds a separate backend job;
the existing frontend workflow is unchanged. It runs on pull requests, pushes
to `main`, and manual dispatch. There are no path filters, so the check also runs
on documentation-only PRs and does not silently disappear for a changed path.

The job is named **Backend tests (PostgreSQL 16)**. It uses an Ubuntu 24.04
GitHub-hosted runner, Python 3.12, read-only repository permissions, and a
15-minute timeout. New runs for the same workflow/ref cancel obsolete runs.
Checkout does not persist credentials.

This is a backend quality check toward **Milestone #1 — working DB → FastAPI →
React dashboard**. It does not verify the React dashboard, replace the frontend
workflow, or establish overall milestone completion.

## Disposable database and execution

The job starts its own PostgreSQL 16 service container with a health check and
no repository/development volume mounts. It uses the empty database
`restropilot_seed_test_ci`, matching the existing integration-test naming guard.
The username/password in the YAML are public, disposable CI-only values, not
development credentials or GitHub secrets. Do not reuse them in development
or deployment. GitHub manages service-container cleanup after the job.

Both `DATABASE_URL` and `RESTROPILOT_TEST_DATABASE_URL` point to that same service
at `127.0.0.1:5432` on the runner. No root `.env`, OpenAI key, cloud access,
or real restaurant data is required. Synthetic fixture setup and cleanup occur
only in the CI database.

From `backend/`, the workflow:

1. Installs the existing `requirements-dev.txt`, including its pinned application
   requirements. The pip download cache includes both requirements files in its key.
2. Runs `python -m pip check`.
3. Requires matching application/test URLs, the expected local CI database name
   and driver/port, GitHub Actions context, and an empty public schema.
4. Applies existing migrations with `python -B -m alembic upgrade head`.
5. Verifies exactly one migration head, matching applied revision, and tables
   matching `Base.metadata` plus `alembic_version`. It does not generate migrations.
6. Runs all backend tests, with JUnit XML saved outside the checkout in runner
   temporary storage:
   `python -B -m pytest -p no:cacheprovider tests -v --junitxml="${RUNNER_TEMP}/backend-pytest.xml"`.
7. Checks the report even after a failing test step. Missing/malformed reports,
   zero test cases, any skip, failure, or error fail the gate.

The existing pytest exit code is not suppressed. Expected failures represented
as skips also fail this gate: the current policy requires the entire suite to
execute and pass. An intentional future skip requires an explicit policy review;
do not omit the test database variable or bypass the guard to get a green check.

Do not run the workflow's fixed CI connection strings against a developer
machine. Local integration runs still need an independently authorized, empty,
migrated scratch database and the existing fixture safeguards. This workflow
does not reset or migrate the normal development database.

## Verification recorded for this change

Local validation on **2026-09-25**:

- Parsed workflow YAML and checked trigger/job structure.
- Checked shell syntax and compiled all embedded Python blocks.
- Ran the actual report-check code against seven pytest-generated outcomes:
  passing, skipped, failed, collection error, no tests, expected failure, and
  fixture setup error.
- Also checked missing, malformed, empty, and suite-error XML reports.
- Checked five target-guard rejections: outside Actions, mismatched URLs,
  development database name, nonlocal host, and wrong driver.
- **16 behavioral checks passed.** The intentionally failing sample tests are
  test inputs for the guard, not failures of the RestroPilot backend suite.
- No packages were installed and no database connections were made for these
  local checks.

The earlier [dashboard integration checkpoint](dashboard-summary-api-contract.md#isolated-postgresql-verification)
recorded **993 backend tests passed, two warnings, no skips** against isolated
PostgreSQL. That is prior application evidence, not a hosted CI result or a
fresh full-suite run for this workflow change. The workflow does not hard-code
993; future tests can increase the count.

**GitHub-hosted execution remains pending.** Local parsing is not a substitute
for GitHub's workflow validation, action downloads, clean dependency installation,
service startup, migrations, or the actual full-suite run. No local `actionlint`
installation was available; none was installed.

## PR acceptance and next task

After the user commits, pushes, and opens the PR:

- Confirm **Backend quality / Backend tests (PostgreSQL 16)** appears and finishes
  successfully for the latest PR commit.
- Inspect dependency installation, `pip check`, target verification, migration,
  tests, and the final no-skips report step.
- Investigate failures without weakening test assertions or modifying migrations
  simply to force success.
- Record the first hosted result before treating CI as verified.

This change does not configure branch protection or make the job a required
check. The repository owner can choose that policy after its first successful
run. The immediate next task is the first hosted PR run; frontend integration
remains separately owned and pending.

## Official references

- [GitHub PostgreSQL service containers](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers)
- [Setup Python action](https://github.com/actions/setup-python/tree/v6)
- [Checkout action](https://github.com/actions/checkout/tree/v6)
- [pytest JUnit XML reports](https://docs.pytest.org/en/stable/how-to/output.html#creating-junitxml-format-files)

## Registry authentication and pull recovery — October 24, 2026

The backend workflow now references the official Docker Hub `postgres:16` image.
The prior ECR Public mirror exhausted its anonymous data-transfer allowance during
PR #127's container initialization. Three workflow attempts failed before checkout,
migrations or pytest; these failures provide no backend test result.

Authentication belongs in `services.postgres.credentials`, because GitHub starts
service containers before workflow steps. A later Docker-login action would be too
late. The image remains PostgreSQL 16; its health check, disposable database,
migration/schema checks, complete pytest suite, no-skips report gate, triggers,
permissions and timeout remain unchanged. No dependency, application or migration
change is part of this fix; no AWS account or resource is required.

### Repository-owner setup

Create a Docker Hub personal access token with only public-image pull permission
(`Repo Public Read-only`), or the available read-only equivalent. Use an appropriate
expiration and rotate it when necessary; no write/delete or Cloud Sandboxes access
is needed for public PostgreSQL pulls.

In RestroPilot's **Settings → Secrets and variables → Actions → Secrets**, add both
repository secrets:

| Secret | Owner-entered value |
| --- | --- |
| `DOCKERHUB_USERNAME` | Docker Hub username; not automatically the GitHub username or email |
| `DOCKERHUB_TOKEN` | Read-only Docker Hub token; not the account password |

Enter values only through GitHub's secret UI or another approved secure secret
entry mechanism. Never put token values in chat, `.env`, workflow YAML, committed
files, logs or Docker configuration output. Verification may list secret names,
but cannot retrieve their stored values. A name appearing in the list does not
prove a token's validity or permission scope.

Both values are required for authenticated pulls. The reviewed
[GitHub runner implementation](https://github.com/actions/runner/blob/f4a774978d9562d6539be5055c17c0eb970d08df/src/Runner.Worker/ContainerOperationProvider.cs)
skips registry login if **either** credential is empty, then attempts an anonymous
pull. Partial setup therefore does not establish authentication and can leave a
quota failure unresolved. A complete but invalid credential pair fails registry
login/container initialization rather than proving test failure. These observations
are tied to that runner source; the installed hosted-runner version is separate
execution evidence, not established by the source review alone.

### Fork and Dependabot behavior

Fork PR workflows normally do not receive repository Actions secrets. Dependabot
PR workflows also use restricted secret access; separately configured Dependabot
secrets are not part of this change. When the two references resolve empty, the
runner attempts the public image anonymously. It must still start PostgreSQL,
apply migrations and run the entire suite and no-skips report gate. Registry
failure remains a failed CI result, never a reason to skip tests or claim success.

Do not use `pull_request_target`, pass credentials to untrusted fork code, expand
workflow permissions or expose stored Docker authentication data to work around
secret withholding. Authenticated pulls improve quota attribution; free accounts
and shared infrastructure still have limits. This is not a promise of unlimited
pulls or guaranteed registry availability.

### Validation for this fix

Local validation used the existing system PyYAML 6.0.1 `BaseLoader`, preserving
GitHub's `on` key instead of treating it as a YAML 1.1 boolean. Parsed before/after
comparison proved that only the image and two credential references changed.
All seven shell blocks passed `bash -n`; the three embedded Python blocks parsed.
Task scope, local references/anchors and whitespace checks passed. No dependencies
were installed. No `actionlint` executable was available; parser checks are not a
substitute for GitHub's workflow validation.

Astra final source/documentation review found no blockers. Its inspection was
read-only; it did not execute a workflow or access credentials. Hosted
authentication remains pending until the owner saves both secrets and an observed
run confirms registry login, service setup, migrations, the complete backend suite
and report gate. A successful anonymous pull alone is not authentication evidence. No application
suite or database operation was run locally for this workflow-only change. Earlier
application counts above are historical and are not fresh results for this fix.

Official references:

- [GitHub service-container registry credentials](https://docs.github.com/en/actions/tutorials/use-containerized-services/use-docker-service-containers#authenticating-with-image-registries)
- [GitHub Actions secret availability](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets#using-secrets-in-a-workflow)
- [Dependabot Actions restrictions](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-on-actions)
- [Docker personal access token setup](https://docs.docker.com/security/access-tokens/personal-access-tokens/)
- [Docker token permissions](https://docs.docker.com/security/access-tokens/reference/)
- [Docker Hub pull limits](https://docs.docker.com/docker-hub/usage/pulls/)
