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
| Women under 50 who died | Sex, outcome and bands with an edge at 50 | The table is the least detailed one that contains the answer |
| Patients aged 65 or older | One total for patients aged 65 or older | No split is needed |
| Return within 30 days | Clarify | The first-stay count cannot represent the requested event |

## Scope

Fixed rules in `harmonifl/intent.py` read the question, offline. They know the words for age, sex, death in hospital and time in the ICU, numbers in digits or words, and limits such as "under 65", "65 or older", "40 to 64" and "at least 3 days". **Every word must be understood.** If any part is left over, such as a diagnosis, a date or "per hospital", the preview asks for clarification and names the words it didn't know. It never drops a condition to make the rest fit.

- **Where a question splits people, the table gets an edge there.** "Under 43" needs an edge at 43, so the widest band that works is 43 years. "Under 40, 40 to 64, and 65 or older" needs 5-year bands.
- **A share needs everyone it compares.** "How many patients are 65 or older?" counts only those patients. "What share of patients are 65 or older?" also needs the younger ones. "What share of patients stayed in the ICU for at least 3 days?" is sent back, because one table can't hold both the long stays and all stays.
- **Time in hospital is not time in the ICU.** The data has only the second, so a question about the first is sent back. The same holds for deaths in the ICU, because the data records deaths in hospital.

The proposed plan lists the dimensions it omits. The recorded sex grouping combines female and unknown values.

For an explicit list of acceptable age widths, use the widest offered width that satisfies every eligible site. If none qualifies, ask for clarification. For an unspecified width, propose ten years or the widest hospital minimum, whichever is coarser. This default requires confirmation. An exact-age request means single-year categories in the recorded data, subject to source top-coding.

Pass the same existing ledger with `--ledger` if a network uses a custom count ledger. The network preview reports budget and participation refusals. A standalone `--policy` preview knows only that policy and does not reconstruct past spending.

## Let a language model reword the question

The rules don't know every way to say something. With `--model`, a language model on your own computer rewords a question they can't read. The rules then read the new wording. The question isn't sent anywhere.

```bash
pip install -e ".[model]"
harmonifl preview "How many ladies over 75 pulled through?" --network runs/preview/network --model MODEL_FOLDER
```

This needs an NVIDIA GPU with 4 GB of memory, [PyTorch with CUDA](https://pytorch.org/get-started/locally/) and a downloaded chat model. We used [Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B).

**Check the new wording before you confirm.** The plan shows it as `read_as`. The model never chooses the table, and the preview asks you instead in these cases:

- **The question mentions a length of time or a hospital stay.** The model never sees it, because language models mixed up time in hospital with time in the ICU. The rules still read limits on the ICU stay.
- **The new wording changes a number, an age limit, a group or a comparison.** The model can't set an age limit either: "seniors" has no number, so the preview asks.
- **The question is about deaths in the ICU.** The data records deaths in hospital.
- **An unknown word is about something else.** The model also has to say what kind of words the unknown ones are, because it sometimes turned "How many soldiers died?" into "How many patients died?" Anything other than patients, sex, death, age or counting goes back to you.

The last check depends on the model, so it can miss a condition. The [results](results/count-preview.md#rules-then-rewording) show how often.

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

[questions/](questions/README.md) has lists that people wrote for other projects, and lists written to find weak spots. The [results](results/count-preview.md) compare the rules with a language model that runs on a laptop.

## Verification

`python -m pytest -q tests/test_count_reader.py tests/test_minimal_intent.py tests/test_intent.py tests/test_preview_network.py` checks combinations of question phrasing and grouping, ambiguous restrictions, acceptable widths, hospital policies and read-only behavior. It also puts unknown words at every position of each question the preview should understand, and expects it to ask every time. `tests/test_reworder.py` checks that a changed meaning is noticed, using a stand-in for the language model. `tests/test_score_preview.py` checks the scoring rules and that the question file can be read. These are controlled software tests. A study with researchers would still be needed to evaluate whether the proposed detail answers real study questions.
