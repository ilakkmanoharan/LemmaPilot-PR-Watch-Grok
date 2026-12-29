# Implementation Plan

> Split from the full design in [`DESIGN.md`](../DESIGN.md). Content is equivalent; prefer the root file when you need the complete document.

## 13. Repository Placement and Layout

**Decision (Ilak, December 29, 2026):** the automation's public home is this repository, [`ilakkmanoharan/LemmaPilot-PR-Watch-Grok`](https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch-Grok). Design, governing workflow copies, split documentation and (later) automation code live here.

[`ilakkmanoharan/LemmaPilot-PR-Watch`](https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch) remains an **existing related public register**. This project **reads and links to** its baseline registers (`PUBLIC_PR_REGISTER.tsv`, `VENUE_LINKS.tsv`, `PRIORITY_CASES.md`, venue tables and police incident notes) rather than duplicating them. Outreach drafts that cite the public provenance register continue to point at LemmaPilot-PR-Watch. Private ledgers, outreach state and email message IDs stay in a private companion repository and are not copied here.

```text
ilakkmanoharan/LemmaPilot-PR-Watch-Grok/   (PUBLIC: design, docs and planned automation home)
├── README.md                              # Overview and document index
├── AGENTS.md                              # Points agents at DESIGN.md and research/workflow/
├── DESIGN.md                              # Full design (this document)
├── docs/                                  # Same design, split for browsing
│   ├── README.md
│   ├── 01-workflow-and-flowchart.md
│   ├── 02-specifications-and-data-model.md
│   ├── 03-batching-and-research-rules.md
│   ├── 04-compliance-checker.md
│   ├── 05-ci-and-attestation.md
│   ├── 06-incident-log.md
│   ├── 07-outreach-drafts.md              # DRAFTS ONLY — not sent
│   └── 08-implementation-plan.md
├── research/workflow/                     # Governing flowchart and rulebook (copied; see SOURCE.md)
│   ├── FLOWCHART.md
│   ├── RULEBOOK.md
│   ├── SOURCE.md
│   └── … sibling public workflow docs
├── src/                                   # Planned; not implemented in this documentation pass
│   ├── discovery/                         # Upstream, fork, research-repo, site and venue scanners
│   ├── owner-prs/                         # Owner-fork role classifier: component, stacked, batch, mirror
│   ├── batches/                           # Lemma batch assembly and manifest checks
│   ├── compliance/                        # Read-only compliance checker (section 8)
│   ├── verifier/                          # Lean preflight, proposal_check.py and schema lint, anon HTTP 200
│   ├── watcher/                           # Parent-merge child watch and pre-approved delivery
│   ├── papers/                            # Paper track: draft, submitted, published/live, credited
│   ├── repair/                            # Merge-only upstream main refresh
│   ├── lineage/                           # Target dependency graph and credit verifier
│   └── notify/                            # Batched owner alerts and approval-gated drafts
└── state/                                 # Planned public-safe ledger and incident log
    ├── ledger.json
    └── incidents.jsonl

Related public register (do not duplicate here):
  ilakkmanoharan/LemmaPilot-PR-Watch/
  ├── PUBLIC_PR_REGISTER.tsv
  ├── VENUE_LINKS.tsv
  ├── PRIORITY_CASES.md
  ├── VENUES.md
  └── police/ … incident notes and playbooks

Private companion repository (PRIVATE): private ledger, outreach state and email message IDs,
owner contact settings, lease tokens, private repo references, snapshots.
```

GitHub Actions workflows for parent-merge backstop, owner-PR classify, CI police and daily digest are planned for a later implementation phase in this repository; they are not added in this documentation-only pass. The fast child watch (section 4.4) runs on an always-on worker, not on the Actions cron.

---

## 17. Implementation Phases

1. **Phase 0: Ledger and guardrails.** Hierarchy ledger (theory, area, question, lemma, batch, reduction, hypothesis, proof), private ledger split, permission preflight, zero-cost CI settings.
2. **Phase 1: Discovery and owner-fork role classifier.** Scan upstream, owner-fork and research-repo PRs and papers; dedupe mirrors; assign component, stacked, batch and historical roles; anonymous HTTP 200 readback; daily digest.
3. **Phase 2: Batch assembly and official submission.** Component PRs linked to one non-draft lemma batch PR per applicable owner repo; one official upstream batch or unit per eligible target; per-hypothesis receipts; parent-merge child watcher for pending parents.
4. **Phase 3: Compliance checker.** Section 8 checks, including AGENTS.md and backup drift.
5. **Phase 4: CI, format and review watch.** Merge-only refresh; local format and schema checks; approval-gated reply drafts.
6. **Phase 5: Publication, credit and lineage.** Parent and companion papers, attestation checks with one per-batch confirmation where required, DOI and ORCID credit, lineage audits, approval-gated outreach drafts.
