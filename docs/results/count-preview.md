# How well the count preview reads questions

The [count preview](../count-preview.md) turns a question into the least detailed table that answers it, or asks for clarification. We compared four ways to read the question. All of them run offline on a laptop.

- **Fixed rules.** This is what the preview uses by default. Every word must be known, or it asks.
- **Rules, then rewording.** With `--model`, a language model rewords the questions the rules can't read, and code checks the new wording. We built this last, so it has [its own section](#rules-then-rewording).
- **A language model alone.** Qwen3 with 1.7 or 4 billion parameters writes the answer itself.
- **The same model with checks.** The model only copies out the conditions it finds. Code checks that every number is explained, adds a split by sex or outcome if the model missed it, and works out the table.

**The rules were the safest. The larger model understood a phrase the rules didn't know.**

- The rules gave no wrong table on any of the 264 questions. They read 50 of the 57 our data can answer and asked about the other 7.
- The 4B model alone answered 12 of the 14 unseen questions our data can answer, against 8 for the rules, with no wrong table on that list. All four extra questions use one phrase, such as "death status is 0". On the building list it gave 6 wrong tables.
- With checks, neither model gave a wrong table, but neither read a question that the rules had missed.
- Rules, then rewording, reads more ways of asking than the rules, but it isn't as safe. On 45 new questions it answered 33, against 11 for the rules and 34 for the 4B model alone. On all 779 unseen questions it gave 6 wrong tables, against 2 for the rules and 21 for the model alone.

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

A wrong table is worse than a question back, so the preview uses the rules. The 4B model did read more, so we tried a combination next.

## Rules, then rewording

We built this after the comparison above, for the questions the rules can't read. Qwen3 4B puts such a question into words the rules know, and the rules read the new wording. The researcher sees it and has to confirm it. The idea is known: [Shin et al. (2021)](https://aclanthology.org/2021.emnlp-main.608/) had language models put requests into controlled, English-like wording that a program can read. We add checks that send a question back if its meaning may have changed.

| List | The data can answer | Rules | Qwen3 4B, alone | Rules, then rewording |
|---|---:|---:|---:|---:|
| Published, for building | 43 of 103 | 42, 0 wrong | 41, 6 wrong | 42, 0 wrong |
| Published, the unseen list above | 14 of 161 | 8, 0 wrong | 12, 0 wrong | 14, 0 wrong |
| Practice, for building | 88 of 188 | 7, 0 wrong | 71, 24 wrong | 72, 0 wrong |
| Missing conditions, for building | 0 of 80 | 0 wrong | 2 wrong | 1 wrong |
| **Missing conditions, unseen** | 0 of 80 | 0 wrong | 5 wrong | 2 wrong |
| **From hospital staff, unseen** | 0 of 501 | 1 wrong | 6 wrong | 3 wrong |
| **Paper titles, unseen** | 1 of 138 | 0, 0 wrong | 1, 1 wrong | 1, 0 wrong |
| **New questions, unseen** | 45 of 60 | 11, 1 wrong | 34, 9 wrong | 33, 1 wrong |

The first number in a cell counts the questions that got their answer, with the right or too much detail. The second counts the wrong tables. The [questions page](../questions/README.md) describes the lists.

**Only the last four rows are tests.** We had seen the published lists by then, and an AI assistant wrote the practice and conditions lists while building this. We ran each of the last four lists once, after the code and prompts were committed in `515c385`, and changed neither in between.

**Rewording answers three times as many questions as the rules.** Of the 45 new questions our data can answer, it answered 33 and the rules 11. It sent 11 back, and 6 of those mention a length of time or a hospital stay, so the model never saw them. The assistant that worded these questions had helped build the preview, so people may well ask in ways it handles worse.

**It is less safe than the rules, and safer than the model alone.** These are its 6 wrong tables:

- **Missing conditions (2):** both read "recovered fully" as "survived".
- **Hospital staff (3):** all are about patients who are in hospital now, which our data doesn't record. In two of them the model dropped that condition, as in "How many current patients are there?" The rules gave the third one themselves: "How many patients are there in their 40s?" had already lost the word "current" when it was reworded for the dataset.
- **New questions (1):** the rules read "% of patients 50 and up?" as a count of those patients, without the others to compare with. We fixed this after the scoring, so the scores above still include it. On all eight lists, the fix changes no other answer.

So the rules stay the default, and a researcher who turns the rewording on has to check the new wording.

**Most real questions need facts our data doesn't have.** It can answer none of the 501 questions from hospital staff and 1 of the 138 paper titles. The others need a diagnosis, a treatment, a date, an admission decision or advice.

What stops a wrong table:

- **Time.** The model never sees a question that mentions a length of time or a hospital stay. This and the rule about deaths in the ICU kept 321 of the 501 staff questions away from it.
- **Changed limits and groups.** Code compares both wordings and sends the question back if a number, an age limit or a group changed. `tests/test_reworder.py` tries this on 38,025 pairs of questions, as if the model had swapped one for the other. The code accepts no pair in which the answer is lost.
- **Dropped or swapped conditions.** The model sometimes turned "How many soldiers over 60 died?" into "How many patients over 60 died?" So the model also has to say what kind of words the unknown ones are, and anything other than patients, sex, death, age or counting goes back to the researcher. This is the weakest check. It stopped 6 of 7 wrong rewordings on the building list, 4 of 6 on the unseen one, and neither of the two from hospital staff.

**The model could not judge its own rewording.** On the practice list we asked it whether both versions count the same patients. It approved 7 of 9 wrong ones. A yes or no about the unknown words was too strict: it blocked 26 of 68 good rewordings, such as those for "folks" and "ladies". Naming the kind of word blocked 3 of 68.

## What to try next

- **Give the count query more facts**, such as the diagnosis. Better reading can't help with questions the data can't answer.
- **Score questions that researchers write without seeing the rules.** [count-questions.txt](../count-questions.txt) is the file for them. An AI assistant worded the new questions above, so they can't replace this.

## Limits

- Our data can answer only 14 of the unseen questions, and those reword questions from the building list. They test new wording, not new topics.
- The unseen list is easier for the models. Only 7 of its questions mention time in hospital, and each of those also has another condition the data lacks. On the building list, time in hospital was often the only problem.
- The right answers come from each question's reference query by a rule, not from a researcher.
- Both sources are public, so the models may have seen the questions during training.
- An AI assistant wrote the practice, conditions and new questions. They show weak spots, not how researchers ask.
- In the rewording, the last check depends on the model. If it takes an unknown condition for a word about death or patients, the preview shows a wrong table, and only the researcher can notice it in the new wording.
- We tried two small models with one style of prompt, and only the 4B model for the rewording. A larger model may do better.
- Nobody has tested the preview with hospital data analysts.
- Every answerable question on both lists asks about one group, such as women under 50, so one number would answer it. The query can filter only by minimum age and length of ICU stay, so the preview has to propose a table. A filter for sex, outcome and maximum age would bring 4 cells down to 1.

## Reproduce

The rules need no model:

```bash
python scripts/score_preview.py docs/questions/test.txt
```

The model comparison needs an NVIDIA GPU with 4 GB of memory. We used PyTorch 2.16.0, transformers 5.27.1, bitsandbytes 0.51.0, and the models [Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B/tree/70d244cc86ccca08cf5af4e1e306ecf908b1ad5e) and [Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B/tree/1cfa9a7208912126459214e8b04321603b3df60c), stored in 4 bits.

```bash
pip install -e ".[model]"
python scripts/score_local_model.py docs/questions/test.txt MODEL_FOLDER --replies runs/replies.json
```
