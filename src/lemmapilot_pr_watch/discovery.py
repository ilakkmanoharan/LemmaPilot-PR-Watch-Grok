"""Discover ilakkmanoharan PRs across configured upstreams and owner repos."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any

from .classifier import classify_pr
from .config import all_watch_repos, is_private_repo, redact_repo
from .github_client import GitHubClient
from .privacy import configured_public

log = logging.getLogger(__name__)

MERGER_BOT = re.compile(r"lefttosolve-merger|merger\[bot\]", re.I)
BATCH_VERDICT = re.compile(
    r"(?P<path>(?:proofs|reductions|statements)/[^\s:`]+)\s*[:\-–]\s*(?P<verdict>\w+)",
    re.I,
)


def _split_repo(full: str) -> tuple[str, str]:
    owner, _, name = full.partition("/")
    return owner, name


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _search_author_prs(
    client: GitHubClient,
    repo: str,
    author: str,
    *,
    state: str = "open",
    max_pages: int = 3,
    extra_qualifiers: str = "",
) -> list[dict[str, Any]]:
    q = f"repo:{repo} is:pr state:{state} author:{author}"
    if extra_qualifiers:
        q = f"{q} {extra_qualifiers}"
    items: list[dict[str, Any]] = []
    page = 1
    while page <= max_pages:
        raw = client.get("/search/issues", params={"q": q, "per_page": 100, "page": page})
        if not isinstance(raw, dict):
            break
        batch = raw.get("items") or []
        items.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return items


def _dedupe_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[int] = set()
    out: list[dict[str, Any]] = []
    for item in items:
        num = int(item.get("number") or 0)
        if num in seen:
            continue
        seen.add(num)
        out.append(item)
    return out


def _extract_batch_verdicts(comments: list[dict[str, Any]]) -> list[dict[str, str]]:
    verdicts: list[dict[str, str]] = []
    for c in comments:
        user = (c.get("user") or {}).get("login") or ""
        body = c.get("body") or ""
        if not MERGER_BOT.search(user) and "[batch]" not in body.lower() and "verdict" not in body.lower():
            # Still parse merger-ish comments even if login differs
            if "accepted" not in body.lower() and "rejected" not in body.lower():
                continue
        for m in BATCH_VERDICT.finditer(body):
            verdicts.append({"path": m.group("path"), "verdict": m.group("verdict").lower(), "by": user})
    return verdicts


def _merger_verdict(comments: list[dict[str, Any]]) -> str | None:
    for c in reversed(comments):
        user = (c.get("user") or {}).get("login") or ""
        body = (c.get("body") or "").lower()
        if MERGER_BOT.search(user) or "lefttosolve" in user.lower():
            if "reject" in body:
                return "rejected"
            if "accept" in body or "merged" in body or "land" in body:
                return "accepted"
            if "sorryax" in body:
                return "rejected_sorryAx"
    return None


def _ci_summary(check_runs: list[dict[str, Any]], status: dict[str, Any] | None) -> dict[str, Any]:
    """No readiness from absent, incomplete, skipped, or unknown checks."""
    failing, pending, unknown = [], [], []
    positive = False
    failure_states = {"failure", "timed_out", "cancelled", "action_required", "startup_failure", "stale", "error"}
    for check in check_runs:
        state, conclusion = check.get("status"), check.get("conclusion")
        if state != "completed":
            pending.append("check-run")
        elif conclusion in failure_states:
            failing.append("check-run")
        elif conclusion == "success":
            positive = True
        else:
            unknown.append("check-run")  # neutral/skipped/missing is not proof of success
    combined = status.get("state") if isinstance(status, dict) else None
    if combined in {"failure", "error"}:
        failing.append("combined-status")
    elif combined == "pending":
        pending.append("combined-status")
    elif combined == "success":
        positive = True
    else:
        unknown.append("combined-status")
    # A reported successful aggregate cannot override individual non-success statuses.
    for item in (status or {}).get("statuses") or []:
        st = item.get("state")
        if st in {"failure", "error"}:
            failing.append("commit-status")
        elif st == "pending":
            pending.append("commit-status")
        elif st != "success":
            unknown.append("commit-status")
    state = ("failure" if failing else "pending" if pending else
             "unknown" if unknown or not positive else "success")
    return {"state": state, "failing": failing, "pending": pending, "combined": combined}


def enrich_pr(
    client: GitHubClient,
    config: dict[str, Any],
    repo: str,
    item: dict[str, Any],
    *,
    deep: bool = True,
    files_only: bool = False,
) -> dict[str, Any]:
    """Normalize a search/list PR into a ledger entry.

    Always fetches pull metadata (draft/mergeable) when possible. Deep mode also
    loads files, comments, reviews and CI (rate-limit heavy). `files_only` fetches
    paths for classification without comments/CI.
    """
    owner, name = _split_repo(repo)
    number = int(item.get("number") or 0)
    if not configured_public(config, repo):
        raise ValueError("Repository is not on the public allowlist.")
    private = False
    public_repo = redact_repo(config, repo)

    # Search results are issue-shaped; pull endpoint has mergeability / draft.
    # Private repos may be fetched for monitoring but must never be emitted publicly.
    detail = item
    try:
        pulled = client.get_pull(owner, name, number)
        if pulled:
            detail = pulled
    except Exception:
        raise ValueError("Pull metadata unavailable.") from None
    head = detail.get("head") or {}
    base = detail.get("base") or {}
    head_repo, base_repo = head.get("repo") or {}, base.get("repo") or {}
    if (head_repo.get("private") is not False or base_repo.get("private") is not False
            or head_repo.get("visibility", "public") != "public"
            or base_repo.get("visibility", "public") != "public"
            or (base_repo.get("full_name") or "").casefold() != repo.casefold()
            or not head_repo.get("full_name")
            or is_private_repo(config, head_repo["full_name"])):
        raise ValueError("Public visibility of exact PR repositories not established.")
    head_sha = head.get("sha") or ""
    files: list[str] = []
    comments: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []
    ci: dict[str, Any] = {"state": "unknown"}

    need_files = deep or files_only
    if need_files and head_sha:
        try:
            files = client.get_pull_files(owner, name, number)
            if type(detail.get("changed_files")) is not int or len(files) != detail["changed_files"]:
                raise ValueError("Changed-path coverage incomplete.")
        except Exception as exc:  # noqa: BLE001
            raise ValueError("Changed paths unavailable; priority coverage incomplete.") from None
    if deep and head_sha:
        try:
            comments = client.get_issue_comments(owner, name, number)
        except Exception as exc:  # noqa: BLE001
            log.debug("comments fetch failed; coverage incomplete")
        try:
            reviews = client.get_reviews(owner, name, number)
        except Exception as exc:  # noqa: BLE001
            log.debug("reviews fetch failed; coverage incomplete")
        try:
            status = client.get_combined_status(owner, name, head_sha)
            checks = client.get_check_runs(owner, name, head_sha)
            ci = _ci_summary(checks, status)
        except Exception as exc:  # noqa: BLE001
            log.debug("CI fetch failed; coverage incomplete")

    head_repo_full = None
    if isinstance(head.get("repo"), dict):
        head_repo_full = head["repo"].get("full_name")

    # Keep the real repo name in memory for actions; redact only when emitting
    # public artifacts/logs/issues (see privacy.public_safe_pr).
    entry = {
        "repo": repo,
        "number": number,
        "url": detail.get("html_url") or item.get("html_url") or f"https://github.com/{repo}/pull/{number}",
        "title": detail.get("title") or item.get("title") or "",
        "body": (detail.get("body") or item.get("body") or "")[:4000],
        "author": ((detail.get("user") or item.get("user") or {}).get("login")),
        "is_draft": bool(detail.get("draft")),
        "state": detail.get("state") or item.get("state") or "open",
        "merged": bool(detail.get("merged")),
        "mergeable": detail.get("mergeable"),
        "mergeable_state": detail.get("mergeable_state"),
        "head_ref": head.get("ref") or "",
        "head_sha": head_sha,
        "head_repo": head_repo_full,
        "base_ref": base.get("ref") or "",
        "files": files,
        "labels": [
            (lab.get("name") if isinstance(lab, dict) else str(lab))
            for lab in (detail.get("labels") or item.get("labels") or [])
        ],
        "ci": ci,
        "reviews": [
            {
                "state": r.get("state"),
                "user": (r.get("user") or {}).get("login"),
                "submitted_at": r.get("submitted_at"),
            }
            for r in reviews
        ],
        "merger_verdict": _merger_verdict(comments),
        "batch_file_verdicts": _extract_batch_verdicts(comments),
        "updated_at": detail.get("updated_at") or item.get("updated_at"),
        "created_at": detail.get("created_at") or item.get("created_at"),
        "scanned_at": _now_iso(),
        "private": private,
        "_public_observed": True,
    }
    classification = classify_pr(entry, config)
    entry["priority_tag"] = classification.tag
    entry["priority_patterns"] = classification.matched_patterns
    entry["is_priority"] = classification.is_priority
    return entry


def discover(
    client: GitHubClient,
    config: dict[str, Any],
    *,
    priority_only: bool = False,
    deep: bool = True,
    repos: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Scan configured repos for the owner's open PRs."""
    author = config.get("discovery", {}).get("author") or config.get("owner_login") or "ilakkmanoharan"
    max_pages = int(config.get("discovery", {}).get("max_pages_per_repo") or 5)
    target_repos = repos or all_watch_repos(config)

    # Prefer priority upstreams first when priority_only.
    if priority_only:
        preferred = [
            u["repo"]
            for u in config.get("upstreams", [])
            if isinstance(u, dict) and u.get("priority") and u.get("repo")
        ]
        preferred.extend(r for r in target_repos if r not in preferred)
        target_repos = preferred

    # Priority runs stay cheap: primary upstream only (owner topic repos are on hourly).
    if priority_only:
        priority_upstream = [
            u["repo"]
            for u in config.get("upstreams", [])
            if isinstance(u, dict) and u.get("priority") and u.get("repo")
        ]
        target_repos = priority_upstream or target_repos[:1]

    ledger_entries: list[dict[str, Any]] = []
    for repo in target_repos:
        if not configured_public(config, repo):
            continue  # private discovery belongs exclusively to the private hourly worker
        try:
            owner, name = _split_repo(repo)
            meta = client.get_repo(owner, name)
            if not meta or meta.get("private") is not False or meta.get("visibility", "public") != "public":
                log.warning("Repository visibility unavailable; public scan skipped.")
                continue
            if priority_only:
                upstream_priority = any(
                    u.get("repo") == repo and u.get("priority")
                    for u in config.get("upstreams", [])
                    if isinstance(u, dict)
                )
                if upstream_priority:
                    # On the primary upstream, list all author PRs and classify locally
                    # (keyword search misses path-only priority signals).
                    items = _search_author_prs(
                        client, repo, author, state="open", max_pages=max_pages
                    )
                else:
                    # GitHub search allows at most five AND/OR/NOT operators — split queries.
                    keyword_groups = [
                        "yang-mills OR YangMills OR mass-gap",
                        "BSD OR Weierstrass OR strongBSD",
                        "Collatz OR collatz",
                    ]
                    keyworded: list[dict[str, Any]] = []
                    for group in keyword_groups:
                        keyworded.extend(
                            _search_author_prs(
                                client,
                                repo,
                                author,
                                state="open",
                                max_pages=max_pages,
                                extra_qualifiers=group,
                            )
                        )
                    drafts = _search_author_prs(
                        client,
                        repo,
                        author,
                        state="open",
                        max_pages=max_pages,
                        extra_qualifiers="is:draft",
                    )
                    items = _dedupe_items(keyworded + drafts)
            else:
                items = _search_author_prs(client, repo, author, state="open", max_pages=max_pages)
        except Exception as exc:  # noqa: BLE001
            log.warning("Discovery failed; coverage incomplete.")
            continue
        log.info("Discovered public-repository candidates; exact head visibility still required.")
        for item in items:
            try:
                rough = {
                    "title": item.get("title"),
                    "body": item.get("body"),
                    "labels": item.get("labels"),
                }
                tag = classify_pr(rough, config)
                if priority_only:
                    if tag.is_priority:
                        entry = enrich_pr(client, config, repo, item, deep=True)
                    else:
                        # Fetch paths before excluding — priority may appear only in filenames.
                        entry = enrich_pr(client, config, repo, item, deep=False, files_only=True)
                        if entry.get("is_priority") or entry.get("is_draft"):
                            entry = enrich_pr(client, config, repo, item, deep=True)
                        else:
                            continue
                    if not entry.get("is_priority") and not entry.get("is_draft"):
                        continue
                else:
                    entry = enrich_pr(client, config, repo, item, deep=deep)
                ledger_entries.append(entry)
            except Exception as exc:  # noqa: BLE001
                log.warning("PR enrichment unavailable; coverage incomplete.")

    return ledger_entries
