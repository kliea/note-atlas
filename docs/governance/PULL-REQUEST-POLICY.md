# Pull request policy

## Routing

- Work starts from `staging` and uses one of `feat/*`, `fix/*`, `refactor/*`, `docs/*`, `test/*`, `chore/*`, or `hotfix/*`.
- Those topic branches target `staging`.
- A normal release PR uses `staging` as its source and `main` as its target.
- The only alternate `main` source is `hotfix/*` with the `emergency-hotfix` label.
- Feature PRs to `main`, unknown branch families, and unsupported targets fail the branch-policy check.

## Dependabot updates

A same-repository `dependabot/*` PR to `staging` may use the standard
`Bump <package> from <old> to <new>` title and commit format when GitHub
identifies the PR author as the `dependabot[bot]` Bot. Review and CI requirements
still apply. Update the branch before approving the latest head. Squash with a
Conventional Commit subject such as `chore(deps): update vite to 6.4.6` so the
protected branch and subsequent release retain conventional history.

### Historical commit subjects

Range validation accepts the original subjects of exactly two Dependabot
squash commits already on staging. Each full Git object ID must match its
recorded subject in `scripts/validate_commit_messages.py`.

- PR #43, Vite 6.4.6, `77d35f455b9bfe6c56bfb188b9a97963ae56997d`
- PR #44, source-map-js 1.3.0, `c95058736326aae1388efc4cd3c190b11638f462`

This allows release validation without rewriting protected history. Copies,
cherry-picks with new IDs, PR titles and local commit messages receive no
historical exemption. All review, audit and testing requirements still apply.

## Reviews and conversations

The current repository has one write-capable collaborator, who is also the only administrator. Requiring a native approving review would prevent that maintainer from merging their own PRs. Native approval counts therefore remain at zero until another reviewer is available; the required `Branch policy` check dynamically requires one approval for staging when possible, and one or two for main according to the available reviewer count. The check reads the non-secret repository variable `GOVERNANCE_WRITE_COLLABORATORS`, which must be maintained as a JSON array of actual write-capable GitHub logins. Reviewers cannot approve their own PR and must approve the latest PR head. Re-run the workflow after submitting or dismissing a review. Resolve all review conversations before merge.

When adding or removing collaborators, update `GOVERNANCE_WRITE_COLLABORATORS` and review this policy and branch protection settings again. CODEOWNERS identifies the actual current owner but is not configured as a mandatory code-owner review.

## PR content

Except for the Dependabot format above, every PR title and commit subject must use Conventional Commits (for example, `feat(client): add application form`). Every PR should complete the repository PR template: motivation, related issue, scope/modules, test evidence, security impact, breaking changes, UI screenshots, reviewer checklist, and deployment considerations. Keep secrets and personal information out of PR descriptions, screenshots, logs, and issue reports.

## Control classification

| Control | Classification | Notes |
|---|---|---|
| Protected `main` and `staging` require PRs; no force pushes/deletion | Enforcement | GitHub branch protection; enforced for administrators. |
| Required `CI gate` and `Branch policy` checks | Enforcement | GitHub blocks merges until both required checks pass. |
| Conversation resolution | Enforcement | Native branch protection. |
| Source/target branch validation and conditional approvals | Enforcement of PR merge eligibility | Required `Branch policy` status must pass; this is not a native source-branch restriction. |
| Local pre-push and commit-message hooks | Safeguard | Hooks are opt-in and bypassable. |
| Protected-branch push detector | Detection | Runs after a push event; it cannot prevent a push that bypasses GitHub protections. |

GitHub administrators can still change repository settings. The current personal repository uses administrator enforcement in branch protection; API access and ownership of the repository remain ultimate control.
