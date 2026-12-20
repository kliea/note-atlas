# CI/CD guide

## Quality assurance workflow

`.github/workflows/quality-assurance.yml` runs for PRs targeting `staging`/`main` and pushes to those protected branches. The scope detector compares the PR base and head (or push before/after):

- `frontend/**` runs the frontend install, dependency audit, TypeScript check, and production build.
- `backend/**`, `lab/**`, and `docs/video/src/**` run Python dependency installation/audits and the backend test suite. CI audits each Python requirements manifest, including lab and documentation-video tooling.
- Shared scripts, hooks, workflow/configuration files, `.env.example`, unknown paths, empty path results, or detection errors run both application suites. A detection error fails the gate as well.
- Documentation-only changes intentionally skip application suites but still run commit validation and the CI gate.
- Commit tags never suppress a job.

```mermaid
flowchart TD
  A[PR or protected-branch push] --> B[Change scope detector]
  B --> C[Commit convention validation]
  B -->|frontend true| D[Frontend: pnpm audit + typecheck/build]
  B -->|backend true| E[Backend: pip-audit + pytest]
  B -->|documentation only| F[Justified application-job skips]
  C --> G[CI gate]
  D --> G
  E --> G
  F --> G
  B --> G
  G -->|all required outcomes valid| H[Required check succeeds]
  G -->|failed, cancelled, missing, or unexpected skip| I[Required check fails]
```

The `CI gate` job always runs and explicitly checks each prerequisite result. It accepts a frontend/backend skip only when the successful scope detector emitted the corresponding `false` output. Missing output, failed/cancelled scope detection, a failed/cancelled required job, or an unexpected skip fails the gate.

Frontend tooling currently exposes a production build which includes `tsc --noEmit`; no standalone linter or formatter is configured. Backend uses pytest; no Python lint/format tool is configured, so CI does not invent a new style standard. Frontend installation uses the committed pnpm lockfile; backend uses `requirements.txt` because no Python lockfile exists. Dependency audits run in CI and Dependabot alerts/security updates are enabled for the public repository; Dependabot is configured for frontend npm-compatible dependencies, all three Python requirements manifests, and GitHub Actions. The Python audit temporarily allowlists eight advisories affecting the currently resolved ChromaDB 1.5.9 and orjson 3.13.0 releases in backend and lab requirements; upstream advisories do not publish fixed versions yet. Those exact IDs are visible in the workflow, and any additional/unallowlisted finding fails CI. Revisit and remove the exceptions when upstream publishes patched versions. Documentation-video tooling has no known vulnerabilities in the current audit. The frontend Vite lockfile has been updated to a patched release. The GitHub workflow parser validates workflow syntax before jobs execute; no additional syntax-linter action is introduced.

Third-party workflow actions are pinned to reviewed full commit SHAs. Workflow token permissions are read-only, checkout credentials are not persisted, and no repository secrets are passed to PR-controlled code. Branch-policy review metadata is fetched from public GitHub API endpoints without an authorization token; write-capable reviewer logins come from the non-secret `GOVERNANCE_WRITE_COLLABORATORS` repository variable. API rate-limit/API failures fail the policy check closed. The backend test suite uses mocked local model calls and requires no production credentials.

## Branch policy and direct-push detection

`.github/workflows/branch-policy.yml` validates PR source/target, eligible approvals, and review freshness. It also examines commits after a push to `main` or `staging` and fails if they are not associated with policy-compliant merged PRs. That push workflow is detection after the event, not prevention; native branch protection is the prevention control.

## Deployment status and rollback

No deploy scripts, GitHub environments, deployment records, hosting configuration, or cloud credentials were found. Atlas is documented as a local application, so no fake deployment workflow or placeholder command is provided. Production deployment is therefore not automated or enforced by CI today.

If a hosting target is introduced, implement a separate deployment workflow that downloads/builds an immutable artifact for the exact commit, verifies `CI gate` for that SHA, uses separate staging/production environments, and uses OIDC/workload identity instead of long-lived credentials where the provider supports it. Configure production environment reviewers and deployment branch restrictions, and enforce artifact eligibility in the hosting platform. A GitHub workflow alone cannot protect infrastructure that accepts an unverified artifact through another credential path.

Until then, recovery is a reviewed forward-fix PR. Do not automatically reset, force-push, or destructively roll back `main` or `staging`.

## Dependency checks

The commit check validates the PR title and non-merge commits unique to the
head branch. It shares the [Dependabot eligibility rules](PULL-REQUEST-POLICY.md#dependabot-updates)
with branch policy. Push checks and local hooks still require Conventional Commits.
