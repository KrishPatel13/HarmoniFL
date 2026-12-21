# Does hospital order matter at a new site?

Run the synthetic experiment after [installation](../README.md#quickstart).

```bash
harmonifl holdout --out runs/holdout --seeds 3 --rounds 5
```

The command writes per-fold metrics and the order of participating hospitals to
`runs/holdout/holdout.json` and logs the run in `holdout_ledger.jsonl`. It generates
a fresh temporary network and ignores existing registries. It saves no weights or patient rows.

## Protocol

1. Generate five synthetic hospitals (network seed 3, no shared patients). Use the
   default first-stay cohort and first 24 hours of ICU measurements to predict
   in-hospital mortality. Each site builds its own features from its OMOP database.
2. Reserve one entire hospital for testing. Rotate through all five choices. No
   quality gate, reference rates, tuning or recalibration are used. The four source
   hospitals compute shared feature statistics from their training partitions only.
3. Run flat FedAvg and two sequential orders (ascending and descending hospital ID).
   FedAvg averages independently updated models weighted by training set size.
   In a sequential cycle each site receives the preceding site's weights, including
   across cycle boundaries. Each arm starts from the same initial weights per seed.
4. Use logistic regression, SGD, batch size 32, learning rate 0.1 and one local epoch
   per site per round. All arms use the same source training rows (60% split),
   per-site minibatch seeds and number of local passes. Score the final round.
   Validation loss is recorded but never used to select a round.
5. Apply frozen source preprocessing and weights to every eligible patient at the
   held-out site. Average metrics equally over sites and training seeds. Single-class
   folds remain in the JSON and are excluded from both summary means.

## Pilot on one synthetic network

Mean AUROC over three training seeds per held-out hospital, five rounds.

| Held out | FedAvg | Sequential forward | Sequential reverse |
|---|---:|---:|---:|
| h001 | 0.706 | 0.701 | 0.652 |
| h002 | 0.736 | 0.778 | 0.784 |
| h003 | 0.797 | 0.796 | 0.758 |
| h004 | 0.760 | 0.779 | 0.771 |
| h005 | 0.853 | 0.873 | 0.863 |
| **Mean AUROC** | **0.770** | **0.786** | **0.766** |
| **Mean Brier score** (lower is better) | **0.141** | **0.091** | **0.090** |

The largest order difference was at h001 (about 0.049 AUROC). At h002 the
reverse order scored slightly higher. The seed repeats share patients and the folds
overlap in training sites. They cannot be treated as independent hospital samples.
The same learning rate and number of local updates can produce very different
convergence speeds for averaging and sequential training. Before ranking methods,
test several network seeds, randomized visit orders and source-only tuning.

This pilot measures generalization to a new site. Measuring forgetting would
require tracking earlier sites again after later visits. The simulation runs
in one process with unprotected model transfers and shared normalization
statistics. It provides no differential privacy, secure aggregation, hospital
policy enforcement or clinical validation.
