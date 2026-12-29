"""Reword a question that the fixed rules can't read, with a language model on this computer.

The model never chooses a table. It puts the question into words the rules know, the rules read that version, and
the researcher sees it before confirming. A question that mentions a length of time goes straight back to the
researcher. So does a question that may ask for something narrower than a diagnosis, such as "severe sepsis", a
rewording that changed a number, an age limit, a group or a diagnosis, and a question with an unknown word that the
model can't place, such as "smokers". Questions never leave this computer, and no patient data is read.
"""
import copy
import re
from functools import cached_property

from .diagnoses import DIAGNOSES
from .intent import ICU, ICU_DEATH, PATIENTS, normalise, parse

# The data has the length of the ICU stay only. The rules read that themselves, so the model never handles time.
TIME = (r"\b(?:minutes?|hours?|days?|nights?|overnight|weeks?|weekends?|months?|stay\w*|hospitali[sz]\w+|length|los|"
        r"longer|during|before|after|within|until|since)\b")
CODE = r"\b(?:status|flag)\b[a-z ]*\b[01]\b"  # "death status is 1" is a code, not an age

PROMPT = f"""A program counts intensive care patients. It understands only these words:
- patients, men, women
- died, survived
- ages with the question's own numbers, such as "under N", "over N", "older than N", "N or older", "N or younger", "aged N to M"
- with or without one of these diagnoses: {", ".join(d.label for d in DIAGNOSES.values())}
- groups: "by sex", "by age", "by death", or "by N-year age bands" if the question gives a width
- "How many", "What share of" and "Compare the number of"

Rewrite the question in those words. Keep its meaning and every condition. Copy age limits word for word, because "over N" and "N or older" are different.
Rates, risks, odds, charts, tables and profiles are fine: ask for the numbers of patients behind them. A death, mortality or fatality rate is the share of patients who died.

The program knows nothing else about a patient. If the question needs anything else, such as another illness, a treatment, a test, a date, a length of time, a place, where patients went afterwards, a job, insurance or family, reply "ask:" and those words. Do the same if it wants an average, a list, a reason or advice, if it counts something other than patients, or if it gives an age group without a number, such as "elderly"."""

# Each example question, and what the model should make of it.
EXAMPLES = [
    ("How many people passed away?", "How many patients died?"),
    ("How many patients with gout are over 60?", "ask: gout"),
    ("How many people with a stroke passed away?", "How many patients with a stroke died?"),
    ("What is the size of the group?", "How many patients are there?"),
    ("How many guys over 70 pulled through?", "How many men over 70 survived?"),
    ("How many patients had a cholesterol over 200?", "ask: cholesterol over 200"),
    ("Chart the lethality by sex", "Compare the number of patients who died by sex."),
    ("How many patients died within a month?", "ask: within a month"),
    ("Are over half of them 45 or older?", "What share of patients are 45 or older?"),
    ("How many older adults died?", "ask: older adults has no number"),
    ("What was the death risk for ladies older than 80?", "What share of women older than 80 died?"),
    ("What is the average age of the men?", "ask: an average"),
    ("How many patients whose death status is 1 are under 40?", "How many patients under 40 died?"),
    ("How many men moved to a nursing home?", "ask: moved to a nursing home"),
    ("Draw a table of ages in 5-year steps", "How many patients are there by 5-year age bands?"),
    ("How many women take iron tablets?", "ask: take iron tablets"),
    ("Show me how the ages are spread", "How many patients are there by age?"),
    ("How many visits were there?", "ask: visits, not patients"),
    ("Do guys with pneumonia pull through less often than guys without it?",
     "Compare the number of men who survived with and without pneumonia."),
    ("Do people under 50 fare better than those 50 and over?",
     "Compare the number of patients who died under 50 and 50 or older."),
    ("How many retired patients survived?", "ask: retired"),
    ("Is death more likely above 75 than in the rest of the group?",
     "Compare the number of patients who died over 75 and 75 or younger."),
]

KIND = """A program counts intensive care patients. It didn't know some words in a question. Say what those words are about.

Choose from this list. Give more than one if you need to, separated by commas:
patients = another word for the patients as a whole, such as people or participants
men, women = another word for them
died, survived = another way to say it, or a code for it
age = about age groups
counting = about numbers, rates, sizes, a majority, comparing or showing them
other = anything else that says which patients to count, such as another illness or how bad one was, a habit, a treatment, a test, a place, where they went afterwards, a job, insurance or family"""

# What an unknown word may be about, and the group that the new wording then has to mention.
KINDS = {"patients": None, "men": "sex", "women": "sex", "died": "died", "survived": "died", "age": None, "counting": None}
KIND_EXAMPLES = [
    ("How many people passed away?", "died"),
    ("How many patients with gout are over 60?", "other"),
    ("How many guys over 70 pulled through?", "men, survived"),
    ("How many men moved to a nursing home?", "other"),
    ("What is the size of the group?", "counting, patients"),
    ("Chart the lethality by sex", "counting, died"),
    ("How many retired patients survived?", "other"),
    ("What was the death risk for ladies older than 80?", "counting, women"),
    ("How many women take iron tablets?", "other"),
    ("Show me how the ages are spread", "counting"),
    ("How many lawyers are over 50?", "other"),
    ("Put the patients into 15-year age slots", "age"),
    ("How many participants lost their life?", "patients, died"),
    ("How many patients with a cough died?", "other"),
    ("How many folks with a stroke made it?", "patients, survived"),
    ("How many men with diabetes use insulin?", "other"),
    ("Are the men in the minority?", "counting"),
    ("How many patients whose death status is 1 are under 40?", "died"),
    ("How many attendees are over 40?", "patients"),
]


def with_unknown_words(question: str) -> str:
    return f"{question}\nWords it doesn't know: {', '.join(parse(question).unknown)}"


def may_reword(question: str) -> bool:
    """Whether the model may try. It would drop or swap these conditions without anyone noticing."""
    return not (re.search(f"{TIME}|{ICU_DEATH}", normalise(question)) or parse(question).narrower)


def keeps(question: str, wording: str) -> bool:
    """Whether the rules can read the wording, and still find every number, age limit, group and diagnosis in it."""
    asked, got, text = parse(question), parse(wording), normalise(question)
    if "died" in got.splits:
        text = re.sub(CODE, " ", text)
        # The data has deaths in hospital, not deaths in the ICU itself.
        if "died" not in asked.splits and re.search(rf"{ICU}(?! (?:{PATIENTS}|cohort))", text):
            return False
    # Extra groups do no harm, unless the question already asks for age bands within one of them.
    same_patients = asked.divides == got.divides or got.divides and "age_band" not in asked.splits
    return bool(got.reading and same_patients and asked.splits <= got.splits and asked.diagnoses == got.diagnoses
                and asked.limits <= got.limits and _ages(asked) == _ages(got)  # the model never sets an age limit
                and set(re.findall(r"\d+", text)) == set(re.findall(r"\d+", normalise(wording))))


def _ages(parsed):
    return {age for limit in parsed.limits for age in limit if age}


class Reworder:
    """Call it with a question. It returns one the rules can read, or None if the researcher should be asked."""

    def __init__(self, folder=None, replies=None):
        self.folder, self.replies = folder, {} if replies is None else replies  # replies so far, by question

    @cached_property
    def model(self):
        return ChatModel(self.folder)  # loaded only when a question needs it

    def __call__(self, question: str) -> str | None:
        if not may_reword(question):
            return None
        if question not in self.replies:
            self.prepare([question])
        wording, reply = self.replies[question]
        kinds = set(re.findall(r"[^,\s]+", reply.lower()))
        # Without the kinds, "How many soldiers died?" can become "How many patients died?"
        placed = kinds and kinds <= set(KINDS) and {KINDS[k] for k in kinds} <= parse(wording).splits | {None}
        if parse(question).unknown and not placed:
            return None
        return wording if keeps(question, wording) else None

    def prepare(self, questions):
        """Get the model's replies to every question it may see. For many questions, this is faster than one at a time."""
        new = [q for q in questions if may_reword(q)]
        wordings = self.model.replies(PROMPT, EXAMPLES, new, 40)
        unsure = [q for q, wording in zip(new, wordings) if keeps(q, wording) and parse(q).unknown]
        kinds = dict(zip(unsure, self.model.replies(
            KIND, [(with_unknown_words(q), kind) for q, kind in KIND_EXAMPLES], map(with_unknown_words, unsure), 16)))
        self.replies.update({q: [wording, kinds.get(q, "")] for q, wording in zip(new, wordings)})


class ChatModel:
    """A downloaded chat model, stored in 4 bits so that one with 4 billion parameters fits in 4 GB."""

    def __init__(self, folder):
        import torch
        try:
            from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
        except ImportError as exc:
            raise RuntimeError('Rewording needs more packages. In the repo folder, run: pip install -e ".[model]"') from exc
        if not torch.cuda.is_available():
            raise RuntimeError("The language model needs an NVIDIA GPU and a PyTorch build with CUDA")
        small = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16)
        self.tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True, trust_remote_code=False)
        self.model = AutoModelForCausalLM.from_pretrained(
            folder, local_files_only=True, trust_remote_code=False, dtype=torch.bfloat16, device_map={"": 0},
            quantization_config=small, use_kernels=False).eval()  # don't download extra compiled code

    def replies(self, system, examples, questions, length, batch=1):
        """One reply per question. Always takes the likeliest word, so a rerun gives the same replies.

        The instructions and examples are the same for every question, so the model reads them once.
        """
        import torch

        questions = list(questions)
        if not questions:
            return []
        messages = [{"role": "system", "content": system}]
        for question, answer in examples:
            messages += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
        rows = [self.tokenizer(self.tokenizer.apply_chat_template(
            [*messages, {"role": "user", "content": q}], tokenize=False, add_generation_prompt=True,
            enable_thinking=False), add_special_tokens=False).input_ids for q in [*questions, "A", "B"]]
        shared = next(i for i, column in enumerate(zip(*rows)) if len(set(column)) > 1)  # A and B always differ
        rows, out = rows[:-2], []
        with torch.inference_mode():
            read = self.model(torch.tensor([rows[0][:shared]], device="cuda"), logits_to_keep=1).past_key_values
            for i in range(0, len(rows), batch):
                part = rows[i:i + batch]
                gaps = [max(map(len, part)) - len(row) for row in part]  # shorter questions get a gap the model skips
                tokens = [row[:shared] + [self.tokenizer.pad_token_id] * gap + row[shared:] for row, gap in zip(part, gaps)]
                seen = [[1] * shared + [0] * gap + [1] * (len(row) - shared) for row, gap in zip(part, gaps)]
                cache = copy.deepcopy(read)
                cache.batch_repeat_interleave(len(part))
                reply = self.model.generate(
                    torch.tensor(tokens, device="cuda"), attention_mask=torch.tensor(seen, device="cuda"),
                    past_key_values=cache, max_new_tokens=length, do_sample=False, temperature=None, top_p=None, top_k=None)
                out += self.tokenizer.batch_decode(reply[:, len(tokens[0]):], skip_special_tokens=True)
        return [text.strip() for text in out]
