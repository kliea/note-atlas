#!/usr/bin/env python3
"""Validate Conventional Commit subjects in a commit range or commit-msg file."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


# Already merged into staging by Dependabot. Only Git range records
# carry an object ID. PR titles and commit-msg files cannot use this map.
HISTORICAL_SUBJECTS = {
    "77d35f455b9bfe6c56bfb188b9a97963ae56997d": "Bump vite from 6.4.3 to 6.4.6 in /frontend (#43)",
    "c95058736326aae1388efc4cd3c190b11638f462": "Bump source-map-js from 1.2.1 to 1.3.0 in /frontend (#44)",
}

SUBJECT = re.compile(
    r"^(build|chore|ci|docs|feat|fix|perf|refactor|revert|style|test)"
    r"(\([a-z0-9][a-z0-9._/-]*\))?!?: .+$"
)


def valid_subject(subject: str, dependabot: bool = False) -> bool:
    return bool(SUBJECT.fullmatch(subject)) or (
        dependabot and bool(re.fullmatch(r"Bump .+ from .+ to .+", subject))
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--range", dest="commit_range")
    parser.add_argument("--file", type=Path)
    parser.add_argument("--subject")
    parser.add_argument("--pull-request-event", type=Path)
    args = parser.parse_args()
    dependabot = False
    if args.pull_request_event:
        from check_branch_policy import is_dependabot_update

        event = json.loads(args.pull_request_event.read_text(encoding="utf-8"))
        dependabot = is_dependabot_update(event["pull_request"])
    supplied = sum(bool(value) for value in (args.commit_range, args.file, args.subject))
    if supplied != 1:
        parser.error("provide exactly one of --range, --file, or --subject")

    if args.subject:
        records = [("", args.subject)]
    elif args.file:
        records = [("", args.file.read_text(encoding="utf-8").partition("\n")[0])]
    else:
        try:
            result = subprocess.run(
                ["git", "log", "--format=%H%x00%s", "--no-merges", args.commit_range],
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as error:
            print(f"Could not read commit range: {error}", file=sys.stderr)
            return 2
        records = [
            line.split("\0", 1) for line in result.stdout.split("\n") if line
        ]

    invalid = [
        subject
        for oid, subject in records
        if not valid_subject(subject, dependabot)
        and HISTORICAL_SUBJECTS.get(oid) != subject
    ]
    if invalid:
        for subject in invalid:
            print(f"Invalid Conventional Commit subject: {subject}", file=sys.stderr)
        print("Expected: type(scope): imperative summary", file=sys.stderr)
        return 1
    print(f"Validated {len(records)} commit subject(s) against repository policy.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
