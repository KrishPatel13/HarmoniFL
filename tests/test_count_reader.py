"""The reader must find the least detailed table, and must ask when any part of a question is unknown to it.

Answers use the format explained in docs/count-questions.txt. These are practice questions written
together with the reader, so they show what it is meant to do, not how well it does on new ones.
"""
import pathlib
from itertools import product
from runpy import run_path

import pytest

from harmonifl.diagnoses import DIAGNOSES
from harmonifl.intent import read, suggest
from harmonifl.policy import OUTPUT_KINDS, Policy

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
How many patients under 60 are there by age group? => age 10
How many men under 40 are still alive? => age 40, sex, died
How many patients had sepsis? => with sepsis
How many diabetics are there? => with diabetes
How many women over 80 had a heart attack? => with heart attack, from 81, sex
How many COPD patients under 50 died? => with COPD, age 50, died
How many patients with sepsis stayed in the ICU for at least 3 days? => with sepsis, stay 72
Did more men than women have a stroke? => with stroke, sex
What share of patients with pneumonia died? => with pneumonia, died
What is the mortality of patients diagnosed with heart failure? => with heart failure, died
How likely are septic patients to die? => with sepsis, died
How many men and women over 80 with sepsis died? => with sepsis, from 81, sex, died
How many septic women and how many men died? => sex, died, sepsis
How many cases of sepsis were there among women? => with sepsis, sex
Did more patients over 80 survive or die? => from 81, died
How many men, women over 80 and patients over 80 died? => age 81, sex, died
How many deaths out of all deaths were in patients over 80? => age 81, died
Are patients with sepsis more likely to die? => died, sepsis
Of the patients over 80 with a stroke, how many survived? => with stroke, from 81, died
What share of patients had sepsis? => sepsis
How common is diabetes in men? => sex, diabetes
What is the prevalence of CKD among patients over 80? => from 81, chronic kidney disease
What share of the deaths were in septic patients? => died, sepsis
How many patients have diabetes and how many do not? => diabetes
How many patients are there, and how many have sepsis? => sepsis
How many patients had sepsis or died? => died, sepsis
How many patients without diabetes died? => died, diabetes
Count patients by sex and sepsis status => sex, sepsis
Do patients with sepsis die more often than those without? => died, sepsis
Is mortality higher with pneumonia than without? => died, pneumonia
Is mortality higher in patients over 80? => age 81, died
Is survival lower in women with sepsis than in men with sepsis? => with sepsis, sex, died
How many women who suffered a stroke died? => with stroke, sex, died
How many women had sepsis, and what percentage? => sex, sepsis
Sepsis, men versus women, percent => sex, sepsis
Percent and number of patients with sepsis => sepsis
How many patients over 80 died, and what percentage? => from 81, died
How many patients over 80 died, and what percentage of the total? => age 81, died
Of the men, how many had sepsis and died, and what share? => sex, died, sepsis
"""
ASKS = """
How many epileptic patients died?                   an illness the data doesn't have
How many patients had septic shock?                 narrower than shock
How many patients had severe sepsis?                how bad it was isn't recorded
How many patients had type 2 diabetes?              nor is the type
How many patients have a history of stroke?         only the ICU stay counts
How many patients were admitted with pneumonia?     it may have begun later
How many patients had kidney failure?               acute or chronic?
How many patients had sepsis and pneumonia?         one diagnosis at a time
How many patients had only diabetes?                which other illnesses count?
How many patients died of sepsis?                   a cause of death
How many sepsis deaths were there?                  a cause of death
How many strokes were there?                        events, not patients
How many patients are still in the ICU?             who is there now
How many patients with I50 or above died?           a diagnosis code, not an age
How many patients were admitted in 2015?            a date
How many patients died each year?                   a date
How many patients died within 30 days?              a different outcome
How many patients died in the ICU?                  the data has deaths in hospital
How many patients expired in the ICU?               the data has deaths in hospital
How many patients were deceased in the ICU?         the data has deaths in hospital
How many ICU patients expired there?                the data has deaths in hospital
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
How many patients without epilepsy died?            an exclusion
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
        for extra in ("epileptic", "2015", "excluding", "ventilated", "per ward"):
            for i in range(len(words) + 1):
                changed = " ".join(words[:i] + [extra] + words[i:])
                assert read(changed) is None, changed
        for i in range(len(words) + 1):  # the rules know this word, so they must use it
            changed = " ".join(words[:i] + ["septic"] + words[i:])
            assert read(changed) is None or read(changed).diagnosis == "sepsis", changed


def test_every_diagnosis_can_be_named():
    for key, diagnosis in DIAGNOSES.items():
        assert read(f"How many patients had {diagnosis.label}?").diagnosis == key
    names = dict(sepsis="septicaemia", heart_failure="CHF", heart_attack="an acute MI", copd="chronic obstructive lung disease",
                 coronary_artery_disease="CAD", hypertension="high blood pressure", stroke="a CVA", acute_kidney_injury="AKI",
                 chronic_kidney_disease="chronic renal failure", gastrointestinal_bleeding="a GI bleed")
    for key, name in names.items():
        assert read(f"How many patients had {name}?").diagnosis == key


def group(age=(18, 90), sex=(0, 1), died=(0, 1), ill=(0, 1), hours=(24, 72)):
    """Simulated patients around every age limit below. Each is (age, sex, died, ill, hours in the ICU)."""
    ages = [a for a in (18, 49, 50, 64, 65, 80, 81, 90) if age[0] <= a <= age[1]]
    return frozenset(product(ages, sex, died, ill, hours))


EVERYONE, DEATHS = group(), group(died=(1,))
WHO = {"patients": EVERYONE, "women": group(sex=(1,)), "men": group(sex=(0,)), "patients over 80": group((81, 90)),
       "women under 50": group((18, 49), (1,)), "patients aged 50 to 64": group((50, 64)), "patients with sepsis": group(ill=(1,)),
       "septic women": group(sex=(1,), ill=(1,)), "patients over 80 with sepsis": group((81, 90), ill=(1,)),
       "patients without sepsis": group(ill=(0,)), "patients with an ICU stay of at least 3 days": group(hours=(72,))}
DID = {"died": DEATHS, "had sepsis": group(ill=(1,)), "had no sepsis": group(ill=(0,)), "are over 80": group((81, 90)),
       "were women": group(sex=(1,)), "had sepsis and died": group(died=(1,), ill=(1,)),
       "are over 80 or died": group((81, 90)) | DEATHS, "stayed in the ICU for at least 3 days": group(hours=(72,))}
# Every group of patients the answer needs a number for: a and b are two kinds of patients, and d is what they did.
FRAMES = {
    "How many {a} {d}?": lambda a, b, d: [a & d],
    "Of the {a}, how many {d}?": lambda a, b, d: [a & d],
    "What share of {a} {d}?": lambda a, b, d: [a, a & d],
    "What is the percentage of {a} who {d}?": lambda a, b, d: [a, a & d],
    "How many patients are there, and how many {a} {d}?": lambda a, b, d: [EVERYONE, a & d],
    "How many {a} {d}, and how many patients died?": lambda a, b, d: [a & d, DEATHS],
    "What share of patients are {a}?": lambda a, b, d: [EVERYONE, a],
    "What is the mortality rate of {a}?": lambda a, b, d: [a, a & DEATHS],
    "What share of the deaths were in {a}?": lambda a, b, d: [DEATHS, a & DEATHS],
    "How likely are {a} to die?": lambda a, b, d: [a, a & DEATHS],
    "How many {a} and how many {b} {d}?": lambda a, b, d: [a & d, b & d],
    "Number of {a} and number of {b}": lambda a, b, d: [a, b],
    "What share of {a} {d} compared with {b}?": lambda a, b, d: [a, b, a & d, b & d],
    "Are {a} more likely to die than {b}?": lambda a, b, d: [a, b, a & DEATHS, b & DEATHS],
    "What share of {a} are {b}?": lambda a, b, d: [a, a & b],
    "How many {a} {d}, and what percentage?": lambda a, b, d: [a, a & d],
    "Of the {a}, how many {d}, and what share is that?": lambda a, b, d: [a, a & d],
    "Number of {a}, and percent of the total": lambda a, b, d: [EVERYONE, a],
}


def row(reading, patient):
    """The table row that counts a patient, or None if the table leaves them out."""
    age, sex, died, ill, hours = patient
    if age < reading.min_age or hours < reading.min_hours or (
            reading.diagnosis and "diagnosis" not in reading.splits and not ill):
        return None
    values = dict(age_band=age // (reading.widths or (10,))[0], sex=sex, died=died, diagnosis=ill)
    return tuple(values[split] for split in reading.splits)


def test_no_table_leaves_out_or_mixes_patients_the_answer_needs():
    """Every group in the answer has to be a set of whole rows."""
    questions = {}
    for (a, group_a), (b, group_b), (d, group_d) in product(WHO.items(), WHO.items(), DID.items()):
        for frame, needs in FRAMES.items():
            groups = needs(group_a, group_b, group_d)
            if all(groups) and len(set(groups)) == len(groups):  # "women who are men" makes no sense
                questions[frame.format(a=a, b=b, d=d)] = groups
    answered = 0
    for question, groups in questions.items():
        if reading := read(question):
            answered += 1
            rows = {}
            for patient in EVERYONE:
                rows.setdefault(row(reading, patient), set()).add(patient)
            left_out = rows.pop(None, set())
            for needed in groups:
                assert not needed & left_out, (question, reading)
                assert all(members <= needed or not members & needed for members in rows.values()), (question, reading)
    assert answered > 1000


def test_a_hospital_can_refuse_counts_by_diagnosis():
    policy = Policy(allowed_outputs=[kind for kind in OUTPUT_KINDS if kind != "diagnosis_counts"])
    assert suggest("How many patients had sepsis?", policy) == {"decision": "refuse", "reason": "allowed_outputs"}
    assert suggest("How many patients died?", policy)["decision"] == "preview"


def test_it_says_why_a_diagnosis_question_is_sent_back():
    for question, reason in (("How many patients died of sepsis?", "whether it caused a death"),
                             ("How many patients had severe sepsis?", "Not understood: severe. The data shows only whether"),
                             ("How many patients had sepsis and pneumonia?", "one diagnosis at a time"),
                             ("How many patients had epilepsy?", "Not understood: epilepsy. The data has")):
        assert reason in suggest(question, Policy())["reason"]


def test_the_explanation_names_every_limit():
    plan = suggest("How many women aged 70 or older were in the ICU for at least 3 days?", Policy())
    assert plan["query"]["cohort"]["min_age"] == 70 and plan["query"]["cohort"]["min_icu_hours"] == 72
    assert "aged 70 or older" in plan["reason"] and "at least 72 hours" in plan["reason"]
    plan = suggest("How many men with COPD died?", Policy())
    assert plan["query"]["diagnosis"] == "copd" and "only patients with a recorded diagnosis of COPD" in plan["reason"]
    plan = suggest("What share of men have COPD?", Policy())
    assert plan["query"]["group_by"] == ["sex", "diagnosis"] and "whether COPD was recorded" in plan["reason"]
    assert "Hospitals differ in how much they record" in plan["reason"] and "diagnosis" not in plan["omitted_dimensions"]
    assert "diagnosis" not in suggest("How many men died?", Policy())["query"]
    # Edges at 40 and 65 need 5-year bands, which this hospital doesn't allow.
    assert suggest("How many patients are under 40, 40 to 64, and 65 or older?",
                   Policy(min_age_band_years=10))["decision"] == "clarify"
