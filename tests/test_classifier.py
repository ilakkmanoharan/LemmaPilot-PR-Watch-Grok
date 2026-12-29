"""Classifier fixtures: yang-mills, bsd, collatz, other."""

from __future__ import annotations

import json
from pathlib import Path

from lemmapilot_pr_watch.classifier import classify_pr, classify_text, sort_by_priority
from lemmapilot_pr_watch.config import load_config

FIXTURES = Path(__file__).parent / "fixtures" / "prs.json"


def test_yang_mills_patterns():
    cfg = load_config()
    c = classify_text("reductions/wpc-yang-mills-existence-and-mass-gap.R1.lean", cfg)
    assert c.tag == "yang-mills"
    assert c.is_priority


def test_bsd_patterns():
    cfg = load_config()
    c = classify_text("WeierstrassCurve strongBSD bsdQuotient", cfg)
    assert c.tag == "bsd"


def test_collatz_patterns_including_fractal():
    cfg = load_config()
    c = classify_text("CollatzConjecture fractal cycle-entry four-block-escape", cfg)
    assert c.tag == "collatz"
    c2 = classify_text("cycle-entry collatz variant", cfg)
    assert c2.tag == "collatz"


def test_other_when_no_match():
    cfg = load_config()
    c = classify_text("routine documentation cleanup", cfg)
    assert c.tag == "other"
    assert not c.is_priority


def test_fixture_prs_classify():
    cfg = load_config()
    prs = json.loads(FIXTURES.read_text(encoding="utf-8"))
    tags = {p["number"]: classify_pr(p, cfg).tag for p in prs}
    assert tags[305626] == "yang-mills"
    assert tags[274551] == "bsd"
    assert tags[291923] == "collatz"
    assert tags[999001] == "other"


def test_priority_sort_orders_high_priority_first():
    cfg = load_config()
    prs = json.loads(FIXTURES.read_text(encoding="utf-8"))
    for p in prs:
        p["priority_tag"] = classify_pr(p, cfg).tag
    ordered = sort_by_priority(prs, cfg)
    assert ordered[0]["priority_tag"] == "yang-mills"
