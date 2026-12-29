"""Parent-merge watcher: auto-detect + manual registrations."""

from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

from .github_client import GitHubClient
from .privacy import redact_text

log = logging.getLogger(__name__)

PR_REF = re.compile(r"^(?P<repo>[^/#]+/[^/#]+)#(?P<num>\d+)$")
REDUCTION_PATH = re.compile(r"^reductions/(.+)\.lean$", re.I)
CHILD_PROOF = re.compile(r"^proofs/(.+)\.lean$", re.I)


@dataclass
class ParentWatchAlert:
    parent_ref: str
    parent_merged: bool
    child_target: str
    prepared: bool
    has_receipt: bool
    receipt: str | None
    blocker: str
    next_action: str
    severity: str = "P0"
    source: str = "manual"  # manual | auto

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_pr_ref(ref: str) -> tuple[str, int] | None:
    m = PR_REF.match(ref.strip())
    if not m:
        return None
    return m.group("repo"), int(m.group("num"))


def live_site_receipt_ok(url: str, *, timeout: float = 20.0) -> bool:
    if not url:
        return False
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False
    try:
        resp = requests.get(url, timeout=timeout, allow_redirects=True)
        return resp.status_code == 200
    except requests.RequestException as exc:
        log.debug("site receipt check failed: %s", exc)
        return False


def pr_receipt_exists(client: GitHubClient, receipt: str) -> bool:
    if not receipt:
        return False
    m = re.search(r"github\.com/([^/]+)/([^/]+)/pull/(\d+)", receipt)
    if m:
        return client.get_pull(m.group(1), m.group(2), int(m.group(3))) is not None
    parsed = parse_pr_ref(receipt)
    if parsed:
        owner, name = parsed[0].split("/", 1)
        return client.get_pull(owner, name, parsed[1]) is not None
    return False


def has_official_receipt(
    client: GitHubClient,
    receipt: str | None,
    *,
    child_target: str | None = None,
    upstream_repo: str | None = None,
    author: str | None = None,
) -> bool:
    """
    Official receipt = live site page for the problem, or a PR/commit on the
    upstream that carries the child path. Reachability of an arbitrary URL is
    not enough (DESIGN.md per-file receipt invariant).
    """
    if not receipt:
        return False

    # Live Left to Solve site receipt — must be lefttosolve.com/p/...
    if "lefttosolve.com/p/" in receipt:
        return live_site_receipt_ok(receipt)

    # Upstream PR receipt
    m = re.search(r"github\.com/([^/]+)/([^/]+)/pull/(\d+)", receipt)
    parsed = parse_pr_ref(receipt) if not m else None
    if m or parsed:
        if m:
            owner, name, number = m.group(1), m.group(2), int(m.group(3))
            repo_full = f"{owner}/{name}"
        else:
            assert parsed is not None
            repo_full, number = parsed
            owner, name = repo_full.split("/", 1)
        if upstream_repo and repo_full != upstream_repo:
            return False  # fork/other-repo PR is not official upstream delivery
        pr = client.get_pull(owner, name, number)
        if not pr:
            return False
        if author and (pr.get("user") or {}).get("login") != author:
            # Still OK if the PR exists upstream for the target path
            pass
        if child_target:
            files = client.get_pull_files(owner, name, number, max_pages=3)
            if child_target not in files and not any(
                f.startswith(child_target.rstrip("*")) for f in files
            ):
                return False
        return True

    # Bare path occupancy on upstream main
    if upstream_repo and child_target and not receipt.startswith("http"):
        owner, _, name = upstream_repo.partition("/")
        return client.path_occupied_on_default(owner, name, child_target)

    # Generic HTTP-200 pages are NOT receipts
    return False


def parent_is_merged(client: GitHubClient, parent_ref: str) -> bool:
    parsed = parse_pr_ref(parent_ref)
    if not parsed:
        return False
    repo, number = parsed
    owner, name = repo.split("/", 1)
    data = client.get_pull(owner, name, number)
    return bool(data and data.get("merged"))


def reduction_stem(path: str) -> str | None:
    m = REDUCTION_PATH.match(path)
    if not m:
        return None
    return m.group(1)


def child_target_candidates(stem: str) -> list[str]:
    """
    Left to Solve naming: a reduction reductions/FOO.lean or reductions/FOO.R1.lean
    has children under proofs/FOO... (hypotheses H1, H2, …).
    """
    return [
        f"proofs/{stem}.",  # prefix
        f"proofs/{stem}.H",
        f"reductions/{stem}.H",
    ]


def _path_on_main(client: GitHubClient, owner: str, name: str, path: str) -> bool:
    return client.path_occupied_on_default(owner, name, path, ref="main")


def _any_child_on_main(client: GitHubClient, owner: str, name: str, stem: str) -> list[str]:
    """Best-effort: search code for proof files with the reduction stem."""
    found: list[str] = []
    # Search API: filename stem in proofs/
    q = f"repo:{owner}/{name} path:proofs {stem}"
    try:
        items = client.search_code(q, max_pages=1)
    except Exception as exc:  # noqa: BLE001
        log.debug("child code search failed: %s", exc)
        items = []
    for it in items:
        path = it.get("path") or ""
        if path.startswith("proofs/") and stem in path:
            found.append(path)
    return found


def _owner_open_child_pr(
    client: GitHubClient, upstream: str, author: str, stem: str
) -> str | None:
    q = f"repo:{upstream} is:pr is:open author:{author} {stem}"
    raw = client.get("/search/issues", params={"q": q, "per_page": 5})
    if isinstance(raw, dict):
        for item in raw.get("items") or []:
            return f"{upstream}#{item.get('number')}"
    return None


def auto_detect_parent_children(
    client: GitHubClient,
    config: dict[str, Any],
    *,
    days: int = 14,
) -> list[dict[str, Any]]:
    """
    Auto-detect recently merged owner reductions and whether children have receipts.
    Manual registrations remain the override/additive source.
    """
    alerts: list[ParentWatchAlert] = []
    author = config.get("discovery", {}).get("author") or config.get("owner_login") or "ilakkmanoharan"
    upstreams = [
        u["repo"]
        for u in config.get("upstreams", [])
        if isinstance(u, dict) and u.get("priority") and u.get("repo")
    ]
    if not upstreams:
        return []

    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    for upstream in upstreams:
        owner, _, name = upstream.partition("/")
        q = f"repo:{upstream} is:pr is:merged author:{author} merged:>{since}"
        raw = client.get("/search/issues", params={"q": q, "per_page": 30, "sort": "updated"})
        items = (raw.get("items") if isinstance(raw, dict) else None) or []
        for item in items:
            number = int(item.get("number") or 0)
            try:
                files = client.get_pull_files(owner, name, number, max_pages=2)
            except Exception as exc:  # noqa: BLE001
                log.debug("auto parent files failed #%s: %s", number, exc)
                continue
            reductions = [f for f in files if REDUCTION_PATH.match(f)]
            if not reductions:
                continue
            parent_ref = f"{upstream}#{number}"
            for red in reductions:
                stem = reduction_stem(red)
                if not stem:
                    continue
                on_main = _any_child_on_main(client, owner, name, stem)
                owner_pr = _owner_open_child_pr(client, upstream, author, stem)
                # Site receipt heuristic: lefttosolve.com/p/<slug> derived from stem tip
                slug = stem.split(".")[0].replace("_", "-").lower()
                site = f"https://lefttosolve.com/p/{slug}"
                site_ok = live_site_receipt_ok(site)

                has_receipt = bool(on_main) or site_ok
                child_target = on_main[0] if on_main else f"proofs/{stem}.H*.lean"
                if has_receipt:
                    continue
                prepared = bool(owner_pr)
                alerts.append(
                    ParentWatchAlert(
                        parent_ref=parent_ref,
                        parent_merged=True,
                        child_target=child_target,
                        prepared=prepared,
                        has_receipt=False,
                        receipt=owner_pr,
                        blocker=(
                            f"Parent reduction {red} in {parent_ref} merged; "
                            f"no official child proof/receipt found for stem `{stem}`."
                        ),
                        next_action=(
                            "If a child is prepared, submit now if the target is free; "
                            "never duplicate an occupied target. Accept live site receipts."
                            if prepared
                            else "Prepare child proof for the free target, or record why not."
                        ),
                        source="auto",
                    )
                )
    return [a.to_dict() for a in alerts]


def evaluate_manual_registrations(
    client: GitHubClient,
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    alerts: list[ParentWatchAlert] = []
    for reg in config.get("parent_watch", {}).get("registrations") or []:
        parent_ref = reg.get("parent_pr") or ""
        child_target = reg.get("child_target") or ""
        prepared = bool(reg.get("prepared"))
        receipt = reg.get("receipt")
        merged = parent_is_merged(client, parent_ref) if parent_ref else False
        upstream = None
        parsed = parse_pr_ref(parent_ref)
        if parsed:
            upstream = parsed[0]
        author = config.get("discovery", {}).get("author") or config.get("owner_login")
        got_receipt = has_official_receipt(
            client,
            receipt,
            child_target=child_target,
            upstream_repo=upstream,
            author=author,
        )
        if not merged:
            continue
        if got_receipt:
            continue
        alerts.append(
            ParentWatchAlert(
                parent_ref=parent_ref,
                parent_merged=True,
                child_target=child_target,
                prepared=prepared,
                has_receipt=False,
                receipt=receipt,
                blocker=(
                    f"Parent {parent_ref} merged; prepared child target "
                    f"{child_target} has no official submission receipt."
                    if prepared
                    else f"Parent {parent_ref} merged but child was not marked prepared."
                ),
                next_action=(
                    "Submit prepared child now if lease/target free; never duplicate."
                    if prepared
                    else "Prepare child branch, recheck, then submit if target free."
                ),
                source="manual",
            )
        )
    return [a.to_dict() for a in alerts]


def evaluate_registrations(
    client: GitHubClient,
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Manual registrations override/add; auto-detect fills gaps."""
    manual = evaluate_manual_registrations(client, config)
    auto = auto_detect_parent_children(
        client,
        config,
        days=int((config.get("parent_watch") or {}).get("auto_detect_days") or 14),
    )
    # Manual wins on same parent_ref+child_target
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for a in manual + auto:
        key = (a.get("parent_ref") or "", a.get("child_target") or "")
        if key in seen:
            continue
        seen.add(key)
        # Redact any accidental private material in free text
        a["blocker"] = redact_text(config, a.get("blocker"))
        a["next_action"] = redact_text(config, a.get("next_action"))
        out.append(a)
    return out


def load_prepared_map(path: str | Path | None) -> list[dict[str, Any]]:
    if not path:
        return []
    p = Path(path)
    if not p.is_file():
        return []
    import json

    data = json.loads(p.read_text(encoding="utf-8"))
    return list(data if isinstance(data, list) else data.get("registrations") or [])
