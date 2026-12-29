# CI and Attestation

> Split from the full design in [`DESIGN.md`](../DESIGN.md). Content is equivalent; prefer the root file when you need the complete document.

## 9. Publication Attestation

Her standing declarations, recorded in the private source-of-record AGENTS.md ("Standing author declaration", Dec 27 and Dec 28, 2026) and restated by her: for her original sole-authored research she has the rights to publish, has no co-authors, is the sole author, the work is original and contains no fabricated results, and the title, authors and details are accurate. The publisher reuses these declarations where the venue allows representative authorization.

Automatic checks before any submission: byline and ORCID match; sole authorship consistent with the source metadata; license (CC BY 4.0 where authorized and compatible); title, abstract and version match the files; checksums; proof status labels match the verification records; AI-assistance disclosure present where required; duplicate and DOI check; venue scope.

The automation does **not** blindly tick a venue's per-submission human attestation that the author personally reviewed the manuscript or that no results are fabricated. Where a venue requires such a human statement, the publisher runs the checks and then presents **one concise confirmation per batch** to Ilak, listing the papers and venues. Her AGENTS.md already says a standing declaration is not evidence of a newly performed personal review, and to obtain confirmation when a venue requires a manuscript-specific personal review.

---

## 10. Zero-Cost CI Plan

- Public repositories use free standard GitHub-hosted Linux runners.
- Private repositories use a dedicated self-hosted Lean runner. Self-hosted runners are **not** attached to public repositories, because public pull requests could run untrusted code on them.
- Generated Lean is treated as untrusted: isolated checker, no secrets, no network, bounded resources.
- Backups skip duplicate verification when checksums match the primary's evidence.
- Cache toolchains and Mathlib.
- Trigger verification only when mathematical source or the toolchain changes.
- Actions spending limit set to $0; no paid overage. Paid model API calls stay off unless privately configured with explicit budgets.

---
