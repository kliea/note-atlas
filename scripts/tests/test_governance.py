from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
GITHUB_SCRIPTS = ROOT / ".github" / "scripts"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(GITHUB_SCRIPTS))

import check_branch_policy
import check_ci_gate
import detect_scope
from scripts.validate_commit_messages import SUBJECT


def pull_request(base: str = "staging", head: str = "feat/search", author: str = "author") -> dict:
    return {
        "number": 17,
        "user": {"login": author},
        "head": {"ref": head, "sha": "head-sha"},
        "base": {"ref": base},
        "labels": [],
    }


class ScopeTests(unittest.TestCase):
    def run_scope(self, paths: str, *, error: bool = False) -> tuple[int, str]:
        with tempfile.NamedTemporaryFile(mode="r+", encoding="utf-8") as output:
            values = {
                "EVENT_NAME": "pull_request",
                "PR_BASE_SHA": "base",
                "PR_HEAD_SHA": "head",
                "GITHUB_OUTPUT": output.name,
            }
            with patch.dict(os.environ, values, clear=False):
                result = SimpleNamespace(stdout=paths)
                if error:
                    run_patch = patch.object(
                        detect_scope.subprocess,
                        "run",
                        side_effect=detect_scope.subprocess.CalledProcessError(1, "git"),
                    )
                else:
                    run_patch = patch.object(
                        detect_scope.subprocess, "run", return_value=result
                    )
                with run_patch:
                    code = detect_scope.main()
            output.seek(0)
            return code, output.read()

    def test_frontend_and_documentation_scopes(self) -> None:
        code, output = self.run_scope("frontend/src/App.tsx\n")
        self.assertEqual(code, 0)
        self.assertIn("frontend=true\nbackend=false", output)

        code, output = self.run_scope("docs/video/src/requirements.txt\n")
        self.assertEqual(code, 0)
        self.assertIn("frontend=false\nbackend=true", output)

        code, output = self.run_scope("docs/governance/BRANCHING-STRATEGY.md\n")
        self.assertEqual(code, 0)
        self.assertIn("frontend=false\nbackend=false", output)

    def test_unknown_paths_run_all_and_detection_errors_fail_closed(self) -> None:
        code, output = self.run_scope("unclassified/manifest.cfg\n")
        self.assertEqual(code, 0)
        self.assertIn("frontend=true\nbackend=true", output)

        code, output = self.run_scope("", error=True)
        self.assertEqual(code, 1)
        self.assertIn("frontend=true\nbackend=true", output)


class GateTests(unittest.TestCase):
    def test_justified_documentation_skips_pass(self) -> None:
        self.assertEqual(
            check_ci_gate.evaluate(
                {
                    "SCOPE_RESULT": "success",
                    "COMMIT_RESULT": "success",
                    "GOVERNANCE_RESULT": "success",
                    "FRONTEND_REQUIRED": "false",
                    "FRONTEND_RESULT": "skipped",
                    "BACKEND_REQUIRED": "false",
                    "BACKEND_RESULT": "skipped",
                }
            ),
            [],
        )

    def test_missing_failed_cancelled_and_unexpected_skip_fail(self) -> None:
        values = {
            "SCOPE_RESULT": "success",
            "COMMIT_RESULT": "success",
            "GOVERNANCE_RESULT": "success",
            "FRONTEND_REQUIRED": "true",
            "FRONTEND_RESULT": "skipped",
            "BACKEND_REQUIRED": "false",
            "BACKEND_RESULT": "skipped",
        }
        errors = check_ci_gate.evaluate(values)
        self.assertTrue(any("required frontend" in error for error in errors))

        values["FRONTEND_RESULT"] = "cancelled"
        self.assertTrue(check_ci_gate.evaluate(values))
        values["FRONTEND_REQUIRED"] = ""
        values["FRONTEND_RESULT"] = "success"
        self.assertTrue(check_ci_gate.evaluate(values))


class BranchPolicyTests(unittest.TestCase):
    def test_feature_to_main_is_rejected(self) -> None:
        with self.assertRaisesRegex(check_branch_policy.PolicyError, "must come from staging"):
            check_branch_policy.check_pull_request(
                {"pull_request": pull_request(base="main", head="feat/search")}
            )

    def test_solo_maintainer_exception_does_not_call_reviews_api(self) -> None:
        with patch.dict(os.environ, {"WRITE_COLLABORATORS": json.dumps(["author"])}):
            with patch.object(check_branch_policy, "api") as api:
                check_branch_policy.check_pull_request({"pull_request": pull_request()})
        api.assert_not_called()

    def test_missing_reviewer_configuration_fails_closed(self) -> None:
        with patch.dict(os.environ, {"WRITE_COLLABORATORS": ""}):
            with self.assertRaisesRegex(check_branch_policy.PolicyError, "GOVERNANCE_WRITE_COLLABORATORS"):
                check_branch_policy.check_pull_request({"pull_request": pull_request()})

    def test_available_reviewer_must_approve_latest_head(self) -> None:
        reviews = [
            {
                "user": {"login": "reviewer"},
                "submitted_at": "2026-12-19T00:00:00Z",
                "state": "APPROVED",
                "commit_id": "previous-sha",
            }
        ]
        with patch.dict(
            os.environ,
            {"WRITE_COLLABORATORS": json.dumps(["author", "reviewer"])},
        ):
            with patch.object(check_branch_policy, "api", return_value=reviews):
                with self.assertRaisesRegex(check_branch_policy.PolicyError, "found 0"):
                    check_branch_policy.check_pull_request({"pull_request": pull_request()})

    def test_two_available_main_reviewers_require_two_approvals(self) -> None:
        reviews = [
            {
                "user": {"login": login},
                "submitted_at": f"2026-12-19T00:0{index}:00Z",
                "state": "APPROVED",
                "commit_id": "head-sha",
            }
            for index, login in enumerate(("reviewer-one", "reviewer-two"))
        ]
        with patch.dict(
            os.environ,
            {
                "WRITE_COLLABORATORS": json.dumps(
                    ["author", "reviewer-one", "reviewer-two"]
                )
            },
        ):
            with patch.object(check_branch_policy, "api", return_value=reviews):
                check_branch_policy.check_pull_request(
                    {"pull_request": pull_request(base="main", head="staging")}
                )

    def test_hotfix_to_main_requires_emergency_label(self) -> None:
        event = {"pull_request": pull_request(base="main", head="hotfix/urgent")}
        with self.assertRaisesRegex(check_branch_policy.PolicyError, "emergency-hotfix"):
            check_branch_policy.check_pull_request(event)
        event["pull_request"]["labels"] = [{"name": "emergency-hotfix"}]
        with patch.dict(os.environ, {"WRITE_COLLABORATORS": json.dumps(["author"])}):
            check_branch_policy.check_pull_request(event)

    def test_unassociated_protected_branch_push_is_detected(self) -> None:
        event = {
            "ref": "refs/heads/main",
            "after": "unreviewed-commit",
            "commits": [{"id": "unreviewed-commit"}],
        }
        with patch.object(check_branch_policy, "api", return_value=[]):
            with self.assertRaisesRegex(check_branch_policy.PolicyError, "Detected a push"):
                check_branch_policy.check_protected_push(event)

    def test_merged_staging_release_is_not_reported_as_a_direct_push(self) -> None:
        event = {
            "ref": "refs/heads/main",
            "after": "release-commit",
            "commits": [{"id": "release-commit"}],
        }
        linked_release = [
            {
                "merged_at": "2026-12-19T00:00:00Z",
                "base": {"ref": "main"},
                "head": {"ref": "staging"},
                "merge_commit_sha": "release-commit",
                "labels": [],
            }
        ]
        with patch.object(check_branch_policy, "api", return_value=linked_release):
            check_branch_policy.check_protected_push(event)


class CommitConventionTests(unittest.TestCase):
    def test_conventional_commit_examples_and_invalid_subject(self) -> None:
        self.assertTrue(SUBJECT.fullmatch("feat(client): add application form"))
        self.assertTrue(SUBJECT.fullmatch("fix(auth)!: correct session expiration"))
        self.assertFalse(SUBJECT.fullmatch("Add application form"))
        self.assertFalse(SUBJECT.fullmatch("Release to production"))


if __name__ == "__main__":
    unittest.main()
