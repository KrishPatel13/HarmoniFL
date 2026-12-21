# Demonstration and reproduction

Open [HarmoniFL.pdf](HarmoniFL.pdf) for a seven-slide presentation. For the interactive version open `docs/course/demo.html` from the checkout and keep `results.js` beside it. Use the left and right arrows, change networks on slide 4 and switch metrics on slide 5. No web connection is needed for the presentation.

## Install

Use Python 3.12 from a checkout of the course branch. The following commands target a CPU environment.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install -e ".[dev]"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python -m pytest -q
```

On Windows use `.venv\Scripts\Activate.ps1` and set the thread variables in PowerShell. The tested Linux environment used Python 3.12, torch 2.16.0+cpu, NumPy 2.3.5, pandas 2.2.3, DuckDB 2.0.1, scikit-learn 1.8.0 and Opacus 1.6.0. Results may vary across versions.

## Live demo for class or Teams

1. **Before presenting**, run the following commands once and keep the output for the live session. The first command starts one coordinator and five short-lived workers. The final two commands train many more models.
2. **Start with the question** on slide 1. Ask whether training at hospital A first or last should change the result at a new hospital.
3. **Show the policy file** on slide 2. Start the first command again in a separate output directory. Show hospital 4 permitting training but refusing export, and hospital 5 reserved for scoring. If a worker fails, display the saved run and identify it as a replay.
4. **Use slides 3–5** to compare networks 1 and 3 and then switch metrics. Point out the reversal and the weak probability estimates from the surrogate.
5. **Use slides 6–7** to explain why removing entire hospitals may hurt. Open the local result file and show the denied operation in hospital 4's releases. If time permits, compare the training order with the source list in the holdout report.
6. **Close with the research limitation.** The worker trial had poor predictive results. A hospital would need independent validation and explicit authorization for model transfers.

```bash
harmonifl federate --out runs/live
harmonifl holdout --extended --networks 3 --seeds 5 --rounds 5 --out runs/study
harmonifl faults --seeds 5 --out runs/faults
python scripts/course_results.py --out runs/reproduced.js
```

Compare the generated aggregate values with `docs/course/results.js`. Exact low-order digits can vary. The feasibility response includes fresh random noise. If updating the deck, check the interpretation and all labels manually before replacing the JavaScript data file and printing to landscape PDF. The slides describe the specific settings above.

## Inspect a run

| Path | Check |
|---|---|
| `runs/live/federation.json` | Hospital 4 has no fit events. Hospital 5 scores three models. Each training site has nine fit events. |
| `runs/study/holdout.json` | 450 rows. No target is in its source list. Each seed sees all six methods. |
| `runs/faults/e8.json` | Four injected sites and the same 11 clean evaluation sites across methods. |
| `runs/faults/ledger.jsonl` | Local simulation accounting and model entries. No privacy certification is implied. |

To experiment with participation, copy `harmonifl/demo_policies.json` into `runs/`, edit the copy and pass `--policies runs/my-policies.json` to `federate`. Each run generates a fresh synthetic population and consent table. The update budget spans the three methods in that run. Hospital 5 cannot train. An unknown policy field, a study mismatch or too few eligible sites stops the comparison.

CPU is the verified default. The optional `--device cuda` path requires CUDA-enabled PyTorch and a compatible GPU. The CPU container recipe is `docker build -t harmonifl .` followed by `docker run --rm harmonifl federate`. The image runs the local demonstration and prints scores. Separate production hospital servers require deployment work.

## Other interfaces

`harmonifl demo --out runs/demo` runs the larger original synthetic suite. For the optional CDS demonstration, start `harmonifl serve --model runs/demo/models/E5_no_dp.npz` and use `python scripts/cds_demo_request.py` from a second terminal. Only send synthetic requests. Incomplete windows or very sparse input can yield no score.

Do not commit run directories, patient records, private outputs or site databases. Real-data steps require individual access and must stay on authorized local systems. See [contributing](../../CONTRIBUTING.md).
