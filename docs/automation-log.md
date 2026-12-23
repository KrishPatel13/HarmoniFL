# Automation log

An hourly scheduled task works on the `dev` branch: one increment per run, tests green before every push, an entry here for every run. Nothing is merged into `main` automatically; review the rolling pull request from `dev` into `main` and merge when you're happy.

Rules the runs follow: synthetic data only (never credentialed PhysioNet data); no `course` or `real-data` issues, and no teammates' topics (#15, #16); never push to `main`, force-push, merge, delete branches or change repository settings.

| Date (UTC) | Issue | What changed | Tests |
|---|---|---|---|
| 2026-12-22 | — | Set up `dev`, this log and the rolling pull request | 44 passed |
| 2026-12-22 | #37–#69 | First review pass of all 33 open pull requests; #69 tested with Flower and OpenDP installed | 108 passed on #69 |
| 2026-12-22 | #37–#69 | Local integration check of all 33 open pull requests at the heads listed below (scratch branch, not pushed); no unclaimed issue to build | 44 passed on `dev` |
| 2026-12-22 | — | No pull request changed since the last review; integration check not due; no unclaimed issue to build | 44 passed on `dev` |
| 2026-12-22 | — | No pull request changed since the last review; integration check not due; no unclaimed issue to build | 44 passed on `dev` |
| 2026-12-22 | — | No pull request or base branch changed since the last review; integration check skipped (same heads as the last one); no unclaimed issue to build | 44 passed on `dev` |
| 2026-12-22 | — | No pull request or base branch changed since the last review; integration check not due; no unclaimed issue to build | 44 passed on `dev` |
| 2026-12-22 | — | No pull request or base branch changed since the last review; integration check skipped (same heads as the last one); no unclaimed issue to build | 44 passed on `dev` |
| 2026-12-22 | — | No pull request or base branch changed since the last review; integration check skipped (same heads as the last one); no unclaimed issue to build | 44 passed on `dev` |
| 2026-12-22 | #37–#69 | Local integration check of all 33 open pull requests at unchanged heads, rerun with current dependency versions and Flower and OpenDP installed (scratch branch, not pushed); no unclaimed issue to build | 44 passed on `dev` |
| 2026-12-22 | — | No pull request or base branch changed since the last review; integration check not due; no unclaimed issue to build | 44 passed on `dev` |
| 2026-12-22 | — | No pull request or base branch changed since the last review; integration check not due; no unclaimed issue to build | 44 passed on `dev` |
| 2026-12-22 | — | No pull request or base branch changed since the last review; integration check not due; no unclaimed issue to build | 44 passed on `dev` |
| 2026-12-22 | — | No pull request or base branch changed since the last review; integration check not due; no unclaimed issue to build | 44 passed on `dev` |
| 2026-12-22 | — | No pull request or base branch changed since the last review; integration check not due; no unclaimed issue to build; PyTorch CPU index unreachable, so torch came from PyPI (without triton) | 44 passed on `dev` |
| 2026-12-22 | #37–#69 | Local integration check of all 33 open pull requests at unchanged heads, with current dependency versions and Flower and OpenDP installed (scratch branch, not pushed); no unclaimed issue to build; the work queue below arrived during this run and was not started; torch from PyPI (without triton) | 44 passed on `dev` |
| 2026-12-22 | #10 | Queue item 1: in-process secure aggregation survives dropped hospitals (double masking, Shamir shares), `ff056ca`; no pull request changed; torch from PyPI | 57 passed on `dev` |
| 2026-12-22 | #10 | Queue item 2: secure aggregation over HTTP survives a node shut down mid-round (share and reveal rounds; shares encrypted under a second key pair per node), `2a28b6a`; 6-process demo rerun; no pull request changed; torch from PyPI | 60 passed on `dev` |
| 2026-12-22 | #9 | Queue item 3: mutual TLS between nodes and coordinator (`harmonifl pki init`, `node serve --tls-*`, certificates in `nodes.json`), `1c43520`; 6-process demo rerun over mutual TLS; no pull request changed; torch from PyPI | 61 passed on `dev` |
| 2026-12-22 | #18 | Queue item 4: E12's second synthesizer, pairwise marginals on a fixed public tree (same √75 sensitivity and noise as the first), `1b4c64b`; E12 rerun with both synthesizers on the small network, 2 seeds; no pull request changed; torch from PyPI | 66 passed on `dev` |
| 2026-12-23 | #4, #18 | Queue item 5: E8 (15-hospital demo network) and E12 (small network) over 5 seeds, `b9f078f`; intercept recalibration no longer diverges for a far-off model (it had turned seed 3 of E12 at ε = 1 into AUROC 0.50), `835e0e0`, every other reported number identical to the old code's; no pull request changed; torch from PyPI | 67 passed on `dev` |
| 2026-12-23 | — | Queue item 6: a reliability diagram per arm (`figures/reliability.svg`, deciles of the pooled test set, same bins as the ECE; nothing new leaves a hospital node), `f5fd27a`; figure from a 2-seed run on the small network; no pull request changed; torch from PyPI | 70 passed on `dev` |
| 2026-12-23 | #10 | Queue item 7: randomised tests for secure aggregation (every group size from 1 to 24, random thresholds, lengths, value ranges and dropouts; exact sum, no unmasked coordinate, no correlation with the input), `9c8fcd5`; checked by breaking `secagg.py` on purpose in 8 ways, all caught; both tests repeated 30 times without a failure; no pull request changed; torch from PyPI | 72 passed on `dev` |
| 2026-12-23 | — | Queue item 8: docs/20-tutorial.md, a new teammate's first hour (install, tests, both demos, policies, a query, the ledger), every step run as written; `test_docs.py` passes its commands through the real argument parser, `26407e9`. The data guard now works as the pre-commit hook CONTRIBUTING.md installs and checks files given as arguments, `7c521a5`. Found: count noise always seeded with 0 ([docs/13](13-known-gaps.md#privacy-doc)), queued as item 9. No pull request changed; torch from PyPI | 75 passed on `dev` |
| 2026-12-23 | #14 | Queue item 9: fresh randomness for count noise. `harmonifl query`, the feasibility counts and a node's `/count` draw each hospital's noise from operating-system entropy for every answer, and `/count` ignores a seed in the request, `1c76d35`. The three new tests fail on the old code, whose releases equal the seed-0 rebuilds they compare against; `harmonifl query` run twice and `harmonifl demo` rerun. Found: DP-SGD noise is seeded from the run's seed, which on the network the coordinator chooses ([docs/13](13-known-gaps.md#privacy-doc)), queued as item 10. No pull request changed; torch from PyPI | 78 passed on `dev` |
| 2026-12-23 | #7 | Queue item 10: fresh randomness for DP-SGD on hospital nodes. Under DP a node seeds Opacus' Poisson sampling and noise from the operating system for every training request, never from the coordinator's seed; without DP the networked model still equals the simulator's to 1e-6, `0772a4b`. Both new fresh-randomness cases (sampling only, noise only) fail on the old code, and each catches its own half-fix; the control case stays equal. `network_demo.sh` rerun twice, plus 10 networked runs in process: mean per-hospital AUROC 0.70–0.91 at ε = 3, against 0.67–0.90 over 32 simulator seeds. Found: torch keeps only 32 bits of a seed ([docs/13](13-known-gaps.md#privacy-doc)). No pull request changed; torch from PyPI | 81 passed on `dev` |
| 2026-12-23 | #10 | Queue item 11, added from [docs/13](13-known-gaps.md#privacy-doc) because items 1–10 were done: a networked study carries on without a node that stops answering (gate verdict, normalisation, rounds, epsilon, evaluation), naming it in the report, `run.json` and the ledger, `6a7f709`. The new test's five cases fail on the old code. `network_demo.sh` rerun, then twice with one node process killed (`kill -9`), once during the gate and once after round 2: both studies finished with the other five, whose ε is unchanged. No pull request changed; torch from PyPI | 86 passed on `dev` |

## Queue for the hourly runs

Work through these in order, one increment per run. Mark an item done with the commit hash. None of these is covered by an open pull request; skip any item that becomes covered by one.

1. [x] **Dropout recovery for our own secure aggregation (in process).** Double masking in `secagg.py` (Bonawitz et al. 2017): a self-mask seed plus the pairwise keys, each secret-shared with Shamir (threshold t) among the group. If up to n − t hospitals drop after the key round, survivors reveal shares so the aggregator removes the dropped hospitals' pairwise masks and the survivors' self-masks. Tests: exact sum with 1 and 2 dropouts; refusal when fewer than t survive; a late-arriving masked vector of a "dropped" hospital stays hidden. Refs #10. Done in `ff056ca`.
2. [x] **The same recovery over HTTP** in `node_service.py` / `coordinator.py`: a share-distribution round (shares encrypted to each peer with the pairwise key), a reveal round, and a test that kills one node mid-round. Refs #10. Done in `2a28b6a`, with a separate encryption key pair per node rather than the mask key (the coordinator rebuilds a dropped node's mask key). A networked study as a whole still stops at its next plain call to a dead node ([docs/13](13-known-gaps.md)).
3. [x] **mTLS between nodes and coordinator.** `harmonifl pki init` (a local CA plus node and coordinator certificates via `cryptography`), `node serve --tls-cert/--tls-key/--tls-ca` requiring client certificates, coordinator client certificates in `nodes.json`; a test with real uvicorn processes on localhost. Refs #9. Done in `1c43520`: node certificates are for server use only and the coordinator's for client use only, so a hospital's certificate can't call another node; the CA key is never written. Not yet: signing requests, revocation, checking a certificate against the hospital id ([docs/13](13-known-gaps.md)).
4. [x] **E12 follow-up ([docs/19](19-synthetic-vs-federated.md)): a tree-structured pairwise-marginal synthesizer** (MST-style, fixed public tree so no budget is spent on selection) as a second synthetic arm next to the class-conditional one; compare at the same epsilon. Refs #18. Done in `1b4c64b`: the tree is outcome → age, sex and each measurement's mean → its min, max and missing flag. On the small network (2 seeds) it ranks as well as the first synthesizer without noise and is better calibrated, but ranks worse under DP. Not yet: MST's private tree choice and Private-PGM step ([docs/13](13-known-gaps.md)).
5. [x] **E8 and E12 over 5 seeds** on the small synthetic network; update docs/07, docs/10 and docs/results with the numbers. Refs #4, #18. Done in `b9f078f` ([results](results/e8_e12_5_seeds.md)). E12 ran on the `--small` network. E8 ran on the 15-hospital demo network, because on `--small` its gate-on arm leaves 2 hospitals, fewer than secure aggregation's minimum of 3. Seed 3 at ε = 1 exposed a divergence in intercept recalibration, fixed first in `835e0e0`.
6. [x] **Reliability-diagram figure** per arm in `figures.py` (SVG, same style as the existing figures), linked from docs/10. Done in `f5fd27a`: one panel per arm (E1–E5, E7 at each ε, both E12 synthesizers at ε = 3) from deciles of the pooled test set, which only the simulator has ([docs/13](13-known-gaps.md)); the docs figure comes from 2 seeds on the `--small` network ([results](results/reliability_small_2_seeds.md)).
7. [x] **Randomised tests for secure aggregation:** many random group sizes, vector lengths and value ranges; masked sum equals plain sum; masked vectors uncorrelated with inputs. Done in `9c8fcd5`: every group size from 1 to 24 with a random `min_k`, vector length, value range per hospital and set of dropouts; the sum is bit for bit the survivors' unmasked fixed-point sum, and no masked coordinate equals its unmasked value or correlates with the input ([docs/09](09-privacy.md)). Of 8 deliberate bugs in `secagg.py` they catch all, including two the fixed tests missed (half of every mask at zero; truncating instead of rounding to fixed point). The rounds run in process; the HTTP path uses the same `Client` and `unmask` but is still tested only with fixed groups.
8. [x] **docs/20-tutorial.md:** a step-by-step walkthrough for a new teammate: install, tests, simulator demo, networked demo, policies, a query, reading the ledger. Done in `26407e9`, every step run as written (the demo in 5 minutes and the networked demo in 44 s on 2 cores); `tests/test_docs.py` passes its `harmonifl` commands through the real argument parser. Writing it turned up two problems: the data guard didn't run as the hook CONTRIBUTING.md installs (fixed first, in `7c521a5`), and count noise is seeded with 0 (item 9).
9. [x] **Fresh randomness for count noise.** `query.federated_counts` (behind `harmonifl query`) and `analytics.feasibility` seed their Laplace noise with 0, and a node's `/count` uses a seed sent in the request, so anyone with the code can subtract the noise ([docs/13](13-known-gaps.md#privacy-doc)). Each hospital should draw its noise from fresh randomness, and `/count` should take no seed. Tests: the same query twice gives different noise; a seed in a `/count` request changes nothing; the released counts don't match `default_rng(0)`'s noise. Then remove the caution in docs/20 step 6 and strike the docs/13 row. Done in `1c76d35`: a new `np.random.default_rng()` per hospital and answer; `federated_counts`, `feasibility` and `HospitalNode.count` lost their seed argument. `query.answer` still takes a generator, so its unit test stays seeded. No open pull request passes a seed to these functions.
10. [x] **Fresh randomness for DP-SGD noise on hospital nodes.** `fl.local_train` calls `torch.manual_seed` with the run's seed, the round and the hospital before Opacus adds noise, and over the network the coordinator chooses that seed, so it can regenerate every node's training noise ([docs/13](13-known-gaps.md#privacy-doc)). A node should draw both the noise and the Poisson sampling from fresh randomness: Opacus' `make_private(noise_generator=...)` covers only the noise (sampling uses torch's global generator), and its `secure_mode` needs `torchcsprng`, which isn't installed. The simulator keeps seeded noise, so its numbers stay reproducible. Tests: two networked DP runs with the same seed give different weights; `test_networked_federation_equals_in_process_simulator` keeps the no-DP case to 1e-6 and checks only ε under DP. Then update docs/04, docs/10 and docs/17, which say the networked model equals the simulator's, and the docs/13 row. Done in `0772a4b`: the node makes the choice in `node_service.py`, so `fl.local_train` is unchanged, and the seed is `secrets.randbits(32)` because torch's generator keeps only 32 bits of any seed ([docs/13](13-known-gaps.md#privacy-doc)). `test_node_draws_dp_sampling_and_noise_from_fresh_randomness` makes only the sampling random (σ = 0), then only the noise (q = 1), with a control where neither is. The networked demo's numbers now change from run to run ([docs/10](10-experiments-and-results.md)).
11. [x] **A networked study carries on without a node that stops answering.** Added when items 1–10 were done: docs/04, docs/13 and docs/17 all listed it as the remaining part of #10. Each secure-aggregation round already survives a dead node, but the coordinator stopped at its next plain call to it (gate verdict, normalisation, epsilon, evaluation). Leave such a node out of the rest of the study, finish with the others while every secure sum keeps its threshold and every hospital's `min_secagg_k`, and name it in the report and the ledger. Tests: a real HTTP node shut down at each of those points and mid-training; where the model has an exact answer, it equals the simulator's on the hospitals that trained. Done in `6a7f709`: `NodeClient.down` records whether the last call reached the node, and `run` never calls a down node again, so a node that answers later isn't taken back. Every node must still answer at start-up ([docs/17](17-networked-federation.md#limits)). Closes #10 once merged.

## Reviewed

Findings go only to Salman, not into this public repository.

| Date (UTC) | Pull request | Head | Status |
|---|---|---|---|
| 2026-12-22 | #37 | 5e68bbd | reviewed |
| 2026-12-22 | #38 | 7180b3a | reviewed |
| 2026-12-22 | #39 | 14faadb | reviewed |
| 2026-12-22 | #40 | e6f514d | reviewed |
| 2026-12-22 | #41 | 7d514fe | reviewed |
| 2026-12-22 | #42 | d5dcc95 | reviewed |
| 2026-12-22 | #43 | 092cb08 | reviewed |
| 2026-12-22 | #44 | 4f836fd | reviewed |
| 2026-12-22 | #45 | 46b8478 | reviewed |
| 2026-12-22 | #46 | 8a25666 | reviewed |
| 2026-12-22 | #47 | bf74a5f | reviewed |
| 2026-12-22 | #48 | 5729448 | reviewed |
| 2026-12-22 | #49 | 7d778e7 | reviewed |
| 2026-12-22 | #50 | 49b4592 | reviewed |
| 2026-12-22 | #51 | c60e0ae | reviewed |
| 2026-12-22 | #52 | d1800d4 | reviewed |
| 2026-12-22 | #53 | 03066f8 | reviewed |
| 2026-12-22 | #54 | d70986b | reviewed |
| 2026-12-22 | #55 | 8709dfc | reviewed |
| 2026-12-22 | #56 | 27136c2 | reviewed |
| 2026-12-22 | #57 | 34497fa | reviewed |
| 2026-12-22 | #58 | e456e07 | reviewed |
| 2026-12-22 | #59 | 7b0c447 | reviewed |
| 2026-12-22 | #60 | e2fcaa0 | reviewed |
| 2026-12-22 | #61 | a93a7d6 | reviewed |
| 2026-12-22 | #62 | 3c1bd67 | reviewed |
| 2026-12-22 | #63 | e046cee | reviewed |
| 2026-12-22 | #64 | e35b502 | reviewed |
| 2026-12-22 | #65 | dfec8aa | reviewed |
| 2026-12-22 | #66 | 4a618a6 | reviewed |
| 2026-12-22 | #67 | 8722d0f | reviewed |
| 2026-12-22 | #68 | 00204aa | reviewed |
| 2026-12-22 | #69 | f61d896 | reviewed |
