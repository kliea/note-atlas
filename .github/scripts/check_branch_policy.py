#!/usr/bin/env python3
"""Validate PR routing/reviews and detect protected-branch pushes after they occur."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


BRANCH_NAME = re.compile(
    r"^(feat|fix|refactor|docs|test|chore|hotfix)/"
    r"[a-z0-9][a-z0-9._-]*(?:/[a-z0-9][a-z0-9._-]*)*$"
)


def is_dependabot_update(pr: dict[str, Any]) -> bool:
    """Trust GitHub PR metadata, independent of who requested a rerun."""
    user = pr.get("user") or {}
    head = pr.get("head") or {}
    base = pr.get("base") or {}
    repo_id = (base.get("repo") or {}).get("id")
    return (
        user.get("login") == "dependabot[bot]"
        and user.get("type") == "Bot"
        and base.get("ref") == "staging"
        and bool(repo_id)
        and (head.get("repo") or {}).get("id") == repo_id
        and bool(re.fullmatch(r"dependabot/.+", head.get("ref", "")))
    )


class PolicyError(RuntimeError):
    pass


def api(path: str) -> Any:
    repository = os.environ["REPOSITORY"]
    request = urllib.request.Request(
        f"https://api.github.com/repos/{repository}/{path}",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "note-atlas-branch-policy",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)
    except (OSError, urllib.error.HTTPError, json.JSONDecodeError) as error:
        raise PolicyError(f"GitHub API request failed for {path}: {error}") from error


def api_pages(path: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    page = 1
    while True:
        separator = "&" if "?" in path else "?"
        results = api(f"{path}{separator}per_page=100&page={page}")
        if not isinstance(results, list):
            raise PolicyError(f"GitHub API returned a non-list response for {path}.")
        items.extend(results)
        if len(results) < 100:
            return items
        page += 1


def valid_merged_pr(pr: dict[str, Any], branch: str) -> bool:
    if not pr.get("merged_at") or pr.get("base", {}).get("ref") != branch:
        return False
    source = pr.get("head", {}).get("ref", "")
    if branch == "staging":
        return bool(BRANCH_NAME.fullmatch(source)) or is_dependabot_update(pr)
    if source == "staging":
        return True
    labels = {label.get("name", "").casefold() for label in pr.get("labels", [])}
    return (
        bool(BRANCH_NAME.fullmatch(source))
        and source.startswith("hotfix/")
        and "emergency-hotfix" in labels
    )


def check_pull_request(event: dict[str, Any]) -> None:
    pull = event.get("pull_request")
    if not pull:
        raise PolicyError("Pull request event did not include pull request metadata.")

    head = pull["head"]["ref"]
    base = pull["base"]["ref"]
    number = pull["number"]
    author = pull["user"]["login"].casefold()
    labels = {item["name"].casefold() for item in pull.get("labels", [])}

    if base == "staging":
        if not BRANCH_NAME.fullmatch(head) and not is_dependabot_update(pull):
            raise PolicyError(
                f"PR #{number} cannot merge {head!r} into staging; use a named "
                "feat/fix/refactor/docs/test/chore/hotfix branch."
            )
    elif base == "main":
        if head == "staging":
            pass
        elif (
            BRANCH_NAME.fullmatch(head)
            and head.startswith("hotfix/")
            and "emergency-hotfix" in labels
        ):
            print("Emergency hotfix exception accepted: main-targeting PR has the required label.")
        else:
            raise PolicyError(
                f"PR #{number} cannot merge {head!r} into main; release PRs must come from staging. "
                "Emergency hotfixes require a hotfix/* branch and the emergency-hotfix label."
            )
    else:
        raise PolicyError(f"Protected PR target {base!r} is not supported.")

    try:
        collaborators = json.loads(os.environ["WRITE_COLLABORATORS"])
    except (KeyError, json.JSONDecodeError) as error:
        raise PolicyError(
            "Set repository variable GOVERNANCE_WRITE_COLLABORATORS to a JSON array "
            "of current write-capable collaborator logins."
        ) from error
    if not isinstance(collaborators, list) or any(
        not isinstance(login, str) or not login.strip() for login in collaborators
    ):
        raise PolicyError(
            "GOVERNANCE_WRITE_COLLABORATORS must be a JSON array of non-empty GitHub logins."
        )
    eligible: set[str] = set()
    eligible.update(login.casefold() for login in collaborators)
    eligible.discard(author)

    required = 0
    if base == "staging" and eligible:
        required = 1
    elif base == "main" and eligible:
        required = 2 if len(eligible) >= 2 else 1

    if required == 0:
        print(
            "Approval policy: no other write-capable collaborator is available; "
            "the documented solo-maintainer exception prevents a lockout."
        )
        return

    reviews = api_pages(f"pulls/{number}/reviews")
    latest_reviews: dict[str, dict[str, Any]] = {}
    for review in reviews:
        login = review.get("user", {}).get("login", "").casefold()
        if login not in eligible or not review.get("submitted_at"):
            continue
        previous = latest_reviews.get(login)
        if previous is None or review["submitted_at"] > previous["submitted_at"]:
            latest_reviews[login] = review

    current_head = pull["head"]["sha"]
    approvals = {
        login
        for login, review in latest_reviews.items()
        if review.get("state") == "APPROVED" and review.get("commit_id") == current_head
    }
    if len(approvals) < required:
        raise PolicyError(
            f"PR #{number} requires {required} approving review(s) of the latest head "
            f"from write-capable collaborators; found {len(approvals)}."
        )
    print(f"Approval policy passed: {len(approvals)} current approval(s), {required} required.")


def check_protected_push(event: dict[str, Any]) -> None:
    branch = event.get("ref", "").removeprefix("refs/heads/")
    commits = event.get("commits", [])
    after = event.get("after")
    if not commits or not after or set(after) == {"0"}:
        raise PolicyError(
            f"Protected branch {branch} changed without commit details; treat as an unverified direct push."
        )
    linked_prs = api_pages(f"commits/{urllib.parse.quote(after, safe='')}/pulls")
    if not any(
        valid_merged_pr(pr, branch) and pr.get("merge_commit_sha") == after
        for pr in linked_prs
    ):
        raise PolicyError(
            f"Detected a push to protected branch {branch} whose new head is not the merge commit "
            "of a merged, policy-compliant PR."
        )
    print(f"Detection passed: push head matches a merged, policy-compliant PR ({len(commits)} commit(s)).")


def main() -> int:
    event_path = os.environ.get("EVENT_PATH")
    if not event_path or not Path(event_path).is_file():
        raise PolicyError("GitHub event payload is unavailable.")
    event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    event_name = os.environ["EVENT_NAME"]
    if event_name in {"pull_request", "pull_request_review"}:
        check_pull_request(event)
    elif event_name == "push":
        check_protected_push(event)
    else:
        raise PolicyError(f"Unsupported GitHub event: {event_name}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (PolicyError, KeyError, ValueError, json.JSONDecodeError) as error:
        print(f"Branch policy violation: {error}", file=sys.stderr)
        raise SystemExit(1) from error
