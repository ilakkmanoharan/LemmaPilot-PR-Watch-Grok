"""Parent-watch helpers and ledger change detection."""

from __future__ import annotations

from lemmapilot_pr_watch.ledger import content_hash, load_ledger, save_ledger, upsert_prs
from lemmapilot_pr_watch.watcher import (
    FREE_PREPARED,
    FREE_UNPREPARED,
    OCCUPIED_BY_OTHER,
    SUBMITTED_BY_OWNER,
    classify_child,
    has_official_receipt,
    parse_hypotheses,
    parse_pr_ref,
    parse_receipt_line,
    path_belongs_to_child,
    reduction_stem,
    verify_site_receipt,
)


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


def test_problem_page_is_not_a_receipt():
    class _C:
        def get_pull(self, *a, **k):  # noqa: ANN001
            return None

        def get_pull_files(self, *a, **k):  # noqa: ANN001
            return []

    assert (
        has_official_receipt(
            _C(),
            "https://lefttosolve.com/p/wpc-yang-mills-existence-and-mass-gap",
            child_target="proofs/x.lean",
            upstream_repo="lefttosolve2/open-math-agents",
        )
        is False
    )
    assert (
        verify_site_receipt(
            "https://lefttosolve.com/p/wpc-yang-mills-existence-and-mass-gap",
            author="ilakkmanoharan",
            path="proofs/x.lean",
        )
        is None
    )


def test_parse_hypotheses_and_child_paths():
    src = """
def H1 : Prop := True
theorem helper : True := trivial
def H2 : Prop := True
def H1 : Prop := False
"""
    assert parse_hypotheses(src) == ["H1", "H2"]
    stem = "wpc-yang-mills.R1"
    assert path_belongs_to_child(f"proofs/{stem}.H1.lean", stem, "H1")
    assert path_belongs_to_child(f"reductions/{stem}.H2.R1.lean", stem, "H2")
    assert not path_belongs_to_child(f"proofs/{stem}.H2.lean", stem, "H1")


def test_parse_receipt_line():
    line = (
        "r1 1 2026-12-02T21:57:10.596Z jonradoff proofs/site-smoke-test-20261202.lean "
        "b881935059261bcb06122dbfe997e84d1923279f "
        "f9ee465024365aa4bc7de98bb2466b433cadecf76a17f149e7b7997eb1344093 extra"
    )
    parsed = parse_receipt_line(line)
    assert parsed is not None
    assert parsed["handle"] == "jonradoff"
    assert parsed["path"] == "proofs/site-smoke-test-20261202.lean"


class _ChildClient:
    def __init__(self, main_files=None, authors=None):
        self.main_files = set(main_files or [])
        self.authors = authors or {}

    def get_contents(self, owner, repo, path, ref="main"):  # noqa: ANN001
        if path in self.main_files:
            return {"type": "file", "path": path}
        return None

    def get_file_text(self, owner, repo, path, ref="main"):  # noqa: ANN001
        author = self.authors.get(path)
        if not author:
            return ""
        return f"Credit: @{author}\n"

    def get(self, *a, **k):  # noqa: ANN001
        if a and a[0] == "/search/issues":
            return {"items": [], "total_count": 0, "incomplete_results": False}
        return []


class _Prep:
    def __init__(self, locations=None):
        self.locations = locations or {}

    def locations_for(self, stem, hypothesis):  # noqa: ANN001
        return list(self.locations.get(hypothesis) or [])


def _classify(**kwargs):
    defaults = dict(
        client=_ChildClient(),
        config={"owner_login": "ilakkmanoharan", "discovery": {"author": "ilakkmanoharan"}},
        upstream="lefttosolve2/open-math-agents",
        stem="demo.R1",
        hypothesis="H1",
        wiki_paths=set(),
        pending=[],
        receipt_index={},
        open_prs=[],
        prepared_index=_Prep(),
    )
    defaults.update(kwargs)
    return classify_child(**defaults)


def test_one_child_on_main_does_not_hide_the_other():
    client = _ChildClient(
        main_files={"proofs/demo.R1.H2.lean"},
        authors={"proofs/demo.R1.H2.lean": "someoneelse"},
    )
    h2 = _classify(
        client=client,
        hypothesis="H2",
        wiki_paths={"proofs/demo.R1.H2.lean"},
    )
    h1 = _classify(client=client, hypothesis="H1", wiki_paths={"proofs/demo.R1.H2.lean"})
    assert h2.status == OCCUPIED_BY_OTHER
    assert h1.status == FREE_UNPREPARED
    assert h1.severity == "P2"


def test_open_pr_further_reduction_occupies_child():
    child = _classify(
        open_prs=[
            {
                "number": 402841,
                "author": "Alex-Bouchet",
                "url": "https://github.com/lefttosolve2/open-math-agents/pull/402841",
                "files": ["reductions/demo.R1.H1.R1.lean"],
            }
        ]
    )
    assert child.status == OCCUPIED_BY_OTHER
    assert child.receipt_kind == "upstream_pr"
    assert child.receipt_author == "Alex-Bouchet"


def test_open_owner_pr_counts_as_receipt():
    child = _classify(
        open_prs=[
            {
                "number": 9,
                "author": "ilakkmanoharan",
                "url": "https://github.com/lefttosolve2/open-math-agents/pull/9",
                "files": ["proofs/demo.R1.H1.lean"],
            }
        ]
    )
    assert child.status == SUBMITTED_BY_OWNER
    assert child.receipt_kind == "upstream_pr"
    assert child.severity is None


def test_free_prepared_child_is_p0():
    child = _classify(prepared_index=_Prep({"H1": ["ilakkmanoharan/open-math-agents@main:proofs/demo.R1.H1.lean"]}))
    assert child.status == FREE_PREPARED
    assert child.severity == "P0"
    assert child.prepared is True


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
