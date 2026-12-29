"""Private repo names/URLs/titles must never leak into public outputs."""

from __future__ import annotations

import json

import pytest

from lemmapilot_pr_watch.alerts import render_batch
from lemmapilot_pr_watch.config import load_config
from lemmapilot_pr_watch.privacy import (
    PRIVATE_PLACEHOLDER,
    PRIVATE_TITLE_PLACEHOLDER,
    PRIVATE_URL_PLACEHOLDER,
    assert_no_private_leak,
    contains_private_leak,
    public_safe_finding,
    public_safe_pr,
    public_safe_structure,
    redact_text,
)


def _cfg_with_private(name: str = "ilakkmanoharan/secret-lab-xyz"):
    cfg = load_config()
    cfg["_private_watch_repos"] = [name]
    return cfg, name


def test_redact_repo_and_url_in_text():
    cfg, private = _cfg_with_private()
    text = (
        f"See https://github.com/{private}/pull/42 and {private}#42 "
        f"api.github.com/repos/{private}/pulls/42"
    )
    out = redact_text(cfg, text)
    assert private not in out
    assert PRIVATE_PLACEHOLDER in out or PRIVATE_URL_PLACEHOLDER in out
    assert contains_private_leak(cfg, out) == []


def test_public_safe_pr_redacts_title_url_body():
    cfg, private = _cfg_with_private()
    entry = {
        "repo": private,
        "number": 7,
        "title": "Secret Yang-Mills work",
        "body": f"details in {private}",
        "url": f"https://github.com/{private}/pull/7",
        "private": True,
        "files": ["proofs/x.lean"],
        "head_ref": "secret-branch",
        "head_sha": "abcdef1234567890",
        "priority_tag": "yang-mills",
    }
    safe = public_safe_pr(cfg, entry)
    blob = json.dumps(safe)
    assert private not in blob
    assert safe["repo"] == PRIVATE_PLACEHOLDER
    assert safe["url"] == PRIVATE_URL_PLACEHOLDER
    assert safe["title"] == PRIVATE_TITLE_PLACEHOLDER
    assert_no_private_leak(cfg, safe, context="pr")


def test_alert_batch_does_not_link_private_url():
    cfg, private = _cfg_with_private()
    findings = [
        {
            "severity": "P0",
            "kind": "draft_ready",
            "repo": private,
            "number": 9,
            "title": "hidden",
            "blocker": f"Draft ready on {private}",
            "next_action": "mark ready",
            "priority_tag": "bsd",
            "url": f"https://github.com/{private}/pull/9",
            "protected": False,
        }
    ]
    body = render_batch(findings, run_kind="priority", config=cfg)
    assert private not in body
    assert f"https://github.com/{private}" not in body
    assert_no_private_leak(cfg, body, context="alert")


def test_artifact_structure_scrub():
    cfg, private = _cfg_with_private()
    payload = {
        "prs": [
            {
                "repo": private,
                "number": 1,
                "title": "x",
                "url": f"https://github.com/{private}/pull/1",
                "is_draft": True,
                "priority_tag": "other",
            }
        ],
        "note": f"watched {private}",
    }
    safe = public_safe_structure(cfg, payload)
    assert_no_private_leak(cfg, safe, context="artifact")
    with pytest.raises(AssertionError):
        assert_no_private_leak(cfg, payload, context="raw")


def test_finding_redaction():
    cfg, private = _cfg_with_private()
    f = public_safe_finding(
        cfg,
        {
            "repo": private,
            "number": 3,
            "title": "t",
            "blocker": f"fail in {private}",
            "next_action": "fix",
            "url": f"https://github.com/{private}/pull/3",
            "kind": "ci_failing",
            "severity": "P1",
        },
    )
    assert private not in json.dumps(f)
