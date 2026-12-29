"""Offline regressions for bounded failure handling and observer-only permissions."""
import unittest
from unittest.mock import Mock, patch

from lemmapilot_pr_watch.cli import _clients
from lemmapilot_pr_watch.github_client import GitHubClient, LOCAL_WATCH_REPO
from lemmapilot_pr_watch.watcher import (
    OCCUPANCY_UNKNOWN, OCCUPIED_UNKNOWN_AUTHOR, FREE_UNPREPARED,
    alerts_from_children, classify_child,
)


def response(code, headers=None):
    r = Mock(status_code=code, headers=headers or {}, content=b"{}", text="private-fixture")
    r.json.return_value = {"ok": True}
    return r


class Resilience(unittest.TestCase):
    def client(self, *responses, writes=False):
        session = Mock()
        session.headers = {}
        session.request.side_effect = responses
        c = GitHubClient(token="fixture", session=session, allow_writes=writes,
                         respect_rate_limit=False, pause_seconds=0)
        return c, session

    def test_get_retries_one_transient_error(self):
        c, s = self.client(response(500), response(200))
        self.assertEqual(c.get("/repos/example/demo"), {"ok": True})
        self.assertEqual(s.request.call_count, 2)

    def test_persistent_get_failure_bounded_and_sanitized(self):
        c, s = self.client(response(500), response(500))
        with self.assertRaisesRegex(RuntimeError, r"HTTP 500") as ctx:
            c.get("/repos/example/private-fixture")
        self.assertNotIn("private-fixture", str(ctx.exception))
        self.assertEqual(s.request.call_count, 2)

    def test_no_retry_rate_limits_or_mutations(self):
        for r in (response(429), response(403), response(503, {"Retry-After": "10"}),
                  response(500, {"X-RateLimit-Remaining": "0"})):
            with self.subTest(code=r.status_code):
                c, s = self.client(r)
                with self.assertRaises(RuntimeError):
                    c.get("/test")
                self.assertEqual(s.request.call_count, 1)
        c, s = self.client(response(500), writes=True)
        with self.assertRaises(RuntimeError):
            c.request("POST", f"/repos/{LOCAL_WATCH_REPO}/issues")
        self.assertEqual(s.request.call_count, 1)

    def test_local_issue_only(self):
        c, s = self.client(response(200), response(200), writes=True)
        c.request("POST", f"/repos/{LOCAL_WATCH_REPO}/issues")
        c.request("PATCH", f"/repos/{LOCAL_WATCH_REPO}/issues/17")
        for method, path in (
            ("POST", "/repos/other/repo/issues"),
            ("PATCH", "/repos/other/repo/issues/17"),
            ("POST", f"/repos/{LOCAL_WATCH_REPO}/pulls"),
            ("PUT", f"/repos/{LOCAL_WATCH_REPO}/pulls/1/merge"),
            ("PUT", f"/repos/{LOCAL_WATCH_REPO}/pulls/1/update-branch"),
        ):
            with self.assertRaises(RuntimeError):
                c.request(method, path)
        with self.assertRaises(RuntimeError):
            c.graphql("mutation { markPullRequestReadyForReview }")
        s.post.assert_not_called()
        self.assertEqual(s.request.call_count, 2)

    def test_no_implicit_local_write_token_or_foreign_destination(self):
        with patch.dict("os.environ", {"GH_TOKEN": "fixture"}, clear=True):
            cross, local = _clients({"watch_repo": LOCAL_WATCH_REPO})
            self.assertFalse(cross.allow_writes)
            self.assertFalse(local.allow_writes)
        with patch.dict("os.environ", {"GITHUB_TOKEN": "fixture"}, clear=True):
            cross, local = _clients({"watch_repo": "other/repo"})
            self.assertFalse(cross.allow_writes)
            self.assertFalse(local.allow_writes)

    def classify(self, c, h="H1", wiki=None):
        prep = Mock()
        prep.locations_for.return_value = []
        return classify_child(c, {"owner_login": "owner"},
            upstream="example/upstream", stem="demo.R1", hypothesis=h,
            wiki_paths=wiki or set(), pending=[], receipt_index={}, open_prs=[],
            prepared_index=prep)

    def test_confirmed_occupied_author_failure_keeps_sibling_observable(self):
        c = Mock()
        c.get_contents.side_effect = lambda *a, **kw: {"type": "file"} if a[2] == "proofs/demo.R1.H1.lean" else None
        c.get_file_text.return_value = ""
        def getter(path, **kw):
            if path == "/search/issues":
                return {"items": [], "total_count": 0}
            raise RuntimeError("HTTP 500")
        c.get.side_effect = getter
        first = self.classify(c)
        self.assertEqual(first.status, OCCUPIED_UNKNOWN_AUTHOR)
        self.assertIsNone(first.receipt_author)
        self.assertEqual(self.classify(c, h="H2").status, FREE_UNPREPARED)
        self.assertEqual(alerts_from_children([first.to_dict()])[0]["status"], OCCUPIED_UNKNOWN_AUTHOR)

    def test_failed_occupancy_and_search_are_not_free(self):
        c = Mock()
        c.get_contents.side_effect = RuntimeError("HTTP 500")
        c.get.return_value = {"items": [], "total_count": 0}
        self.assertEqual(self.classify(c).status, OCCUPANCY_UNKNOWN)
        c.get_contents.side_effect = None
        c.get_contents.return_value = None
        c.get.side_effect = RuntimeError("HTTP 500")
        self.assertEqual(self.classify(c).status, OCCUPANCY_UNKNOWN)
        c.get.side_effect = None
        c.get.return_value = {"items": [], "total_count": 100, "incomplete_results": True}
        self.assertEqual(self.classify(c).status, OCCUPANCY_UNKNOWN)

    def test_wiki_hint_alone_not_receipt(self):
        c = Mock()
        c.get_contents.return_value = None
        c.get.return_value = {"items": [], "total_count": 0}
        child = self.classify(c, wiki={"proofs/demo.R1.H1.lean"})
        self.assertEqual(child.status, FREE_UNPREPARED)
        self.assertIsNone(child.receipt_ref)


if __name__ == "__main__":
    unittest.main()
