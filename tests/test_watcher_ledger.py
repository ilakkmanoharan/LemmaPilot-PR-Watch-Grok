"""Parent-watch helpers and ledger change detection."""

from __future__ import annotations

from lemmapilot_pr_watch.ledger import content_hash, load_ledger, save_ledger, upsert_prs
from lemmapilot_pr_watch.watcher import has_official_receipt, parse_pr_ref, reduction_stem


def test_parse_pr_ref():
    assert parse_pr_ref("lefttosolve2/open-math-agents#333550") == (
        "lefttosolve2/open-math-agents",
        333550,
    )
    assert parse_pr_ref("bad") is None


def test_reduction_stem():
    assert reduction_stem("reductions/wpc-yang-mills.R1.lean") == "wpc-yang-mills.R1"
    assert reduction_stem("proofs/x.lean") is None


def test_generic_http_200_is_not_receipt():
    class _C:
        def get_pull(self, *a, **k):  # noqa: ANN001
            return None

        def get_pull_files(self, *a, **k):  # noqa: ANN001
            return []

        def path_occupied_on_default(self, *a, **k):  # noqa: ANN001
            return False

    assert (
        has_official_receipt(
            _C(),
            "https://example.com/anything",
            child_target="proofs/x.lean",
            upstream_repo="lefttosolve2/open-math-agents",
        )
        is False
    )


def test_fork_pr_url_is_not_upstream_receipt():
    class _C:
        def get_pull(self, owner, repo, number):  # noqa: ANN001
            return {"user": {"login": "ilakkmanoharan"}}

        def get_pull_files(self, *a, **k):  # noqa: ANN001
            return ["proofs/x.lean"]

    assert (
        has_official_receipt(
            _C(),
            "https://github.com/ilakkmanoharan/open-math-agents/pull/66",
            child_target="proofs/x.lean",
            upstream_repo="lefttosolve2/open-math-agents",
        )
        is False
    )


def test_ledger_only_writes_on_change(tmp_path):
    path = tmp_path / "ledger.json"
    ledger = load_ledger(path)
    ledger = upsert_prs(ledger, [{"repo": "a/b", "number": 1, "title": "t", "scanned_at": "1"}])
    assert save_ledger(ledger, path, only_if_changed=True) is True
    # scanned_at churn alone should not force rewrite when hashed fields match
    ledger2 = load_ledger(path)
    ledger2["prs"][0]["scanned_at"] = "2"
    assert content_hash(ledger) == content_hash(ledger2)
    assert save_ledger(ledger2, path, only_if_changed=True) is False
    ledger2["prs"][0]["title"] = "changed"
    assert save_ledger(ledger2, path, only_if_changed=True) is True
