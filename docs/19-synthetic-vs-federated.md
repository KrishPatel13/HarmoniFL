# 19. Synthetic data vs federated learning vs central training (E12)

The question from the discussion with Helen ("synth vs federated vs model", [docs/14](14-meetings-and-next-steps.md)): if hospitals can't pool patient rows, should they **share differentially private synthetic data** or **train together with federated learning**? And how far is either from **central training on pooled real data** (the simulation-only upper bound)?

## The three routes

| Route | What leaves each hospital | Privacy | Arm |
|---|---|---|---|
| Central | Raw patient rows (not allowed in reality) | None | E2, and the E12 reference |
| Federated | Masked model updates, every round | Patient-level DP-SGD at ε per hospital, plus secure aggregation | E7 |
| Synthetic | One DP synthetic copy of its training patients, once | (ε, δ)-DP per hospital for that single release | E12 |

All three are evaluated the same way: intercept recalibration on the hospitals' real validation data, then scoring on their real test splits. Feature scaling uses the same secure-aggregated statistics for all three.

## How E12 makes synthetic data (`harmonifl/dpsynth.py`)

1. Each feature is binned on **public, fixed cut points** in standardised units (−1.5, −0.5, 0.5, 1.5 → 5 bins). No data-dependent choices, so nothing is spent choosing bins.
2. For each outcome class, the hospital counts its patients per bin of every feature, plus the patients per class: 2 + 2 × 74 × 5 counts.
3. One patient (one row, because only first ICU stays are used) adds 1 to their class count and 1 to one bin of each of the 74 features. So the **L2 sensitivity is √75** under adding or removing one patient.
4. Gaussian noise is added with the **analytic Gaussian mechanism** (Balle & Wang 2018), which is exact for a single release. The noise multiplier is 3.73 at ε = 1, 1.39 at ε = 3 and 0.60 at ε = 8 (δ = 10⁻⁵).
5. Rows are then sampled per class, each feature drawn independently from its noisy marginal and set to the bin centre (a naive-Bayes generator). The number of rows is the noisy class count.
6. The network pools every hospital's synthetic rows and fits one logistic regression. Everything after step 4 is post-processing, so it costs no extra privacy.

The ledger records one `synthetic_release` per hospital (ε, δ, mechanism, sensitivity, noise multiplier, rows, bytes) and a `model_release` for the trained model; the privacy statement lists them.

## Read the comparison carefully

E12 uses a **different trainer** from E2–E7: a logistic regression fitted to convergence with L2 regularisation, while E2–E7 run a fixed number of SGD rounds. So the suite also runs **"E12 reference: pooled real data, same trainer, no privacy"** every seed:

- **E12 vs its reference** isolates the cost of DP synthetic data.
- **E12 vs E7** compares the two privacy-preserving routes at equal ε, but also mixes in the trainer difference. Don't read it as a pure "synthetic beats federated" result.
- **E2 vs the E12 reference** shows how much the trainer alone matters on pooled real data.

## Results (synthetic network, 2 seeds, same splits)

| Arm | ε per hospital | AUROC | Worst hospital | Cal. slope | Cal. in the large | Brier |
|---|---|---|---|---|---|---|
| E2 central, SGD (no privacy) | — | 0.739 | 0.616 | 0.64 | 0.02 | 0.083 |
| E12 reference: pooled real data, E12's trainer | — | 0.714 | 0.593 | 0.57 | 0.03 | 0.085 |
| E12 reference: pooled real data binned like E12 | — | 0.706 | 0.549 | 0.48 | 0.04 | 0.089 |
| E12 reference: E12's generator, no noise | — | 0.756 | 0.614 | 0.15 | 0.83 | 0.105 |
| **E12 DP synthetic data** | 1 | 0.625 | 0.397 | 0.17 | −0.05 | 0.110 |
| **E12 DP synthetic data** | 3 | 0.760 | 0.610 | 0.26 | 0.31 | 0.099 |
| **E12 DP synthetic data** | 8 | 0.762 | 0.636 | 0.21 | 0.51 | 0.100 |
| E7 federated, patient-level DP | 1 | 0.616 | 0.461 | 0.35 | −0.05 | 0.091 |
| E7 federated, patient-level DP | 3 | 0.696 | 0.532 | 0.78 | −0.01 | 0.083 |
| E7 federated, patient-level DP | 8 | 0.709 | 0.597 | 0.88 | −0.01 | 0.082 |

What it shows:

- **Ranking (AUROC): synthetic data looks better than federated learning at ε ≥ 3 (0.76 vs 0.70–0.71), but not because the data is better.** The same generator *without any noise* already reaches 0.756, above every model trained on the real rows (0.71–0.74). The generator samples features independently within each outcome class, which builds in a naive-Bayes structure. With few deaths and highly correlated features (mean, min and max of the same measurement), that structure generalises better here than a logistic regression fitted to the real, correlated rows. The synthetic network makes this especially easy: one latent severity score drives the features.
- **DP noise is almost free at ε ≥ 3 and very costly at ε = 1** (0.756 → 0.760 at ε = 3, → 0.625 at ε = 1, worst hospital 0.40). At ε = 1 the noise (std ≈ 32 per count) swamps the few deaths each hospital has.
- **Probabilities: synthetic data is clearly worse.** Calibration slopes of 0.15–0.26 (predictions far too extreme), calibration-in-the-large up to 0.8, and Brier 0.099–0.110, against slopes of 0.78–0.88 and Brier 0.082–0.083 for federated DP at ε = 3–8. For a risk card, where the number shown matters, federated learning wins.
- **Communication:** the synthetic route uploads once (a few hundred kB per hospital); federated learning uploads every round.

So on this synthetic network: if you need good *ranking* at ε ≥ 3, DP synthetic data is competitive; if you need trustworthy *probabilities*, or ε near 1, federated learning is better. Whether the ranking result survives on real eICU, with richer dependencies between features, is the real question.


## Limits

- The generator keeps each feature's distribution per outcome class but **ignores correlations between features**. A pairwise-marginal (tree) synthesizer is the next step (automation queue item 4).
- Values are bin centres, so within-bin detail is lost.
- The synthetic network's outcome depends on one latent severity score that drives many features. That makes a naive-Bayes generator look better here than it would on real eICU, where dependencies are richer. Treat these numbers as a check that the route works, not as evidence about real hospitals.
- ε covers the one release per hospital. Feature scaling (secure-aggregated, not DP) and validation-based recalibration are outside it, as for the other arms.
- The same patient at several hospitals composes across releases (k·ε), as for E7.

## Run it

```bash
harmonifl demo --out runs/demo                  # includes E12 at eps 1, 3, 8
harmonifl suite --out runs/suite --no-synthetic # skip it
```

Tests: `tests/test_dpsynth.py` checks the noise calibration against the analytic bound, the sensitivity of one patient, determinism, the post-processing, and the ledger entries.
