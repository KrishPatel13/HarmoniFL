# What it takes to train across five synthetic hospitals

On 27 December 2026 we ran one matched CPU comparison on synthetic network seed 3. Preparing the common schemas, quality gate and cohorts took 7.0573 seconds. All five hospitals passed. Mean site mapping coverage by row was 100%. All arms used the same test patients and 20 optimizer rounds. There were zero feasibility or stratified queries and zero refusals in the run ledger.

| Method | AUROC | Accuracy | Uploaded bytes | Downloaded bytes | Total bytes | Arm wall time |
|---|---:|---:|---:|---:|---:|---:|
| Central | 0.60075 | 89.933% | 2,348 | 0 | 2,348 | 0.00454 s |
| Federated | 0.60075 | 89.933% | 12,800 | 12,800 | 25,600 | 0.00546 s |
| Synthetic | 0.58731 | 89.933% | 10,240 | 0 | 10,240 | 0.01672 s |

Always predicting survival also scores 89.933% accuracy. The fixed 0.5 threshold gives little information about differences in ranking on this imbalanced fixture. Small timings and one noisy draw do not establish a winner.

## Setup and accounting

- **Central** requires permission to pool encoded examples. Each training row carries three binned features and one label in four bytes. There is no DP guarantee.
- **Federated** needs a coordinator. Five sites each receive and return 16 double-precision coefficients in each round. There is no DP guarantee in this arm.
- **Synthetic** requires a local generator and an approved release budget. Each site makes one OpenDP histogram release with ε = 1 and δ = 0 under add/remove adjacency for one first stay. Each sends 512 generated four-byte rows. The budget covers only that local release. Evaluation, overlap across sites and repeated runs need separate accounting.

The payloads are computed from training array sizes in a simulator. They exclude setup, evaluation, final model delivery, HTTP, encryption and transport overhead. Arm time includes preparation of the arm, fitting and scoring, excluding shared setup and network latency. Site coverage is averaged without weighting by hospital size.

## Reproduce

Use Python 3.12 with the project installed. Choose a new directory for each trial. The built-in comparison always generates a fresh synthetic network.

```bash
python -m pip install -r requirements-synthetic.txt
python scripts/cost_report.py --benchmark runs/comparison
python scripts/cost_report.py runs/comparison/results.json runs/comparison/ledger.jsonl
```

The second command writes the inputs and a Markdown report. The last command verifies the matching ledger and reconstructs the report. A new run draws fresh noise. Keep all run folders out of Git.
