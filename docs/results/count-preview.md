# How well the count preview reads questions

The [count preview](../count-preview.md) turns a question into the least detailed table that answers it, or asks for clarification. We compared three ways to read the question. All of them run offline on a laptop.

- **Fixed rules.** This is what the preview uses. Every word must be known, or it asks.
- **A language model alone.** Qwen3 with 1.7 or 4 billion parameters writes the answer itself.
- **The same model with checks.** The model only copies out the conditions it finds. Code checks that every number is explained, adds a split by sex or outcome if the model missed it, and works out the table.

**The rules were the safest. The larger model understood a phrase the rules didn't know.**

- The rules gave no wrong table on any of the 264 questions. They read 50 of the 57 our data can answer and asked about the other 7.
- The 4B model alone answered 12 of the 14 unseen questions our data can answer, against 8 for the rules, with no wrong table on that list. All four extra questions use one phrase, such as "death status is 0". On the building list it gave 6 wrong tables.
- With checks, neither model gave a wrong table, but neither read a question that the rules had missed.

**The tables are small.** The ones the rules propose have 4 cells per hospital on average. The most detailed table the default policy allows has 64.

## Unseen questions

We ran this list once, after the rules and prompts were committed in `2de729d`.

161 questions: 14 the data can answer and 147 it can't.

| Approach | Right detail | Too much detail | Answer lost | Asked instead | Answered anyway |
|---|---:|---:|---:|---:|---:|
| The preview before this change | 0 | 0 | 0 | 14 | 0 |
| Fixed rules | 8 | 0 | 0 | 6 | 0 |
| Qwen3 1.7B, alone | 8 | 2 | 0 | 4 | 2 |
| Qwen3 1.7B, with checks | 8 | 0 | 0 | 6 | 0 |
| Qwen3 4B, alone | 11 | 1 | 0 | 2 | 0 |
| Qwen3 4B, with checks | 7 | 1 | 0 | 6 | 0 |

## Questions used to build the rules and prompts

103 questions: 43 the data can answer and 60 it can't.

| Approach | Right detail | Too much detail | Answer lost | Asked instead | Answered anyway |
|---|---:|---:|---:|---:|---:|
| The preview before this change | 0 | 0 | 0 | 43 | 0 |
| Fixed rules | 42 | 0 | 0 | 1 | 0 |
| Qwen3 1.7B, alone | 37 | 5 | 1 | 0 | 14 |
| Qwen3 1.7B, with checks | 39 | 0 | 0 | 4 | 0 |
| Qwen3 4B, alone | 39 | 2 | 0 | 2 | 6 |
| Qwen3 4B, with checks | 40 | 2 | 0 | 1 | 0 |

**Answer lost** and **answered anyway** are the harmful columns. The researcher gets numbers, but not for the question they asked.

- **The proposed tables hold the exact answer.** For the 50 questions the rules read, we also counted the patients directly on six synthetic hospitals. All 300 counts equal the matching cells of the proposed table, before noise.
- **Time in hospital was the trap.** All 20 questions the models answered anyway on the building list were about time in hospital. The models used time in the ICU instead, or lost the condition, although the prompt says the data has no hospital stay and shows two examples.
- **The rules asked about 6 unseen questions for one reason.** They all use the database code "death status", where 0 means alive and 1 means dead. The 4B model alone answered 4 of them.
- **The checks are too strict and still incomplete.** They need every number explained, so they also stop at "death status is 0". If the model leaves out a condition that has no number in it, they can't tell.
- **The models depend on their examples.** We tried three versions of the examples on the building list. The 1.7B model alone got 30, 37 or 40 of 43 right. We kept the version with the fewest harmful answers over both models.

## What to try next

The preview uses the rules, because a wrong table is worse than a question back. A combination looks promising: rules first, then the 4B model for what the rules can't read. We worked this out afterwards from the same replies. It would answer 54 of the 57 questions and give 6 wrong tables, all about time in hospital, which code could block.

Testing that needs new questions, because we have now seen both lists.

## Limits

- Our data can answer only 14 of the unseen questions, and those reword questions from the building list. They test new wording, not new topics.
- The unseen list is easier for the models. Only 7 of its questions mention time in hospital, and each of those also has another condition the data lacks. On the building list, time in hospital was often the only problem.
- The right answers come from each question's reference query by a rule, not from a researcher.
- Both sources are public, so the models may have seen the questions during training.
- We tried two small models with one style of prompt. A larger model may do better.
- Nobody has tested the preview with hospital data analysts.
- Every answerable question on both lists asks about one group, such as women under 50, so one number would answer it. The query can filter only by minimum age and length of ICU stay, so the preview has to propose a table. A filter for sex, outcome and maximum age would bring 4 cells down to 1.

## Reproduce

The rules need no model:

```bash
python scripts/score_preview.py docs/questions/test.txt
```

The model comparison needs an NVIDIA GPU with 4 GB of memory. We used PyTorch 2.16.0, transformers 5.27.1, bitsandbytes 0.51.0, and the models [Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B/tree/70d244cc86ccca08cf5af4e1e306ecf908b1ad5e) and [Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B/tree/1cfa9a7208912126459214e8b04321603b3df60c), stored in 4 bits.

```bash
pip install transformers bitsandbytes
python scripts/score_local_model.py docs/questions/test.txt MODEL_FOLDER --replies runs/replies.json
```
