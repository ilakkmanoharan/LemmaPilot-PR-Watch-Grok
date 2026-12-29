# Specifications and Data Model

> Split from the full design in [`DESIGN.md`](../DESIGN.md). Content is equivalent; prefer the root file when you need the complete document.

## 11. Data Model

Illustrative example, not a live audit result. Public-safe fields only.

```json
{
  "theory_id": "T-3f9a...",
  "area_id": "A01",
  "question_id": "Q01",
  "lemma_id": "L01",
  "batch_id": "L01.B01",
  "parent_paper": { "paper_id": "L01.B01.paper", "receipts": [{ "venue": "scilayer", "url": "https://...", "live_http_status": 200 }] },
  "reductions": [
    {
      "reduction_id": "L01.R1",
      "component_pr": { "repo": "ilakkmanoharan/open-math-agents", "number": 0, "base": "lemma/L01-batch", "is_draft": false, "role": "component_pr" },
      "companion_paper": { "paper_id": "L01.R1.paper", "receipts": [] },
      "hypotheses": [
        {
          "hypothesis_id": "L01.R1.H1",
          "atom_state": "verified",
          "proof": { "proof_id": "L01.R1.H1.P01", "declaration": "...", "source_sha256": "...", "statement_sha256": "...", "toolchain": "...", "axioms": ["propext"], "evidence_url": "..." },
          "component_pr": { "repo": "ilakkmanoharan/open-math-agents", "number": 0, "base": "component/L01.R1", "role": "stacked_on_pending_parent" },
          "official": [
            { "target": "lefttosolve2/open-math-agents:proofs/....lean", "state": "submitted", "receipt_kind": "site_receipt", "site_receipt_id": "...", "site_receipt_live": true, "batch_pr": null, "file_author": "ilakkmanoharan", "file_path": "proofs/....lean", "file_bytes_sha256": "...", "matched_author_path_bytes": true, "file_verdict": "accepted", "submitted_at": "...", "verified_commit": "..." }
          ]
        },
        { "hypothesis_id": "L01.R1.H2", "atom_state": "open", "blocker": "...", "next_action": "..." }
      ]
    }
  ],
  "lemma_batch_prs": [
    { "repo": "ilakkmanoharan/YangMillsResearch", "number": 0, "is_draft": false, "components_linked": ["L01.R1", "L01.R1.H1"], "manifest_complete": true }
  ],
  "mirrors": [{ "canonical": "ilakkmanoharan/open-math-agents#0", "copies": [] }],
  "compliance_findings": []
}
```

**Private ledger only:** owner email address, email message IDs, outreach state, private repository names and refs, lease tokens, raw prompts and unreleased work.

---

## 12. Workers, Cadence and SLAs

| Worker | Cadence | Action | Guardrail |
|---|---|---|---|
| Official submission writer (hourly PR Watch, single writer) | Each research session and hourly | Submits eligible verified proofs in one official batch or unit through `tools/oma.sh` (site receipt by default); records per-hypothesis receipts, accepting a live site receipt or a PR commit matched by author, path and bytes; records each file's batch verdict | Never duplicate a target; never submit open hypotheses as solved; fork PR is not submission |
| Parent-merge child watcher | Event-driven or every 1 to 2 minutes while a parent with checked children is pending | Detects the parent landing, rechecks children, submits them together | Kept for children whose parent is pending in a separate upstream PR |
| Owner-fork role classifier | Every 6 hours | Dedupe mirrors, assign component, stacked, batch or historical role, link to batch | Never count mirrors as separate items |
| Compliance checker | Hourly and daily | Section 8 checks | Read-only |
| CI, format and review police | Hourly | Required checks, local proposal_check.py and schema checks, merge-only refresh | Never force-push, fake proofs or relabel verification |
| Daily inventory and digest | Daily 8:00 AM CST | One digest to Ilak | Read back delivery |
| Venue reconciliation | Weekly | Live receipts for venue entries | No duplicate drafts |

SLAs are unchanged: P0 (verified eligible proof without official receipt, stacked child missing while parent pending, open item presented as verified) alerts within 15 minutes in one batched email; P1 in the daily digest; P2 weekly. Outreach to maintainers and X posts is always drafted for Ilak's explicit approval before anything is sent.

---
