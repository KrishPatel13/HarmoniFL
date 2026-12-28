"""A proposed table is judged by whether the written answer can still be worked out from it."""
import pathlib
from runpy import run_path

import duckdb
import pytest

from harmonifl.cohort import CohortSpec, cohort_sql
from harmonifl.intent import suggest
from harmonifl.policy import Policy
from harmonifl.query import CountQuery, _cells

ROOT = pathlib.Path(__file__).resolve().parents[1]
_script = run_path(str(ROOT / "scripts/score_preview.py"))
judge, parse_answer, proposed, read_questions, report = (
    _script[name] for name in ("judge", "parse_answer", "proposed", "read_questions", "report"))


@pytest.mark.parametrize("wanted,got,verdict", [
    ("total", "total", "right detail"),
    ("died", "died", "right detail"),
    ("age", "age 20", "right detail"),               # the question leaves the width open
    ("from 65, died", "died, from 65", "right detail"),
    ("total", "sex", "more detail than needed"),
    ("died", "age 10, died", "more detail than needed"),
    ("age 65", "age 5", "more detail than needed"),  # thirteen 5-year bands make up 0-64
    ("from 65, died", "age 5, died", "more detail than needed"),
    ("age 65", "age 10", "answer lost"),             # 60-69 mixes both groups
    ("age 10", "age 20", "answer lost"),
    ("from 66", "age 5", "answer lost"),             # 65-69 mixes both groups
    ("sex, died", "sex", "answer lost"),
    ("age", "sex", "answer lost"),
    ("total", "from 65", "answer lost"),             # leaves people out
    ("stay 48", "total", "answer lost"),             # length of stay is a limit, never a split
    ("sex", "ask", "asked instead"),
    ("ask", "ask", "asked"),
    ("ask", "total", "answered anyway"),
])
def test_judge(wanted, got, verdict):
    assert judge(parse_answer(wanted, Policy()), parse_answer(got, Policy())) == verdict


def test_a_plan_reads_like_a_written_answer():
    cohort = CohortSpec(min_age=65, min_icu_hours=48)
    query = CountQuery(group_by=("died", "age_band", "sex"), age_band_years=20, cohort=cohort)
    plan = {"decision": "preview", "query": query.to_dict()}
    assert str(proposed(plan)) == "from 65, stay 48, age 20, sex, died"
    assert proposed(plan) == parse_answer(str(proposed(plan)), Policy())
    assert proposed({"decision": "clarify"}) is None


def test_every_problem_is_reported_with_its_line(tmp_path):
    path = tmp_path / "questions.txt"
    path.write_text("# a note\nHow many patients? => total\n\nHow many died?\nBy age? => age 3\nBy ward? => ward\n"
                    "how many patients => total\nBy sex? => total, sex\n=> died\n")
    with pytest.raises(ValueError) as error:
        read_questions(path, Policy())
    assert [p.split(":")[0] for p in str(error.value).splitlines()] == [f"line {n}" for n in (4, 5, 6, 7, 8, 9)]


def test_report_counts_verdicts_and_lists_only_the_misses(tmp_path):
    path = tmp_path / "questions.txt"
    path.write_text("Total? => total\nBy sex? => sex\nDeaths? => died\nWith sepsis? => ask\nWho? => ask\n")
    query = CountQuery(group_by=()).to_dict()
    plans = {"Total?": {"decision": "preview", "query": query},
             "By sex?": {"decision": "preview", "query": {**query, "group_by": ["sex", "died"]}},
             "Deaths?": {"decision": "clarify"}, "With sepsis?": {"decision": "clarify"},
             "Who?": {"decision": "preview", "query": query}}
    text = report(read_questions(path, Policy()), Policy(), preview=lambda question, policy: plans[question])
    rows = {line[:28].strip(): line[28:].split() for line in text.splitlines() if line.startswith("  ")}
    assert "5 questions: 3 the data can answer, 2 it can't" in text
    assert rows["right detail"] == ["1", "0"] and rows["more detail than needed"] == ["1", "3"]
    assert rows["asked instead"] == ["1", "0"] and rows["answer lost"] == ["0", "0"]
    assert rows["asked"] == ["1", "0"] and rows["answered anyway"] == ["1", "2"]
    assert [line.split(":")[0].strip() for line in text.splitlines() if ": " in line[:12]] == ["line 2", "line 3", "line 5"]
    assert "wanted 'sex', proposed 'sex, died' (more detail than needed)" in text
    assert "wanted 'died', asked instead" in text


def test_age_rows_match_the_real_query(network):
    """The score's arithmetic must stay true to how the query itself cuts age bands and limits ages."""
    with duckdb.connect(network[0].db_path, read_only=True) as con:
        def count(width, min_age=18):
            q = CountQuery(group_by=("age_band",), age_band_years=width, cohort=CohortSpec(min_age=min_age))
            return {start: n for (start,), n in _cells(con, q, width).items()}

        narrow, wide, older = count(5), count(65), count(5, min_age=65)
    assert wide[0] == sum(n for start, n in narrow.items() if start < 65) > 0
    assert wide[65] == sum(n for start, n in narrow.items() if start >= 65) == sum(older.values()) > 0


@pytest.mark.parametrize("question,where,cell", [
    ("How many women under 67 died?", "c.age < 67 AND c.gender_concept_id IS DISTINCT FROM 8507 AND c.died",
     dict(age_band=0, sex="female_or_unknown", died=1)),
    ("How many men over 65 survived?", "c.age > 65 AND c.gender_concept_id = 8507 AND NOT c.died", dict(sex="male", died=0)),
    ("What share of patients are 65 or older?", "c.age >= 65", dict(age_band=65)),
])
def test_the_answer_is_in_the_proposed_table(network, question, where, cell):
    """Before noise, the matching cells of the proposed table add up to the number a direct count gives."""
    plan = suggest(question, Policy())["query"]
    q = CountQuery(group_by=tuple(plan["group_by"]), age_band_years=plan["age_band_years"], cohort=CohortSpec(**plan["cohort"]))
    direct = added = 0
    for hospital in network:
        with duckdb.connect(hospital.db_path, read_only=True) as con:
            direct += con.execute(f"SELECT count(DISTINCT c.person_id) FROM ({cohort_sql(CohortSpec())}) c "
                                  f"WHERE {where}").fetchone()[0]
            added += sum(n for key, n in _cells(con, q, q.age_band_years).items()
                         if cell.items() <= dict(zip(q.group_by, key)).items())
    assert added == direct > 0


def test_the_question_file_can_be_read():
    read_questions(ROOT / "docs/count-questions.txt", Policy())
