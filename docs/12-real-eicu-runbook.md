# 12. Running on real eICU-CRD (your own machine only)

## Rules first (PhysioNet credentialed DUA)

- **Every person who touches eICU rows needs their own PhysioNet credentialing** (CITI "Data or Specimens Only Research" training, a supervisor as reference, a signed DUA). Sharing data within a team or class is not permitted.
- **Never send credentialed rows, or anything derived from them, to an online service or AI assistant.** That includes ChatGPT, Claude, Copilot Chat, shared Colab notebooks with outputs, and remote-desktop or "computer use" assistants that can read your screen or files. AI tools may see code and synthetic data only. Local LLMs are fine.
- **Run the real-data steps yourself, in your own terminal**, not through an AI agent or remote shell.
- **Keep outputs out of git and out of cloud-synced folders** (iCloud, Dropbox, Google Drive, OneDrive, Desktop, Documents).
- **Only `shareable_summary.md` may leave your machine.** If something crashes, reproduce it on the open eICU demo or the synthetic fixture before asking for help, because tracebacks can contain data values.

## Validate on the open eICU demo first

The eICU demo (ODbL) has the same schema. Its stays are spread over many hospital ids, so use `--min-stays 1` and treat it as a schema check, not an experiment.

## Run

```bash
bash scripts/run_local_eicu.sh /path/to/eicu-crd/2.0          # output: ~/harmonifl_private/eicu
```

The script refuses output folders inside the repository or in cloud-synced locations, checks the five input tables exist, then runs:

1. `harmonifl crosssite-check --eicu-dir DIR`: one aggregate number, how many patients have stays at more than one hospital. It decides whether the cross-site composition experiment is possible.
2. `harmonifl harmonize-eicu --eicu-dir DIR --out OUT --min-stays 500`: stages the large tables to Parquet (in-scope labs only, −24 h to +48 h around ICU admission, hourly vital medians) and builds one OMOP database per hospital with at least 500 stays.
3. `harmonifl suite --out OUT --seeds 5 --no-faults --no-audits`: E1–E7 and E9 without audits. The quality gate excludes failing hospitals from every arm (`--no-gate` to inspect).
4. `harmonifl share --run OUT`: writes `shareable_summary.md` with aggregates only (no per-hospital counts, no rows, small cells suppressed).

## What to look at afterwards (in the shareable summary)

- How many hospitals the quality gate excluded and which checks failed most. Real-data thresholds are uncalibrated defaults.
- Whether flat FL still matches centralised training.
- The privacy–utility curve and worst-hospital AUROC.
- Calibration slopes (expected to be closer to 1 than on the synthetic network because there are far more deaths per feature).

## Install the data guard

```bash
ln -s ../../scripts/check_no_data.py .git/hooks/pre-commit
```

It blocks commits of data files (`.csv`, `.parquet`, `.duckdb`, `.ndjson`, …) outside `harmonifl/mappings/`.
