"""Offline stdlib regression tests for privacy, receipts, merge and submission gates."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from lemmapilot_pr_watch.actions import refresh_stale_branch, open_prepared_submission
from lemmapilot_pr_watch.alerts import render_batch, deliver
from lemmapilot_pr_watch.cli import _write_public_artifact, _compact_snapshot
from lemmapilot_pr_watch.config import load_config, all_watch_repos
from lemmapilot_pr_watch.discovery import _ci_summary, discover
from lemmapilot_pr_watch.github_client import GitHubClient
from lemmapilot_pr_watch.guardrails import check_action, GuardrailResult
from lemmapilot_pr_watch.owner_merge import _ci_ok, eligible_for_owner_merge, run_owner_merge_sweep
from lemmapilot_pr_watch.privacy import assert_no_private_leak, public_safe_pr, public_safe_finding, public_safe_structure
from lemmapilot_pr_watch.watcher import has_official_receipt

UP = "lefttosolve2/open-math-agents"
AUTHOR = "ilakkmanoharan"
HEAD_REPO = AUTHOR + "/open-math-agents"
HEAD = "a" * 40
TARGET = "proofs/example.H2.lean"
RAW = b"theorem fixture : True := trivial\n"
DIGEST = hashlib.sha256(RAW).hexdigest()
BLOB = hashlib.sha1(b"blob " + str(len(RAW)).encode() + b"\0" + RAW).hexdigest()


def pr_fixture():
    return {
        "number": 42,
        "state": "open",
        "draft": False,
        "merged": False,
        "user": {"login": AUTHOR},
        "changed_files": 1,
        "head": {
            "sha": HEAD,
            "ref": "feature",
            "repo": {
                "full_name": HEAD_REPO,
                "private": False,
                "owner": {"login": AUTHOR},
            },
        },
        "base": {"ref": "main", "repo": {"full_name": UP, "private": False}},
        "mergeable_state": "behind",
        "title": "Basic document",
        "body": "",
    }


def receipt_client():
    c = Mock()
    c.get_pull.return_value = pr_fixture()
    c.get_pull_file_records.return_value = [{"filename": TARGET, "status": "added", "sha": BLOB}]
    c.get_content_bytes.return_value = RAW, BLOB
    return c


def receipt(c, url="https://github.com/" + UP + "/pull/42", **overrides):
    kw = dict(child_target=TARGET, upstream_repo=UP, author=AUTHOR, source_sha256=DIGEST)
    kw.update(overrides)
    return has_official_receipt(c, url, **kw)


class HandoffSafety(unittest.TestCase):
    def setUp(self):
        self.config = load_config()
        self.config["_private_watch_repos"] = ["example/private-research"]

    def test_private_identifiers_cannot_reach_public_surfaces(self):
        secret = "unpublished-atomic-theorem-Q9"
        rec = {
            "repo": "example/private-research",
            "private": True,
            "_public_observed": True,
            "number": 998876,
            "title": secret,
            "body": secret,
            "head_sha": "d" * 40,
            "head_repo": secret,
            "head_ref": secret,
            "base_ref": secret,
            "labels": [secret],
            "files": [secret],
            "batch_file_verdicts": [{"path": secret}],
            "priority_tag": "yang-mills",
            "kind": "draft_ready",
            "blocker": secret,
            "next_action": secret,
            "extra": {"derived": secret},
            "is_draft": True,
        }
        data = {
            "prs": [rec],
            "findings": [rec],
            "parent_watch": [{"parent_ref": UP + "#42", "child_target": secret, "receipt": secret}],
            secret: secret,
        }
        safe = public_safe_structure(self.config, data)
        self.assertNotIn(secret, json.dumps(safe))
        self.assertNotIn("998876", json.dumps(safe))
        self.assertEqual(safe["prs"], [])
        self.assertEqual(safe["parent_watch"], [])
        self.assertNotIn(
            secret,
            render_batch([rec], parent_alerts=data["parent_watch"], config=self.config),
        )
        snapshot = _compact_snapshot(self.config, [rec], [rec], data["parent_watch"])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "snapshot.json"
            _write_public_artifact(self.config, snapshot, path)
            self.assertNotIn(secret, path.read_text())
        self.assertNotIn("example/private-research", all_watch_repos(self.config))
        self.assertTrue(
            public_safe_pr(
                self.config,
                {**rec, "repo": UP, "private": False, "head_repo": "example/private-research"},
            )["private"]
        )

    def test_public_projection_drops_unsafe_fields(self):
        r = {
            "repo": UP,
            "private": False,
            "_public_observed": True,
            "number": 42,
            "title": "Public Yang-Mills reduction",
            "head_repo": "author/public-fork",
            "head_ref": "feature-branch",
            "base_ref": "main",
            "labels": ["do-not-export"],
            "batch_file_verdicts": [{"path": "proofs/secret.lean"}],
            "kind": "ci_failing",
            "blocker": "CI state=failure",
            "ci": {"state": "success"},
            "extra": {"do-not-export": "payload"},
        }
        finding = public_safe_finding(self.config, r)
        pr = public_safe_pr(self.config, r)
        blob = json.dumps({"finding": finding, "pr": pr})
        self.assertNotIn("do-not-export", blob)
        self.assertNotIn("author/public-fork", blob)
        self.assertNotIn("batch_file_verdicts", blob)
        self.assertNotIn("labels", blob)
        self.assertEqual(pr["url"], "https://github.com/" + UP + "/pull/42")
        self.assertIn("head_ref", pr)
        self.assertTrue(public_safe_pr(self.config, {**r, "_public_observed": False})["private"])

    def test_errors_do_not_repeat_private_payload(self):
        with self.assertRaisesRegex(AssertionError, "Public export refused|public export refused") as cm:
            assert_no_private_leak(
                self.config, {"x": "example/private-research"}, context="unregistered-secret"
            )
        self.assertNotIn("private-research", str(cm.exception))
        self.assertNotIn("unregistered-secret", str(cm.exception))
        self.assertNotIn(
            "secret",
            GitHubClient(redact_config=self.config)._safe_err("GET", "/private/secret", 403, "secret"),
        )

    def test_combined_ci_fails_closed(self):
        green = [{"status": "completed", "conclusion": "success"}]
        for state, expected in [
            ("failure", "failure"),
            ("error", "failure"),
            ("pending", "pending"),
            ("success", "success"),
            ("surprise", "unknown"),
        ]:
            with self.subTest(state=state):
                self.assertEqual(_ci_summary(green, {"state": state})["state"], expected)
        self.assertEqual(_ci_summary(green, None)["state"], "unknown")
        self.assertEqual(
            _ci_summary(green + [{"status": "completed", "conclusion": "skipped"}], {"state": "success"})[
                "state"
            ],
            "unknown",
        )
        self.assertEqual(
            _ci_summary(
                green + [{"status": "completed", "conclusion": "action_required"}],
                {"state": "success"},
            )["state"],
            "failure",
        )
        self.assertEqual(
            _ci_summary(green, {"state": "success", "statuses": [{"state": "failure"}]})["state"],
            "failure",
        )

    def test_exact_receipt_positive_and_pinned_read(self):
        c = receipt_client()
        self.assertTrue(receipt(c))
        c.get_content_bytes.assert_called_once_with(AUTHOR, "open-math-agents", TARGET, HEAD)

    def test_receipt_rejects_site_fork_substring_or_missing_identity(self):
        for url in [
            "https://lefttosolve.com/p/example",
            "https://example.com/https://github.com/" + UP + "/pull/42",
            "https://github.com.evil.test/" + UP + "/pull/42",
            "https://github.com/" + HEAD_REPO + "/pull/42",
            "https://github.com/" + UP + "/pull/42?x=y",
            "proofs/example.H2.lean",
        ]:
            with self.subTest(url=url):
                self.assertFalse(receipt(receipt_client(), url))
        for fields in [
            {"author": None},
            {"child_target": None},
            {"source_sha256": None},
            {"child_target": "proofs/example.*"},
        ]:
            self.assertFalse(receipt(receipt_client(), **fields))

    def test_receipt_rejects_wrong_author_path_bytes_head_and_closure(self):
        for mutation in ("author", "base", "head", "prefix", "removed", "bytes", "count", "closed", "draft"):
            c = receipt_client()
            p = c.get_pull.return_value
            if mutation == "author":
                p["user"]["login"] = "different"
            if mutation == "base":
                p["base"]["repo"]["full_name"] = HEAD_REPO
            if mutation == "head":
                p["head"]["sha"] = "bad"
            if mutation == "prefix":
                c.get_pull_file_records.return_value[0]["filename"] = TARGET + "x"
            if mutation == "removed":
                c.get_pull_file_records.return_value[0]["status"] = "removed"
            if mutation == "bytes":
                c.get_content_bytes.return_value = b"altered", BLOB
            if mutation == "count":
                p["changed_files"] = 2
            if mutation == "closed":
                p["state"] = "closed"
            if mutation == "draft":
                p["draft"] = True
            with self.subTest(mutation=mutation):
                self.assertFalse(receipt(c))

    def test_actions_default_dry_run_and_opt_in_cannot_open_gate(self):
        cfg = copy.deepcopy(self.config)
        self.assertFalse(check_action("refresh_stale_branch", cfg).allowed)
        cfg["actions"].update(
            dry_run=False,
            refresh_stale_branch=True,
            open_prepared_submission=True,
            owner_merge_sweep=True,
        )
        for action in ("refresh_stale_branch", "open_prepared_submission", "owner_merge_sweep", "mark_draft_ready"):
            self.assertFalse(check_action(action, cfg).allowed)
        # Without opt-in live validation / token, writes still refuse safely.
        c = Mock()
        self.assertFalse(refresh_stale_branch(c, self.config, UP, number=42)["ok"])
        self.assertFalse(
            open_prepared_submission(c, self.config, upstream_repo=UP, target=TARGET, head="foo", title="x")[
                "ok"
            ]
        )
        self.assertFalse(
            eligible_for_owner_merge(c, self.config, {}, default_branch="main", all_prs=[], findings=[])[0]
        )

    def test_fork_refresh_plan_validates_live_owner_head_and_has_no_fallback(self):
        c = Mock()
        old = pr_fixture()
        new = copy.deepcopy(old)
        new["head"]["sha"] = "b" * 40
        c.get_pull.side_effect = [old, new]
        pr = {"head_repo": HEAD_REPO, "head_sha": HEAD, "head_ref": "feature"}
        with patch(
            "lemmapilot_pr_watch.actions.check_action",
            return_value=GuardrailResult(True, "fixture", "refresh_stale_branch"),
        ):
            result = refresh_stale_branch(c, self.config, UP, number=42, pr=pr, refreshed_heads=set())
            self.assertTrue(result["ok"])
            c.update_pr_branch_with_sha.assert_called_once_with(
                "lefttosolve2", "open-math-agents", 42, HEAD
            )
            c.merge_upstream_into_head.assert_not_called()
            c = Mock()
            bad = pr_fixture()
            bad["head"]["repo"]["owner"]["login"] = "lefttosolve2"
            c.get_pull.return_value = bad
            self.assertFalse(refresh_stale_branch(c, self.config, UP, number=42, pr=pr)["ok"])
            c.update_pr_branch_with_sha.assert_not_called()
            c = Mock()
            c.get_pull.return_value = old
            c.update_pr_branch_with_sha.side_effect = RuntimeError("failure")
            self.assertFalse(refresh_stale_branch(c, self.config, UP, number=42, pr=pr)["ok"])
            c.merge_upstream_into_head.assert_not_called()

    def test_generic_title_path_only_priority(self):
        c = Mock()
        c.get_repo.return_value = {"private": False, "visibility": "public"}
        c.get.return_value = {"items": [{"number": 42, "title": "generic"}]}
        c.get_pull.return_value = pr_fixture()
        c.get_pull_files.return_value = ["proofs/wpc-yang-mills.R1.H2.lean"]
        c.get_issue_comments.return_value = []
        c.get_reviews.return_value = []
        c.get_combined_status.return_value = {"state": "success", "statuses": [], "total_count": 0}
        c.get_check_runs.return_value = [{"status": "completed", "conclusion": "success"}]
        rows = discover(c, self.config, priority_only=True)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["priority_tag"], "yang-mills")
        self.assertGreaterEqual(c.get_pull_files.call_count, 1)

    def test_private_head_and_unknown_repository_never_deep_fetch(self):
        c = Mock()
        c.get_repo.return_value = {"private": False, "visibility": "public"}
        c.get.return_value = {"items": [{"number": 42, "title": "generic"}]}
        p = pr_fixture()
        p["head"]["repo"]["private"] = True
        c.get_pull.return_value = p
        self.assertEqual(discover(c, self.config, priority_only=True), [])
        c.get_pull_files.assert_not_called()
        c.get_repo.return_value = None
        self.assertEqual(discover(c, self.config, priority_only=True), [])

    def test_unknown_ci_keyword_has_no_merge_authority(self):
        self.assertFalse(_ci_ok({"head_sha": HEAD, "ci": {"state": "unknown"}, "body": "verified kernel check"})[0])
        self.assertFalse(_ci_ok({"ci": {"state": "success"}})[0])
        self.assertTrue(_ci_ok({"head_sha": HEAD, "ci": {"state": "success"}})[0])

    def test_owner_merge_requires_author_and_rejects_unresolved_threads(self):
        c = Mock()
        pr = {
            "repo": "ilakkmanoharan/YangMillsResearch",
            "number": 7,
            "author": AUTHOR,
            "is_draft": False,
            "base_ref": "main",
            "mergeable": True,
            "mergeable_state": "clean",
            "head_sha": HEAD,
            "ci": {"state": "success"},
            "body": "",
            "title": "ok",
            "reviews": [],
        }
        c.graphql.return_value = {
            "repository": {"pullRequest": {"reviewThreads": {"nodes": [{"isResolved": False}]}}}
        }
        ok, reason = eligible_for_owner_merge(
            c, self.config, pr, default_branch="main", all_prs=[pr], findings=[]
        )
        self.assertFalse(ok)
        self.assertIn("unresolved", reason)
        missing = dict(pr)
        missing.pop("author")
        self.assertFalse(
            eligible_for_owner_merge(
                c, self.config, missing, default_branch="main", all_prs=[missing], findings=[]
            )[0]
        )

    def test_submission_requires_hash_verification_and_known_occupancy(self):
        c = Mock()
        with patch(
            "lemmapilot_pr_watch.actions.check_action",
            return_value=GuardrailResult(True, "fixture", "open_prepared_submission"),
        ), patch("lemmapilot_pr_watch.actions.cross_repo_token", return_value="token"):
            c.get.side_effect = [
                {"total_count": 0},  # occupancy search after path check
            ]
            c.path_occupied_on_default.return_value = False
            self.assertFalse(
                open_prepared_submission(
                    c,
                    self.config,
                    upstream_repo=UP,
                    target=TARGET,
                    head=f"{AUTHOR}:branch",
                    title="x",
                )["ok"]
            )
            c.path_occupied_on_default.side_effect = RuntimeError("boom")
            refused = open_prepared_submission(
                c,
                self.config,
                upstream_repo=UP,
                target=TARGET,
                head=f"{AUTHOR}:branch",
                title="x",
                content_sha256=DIGEST,
                verified=True,
            )
            self.assertFalse(refused["ok"])
            self.assertIn("Occupancy unknown", refused["reason"])

    def test_alert_delivery_writes_summary_and_may_update_tracking_issue(self):
        c = Mock()
        c.list_open_issues_by_title.return_value = []
        cfg = copy.deepcopy(self.config)
        cfg["alerts"]["email_enabled"] = False
        with patch("lemmapilot_pr_watch.alerts.write_job_summary") as summary, patch(
            "lemmapilot_pr_watch.alerts.upsert_tracking_issue"
        ) as upsert:
            deliver(c, cfg, [], [], run_kind="priority", write_issue=True)
            summary.assert_called_once()
            upsert.assert_called_once()

    def test_scheduled_workflows_restored(self):
        for name in ("priority-watch", "hourly-scan", "daily-digest"):
            source = (Path(__file__).parents[1] / ".github" / "workflows" / (name + ".yml")).read_text()
            self.assertIn("cron:", source)
            self.assertNotIn("if: ${{ false }}", source)
            self.assertIn("secrets.", source)
            self.assertNotIn("pull-requests: write", source)
            self.assertNotIn("LEMMAPILOT_PREPARED_SUBMISSIONS", source)
            self.assertNotIn("--actions", source)
            self.assertNotIn("--owner-merge", source)

    def test_cli_cross_repo_client_read_only_and_prepared_metadata_not_used(self):
        from lemmapilot_pr_watch.cli import _clients
        cfg = copy.deepcopy(self.config)
        cfg["actions"].update(dry_run=False, open_prepared_submission=True)
        cfg["prepared_submissions"] = [{"target": "private sentinel"}]
        with patch.dict("os.environ", {"CROSS_REPO_TOKEN": "test-cross", "GITHUB_TOKEN": "test-local"}):
            cross, local = _clients(cfg)
            self.assertFalse(cross.allow_writes)
            self.assertTrue(local.allow_writes)
            self.assertEqual(cfg["prepared_submissions"], [])


if __name__ == "__main__":
    unittest.main()
