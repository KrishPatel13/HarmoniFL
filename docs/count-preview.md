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

The offline TF-IDF matcher scores each named attribute independently. A restricted grammar must agree with it. The matcher agrees with every attribute name the grammar accepts, so today the grammar alone decides the result. The grammar accepts count questions, age, recorded sex and mortality groupings, and their conjunctions. Unsupported filters, repeated dimensions and unrecognized terms trigger clarification. The proposed plan lists the dimensions it omits. The recorded sex grouping combines female and unknown values.

For an explicit list of acceptable age widths, use the widest offered width that satisfies every eligible site. If none qualifies, ask for clarification. For an unspecified width, propose ten years or the widest hospital minimum, whichever is coarser. This default requires confirmation. An exact-age request means single-year categories in the recorded data, subject to source top-coding.

Pass the same existing ledger with `--ledger` if a network uses a custom count ledger. The network preview reports budget and participation refusals. A standalone `--policy` preview knows only that policy and does not reconstruct past spending.

## Score it on written questions

[count-questions.txt](count-questions.txt) is for questions a person writes, each with the least detailed table that would still answer it. The notes at the top of the file explain the format. To compare the preview with the written answers:

```bash
python scripts/score_preview.py docs/count-questions.txt
```

| Result | Meaning |
|---|---|
| Right detail | The preview proposed the written answer |
| More detail than needed | The answer can be worked out from the proposed table, but the table has extra splits, narrower age bands or more patients than the question needs |
| Answer lost | The table lacks a split or limit the question needs, leaves out patients it asks about, or has an age band that mixes groups it keeps apart |
| Asked instead | The data can answer the question, but the preview asked for clarification |
| Answered anyway | The preview proposed a count where the right response was to ask |

The `most detail` column shows the same scores for always proposing the most detailed table the default policy allows: 5-year age bands, sex and outcome.

Write the questions before changing the preview, and don't use them to build it. Otherwise the score shows only how well it fits this list. The written answers are one person's judgement, so have a second person answer the same questions before relying on the score.

## Verification

`python -m pytest -q tests/test_minimal_intent.py tests/test_intent.py tests/test_preview_network.py` checks combinations of question phrasing and grouping, ambiguous restrictions, acceptable widths, hospital policies and read-only behavior. `tests/test_score_preview.py` checks the scoring rules and that the question file can be read. These are controlled software tests. A study with researchers would still be needed to evaluate whether the proposed detail answers real study questions.
