"""Readiness logic fixtures."""

from __future__ import annotations

import json
from pathlib import Path

from lemmapilot_pr_watch.classifier import classify_pr
from lemmapilot_pr_watch.config import load_config
from lemmapilot_pr_watch.readiness import (
    analyze,
    check_accompanying_paper,
    check_downstream_lineage,
    check_missing_upstream_submission,
    check_pr,
    has_accompanying_paper_signal,
)

FIXTURES = Path(__file__).parent / "fixtures" / "prs.json"


def _enriched():
    cfg = load_config()
    prs = json.loads(FIXTURES.read_text(encoding="utf-8"))
    for p in prs:
        c = classify_pr(p, cfg)
        p["priority_tag"] = c.tag
        p["is_priority"] = c.is_priority
    return cfg, prs


def test_draft_ready_finding():
    cfg, prs = _enriched()
    draft = next(p for p in prs if p["number"] == 66)
    kinds = {f.kind for f in check_pr(draft, cfg)}
    assert "draft_ready" in kinds


def test_protected_pr_235868_left_alone():
    cfg, prs = _enriched()
    protected = next(p for p in prs if p["number"] == 235868)
    findings = check_pr(protected, cfg)
    assert len(findings) == 1
    assert findings[0].kind == "protected_pr"
    assert findings[0].protected is True


def test_ci_failing_and_stale():
    cfg, prs = _enriched()
    stale = next(p for p in prs if p["number"] == 999001)
    kinds = {f.kind for f in check_pr(stale, cfg)}
    assert "ci_failing" in kinds
    assert "stale_or_conflict" in kinds


def test_format_and_unanswered_review():
    cfg, prs = _enriched()
    fmt = next(p for p in prs if p["number"] == 248192)
    kinds = {f.kind for f in check_pr(fmt, cfg)}
    assert "format_proposal_check" in kinds
    assert "unanswered_review" in kinds


def test_merger_rejected_bsd_is_p0():
    cfg, prs = _enriched()
    bsd = next(p for p in prs if p["number"] == 274551)
    findings = check_pr(bsd, cfg)
    rejected = [f for f in findings if f.kind == "merger_rejected"]
    assert rejected
    assert rejected[0].severity == "P0"


def test_missing_upstream_submission():
    owner = {"repo": "ilakkmanoharan/YangMillsResearch", "number": 44, "title": "H2", "priority_tag": "yang-mills", "url": ""}
    f = check_missing_upstream_submission(
        owner, has_official_receipt=False, eligible_target=True, verified=True
    )
    assert f is not None
    assert f.severity == "P0"
    assert check_missing_upstream_submission(
        owner, has_official_receipt=True, eligible_target=True, verified=True
    ) is None


def test_downstream_lineage_missing():
    pr = {"repo": "lefttosolve2/open-math-agents", "number": 400903, "title": "H1 step", "body": "lease only", "priority_tag": "yang-mills"}
    f = check_downstream_lineage(pr, expected_parent_refs=["#336178"])
    assert f is not None
    assert f.kind == "missing_lineage"
    credited = dict(pr, body="Builds on parent #336178 by ilakkmanoharan")
    assert check_downstream_lineage(credited, expected_parent_refs=["#336178"]) is None


def test_analyze_orders_p0_first():
    cfg, prs = _enriched()
    findings = analyze(prs, cfg)
    assert findings
    assert findings[0]["severity"] in {"P0", "P1"}


def test_accompanying_paper_missing_and_present():
    cfg = load_config()
    research = {
        "repo": "ilakkmanoharan/YangMillsResearch",
        "number": 12,
        "title": "Yang-Mills mass gap reduction",
        "body": "Formal proof only.",
        "files": ["proofs/wpc-yang-mills.R1.H2.lean"],
        "priority_tag": "yang-mills",
        "url": "",
        "ci": {"state": "success"},
        "is_draft": False,
    }
    missing = check_accompanying_paper(research, cfg)
    assert missing is not None
    assert missing.kind == "missing_accompanying_paper"
    with_paper = dict(
        research,
        files=["proofs/wpc-yang-mills.R1.H2.lean", "paper/mass-gap.md"],
    )
    assert has_accompanying_paper_signal(with_paper)
    assert check_accompanying_paper(with_paper, cfg) is None
    with_pub = dict(
        research,
        body="## Associated publications\nhttps://arxiv.org/abs/1234.5678",
    )
    assert check_accompanying_paper(with_pub, cfg) is None
    cfg["readiness"] = {"accompanying_paper": {"enabled": False}}
    assert check_accompanying_paper(research, cfg) is None


def test_ci_summary_respects_combined_status_failure():
    from lemmapilot_pr_watch.discovery import _ci_summary

    checks = [{"name": "lint", "status": "completed", "conclusion": "success"}]
    summary = _ci_summary(checks, {"state": "failure"})
    assert summary["state"] == "failure"


def test_ci_summary_pending_combined():
    from lemmapilot_pr_watch.discovery import _ci_summary

    checks = [{"name": "lint", "status": "completed", "conclusion": "success"}]
    summary = _ci_summary(checks, {"state": "pending"})
    assert summary["state"] == "pending"
