# ADR 0004: GitHub branch governance

## Status

Accepted

## Context

The repository previously had only `main`, no branch protection, workflows, environments, or recorded deployments. The repository is public and owned by a personal account. GitHub Free supports public-repository branch protections; the authenticated REST API did not return a personal-account billing plan. The only write-capable collaborator observed was `kliea`, making a fixed mandatory review count a sole-maintainer lockout risk.

## Decision

Adopt `main` for stable releases and `staging` for integration. Route work through named topic branches and pull requests. Protect `main` and `staging` with native PR, required-check, conversation-resolution, administrator-enforcement, no-force-push, and no-deletion settings. Use a required branch-policy check to apply review thresholds dynamically according to available write-capable collaborators and validate allowed PR source/target combinations. Enable public-repository secret scanning/push protection and Dependabot alerts/security updates.

Run scoped CI with a fail-closed final gate. Use Conventional Commits with dependency-free local hooks and PR validation. Do not add a deployment workflow until real deployment infrastructure exists.

## Consequences

- GitHub branch protection blocks direct updates to protected branches under normal repository operations.
- At least one available reviewer is required for staging PRs; main requires two when available, otherwise one. A solo maintainer gets a clearly logged exception instead of an unmergeable PR.
- Branch-policy source/target and reviewer checks are implemented as required CI status checks, not as native branch restriction settings.
- Local hooks are optional safeguards; the after-push detector is detection only.
- Administrators can still alter settings, and CI cannot enforce deployments to infrastructure that is not integrated.

## Alternatives considered

- A fixed required review count: rejected because the only current write-capable user cannot approve their own PR.
- GitHub Actions as a direct-push blocker: rejected because push-triggered workflows execute after the push.
- Placeholder deployment workflow: rejected because no deployment target, credentials, or deploy command exists.
