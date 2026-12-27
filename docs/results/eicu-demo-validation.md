# Public eICU adapter validation

**Passed on 27 December 2026.** The adapter completed twice on the unmodified [eICU Collaborative Research Database Demo v2.0.1](https://physionet.org/content/eicu-crd-demo/2.0.1/) (Pollard et al., PhysioNet, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)). The published SHA-256 hashes matched all five input tables. No adapter exceptions occurred. The environment used Python 3.12, DuckDB 2.0.1 and pandas 2.2.3.

An initial check against every raw stay flagged a discrepancy. The adapter intentionally excludes rows without age because the target person schema requires year of birth. After accounting for that rule, every expected ICU stay matched its hospital and linked to a patient and hospital visit. The public top-coded age remains eligible. The check fails on an unexpected nonblank age code, a missing eligible stay, a wrong site, broken links or incomplete output. It inspects the databases read-only.

## Reproduce locally

Use only the open demo here. Keep its files, staging directory and all logs outside the checkout. Set DEMO to the directory containing the unmodified gzip files and PhysioNet checksum manifest. Use a new output directory each time.

```bash
set -eu
umask 077
(cd "$DEMO" && grep -E ' (hospital|patient|lab|vitalPeriodic|vitalAperiodic)\.csv\.gz$' SHA256SUMS.txt | sha256sum --check)
python scripts/check_demo.py "$DEMO" "$HOME/harmonifl_private/demo"
```

The wrapper runs `harmonifl harmonize-eicu --eicu-dir "$DEMO" --out "$HOME/harmonifl_private/demo" --min-stays 1`. Its public output is pass/fail. Keep any diagnostics local. This checks import structure and stay linkage only. It does not verify clinical meaning, cohort performance or compatibility with the full credentialed database.
