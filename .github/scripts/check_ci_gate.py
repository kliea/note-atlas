#!/usr/bin/env python3
"""Fail closed unless required checks pass or were intentionally scoped out."""

from __future__ import annotations

import os
import sys


def evaluate(values: dict[str, str]) -> list[str]:
    errors: list[str] = []
    if values.get("SCOPE_RESULT") != "success":
        errors.append(f"change-scope job result: {values.get('SCOPE_RESULT')!r}")
    if values.get("COMMIT_RESULT") != "success":
        errors.append(f"commit-convention job result: {values.get('COMMIT_RESULT')!r}")
    if values.get("GOVERNANCE_RESULT") != "success":
        errors.append(f"governance-checks job result: {values.get('GOVERNANCE_RESULT')!r}")

    for name in ("FRONTEND", "BACKEND"):
        required = values.get(f"{name}_REQUIRED")
        result = values.get(f"{name}_RESULT")
        if required not in {"true", "false"}:
            errors.append(f"{name.lower()} scope is missing or invalid: {required!r}")
        elif required == "true" and result != "success":
            errors.append(f"required {name.lower()} job result: {result!r}")
        elif required == "false" and result != "skipped":
            errors.append(f"unexpected {name.lower()} job result for a scoped skip: {result!r}")
    return errors


def main() -> int:
    errors = evaluate(dict(os.environ))
    if errors:
        print("CI gate failed: " + "; ".join(errors), file=sys.stderr)
        return 1
    print("CI gate passed: every required check succeeded; scoped skips were justified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
