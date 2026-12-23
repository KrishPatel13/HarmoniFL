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

0. `harmonifl preflight-eicu --eicu-dir DIR --out OUT`: before the long staging step, checks that each table has every column step 2 reads (it reads only the header line), that the disk holding OUT has 40 GiB free and that the machine has 16 GiB of memory. Both figures are placeholders until a full-size rehearsal measures what the run needs; to change them, set `MIN_FREE_GIB` or `MIN_MEMORY_GIB` before the command (`MIN_MEMORY_GIB=8 bash scripts/run_local_eicu.sh ...`). Its messages name only expected columns and sizes, never a value from the files.
1. `harmonifl crosssite-check --eicu-dir DIR`: one aggregate number, how many patients have stays at more than one hospital. It decides whether the cross-site composition experiment is possible.
2. `harmonifl harmonize-eicu --eicu-dir DIR --out OUT --min-stays 500`: stages the large tables to Parquet (in-scope labs only, −24 h to +48 h around ICU admission, hourly vital medians) and builds one OMOP database per hospital with at least 500 stays. DuckDB's temporary files go to `OUT/network/staging/tmp`, not the folder you run the script from.
3. `harmonifl calibration --out OUT --seeds 5`: E13, the core study ([docs/21](21-calibration-study.md)): what patient-level DP costs each hospital in calibration and ranking, and what each can repair on site. It runs before the suite so the main result is in hand even if the long suite stops. Per-hospital values go only to `OUT/calibration_hospitals_PRIVATE.json`.
4. `harmonifl suite --out OUT --seeds 5 --no-faults`: E1–E7 and E9–E12 plus audits. The quality gate excludes failing hospitals from every arm (`--no-gate` to inspect).
5. `harmonifl share --run OUT`: writes `shareable_summary.md` with aggregates only (no per-hospital counts, no rows, small cells suppressed), followed by E13's `calibration_study.md`. Every hospital average and interval in E13 rests on at least 4 hospitals; one resting on fewer is shown as n/a, because with 3 or fewer the end of a 95% interval can be one hospital's own value.

### If a step fails, or you run the script again

- A step's errors go only to `OUT/logs/<step>.log`, because error messages can quote data values. The screen says which step failed and, for a Python error, its type (for example `MemoryError`), never its message. Read the log on your machine only.
- Run the same command again to carry on. The script skips a step that already finished with the same command (a step that finished has `OUT/logs/<step>.done`) and shows its saved output (`OUT/logs/<step>.out`). Steps 2–5 depend on each other: once one runs again, the ones after it run again too. Steps 0 and 1 are checks that nothing later depends on.
- To redo a step, delete its `.done` file.
- A suite that didn't finish leaves its ledger behind. Running step 4 again moves it to `OUT/logs/ledger.unfinished.<time>.jsonl`, so the privacy statement covers only the run that finished.

## What to look at afterwards (in the shareable summary)

- E13: each of [docs/21's five hypotheses](21-calibration-study.md#hypotheses-written-before-any-run-on-real-eicu), held or not, read off its tables.
- How many hospitals the quality gate excluded and which checks failed most. Real-data thresholds are uncalibrated defaults.
- Whether flat FL still matches centralised training.
- The privacy–utility curve and worst-hospital AUROC.
- Calibration slopes (expected to be closer to 1 than on the synthetic network because there are far more deaths per feature).

## Install the data guard

```bash
ln -s ../../scripts/check_no_data.py .git/hooks/pre-commit
```

It blocks commits of data files (`.csv`, `.parquet`, `.duckdb`, `.ndjson`, …) outside `harmonifl/mappings/`.
