"""Parent-merge watcher: enumerate each child hypothesis and classify receipts."""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import requests

from .github_client import GitHubClient
from .privacy import redact_text

log = logging.getLogger(__name__)

PR_REF = re.compile(r"^(?P<repo>[^/#]+/[^/#]+)#(?P<num>\d+)$")
REDUCTION_PATH = re.compile(r"^reductions/(.+)\.lean$", re.I)
HYP_DECL = re.compile(r"^\s*(?:def|abbrev|theorem)\s+(H\d+)\s*:", re.M)
PROBLEM_ROOT = re.compile(r"^([^.]+)")
RECEIPT_SEQ = re.compile(r"lefttosolve\.com/r/(\d+)", re.I)
CHILD_PATH = re.compile(
    r"^(?:proofs|reductions)/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\.lean$"
)
RECEIPT_LINE = re.compile(
    r"^r1\s+(?P<seq>\d+)\s+(?P<ts>\S+)\s+(?P<handle>\S+)\s+(?P<path>\S+)\s+"
    r"(?P<blob>[0-9a-f]+)\s+(?P<sha256>[0-9a-f]{64})",
    re.I,
)

# Per-child status
SUBMITTED_BY_OWNER = "submitted_by_owner"
OCCUPIED_BY_OTHER = "occupied_by_other"
OCCUPIED_UNKNOWN_AUTHOR = "occupied_unknown_author"
OCCUPANCY_UNKNOWN = "occupancy_unknown"
FREE_PREPARED = "free_prepared"
FREE_UNPREPARED = "free_unprepared"

# Site receipt states that occupy a path. Rejected/shadow do not.
LIVE_RECEIPT_STATES = frozenset(
    {"queued", "checking", "accepted", "landed", "credit_held", "credit_ok", "credit_owed"}
)
DEAD_RECEIPT_STATES = frozenset({"rejected", "refused", "shadow", "failed"})

SITE = "https://lefttosolve.com"


@dataclass
class ChildStatus:
    parent_ref: str
    reduction_path: str
    hypothesis: str
    child_node: str
    candidate_paths: list[str]
    status: str
    receipt_kind: str | None = None
    receipt_ref: str | None = None
    receipt_author: str | None = None
    prepared: bool = False
    prepared_locations: list[str] = field(default_factory=list)
    severity: str | None = None
    blocker: str = ""
    next_action: str = ""
    source: str = "auto"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_pr_ref(ref: str) -> tuple[str, int] | None:
    m = PR_REF.match((ref or "").strip())
    if not m:
        return None
    return m.group("repo"), int(m.group("num"))


def reduction_stem(path: str) -> str | None:
    m = REDUCTION_PATH.match(path or "")
    return m.group(1) if m else None


def problem_root(stem: str) -> str:
    m = PROBLEM_ROOT.match(stem)
    return m.group(1) if m else stem


def parse_hypotheses(source: str) -> list[str]:
    """Return H1..Hn declared in a reduction file, unique and in file order."""
    found: list[str] = []
    seen: set[str] = set()
    for m in HYP_DECL.finditer(source or ""):
        name = m.group(1)
        if name not in seen:
            seen.add(name)
            found.append(name)
    return found


def child_candidate_paths(stem: str, hypothesis: str) -> list[str]:
    node = f"{stem}.{hypothesis}"
    return [
        f"proofs/{node}.lean",
        f"reductions/{node}.lean",
        f"reductions/{node}.R1.lean",
    ]


def path_belongs_to_child(path: str, stem: str, hypothesis: str) -> bool:
    """True when path is this child's proof or a further reduction of it."""
    node = f"{stem}.{hypothesis}"
    if path == f"proofs/{node}.lean":
        return True
    if path == f"reductions/{node}.lean":
        return True
    prefix = f"reductions/{node}."
    return path.startswith(prefix) and path.endswith(".lean")


def _http_json(url: str, *, timeout: float = 20.0) -> Any:
    try:
        resp = requests.get(url, timeout=timeout, allow_redirects=True)
        if resp.status_code != 200:
            return None
        ctype = (resp.headers.get("content-type") or "").lower()
        text = resp.text or ""
        if "json" not in ctype and not text.lstrip().startswith(("{", "[")):
            return None
        return resp.json()
    except (requests.RequestException, ValueError) as exc:
        log.debug("http json failed for %s: %s", url, exc)
        return None


def wiki_problem_ids(stem: str) -> list[str]:
    root = problem_root(stem)
    ids = [root]
    if "." in stem:
        ids.append(stem.split(".", 1)[0])
    # Collatz files use CollatzConjecture.collatz_conjecture... while the wiki
    # problem id may be the kebab-case public slug.
    if root.lower().startswith("collatz"):
        ids.extend(["collatz-conjecture", "CollatzConjecture", "collatz"])
    seen: set[str] = set()
    out: list[str] = []
    for item in ids:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def fetch_wiki_problem_paths(problem_id: str) -> set[str]:
    data = _http_json(f"https://wiki.lefttosolve.com/api/problem/{problem_id}")
    if not isinstance(data, dict):
        return set()
    paths: set[str] = set()
    for item in data.get("files") or []:
        if isinstance(item, dict) and item.get("path"):
            paths.add(str(item["path"]))
    return paths


def fetch_pending_submissions(handle: str) -> list[dict[str, Any]]:
    data = _http_json(f"{SITE}/api/pending?handle={handle}")
    if isinstance(data, dict):
        return list(data.get("submissions") or [])
    submissions: list[dict[str, Any]] = []
    # Follow a bounded "next" cursor if the API starts paging.
    nxt = data.get("next") if isinstance(data, dict) else None
    pages = 1
    while nxt and pages < 3:
        more = _http_json(nxt if str(nxt).startswith("http") else f"{SITE}{nxt}")
        if not isinstance(more, dict):
            break
        submissions.extend(more.get("submissions") or [])
        nxt = more.get("next")
        pages += 1
    return submissions


def parse_receipt_line(line: str) -> dict[str, Any] | None:
    m = RECEIPT_LINE.match((line or "").strip())
    if not m:
        return None
    return {
        "seq": int(m.group("seq")),
        "received_at": m.group("ts"),
        "handle": m.group("handle"),
        "path": m.group("path"),
        "git_blob": m.group("blob"),
        "sha256": m.group("sha256"),
    }


def fetch_site_receipt(seq: int) -> dict[str, Any] | None:
    """Fetch /r/<seq> JSON. Page reachability alone is not a receipt."""
    data = _http_json(f"{SITE}/r/{int(seq)}")
    if not isinstance(data, dict):
        return None
    handle = data.get("handle")
    path = data.get("path")
    if not handle or not path:
        parsed = parse_receipt_line(str(data.get("line") or ""))
        if not parsed:
            return None
        handle = parsed["handle"]
        path = parsed["path"]
        data = {**parsed, **data}
    return {
        "seq": int(data.get("seq") or seq),
        "handle": str(handle),
        "path": str(path),
        "state": data.get("state"),
        "sha256": data.get("sha256"),
        "received_at": data.get("receivedAt") or data.get("received_at"),
        "submission": data.get("submission"),
        "url": f"{SITE}/r/{int(data.get('seq') or seq)}",
    }


def receipt_is_live(receipt: dict[str, Any]) -> bool:
    state = str(receipt.get("state") or "").lower()
    if state in DEAD_RECEIPT_STATES:
        return False
    if state in LIVE_RECEIPT_STATES:
        return True
    # Older receipts may omit state. Confirm via the submission record when present.
    sub = receipt.get("submission")
    if sub:
        url = sub if str(sub).startswith("http") else f"{SITE}{sub}"
        data = _http_json(url)
        if isinstance(data, dict):
            sub_state = str(data.get("state") or "").lower()
            if sub_state == "shadow":
                return False
            recs = data.get("receipts") or []
            for item in recs:
                if int(item.get("seq") or 0) == int(receipt.get("seq") or 0):
                    item_state = str(item.get("state") or "").lower()
                    if item_state in DEAD_RECEIPT_STATES:
                        return False
                    if item_state in LIVE_RECEIPT_STATES or sub_state == "live":
                        return True
            if sub_state == "live":
                return True
    # Unknown/missing state: do not guess.
    return False


def load_recent_receipt_index(*, max_pages: int = 4, page_size: int = 1000) -> dict[str, list[dict[str, Any]]]:
    """
    Index a bounded tail of the public receipt log by exact path.
    The unfiltered /api/receipts feed is oldest-first; walk backward from head.
    """
    index: dict[str, list[dict[str, Any]]] = {}
    head_data = _http_json(f"{SITE}/api/receipts?limit=1")
    if not isinstance(head_data, dict):
        return index
    head = int(((head_data.get("head") or {}).get("seq") or 0))
    if head <= 0:
        return index
    remaining = max(1, int(max_pages))
    cursor_end = head
    while remaining > 0 and cursor_end > 0:
        after = max(0, cursor_end - page_size)
        page = _http_json(f"{SITE}/api/receipts?after={after}&limit={page_size}")
        remaining -= 1
        if not isinstance(page, dict):
            break
        recs = page.get("receipts") or []
        if not recs:
            break
        for rec in recs:
            parsed = parse_receipt_line(str(rec.get("line") or ""))
            if not parsed:
                continue
            if parsed["seq"] <= after:
                continue
            index.setdefault(parsed["path"], []).append(parsed)
        first_seq = int(recs[0].get("seq") or after)
        if first_seq <= 1 or after == 0:
            break
        cursor_end = after
    return index


def verify_site_receipt(
    receipt: str | None,
    *,
    author: str,
    path: str,
    pending: list[dict[str, Any]] | None = None,
    receipt_index: dict[str, list[dict[str, Any]]] | None = None,
    require_author: bool = False,
) -> dict[str, Any] | None:
    """
    Accept a site receipt only when /r/<seq> (or the receipt log line) matches
    the exact path, and the live state is confirmed. A problem-page HTTP 200
    is never a receipt. Pending PR rows are not site receipts.
    """
    del pending  # pending lists PR submissions, not site receipts
    candidates: list[dict[str, Any]] = []

    if receipt:
        if "lefttosolve.com/p/" in receipt:
            return None
        m = RECEIPT_SEQ.search(receipt)
        if m:
            fetched = fetch_site_receipt(int(m.group(1)))
            if fetched:
                candidates.append(fetched)

    indexed = list((receipt_index or {}).get(path) or [])
    indexed.sort(key=lambda r: int(r.get("seq") or 0), reverse=True)
    for parsed in indexed[:3]:
        fetched = fetch_site_receipt(int(parsed["seq"]))
        if fetched:
            candidates.append(fetched)

    for item in candidates:
        if item.get("path") != path:
            continue
        if require_author and item.get("handle") != author:
            continue
        if not receipt_is_live(item):
            continue
        return {
            "kind": "site_receipt",
            "ref": item.get("url") or f"{SITE}/r/{item.get('seq')}",
            "author": item.get("handle"),
            "path": item.get("path"),
            "seq": item.get("seq"),
            "state": item.get("state"),
        }
    return None


def _parse_official_pr(receipt: str) -> tuple[str, int] | None:
    """Parse an exact upstream PR URL or owner/repo#n ref. Reject query/fragment."""
    ref = parse_pr_ref(receipt)
    if ref:
        return ref
    try:
        u = urlsplit(receipt)
        if u.scheme != "https" or u.netloc.casefold() != "github.com" or u.query or u.fragment:
            return None
        m = re.fullmatch(r"/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)/?", u.path)
        return (m[1], int(m[2])) if m else None
    except ValueError:
        return None


def has_official_receipt(
    client: GitHubClient,
    receipt: str | None,
    *,
    child_target: str | None = None,
    upstream_repo: str | None = None,
    author: str | None = None,
    source_sha256: str | None = None,
) -> bool:
    """An active exact submission only, not acceptance or credit.

    Require canonical destination, author, exact changed path, immutable head,
    identical checked bytes and matching Git blob. Never accept occupancy or a
    public problem landing page as delivery proof. Site receipts remain
    occupancy signals via verify_site_receipt; they are not byte-exact delivery
    attestations until a signed adapter exists.
    """
    if (
        not receipt
        or not child_target
        or not upstream_repo
        or not author
        or not source_sha256
        or not re.fullmatch(r"[0-9a-f]{64}", source_sha256)
        or not CHILD_PATH.fullmatch(child_target)
        or any(part in {".", ".."} for part in child_target.split("/"))
    ):
        return False
    if "lefttosolve.com/p/" in receipt:
        return False
    # Site URLs are occupancy-only until a signed receipt adapter exists.
    if RECEIPT_SEQ.search(receipt):
        return False
    parsed = _parse_official_pr(receipt)
    if parsed is None or parsed[0].casefold() != upstream_repo.casefold():
        return False
    repo_full, number = parsed
    owner, name = repo_full.split("/", 1)
    try:
        pr = client.get_pull(owner, name, number)
        if (
            not pr
            or pr.get("number") != number
            or (pr.get("user") or {}).get("login", "").casefold() != author.casefold()
        ):
            return False
        if pr.get("draft") is not False or (pr.get("state") != "open" and pr.get("merged") is not True):
            return False
        base_repo = ((pr.get("base") or {}).get("repo") or {}).get("full_name") or ""
        if base_repo.casefold() != upstream_repo.casefold():
            return False
        head = pr.get("head") or {}
        head_repo = (head.get("repo") or {}).get("full_name") or ""
        head_sha = head.get("sha") or ""
        if (
            not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", head_repo)
            or head_repo.split("/")[0].casefold() != author.casefold()
        ):
            return False
        if not re.fullmatch(r"[0-9a-f]{40}", head_sha):
            return False
        files = client.get_pull_file_records(owner, name, number)
        if type(pr.get("changed_files")) is not int or len(files) != pr["changed_files"]:
            return False
        matched = [
            f
            for f in files
            if f.get("filename") == child_target and f.get("status") in {"added", "modified"}
        ]
        if len(matched) != 1:
            return False
        h_owner, h_name = head_repo.split("/", 1)
        raw, blob_sha = client.get_content_bytes(h_owner, h_name, child_target, head_sha)
        computed_blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        return (
            hashlib.sha256(raw).hexdigest() == source_sha256
            and blob_sha == matched[0].get("sha") == computed_blob
        )
    except Exception:
        log.warning("Exact receipt verification unavailable.")
        return False


def parent_is_merged(client: GitHubClient, parent_ref: str) -> bool:
    parsed = parse_pr_ref(parent_ref)
    if not parsed:
        return False
    repo, number = parsed
    owner, name = repo.split("/", 1)
    data = client.get_pull(owner, name, number)
    return bool(data and data.get("merged"))


def _file_author_on_main(client: GitHubClient, owner: str, name: str, path: str) -> str | None:
    text = client.get_file_text(owner, name, path, ref="main") or ""
    credit = re.search(r"(?:Credit|Submitted-by):\s*@?([A-Za-z0-9-]+)", text[:2000], re.I)
    if credit:
        return credit.group(1)
    m = re.search(r"@([A-Za-z0-9-]+)", text[:1500])
    if m and m.group(1).lower() not in {"github", "leanprover"}:
        return m.group(1)
    commits = client.get(f"/repos/{owner}/{name}/commits", params={"path": path, "per_page": 5}) or []
    if isinstance(commits, list):
        for c in commits:
            msg = ((c.get("commit") or {}).get("message") or "")
            sm = re.search(r"Submitted-by:\s*@?([A-Za-z0-9-]+)", msg)
            if sm:
                return sm.group(1)
            login = ((c.get("author") or {}) or {}).get("login") or ""
            if login and "bot" not in login.lower() and login != "lefttosolve-merger":
                return login
    return None


def _open_prs_for_query(
    client: GitHubClient,
    upstream: str,
    query: str,
    *,
    cache: dict[int, dict[str, Any]],
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Search open upstream PRs and fetch files, reusing a per-PR cache."""
    q = f"repo:{upstream} is:pr is:open {query}"
    raw = client.get("/search/issues", params={"q": q, "per_page": limit})
    if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
        raise RuntimeError("Open PR search coverage unavailable.")
    items = raw["items"]
    if raw.get("incomplete_results") or int(raw.get("total_count") or 0) > len(items):
        raise RuntimeError("Open PR search coverage incomplete.")
    owner, _, name = upstream.partition("/")
    out: list[dict[str, Any]] = []
    for item in items[:limit]:
        number = int(item.get("number") or 0)
        if number in cache:
            out.append(cache[number])
            continue
        files = client.get_pull_files(owner, name, number, max_pages=2)
        pr = client.get_pull(owner, name, number) or item
        row = {
            "number": number,
            "author": (pr.get("user") or item.get("user") or {}).get("login"),
            "url": pr.get("html_url") or item.get("html_url"),
            "files": files,
        }
        cache[number] = row
        out.append(row)
    return out


def _match_open_pr(prs: list[dict[str, Any]], stem: str, hypothesis: str) -> dict[str, Any] | None:
    for pr in prs:
        for path in pr.get("files") or []:
            if path_belongs_to_child(path, stem, hypothesis):
                return {**pr, "path": path}
    return None


class PreparedIndex:
    """Bounded lookup of owner fork branches and topic-repo files."""

    def __init__(self, client: GitHubClient, config: dict[str, Any]) -> None:
        self.client = client
        self.config = config
        self.owner = config.get("owner_login") or "ilakkmanoharan"
        self.fork = f"{self.owner}/open-math-agents"
        self._paths: dict[str, set[str]] = {}
        self._defaults: dict[str, str] = {}
        self._loaded_fork_branches = False
        watch = config.get("parent_watch") or {}
        self.branch_cap = int(watch.get("prepared_branch_cap") or 8)

    def _default_ref(self, repo: str) -> str:
        if repo in self._defaults:
            return self._defaults[repo]
        owner, _, name = repo.partition("/")
        try:
            meta = self.client.get_repo(owner, name) or {}
        except Exception:  # noqa: BLE001
            meta = {}
        ref = str(meta.get("default_branch") or "main")
        self._defaults[repo] = ref
        return ref

    def _has_path(self, repo: str, path: str, ref: str) -> bool:
        key = f"{repo}@{ref}"
        cached = self._paths.setdefault(key, set())
        miss_key = f"{key}::miss"
        misses = self._paths.setdefault(miss_key, set())
        if path in cached:
            return True
        if path in misses:
            return False
        owner, _, name = repo.partition("/")
        try:
            hit = self.client.get_contents(owner, name, path, ref=ref) is not None
        except Exception:  # noqa: BLE001
            hit = False
        if hit:
            cached.add(path)
        else:
            misses.add(path)
        return hit

    def _fork_branches(self) -> list[str]:
        if self._loaded_fork_branches:
            return sorted(
                k.split("@", 1)[1]
                for k in self._paths
                if k.startswith(self.fork + "@") and not k.endswith("::miss") and not k.endswith("@main")
            )
        self._loaded_fork_branches = True
        owner, _, name = self.fork.partition("/")
        refs: list[str] = []
        try:
            branches = self.client.list_branches(owner, name, max_pages=1)
        except Exception as exc:  # noqa: BLE001
            log.debug("fork branch list failed: %s", exc)
            branches = []
        for br in branches:
            ref = br.get("name") or ""
            if not ref or ref in {"main", "master"}:
                continue
            refs.append(ref)
            if len(refs) >= self.branch_cap:
                break
        # Seed cache keys so later lookups can iterate branch refs.
        for ref in refs:
            self._paths.setdefault(f"{self.fork}@{ref}", set())
        return refs

    def locations_for(self, stem: str, hypothesis: str) -> list[str]:
        found: list[str] = []
        candidates = child_candidate_paths(stem, hypothesis)
        repos = [self.fork]
        topic_hints = (
            "yang",
            "collatz",
            "conjecture",
            "lemma",
            "evidence",
            "open-math",
        )
        for r in self.config.get("owner_repos") or []:
            low = r.lower()
            if r not in repos and any(h in low for h in topic_hints):
                repos.append(r)
        repos = repos[:5]
        for repo in repos:
            ref = self._default_ref(repo)
            for path in candidates:
                if self._has_path(repo, path, ref):
                    found.append(f"{repo}@{ref}:{path}")
                    break
        if found:
            return found
        for ref in self._fork_branches():
            for path in candidates:
                if self._has_path(self.fork, path, ref):
                    found.append(f"{self.fork}@{ref}:{path}")
                    return found
        return found


def classify_child(
    client: GitHubClient,
    config: dict[str, Any],
    *,
    upstream: str,
    stem: str,
    hypothesis: str,
    wiki_paths: set[str],
    pending: list[dict[str, Any]],
    receipt_index: dict[str, list[dict[str, Any]]],
    open_prs: list[dict[str, Any]],
    prepared_index: PreparedIndex,
    pr_cache: dict[int, dict[str, Any]] | None = None,
) -> ChildStatus:
    author = config.get("discovery", {}).get("author") or config.get("owner_login") or "ilakkmanoharan"
    owner, _, name = upstream.partition("/")
    paths = child_candidate_paths(stem, hypothesis)
    node = f"{stem}.{hypothesis}"

    occupied_path = None
    occupied_author = None
    receipt_kind = None
    receipt_ref = None

    # Wiki entries are hints, not evidence that a file is currently on main.
    # Preserve confirmed occupancy even if the independent author lookup fails.
    coverage_incomplete = False
    main_hits = []
    for path in dict.fromkeys([p for p in sorted(wiki_paths) if path_belongs_to_child(p, stem, hypothesis)] + paths):
        try:
            if client.get_contents(owner, name, path, ref="main") is not None:
                main_hits.append(path)
        except RuntimeError:
            coverage_incomplete = True
            log.warning("Child occupancy read unavailable; retaining partial coverage.")
    if main_hits:
        occupied_path = main_hits[0]
        receipt_kind = "upstream_main"
        receipt_ref = f"https://github.com/{upstream}/blob/main/{occupied_path}"
        try:
            occupied_author = _file_author_on_main(client, owner, name, occupied_path)
        except RuntimeError:
            log.warning("Occupied child author lookup unavailable; credit undetermined.")

    # 2) Open upstream PR containing that child's file (any author).
    # Search the child node, not only the parent stem: stem search ranks many
    # unrelated PRs and a per_page cap can hide the real child PR.
    if not occupied_path:
        hit = _match_open_pr(open_prs, stem, hypothesis)
        if not hit:
            try:
                child_prs = _open_prs_for_query(
                    client,
                    upstream,
                    node,
                    cache=pr_cache if pr_cache is not None else {},
                    limit=8,
                )
            except (RuntimeError, ValueError, TypeError):
                log.warning("Child PR search coverage unavailable.")
                coverage_incomplete = True
                child_prs = []
            hit = _match_open_pr(child_prs, stem, hypothesis)
        if hit:
            occupied_path = hit.get("path")
            occupied_author = hit.get("author")
            receipt_kind = "upstream_pr"
            receipt_ref = hit.get("url")

    # 3) Owner pending PR submission whose id is exactly this child node
    if not occupied_path:
        for sub in pending:
            sid = str(sub.get("id") or "")
            state = str(sub.get("state") or "").lower()
            if sid == node and state not in {"rejected", "closed"}:
                occupied_path = f"proofs/{node}.lean"
                occupied_author = author
                receipt_kind = "pending_pr"
                receipt_ref = sub.get("url")
                break

    # 4) Verified live site receipt matching exact path (author distinguishes occupancy)
    if not occupied_path:
        for path in list(paths) + [p for p in receipt_index if path_belongs_to_child(p, stem, hypothesis)]:
            verified = verify_site_receipt(
                None,
                author=author,
                path=path,
                receipt_index=receipt_index,
                require_author=False,
            )
            if verified:
                occupied_path = path
                occupied_author = verified.get("author")
                receipt_kind = "site_receipt"
                receipt_ref = verified.get("ref")
                break

    prepared_locs: list[str] = []
    prepared = False
    if not occupied_path and not coverage_incomplete:
        prepared_locs = prepared_index.locations_for(stem, hypothesis)
        prepared = bool(prepared_locs)

    if occupied_path and occupied_author == author:
        status = SUBMITTED_BY_OWNER
        severity = None
        blocker = f"Child {node} already submitted by {author} via {receipt_kind}."
        next_action = "No new submission. Track merge and credit only."
    elif occupied_path and not occupied_author:
        status = OCCUPIED_UNKNOWN_AUTHOR
        severity = "P2"
        blocker = f"Child {node} is occupied; author unresolved."
        next_action = "Do not duplicate or assign credit; recheck author read-only."
    elif occupied_path:
        status = OCCUPIED_BY_OTHER
        severity = None
        who = occupied_author or "another author"
        blocker = f"Child {node} occupied on upstream by {who} ({receipt_kind})."
        next_action = "Do not duplicate an occupied target. Record lineage if credit is missing."
    elif coverage_incomplete:
        status = OCCUPANCY_UNKNOWN
        severity = "P1"
        blocker = f"Child {node} occupancy coverage incomplete."
        next_action = "Do not submit or assign credit; recheck coverage read-only."
    elif prepared:
        status = FREE_PREPARED
        severity = "P0"
        blocker = (
            f"Parent reduction merged; child {node} appears unoccupied in bounded reads and a matching prepared file "
            f"exists ({', '.join(prepared_locs)}), with no official receipt."
        )
        next_action = (
            "Central hourly worker: independently establish exact eligibility, checker and lease; never duplicate. "
            "Accept only a PR commit or a verified site receipt matching author and exact path."
        )
    else:
        status = FREE_UNPREPARED
        severity = "P2"
        blocker = (
            f"Parent reduction merged; child {node} appears unoccupied in bounded reads; no prepared owner file was found."
        )
        next_action = "Central hourly worker: independently assess exact eligible proof and available target."

    return ChildStatus(
        parent_ref="",
        reduction_path=f"reductions/{stem}.lean",
        hypothesis=hypothesis,
        child_node=node,
        candidate_paths=paths,
        status=status,
        receipt_kind=receipt_kind,
        receipt_ref=receipt_ref,
        receipt_author=occupied_author,
        prepared=prepared,
        prepared_locations=prepared_locs,
        severity=severity,
        blocker=blocker,
        next_action=next_action,
    )


def _read_reduction_source(
    client: GitHubClient, owner: str, name: str, path: str, pr_number: int
) -> str:
    text = client.get_file_text(owner, name, path, ref="main")
    if text:
        return text
    pr = client.get_pull(owner, name, pr_number) or {}
    sha = ((pr.get("merge_commit_sha") or (pr.get("head") or {}).get("sha")) or "")
    if sha:
        return client.get_file_text(owner, name, path, ref=sha) or ""
    return ""


def scan_parent_children(
    client: GitHubClient,
    config: dict[str, Any],
    *,
    days: int = 14,
    max_parents: int = 8,
    receipt_pages: int = 4,
) -> list[dict[str, Any]]:
    """Enumerate children of recently merged owner reductions; bounded API use."""
    author = config.get("discovery", {}).get("author") or config.get("owner_login") or "ilakkmanoharan"
    upstreams = [
        u["repo"]
        for u in config.get("upstreams", [])
        if isinstance(u, dict) and u.get("priority") and u.get("repo")
    ]
    pending = fetch_pending_submissions(author)
    receipt_index = load_recent_receipt_index(max_pages=receipt_pages)
    wiki_cache: dict[str, set[str]] = {}
    stem_pr_cache: dict[str, list[dict[str, Any]]] = {}
    pr_cache: dict[int, dict[str, Any]] = {}
    prepared_index = PreparedIndex(client, config)
    results: list[dict[str, Any]] = []

    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    for upstream in upstreams:
        owner, _, name = upstream.partition("/")
        q = f"repo:{upstream} is:pr is:merged author:{author} merged:>{since}"
        raw = client.get("/search/issues", params={"q": q, "per_page": max_parents, "sort": "updated"})
        items = (raw.get("items") if isinstance(raw, dict) else None) or []
        for item in items[:max_parents]:
            number = int(item.get("number") or 0)
            parent_ref = f"{upstream}#{number}"
            try:
                files = client.get_pull_files(owner, name, number, max_pages=2)
            except Exception as exc:  # noqa: BLE001
                log.warning("Parent files unavailable; scan coverage partial.")
                continue
            reductions = [f for f in files if REDUCTION_PATH.match(f)]
            for red in reductions:
                stem = reduction_stem(red)
                if not stem:
                    continue
                try:
                    source = _read_reduction_source(client, owner, name, red, number)
                except RuntimeError:
                    log.warning("Parent reduction read unavailable; scan coverage partial.")
                    continue
                hyps = parse_hypotheses(source)
                if not hyps:
                    log.info("no H1..Hn declarations in %s; skipping child enumeration", red)
                    continue
                root = problem_root(stem)
                if root not in wiki_cache:
                    paths: set[str] = set()
                    for pid in wiki_problem_ids(stem):
                        paths |= fetch_wiki_problem_paths(pid)
                        if paths:
                            break
                    wiki_cache[root] = paths
                cache_key = f"{upstream}:{stem}"
                if cache_key not in stem_pr_cache:
                    try:
                        stem_pr_cache[cache_key] = _open_prs_for_query(
                            client, upstream, stem, cache=pr_cache, limit=8
                        )
                    except Exception as exc:  # noqa: BLE001
                        log.warning("Parent-stem PR search unavailable; checking each child separately.")
                        stem_pr_cache[cache_key] = []
                for hyp in hyps:
                    child = classify_child(
                        client,
                        config,
                        upstream=upstream,
                        stem=stem,
                        hypothesis=hyp,
                        wiki_paths=wiki_cache[root],
                        pending=pending,
                        receipt_index=receipt_index,
                        open_prs=stem_pr_cache[cache_key],
                        prepared_index=prepared_index,
                        pr_cache=pr_cache,
                    )
                    child.parent_ref = parent_ref
                    child.reduction_path = red
                    row = child.to_dict()
                    row["blocker"] = redact_text(config, row.get("blocker"))
                    row["next_action"] = redact_text(config, row.get("next_action"))
                    results.append(row)
    return results


def alerts_from_children(children: list[dict[str, Any]]) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for c in children:
        if c.get("status") not in {FREE_PREPARED, FREE_UNPREPARED, OCCUPANCY_UNKNOWN, OCCUPIED_UNKNOWN_AUTHOR}:
            continue
        alerts.append(
            {
                "parent_ref": c.get("parent_ref"),
                "parent_merged": True,
                "child_target": c.get("child_node"),
                "prepared": c.get("prepared"),
                "has_receipt": False,
                "receipt": None,
                "blocker": c.get("blocker"),
                "next_action": c.get("next_action"),
                "severity": c.get("severity") or "P2",
                "source": c.get("source") or "auto",
                "status": c.get("status"),
            }
        )
    return alerts


def _manual_child_occupied(
    client: GitHubClient,
    config: dict[str, Any],
    *,
    upstream: str,
    child_target: str,
    receipt: str | None,
    receipt_index: dict[str, list[dict[str, Any]]],
    pending: list[dict[str, Any]],
) -> bool:
    author = config.get("discovery", {}).get("author") or config.get("owner_login") or "ilakkmanoharan"
    o, _, n = upstream.partition("/")
    if child_target and client.get_contents(o, n, child_target, ref="main") is not None:
        return True
    stem = Path(child_target).stem
    # If child_target is a full path, search open PRs for that filename.
    if child_target:
        q = f"repo:{upstream} is:pr is:open {Path(child_target).name}"
        raw = client.get("/search/issues", params={"q": q, "per_page": 5})
        items = (raw.get("items") if isinstance(raw, dict) else None) or []
        for item in items:
            files = client.get_pull_files(o, n, int(item.get("number") or 0), max_pages=2)
            if child_target in files:
                return True
    node = Path(child_target).stem if child_target else ""
    for sub in pending:
        if str(sub.get("id") or "") == node and str(sub.get("state") or "").lower() != "rejected":
            return True
    if child_target and verify_site_receipt(
        receipt, author=author, path=child_target, receipt_index=receipt_index
    ):
        return True
    del stem
    return False


def evaluate_manual_registrations(
    client: GitHubClient,
    config: dict[str, Any],
    *,
    receipt_index: dict[str, list[dict[str, Any]]] | None = None,
    pending: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Manual rows checked per exact child path; page-200 is not a receipt."""
    author = config.get("discovery", {}).get("author") or config.get("owner_login") or "ilakkmanoharan"
    pending = pending if pending is not None else fetch_pending_submissions(author)
    receipt_index = receipt_index if receipt_index is not None else {}
    alerts: list[dict[str, Any]] = []
    for reg in config.get("parent_watch", {}).get("registrations") or []:
        parent_ref = reg.get("parent_pr") or ""
        child_target = reg.get("child_target") or ""
        if not parent_is_merged(client, parent_ref):
            continue
        parsed = parse_pr_ref(parent_ref)
        upstream = parsed[0] if parsed else None
        occupied = False
        if upstream and child_target:
            occupied = _manual_child_occupied(
                client,
                config,
                upstream=upstream,
                child_target=child_target,
                receipt=reg.get("receipt"),
                receipt_index=receipt_index,
                pending=pending,
            )
        if occupied:
            continue
        prepared = bool(reg.get("prepared"))
        alerts.append(
            {
                "parent_ref": parent_ref,
                "parent_merged": True,
                "child_target": child_target,
                "prepared": prepared,
                "has_receipt": False,
                "receipt": None,
                "blocker": (
                    f"Parent {parent_ref} merged; prepared child {child_target} has no official receipt."
                    if prepared
                    else f"Parent {parent_ref} merged; child {child_target} has no official receipt."
                ),
                "next_action": (
                    "Submit prepared child if the target is free; never duplicate."
                    if prepared
                    else "Prepare child, then submit if free."
                ),
                "severity": "P0" if prepared else "P2",
                "source": "manual",
                "status": FREE_PREPARED if prepared else FREE_UNPREPARED,
            }
        )
    return alerts


def evaluate_registrations(
    client: GitHubClient,
    config: dict[str, Any],
    *,
    mode: str = "hourly",
) -> list[dict[str, Any]]:
    watch = config.get("parent_watch") or {}
    days = int(watch.get("auto_detect_days") or 14)
    max_parents = int(watch.get("max_parents") or 8)
    if mode == "priority":
        max_parents = int(watch.get("max_parents_priority") or min(max_parents, 6))
        receipt_pages = int(watch.get("receipt_scan_pages_priority") or 4)
    else:
        receipt_pages = int(watch.get("receipt_scan_pages") or 12)
    children = scan_parent_children(
        client,
        config,
        days=days,
        max_parents=max_parents,
        receipt_pages=receipt_pages,
    )
    auto = alerts_from_children(children)
    # Reuse the same receipt window for manual rows when possible.
    receipt_index = load_recent_receipt_index(max_pages=receipt_pages) if (
        config.get("parent_watch", {}).get("registrations")
    ) else {}
    pending = fetch_pending_submissions(
        config.get("discovery", {}).get("author") or config.get("owner_login") or "ilakkmanoharan"
    ) if (config.get("parent_watch", {}).get("registrations")) else []
    manual = evaluate_manual_registrations(
        client, config, receipt_index=receipt_index, pending=pending
    )
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for a in manual + auto:
        key = (a.get("parent_ref") or "", a.get("child_target") or "")
        if key in seen:
            continue
        seen.add(key)
        out.append(a)
    evaluate_registrations.last_children = children  # type: ignore[attr-defined]
    return out


evaluate_registrations.last_children = []  # type: ignore[attr-defined]


def load_prepared_map(path: str | Path | None) -> list[dict[str, Any]]:
    if not path:
        return []
    p = Path(path)
    if not p.is_file():
        return []
    import json

    data = json.loads(p.read_text(encoding="utf-8"))
    return list(data if isinstance(data, list) else data.get("registrations") or [])
