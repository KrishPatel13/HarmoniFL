"""Draw count questions that people wrote for other projects, with answers that follow from their reference queries.

    python scripts/published_questions.py runs/questions docs/questions

Downloads three public question sets once (about 25 MB) and writes build.txt, test.txt, staff-test.txt and
mimicsql-diagnoses-test.txt.
docs/questions/README.md explains the sources and the split.
"""
import argparse
import json
import pathlib
import random
import re
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict

MIMICSQL = "https://raw.githubusercontent.com/wangpinggl/TREQS/1c3bda58b08fce0015ae1c6680cc928b3c2580cf/mimicsql_data/"
OMOP = ("https://raw.githubusercontent.com/Bayer-Group/text-to-sql-epi-ehr-naacl2024/"
        "2aa613ede11d1bc300b078132789cb1ef29b48c7/dataset/text2sql_epi_dataset_omop.xlsx")
EHRSQL = "https://raw.githubusercontent.com/glee4810/EHRSQL/01241a3c55bda895561c76923251ea2421d2e892/dataset/ehrsql/"
SEED, EACH, DIAGNOSES = 792, 15, 150
COUNT = re.compile(r'SELECT COUNT \( DISTINCT DEMOGRAPHIC\."SUBJECT_ID" \) FROM DEMOGRAPHIC WHERE (.*)')
CONDITION = re.compile(r'DEMOGRAPHIC\."(\w+)" (<|=) "(\d+|[MF])"')
DIAGNOSIS = re.compile(r'(?:DIAGNOSES\."\w+"|DEMOGRAPHIC\."DIAGNOSIS") = "[^"]*"')
PARTS = {("AGE", "<"): "age", ("GENDER", "="): "sex", ("EXPIRE_FLAG", "="): "died"}
# The only OMOP questions that need no more than one of our diagnoses
OMOP_ANSWERS = {"How many patients younger than 40 suffered from hypertension?": "with hypertension, age 40",
                "What is the prevalence of people with heart failure?": "heart failure"}


def answer(sql):
    """The least detailed table for a MIMICSQL query, in the format of docs/count-questions.txt."""
    query, parts = COUNT.fullmatch(" ".join(sql.split())), {}
    for condition in query[1].split(" AND ") if query else ():
        match = CONDITION.fullmatch(condition)
        part = match and PARTS.get(match.group(1, 2))
        if not part:
            return "ask"  # a diagnosis, a date, the length of the hospital stay and so on
        parts[part] = f"age {match[3]}" if part == "age" else part  # "under 43" needs an edge at 43
    return ", ".join(parts[p] for p in ("age", "sex", "died") if p in parts) or "ask"


def kind(sql):
    """Why the data can't answer a question. None if it can, if it's about one patient, or if the rule can't tell."""
    sql = " ".join(sql.split())
    query, columns = COUNT.fullmatch(sql), set(re.findall(r'\w\."(\w+)"', sql.partition(" WHERE ")[2]))
    if answer(sql) != "ask" or columns & {"NAME", "SUBJECT_ID", "HADM_ID"}:
        return None
    if query and columns <= {"AGE", "GENDER", "EXPIRE_FLAG", "DAYS_STAY"}:
        return "hospital stay" if "DAYS_STAY" in columns else None
    if query:
        return "other patient details"
    return "drugs, tests, procedures or diagnoses" if sql.startswith("SELECT COUNT") else "averages, lists or values"


def about_one_diagnosis(sql):
    """Whether a MIMICSQL query counts patients by one diagnosis and at most age, sex and death."""
    head, _, where = " ".join(sql.split()).partition(" WHERE ")
    others = [c for c in where.split(" AND ") if not ((m := CONDITION.fullmatch(c)) and PARTS.get(m.group(1, 2)))]
    return head.startswith('SELECT COUNT ( DISTINCT DEMOGRAPHIC."SUBJECT_ID" )') and len(others) == 1 \
        and bool(DIAGNOSIS.fullmatch(others[0]))


def fetch(url, folder):
    path = folder / "_".join(url.split("/")[-2:])
    if not path.exists():
        path.write_bytes(urllib.request.urlopen(url, timeout=120).read())
    return path


def mimicsql(version, folder):
    rows = []
    for split in ("train", "dev", "test"):
        text = fetch(f"{MIMICSQL}{version}/{split}.json", folder).read_text(encoding="utf-8")
        for row in map(json.loads, text.splitlines()):
            rows.append((row["key"], split, " ".join(row["question_refine"].split()), row["sql"]))
    return sorted(rows)


def omop_questions(folder):
    """The QUESTION column of the first sheet. An .xlsx file is zipped XML."""
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(fetch(OMOP, folder)) as book:
        strings = ["".join(t.text or "" for t in item.iter(ns + "t"))
                   for item in ET.fromstring(book.read("xl/sharedStrings.xml")).iter(ns + "si")]
        cells = {c.get("r"): c.findtext(ns + "v") for c in
                 ET.fromstring(book.read("xl/worksheets/sheet1.xml")).iter(ns + "c") if c.get("t") == "s"}
    column = next(ref[0] for ref, v in cells.items() if ref[1:] == "1" and strings[int(v)] == "QUESTION")
    refs = sorted((ref for ref in cells if ref[0] == column and ref[1:] != "1"), key=lambda ref: int(ref[1:]))
    return [" ".join(strings[int(cells[ref])].split()) for ref in refs]


def needs_more(sql):
    """Whether an EHRSQL query uses a column other than a patient's number, age, sex or death."""
    columns = set(re.findall(r"\b[a-z]\w*\.([a-z]\w*)", re.sub(r"'[^']*'", "", sql.lower())))
    return bool(columns - {"uniquepid", "subject_id", "age", "gender", "hospitaldischargestatus", "dod"})


def staff_questions(folder):
    """The questions in EHRSQL's test part that a person worded, unless they are about one patient or have no query."""
    rows = [row for database in ("eicu", "mimic_iii")
            for row in json.loads(fetch(f"{EHRSQL}{database}/test.json", folder).read_text(encoding="utf-8"))]
    return [" ".join(row["question"].split()) for row in rows if row["para_type"] == "human"
            and not row["is_impossible"] and "{patient_id}" not in row["q_tag"] and needs_more(row["query"])]


def plain(question):
    return re.sub(r"[^a-z0-9]+", " ", question.lower()).strip()


def draw(folder):
    """{file: [(heading, [(question, answer)])]}"""
    new, old = mimicsql("mimicsql_natural_v2", folder), mimicsql("mimicsql_natural", folder)
    pools = defaultdict(list)
    for _, split, question, sql in new:
        if kind(sql):
            pools[kind(sql), split == "train"].append((question, "ask"))
    rng = random.Random(SEED)
    kinds = sorted({k for k, _ in pools})
    build = [(f"MIMICSQL, asks for {k}", rng.sample(pools[k, True], EACH)) for k in kinds]
    test = [(f"MIMICSQL, asks for {k}", rng.sample(pools[k, False], EACH)) for k in kinds if k != "hospital stay"]
    answerable = [(q, answer(sql)) for _, _, q, sql in new if answer(sql) != "ask"]
    known = {plain(q) for q, _ in answerable}
    older = [(q, answer(sql)) for _, _, q, sql in old if answer(sql) != "ask" and plain(q) not in known]
    used = {plain(q) for _, questions in build + test for q, _ in questions}
    ill = {plain(q): q for _, _, q, sql in new if about_one_diagnosis(sql) and plain(q) not in used}
    ill = random.Random(SEED + 1).sample(sorted(ill.values()), DIAGNOSES)
    return {"build.txt": [("MIMICSQL, the data can answer", answerable), *build],
            "test.txt": [("MIMICSQL, older wording, the data can answer", older), *test,
                         ("OMOP epidemiology set, needs a diagnosis, drug or procedure",
                          [(q, OMOP_ANSWERS.get(q, "ask")) for q in omop_questions(folder)])],
            "staff-test.txt": [("EHRSQL, needs a diagnosis, a drug, a date, a cost or similar",
                                [(q, "ask") for q in staff_questions(folder)])],
            "mimicsql-diagnoses-test.txt": [("MIMICSQL, patients with one diagnosis", [(q, "ask") for q in ill])]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("downloads", type=pathlib.Path)
    parser.add_argument("out", type=pathlib.Path)
    a = parser.parse_args()
    a.downloads.mkdir(parents=True, exist_ok=True)
    for name, groups in draw(a.downloads).items():
        lines, seen = ["# Made by scripts/published_questions.py. Sources and licences: README.md in this folder."], set()
        for heading, questions in groups:
            lines += ["", f"# {heading}"]
            for question, wanted in questions:
                if plain(question) not in seen:
                    seen.add(plain(question))
                    lines.append(f"{question} => {wanted}")
        (a.out / name).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        print(name, len(seen), "questions")


if __name__ == "__main__":
    main()
