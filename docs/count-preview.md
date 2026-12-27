# Choosing the least detailed count

A preview proposes a count of patients in the default first-stay cohort. It never opens a patient database, charges a release, or submits a query. A researcher must confirm the cohort, sites and grouping before requesting a count. The structured query must enforce policy and budget again at execution.

## Try a synthetic example

```bash
harmonifl build-synthetic --small --out runs/preview
harmonifl policy init --network runs/preview/network
harmonifl preview "How many patients are in the ICU cohort?" --network runs/preview/network
harmonifl preview "Count patients by 5 or 20-year age bands and sex" --network runs/preview/network
harmonifl preview "Count patients by exact age" --network runs/preview/network
harmonifl preview "Count patients who returned within 30 days" --network runs/preview/network
```

| Request | Expected with default policies | Reason |
|---|---|---|
| Cohort size | One total | No attribute needed |
| Two acceptable widths and sex | 20-year bands and sex | Both widths suffice, so choose the coarser one |
| Exact age | Clarify | The default policy requires at least five years |
| Return within 30 days | Clarify | The first-stay count cannot represent the requested event |

## Scope

The offline TF-IDF matcher scores each named attribute independently. A restricted grammar must agree with it. The grammar accepts count questions, age, recorded sex and mortality groupings, and their conjunctions. Unsupported filters, repeated dimensions and unrecognized terms trigger clarification. The proposed plan lists the dimensions it omits. The recorded sex grouping combines female and unknown values.

For an explicit list of acceptable age widths, use the widest offered width that satisfies every eligible site. If none qualifies, ask for clarification. For an unspecified width, propose ten years or the widest hospital minimum, whichever is coarser. This default requires confirmation. An exact-age request means single-year categories in the recorded data, subject to source top-coding.

Pass the same existing ledger with `--ledger` if a network uses a custom count ledger. The network preview reports budget and participation refusals. A standalone `--policy` preview knows only that policy and does not reconstruct past spending.

## Verification

`python -m pytest -q tests/test_minimal_intent.py tests/test_intent.py tests/test_preview_network.py` checks combinations of question phrasing and grouping, ambiguous restrictions, acceptable widths, hospital policies and read-only behavior. These are controlled software tests. A study with researchers would still be needed to evaluate whether the proposed detail answers real study questions.
