# Compliance Checker

> Split from the full design in [`DESIGN.md`](../DESIGN.md). Content is equivalent; prefer the root file when you need the complete document.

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
