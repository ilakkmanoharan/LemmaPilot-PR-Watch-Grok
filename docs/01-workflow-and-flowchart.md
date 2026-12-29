# Workflow and Flowchart

> Split from the full design in [`DESIGN.md`](../DESIGN.md). Content is equivalent; prefer the root file when you need the complete document.

## 1. Executive Summary

**Can separate PRs be submitted together as one batch PR?** Yes, in this form:

- **On Ilak's own repos and forks:** each meaningful reduction, hypothesis and Lean proof gets its own component PR, stacked on its actual predecessor. Those component commits are integrated, by commit ancestry or cherry-pick with provenance, into one lemma integration branch, which becomes **one non-draft lemma batch PR per applicable owner repository**. GitHub PR objects do not nest, so the batch PR contains the components' commits and links to each component PR; it does not contain the PR objects.
- **Upstream at Left to Solve:** the official batch path accepts **one `[batch]` pull request of up to 200 files** under `statements/`, `reductions/` and `proofs/`. A parent reduction and its child hypothesis proofs or reductions **can land in the same batch** when the parent is accepted and lands with it. A child whose in-batch parent does not land is rejected ("its prerequisite ... in this batch was not merged"). A child whose parent sits in a **separate, still-open** upstream PR must wait until that parent is on upstream `main`. The official instructions say **not to also open single PRs** for files sent in a batch. So the individual component PRs stay on the owner side, and the upstream submission is one assembled batch. Filing both upstream would duplicate registered targets. By default `tools/oma.sh` delivers a batch to the Left to Solve site as a signed site receipt, which needs no PR, and falls back to a PR; `OMA_SUBMIT=pr` forces PRs. A live site receipt matched by author, path and bytes is an official receipt (section 5.1).
- **Other upstreams** (mathlib4, formal-conjectures, formal-papers-2026, cslib-frontier) have no official multi-file batch mechanism. Each gets the official unit it accepts, with papers linked rather than added where the venue forbids them (section 5).

**What changed in this revision**
1. The workflow now follows the unified workflow v1.0 flowchart: private intake, theory, research areas and questions, focal lemma, atomic reductions, numbered hypotheses, candidate Lean and companion paper, isolated kernel check, papers, stacked component PRs and lemma batch PR, immediate official submission, preprint publication, catalog and backup, PR-Police monitoring.
2. The earlier "staging queue" framing for owner-fork PRs is replaced by Ilak's **component and stacked owner-fork PR model**. Mirror copies across forks are still deduplicated, and verified proofs that are eligible upstream but not submitted are still flagged.
3. A compliance checker enforces her rules across the related repos (section 8).
4. Conflicting rules are reconciled into one reading (section 6).
5. Publication attestations use her standing declarations, with one concise per-batch confirmation only where a venue requires a human statement (section 9).
6. The zero-cost CI plan is added (section 10).

**Live baseline kept from the previous revision (Dec 29, 2026 CST):** 96 open PRs by Ilak on Left to Solve (94 passing CI; `#235868` and `#274551` blocked); 10 open on formal-papers-2026; formal-conjectures `#10342` merged; 4 merged on CSLib; 244 indexed venue IDs (109 SciLayer, 98 Zenodo, 37 alphaXiv). Open PRs in her own public forks and research repos: `ilakkmanoharan/open-math-agents` 61 (21 drafts), `formal-papers-2026` fork 36 (22 drafts), `formal-conjectures` fork 25 (11 drafts), `YangMillsResearch` 47, `YangMillsMassGapLab` 47. These 216 PRs use 116 distinct head branches, and 64 branches are mirrored in more than one repo. Under the new model they are classified by role (component PR, stacked owner-fork PR, lemma batch PR, mirror, historical review batch), not counted as missed submissions. How many hold verified, upstream-eligible proofs without an official receipt is **not yet classified**.

---

## 2. Research Hierarchy and Units

Ilak's structure: **Theories, each with one or many research areas, each with one or many research questions and lemmas.** The unified workflow v1.0 adds the research question as its own level and starts from the private original prompt.

```text
Theory (T-<16 hex>)                         private original prompt, SHA-256, provenance
└── Research area (A01)
    └── Research question (Q01)
        └── Focal lemma (L01)               the unit of publication
            └── Lemma batch (B01)           one submission unit, not one mathematical proof
                ├── Parent paper            one standalone paper for the whole lemma batch
                ├── Reduction R1            component PR + companion paper when independently reviewable
                │   ├── Hypothesis R1.H1 -> Lean proof P (R1.H1)   component PR + companion paper
                │   └── Hypothesis R1.H2 -> Lean proof P (R1.H2)
                ├── Reduction R2 ...
                ├── One non-draft lemma batch PR per applicable owner repository
                ├── One official upstream batch (or official unit) per eligible upstream target
                └── Individual publication, verification and submission receipts
```

Example from her message: ten reductions with thirty hypotheses supporting one focal lemma give **one parent paper and one lemma batch PR per applicable repository**, plus a companion paper and a component PR for each meaningful reduction, hypothesis and proof, all submitted together as the batch. Ten reductions and thirty hypotheses do not become thirty separate lemma papers.

Identifiers follow the specification: `T-...`, `A01`, `Q01`, `L01`, `R01`, `H01`, `P01`, hierarchical and stable. Each hypothesis keeps its own verification record even inside a batch.

---

## 3. Workflow Flowchart (aligned with research/workflow/FLOWCHART.md)

```mermaid
flowchart TD
  A[Private original prompt and SHA-256] --> B[AI structured theory draft]
  B --> C[Verify literature and novelty]
  C --> D[Research areas and questions]
  D --> E[Focal lemma L]
  E --> F[Atomic reductions R1, R2, ...]
  F --> G[Numbered hypotheses R1.H1 ... and dependency DAG]
  G --> H[Candidate Lean source and companion paper draft]
  H --> I[Isolated kernel check, axiom audit, statement match]
  I --> J{Verified and exact statement?}
  J -- No --> K[Open or conditional: record blocker and next action]
  K --> G
  J -- Yes --> L[Parent paper and atomic companion papers with evidence]
  L --> M[Stacked component PRs on owner repo or fork<br/>integrated into one non-draft lemma batch PR per applicable repo]
  M --> N{Public-safe and eligible official target?}
  N -- Yes, parent not pending elsewhere --> O[Official submit now in the same session<br/>one upstream batch or official unit; verify receipt per hypothesis]
  N -- Parent already pending in a separate upstream PR --> S[Stacked owner-fork PR for the checked children<br/>fast parent-merge watch armed]
  S -. Parent lands on upstream main .-> N
  N -- No --> P[BLOCKED - NOT SUBMITTED: exact reason, next action, continue]
  L --> Q[Eligible preprint publication: SciLayer then other venues<br/>live URL and receipt per named paper]
  Q --> QC{Venue needs a human attestation?}
  QC -- Yes --> QA[One concise per-batch confirmation to Ilak]
  QC -- No --> R
  O --> R[Catalog and private backup<br/>checksums, receipts, mirror dedupe]
  P --> R
  QA --> R
  R --> CC[Compliance checker<br/>papers, receipts, drafts, batch completeness, backups, AGENTS.md, unsubmitted proofs, open-as-verified]
  CC --> T2[PR-Police: review, CI and publication monitoring]
  T2 --> T{Action or independent ready work?}
  T -- Action --> H
  T -- Independent --> D
  T2 --> U[Owner alert and independent audit<br/>outreach drafts for Ilak's approval]
```

Each stage writes identity, version and evidence. A blocked atom or venue does not prevent independent work. The two nodes added to the v1.0 flowchart are the pending-parent branch (stacked owner-fork PR plus fast watch) and the compliance checker; the attestation check sits on the publication path.

**Monitoring after submission (kept from the previous design):** CI green and non-draft, review findings answered once with evidence, merge or live-site registration, then attribution and lineage verified before an item is called credited. Stale branches are refreshed by merging upstream `main`, never by force-push.

---

## 4. States

States follow the specification's separate axes, so one status never hides another.

| Axis | States |
|---|---|
| Atom (reduction, hypothesis, proof) | `candidate`, `open`, `conditional`, `verified`, `counterexample`, `superseded` |
| Owner PR (component or lemma batch) | `prepared`, `open`, `checking`, `changes_requested`, `accepted`, `merged`, `closed`; draft flag recorded separately |
| Official upstream | `not_assessed`, `eligible`, `blocked_not_submitted`, `submitted`, `accepted`, `merged` |
| Paper | `prepared`, `submitted`, `published`, `accepted`, `indexed`, `blocked` |
| Owner-fork role | `component_pr`, `stacked_on_pending_parent`, `lemma_batch_pr`, `mirror_copy`, `historical_review_batch`, `unclassified` |

```mermaid
stateDiagram-v2
    [*] --> candidate
    candidate --> open: check fails or not attempted
    candidate --> conditional: proved only under stated assumptions
    candidate --> verified: trusted kernel, axioms and statement match
    open --> verified: later proof
    verified --> component_pr: component PR on owner repo or fork
    component_pr --> lemma_batch_pr: integrated into non-draft batch PR
    verified --> stacked_on_pending_parent: parent already pending upstream
    stacked_on_pending_parent --> eligible: parent on upstream main, rechecked
    lemma_batch_pr --> eligible: public-safe, target free, rules allow
    verified --> eligible: eligible target, same session
    eligible --> submitted: official batch or unit, receipt read back
    eligible --> blocked_not_submitted: exact blocker recorded
    blocked_not_submitted --> eligible: blocker clears
    submitted --> accepted: checker accepts
    accepted --> merged: upstream merge
    merged --> credited: attribution and lineage verified
```

**Core invariants**
1. A local Lean check is not a submission receipt.
2. An owner-fork or component PR is not an official upstream submission. It is still a required traceability record, and a verified proof behind it that is eligible upstream and has no official receipt is flagged `BLOCKED — NOT SUBMITTED` or submitted.
3. Checker acceptance is not a merge.
4. A merge is not verified credit until attribution, live site listing and downstream lineage are checked.
5. A paper is credited only when the DOI record and ORCID show Ilak as author.
6. A batch is fully verified only when every required obligation is discharged. Open or conditional hypotheses stay labeled open or conditional and are never transmitted as solved.
7. One registered target gets one official submission. Component PRs and the batch never both go upstream for the same target.
8. A **live site receipt** that matches the file's author, path and bytes is an official submission receipt, equal to a PR commit that carries those bytes. A local pass, a queue entry ("waits in your batch"), a shadow receipt, a branch or a batch summary is not delivery.
9. Delivery is tracked per file inside a batch, by each file's own verdict, not only by the batch PR's merge status.

**Owner-fork PR classification (replaces the staging-queue classifier)**
1. Dedupe mirrors: group by head branch and statement hash across repos; keep one canonical copy and list the rest as `mirror_copy`.
2. Assign the role from the PR body, base branch and linked batch: component PR, stacked PR on a pending parent, lemma batch PR, or historical review batch.
3. Link each component to its lemma batch, reduction, hypothesis and proof IDs, and to its companion paper.
4. For each verified component, check the official submission register: eligible target, free, not already submitted. Eligible with no receipt is a P0 finding. No registered target, or a target already covered, is recorded with the reason and does not alarm.
5. `unclassified` stays a verification gap, never a missed-submission count.

---
