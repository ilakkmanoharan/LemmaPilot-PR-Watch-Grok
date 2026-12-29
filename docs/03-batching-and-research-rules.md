# Batching and Research Rules

> Split from the full design in [`DESIGN.md`](../DESIGN.md). Content is equivalent; prefer the root file when you need the complete document.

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
