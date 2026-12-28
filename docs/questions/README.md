# Questions for scoring the count preview

The format is explained in [count-questions.txt](../count-questions.txt).

**People wrote these for other projects:**

| File | Questions | The data can answer | Use |
|---|---:|---:|---|
| [build.txt](build.txt) | 103 | 43 | For building the preview. We read these. |
| [test.txt](test.txt) | 161 | 14 | For the final score of the rules. Kept aside until the rules and prompts were committed, apart from two cut-off lines seen while checking the file. The rewording was built later, with this list in view. |

**An AI assistant wrote these to find weak spots in the rewording:**

| File | Questions | The data can answer | Use |
|---|---:|---:|---|
| [practice.txt](practice.txt) | 188 | 88 | For building only. Most use words the rules don't know. |
| [conditions-build.txt](conditions-build.txt) | 80 | 0 | For building. Each names something the data doesn't have, such as a job or an illness. |
| [conditions-test.txt](conditions-test.txt) | 80 | 0 | For the final score, with 40 other conditions. Kept aside until the rewording was committed. |

The rest of this page is about the first two lists.

## Sources

- **MIMICSQL** (Wang, Shi and Reddy, WWW 2020, [repository](https://github.com/wangpinggl/TREQS)): 10,000 questions about ICU patients. Freelancers reworded template questions, and every question has a reference query. The authors later reworded some again, so there are two versions.
- **OMOP epidemiology questions** (Ziletti and D'Ambrosi, 2024, [repository](https://github.com/Bayer-Group/text-to-sql-epi-ehr-naacl2024)): 102 questions for observational studies on OMOP databases.

No question about a single patient is included, and neither source file is copied here. The remaining questions contain no patient data.

## Where the answers come from

A rule reads the reference query, so nobody chose the answers question by question:

- A MIMICSQL query that counts patients and filters only on age, sex or death can be answered with our data. "Under 43" becomes `age 43`, because the table needs an edge at 43.
- Every other MIMICSQL query gets `ask`. That includes the length of the hospital stay, because our data has the length of the ICU stay.
- Every OMOP question gets `ask`. All 102 reference queries look up a diagnosis, a drug or a procedure.

## The split

- **build.txt:** all 43 answerable questions in their newer wording, and 15 random questions of each of four kinds the data can't answer, from MIMICSQL's training part.
- **test.txt:** the older wording of the answerable questions, wherever it differs (14 of 43), 15 random questions of each of three kinds from MIMICSQL's other parts, and all 102 OMOP questions.

The 14 older wordings ask the same things as questions in build.txt. They test new wording, not new topics.

To draw both files again:

```bash
python scripts/published_questions.py runs/questions docs/questions
```

## Licences

Both sources use the MIT License.

> MIMICSQL: Copyright (c) 2019 Ping Wang
>
> OMOP epidemiology questions: Copyright (c) 2024 Bayer
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
