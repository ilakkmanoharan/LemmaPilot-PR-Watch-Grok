# LemmaPilot-PR-Watch-Police-Automation: Design, Workflow, Specifications and Credit Incident Review

**Owner:** Ilakkuvaselvi Manoharan (`@ilakkmanoharan`, ORCID [0009-0008-8073-5416](https://orcid.org/0009-0008-8073-5416))  
**Date:** December 29, 2026 (America/Chicago, CST, UTC-6)  
**Status:** Design, documentation and the first working automation live in https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch-Grok. Safe actions default to dry-run. No emails, PR comments or X posts are sent automatically (outreach remains draft-only).  
**Revision:** Updated for Ilak's lemma-centered batching rules, the immediate official upstream submission gate, and the unified workflow v1.0 in [UniversalProbabilisticStateAssignmentModel/research/workflow/FLOWCHART.md](https://github.com/ilakkmanoharan/UniversalProbabilisticStateAssignmentModel/blob/main/research/workflow/FLOWCHART.md) and [research/workflow/RULEBOOK.md](https://github.com/ilakkmanoharan/UniversalProbabilisticStateAssignmentModel/blob/main/research/workflow/RULEBOOK.md). **Governing workflow:** the v1.0 flowchart and rulebook govern wherever they are more specific than older AGENTS.md wording; the rulebook itself says it "supersedes earlier one-paper-only batching interpretations for new work", while "current research-specific contribution policies and upstream rules retain precedence for submission eligibility". Corrected Dec 29, 2026, about 1:30 AM CST: policy files were re-fetched by exact path, the inventory columns were recomputed, and Left to Solve site-receipt delivery was added. The earlier review corrections (incident facts, SLAs, drafts) are kept.  
**Public-repo copy:** Personal email addresses, private repository names, email message IDs and outreach state have been removed from this document. Keep them in the private ledger only. The private Page carries the private-repo inventory in a marked private section.

---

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

## 5. Can Separate PRs Be Submitted Together as a Batch PR?

### 5.1 Left to Solve (`lefttosolve2/open-math-agents`)

| Question | Finding | Source |
|---|---|---|
| Is there an official batch? | Yes. Checked files go together as one batch; files routed to GitHub go as **one pull request titled "[batch] ..."**. `OMA_BATCH=0` sends one PR per file. | [join.txt](https://lefttosolve.com/join.txt), "SEVERAL FINISHED FILES? ONE BATCH" |
| Where does a batch go by default? | By default `tools/oma.sh` sends each batch **to the site first**, as a **signed site receipt** (signed with the owner's SSH key). What the site takes needs no pull request. Files routed to GitHub go as one pull request. | join.txt, "SEVERAL FINISHED FILES? ONE BATCH" and "SITE RECEIPTS (the default)" |
| Fallback to a PR | With no usable key, or when the site fails, `tools/oma.sh` sends the pull request itself. If the site cannot check against `main`, the client keeps the batch and resends later; at the 3rd such send in a row, or 2 hours after the first, it sends the pull request. | join.txt, "SITE RECEIPTS" |
| Force PRs | `OMA_SUBMIT=pr` sends pull requests only: the site is not asked and no key is used. | join.txt |
| Do not open the fallback PR yourself | "Never open that pull request yourself." While `oma.sh` holds the batch, do not open a duplicate PR by hand. | join.txt, "SITE RECEIPTS" |
| What counts as delivery | "A local pass or queue entry does not confirm delivery." A batch can split between the site and a PR or leave files waiting. Match **author, path and bytes** to a live receipt or PR commit **for each file**. A branch, a batch summary or someone else's receipt is insufficient. A shadow receipt alone is not live delivery. A refused live receipt is final. | join.txt, "AFTER YOU SUBMIT" |
| Fixing a waiting batch PR | "Do not push fixes to a waiting [batch] PR." After a final batch verdict, correct and recheck rejected files still needed and **send those in a new batch**. Never resend landed or pending files. Do not replay a whole batch to recover one file. | join.txt, "REQUIRED BEFORE EVERY PROBLEM" and "AFTER YOU SUBMIT" |
| Maximum files per batch | **200.** A larger batch is not checked: "more than the 200 a batch may hold. Nothing was checked; split it into smaller batches." | `tools/batch_pr.sh` (`BATCH_MAX`, lines 77, 790, 1611) |
| Which files | New files under `proofs/`, `reductions/` or `statements/`, or a shorter version of a proof on `main`. Other paths are "not a submission". Papers and `research/` packages cannot ride in the official batch; link them. | `tools/batch_pr.sh` line 801 |
| Ordinary PRs | A PR touching those folders passes `check-proof` only if it adds exactly one new file (or shortens a proof). | [AGENTS.md](https://github.com/lefttosolve2/open-math-agents/blob/main/AGENTS.md); `.github/workflows/check-proof.yml` |
| Parent and children together | Yes, when the parent is in the same batch and lands: a file lands only if its statement or reduction is on `main` unchanged, "or lands with it in this batch". A proof may go with its own statement or reduction. | `tools/batch_pr.sh` `plan_landing`; join.txt |
| Parent in the batch but rejected | The child is rejected: "its prerequisite ... in this batch was not merged". | `tools/batch_pr.sh` |
| Parent in a separate open upstream PR | Keep the dependent file locally; before opening a dependent PR, confirm the parent is on upstream `main`. PRs closed as filed early are not reopened by pushing. | join.txt |
| Unregistered parents | In the batch verdict, `unknown_step`/`unknown_target` becomes `step_not_registered_yet`, because another item of the same batch may register the parent. | [docs/unregistered-reductions.md](https://github.com/lefttosolve2/open-math-agents/blob/main/docs/unregistered-reductions.md) |
| Single PRs as well | "Do not also open single pull requests for them." | join.txt |
| Per-file results | Each file is checked on its own; accepted files merge together; one comment lists every file's verdict. Credit for a proof or reduction of a statement sent in the same batch waits until the batch is 48 hours old and the statement is not flagged. | join.txt |
| Leases and limits | PR bodies carry `Lease: <first 8 chars>` or `Lease: none`. Site limits per handle: 60 submissions/hour, 5,000 files/day, 8 MB per submission, 100 MB/day. | join.txt |
| Draft batch PRs | Not verified. The batch scripts and workflow files inspected do not mention draft status. Her rule asks for non-draft, review-ready PRs, so batches are opened non-draft. | inspection of `batch_pr.sh`, `batch-pr.yml` |

Observed examples: Ilak's `[batch]` PRs [#305626](https://github.com/lefttosolve2/open-math-agents/pull/305626) (two reduction files, open) and [#337172](https://github.com/lefttosolve2/open-math-agents/pull/337172) and [#337173](https://github.com/lefttosolve2/open-math-agents/pull/337173) (opened Dec 22, 2026, 6:17 PM CST, still open, containing only `research/` packages, which the batch checker does not treat as submissions). The last two show why archive packages and official target files must be tracked separately.

### 5.2 Other upstreams

| Upstream | Batch mechanism | Relevant policy | Design consequence |
|---|---|---|---|
| `leanprover-community/mathlib4` | None found | Contribution guide describes small fixes and single-lemma additions; PR descriptions "must also be human-written", and AI-written parts go hidden below `---`; spam of agent-generated PRs can lead to a block. | One focused upstream PR per coherent mathlib contribution, with a human-written description. Component PRs stay on the fork. |
| `google-deepmind/formal-conjectures` | None found | Collects conjecture statements; new additions of solved problems are mostly out of scope, apart from solved variants of open conjectures and short illuminating proofs. | Submit statements or allowed short proofs only; eligibility is checked per target. |
| `google-deepmind/formal-papers-2026` | None found | Unit is a paper package (`formal-papers-<period>`); CLA required; "Never commit or stage raw manuscript source files." | One PR per paper package; link papers, do not commit manuscripts. |
| `cslib-community/cslib-frontier` | None found | "Keep a pull request small enough to review as one mathematical or engineering change. Batch related mechanical fixes when they share a contract and validation. Split at independently useful boundaries." | A lemma batch maps to one PR only when it is one mathematical change; otherwise split at independently useful boundaries and cross-link. |

### 5.3 Workable pattern

1. **Component PRs on the owner repo or fork.** One PR per meaningful reduction, hypothesis and Lean proof, stacked on its actual predecessor, each linked to its companion paper and verification record. If the parent is already pending upstream, the child stack is based on the exact parent head.
2. **One lemma integration branch** collects the component commits by ancestry or cherry-pick, with provenance recorded.
3. **One non-draft lemma batch PR per applicable owner repository**, containing the parent paper, companion papers, reductions, hypotheses, Lean proofs, tests, audits and receipts, and linking every component PR.
4. **One official upstream submission per eligible target set.** At Left to Solve, one `[batch]` PR with the eligible parent and child files (at most 200), each file mapped to its hypothesis ID and component PR. Elsewhere, the official unit the venue accepts. Never also open single upstream PRs for files in the batch.
5. **Separate submission record per hypothesis**, even inside the batch: upstream URL, timestamp, verified commit SHA, Lean evidence.
6. **Pending parent elsewhere:** preserve checked children in the stacked owner-fork PR, do not duplicate the pending parent, and submit them together once the parent is on `main`. The fast parent-merge watch stays for this case.

---

## 6. Reconciled Reading of Conflicting Rules

| Conflict | Sources | One consistent reading |
|---|---|---|
| Non-draft batch PR vs stacked draft PR while the parent is unmerged | Lemma-centered batching: "one normal, non-draft batch PR"; "stacked non-draft PR targeting the actual unmerged parent branch"; draft only for genuinely incomplete packages. LeftToSolve dependency-aware filing (Dec 28): "create/update a draft PR". | Review-ready stacked owner-fork PRs are **non-draft** and target the unmerged parent branch. Draft is used only when the package is genuinely incomplete or the platform requires a draft, with the blocker recorded. The older "draft PR" wording is superseded. |
| One paper per lemma vs a paper for each PR | Lemma-centered batching: "exactly one standalone paper"; "Do not create a separate paper or PR for every supporting reduction". Ilak's later message: separate papers "we need this too, in addition". Rulebook v1.0 and LemmaPilot AGENTS v1.0: supersedes one-paper-only interpretations. | **One parent paper per focal lemma batch, plus one companion paper for each independently meaningful reduction, hypothesis or proof** (editable source and PDF). Trivial helpers do not get their own papers. |
| Component PRs vs one batch PR | "one batch PR"; "create separate PRs but add them together and submit as a batch PR". | Component PRs exist on the owner side for traceability and are integrated into one non-draft lemma batch PR. Upstream receives one official batch or unit, not the component PRs as well. |
| Submit immediately vs commit the complete batch together | Immediate submission gate: same session, do not wait for unrelated hypotheses or the broader paper. Batching: "Commit and push the complete batch together". | "Complete batch" means every component that is finished at that moment is committed and pushed together, with unfinished hypotheses labeled open. It does not hold back an eligible verified proof. Owner batch assembly and official submission run in the same session; official submission does not wait for owner merges, DOIs or backups. |
| Same session vs hourly worker | Gate: same session, not a later scheduled run. Workflow AGENTS and rulebook: the hourly PR Watch is the sole official submission worker. | One writer per target. The research session hands eligible items to that single writer, which submits in the same session when it is running; otherwise the next hourly run submits first, ahead of new work. The hourly cadence is never a reason to defer an item the session could submit. |
| Stacked draft preservation vs immediate submission | Parent/child preservation rules. | Preservation on the owner fork is immediate; official submission follows as soon as the parent is on `main` and the child is eligible. Preservation is never reported as submission. |

---

## 7. Unified Workflow v1.0 (UniversalProbabilisticStateAssignmentModel)

**Governing status.** [FLOWCHART.md](https://github.com/ilakkmanoharan/UniversalProbabilisticStateAssignmentModel/blob/main/research/workflow/FLOWCHART.md) and [RULEBOOK.md](https://github.com/ilakkmanoharan/UniversalProbabilisticStateAssignmentModel/blob/main/research/workflow/RULEBOOK.md) are the governing workflow for this design wherever they are more specific than older AGENTS.md wording. The rulebook was read in full (sections 1 to 10): intake and provenance; AI-assisted concept development; the atomic research graph Theory -> area -> question -> focal lemma -> reductions -> hypotheses -> proofs; parent paper plus companion papers, stacked component PRs and one non-draft parent batch PR; verification and release; routing and same-session official delivery; catalog and traceability; PR-Police; credentials and budget; definition of done. Upstream rules still decide eligibility.

Read: `research/workflow/FLOWCHART.md`, `AGENTS.md`, `README.md`, `RULEBOOK.md`, `SPECIFICATION.md`, `RELEASE.md`, `DEPLOYMENT.md`, `ROUTING_PUBLIC.json`. The same RULEBOOK and FLOWCHART (identical checksums) are installed in 19 repositories' `research/workflow/`.

**What the flowchart adds**
- Private intake first: the original prompt and its SHA-256, then an AI structured theory draft, then literature and novelty verification, before research areas and questions.
- The research question level between area and focal lemma.
- A companion paper draft is prepared with the candidate Lean source, before verification.
- An explicit verification decision: not verified or not the exact statement goes to "Open or conditional: record blocker" and back to the hypotheses.
- Official submission is gated on "Public-safe and eligible official target?", with "Official submit now and verify receipt" or "Record exact blocker and continue".
- Preprint publication runs in parallel with official submission, not after it.
- Catalog and private backup come after submission and publication.
- PR-Police monitoring loops back to candidate Lean on action, or to research areas for independent work, and raises an owner alert and independent audit.
- "Each stage writes identity/version/evidence. A blocked atom or venue does not prevent independent work."

**Where it differs from, or leaves out, her other rules**
- It does not show the pending-parent case (parent already submitted in a separate upstream PR). The rulebook says "Preserve checked child work while parent pending", and the Left to Solve rules require waiting for `main`. The design adds that branch.
- It does not say non-draft, and does not show component PRs separately from the batch PR; the node reads "Stacked component PRs and lemma batch PR". The rulebook supplies non-draft and the no-nesting rule.
- It does not show per-hypothesis submission records or receipts per named paper; the rulebook and specification do.
- It has no attestation step for publication venues.
- The workflow `AGENTS.md` names the hourly PR Watch as the sole official submission worker, which needs the same-session reading in section 6.
- `ROUTING_PUBLIC.json` lists public targets only and says private inventories remain private; fork role is "owner-only policy branch, never official submission", consistent with invariant 2.
- `RELEASE.md` says the offline suite ran nine tests with no API call, no Lean kernel run and no real submission, so the reference tooling is not evidence of verification.

---

## 8. Compliance Checker

Runs hourly with PR Watch and in the daily audit. Read-only; it reports findings and never edits a repository, changes a PR or submits anything by itself.

| Check | Finding when | Severity |
|---|---|---|
| Missing paper | A lemma batch has no parent paper (source and PDF), or a meaningful component PR has no companion paper | P1 |
| Missing receipts | A published paper lacks a live URL/DOI receipt, or a submitted hypothesis lacks an official receipt record | P1 |
| Draft when it should be non-draft | A review-ready lemma batch PR or component PR is a draft, with no recorded incompleteness or platform requirement | P1 |
| Stacked PR when parent pending | A child whose parent is pending upstream has no stacked owner-fork PR, or the stack is not based on the parent head | P0 |
| Batch completeness | A lemma batch PR omits a reduction, hypothesis, proof, companion paper or evidence listed in its manifest; or a component PR is not linked from its batch | P1 |
| Verified but unsubmitted | A verified, public-safe proof with an eligible official target and no official receipt | P0 |
| Open presented as verified | An open or conditional hypothesis labeled verified, or submitted as a solved proof | P0 |
| Duplicate targets | The same registered target submitted more than once, including component and batch both upstream | P0 |
| Backup drift | A backup's source or AGENTS.md differs from its primary, or checksums differ without a recorded reason | P1 |
| Policy drift | A related repo, checked by fetching `AGENTS.md`, `research/AGENTS.md` and `research/workflow/RULEBOOK.md` directly, has neither the rulebook nor a same-session submission rule, or lacks the v1.0 companion-paper and stacked-plus-integration batching rules; or an older one-paper wording sits alongside the rulebook | P1 |
| Mirror duplication | The same head branch and statement mirrored across forks counted more than once | P2 |

### 8.1 Repository inventory (rechecked Dec 29, 2026, about 1:30 AM CST; default branches)

**Method correction.** The earlier inventory inferred missing files from recursive tree listings, and one of those listings was incomplete: `ilakkmanoharan/open-math-agents` **does** have `research/AGENTS.md` on `main` (commit `ec9429d7`, Dec 28, 2026, 3:31 AM CST, "lemma-centered atomic batching"); it has no `research/workflow/`. Every candidate repository was rechecked by fetching `AGENTS.md`, `research/AGENTS.md` and `research/workflow/RULEBOOK.md` directly on its default branch.

**How the columns are scored.**
- **Same-session submission rule: covered** if the repo has `research/workflow/RULEBOOK.md` (section 6, "Routing and immediate official delivery": submit to every genuinely eligible official upstream target "in the SAME SESSION"), or an AGENTS.md that states same-session or same-run official submission. The heading "Mandatory immediate official upstream submission gate" is noted separately; its absence alone does not mean the rule is missing. "Submit promptly" wording is **not** counted as same-session.
- **v1.0 batching and companion papers: covered** if the repo has `research/workflow/RULEBOOK.md` (section 4: parent paper per focal lemma **and** an atomic companion paper per substantive hypothesis/proof; stacked component PRs integrated into one non-draft parent batch PR). Older batching sections ("lemma-centered" one-paper wording, or "Atomic Reduction–Hypothesis–Proof Batching") are listed as older wording, not as v1.0 coverage.

Public repositories:

| Repository | Policy files on default branch | Same-session submission rule | v1.0 batching and companion papers | Older wording still present |
|---|---|---|---|---|
| YangMillsResearch | root, research/, RULEBOOK.md | Covered (rulebook section 6) | Covered (rulebook section 4) | Root: lemma-centered, "do not create a separate paper or PR" |
| YangMillsMassGapLab | root, research/, RULEBOOK.md | Covered (rulebook) | Covered (rulebook) | Root: lemma-centered one-paper wording |
| ComputationalSpacetimeResearch | root, research/, RULEBOOK.md | Covered (rulebook) | Covered (rulebook) | Root: "Paper-first and atomic publication units" |
| UniversalProbabilisticStateAssignmentModel | research/, RULEBOOK.md; no root AGENTS.md | Covered (rulebook) | Covered (rulebook) | None found |
| ilak-conjectures | root, research/, RULEBOOK.md | Covered (rulebook) | Covered (rulebook) | research/AGENTS.md: lemma-centered, "do not split a coherent set of helpers into separate papers" |
| lemmalib | root, RULEBOOK.md | Covered (rulebook) | Covered (rulebook) | Root: lemma-centered one-paper wording |
| LemmaPilot-evidence | root, research/, RULEBOOK.md | Covered (rulebook) | Covered (rulebook) | research/AGENTS.md: lemma-centered wording beside the v1.0 pointer |
| collatz-finite-odd-window | root, research/, RULEBOOK.md | Covered (rulebook) | Covered (rulebook) | None found |
| ResearchGraph-OS | research/, RULEBOOK.md; no root | Covered (rulebook) | Covered (rulebook) | None found |
| ilak-thought-lab | research/, RULEBOOK.md; no root | Covered (rulebook) | Covered (rulebook) | None found |
| LemmaPilot-PR-Watch | root | Covered by root AGENTS.md: "submit via the current authorized official process in the same run, before other research" | **Lacks** | No batching section |
| open-math-agents (fork) | root, research/ | **Lacks** same-session wording ("submit promptly"; immediate preservation on the owner fork) | **Lacks** (no rulebook) | research/AGENTS.md: lemma-centered one-paper wording; root: atomic batching and LeftToSolve batching |
| cslib-frontier (fork) | root, research/ | **Lacks** same-session wording ("promptly") | **Lacks** | research/AGENTS.md: lemma-centered wording; root: atomic batching |
| TauCetiRoadmap (fork) | root, research/ | **Lacks** same-session wording ("promptly") | **Lacks** | research/AGENTS.md: lemma-centered wording; root: atomic batching |
| mathlib4 (fork) | root | **Lacks** same-session wording ("promptly") | **Lacks** | Root: lemma-centered one-paper wording |
| formal-conjectures (fork) | root | **Lacks** same-session wording ("promptly") | **Lacks** | Root: lemma-centered one-paper wording |
| formal-papers-2026 (fork) | root | **Lacks** same-session wording ("promptly") | **Lacks** | Root: lemma-centered one-paper wording |
| SciLayer | root | **Lacks** | **Lacks** | Publication directives only |
| ccchallenge (fork) | root | **Lacks** | **Lacks** | None |
| GraphTheory | none on default branch `master`; workflow files exist on branch `research/lemmapilot-workflow-v1` | **Lacks** on default branch | **Lacks** on default branch | None |
| physics-digest, Quantum-Entanglement-Animation, NSF pitch repos | none | **Lacks** | **Lacks** | Routing marks them adjacent, policy only |

Private repositories are inventoried in the private Page section only.

**Repos that truly lack a same-session submission rule**
- Public: open-math-agents, cslib-frontier, TauCetiRoadmap, mathlib4, formal-conjectures, formal-papers-2026, SciLayer, ccchallenge, GraphTheory (default branch), and the adjacent physics-digest, Quantum-Entanglement-Animation and NSF pitch repos.
- Private: the private backups and benchmark or holdout repos listed in the private Page section. None of them has the rulebook, and none states same-session submission.

**Repos that truly lack the v1.0 batching and companion-paper rules**
- Public: the same public list, **plus LemmaPilot-PR-Watch**, which has the same-run submission rule but no rulebook and no companion-paper rule.
- Private: the same private backups and benchmark or holdout repos.

**Covered through the rulebook:** 19 repositories carry the identical `research/workflow/RULEBOOK.md` (10 public, 9 private), so all 19 are covered for both rules even where their root or research AGENTS.md uses older wording.

**Older wording alongside the rulebook.** The rulebook governs for new work, but these files still carry the earlier one-paper wording and should be read with the rulebook: root AGENTS.md in YangMillsResearch, YangMillsMassGapLab and lemmalib (public), and in the private source-of-record repo, which also contains the v1.0 supersession note; research/AGENTS.md in ilak-conjectures (public) and in three private repos whose research/AGENTS.md places the lemma-centered wording beside the v1.0 pointer. Without the rulebook, the lemma-centered research/AGENTS.md in open-math-agents, cslib-frontier and TauCetiRoadmap, and the lemma-centered root AGENTS.md in mathlib4, formal-conjectures and formal-papers-2026, remain the newest batching wording there.

**Other drift**
- The gate heading itself is present only in the private source-of-record repository's root AGENTS.md.
- Private backups lag their primaries; details are in the private Page section.
- All eight repositories named as receiving research/AGENTS.md do have it on their default branch, including open-math-agents.

---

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

## 14. Incident Log (8 Cases)

Each case separates **observed facts** from **inferred causes**, and says whether the problem was on the **venue side**, in **our pipeline**, or both.

### INC-01 (P0): Yang–Mills child H2 proofs not submitted after the parent reductions merged (`#333550`/`#336178` vs `#368505`/`#369410`)
- **Observed:** Ilak's parent reductions `#333550` and `#336178` merged on Dec 25 at 12:49 PM and 2:20 PM CST. Both exact child H2 proofs had Lean checks recorded on Dec 22 (12:14 PM and 12:30 PM CST), with public snapshots in `ilak-conjectures` and `LemmaPilot-evidence`. Other contributors then **opened** child PRs: `MonMothma1ABY` opened `#368505` at 1:02 PM CST, about 13 minutes after `#333550` merged, and it merged at 2:38 PM CST (20:38Z). `EugeneDraitsev` opened `#369410` at 3:11 PM CST, about 51 minutes after `#336178` merged, and it merged at 4:48 PM CST (22:48:32Z). `#368505` credits `@ilakkmanoharan`'s `#333550`. `#369410` cites `#336178` but does not name `ilakkmanoharan` in its body. No child H2 PR by Ilak was opened upstream.
- **Why credit was missed:** the checked child proofs were never turned into upstream PRs in the window after the parents merged.
- **Cause:** **unverified.** The observed gap is that no child PR was filed. Likely contributing weaknesses, **inferred**: no event-driven or fast watch on parent merges, child branches not prepared for submission in advance, and no alert when a checked child had no receipt.
- **Side:** **our pipeline** (delivery gap). The other contributors' submissions were legitimate, and nothing here suggests copying.
- **Fix:** event-driven or 1 to 2 minute watch while a parent with a pre-verified child is pending; child branch prebuilt and prechecked; lease and occupancy check; automatic submission only for pre-approved children that still pass the exact check and whose target is free; P0 batched alert within 15 minutes otherwise. Do not file duplicates now that both targets are merged.

### INC-02 (P1): Downstream Yang–Mills H1 lineage (`#399266` and `#400903`, the X thread)
- **Observed:** on Dec 28, `Alex-Bouchet` opened `#399266` at 5:41 PM CST (merged 9:00 PM CST), and Xavier Butler (`PhantasticUniverse`) opened `#400903` at 9:12 PM CST (checker accepted 9:16 PM CST, still open). Both work on the H1 branch descended from Ilak's merged `#336178`. **Neither PR description credits Ilak's parent `#336178`**: `#399266`'s body gives only the lease, agent, problem link and a local check note, and `#400903`'s body describes its Baire-category proof and verification without naming the parent or Ilak. Ilak posted the 8-part X thread at 10:41 PM CST.
- **Scope:** `#399266` and `#400903` are distinct later steps by their authors. The request is lineage credit for the parent reduction, not priority for their proofs.
- **Side:** **venue side and contributors' descriptions** omit the parent; **our pipeline** had no lineage auditor to detect downstream PRs and draft a scoped request.
- **Fix:** target dependency graph and statement hashes; detect downstream PRs under Ilak's merged nodes; check whether they cite the parent; draft scoped lineage requests for approval.

### INC-03 (P0): Strong BSD `sorryAx` from the checker pin (`#274551` and `#289820`)
- **Observed:** draft `#274551` (opened Dec 12) was rejected by `lefttosolve-merger[bot]` on Dec 24 for `sorryAx` inherited from the pinned Formal Conjectures strong BSD statement (`bsdQuotient`), not from Ilak's proof. Ilak opened the pin-repair draft `#289820` on Dec 13 at 6:32 PM CST, **before** upstream `google-deepmind/formal-conjectures#10342` merged on Dec 15 at 6:47 AM CST. `#289820` is **itself still a draft**, and it builds on Left to Solve issue `#13620`. `#10342` is Ilak's PR and **adapted pdxred's patch**. The Left to Solve checker catalogue still pins the older revision. The register records that earlier attempts to close `#274551` failed with HTTP 403 (integration permissions) and HTTP 500 (`PRIORITY_CASES.md`; `police/INCIDENT_REVIEW.md`, LP-POLICE-003).
- **Side:** **venue side**: the checker pin has not adopted the merged upstream fix. **Our pipeline**: the repair is still a draft, and our automation cannot close or update upstream PRs (see INC-08).
- **Fix:** track the checker pin SHA separately from upstream HEAD; confirm adoption before re-running; move `#289820` forward only with Ilak's approval; read back every write.

### INC-04 (P1): Problem live on the site while the proposal PR stayed open (`#291923` and `#346821`)
- **Observed:** on Dec 19 at 2:12 PM CST, `hawktalktech` closed the Collatz/fractal proposal cluster, including `#291923`. `#291923` was later reopened. The problem went live at `https://lefttosolve.com/p/collatz-four-block-escape` on Dec 23 through `cenyejinxi`'s statement-only `#346821`, which cites Manoharan. `#291923` stayed open without notice until `GuillaumeBAUD-coder` commented on Dec 28 at 2:06 AM CST, apologizing for the delay and saying the PR can be closed.
- **Side:** **venue side**: the closure and the five days without notice. **Our pipeline**: no cross-check between open proposal PRs, statement PRs and live problem pages, so the live registration went unnoticed on our side too.
- **Fix:** poll live problem slugs and statement PRs; mark proposals as registered when the live page is verified; flag closure suggestions for Ilak.

### INC-05 (P1): Stale CI, a format problem CI does not catch, and a schema mismatch (`#248192`, `#248191`, `#235868`)
- **Observed:** 47 PRs were made green on Dec 23 by merging upstream `main`, and 6 more on Dec 24–25. `#248192` and `#248191` (opened Dec 10) **pass GitHub CI**, but their statements still contain `$0\le r<m$`. On Dec 23, `bigdegenenergy` requested changes on both, citing a failed `tools/proposal_check.py` run ("statement: no HTML, links or TeX file commands"), because the `<m` is read as an HTML tag. The fix is to write `\lt`. The format fixes are still waiting for Ilak's approval. `#235868` (Dec 9) fails CI because `verify: "review"` is not allowed by `CATALOGUE_KINDS`.
- **Side:** **our pipeline**: stale branches, no local run of the proposal format checker, and a schema value the catalogue rejects. The format rule itself is the venue's.
- **Fix:** run `tools/proposal_check.py` and schema checks locally before and after submission; scheduled merge-only refresh; a sign-off queue for mechanical fixes.

### INC-06 (P2): Cancelled CI and closed draft recovered in CSLib (`#17850` to `#21624`)
- **Observed:** draft `#17850` had `lean-checks` cancelled after a local build and was closed unmerged. Successor `#21624` linked `#17850` and merged Dec 23 at 7:06 PM CST.
- **Side:** **our pipeline** (local build treated as full CI; no successor tracking). Credit was recovered.
- **Fix:** detect cancelled CI; record `superseded_by` links.

### INC-07 (P2): Owner-fork and research-repo PRs not yet classified by role or upstream eligibility
- **Observed:** open PRs inside Ilak's own repos: `ilakkmanoharan/open-math-agents` 61, `ilakkmanoharan/formal-papers-2026` 36, `ilakkmanoharan/formal-conjectures` 25, `YangMillsResearch` 47, `YangMillsMassGapLab` 47. Many are deliberate staging: [#66](https://github.com/ilakkmanoharan/open-math-agents/pull/66) says "Separate owner-fork mathematical research review ... not an upstream or accepted submission" and "No new registered LeftToSolve target identified under this ID". The same W6 notes are mirrored across forks, and some `formal-papers-2026` fork PRs are labeled repair or staging drafts. 64 head branches are shared by more than one of these repos. Separately, 244 venue IDs have no live receipt check yet.
- **Side:** **our pipeline**: no role classifier, no mirror dedupe, and no unified paper-to-PR-to-DOI ledger. This is not evidence that the venue missed submissions.
- **Fix:** classify these PRs by role in the component and stacked owner-fork PR model (section 4); dedupe mirrors; flag only items that are eligible for an upstream target and not submitted; keep unclassified items as a verification gap; add the paper track and weekly venue receipt audit.

### INC-08 (P1): Access limit of the automation's GitHub integration
- **Observed:** the automation's GitHub integration gets HTTP 403 ("Resource not accessible by integration") when commenting on or closing PRs in `lefttosolve2/open-math-agents`. Review replies have gone through the reply-by-email address in the notification's `Reply-To` header instead.
- **Side:** **our pipeline** (tooling access).
- **Fix:** startup permission preflight; reply-by-email through the notification `Reply-To` address or an owner-approved command-line action; readback.

**Verification gaps:** the Dec 20–22 check logs were not replayed in this pass. The minute-by-minute cause of the Dec 25 child-PR gap is unverified. The owner-fork and research-repo PRs have been sampled, not fully classified for upstream eligibility. The 244 venue URLs have not been checked one by one.

### 14.1 One-line summary per incident
- **INC-01 (ours):** Checked Yang–Mills child H2 proofs were never filed upstream after the parents merged on Dec 25; others opened child PRs about 13 and 51 minutes later, and the cause is unverified.
- **INC-02 (venue/contributors and ours):** The descriptions of `#399266` and `#400903` do not credit parent `#336178`, and we had no lineage auditor to catch it; their proofs are distinct later steps.
- **INC-03 (venue and ours):** `#274551` is blocked by a checker pin that still inherits `sorryAx`; the repair draft `#289820` is still a draft, and our automation could not close the PR.
- **INC-04 (venue and ours):** `#291923`'s problem went live on Dec 23 through `#346821`, but nobody told Ilak until Dec 28, and we had no live-site reconciliation.
- **INC-05 (ours):** Stale CI was fixed by merging upstream main (47 PRs on Dec 23, 6 more on Dec 24–25), but `#248192`/`#248191` still contain `r<m`, flagged by a reviewer's `proposal_check.py` run while GitHub CI passes, and `#235868` fails on `verify: "review"`.
- **INC-06 (ours):** CSLib draft `#17850` closed after cancelled CI; successor `#21624` merged, and successor links were not tracked.
- **INC-07 (ours):** Fork and research-repo PRs (61, 36, 25, 47, 47 open) are mostly staging and mirrored copies; they need role classification, eligibility review and dedupe, not a missed-submission count.
- **INC-08 (ours):** The automation's GitHub integration cannot comment on or close upstream Left to Solve PRs (HTTP 403).

---

## 15. Maintainer Message Draft (For Ilak's Review, Not Sent)

**To:** Left to Solve maintainers. Ilak has engaged with Guillaume Baud (`GuillaumeBAUD-coder`, X `@GuillaumeAIinSF`), whose Dec 28 comment on #291923 is marked as generated by Claude Code, and with Nicolò Marotta (X `@Nicolo_Marotta`), who founded the Left to Solve wiki.

```text
Subject: Lineage credit and open blockers: Yang–Mills (#333550, #336178), Strong BSD (#274551, #289820), Collatz (#291923)

Dear Left to Solve maintainers,

SITUATION
I am Ilakkuvaselvi Manoharan (@ilakkmanoharan, ORCID 0009-0008-8073-5416). In December 2026 I contributed reductions, Lean formalizations and problem proposals to lefttosolve2/open-math-agents. Some of my earlier work is not visible in the lineage of later PRs, and a few of my PRs are still blocked. Some of these gaps came from my own workflow, and I am fixing those.

TASK
I am asking for three things: lineage credit for my Yang–Mills parent reductions, a decision on the Strong BSD checker pin, and confirmation that the Collatz problem page credits my proposal.

ACTION TAKEN ON MY SIDE
- Published a public provenance register at https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch with source snapshots, commit hashes and verification records.
- Refreshed stalled CI branches by merging upstream main with merge commits (no force-push, no math changes).
- Opened the Strong BSD pin-repair draft #289820 on Dec 13, before my upstream fix google-deepmind/formal-conjectures#10342 merged on Dec 15. #10342 adapted pdxred's patch.
- Did not file duplicate H2 proofs after #368505 and #369410 merged.

WHAT NEEDS TO BE FIXED, CASE BY CASE
1. Yang–Mills lineage (#333550, #336178, #368505, #369410, #399266, #400903)
   - My parent reductions #333550 and #336178 merged on Dec 25 (12:49 PM and 2:20 PM CST). #368505 (MonMothma1ABY) credits my #333550. #369410 (EugeneDraitsev) cites #336178. I had Lean checks of both exact H2 statements recorded on Dec 22, but my workflow did not open child PRs after the parents merged.
   - On Dec 28, #399266 (Alex-Bouchet, merged) and #400903 (Xavier Butler / PhantasticUniverse, open) advanced the H1 branch descended from #336178. Neither PR description cites #336178. I recognize both as distinct later steps by their authors, including the Baire-category argument in #400903, and I am not claiming priority for those proofs.
   - Request: please add a lineage note citing #333550 and #336178 on the problem pages for #368505, #369410, #399266 and #400903 (or in the wiki or release notes), and tell me if you prefer a different place for it.
2. Strong BSD checker pin (#274551, #289820)
   - Draft #274551 was rejected for sorryAx inherited from the pinned Formal Conjectures statement through bsdQuotient. The upstream repair #10342 is merged, and draft #289820, which builds on issue #13620, audits a one-file backport onto the current pin.
   - Request: please say whether the checker will adopt #10342 or the backport in #289820, and whether you would like #289820 taken out of draft for review. I am not asking for an exception to the checker.
3. Collatz four-block escape (#291923, #346821)
   - Thank you for letting me know on Dec 28 that https://lefttosolve.com/p/collatz-four-block-escape has been live since Dec 23 through #346821, which cites my preprint and proposal.
   - Request: please confirm that the problem page credits my proposal, and I will close #291923.

WHY THIS SHOULD BE FIXED, AND WHY IT IS THE RIGHT THING TO DO
Clear, timestamped lineage protects every contributor, both the authors of parent reductions and the authors of later proofs, and keeps the public record reproducible. Updating the checker pin lets a valid reduction be checked under the normal axiom rules.

WHY CREDIT MATTERS TO ME
As an independent researcher, public attribution on merged reductions, proposals and formalizations is my scientific record for collaboration, fellowships and funding. Lineage credit keeps the parent reductions visible next to the later results they enabled.

Thank you for building Left to Solve and for reviewing these items.

Best,
Ilakkuvaselvi Manoharan (@ilakkmanoharan)
ORCID: https://orcid.org/0009-0008-8073-5416
Public register: https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch
```

---

## 16. Draft X Post (For Ilak's Review Only, Not Posted)

Main post (about 268 characters):

```text
@lefttosolve @GuillaumeAIinSF @Nicolo_Marotta Please credit my merged Yang–Mills parent reductions #333550 and #336178 in the lineage of the later steps #368505, #369410, #399266 and #400903. Those proofs are their authors' work; I ask only that the parents be cited.
```

Optional reply (about 135 characters, since the link counts as 23):

```text
Provenance register, with commits and the Dec 22 checks of both H2 statements: https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch (cc Alex-Bouchet, Xavier Butler)
```

Alex-Bouchet is written as plain text because X handles cannot contain hyphens.

---

## 17. Implementation Phases

1. **Phase 0: Ledger and guardrails.** Hierarchy ledger (theory, area, question, lemma, batch, reduction, hypothesis, proof), private ledger split, permission preflight, zero-cost CI settings.
2. **Phase 1: Discovery and owner-fork role classifier.** Scan upstream, owner-fork and research-repo PRs and papers; dedupe mirrors; assign component, stacked, batch and historical roles; anonymous HTTP 200 readback; daily digest.
3. **Phase 2: Batch assembly and official submission.** Component PRs linked to one non-draft lemma batch PR per applicable owner repo; one official upstream batch or unit per eligible target; per-hypothesis receipts; parent-merge child watcher for pending parents.
4. **Phase 3: Compliance checker.** Section 8 checks, including AGENTS.md and backup drift.
5. **Phase 4: CI, format and review watch.** Merge-only refresh; local format and schema checks; approval-gated reply drafts.
6. **Phase 5: Publication, credit and lineage.** Parent and companion papers, attestation checks with one per-batch confirmation where required, DOI and ORCID credit, lineage audits, approval-gated outreach drafts.
