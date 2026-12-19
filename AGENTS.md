# Repository contribution instructions

- Follow [CONTRIBUTING.md](CONTRIBUTING.md) and the governance documents in `docs/governance/`.
- Start ordinary work from `staging` on a named `feat/`, `fix/`, `refactor/`, `docs/`, `test/`, `chore/`, or `hotfix/` branch.
- Open pull requests to `staging`; only release pull requests from `staging` target `main`. Follow the documented emergency-hotfix exception.
- Use Conventional Commit subjects, such as `feat(client): add application form`.
- Install the local hooks with `git config core.hooksPath .githooks`. Hooks are safeguards; GitHub branch protection and required checks are authoritative.
- When write-capable collaborators change, update the repository variable `GOVERNANCE_WRITE_COLLABORATORS` with their GitHub logins as a JSON array.
- Run `cd frontend && corepack pnpm install --frozen-lockfile && corepack pnpm build` for frontend changes and `cd backend && python -m pytest -q` for backend changes.
- Never commit `.env`, credentials, local databases, generated data, or model artifacts. Do not copy secret values into logs, tests, or pull requests.
- Update the relevant governance docs when changing branch policy, checks, release flow, or deployment infrastructure.
