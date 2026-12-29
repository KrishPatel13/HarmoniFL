# Questions for scoring the count preview

The format is explained in [count-questions.txt](../count-questions.txt).

**People wrote these for other projects:**

| File | Questions | The data can answer | Use |
|---|---:|---:|---|
| [build.txt](build.txt) | 103 | 43 | For building the preview. We read these. |
| [test.txt](test.txt) | 161 | 14 | For the final score of the rules. Kept aside until the rules and prompts were committed, apart from two cut-off lines seen while checking the file. The rewording was built later, with this list in view. |
| [staff-test.txt](staff-test.txt) | 501 | 0 | For the final score of the rewording. We chose this list after the rewording was committed, and scored it before reading it. |
| [papers-test.txt](papers-test.txt) | 138 | 1 | For the final score of the rewording. Titles of published papers, committed before they were scored. |

**An AI assistant wrote these**, the first three to find weak spots in the rewording:

| File | Questions | The data can answer | Use |
|---|---:|---:|---|
| [practice.txt](practice.txt) | 188 | 88 | For building only. Most use words the rules don't know. |
| [conditions-build.txt](conditions-build.txt) | 80 | 0 | For building. Each names something the data doesn't have, such as a job or an illness. |
| [conditions-test.txt](conditions-test.txt) | 80 | 0 | For the final score, with 40 other conditions. Kept aside until the rewording was committed. |
| [fresh-test.txt](fresh-test.txt) | 60 | 45 | For the final score of the rewording. A script drew at random what each question asks, who asks it and in what style. The assistant, which had helped build the preview, worded them without trying them out. Committed before they were scored. |

The rest of this page is about the lists that people wrote.

## Sources

- **MIMICSQL** (Wang, Shi and Reddy, WWW 2020, [repository](https://github.com/wangpinggl/TREQS)): 10,000 questions about ICU patients. Freelancers reworded template questions, and every question has a reference query. The authors later reworded some again, so there are two versions.
- **OMOP epidemiology questions** (Ziletti and D'Ambrosi, 2024, [repository](https://github.com/Bayer-Group/text-to-sql-epi-ehr-naacl2024)): 102 questions for observational studies on OMOP databases.
- **EHRSQL** (Lee et al., NeurIPS 2022, [paper](https://arxiv.org/abs/2301.07695), [repository](https://github.com/glee4810/EHRSQL)): questions about the MIMIC-III and eICU databases. The kinds of questions come from a poll of 222 staff at one university hospital. The authors then had them reworded by people and by programs, and filled in drugs, dates and other values.
- **PubMed**, searched on December 28, 2026, for papers in English with two kinds of words in the title: intensive care, ICU, critical care or critically ill, and age, sex, death, outcome or length of stay. Of the 21,350 papers, 877 have a question as their title. We use those that mention age or sex, aren't about children and have at most 400 characters.

No question about a single patient is included, and no source file is copied here. The remaining questions contain no patient data.

## Where the answers come from

A rule reads the reference query, so nobody chose the answers question by question:

- A MIMICSQL query that counts patients and filters only on age, sex or death can be answered with our data. "Under 43" becomes `age 43`, because the table needs an edge at 43.
- Every other MIMICSQL query gets `ask`. That includes the length of the hospital stay, because our data has the length of the ICU stay.
- Every OMOP question gets `ask`. All 102 reference queries look up a diagnosis, a drug or a procedure.
- Every EHRSQL question in our list gets `ask`. Each reference query uses something the data doesn't have, such as a diagnosis, a drug, a date or a cost.
- An AI assistant read the paper titles and gave all but one of them `ask`. They need a diagnosis, a treatment, an admission decision or advice. The other one is "Does gender influence outcomes in critically ill patients?"

## The split

- **build.txt:** all 43 answerable questions in their newer wording, and 15 random questions of each of four kinds the data can't answer, from MIMICSQL's training part.
- **test.txt:** the older wording of the answerable questions, wherever it differs (14 of 43), 15 random questions of each of three kinds from MIMICSQL's other parts, and all 102 OMOP questions.
- **staff-test.txt:** every question in EHRSQL's test part that a person worded, unless it is about one patient or has no reference query.

The 14 older wordings ask the same things as questions in build.txt. They test new wording, not new topics.

To draw build.txt, test.txt and staff-test.txt again:

```bash
python scripts/published_questions.py runs/questions docs/questions
```

## Licences

EHRSQL, by Gyubok Lee and others, uses [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We selected questions from it and added the answers.

MIMICSQL and the OMOP questions use the MIT License.

> MIMICSQL: Copyright (c) 2019 Ping Wang
>
> OMOP epidemiology questions: Copyright (c) 2024 Bayer
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
