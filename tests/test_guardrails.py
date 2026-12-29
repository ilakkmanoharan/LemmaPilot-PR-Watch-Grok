"""Guardrail tests: dry-run defaults and hard bans."""

from __future__ import annotations

from lemmapilot_pr_watch.actions import (
    apply_safe_actions_for_findings,
    is_batch_pr,
    mark_draft_ready,
    open_prepared_submission,
    refresh_stale_branch,
)
from lemmapilot_pr_watch.alerts import batch_fingerprint, should_send_email
from lemmapilot_pr_watch.config import load_config
from lemmapilot_pr_watch.guardrails import CENTRAL_WORKER_ACTIONS, FORBIDDEN_ACTIONS, GuardrailResult, check_action
from unittest.mock import patch
from lemmapilot_pr_watch.outreach import draft_maintainer_message, write_drafts


class _DummyClient:
    def mark_pr_ready(self, *a, **k):  # noqa: ANN001
        raise AssertionError("should not be called in dry-run")

    def update_pr_branch_with_sha(self, *a, **k):  # noqa: ANN001
        raise AssertionError("should not be called in dry-run")

    def update_pr_branch(self, *a, **k):  # noqa: ANN001
        raise AssertionError("should not be called in dry-run")

    def create_pull(self, *a, **k):  # noqa: ANN001
        raise AssertionError("should not be called in dry-run")

    def get(self, *a, **k):  # noqa: ANN001
        return {"total_count": 0, "items": []}

    def path_occupied_on_default(self, *a, **k):  # noqa: ANN001
        return False

    def get_contents(self, *a, **k):  # noqa: ANN001
        return {"type": "file", "path": "proofs/x.lean"}


def test_forbidden_action_classes():
    cfg = load_config()
    for action in FORBIDDEN_ACTIONS:
        r = check_action(action, cfg)
        assert not r.allowed


def test_never_force_push_or_fake_math():
    cfg = load_config()
    assert not check_action("refresh_stale_branch", cfg, force=True).allowed
    assert not check_action("open_prepared_submission", cfg, alters_math=True).allowed
    assert not check_action("open_prepared_submission", cfg, fakes_proof=True).allowed
    assert not check_action("open_prepared_submission", cfg, suppresses_sorry=True).allowed
    assert not check_action("open_prepared_submission", cfg, relabels_verify=True).allowed
    assert not check_action("open_prepared_submission", cfg, bypasses_lease=True).allowed
    assert not check_action("open_prepared_submission", cfg, duplicates_target=True).allowed


def test_protected_235868():
    cfg = load_config()
    r = check_action(
        "mark_draft_ready",
        cfg,
        repo="lefttosolve2/open-math-agents",
        number=235868,
    )
    assert not r.allowed
    assert "Protected" in r.reason


def test_dry_run_blocks_writes():
    cfg = load_config()
    assert cfg["actions"]["dry_run"] is True
    client = _DummyClient()
    out = mark_draft_ready(client, cfg, "ilakkmanoharan/open-math-agents", 66)
    assert out["ok"] is False
    assert out.get("dry_run") is True
    out2 = refresh_stale_branch(
        client,
        cfg,
        "lefttosolve2/open-math-agents",
        number=999,
        pr={"title": "x", "head_ref": "x", "head_sha": "abc"},
    )
    assert out2["ok"] is False


def test_batch_pr_not_refreshed():
    cfg = load_config()
    cfg = {**cfg, "actions": {**cfg["actions"], "dry_run": False, "refresh_stale_branch": True}}
    client = _DummyClient()
    pr = {"title": "[batch] Two reductions", "head_ref": "b", "head_sha": "abc"}
    assert is_batch_pr(pr)
    with patch("lemmapilot_pr_watch.actions.check_action", return_value=GuardrailResult(True, "isolated fixture", "refresh_stale_branch")):
        out = refresh_stale_branch(
            client, cfg, "lefttosolve2/open-math-agents", number=305626, pr=pr, refreshed_heads=set()
        )
    assert out.get("skipped")
    assert "batch" in out["reason"].lower()


def test_one_refresh_per_head():
    cfg = load_config()
    cfg = {**cfg, "actions": {**cfg["actions"], "dry_run": False, "refresh_stale_branch": True}}
    sha = "a" * 40
    head_repo = "ilakkmanoharan/open-math-agents"
    live = {
        "state": "open",
        "user": {"login": "ilakkmanoharan"},
        "title": "stale",
        "mergeable_state": "behind",
        "head": {
            "sha": sha,
            "ref": "feature",
            "repo": {"full_name": head_repo, "owner": {"login": "ilakkmanoharan"}},
        },
        "base": {"repo": {"full_name": "lefttosolve2/open-math-agents"}},
    }
    updated = {
        **live,
        "head": {**live["head"], "sha": "b" * 40},
    }

    class _Once:
        def __init__(self) -> None:
            self.calls = 0

        def update_pr_branch_with_sha(self, *a, **k):  # noqa: ANN001
            return {"message": "ok"}

        def get_pull(self, *a, **k):  # noqa: ANN001
            self.calls += 1
            # First call validates live head; second observes a new SHA.
            return live if self.calls % 2 == 1 else updated

    heads: set[str] = set()
    client = _Once()
    pr = {"title": "stale", "head_ref": "feature", "head_sha": sha, "head_repo": head_repo}
    with patch("lemmapilot_pr_watch.actions.check_action", return_value=GuardrailResult(True, "isolated fixture", "refresh_stale_branch")):
        r1 = refresh_stale_branch(
            client, cfg, "lefttosolve2/open-math-agents", number=1, pr=pr, refreshed_heads=heads
        )
        r2 = refresh_stale_branch(
            client, cfg, "lefttosolve2/open-math-agents", number=2, pr=pr, refreshed_heads=heads
        )
    assert r1["ok"] is True
    assert r2.get("skipped")


def test_ci_failing_does_not_refresh():
    cfg = load_config()
    cfg = {**cfg, "actions": {**cfg["actions"], "dry_run": False, "refresh_stale_branch": True}}
    findings = [
        {
            "kind": "ci_failing",
            "repo": "lefttosolve2/open-math-agents",
            "number": 1,
            "protected": False,
        }
    ]
    results = apply_safe_actions_for_findings(_DummyClient(), cfg, findings, {})
    assert results[0].get("skipped")


def test_open_submission_never_ok_for_noop_without_token(monkeypatch):
    cfg = load_config()
    cfg = {**cfg, "actions": {**cfg["actions"], "dry_run": False, "open_prepared_submission": True}}
    monkeypatch.delenv("CROSS_REPO_TOKEN", raising=False)
    monkeypatch.delenv("LEMMAPILOT_CROSS_REPO_TOKEN", raising=False)
    out = open_prepared_submission(
        _DummyClient(),
        cfg,
        upstream_repo="lefttosolve2/open-math-agents",
        target="proofs/x.lean",
        head="ilakkmanoharan:prepared",
        title="[batch] x",
    )
    assert out["ok"] is False
    assert "Central hourly worker" in out["reason"]


def test_prepared_submission_requires_file_on_head(monkeypatch):
    from lemmapilot_pr_watch.actions import process_prepared_submissions

    digest = "a" * 64
    cfg = load_config()
    cfg = {
        **cfg,
        "actions": {**cfg["actions"], "dry_run": True, "open_prepared_submission": False},
        "prepared_submissions": [
            {
                "upstream": "lefttosolve2/open-math-agents",
                "target": "proofs/demo.R1.H1.lean",
                "head": "ilakkmanoharan:prepared-h1",
                "title": "[batch] demo H1",
                "content_sha256": digest,
                "verified": True,
            }
        ],
    }

    class _Missing(_DummyClient):
        def get_contents(self, *a, **k):  # noqa: ANN001
            return None

    children = [
        {
            "child_node": "demo.R1.H1",
            "candidate_paths": ["proofs/demo.R1.H1.lean"],
            "status": "free_prepared",
        }
    ]
    out = process_prepared_submissions(_Missing(), cfg, children=children)
    assert out and out[0]["ok"] is False
    assert "missing" in out[0]["reason"].lower()


def test_prepared_submission_dry_run_reports_would_submit():
    import hashlib

    from lemmapilot_pr_watch.actions import process_prepared_submissions

    raw = b"theorem demo : True := trivial\n"
    digest = hashlib.sha256(raw).hexdigest()
    tip = "c" * 40

    class _Ready(_DummyClient):
        def get(self, path, params=None):  # noqa: ANN001
            if "/branches/" in path:
                return {"commit": {"sha": tip}}
            return {"total_count": 0, "items": []}

        def get_content_bytes(self, *a, **k):  # noqa: ANN001
            return raw, "blob"

    cfg = load_config()
    cfg = {
        **cfg,
        "prepared_submissions": [
            {
                "upstream": "lefttosolve2/open-math-agents",
                "target": "proofs/demo.R1.H1.lean",
                "head": "ilakkmanoharan:prepared-h1",
                "title": "[batch] demo H1",
                "content_sha256": digest,
                "verified": True,
            }
        ],
    }
    children = [
        {
            "child_node": "demo.R1.H1",
            "candidate_paths": ["proofs/demo.R1.H1.lean"],
            "status": "free_prepared",
        }
    ]
    out = process_prepared_submissions(_Ready(), cfg, children=children)
    assert out and out[0].get("would_submit") is True
    assert out[0]["ok"] is False
    assert "Would submit" in out[0]["report"]


def test_occupied_child_does_not_open_prepared():
    from lemmapilot_pr_watch.actions import process_prepared_submissions

    cfg = load_config()
    cfg = {
        **cfg,
        "prepared_submissions": [
            {
                "upstream": "lefttosolve2/open-math-agents",
                "target": "proofs/demo.R1.H1.lean",
                "head": "ilakkmanoharan:prepared-h1",
                "content_sha256": "b" * 64,
                "verified": True,
            }
        ],
    }
    children = [
        {
            "child_node": "demo.R1.H1",
            "candidate_paths": ["proofs/demo.R1.H1.lean"],
            "status": "occupied_by_other",
        }
    ]
    out = process_prepared_submissions(_DummyClient(), cfg, children=children)
    assert out and out[0].get("skipped")
    assert "not free" in out[0]["reason"]


def test_occupied_target_refused(monkeypatch):
    cfg = load_config()
    cfg = {**cfg, "actions": {**cfg["actions"], "dry_run": False, "open_prepared_submission": True}}
    monkeypatch.setenv("CROSS_REPO_TOKEN", "fake")

    class _Occ(_DummyClient):
        def path_occupied_on_default(self, *a, **k):  # noqa: ANN001
            return True

    out = open_prepared_submission(
        _Occ(),
        cfg,
        upstream_repo="lefttosolve2/open-math-agents",
        target="proofs/x.lean",
        head="ilakkmanoharan:prepared",
        title="x",
        content_sha256="c" * 64,
        verified=True,
    )
    assert out["ok"] is False
    assert "Central hourly worker" in out["reason"]


def test_outreach_never_auto_sends(tmp_path):
    cfg = load_config()
    assert cfg["outreach"]["auto_send"] is False
    paths = write_drafts(
        [
            {
                "severity": "P0",
                "repo": "a/b",
                "number": 1,
                "priority_tag": "bsd",
                "blocker": "x",
                "next_action": "y",
            }
        ],
        tmp_path,
        cfg,
    )
    text = paths["maintainer"].read_text(encoding="utf-8")
    assert "DRAFT" in text
    assert "NOT been sent" in text
    msg = draft_maintainer_message([])
    assert "DRAFT" in msg


def test_email_dedupe_skips_unchanged_priority():
    fp = batch_fingerprint([{"kind": "a", "repo": "r", "number": 1, "blocker": "b"}], [])
    assert should_send_email(run_kind="priority", fp=fp, state={"last_email_fp_by_kind": {"priority": fp}}) is False
    assert should_send_email(run_kind="priority", fp=fp, state={}) is True
    assert should_send_email(run_kind="daily-digest", fp=fp, state={"last_email_fp_by_kind": {"priority": fp}}) is True
    # Priority and hourly must not share one fingerprint slot.
    assert (
        should_send_email(
            run_kind="priority",
            fp=fp,
            state={"last_email_fp_by_kind": {"hourly": fp}, "last_email_fp": fp, "last_email_run_kind": "hourly"},
        )
        is True
    )


def test_mark_pr_ready_uses_graphql_and_verifies():
    from lemmapilot_pr_watch.github_client import GitHubClient

    calls: list[str] = []

    class _Sess:
        headers: dict = {}

        def request(self, method, url, params=None, json=None, timeout=60):  # noqa: ANN001
            class R:
                status_code = 200
                content = b"{}"
                text = "{}"
                headers = {}

                def json(self):
                    if "/pulls/" in url and method == "GET":
                        return {"draft": False, "number": 1}
                    return {}

            return R()

        def post(self, url, json=None, timeout=60):  # noqa: ANN001
            calls.append(json.get("query", "") if json else "")

            class R:
                status_code = 200
                text = "{}"
                headers = {}

                def json(self_inner):
                    q = (json or {}).get("query", "")
                    if "markPullRequestReadyForReview" in q:
                        return {
                            "data": {
                                "markPullRequestReadyForReview": {
                                    "pullRequest": {"number": 1, "isDraft": False, "url": "u"}
                                }
                            }
                        }
                    return {
                        "data": {
                            "repository": {"pullRequest": {"id": "PR_kw", "isDraft": True}}
                        }
                    }

            return R()

    client = GitHubClient(token="x", session=_Sess(), respect_rate_limit=False, allow_writes=True)
    out = client.mark_pr_ready("o", "r", 1)
    assert out["verified_draft"] is False
    assert any("markPullRequestReadyForReview" in q for q in calls)


def test_all_variable_overrides_cannot_activate_central_worker_actions():
    cfg = load_config()
    cfg["actions"].update(dry_run=False, **{action: True for action in CENTRAL_WORKER_ACTIONS})
    for action in CENTRAL_WORKER_ACTIONS:
        assert not check_action(action, cfg).allowed
