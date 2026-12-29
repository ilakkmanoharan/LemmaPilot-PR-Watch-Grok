"""Readiness and compliance findings for discovered PRs."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

# Format issue heuristic mirroring tools/proposal_check.py TeX/HTML false-positive:
# bare `<m` / `$...$` with comparison operators that look like HTML tags.
TEX_HTML_FALSE_POSITIVE = re.compile(r"\$[^$]*<[a-zA-Z]|\\le\s*r\s*<\s*m|0\\le r<m")
VERIFY_REVIEW = re.compile(r'verify\s*:\s*["\']review["\']', re.I)
LINEAGE_HINT = re.compile(r"(?i)(?:parent|lineage|reduction|credits?|based on|#\d{4,})")
# Accompanying paper / publication signals (read-only; no network).
PAPER_FILE = re.compile(
    r"(?:^|.*/)"
    r"(?:(?:paper|manuscript|article|arxiv)[^/]*\.(?:md|tex|pdf|bib)"
    r"|(?:paper|manuscript|article)s?/[^/]+\.(?:md|tex|pdf|bib)"
    r"|[^/]+\.(?:pdf|tex|bib))$",
    re.I,
)
PAPER_BODY = re.compile(
    r"(?:associated\s+publications?|publication(?:\s+link)?s?\s*:|"
    r"arxiv\.org/(?:abs|pdf)/|doi\.org/|10\.\d{4,9}/[-._;()/:A-Z0-9]+|"
    r"https?://[^\s)]+\.(?:pdf))",
    re.I,
)
RESEARCH_HINT = re.compile(
    r"(?:conjecture|theorem|lemma|formal(?:isation|ization)|proof|reduction|"
    r"yang[-_]?mills|mass[-_]?gap|BSD|collatz|mathlib|formal[-_]?papers)",
    re.I,
)


@dataclass
class Finding:
    severity: str  # P0 | P1 | P2
    kind: str
    repo: str
    number: int
    title: str
    blocker: str
    next_action: str
    priority_tag: str = "other"
    url: str = ""
    protected: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _is_protected(config: dict[str, Any], repo: str, number: int) -> bool:
    for item in config.get("protected_prs") or []:
        if item.get("repo") == repo and int(item.get("number") or 0) == int(number):
            return True
    return False


def _unanswered_reviews(pr: dict[str, Any]) -> list[str]:
    unanswered: list[str] = []
    for rev in pr.get("reviews") or []:
        if (rev.get("state") or "").upper() in {"CHANGES_REQUESTED", "COMMENTED"}:
            user = rev.get("user") or "reviewer"
            unanswered.append(f"{user}:{rev.get('state')}")
    return unanswered


def check_pr(pr: dict[str, Any], config: dict[str, Any]) -> list[Finding]:
    """Produce readiness findings for one PR entry."""
    findings: list[Finding] = []
    repo = pr.get("repo") or ""
    number = int(pr.get("number") or 0)
    title = pr.get("title") or ""
    url = pr.get("url") or ""
    tag = pr.get("priority_tag") or "other"
    protected = _is_protected(config, repo, number)

    def add(
        severity: str,
        kind: str,
        blocker: str,
        next_action: str,
        **extra: Any,
    ) -> None:
        findings.append(
            Finding(
                severity=severity,
                kind=kind,
                repo=repo,
                number=number,
                title=title,
                blocker=blocker,
                next_action=next_action,
                priority_tag=tag,
                url=url,
                protected=protected,
                extra=extra,
            )
        )

    if protected:
        add(
            "P2",
            "protected_pr",
            f"PR #{number} is protected (leave alone).",
            "No automatic action. Manual owner review only.",
        )
        return findings

    # Draft that looks ready → move toward merge.
    ci_state = (pr.get("ci") or {}).get("state")
    mergeable = pr.get("mergeable")
    mergeable_state = pr.get("mergeable_state")
    is_draft = bool(pr.get("is_draft"))
    merger = pr.get("merger_verdict")

    if is_draft and ci_state == "success" and mergeable is True:
        body = (pr.get("body") or "").lower()
        incomplete = any(x in body for x in ("wip", "incomplete", "do not merge", "not ready"))
        if not incomplete:
            add(
                "P1",
                "draft_ready",
                "Draft PR looks review-ready (CI green, no incompleteness marker).",
                "Manual review required; no automatic writes.",
            )

    if ci_state in {"failure", "cancelled"}:
        failing = (pr.get("ci") or {}).get("failing") or []
        add(
            "P1" if tag == "other" else "P0",
            "ci_failing",
            f"CI state={ci_state}; failing={failing or 'unknown'}.",
            "Inspect current-head failures; any refresh needs separate owner authorization.",
        )

    if mergeable_state in {"dirty", "behind"} or mergeable is False:
        add(
            "P1",
            "stale_or_conflict",
            f"mergeable={mergeable} mergeable_state={mergeable_state}.",
            "Refresh branch by merging upstream main (merge commit only; never force-push).",
        )

    unanswered = _unanswered_reviews(pr)
    if unanswered:
        add(
            "P1",
            "unanswered_review",
            f"Unanswered reviews: {', '.join(unanswered)}.",
            "Draft a single evidence-backed reply for owner approval; do not auto-ping.",
        )

    # Format / schema heuristics (proposal_check style).
    blob = "\n".join(
        [
            title,
            pr.get("body") or "",
            "\n".join(pr.get("files") or []),
        ]
    )
    if TEX_HTML_FALSE_POSITIVE.search(blob):
        add(
            "P1",
            "format_proposal_check",
            "Possible proposal_check.py TeX/HTML false-positive (e.g. r<m read as HTML).",
            "Replace bare < with \\lt in statements; re-run tools/proposal_check.py locally.",
        )
    if VERIFY_REVIEW.search(blob) or number == 235868:
        add(
            "P1",
            "schema_verify_review",
            'Catalogue rejects verify: "review".',
            "Do not relabel verify. Leave protected cases alone; fix schema only with owner approval.",
        )

    if merger in {"rejected", "rejected_sorryAx"}:
        add(
            "P0" if tag in {"yang-mills", "bsd", "collatz"} else "P1",
            "merger_rejected",
            f"Merger-bot verdict: {merger}.",
            "Record exact blocker; never suppress sorryAx or bypass checker. Fix pin/source only with approval.",
        )

    paper = check_accompanying_paper(pr, config)
    if paper:
        findings.append(paper)

    # Missing lineage on non-owner downstream PRs is handled separately in lineage scan.
    return findings


def _paper_check_enabled(config: dict[str, Any]) -> bool:
    cfg = config.get("readiness") or {}
    paper = cfg.get("accompanying_paper") if isinstance(cfg.get("accompanying_paper"), dict) else cfg
    if isinstance(paper, dict) and "enabled" in paper:
        return bool(paper.get("enabled"))
    return True


def _looks_like_research_pr(pr: dict[str, Any], config: dict[str, Any]) -> bool:
    """Cheap local heuristic; no extra API calls."""
    tag = pr.get("priority_tag") or "other"
    if tag in {"yang-mills", "bsd", "collatz"}:
        return True
    cfg = (config.get("readiness") or {}).get("accompanying_paper") or {}
    if cfg.get("priority_only"):
        return False
    blob = "\n".join(
        [
            pr.get("title") or "",
            (pr.get("body") or "")[:2000],
            "\n".join((pr.get("files") or [])[:40]),
        ]
    )
    return bool(RESEARCH_HINT.search(blob))


def has_accompanying_paper_signal(pr: dict[str, Any]) -> bool:
    """True when the PR already carries a paper file or publication link/section."""
    files = pr.get("files") or []
    if any(isinstance(f, str) and PAPER_FILE.search(f) for f in files):
        return True
    body = pr.get("body") or ""
    return bool(PAPER_BODY.search(body))


def check_accompanying_paper(pr: dict[str, Any], config: dict[str, Any]) -> Finding | None:
    """Flag research PRs that lack an accompanying paper or publication link.

    Read-only and local: uses already-fetched title/body/files only so it cannot
    explode API usage. Configurable via readiness.accompanying_paper.
    """
    if not _paper_check_enabled(config):
        return None
    if not _looks_like_research_pr(pr, config):
        return None
    if has_accompanying_paper_signal(pr):
        return None
    return Finding(
        severity="P2",
        kind="missing_accompanying_paper",
        repo=pr.get("repo") or "",
        number=int(pr.get("number") or 0),
        title=pr.get("title") or "",
        blocker=(
            "Research PR has no accompanying paper file (PDF/TeX/Markdown manuscript) "
            "and no linked publication or Associated publications section in the body."
        ),
        next_action=(
            "Add a paper artifact to the PR or document the publication link under "
            "an Associated publications section."
        ),
        priority_tag=pr.get("priority_tag") or "other",
        url=pr.get("url") or "",
    )


def check_missing_upstream_submission(
    owner_pr: dict[str, Any],
    *,
    has_official_receipt: bool,
    eligible_target: bool,
    verified: bool,
) -> Finding | None:
    """Flag verified owner-repo work with no official upstream receipt."""
    if not (verified and eligible_target and not has_official_receipt):
        return None
    return Finding(
        severity="P0",
        kind="verified_unsubmitted",
        repo=owner_pr.get("repo") or "",
        number=int(owner_pr.get("number") or 0),
        title=owner_pr.get("title") or "",
        blocker="Verified, eligible work has no official upstream submission receipt (PR or live site).",
        next_action="Submit via official process (oma.sh / site receipt) or record exact blocker.",
        priority_tag=owner_pr.get("priority_tag") or "other",
        url=owner_pr.get("url") or "",
    )


def check_downstream_lineage(
    pr: dict[str, Any],
    *,
    expected_parent_refs: list[str],
) -> Finding | None:
    """Flag downstream PRs that omit lineage to a known parent."""
    if not expected_parent_refs:
        return None
    body = (pr.get("body") or "") + "\n" + (pr.get("title") or "")
    if any(ref in body for ref in expected_parent_refs):
        return None
    if LINEAGE_HINT.search(body) and any(ref.lstrip("#") in body for ref in expected_parent_refs):
        return None
    return Finding(
        severity="P1",
        kind="missing_lineage",
        repo=pr.get("repo") or "",
        number=int(pr.get("number") or 0),
        title=pr.get("title") or "",
        blocker=f"Downstream PR omits lineage to parent(s): {', '.join(expected_parent_refs)}.",
        next_action="Draft scoped lineage credit request for owner approval (never auto-send).",
        priority_tag=pr.get("priority_tag") or "other",
        url=pr.get("url") or "",
    )


def analyze(prs: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    """Run readiness checks across a PR list; priority items first in output order."""
    from .classifier import sort_by_priority

    ordered = sort_by_priority(prs, config)
    out: list[dict[str, Any]] = []
    for pr in ordered:
        for finding in check_pr(pr, config):
            row = finding.to_dict()
            # Keep visibility flags for the projector; never attach raw head_repo
            # (private-fork identifiers) onto finding rows destined for export.
            row["private"] = pr.get("private")
            row["_public_observed"] = pr.get("_public_observed")
            out.append(row)
    # Severity then priority tag
    severity_rank = {"P0": 0, "P1": 1, "P2": 2}
    out.sort(
        key=lambda f: (
            severity_rank.get(f.get("severity") or "P2", 9),
            0 if f.get("priority_tag") in {"yang-mills", "bsd", "collatz"} else 1,
            f.get("repo") or "",
            f.get("number") or 0,
        )
    )
    return out
