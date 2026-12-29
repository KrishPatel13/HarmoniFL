"""A language model may change the words of a question, but never what it asks. No model runs in these tests."""
import json
import pathlib
import re
from functools import cache
from runpy import run_path

import pytest

from harmonifl import cli, reworder
from harmonifl.intent import network_preview, read, suggest
from harmonifl.policy import Policy

score = run_path(str(pathlib.Path(__file__).resolve().parents[1] / "scripts/score_preview.py"))
KEEPS = """
How many folks over 65 survived? => How many patients over 65 survived?
How many cases ended in death? => How many patients died?
What was the crude mortality of ladies aged 80 to 89? => What share of women aged 80 to 89 died?
Give me an age histogram for the men => How many men are there by age?
How many participants were younger than forty? => How many patients are under 40?
Do folks under 50 fare better than those 50 and over? => Compare the number of patients who died under 50 and 50 or older.
Is death more likely above 75 than in the rest of the group? => Compare the number of patients who died over 75 and 75 or younger.
What share of the folks over 80 died? => What share of patients over 80 died?
What share of folks died? => How many patients died?
What share of the folks over 80 pulled through? => What share of patients over 80 survived?
% of folks 50 and up? => What share of patients are 50 or older?
How many ICU patients passed away? => How many patients died?
How many folks in the ICU died? => How many patients in the ICU died?
How many patients whose expire flag is 1 are men? => How many men died?
How many attendees are there in 20-year age brackets => How many patients are there by 20-year age bands?
How many folks with sepsis passed away? => How many patients with sepsis died?
How many sepsis sufferers were there? => How many patients had sepsis?
What portion of the men had a stroke? => What share of men had a stroke?
Are folks without diabetes likelier to pull through? => Compare the number of patients who survived with and without diabetes.
What is the fatality rate among patients with shock? => What share of patients with shock died?
Draw the age profile of stroke patients => How many patients with a stroke are there by age?
Could you tell me how many patients with sepsis died? => How many patients with sepsis died?
Please supply the number of women over 80 who died => How many women over 80 died?
"""
CHANGES = """
How many folks over 65 survived? => How many patients 65 or older survived?          the limit moved by a year
How many folks over 65 survived? => How many patients 65 or younger survived?        the wrong side of the limit
How many folks have not yet reached 40? => How many patients are 40 or younger?      the model set a limit itself
How many 70 year old folks survived? => How many patients aged 70 or older survived?  the model set a limit itself
How many seniors died? => How many patients aged 65 or older died?                   nobody gave a number
How many folks aged 40 to 64 passed away? => How many patients over 40 died?         one end is gone
How many folks passed away despite 2 operations? => How many patients died?          a number is gone
How many women over 60 perished? => How many patients over 60 died?                  the women are gone
How many folks died among the men? => How many men are there?                        the deaths are gone
Give me an age histogram for the men => How many men are there?                      the ages are gone
Are folks over 80 more likely to pass away? => How many patients over 80 died?       nobody left to compare with
What share of folks are 65 or older? => What share of patients aged 65 or older are women?  a share of other patients
% of folks 50 and up? => How many patients are 50 or older?                          nobody left to compare with
How many folks passed away in the ICU? => How many patients died?                    the data has deaths in hospital
What was the number of ICU fatalities? => How many patients died?                    the data has deaths in hospital
How many folks had epilepsy? => How many patients had epilepsy?                      the rules can't read it
How many folks had epilepsy? => ask: epilepsy                                        the model says to ask
How many folks with sepsis passed away? => How many patients died?                   the diagnosis is gone
How many folks with sepsis passed away? => How many patients with shock died?        another diagnosis
How many folks with cirrhosis passed away? => How many patients with liver disease died?  the model chose one itself
How many folks without sepsis passed away? => How many patients with sepsis died?    the wrong patients
What share of the folks had sepsis? => How many patients had sepsis?                 nobody left to compare with
How many folks with sepsis and shock passed away? => How many patients with sepsis died?  one diagnosis is gone
Kindly compare the number of folks over 80 => How many patients are over 80?         nobody left to compare with
"""
TIME = """minute hours day nights overnight weeks weekend months stayed hospitalized hospitalised length los longer during
before after within until since""".split()


class FakeModel:
    """Always gives the same wording, and says the unknown words are of the same kind."""

    def __init__(self, wording, kind="patients"):
        self.wording, self.kind, self.asked, self.checked = wording, kind, [], []

    def replies(self, system, examples, questions, length, batch=1):
        first, questions = system == reworder.PROMPT, list(questions)
        (self.asked if first else self.checked).extend(questions)
        return [self.wording if first else self.kind] * len(questions)


def with_model(*replies):
    reword = reworder.Reworder()
    reword.model = FakeModel(*replies)
    return reword


def lines(text):
    return [re.split(r" => |  +", line) for line in text.strip().splitlines()]


@pytest.mark.parametrize("question,wording", lines(KEEPS))
def test_accepts_other_words_for_the_same_question(question, wording):
    assert read(question) is None and with_model(wording)(question) == wording


@pytest.mark.parametrize("question,wording,why", lines(CHANGES))
def test_asks_when_the_wording_changed_the_question(question, wording, why):
    reword = with_model(wording)
    assert reword(question) is None and reword.model.asked == [question]
    assert suggest(question, Policy(), reword=reword)["decision"] == "clarify"


def test_no_swapped_question_loses_the_answer(monkeypatch):
    """Replace each question by every other one. Whenever that is accepted, the table must still hold the answer."""
    for name in ("parse", "normalise"):
        monkeypatch.setattr(reworder, name, cache(getattr(reworder, name)))
    frames = ["How many {0} {1} are there {3}?", "How many {0} {1} died {3}?", "What share of {0} {1} died {3}?",
              "What share of {0} are {1}?", "What share of deaths were in {0} {1}?", "What share of {0} {1} are women?",
              "Compare the number of {0} who died {1} and {2} {3}.", "How many {0} {1} and {0} {2} survived?"]
    limits = {"": "", "over 60": "60 or younger", "60 or older": "under 60", "under 60": "60 or older", "aged 40 to 59": "over 59",
              "with sepsis": "without sepsis", "with shock": "with sepsis", "without sepsis": "with sepsis"}
    asked = {" ".join(frame.format(who, limit, other, by).split()) for frame in frames for who in ("patients", "men")
             for limit, other in limits.items() for by in ("", "by sex", "by age", "by 10-year age bands", "by sepsis")}
    tables = {q: table for q in asked if (table := score["proposed"](suggest(q, Policy())))}
    accepted = 0
    for question, wanted in tables.items():
        hidden = f"Folks: {question}"  # an unknown word, so the rules can't read it
        assert reworder.keeps(hidden, question), question
        for wording, table in tables.items():
            if reworder.keeps(hidden, wording):
                accepted += 1
                assert score["judge"](wanted, table) in ("right detail", "more detail than needed"), (question, wording)
    assert len(tables) > 100 and accepted > len(tables)


def test_asks_when_an_unknown_word_is_a_condition():
    question, wording = "How many soldiers over 60 died?", "How many patients over 60 died?"
    assert with_model(wording)(question) == with_model(wording, "Died, counting")(question) == wording
    reword = with_model(wording, "other")
    assert reword(question) is None and reword.model.checked == [f"{question}\nWords it doesn't know: soldiers"]
    for unclear in ("patients, other", "soldiers", "patients and soldiers", ""):
        assert with_model(wording, unclear)(question) is None
    # The model's two answers must agree: a word for men needs a wording that mentions them.
    question = "How many gentlemen over 60 died?"
    assert with_model(wording, "men")(question) is None and with_model("How many men over 60 died?", "men")(question)
    # Every word is known here. Only the way of asking for a number is missing, so no kind is needed.
    question = "Do patients over 75 survive?"
    reword = with_model("What share of patients over 75 survived?", "other")
    assert reword(question) and not reword.model.checked
    assert with_model("What share of patients over 80 survived?")(question) is None


@pytest.mark.parametrize("question", [f"How many folks {word} passed away?" for word in TIME] + [
    "How many folks stayed in hospital for more than 3 days?", "How many ICU deaths were there among folks over 80?",
    "How many folks had severe sepsis?", "How many folks had septic shock?", "How many folks have a history of stroke?",
    "How many folks were admitted with pneumonia?", "How many patients admitted with pneumonia passed away?",
    "How many patients treated for diabetes passed away?",
    "How many patients died of sepsis?", "How many folks succumbed to sepsis?", "How many strokes were there?"])
def test_the_model_never_sees_a_question_about_time_icu_deaths_or_a_narrower_diagnosis(question):
    reword = with_model("How many patients are there?")
    assert suggest(question, Policy(), reword=reword)["decision"] == "clarify"
    assert not reword.model.asked


def test_the_researcher_sees_the_new_wording_and_must_confirm():
    wording = "How many patients over 65 survived?"
    plan = suggest("How many folks over 65 survived?", Policy(), reword=with_model(wording))
    assert plan["read_as"] == wording and wording in plan["reason"] and plan["requires_confirmation"]
    direct = suggest(wording, Policy())
    assert plan["query"] == direct["query"] and "read_as" not in direct


def test_the_model_is_used_only_when_the_rules_need_it_and_the_budget_allows():
    reword = with_model("How many patients died?")
    assert suggest("How many patients over 65 are there?", Policy(), reword=reword)["query"]["cohort"]["min_age"] == 66
    assert suggest("How many folks died?", Policy(), spent=Policy().count_epsilon_budget, reword=reword)["decision"] == "refuse"
    reword.prepare(["How many folks died within a week?"])
    assert not reword.model.asked
    assert reword("How many folks died?") == reword("How many folks died?") and len(reword.model.asked) == 1


def test_a_question_nobody_understood_names_the_words():
    plan = suggest("How many patients had epilepsy and died?", Policy())
    assert plan["decision"] == "clarify" and plan["reason"].startswith("Not understood: epilepsy. ")


def test_one_wording_for_every_hospital(tmp_path, monkeypatch, capsys):
    network = tmp_path / "network"
    for hospital, width in (("1", 5), ("2", 20)):
        path = network / "policies" / f"{hospital}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        Policy(hospital_id=hospital, min_age_band_years=width).save(path)
    (network / "registry.json").write_text(json.dumps([
        dict(hospital_id=i, region="region", teaching=False, beds="", source_format="eicu", db_path="none") for i in (1, 2)]))
    asked = []

    def reword(question):
        asked.append(question)
        return "How many patients are there by age?"

    plan = network_preview("Draw the age profile", network, reword=reword)
    assert plan["read_as"] and plan["query"]["age_band_years"] == 20 and len(asked) == 1
    # The command loads a model only when a question needs one.
    loaded = []
    monkeypatch.setattr(reworder, "ChatModel", lambda folder: loaded.append(folder) or FakeModel("How many patients died?"))
    for question, wanted in (("How many patients died?", None), ("How many folks died?", "How many patients died?")):
        cli.main(["preview", question, "--network", str(network), "--model", "folder"])
        assert json.loads(capsys.readouterr().out).get("read_as") == wanted
    assert loaded == ["folder"]


def test_the_examples_follow_the_same_checks():
    lists = "".join(path.read_text(encoding="utf-8") for path in
                    (pathlib.Path(__file__).resolve().parents[1] / "docs/questions").glob("*.txt"))
    assert min(len(reworder.EXAMPLES), len(reworder.KIND_EXAMPLES)) > 10
    for question, answer in reworder.EXAMPLES:
        assert answer.startswith("ask: ") or reworder.keeps(question, answer), question
        assert question not in lists  # a listed question would test the model's memory
    for question, kinds in reworder.KIND_EXAMPLES:
        assert reworder.parse(question).unknown and question not in lists
        assert set(kinds.split(", ")) <= {*reworder.KINDS, "other"}
