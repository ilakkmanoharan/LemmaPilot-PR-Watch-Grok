# Incident Log

> Split from the full design in [`DESIGN.md`](../DESIGN.md). Content is equivalent; prefer the root file when you need the complete document.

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
