# Branching strategy

## Branches and responsibilities

```text
main
└── staging
    ├── feat/*
    ├── fix/*
    ├── refactor/*
    ├── docs/*
    ├── test/*
    ├── chore/*
    └── hotfix/*
```

- `main` contains stable, production-ready revisions.
- `staging` integrates accepted work and is the acceptance/release candidate branch.
- Topic branches contain one focused feature, fix, refactor, documentation change, test improvement, maintenance task, or urgent fix.

## Normal development lifecycle

```mermaid
gitGraph
  commit id: "main stable"
  branch staging
  commit id: "integration baseline"
  branch feat/search
  commit id: "implement and test"
  checkout staging
  merge feat/search id: "PR to staging"
  checkout main
  merge staging id: "approved release PR"
```

1. Fetch `staging`; create a topic branch from it.
2. Implement, test, and commit using Conventional Commits.
3. Push the topic branch and open a PR targeting `staging`.
4. Address review feedback and wait for required checks.
5. Merge after branch policy and CI pass.
6. Open a release PR from `staging` to `main`, review the accumulated release, and merge only after the release checks pass.

GitHub currently permits merge, squash, and rebase merges. Prefer squash for a focused PR and use a Conventional Commit PR title; do not rewrite protected branches.

## Pull request approval flow

```mermaid
flowchart TD
  A[Open PR] --> B{Correct source and target?}
  B -- No --> X[Branch policy fails]
  B -- Yes --> C{Another write-capable reviewer available?}
  C -- No --> D[Log solo-maintainer exception]
  C -- Yes --> E{Latest-head approvals meet threshold?}
  E -- No --> Y[Branch policy fails]
  E -- Yes --> F[Resolve conversations]
  D --> F
  F --> G{CI gate and policy checks pass?}
  G -- No --> Z[Do not merge]
  G -- Yes --> H[Merge PR]
```

For `staging`, the policy requires one approving review if a reviewer other than the author is available. For `main`, it requires two when at least two eligible reviewers are available, otherwise one when one is available. If none are available, the workflow reports the solo-maintainer exception so the repository remains operable. Reviews must be by write-capable collaborators and apply to the current PR head.

## Hotfixes

Branch `hotfix/*` from the production revision on `main`. Normally open the hotfix PR to `staging`, test it, and release through the ordinary staging-to-main flow. If production urgency requires bypassing normal staging acceptance, open a `hotfix/*` PR directly to `main`, add the `emergency-hotfix` label, document the incident and reduced test scope, and satisfy the same available-reviewer and CI policy. Immediately open a second PR from the hotfix branch (or an equivalent forward-port branch) to `staging`; do not leave the fix only on `main`.

```mermaid
flowchart LR
  M[main production revision] --> H[hotfix/*]
  H -->|normal path| S[PR to staging]
  S --> R[release PR staging to main]
  H -->|urgent exception + emergency-hotfix label| P[PR to main]
  P --> F[Forward-port PR to staging]
  F --> S
```

The exception changes the PR target only; it does not authorize direct pushes, force pushes, deletion, or automatic rollback.

## Branch protection bootstrap

At audit time only `main` existed. `staging` was initialized once from the current `main` revision so ordinary development could proceed from the intended integration branch. Protection was then applied to both branches. Do not repeat this bootstrap process for normal work.
