"""The published questions get their answers from reference queries, and the model's words are checked by code."""
import pathlib
from runpy import run_path

import pytest

from harmonifl import reworder
from harmonifl.policy import Policy

ROOT = pathlib.Path(__file__).resolve().parents[1]
_draw = run_path(str(ROOT / "scripts/published_questions.py"))
_model = run_path(str(ROOT / "scripts/score_local_model.py"))
answer, kind, copied, from_copy, from_line = _draw["answer"], _draw["kind"], *(
    _model[name] for name in ("copied", "from_copy", "from_line"))
COUNT = 'SELECT COUNT ( DISTINCT DEMOGRAPHIC."SUBJECT_ID" ) FROM DEMOGRAPHIC WHERE DEMOGRAPHIC.'
JOIN = COUNT.replace(" WHERE DEMOGRAPHIC.", " INNER JOIN DIAGNOSES on DEMOGRAPHIC.HADM_ID = DIAGNOSES.HADM_ID WHERE ")


@pytest.mark.parametrize("where,wanted,why", [
    ('"GENDER" = "F" AND DEMOGRAPHIC."AGE" < "43"', "age 43, sex", None),
    ('"EXPIRE_FLAG" = "1"', "died", None),
    ('"AGE" < "43" AND DEMOGRAPHIC."DAYS_STAY" > "6"', "ask", "hospital stay"),
    ('"AGE" >= "43"', "ask", None),             # a comparison the rule doesn't know is left out, not guessed
    ('"INSURANCE" = "Private"', "ask", "other patient details"),
    ('"NAME" = "Somebody"', "ask", None),       # about one patient, so it is left out
])
def test_answers_follow_from_the_reference_query(where, wanted, why):
    assert answer(COUNT + where) == wanted and kind(COUNT + where) == why


@pytest.mark.parametrize("sql,only", [
    (JOIN + 'DIAGNOSES."ICD9_CODE" = "4280"', True),
    (JOIN + 'DEMOGRAPHIC."AGE" < "43" AND DIAGNOSES."SHORT_TITLE" = "CHF NOS"', True),
    (COUNT + '"DIAGNOSIS" = "SEPSIS" AND DEMOGRAPHIC."EXPIRE_FLAG" = "1"', True),
    (COUNT + '"GENDER" = "F"', False),
    (JOIN + 'DEMOGRAPHIC."INSURANCE" = "Private" AND DIAGNOSES."SHORT_TITLE" = "CHF NOS"', False),
    (JOIN + 'DEMOGRAPHIC."DIAGNOSIS" = "SEPSIS" AND DIAGNOSES."SHORT_TITLE" = "CHF NOS"', False),
    (JOIN.replace("COUNT", "AVG").replace("SUBJECT_ID", "AGE") + 'DIAGNOSES."ICD9_CODE" = "4280"', False),
])
def test_questions_about_one_diagnosis_need_nothing_else(sql, only):
    assert _draw["about_one_diagnosis"](sql) == only


def test_question_files_are_complete():
    score = run_path(str(ROOT / "scripts/score_preview.py"))
    sizes = {}
    for name in ("build.txt", "test.txt", "practice.txt", "conditions-build.txt", "conditions-test.txt",
                 "staff-test.txt", "papers-test.txt", "fresh-test.txt", "diagnoses-build.txt", "diagnoses-test.txt",
                 "diagnoses-test-2.txt", "papers-diagnoses-test.txt", "mimicsql-diagnoses-test.txt"):
        questions = score["read_questions"](ROOT / "docs/questions" / name, Policy())
        sizes[name] = len(questions), sum(wanted is not None for _, _, wanted in questions)
    assert sizes == {"build.txt": (103, 43), "test.txt": (161, 16), "practice.txt": (188, 89),
                     "conditions-build.txt": (80, 6), "conditions-test.txt": (80, 2), "staff-test.txt": (501, 0),
                     "papers-test.txt": (138, 1), "fresh-test.txt": (60, 45), "diagnoses-build.txt": (66, 32),
                     "diagnoses-test.txt": (60, 44), "diagnoses-test-2.txt": (60, 44),
                     "papers-diagnoses-test.txt": (66, 1), "mimicsql-diagnoses-test.txt": (150, 0)}


def test_staff_questions_need_more_than_age_sex_and_death():
    count = "SELECT COUNT(DISTINCT patient.uniquepid) FROM patient WHERE patient."
    assert not _draw["needs_more"](count + "gender = 'female' AND patient.age < 40.5")
    assert _draw["needs_more"](count + "hospitaldischargetime IS NULL")  # still in hospital


QUESTION = "How many women under 50 survived?"


@pytest.mark.parametrize("question,reply,table", [
    (QUESTION, copied(split=["sex", "death"], age=["under 50"]), "age 50, sex, died"),
    (QUESTION, copied(split=["sex", "death"], age=["under 50"], other=["married"]), None),
    (QUESTION, copied(split=["sex", "death"]), None),                        # 50 is unexplained
    (QUESTION, copied(split=["sex", "death"], age=["under 60"]), None),      # 60 was never asked for
    (QUESTION, copied(split=["sex"], age=["under 50"]), "age 50, sex, died"),  # the code adds the missed split
    (QUESTION, copied(split=["sex", "death", "ward"], age=["under 50"]), None),
    (QUESTION, copied(count=False, split=["sex", "death"], age=["under 50"]), None),
    (QUESTION, "I can't help with that.", None),
    ("How many patients stayed over 3 days?", copied(icu_time="over 3 days"), None),  # in the ICU or in hospital?
    ("How many patients were in the ICU over 3 days?", copied(icu_time="over 3 days"), "stay 72"),
    ("How many patients died in the ICU?", copied(split=["death"]), None),   # the data has deaths in hospital
])
def test_code_checks_what_the_model_copied_out(question, reply, table):
    got = from_copy(question, reply, Policy())
    assert (str(got) if got else None) == table


def test_a_reply_that_is_not_an_answer_counts_as_asking():
    assert str(from_line("age 50, sex\nBecause...", Policy())) == "age 50, sex"
    assert str(from_line("died, sex male, total", Policy())) == "sex, died"
    assert str(from_line("age", Policy())) == "age 10"  # the preview's own default width
    assert str(from_line("with COPD, died", Policy())) == "with COPD, died"
    assert str(from_line("sex, heart failure", Policy())) == "sex, heart failure"
    assert all(from_line(reply, Policy()) is None for reply in
               ("ask", "", "age 3", "The answer is 12", "ask, died", "age 58, diagnosis abscess", "with cirrhosis, died",
                "with septic shock", "with sepsis, with stroke"))


def test_the_comparison_scores_the_rewording(monkeypatch):
    class FakeModel:
        def __init__(self, folder):
            pass

        def replies(self, system, examples, questions, length, batch=1):
            if system == reworder.KIND:
                return ["other" if "soldiers" in q else "patients" for q in questions]
            return ["How many patients died?" if system == reworder.PROMPT else "died" for _ in questions]

    monkeypatch.setattr(reworder, "ChatModel", FakeModel)
    questions = ["How many patients died?", "How many folks died?", "How many soldiers died?"]
    replies = _model["ask_model"]("folder", questions, 4)
    assert list(replies["reword"]) == questions[1:]  # the rules read the first one
    written = _model["parse_answer"]("died", Policy())
    table = _model["compare"]([(1, questions[0], written), (2, questions[1], written), (3, questions[2], None)], replies, Policy())
    assert "| Rules | 1 | 0 | 0 | 1 | 0 |" in table
    assert "| Rules, then rewording | 2 | 0 | 0 | 0 | 0 |" in table
    assert "| Model alone | 2 | 0 | 0 | 0 | 1 |" in table and "Model alone, line 3: How many soldiers died?" in table
