# HarmoniFL review status · 21 December 2026

This draft brings together 32 issue-specific changes on top of [Salman's networked federation branch](https://github.com/salmanbashashaik/HarmoniFL/pull/35) at `be59360`. The [original course snapshot](https://github.com/KrishPatel13/HarmoniFL/tree/bc00a1a6793637027d8662e125e49ad395770e6a) remains available for comparison.

## Review order

1. Review upstream [#33](https://github.com/salmanbashashaik/HarmoniFL/pull/33), [#34](https://github.com/salmanbashashaik/HarmoniFL/pull/34) and [#35](https://github.com/salmanbashashaik/HarmoniFL/pull/35) in dependency order. Their histories overlap. Check the base before merging or retargeting.
2. Use the small drafts below for issue-by-issue review. The combined branch also contains these changes, the course experiments, policy integration, tests, report and presentation.
3. Choose one merge path. If merging individual PRs, first refresh the combined diff against the updated base and keep only the remaining integration changes. If merging the combined branch, reconcile the individual drafts afterwards. Review evidence separately before closing each issue.

All 32 issues were open at the review snapshot. Drafts document proposed work. A manual check or approval is still outstanding wherever indicated.

## Evidence

- Local CPU verification with Python 3.12, Flower 1.19.0 and OpenDP 0.17.0 passed all 108 tests with 34 warnings. This result covers the combined checkout. It does not report GitHub Actions outcomes for each separate PR.

- [Technical report](report.md) and [reproduction guide](runbook.md) cover the held-out study, controlled quality faults and local worker trial. [Presentation PDF](HarmoniFL.pdf) and [offline slide source](demo.html) use [reproduced aggregates](results.js).
- The CPU rerun produced 450 held-out fits, 20 paired-study arm runs and three worker comparisons. The regenerated presentation data matched byte for byte. All four experiment ledgers, including the new three-arm benchmark, verified locally.
- [Proposal](proposal.md), [verification worksheet](proposal-review.md), [owner decisions](team-plan.md), [instructor draft](instructor-review.md), [individual review worksheet](review-worksheet.md), [rehearsal plan](rehearsal.md) and [defence preparation](defence-practice.md) are review materials. No instructor message was sent.
- The team must verify references, approve roles, perform course assessments, and obtain any required institutional decisions. See the [contribution rules](../../CONTRIBUTING.md) before considering real data.

## Issue index

| Issue | Draft | Review base | Contribution and remaining evidence |
|---|---|---|---|
| [#1](https://github.com/salmanbashashaik/HarmoniFL/issues/1) | [#38](https://github.com/salmanbashashaik/HarmoniFL/pull/38) | `fix/known-gaps` | Reject an undersized quality reference group. Review with the regional sum in #33. |
| [#2](https://github.com/salmanbashashaik/HarmoniFL/issues/2) | [#39](https://github.com/salmanbashashaik/HarmoniFL/pull/39) | `fix/known-gaps` | Test public and local count handling for both sensitive checks from 0 to 11. |
| [#3](https://github.com/salmanbashashaik/HarmoniFL/issues/3) | [#40](https://github.com/salmanbashashaik/HarmoniFL/pull/40) | `fix/known-gaps` | Use replay time and match patient and encounter before showing a score. |
| [#4](https://github.com/salmanbashashaik/HarmoniFL/issues/4) | [#41](https://github.com/salmanbashashaik/HarmoniFL/pull/41) | `fix/known-gaps` | Test fixed-slope calibration at extreme probabilities. Multi-seed E8 comes from #33. |
| [#5](https://github.com/salmanbashashaik/HarmoniFL/issues/5) | [#42](https://github.com/salmanbashashaik/HarmoniFL/pull/42) | `feat/networked-federation` | Check ledger readiness and require the right hospital policy. |
| [#6](https://github.com/salmanbashashaik/HarmoniFL/issues/6) | [#43](https://github.com/salmanbashashaik/HarmoniFL/pull/43) | `feat/networked-federation` | Measure HTTP payloads by round. Transport overhead is separate. |
| [#7](https://github.com/salmanbashashaik/HarmoniFL/issues/7) | [#44](https://github.com/salmanbashashaik/HarmoniFL/pull/44) | `feat/networked-federation` | Check flat training parity with reversed client order alongside hierarchical tests. |
| [#8](https://github.com/salmanbashashaik/HarmoniFL/issues/8) | [#46](https://github.com/salmanbashashaik/HarmoniFL/pull/46) | `feat/networked-federation` | Check the four-site Compose layout. Actual container startup remains untested. |
| [#9](https://github.com/salmanbashashaik/HarmoniFL/issues/9) | [#45](https://github.com/salmanbashashaik/HarmoniFL/pull/45) | `feat/networked-federation` | Require credentials on external binds. Plain HTTP lacks transport protection. |
| [#10](https://github.com/salmanbashashaik/HarmoniFL/issues/10) | [#52](https://github.com/salmanbashashaik/HarmoniFL/pull/52) | `main` | Configure Flower SecAgg+ with redundancy. A live dropout trial remains open. |
| [#11](https://github.com/salmanbashashaik/HarmoniFL/issues/11) | [#57](https://github.com/salmanbashashaik/HarmoniFL/pull/57) | `feat/policy` | Review and record decisions. Integration adds a loopback-only approval gate. |
| [#12](https://github.com/salmanbashashaik/HarmoniFL/issues/12) | [#47](https://github.com/salmanbashashaik/HarmoniFL/pull/47) | `feat/policy` | Reject invalid policy types, thresholds and nonfinite budgets. |
| [#13](https://github.com/salmanbashashaik/HarmoniFL/issues/13) | [#48](https://github.com/salmanbashashaik/HarmoniFL/pull/48) | `feat/policy` | Associate ledger history and refusals with policy revisions. |
| [#14](https://github.com/salmanbashashaik/HarmoniFL/issues/14) | [#49](https://github.com/salmanbashashaik/HarmoniFL/pull/49) | `feat/policy` | Validate dimensions and detail levels. Only grouped counts are supported. |
| [#15](https://github.com/salmanbashashaik/HarmoniFL/issues/15) | [#50](https://github.com/salmanbashashaik/HarmoniFL/pull/50) | `feat/policy` | Preview a restricted English count question. Researcher validation remains open. |
| [#16](https://github.com/salmanbashashaik/HarmoniFL/issues/16) | [#51](https://github.com/salmanbashashaik/HarmoniFL/pull/51) | `feat/policy` | Check consent and predicate preservation over a finite supplied domain. |
| [#17](https://github.com/salmanbashashaik/HarmoniFL/issues/17) | [#37](https://github.com/salmanbashashaik/HarmoniFL/pull/37) | `main` | Read local Athena ancestors. Only synthetic vocabulary fixtures were tested. |
| [#18](https://github.com/salmanbashashaik/HarmoniFL/issues/18) | [#61](https://github.com/salmanbashashaik/HarmoniFL/pull/61) | `main` | Compare OpenDP fixed-tree releases. Adaptive MST or AIM is outstanding. |
| [#19](https://github.com/salmanbashashaik/HarmoniFL/issues/19) | [#62](https://github.com/salmanbashashaik/HarmoniFL/pull/62) | `main` | Report scope, costs and missing measurements. Full end-to-end metering remains open. |
| [#20](https://github.com/salmanbashashaik/HarmoniFL/issues/20) | [#58](https://github.com/salmanbashashaik/HarmoniFL/pull/58) | `main` | Build a 12-hour mortality proxy with early-discharge censoring. Requires reliable timestamps. |
| [#21](https://github.com/salmanbashashaik/HarmoniFL/issues/21) | [#53](https://github.com/salmanbashashaik/HarmoniFL/pull/53) | `main` | Compare two simulated flat rounds with Flower. No distributed deployment tested. |
| [#22](https://github.com/salmanbashashaik/HarmoniFL/issues/22) | [#54](https://github.com/salmanbashashaik/HarmoniFL/pull/54) | `main` | Handle unmapped labs and check the input layout. Open demo run pending. |
| [#23](https://github.com/salmanbashashaik/HarmoniFL/issues/23) | [#55](https://github.com/salmanbashashaik/HarmoniFL/pull/55) | `main` | Add a one-seed mode with private output guards. Credentialed dry run pending. |
| [#24](https://github.com/salmanbashashaik/HarmoniFL/issues/24) | [#59](https://github.com/salmanbashashaik/HarmoniFL/pull/59) | `main` | Validate complete seed sets and summary dispersion. Five-seed local study pending. |
| [#25](https://github.com/salmanbashashaik/HarmoniFL/issues/25) | [#60](https://github.com/salmanbashashaik/HarmoniFL/pull/60) | `main` | Review duplicate exclusions and threshold tradeoffs. No real calibration performed. |
| [#26](https://github.com/salmanbashashaik/HarmoniFL/issues/26) | [#56](https://github.com/salmanbashashaik/HarmoniFL/pull/56) | `main` | Count unique cross-site patients with suppression. Real overlap remains unknown. |
| [#27](https://github.com/salmanbashashaik/HarmoniFL/issues/27) | [#63](https://github.com/salmanbashashaik/HarmoniFL/pull/63) | `main` | Record layer boundaries and proposed leads. Team confirmation pending. |
| [#28](https://github.com/salmanbashashaik/HarmoniFL/issues/28) | [#64](https://github.com/salmanbashashaik/HarmoniFL/pull/64) | `main` | Prepare an unsent request. Topic and ethics determinations pending. |
| [#29](https://github.com/salmanbashashaik/HarmoniFL/issues/29) | [#65](https://github.com/salmanbashashaik/HarmoniFL/pull/65) | `main` | Prepare a worksheet. Each individual owns the reading, recording and critique. |
| [#30](https://github.com/salmanbashashaik/HarmoniFL/issues/30) | [#66](https://github.com/salmanbashashaik/HarmoniFL/pull/66) | `main` | Provide a short proposal and source log. Transfer and manual checks pending. |
| [#31](https://github.com/salmanbashashaik/HarmoniFL/issues/31) | [#67](https://github.com/salmanbashashaik/HarmoniFL/pull/67) | `main` | Prepare a timed rehearsal. The live class and Teams trials remain pending. |
| [#32](https://github.com/salmanbashashaik/HarmoniFL/issues/32) | [#68](https://github.com/salmanbashashaik/HarmoniFL/pull/68) | `main` | Map modules to practice tasks. Individual reading and the AI-free defence remain pending. |

## Interpretation

The strongest next experiment is to repair known mappings locally while keeping the same sites. Compare against both the original faulty data and matched random site exclusions. Freeze the test population and preprocessing choices first. This distinguishes the effect of correcting data from the effect of losing training sites. The current simulations support no clinical or production deployment claim.
