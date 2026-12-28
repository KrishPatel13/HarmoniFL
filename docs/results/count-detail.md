# What extra detail costs in a count

One question, "How many patients died?", can be answered from any table that is split by outcome: add up the cells of the patients who died. We compared six such tables on synthetic data. The more detailed the table, the worse the answer, at every epsilon we tried.

Each entry is the number of deaths a table shows on average, plus or minus one standard deviation. All hospitals use the default policy, which hides counts below 11.

**22 hospitals, 837 deaths among 6,791 patients**

| Table | Cells per hospital | epsilon 0.1 | epsilon 0.3 | epsilon 1 | Warning |
|---|---:|---:|---:|---:|---|
| Died | 2 | 835 ± 64 | 824 ± 25 | 826 ± 9 | no |
| Sex, died | 4 | 840 ± 85 | 754 ± 38 | 726 ± 17 | no |
| 20-year ages, died | 10 | 1,016 ± 115 | 689 ± 45 | 628 ± 17 | yes |
| 10-year ages, died | 18 | 1,224 ± 145 | 534 ± 56 | 415 ± 21 | yes |
| 10-year ages, sex, died | 36 | 1,835 ± 192 | 370 ± 64 | 119 ± 19 | yes |
| 5-year ages, sex, died | 64 | 2,887 ± 247 | 352 ± 70 | 8 ± 9 | yes |

**6 hospitals, 126 deaths among 1,299 patients**

| Table | Cells per hospital | epsilon 0.1 | epsilon 0.3 | epsilon 1 | Warning |
|---|---:|---:|---:|---:|---|
| Died | 2 | 127 ± 32 | 116 ± 13 | 113 ± 4 | no |
| Sex, died | 4 | 133 ± 41 | 98 ± 18 | 89 ± 8 | no |
| 20-year ages, died | 10 | 185 ± 56 | 79 ± 21 | 56 ± 5 | yes |
| 10-year ages, died | 18 | 261 ± 71 | 68 ± 24 | 40 ± 6 | yes |
| 10-year ages, sex, died | 36 | 444 ± 97 | 59 ± 28 | 4 ± 6 | yes |
| 5-year ages, sex, died | 64 | 741 ± 126 | 76 ± 33 | 1 ± 2 | yes |

## Why

Every cell gets random noise, and only cells that reach the hospital's minimum are shown. This distorts totals in two ways:

- **Too high.** An empty cell can reach the minimum by noise alone. At epsilon 0.1 this adds 3.6 patients per empty cell and hospital on average.
- **Too low.** A small group is hidden, and its patients drop out of the total. At epsilon 1 noise rarely lifts a cell, so this effect wins: the most detailed table shows 8 of 837 deaths.

A larger epsilon therefore does not rescue a detailed table. Fewer groups do.

## The warning

`harmonifl query` returns `detail_warning` when the cells hold too few patients on average: fewer than 3 times the hospital's minimum, or 3 times 1/epsilon if that is larger. `too_detailed` gives the same verdict for each hospital. Both use only numbers the hospitals already release.

In the tables above every table with a warning is off by at least 17%. The limit of 3 was chosen on these two networks. The warning looks at the average cell, so it can miss a rare outcome: on the small network `Sex, died` loses up to 29% of the deaths without one.

## Limits

The data are synthetic, and these hospitals have about 150 to 800 ICU stays each. Larger hospitals fill their cells better. The table is not corrected, only flagged.

## Reproduce

```bash
harmonifl build-synthetic --out runs/detail            # 22 hospitals, about a minute; add --small for 6
python scripts/count_detail.py runs/detail/network
```

The averages are computed from the noise distribution, so they come out the same every time. `tests/test_count_detail.py` checks them against the real noise generator.
