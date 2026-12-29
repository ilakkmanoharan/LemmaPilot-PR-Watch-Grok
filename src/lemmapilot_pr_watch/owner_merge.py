"""Owner-repo merge sweep — off by default; never merges upstream or forks."""

from __future__ import annotations

import logging
import re
from typing import Any

from .config import fork_repos, non_fork_owner_repos, redact_repo
from .github_client import GitHubClient
from .guardrails import check_action, is_protected
from .privacy import public_safe_structure

log = logging.getLogger(__name__)

HOLD_WORDS = re.compile(
    r"(?i)\b(hold|do not merge|wip|work in progress|review[- ]only|not ready|blocked)\b"
)
STACK_HINTS = re.compile(
    r"(?i)(stacked on|based on|integration pr|lemma batch|component pr|depends on #\d+)"
)
CODEX_SUMMARY = re.compile(r"codex-pull-request-review-summary|Codex Review Summary", re.I)
CODEX_RUNNING = re.compile(r"status\"\s*:\s*\"running\"|🔄\s*\*\*Running\*\*", re.I)
CODEX_UNRESOLVED = re.compile(
    r"has_unresolved_findings\"\s*:\s*true|has_any_findings\"\s*:\s*true|❌|unresolved findings",
    re.I,
)
CODEX_COMMIT = re.compile(r"commit_sha\"\s*:\s*\"([0-9a-f]{7,40})\"", re.I)
CODEX_BOTS = frozenset(
    {
        "chatgpt-codex-connector[bot]",
        "codex[bot]",
        "codex",
    }
)


def _changes_requested(pr: dict[str, Any]) -> bool:
    for rev in pr.get("reviews") or []:
        if (rev.get("state") or "").upper() == "CHANGES_REQUESTED":
            return True
    return False


def _ci_ok(pr: dict[str, Any]) -> tuple[bool, str]:
    """Fail closed: unknown CI is never a pass, regardless of body keywords."""
    if not pr.get("head_sha"):
        return False, "Current-head SHA missing"
    ci = pr.get("ci") or {}
    state = ci.get("state") or "unknown"
    if state in {"failure", "cancelled", "error"}:
        return False, f"CI state={state}"
    if state == "pending" or ci.get("pending"):
        return False, "CI pending"
    if state == "success" and not ci.get("failing"):
        return True, "CI success"
    return False, f"CI state={state}"


def _is_codex_bot(comment: dict[str, Any]) -> bool:
    user = comment.get("user") or {}
    login = (user.get("login") or "").casefold()
    if not login:
        return False
    if login in {b.casefold() for b in CODEX_BOTS}:
        return True
    if "codex" in login and (user.get("type") or "").casefold() == "bot":
        return True
    if login.endswith("[bot]") and "codex" in login:
        return True
    return False


def _codex_ok(client: GitHubClient, owner: str, repo: str, number: int, head_sha: str) -> tuple[bool, str]:
    """Require a Codex bot summary on the exact current head with no unresolved findings."""
    if not head_sha or not re.fullmatch(r"[0-9a-f]{7,40}", head_sha):
        return False, "Current-head SHA missing for Codex gate"
    comments = client.get_issue_comments(owner, repo, number, max_pages=3)
    codex_comments = [
        c
        for c in comments
        if _is_codex_bot(c) and CODEX_SUMMARY.search(c.get("body") or "")
    ]
    if not codex_comments:
        return False, "No Codex bot review summary on current head"
    latest = codex_comments[-1]
    body = latest.get("body") or ""
    if CODEX_RUNNING.search(body):
        return False, "Codex review still running"
    shas = CODEX_COMMIT.findall(body)
    if not shas:
        return False, "Codex summary missing commit_sha for current head"
    if not any(head_sha.startswith(s) or s.startswith(head_sha[:7]) for s in shas):
        return False, "Codex summary not for current head SHA"
    compact = body.replace(" ", "").lower()
    if 'has_unresolved_findings":true' in compact:
        return False, "Codex has unresolved findings"
    if 'has_any_findings":true' in compact and CODEX_UNRESOLVED.search(body):
        return False, "Codex reports findings"
    if "🔄" in body and "Running" in body and "completed" not in body.lower():
        return False, "Codex appears still running"
    return True, "Codex summary OK"


def _has_unresolved_review_threads(
    client: GitHubClient, owner: str, repo: str, number: int
) -> bool:
    """Fail closed when review-thread coverage cannot be established."""
    try:
        data = client.graphql(
            """
            query($owner:String!,$name:String!,$number:Int!){
              repository(owner:$owner,name:$name){
                pullRequest(number:$number){
                  reviewThreads(first:100){nodes{isResolved}}
                }
              }
            }
            """,
            {"owner": owner, "name": repo, "number": number},
        )
        nodes = (
            ((data.get("repository") or {}).get("pullRequest") or {})
            .get("reviewThreads")
            or {}
        ).get("nodes")
        if not isinstance(nodes, list):
            return True
        return any(n.get("isResolved") is False for n in nodes if isinstance(n, dict))
    except Exception:
        log.warning("Review-thread coverage unavailable; owner-merge fails closed.")
        return True


def _looks_stacked(pr: dict[str, Any], all_prs: list[dict[str, Any]]) -> bool:
    body = (pr.get("body") or "") + "\n" + (pr.get("title") or "")
    if STACK_HINTS.search(body):
        return True
    head = pr.get("head_ref") or ""
    for other in all_prs:
        if other.get("number") == pr.get("number"):
            continue
        other_body = other.get("body") or ""
        if head and head in other_body and "based on" in other_body.lower():
            return True
        if other.get("base_ref") == head:
            return True
    return False


def _mirror_unresolved(
    pr: dict[str, Any],
    all_entries: list[dict[str, Any]],
    findings: list[dict[str, Any]],
) -> bool:
    head = pr.get("head_ref") or ""
    sha = (pr.get("head_sha") or "")[:12]
    if not head and not sha:
        return False
    mirrors = [
        e
        for e in all_entries
        if e.get("repo") != pr.get("repo")
        and (
            (head and e.get("head_ref") == head)
            or (sha and (e.get("head_sha") or "").startswith(sha))
        )
    ]
    for m in mirrors:
        for f in findings:
            if f.get("repo") == m.get("repo") and int(f.get("number") or 0) == int(m.get("number") or 0):
                if f.get("severity") in {"P0", "P1"}:
                    return True
    return False


def eligible_for_owner_merge(
    client: GitHubClient,
    config: dict[str, Any],
    pr: dict[str, Any],
    *,
    default_branch: str,
    all_prs: list[dict[str, Any]],
    findings: list[dict[str, Any]],
) -> tuple[bool, str]:
    repo = pr.get("repo") or ""
    number = int(pr.get("number") or 0)
    owner_login = config.get("owner_login") or "ilakkmanoharan"
    author = pr.get("author")
    if not author:
        return False, "author missing"
    if author != owner_login:
        return False, "not owner author"
    if is_protected(config, repo, number):
        return False, "protected"
    if repo in fork_repos(config):
        return False, "fork of upstream — never merge-sweep"
    if pr.get("is_draft"):
        return False, "draft"
    if (pr.get("base_ref") or "") != default_branch:
        return False, f"base is not default branch ({default_branch})"
    if pr.get("mergeable") is False:
        return False, "not mergeable"
    if (pr.get("mergeable_state") or "") in {"dirty", "blocked", "behind", "unstable"}:
        return False, f"mergeable_state={pr.get('mergeable_state')}"
    ok_ci, why_ci = _ci_ok(pr)
    if not ok_ci:
        return False, why_ci
    if _changes_requested(pr):
        return False, "changes requested"
    body = pr.get("body") or ""
    title = pr.get("title") or ""
    if HOLD_WORDS.search(body) or HOLD_WORDS.search(title):
        return False, "hold/review-only wording"
    if _looks_stacked(pr, all_prs):
        return False, "stacked component / stack root with dependents"
    if _mirror_unresolved(pr, all_prs, findings):
        return False, "mirrored copy has unresolved findings"

    owner, _, name = repo.partition("/")
    if _has_unresolved_review_threads(client, owner, name, number):
        return False, "unresolved review threads"
    head_sha = pr.get("head_sha") or ""
    ok_codex, why_codex = _codex_ok(client, owner, name, number, head_sha)
    if not ok_codex:
        return False, why_codex
    return True, "eligible"


def run_owner_merge_sweep(
    client: GitHubClient,
    config: dict[str, Any],
    prs: list[dict[str, Any]],
    findings: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Merge the owner's PRs in non-fork owner repos when all gates pass.
    Off by default (actions.owner_merge_sweep + dry_run).
    """
    gate = check_action("owner_merge_sweep", config)
    actions = config.get("actions") or {}
    enabled = bool(actions.get("owner_merge_sweep"))
    dry = bool(actions.get("dry_run", True))

    allowed_repos = set(non_fork_owner_repos(config))
    results: list[dict[str, Any]] = []
    by_repo: dict[str, list[dict[str, Any]]] = {}
    for pr in prs:
        by_repo.setdefault(pr.get("repo") or "", []).append(pr)

    default_cache: dict[str, str] = {}
    owner_login = config.get("owner_login") or "ilakkmanoharan"
    for pr in prs:
        repo = pr.get("repo") or ""
        if repo not in allowed_repos:
            continue
        if not pr.get("author") or pr.get("author") != owner_login:
            continue
        owner, _, name = repo.partition("/")
        if repo not in default_cache:
            meta = client.get_repo(owner, name) or {}
            default_cache[repo] = meta.get("default_branch") or "main"
        default_branch = default_cache[repo]
        ok, reason = eligible_for_owner_merge(
            client,
            config,
            pr,
            default_branch=default_branch,
            all_prs=by_repo.get(repo) or prs,
            findings=findings,
        )
        public = redact_repo(config, repo)
        number = int(pr.get("number") or 0)
        head_sha = pr.get("head_sha") or ""
        if not ok:
            results.append(
                {
                    "ok": False,
                    "skipped": True,
                    "reason": reason,
                    "repo": public,
                    "number": number,
                }
            )
            continue
        if not enabled or dry or not gate.allowed:
            results.append(
                {
                    "ok": False,
                    "dry_run": True,
                    "eligible": True,
                    "reason": gate.reason if not gate.allowed else "dry-run/disabled — would merge",
                    "repo": public,
                    "number": number,
                }
            )
            continue
        merged = client.merge_pull(owner, name, number, sha=head_sha, merge_method="merge")
        verified = client.get_pull(owner, name, number) or {}
        results.append(
            {
                "ok": bool(verified.get("merged")),
                "dry_run": False,
                "repo": public,
                "number": number,
                "merge_result": merged,
                "verified": bool(verified.get("merged")),
            }
        )
    return public_safe_structure(config, results)
