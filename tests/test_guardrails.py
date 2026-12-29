"""Guardrail tests: dry-run defaults and hard bans."""

from __future__ import annotations

from lemmapilot_pr_watch.actions import mark_draft_ready, open_prepared_submission, refresh_stale_branch
from lemmapilot_pr_watch.config import load_config
from lemmapilot_pr_watch.guardrails import FORBIDDEN_ACTIONS, check_action
from lemmapilot_pr_watch.outreach import draft_maintainer_message, write_drafts


class _DummyClient:
    def mark_pr_ready(self, *a, **k):  # noqa: ANN001
        raise AssertionError("should not be called in dry-run")

    def merge_upstream_into_head(self, *a, **k):  # noqa: ANN001
        raise AssertionError("should not be called in dry-run")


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
        client, cfg, "lefttosolve2/open-math-agents", head_ref="x", base_ref="main"
    )
    assert out2["ok"] is False


def test_occupied_target_refused():
    cfg = load_config()
    cfg = {**cfg, "actions": {**cfg["actions"], "dry_run": False, "open_prepared_submission": True}}
    out = open_prepared_submission(cfg, target="proofs/x.lean", prepared_branch="b", occupied=True)
    assert out["ok"] is False
    assert "occupied" in out["reason"].lower()


def test_outreach_never_auto_sends(tmp_path):
    cfg = load_config()
    assert cfg["outreach"]["auto_send"] is False
    paths = write_drafts([{"severity": "P0", "repo": "a/b", "number": 1, "priority_tag": "bsd", "blocker": "x", "next_action": "y"}], tmp_path, cfg)
    text = paths["maintainer"].read_text(encoding="utf-8")
    assert "DRAFT" in text
    assert "NOT been sent" in text
    msg = draft_maintainer_message([])
    assert "DRAFT" in msg
