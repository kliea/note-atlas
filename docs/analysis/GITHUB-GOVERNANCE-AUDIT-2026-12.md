# GitHub governance audit — 2026-12

Audit date: 2026-12-19. Repository: [`kliea/note-atlas`](https://github.com/kliea/note-atlas).

## Observed repository state

| Area | Observed |
|---|---|
| Ownership/visibility | Personal owner `kliea`; public repository. |
| Subscription | `GET /user` returned no plan value (`plan: null`). The billing tier could not be verified through the available REST response. GitHub documentation states GitHub Free personal accounts have the full feature set for public repositories; the public-repository protection APIs were also successfully applied and verified. |
| Default branch | `main`. |
| Branches at audit | Only `main` existed. `staging` was initialized from the current `main` revision as part of this implementation. |
| Existing conventions | Merged PR branch names included `feat/*`, `fix/*`, `refactor/*`, `docs/*`, and `chore/*`. README documents squash merge as a preferred approach in a prior feature branch; repository settings currently allow merge commits, squash, and rebase. |
| Collaborators | Only `kliea` was returned, with admin/maintain/push access. No collaborator was added or removed. |
| Branch protections/rulesets | `main` returned “Branch not protected”; repository rulesets list was empty. Both protected-branch settings are configured by this change. |
| Actions/environments | No existing workflows, GitHub environments, or deployment records. |
| Deployment/credentials | No deployment scripts or hosting configuration observed. `.env` exists locally but was not read; it is ignored by Git. `.env.example` contains configuration names and blank optional API key values. No credential values were inspected or copied. |
| Stack | React 19/Vite 6/TypeScript frontend using pnpm and a frozen pnpm lockfile; Python FastAPI backend with pytest and an unpinned requirements file. The frontend build runs `tsc --noEmit` then Vite; backend test command is `python -m pytest -q`. |
| Existing governance docs | No `AGENTS.md` or `CONTRIBUTING.md`; three ADRs numbered 0001–0003. New branch governance ADR is 0004 to preserve sequence. |

## Plan capabilities and sources

The authenticated user endpoint did not expose a plan name, so this audit does not claim a verified billing subscription tier. The repository is public. GitHub's [plans documentation](https://docs.github.com/en/get-started/learning-about-github/githubs-plans) states GitHub Free for personal accounts has the full feature set for public repositories; its [protected branches documentation](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) describes PR reviews, status checks, conversation resolution, administrator enforcement, force-push and deletion controls. Native branch protection is therefore available without changing visibility or upgrading.

The current reviewer set is one owner. Native approval counts are set to zero to avoid preventing every owner-authored PR from merging. The required Branch Policy check dynamically applies approvals when another write-capable reviewer is available: one for staging, one for main when one is available, and two for main when two are available. It excludes the author and accepts approvals only on the latest head. Revisit protection policy when collaborator access changes.

## Current vs proposed protections

| Control | Before | Implemented/proposed | Classification |
|---|---|---|---|
| `main` / `staging` PR-only | No protections; staging absent | Protected branches require PRs | Enforcement |
| Required quality checks | None | `CI gate` and `Branch policy` required | Enforcement |
| Review threshold | None | Dynamic approvals where reviewers exist; solo exception otherwise | Enforcement of merge eligibility through required check |
| Resolved conversations | Not required | Required natively | Enforcement |
| Stale/current-head approvals | Not configured | Branch-policy validation requires current-head approvals; native stale-dismiss setting enabled | Enforcement |
| Administrator bypass | No protections | Branch protection applies to admins | Enforcement |
| Force-push/deletion | No protections | Disabled for both protected branches | Enforcement |
| PR source/target | Unrestricted | Source/target allow-list and hotfix label check | Enforcement of merge eligibility through required check |
| Direct push alert | None | Native protection blocks ordinary direct updates; post-push workflow reports unassociated pushes | Enforcement + Detection |
| Local safeguards | None | Optional commit-msg and pre-push hooks | Safeguard |
| App validation | None | Scope-aware frontend/backend checks, dependency audits, Conventional Commit check, final CI gate | Enforcement |
| Secret scanning | Disabled in settings at audit | Native secret scanning and push protection enabled | Detection + enforcement on supported secret pushes |
| Dependabot | Security updates disabled; no config | Alerts and security updates enabled; weekly frontend/backend/actions config | Detection + automated proposed updates |
| Deployment | No workflow or environment | No deployment workflow until infrastructure exists | No control currently |

## Implemented files

- Workflows: `.github/workflows/quality-assurance.yml`, `.github/workflows/branch-policy.yml`
- Workflow helpers: `.github/scripts/`
- Local safeguards: `.githooks/`, `scripts/validate_commit_messages.py`
- PR governance: `.github/CODEOWNERS`, `.github/pull_request_template.md`, `.github/ISSUE_TEMPLATE/`, `.github/dependabot.yml`
- Contributor guidance: `AGENTS.md`, `CONTRIBUTING.md`
- Governance: `docs/governance/`, this audit, and `docs/adr/0004-branch-governance.md`

## Validation results

- Governance helper suite: 12 tests passed, including bad PR routing, hotfix labeling, latest-head/two-review thresholds, solo-maintainer exception, push detection, scope fallback, intentional skips, and commit message validation.
- Pull request #45 hosted checks: `Branch policy`, `Change scope`, `Commit convention`, `Governance checks`, `Frontend checks`, `Backend checks`, and `CI gate` passed on the latest PR revision.
- Frontend frozen install, `pnpm audit`, TypeScript check, and production build passed. No known pnpm advisories remained after updating Vite, `source-map-js`, and `semver`.
- Hosted backend checks passed. Local backend run had 328 passing tests; one pre-existing migration test failed only because it reads this machine's ignored live database. The test passes by skipping when that local-only database is absent, as on a clean GitHub runner.
- Python dependency audit passed with the eight documented, currently unpatched ChromaDB/orjson advisories allowlisted.
- Workflow, Dependabot, and issue-template YAML parsed locally; local pre-push simulation blocked a protected-branch target. No destructive operation was tested against `main` or `staging`.

## Limitations and follow-up

- Billing tier is not visible in the API response; public-repository eligibility is established from GitHub documentation and successful settings calls.
- Repository owners can still change settings or bypass mechanisms outside normal protected-branch operations.
- GitHub Actions push detection reports after a push; native protection is what blocks it.
- Branch source and conditional reviewer rules are CI-required checks, not a native branch-source rule. A trusted workflow/branch protection configuration must remain intact.
- A production deployment cannot be gated until a real deployment target and identity mechanism are selected.
- GitHub API now reports secret scanning, push protection, vulnerability alerts, and Dependabot security updates enabled for this public repository.
- Repository variable `GOVERNANCE_WRITE_COLLABORATORS` is set to the observed write-capable collaborator list (`["kliea"]`). Update it when collaborator permissions change; the branch-policy workflow does not receive a token or secret.
- The frontend audit initially identified Vite 6.4.3, vulnerable `source-map-js`, and vulnerable `semver`; the lockfile was updated to Vite 6.4.6, `source-map-js` 1.3.0, and `semver` 6.3.2 before CI enforcement. The subsequent pnpm audit reports no known vulnerabilities.
- The backend requirements audit reports eight advisories affecting current ChromaDB 1.5.9 and orjson 3.13.0 resolutions. The published advisory records currently show no fixed versions. CI explicitly allowlists only these eight IDs while failing on new findings; remove the narrow exceptions as soon as upstream fixes become available.
