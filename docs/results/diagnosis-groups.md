# Do the diagnosis groups hold what their names say?

`harmonifl/diagnoses.py` sorts eICU's diagnosis entries into 16 groups ([how](../06-harmonisation.md#diagnoses-16-broad-groups)). We checked them on the open eICU demo (v2.0.1), which needs no credentials: 24,978 entries for 2,155 ICU stays, with 1,091 different combinations of heading and codes.

## Codes alone miss most diabetes

eICU leaves some entries without an ICD code. These entries are placed by their heading instead. For two groups that matters a lot:

| Group | ICU stays | Found by a code | Found only by the heading |
|---|---:|---:|---:|
| Diabetes | 349 | 142 | 207 (59%) |
| Coronary artery disease | 285 | 170 | 115 (40%) |
| Arrhythmia | 299 | 287 | 12 |
| Respiratory failure | 462 | 455 | 7 |
| Heart failure | 229 | 224 | 5 |

The headings add nothing to the other 11 groups. Studies that find diabetes in eICU by its codes, such as the [benchmark](https://doi.org/10.1371/journal.pone.0235424) our groups started from, may miss many patients.

## Other checks

| Check | Result |
|---|---|
| Entries with both an ICD-9-CM and an ICD-10-CM code: do both give the same groups? | 769 of 789 do. In the other 20, one code is less specific, such as "hypoxemia" next to "respiratory failure with hypoxia". That is why one matching code is enough. |
| Does an entry's wording name a condition whose group it isn't in? | Rarely. The largest cases are early signs of possible sepsis (995.90) and entries that rule a condition out. |
| Do the hospitals' databases hold the same stays as the source file? | Yes, for all 16 groups in all 186 hospitals |
| Does `harmonifl query` without noise give the same counts as the source files? | Yes, for all 16 groups: 1,230 patients in the cohort |

## Why groups, and not single codes

A hospital's count is hidden below 11. If a hospital had the demo's mix of patients, this is how many counts it could expect to show:

| Patients at the hospital | ICD codes (of 729) | Groups (of 16) |
|---:|---:|---:|
| 300 | 30 | 15 |
| 1,000 | 135 | 16 |
| 3,000 | 280 | 16 |

ICD-9-CM and ICD-10-CM codes are counted separately here.

## Limits

- No clinician has reviewed the groups.
- The full eICU has more entries than the demo, so some headings without a code may still be missing.
- A diagnosis is in the data only if someone recorded it. In the demo, 94% of the cohort has at least one. `harmonifl query --diagnosis any --group-by diagnosis` shows this for your own hospitals.
