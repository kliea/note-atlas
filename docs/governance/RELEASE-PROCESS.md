# Release process

```mermaid
flowchart LR
  T[Reviewed topic PRs] --> S[staging acceptance]
  S --> R[Release PR staging to main]
  R --> C{Branch policy and CI gate pass?}
  C -- No --> S
  C -- Yes --> M[Merge verified revision to main]
  M --> V[Verify post-merge CI for exact revision]
  V --> P{Deployment infrastructure configured?}
  P -- No --> N[No automated production deploy]
  P -- Yes --> D[Deploy verified artifact through protected environment]
```

1. Confirm the intended commits have landed on `staging` through accepted PRs.
2. Open a release PR from `staging` to `main`; describe included changes, migrations/configuration, risks, and recovery steps.
3. Require the branch-policy check (which applies the available-reviewer policy), resolved conversations, and the `CI gate` for the PR revision.
4. Verify the merged `main` revision has successful post-merge CI. There is no configured deployment target or automated production release.
5. If/when deployment infrastructure is added, deploy only the exact verified revision/artifact through a protected production environment with independent staging and production configuration.

## Emergency release

Use the hotfix procedure in [the branching strategy](BRANCHING-STRATEGY.md#hotfixes). Add `emergency-hotfix` to an exceptional hotfix PR to `main`, record why waiting for staging is unsafe, run available tests, and immediately forward-port the fix to `staging`. Emergency handling does not authorize direct pushes or force pushes.

## Recovery

There is no production deployment mechanism to roll back today. If a future deployment fails, use the hosting provider's documented rollback for the immutable previous artifact, if that operation is non-destructive and supported, then follow with a forward-fix PR. Never force-push or automatically rewrite protected branch history.
