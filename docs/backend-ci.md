# Backend CI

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
