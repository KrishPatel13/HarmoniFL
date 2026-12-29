"""Compare the fixed rules with a language model that runs on this computer.

    python scripts/score_local_model.py docs/questions/build.txt MODEL_FOLDER --replies runs/replies.json

The model is used in two ways. Alone, it writes the answer itself. With checks, it only copies out
what the question mentions: the rules in harmonifl/intent.py work out the table, and anything left
unexplained leads to asking. Replies are saved and reused, so scoring again needs no model.
Needs an NVIDIA GPU and `pip install transformers bitsandbytes`. The model is stored in 4 bits, so
one with 4 billion parameters fits in 4 GB. No patient data is read.
"""
import argparse
import copy
import json
import pathlib
import re
from collections import Counter
from dataclasses import replace
from runpy import run_path

from harmonifl.intent import DEATH, ICU, ICU_DEATH, SEX, normalise, suggest
from harmonifl.policy import Policy

_score = run_path(str(pathlib.Path(__file__).with_name("score_preview.py")))
judge, parse_answer, proposed, read_questions = (
    _score[name] for name in ("judge", "parse_answer", "proposed", "read_questions"))

ALONE = """You turn a question about intensive care patients into the least detailed table of counts that answers it.

The data can only show the number of adults whose first ICU stay lasted at least 24 hours. It knows each patient's age, sex, whether they died in hospital, and the length of the ICU stay. It has nothing else: no diagnoses, drugs, tests, procedures, dates, length of the hospital stay, admission details, insurance, ethnicity or marital status. It can't give averages, lists or single patients.

Reply with one line and nothing else. Use these parts, joined with commas:
total = one overall number, with no split
sex = split by sex. Use it when the question is about men or women.
died = split by whether the patient died in hospital. Use it when the question is about deaths or survival.
age N = split by age, with an edge at N. Use it for patients under N, or for bands of N years.
age = split by age, when no width is given
from N = only patients aged N or older
stay N = only ICU stays of at least N hours
ask = the data can't answer the question, or the question is unclear"""

COPY = """You read questions about intensive care patients. Copy out what the question asks for, as JSON on one line. Don't calculate anything and don't answer the question.

"count": true if it asks how many patients there are, or for a rate, a share or a comparison of patient numbers. false if it asks for an average, a maximum, a list, a reason or one patient.
"split": "sex" if it mentions men, women or sex. "death" if it mentions death or survival. "age" if it asks for numbers by age.
"age": every age limit, in the question's own words.
"icu_time": the limit on time in the ICU, in the question's own words. Time in hospital is not time in the ICU: put it in "other".
"other": every other condition, in the question's own words, such as an illness, drug, test, procedure, date, time in hospital, type of admission, insurance, ethnicity or marital status."""


def copied(count=True, split=(), age=(), icu_time=None, other=()):
    return json.dumps(dict(count=count, split=list(split), age=list(age), icu_time=icu_time, other=list(other)))


# Each example question, the answer the model alone should give, and what it should copy out.
EXAMPLES = [
    ("How many patients died?", "died", copied(split=["death"])),
    ("How many patients aged 65 or older died?", "from 65, died", copied(split=["death"], age=["65 or older"])),
    ("Do more men than women die in hospital?", "sex, died", copied(split=["sex", "death"])),
    ("How many patients are under 65, and how many are 65 or older?", "age 65", copied(age=["under 65", "65 or older"])),
    ("How many patients had sepsis?", "ask", copied(other=["had sepsis"])),
    ("How many women are younger than 50?", "age 50, sex", copied(split=["sex"], age=["younger than 50"])),
    ("How many men under 40 are still alive?", "age 40, sex, died", copied(split=["sex", "death"], age=["under 40"])),
    ("What is the average age of the patients?", "ask", copied(count=False)),
    ("How many patients are there?", "total", copied()),
    ("How many patients spent at least two days in the ICU?", "stay 48", copied(icu_time="at least two days")),
    ("How many men were in hospital for over a week?", "ask", copied(split=["sex"], other=["in hospital for over a week"])),
    ("How many patients under 60 stayed in hospital for more than 5 days?", "ask",
     copied(age=["under 60"], other=["stayed in hospital for more than 5 days"])),
    ("Show the patients by age group.", "age", copied(split=["age"])),
    ("How many married patients were admitted in 2015?", "ask", copied(other=["married", "admitted in 2015"])),
]


PART = r"\b(?:ask|total|sex|died|(?:from|stay) \d+|age(?: \d+)?)\b"
HARMLESS = {"male", "males", "female", "females", "men", "women", "alive", "dead", "survived", "hours", "years"}


def from_line(reply, policy):
    """The table the model wrote, or None if it asked or named something the data doesn't have."""
    first = reply.strip().partition("\n")[0].lower()
    if set(re.findall(r"[a-z0-9]+", re.sub(PART, " ", first))) - HARMLESS:  # "sex male" is fine, "age 58, abscess" isn't
        return None
    parts = list(dict.fromkeys(re.findall(PART, first)))
    try:
        table = parse_answer(", ".join([p for p in parts if p != "total"] or parts), policy)
    except ValueError:
        return None
    return replace(table, width=10) if table and "age" in table.splits and table.width is None else table


def from_copy(question, reply, policy):
    """The table for what the model copied out, or None. Code does the checks and the arithmetic."""
    try:
        found = json.loads(reply[reply.index("{"):reply.rindex("}") + 1])
        ages, split, icu_time = [str(a) for a in found["age"]], set(found["split"]), found["icu_time"] or ""
        count, other = found["count"], found["other"]
    except (ValueError, KeyError, TypeError):
        return None
    asked, limits = normalise(question), normalise(" ".join([*ages, str(icu_time)]))
    split |= {name for name, words in (("sex", SEX), ("death", DEATH)) if re.search(words, asked)}  # if the model missed it
    if (count is not True or other or split - {"sex", "death", "age"}
            or set(re.findall(r"\d+", asked)) != set(re.findall(r"\d+", limits))  # every number is explained
            or icu_time and not re.search(ICU, asked) or re.search(ICU_DEATH, asked)):
        return None
    text = "number of patients " + " and ".join(ages) + (f" in the icu for {icu_time}" if icu_time else "")
    by = [{"sex": "by sex", "death": "by mortality", "age": "by age"}[s] for s in sorted(split) if s != "age" or not ages]
    return proposed(suggest(" ".join([text, *by]), policy))


def ask_model(folder, questions, batch):
    """{"alone": [...], "copy": [...]}. Always takes the likeliest word, so a rerun gives the same replies.

    The instructions and examples are the same for every question, so the model reads them once.
    """
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    tokenizer = AutoTokenizer.from_pretrained(folder)
    small = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16)
    model = AutoModelForCausalLM.from_pretrained(
        folder, dtype=torch.bfloat16, device_map={"": 0}, quantization_config=small,
        use_kernels=False).eval()  # don't download extra compiled code
    replies = {}
    for mode, system, column, length in (("alone", ALONE, 1, 16), ("copy", COPY, 2, 110)):
        messages = [{"role": "system", "content": system}]
        for example in EXAMPLES:
            messages += [{"role": "user", "content": example[0]}, {"role": "assistant", "content": example[column]}]
        rows = [tokenizer(tokenizer.apply_chat_template(
            [*messages, {"role": "user", "content": q}], tokenize=False, add_generation_prompt=True,
            enable_thinking=False), add_special_tokens=False).input_ids for q in questions]
        shared = next(i for i, column in enumerate(zip(*rows)) if len(set(column)) > 1)
        replies[mode] = []
        with torch.inference_mode():
            read = model(torch.tensor([rows[0][:shared]], device="cuda"), logits_to_keep=1).past_key_values
            for i in range(0, len(rows), batch):
                part = rows[i:i + batch]
                gaps = [max(map(len, part)) - len(row) for row in part]  # shorter questions get a gap the model skips
                tokens = [row[:shared] + [tokenizer.pad_token_id] * gap + row[shared:] for row, gap in zip(part, gaps)]
                seen = [[1] * shared + [0] * gap + [1] * (len(row) - shared) for row, gap in zip(part, gaps)]
                cache = copy.deepcopy(read)
                cache.batch_repeat_interleave(len(part))
                out = model.generate(torch.tensor(tokens, device="cuda"), attention_mask=torch.tensor(seen, device="cuda"),
                                     past_key_values=cache, max_new_tokens=length, do_sample=False,
                                     temperature=None, top_p=None, top_k=None)
                replies[mode] += tokenizer.batch_decode(out[:, len(tokens[0]):], skip_special_tokens=True)
    return replies


def compare(questions, replies, policy):
    """A results table, then every question on which some approach gave a wrong table."""
    rules = [proposed(suggest(q, policy)) for _, q, _ in questions]
    alone = [from_line(r, policy) for r in replies["alone"]]
    checked = [from_copy(q, r, policy) for (_, q, _), r in zip(questions, replies["copy"])]
    approaches = {"Rules": rules, "Model alone": alone, "Model with checks": checked,
                  "Rules, then model with checks": [a or b for a, b in zip(rules, checked)]}
    can = sum(wanted is not None for _, _, wanted in questions)
    lines = [f"{len(questions)} questions: {can} the data can answer, {len(questions) - can} it can't", "",
             "| Approach | Right detail | Too much detail | Answer lost | Asked instead | Answered anyway |",
             "|---|---:|---:|---:|---:|---:|"]
    wrong = []
    for name, tables in approaches.items():
        verdicts = [judge(wanted, got) for (_, _, wanted), got in zip(questions, tables)]
        n = Counter(verdicts)
        lines.append(f"| {name} | {n['right detail']} | {n['more detail than needed']} | {n['answer lost']} | "
                     f"{n['asked instead']} | {n['answered anyway']} |")
        wrong += [f"{name}, line {number}: {q} (wanted '{wanted or 'ask'}', got '{got}')"
                  for (number, q, wanted), got, v in zip(questions, tables, verdicts) if v in ("answer lost", "answered anyway")]
    return "\n".join(lines + ["", "Wrong tables", *(wrong or ["none"])])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("questions", type=pathlib.Path)
    parser.add_argument("model", type=pathlib.Path, help="folder with a downloaded chat model")
    parser.add_argument("--replies", type=pathlib.Path, required=True, help="where to keep the model's replies")
    parser.add_argument("--batch", type=int, default=4, help="questions to read at once")
    a = parser.parse_args()
    questions = read_questions(a.questions, Policy())
    if not a.replies.exists():
        replies = ask_model(a.model, [q for _, q, _ in questions], a.batch)
        a.replies.write_text(json.dumps(replies, indent=0), encoding="utf-8")
    print(compare(questions, json.loads(a.replies.read_text(encoding="utf-8")), Policy()))


if __name__ == "__main__":
    main()
