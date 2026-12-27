# Patients seen at multiple hospitals in the open demo

On 27 December 2026, `harmonifl crosssite-check` returned **19** distinct patients with stays at more than one hospital in the public [eICU Collaborative Research Database Demo v2.0.1](https://physionet.org/content/eicu-crd-demo/2.0.1/) (Pollard et al., PhysioNet, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)).

## Reproduction

Use the unmodified demo download outside the repository. Verify the published checksum first. From an installed checkout, run the following with DEMO set to the demo directory.

```bash
(cd "$DEMO" && grep ' patient.csv.gz$' SHA256SUMS.txt | sha256sum --check)
harmonifl crosssite-check --eicu-dir "$DEMO"
```

We counted each nonblank patient identifier once if it had at least two distinct nonblank hospital identifiers, after trimming surrounding whitespace. Repeated visits within one hospital do not qualify. An independent pass using Python's CSV reader and sets of hospital identifiers matched the DuckDB result. The command prints only the aggregate and suppresses positive counts below 11.

The demo contains cross-site overlap, so it can exercise the accounting code. This count precedes the hospital size, cohort and training filters. It neither gives a patient's maximum number of sites nor establishes overlap in the credentialed study. Before a cross-site composition experiment, an authorized local researcher must repeat the check on the intended data and verify overlap among actual contributing sites. Never infer a privacy multiplier from the number of people.
