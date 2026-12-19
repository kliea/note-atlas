#!/usr/bin/env python3
"""Determine application checks from changed paths; fail open to running all checks."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import PurePosixPath


FRONTEND_ROOTS = ("frontend/",)
BACKEND_ROOTS = ("backend/", "lab/", "docs/video/src/")
DOCUMENTATION_ROOTS = ("docs/",)
DOCUMENTATION_FILES = {"README.md", "CONTEXT.md", "CONTRIBUTING.md", "AGENTS.md"}
SHARED_PATHS = (".github/", ".githooks/", "scripts/")
SHARED_FILES = {".gitignore", ".env.example"}
DOC_SUFFIXES = {".md", ".rst", ".txt", ".png", ".jpg", ".jpeg", ".svg", ".pdf"}


def publish(frontend: bool, backend: bool) -> None:
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as stream:
            stream.write(f"frontend={str(frontend).lower()}\n")
            stream.write(f"backend={str(backend).lower()}\n")
    print(f"Validation scope: frontend={frontend}, backend={backend}")


def revisions() -> tuple[str, str]:
    if os.environ["EVENT_NAME"] == "pull_request":
        return os.environ.get("PR_BASE_SHA", ""), os.environ.get("PR_HEAD_SHA", "")
    return os.environ.get("PUSH_BEFORE_SHA", ""), os.environ.get("PUSH_AFTER_SHA", "")


def main() -> int:
    base, head = revisions()
    if not base or not head or set(base) == {"0"}:
        publish(True, True)
        return 0

    try:
        result = subprocess.run(
            ["git", "diff", "--name-only", "--no-renames", f"{base}...{head}"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        publish(True, True)
        print(f"Could not determine changed paths; running all checks: {error}", file=sys.stderr)
        return 1

    paths = [PurePosixPath(line) for line in result.stdout.splitlines() if line]
    if not paths:
        publish(True, True)
        print("No changed paths were detected; running all checks.")
        return 0

    frontend = False
    backend = False
    for path in paths:
        value = path.as_posix()
        if value.startswith(FRONTEND_ROOTS):
            frontend = True
        elif value.startswith(BACKEND_ROOTS):
            backend = True
        elif value in DOCUMENTATION_FILES or value.startswith(DOCUMENTATION_ROOTS):
            if value.startswith(DOCUMENTATION_ROOTS) or path.suffix.lower() in DOC_SUFFIXES:
                continue
            frontend = backend = True
        elif value.startswith(SHARED_PATHS) or value in SHARED_FILES:
            frontend = backend = True
        elif path.suffix.lower() in DOC_SUFFIXES:
            continue
        else:
            frontend = backend = True

    publish(frontend, backend)
    if not frontend and not backend:
        print("Only documentation paths changed; application builds and tests are intentionally skipped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
