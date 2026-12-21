> Historical design notes. See the current [course report](course/report.md), [proposal](course/proposal.md) and [demo instructions](course/runbook.md).

# 7. The data-quality gate

## What it is

A checkpoint between harmonising and training. Each hospital tests its own OMOP data, and a hospital that fails a critical check sits out of training (`gate_excluded` in the results). If every hospital fails, the run stops.

## Why it runs inside the hospital

Once updates are masked by secure aggregation, nobody can inspect one hospital's contribution. A broken site would go unnoticed. So faults have to be caught at the node, before aggregation.

## The checks (`harmonifl/dq.py`)

Modelled on a subset of OHDSI's DataQualityDashboard, in its three categories: conformance, completeness and plausibility.

| Check | Category | Passes when | Critical |
|---|---|---|---|
| `mapping_coverage_codes` | Conformance | ≥ 95% of distinct source codes map to a standard concept | Yes |
| `mapping_coverage_rows` | Conformance | ≥ 98% of measurement rows are mapped | Yes |
| `required_measures_present` | Completeness | ≥ 90% of the 18 measurements appear (at least 17) | Yes |
| `unit_conformance` | Conformance | ≥ 99% of values carry the expected UCUM unit (averaged over measurements) | Yes |
| `value_plausibility_worst_measure` | Plausibility | For every measurement, ≥ 99% of values are in the plausible range | Yes |
| `lab_units_assumed_share` | Conformance | ≤ 50% of lab rows had no unit and needed an assumed one | No (warning) |
| `gender_completeness` | Completeness | ≥ 95% of persons have a gender | No (warning) |
| `outcome_completeness` | Completeness | ≥ 95% of hospital stays have a discharge disposition | Yes |
| `measurement_within_visit` | Plausibility | ≥ 99% of measurements fall within the visit (± 1 day) | Yes |
| `death_before_admission` | Plausibility | No deaths before admission (count = 0) | Yes |
| `label_leakage_deaths_in_window` | Plausibility | No cohort patient died inside the 24-hour input window (count = 0) | Yes |
| `ward_death_share_vs_network` | Plausibility (reference) | The hospital's share of deaths after ICU discharge is at least a quarter of the network's share | Yes |

### The network comparison

A hospital that only records deaths in the ICU ("label drift") has almost no deaths on the ward after ICU discharge. A plain death rate can't reveal this, because hospitals legitimately differ in how sick their patients are. So each hospital contributes two numbers, total in-hospital deaths and deaths after ICU discharge; these are summed across the network; and each hospital compares its own share with the network's share (`reference_contribution`, `reference_checks`).

## What leaves the hospital

`dq.gate()` returns the overall pass/fail and, for each check, its name, category, value, threshold and result. So the **check values leave too**, not only pass/fail (e.g. "97% of codes mapped"). No patient rows leave.

## Evidence

On the synthetic network we planted four faults (`synth.inject_fault`):

| Hospital | Fault |
|---|---|
| 1 | Temperatures recorded in Fahrenheit |
| 6 | Creatinine values in µmol/L labelled mg/dL |
| 2 | Local lab names missing from the concept map |
| 7 | Only ICU deaths recorded (label drift) |

The gate excluded exactly hospitals 1, 2, 6 and 7, and flagged no clean hospital (`test_faults_fail_the_gate`).

## What it has not shown yet

That it makes the model better. E8 (one seed, scored on the clean hospitals):

| Arm | AUROC | Brier | Calibration slope |
|---|---|---|---|
| No faults (reference) | 0.778 | 0.079 | 1.30 |
| Faulty sites, no gate | 0.785 | 0.081 | 1.30 |
| Faulty sites, gate on | 0.770 | 0.079 | 1.36 |

With one seed these differences are noise. The gated run also threw away four hospitals' otherwise usable data. Federated averaging dilutes a few bad sites, and label drift mostly distorts calibration rather than ranking, which AUROC doesn't see. Until a multi-seed run shows more, claim "it catches broken sites", not "it improves accuracy".

## Known gaps

1. **The network death-share counts are summed in plain view in the simulator** (`experiments.prepare` uses a Python `sum`). The design says they should go through secure aggregation (`secagg.secure_sum`).
2. **Two check values are raw counts** (`death_before_admission`, `label_leakage_deaths_in_window`). At a failing hospital they can be below 11, which breaks the project's own small-cell rule. Options: report those checks as pass/fail only, or suppress small values.
3. **Thresholds are DataQualityDashboard-style defaults**, not calibrated on real eICU. Check how many real hospitals the gate excludes.
4. **E8 needs at least 5 seeds**, and should report calibration (intercept and slope), not only AUROC.
