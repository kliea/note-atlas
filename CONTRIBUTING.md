# Contributing

Note Atlas uses pull requests for all changes to `staging` and `main`.

1. Update `staging` and create a topic branch from it.
2. Make focused changes, validate them locally, and use Conventional Commit messages.
3. Push the topic branch and open a PR targeting `staging`.
4. Resolve conversations and satisfy the branch-policy and CI checks. The workflow applies an approval requirement when another write-capable reviewer is available; it reports the solo-maintainer exception otherwise.
5. After acceptance in staging, open a release PR from `staging` to `main`.
6. Merge the verified release PR. There is no automated production deployment configured in this repository.

See:

- [Branching strategy](docs/governance/BRANCHING-STRATEGY.md)
- [Pull request policy](docs/governance/PULL-REQUEST-POLICY.md)
- [CI/CD guide](docs/governance/CI-CD-GUIDE.md)
- [Release process](docs/governance/RELEASE-PROCESS.md)

Install local safeguards once per clone:

```sh
git config core.hooksPath .githooks
```

Git hooks can be bypassed and are not an access-control boundary. GitHub protected-branch settings and required checks are the authoritative controls.
