"""The reader must find the least detailed table, and must ask when any part of a question is unknown to it.

Answers use the format explained in docs/count-questions.txt. These are practice questions written
together with the reader, so they show what it is meant to do, not how well it does on new ones.
"""
import pathlib
from runpy import run_path

import pytest

from harmonifl.intent import read, suggest
from harmonifl.policy import Policy

_script = run_path(str(pathlib.Path(__file__).resolve().parents[1] / "scripts/score_preview.py"))
judge, parse_answer, proposed = (_script[name] for name in ("judge", "parse_answer", "proposed"))

READS = """
How many patients are there? => total
How many of our patients are 18 or older? => total
How many women and how many men are there? => sex
What percentage of patients survived? => died
Count patients who died => died
How many patients did not die? => died
How many patients were discharged alive? => died
What is the in-hospital mortality rate for men? => sex, died
Which sex has more deaths? => sex, died
Count patients by sex by age => age, sex
Number of patients per decade of age => age 10
Count patients by 5-year age groups over 60 => from 61, age 5
Count patients under 65 by 10-year age bands => age 5
How many patients are younger than sixty-five? => age 65
How many female patients are 43 yrs or younger? => age 44, sex
How many patients are older than 65? => from 66
How many patients aged 65 or older died? => from 65, died
What % of patients aged >= 65 died? => from 65, died
How many patients aged \u2264 64 survived? => age 65, died
How many men over 65 and how many women over 65 died? => from 66, sex, died
How many patients aged 70+ survived? => from 70, died
How many adults aged 18 to 39 survived? => age 40, died
How many patients are over 65 and under 80? => from 66, age 80
How many patients are between 40 and 64 years old? => from 40, age 65
What is the survival rate for patients aged 75-89? => from 75, age 90, died
How many patients are in their seventies? => from 70, age 80
How many patients are under 65, and how many are 65 or older? => age 65
How many patients are under 40, 40 to 64, and 65 or older? => age 5
What is the mortality rate of patients 65 or older versus under 65? => age 65, died
What share of patients are 65 or older? => age 65
What share of patients aged 65 or older are women? => from 65, sex
What percentage of ICU patients over 80 died? => from 81, died
What proportion of deaths were in people over 80? => age 81, died
How many patients stayed in the ICU for more than three days? => stay 72
How many patients had a first ICU stay of at least 48 hours and died? => stay 48, died
How many women spent at least one week in the ICU? => stay 168, sex
How many patients are no older than 45? => age 46
How many men are not over 65? => age 66, sex
How many patients no younger than 70 died? => from 70, died
What share of patients not younger than 70 died? => from 70, died
How many patients are not under 40? => from 40
How many 65-plus patients died? => from 65, died
How many under-40s died? => age 40, died
What is the mortality rate of the over-75s? => from 76, died
% of patients 50 and up? => age 50
What share of patients over 65? => age 66
What proportion of patients aged 40 to 64? => age 5
What share of women over 80 are there? => age 81, sex
What share of women over 80 died? => from 81, sex, died
What share of patients over 80 are women? => from 81, sex
What share of patients who stayed in the ICU for at least 3 days died? => stay 72, died
What share of patients who spent at least 3 days in the ICU died? => stay 72, died
What share of patients with an ICU stay of at least 3 days died? => stay 72, died
What share of patients whose ICU stay lasted at least 3 days died? => stay 72, died
Of the women who were in the ICU for over one week, what percentage survived? => stay 168, sex, died
Do more men than women stay in the ICU for at least 3 days? => stay 72, sex
"""
ASKS = """
How many diabetic patients died?                    an illness
How many patients with I50 or above died?           a diagnosis code, not an age
How many patients were admitted in 2015?            a date
How many patients died each year?                   a date
How many patients died within 30 days?              a different outcome
How many patients died in the ICU?                  the data has deaths in hospital
How many deaths were there in the ICU?              the data has deaths in hospital
How many patients stayed in hospital over 3 days?   the data has time in the ICU
How many patients stayed more than 48 hours?        in the ICU or in hospital?
How many patients per hospital died?                hospitals are not a split
How many patients are there per ICU?                units are not a split
How many ICU stays were longer than 48 hours?       the count is of patients
Which patients died?                                a list
What is the average age of patients who died?       an average
Which patients are most likely to die?              a prediction
How many old patients died?                         how old?
How many patients are at or above 65?               a wording the rules don't know
How many 65 year old patients died?                 a single year of age
How many patients are under 18?                     not in the cohort
How many patients are 95 or older?                  recorded as 90
How many patients aged between 80 and 60 died?      an impossible range
How many patients died by sex or age?               one or both?
How many patients by decade in 5-year age bands?    which width?
How many patients spent over 2 days or over 5 days in the ICU?  which limit?
Did more than 50 patients die?                      50 patients, not 50 years
How many patients without diabetes died?            an exclusion
How many of 100 patients died?                      an unexplained number
How many patients died, and of what?                a cause of death
How many patients had no surgery?                   a treatment
What percentage of patients are there?              a share of whom?
What share of patients stayed in the ICU for at least 3 days?  needs the shorter stays too
What fraction of women spent at least 3 days in the ICU?  needs the shorter stays too
How often do women stay in the ICU for at least 3 days?  needs the shorter stays too
How common is it for women to stay in the ICU for at least 3 days?  needs the shorter stays too
What proportion of patients who died stayed in the ICU for at least 3 days?  needs the shorter stays too
What share of patients who stayed in the ICU for at least 3 days?  a share of whom?
Are men more likely than women to stay in the ICU for at least 3 days?  needs the shorter stays too
"""


@pytest.mark.parametrize("line", READS.strip().splitlines())
def test_reads_the_least_detailed_table(line):
    question, answer = line.split(" => ")
    assert judge(parse_answer(answer, Policy()), proposed(suggest(question, Policy()))) == "right detail"


@pytest.mark.parametrize("line", ASKS.strip().splitlines())
def test_asks_when_the_data_cannot_show_it(line):
    question = line.split("?")[0] + "?"
    assert read(question) is None and suggest(question, Policy())["decision"] == "clarify"


def test_an_unknown_word_anywhere_is_never_dropped():
    for line in READS.strip().splitlines():
        words = line.split(" => ")[0].split()
        assert read(" ".join(words))
        for extra in ("diabetic", "2015", "without", "ventilated", "per ward"):
            for i in range(len(words) + 1):
                changed = " ".join(words[:i] + [extra] + words[i:])
                assert read(changed) is None, changed


def test_the_explanation_names_every_limit():
    plan = suggest("How many women aged 70 or older were in the ICU for at least 3 days?", Policy())
    assert plan["query"]["cohort"]["min_age"] == 70 and plan["query"]["cohort"]["min_icu_hours"] == 72
    assert "aged 70 or older" in plan["reason"] and "at least 72 hours" in plan["reason"]
    # Edges at 40 and 65 need 5-year bands, which this hospital doesn't allow.
    assert suggest("How many patients are under 40, 40 to 64, and 65 or older?",
                   Policy(min_age_band_years=10))["decision"] == "clarify"
