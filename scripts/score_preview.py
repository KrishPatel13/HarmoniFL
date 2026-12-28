"""Score the count preview against questions whose right answers a person wrote down.

    python scripts/score_preview.py docs/count-questions.txt

The question file explains how to write an answer. docs/count-preview.md explains the results.
No patient data is read.
"""
import argparse
import pathlib
import re
import sys
from collections import Counter
from dataclasses import dataclass, replace
from itertools import product

from harmonifl.cohort import CohortSpec
from harmonifl.diagnoses import DIAGNOSES
from harmonifl.intent import suggest
from harmonifl.policy import Policy

PART = re.compile(r"total|sex|died|age(?: (\d+))?|from (\d+)|stay (\d+)")
SPLITS = {"age", "sex", "died"}
NAMES = {d.label.lower(): d.key for d in DIAGNOSES.values()}
ANSWERABLE = ("right detail", "more detail than needed", "answer lost", "asked instead")
UNANSWERABLE = ("asked", "answered anyway")


@dataclass(frozen=True)
class Table:
    """What a count shows: its splits, the width of its age bands and who is counted."""
    splits: frozenset = frozenset()
    width: int | None = None  # None without an age split, or if the question leaves the width open
    min_age: int = CohortSpec.min_age
    min_hours: int = CohortSpec.min_icu_hours
    diagnosis: str | None = None  # only patients with it, unless the splits put them next to everyone else

    def __str__(self):
        name = DIAGNOSES[self.diagnosis].label if self.diagnosis else None
        parts = [f"with {name}"] if name and "diagnosis" not in self.splits else []
        parts += [f"from {self.min_age}"] if self.min_age != CohortSpec.min_age else []
        parts += [f"stay {self.min_hours}"] if self.min_hours != CohortSpec.min_icu_hours else []
        parts += [f"age {self.width}" if self.width else "age"] if "age" in self.splits else []
        parts += sorted(self.splits - {"age", "diagnosis"}, reverse=True)
        return ", ".join(parts + ([name] if "diagnosis" in self.splits else [])) or "total"


def parse_answer(text, policy):
    """'with sepsis, from 65, age 20, died' -> Table. 'ask' -> None."""
    parts = [" ".join(part.lower().split()) for part in text.split(",")]
    if parts == ["ask"]:
        return None
    found = {}
    for part in parts:
        match, diagnosis = PART.fullmatch(part), NAMES.get(part.removeprefix("with "))
        name = "diagnosis" if diagnosis else part.split(" ")[0]
        if not (match or diagnosis) or name in found:
            raise ValueError(f"can't read the answer '{text.strip()}'. Use total, sex, died, age 20, from 65, stay 48, "
                             f"sepsis or with sepsis, joined by commas, or ask. The diagnoses are {', '.join(NAMES)}. "
                             "An answer can have one of them")
        found[name] = diagnosis or (int(match[match.lastindex]) if match.lastindex else None)
    splits, width = SPLITS & found.keys(), found.get("age")
    if found.get("diagnosis") and not any(part.startswith("with ") for part in parts):
        splits.add("diagnosis")
    if "total" in found and splits:
        raise ValueError("total means no split, so it can't be joined with age, sex, died or a diagnosis without 'with'")
    if width is not None and not policy.min_age_band_years <= width <= 120:
        raise ValueError(f"age bands can be {policy.min_age_band_years} to 120 years wide. "
                         "If the question needs narrower ones, the answer is ask")
    return Table(frozenset(splits), width, found.get("from", Table.min_age), found.get("stay", Table.min_hours),
                 found.get("diagnosis"))


def read_questions(path, policy):
    """[(line number, question, answer)]. Every problem in the file is reported at once."""
    questions, problems, seen = [], [], {}
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        question, arrow, answer = line.rpartition("=>")
        question = " ".join(question.split())
        try:
            if not arrow or not question:
                raise ValueError("expected: question => answer")
            first = seen.setdefault(question.lower().rstrip("?. "), number)
            if first != number:
                raise ValueError(f"same question as line {first}")
            questions.append((number, question, parse_answer(answer, policy)))
        except ValueError as exc:
            problems.append(f"line {number}: {exc}")
    if problems:
        raise ValueError("\n".join(problems))
    return questions


def proposed(plan):
    """A preview's plan in the same form as a written answer."""
    if plan["decision"] != "preview":
        return None
    query, cohort = plan["query"], plan["query"]["cohort"]
    splits = frozenset("age" if split == "age_band" else split for split in query["group_by"])
    return Table(splits, query["age_band_years"] if "age" in splits else None,
                 cohort["min_age"], cohort["min_icu_hours"], query.get("diagnosis"))


def row(table, age, ill):
    """The row a patient is counted in, or None if the table leaves them out. `ill`: do they have the diagnosis?"""
    compared = "diagnosis" in table.splits
    if age < table.min_age or table.diagnosis and not compared and not ill:
        return None
    return age // table.width if "age" in table.splits else 0, ill if compared else None


def adds_up(got, wanted):
    """Can the wanted table be worked out by adding up cells of the one we got?"""
    if (got.min_hours != wanted.min_hours or wanted.splits - got.splits - {"age"}
            or wanted.diagnosis not in (None, got.diagnosis)):
        return False
    rows = {}
    for age, ill in product(range(121), (True, False)):
        rows.setdefault(row(got, age, ill), set()).add(row(wanted, age, ill))
    # Nobody the question asks about may be left out, and no row may mix groups it keeps apart.
    return rows.pop(None, {None}) == {None} and all(len(groups) == 1 for groups in rows.values())


def judge(wanted, got):
    """Compare a proposed table with the written one. None stands for asking back."""
    if wanted is None:
        return "asked" if got is None else "answered anyway"
    if got is None:
        return "asked instead"
    if "age" in wanted.splits and wanted.width is None:  # any width will do, but there must be one
        if "age" not in got.splits:
            return "answer lost"
        wanted = replace(wanted, width=got.width)
    if not adds_up(got, wanted):
        return "answer lost"
    return "right detail" if adds_up(wanted, got) else "more detail than needed"


def most_detail(wanted, policy):
    """The most detailed table the policy allows. A table can have one diagnosis, so it gets the one that is needed."""
    diagnosis = wanted.diagnosis if wanted else None
    splits = SPLITS | {"diagnosis"} if diagnosis else SPLITS
    return Table(frozenset(splits), policy.min_age_band_years, diagnosis=diagnosis)


def report(questions, policy, preview=suggest):
    got = [proposed(preview(question, policy)) for _, question, _ in questions]
    verdicts = [judge(wanted, table) for (_, _, wanted), table in zip(questions, got)]
    counts = Counter(verdicts), Counter(judge(wanted, most_detail(wanted, policy)) for _, _, wanted in questions)
    asks = sum(wanted is None for _, _, wanted in questions)
    lines = [f"{len(questions)} questions: {len(questions) - asks} the data can answer, {asks} it can't",
             "", f"{'':28}{'preview':>9}{'most detail':>13}"]
    for title, names in (("The data can answer", ANSWERABLE), ("The right response is to ask", UNANSWERABLE)):
        lines += [title] + [f"  {name:26}{counts[0][name]:>9}{counts[1][name]:>13}" for name in names]
    misses = [(q, table, verdict) for q, table, verdict in zip(questions, got, verdicts)
              if verdict not in ("right detail", "asked")]
    if misses:
        lines += ["", "Where the preview differs from the written answer"]
    for (number, question, wanted), table, verdict in misses:
        lines += [f"  line {number}: {question}",
                  f"    wanted '{wanted or 'ask'}', " + (f"proposed '{table}' ({verdict})" if table else verdict)]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("questions", type=pathlib.Path, help="text file with one 'question => answer' per line")
    policy = Policy()
    try:
        questions = read_questions(parser.parse_args().questions, policy)
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
    if not questions:
        sys.exit("No questions yet. The notes at the top of the file explain how to add them.")
    print(report(questions, policy))


if __name__ == "__main__":
    main()
