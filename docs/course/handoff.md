# Three-laptop rehearsal for sequential training

Can a second synthetic hospital improve a model on a hospital that neither trainer has seen? The three commands work offline. Each creates only its own synthetic site, checks the local quality gate, filters by study consent and applies its role's permissions. The third role has no training or weight export permission.

**Use only the demo files created by these commands.** The packets contain unprotected model weights. The first packet also has synthetic training means and scales. There is no differential privacy, secure aggregation or authentication of a sender in this exercise. Never substitute patient records, actual hospital weights or production credentials.

## Before starting

Use the same revision on all machines. In a fresh Python 3.12 environment, from the repository root, run these commands and record the revision. CPU is the default. For compatible NVIDIA hardware, install CUDA-enabled PyTorch and add `--device cuda` to either training command. The scoring role uses CPU.

```sh
git rev-parse HEAD
python -m pip install -e .
```

Use fresh output directories for each attempt. Save each printed receipt and keep `local.jsonl` on the originating laptop. Share each file as bytes. Confirm its printed SHA-256 value separately with its sender. A digest checks the file received, but cannot identify the computer or prove who ran the command.

## A · First trainer (suggested operator Salman)

```sh
python -m harmonifl.handoff start --out runs/site-a
```

Send `runs/site-a/first.json` and its digest to **both** other operators. This packet contains the original three-epoch weights, a six-epoch control trained only at A, and the scaler fitted only on A's training split. The six epochs in the receipt include both the shared prefix and the three extra control epochs.

## B · Second trainer (suggested operator Krish)

Place `first.json` in the repository's ignored `runs` directory, creating it if needed. Replace `FIRST_SHA` with A's 64-character digest.

```sh
python -m harmonifl.handoff continue --first runs/first.json --first-sha FIRST_SHA --out runs/site-b
```

B starts from the three-epoch checkpoint and trains for three additional local epochs using the same scaling. Send `runs/site-b/second.json` and its digest to C. B's packet records the digest of the exact first file it consumed. No optimizer state is needed because the study uses SGD without momentum.

## C · Held-out evaluator (suggested operator Hrutil)

Put both received files under `runs`. Replace both digest placeholders with the values from A and B. Never select a checkpoint or tune a threshold based on these scores.

```sh
python -m harmonifl.handoff evaluate --first runs/first.json --first-sha FIRST_SHA --second runs/second.json --second-sha SECOND_SHA --out runs/site-c
```

C checks the parent digest, run identifier, packet types, feature order, dimensions and numeric values before creating its site. All three models score the same consenting synthetic patients. The evaluator does not refit the scaler. The receipt must show zero fits. The aggregate output is `runs/site-c/scores.json`. A single-class target can have unavailable metrics.

## Evidence to keep

Record the following when the team performs the physical rehearsal. Keep machine names, hardware serial numbers and personal paths out of Git.

| Evidence | A | B | C |
|---|---|---|---|
| Operator-confirmed separate laptop and date | Pending | Pending | Pending |
| Git revision, printed run ID, device | Pending | Pending | Pending |
| Expected local fits | 6 | 3 | 0 |
| File and digest to check | first.json | second.json | scores.json |

Verify that all three receipts have the same run ID. In `scores.json`, compare `first_sha` and `second_sha` with the original senders' digests. Record each operator's confirmation separately. If anything differs, stop and check that the files came from the same run. Use a new directory to retry. Mere possession of a packet or a passing local test does not establish three-machine execution.

## Local smoke test on 27 December 2026

Three independent CPU processes ran on **one computer**. The sites used distinct synthetic seeds 701, 702 and 703, with separate patient identifiers. The model was logistic regression on the first 24 ICU hours. Learning rate was 0.05 and batch size was 32. The reference and continued models each trained for six total epochs, with potentially different numbers of minibatches. The three-epoch control shows what changed after the handoff.

| Frozen model | AUROC ↑ | Brier score ↓ |
|---|---:|---:|
| A for three epochs | 0.8421 | 0.1905 |
| A for six epochs | 0.7824 | 0.1453 |
| A for three, then B for three | 0.8160 | 0.0747 |

The continued model had the lowest squared probability error and ranked patients better than the six-epoch control. The three-epoch checkpoint ranked patients best. This one fixture cannot establish a general improvement. Testing on additional independent networks, with matched optimization budgets and reversed orders, is a separate research step. The trial does not establish clinical validity.

Run `python -m pytest -q tests/test_handoff.py` with the development dependencies installed to check the continuation against an independent replay and exercise the refusal paths.
