# HarmoniFL results

Hospitals: 15; excluded by the DQ gate: 0. Values are mean ± SD over seeds; each arm's learning rate was chosen on federated validation loss.

| Experiment | seeds | AUROC | worst-hospital AUROC | cal. slope | Brier | eps (max) | lr chosen |
|---|---|---|---|---|---|---|---|
| E1 local-only | 3 | 0.646 ± 0.005 | 0.487 ± 0.015 | 0.17 ± 0.01 | 0.095 ± 0.001 |  | 0.3 |
| E2 centralized | 3 | 0.735 ± 0.012 | 0.611 ± 0.013 | 0.64 ± 0.04 | 0.083 ± 0.001 |  | 0.3 |
| E3 flat FedAvg | 3 | 0.742 ± 0.004 | 0.621 ± 0.002 | 0.77 ± 0.04 | 0.081 ± 0.000 |  | 0.3 |
| E4 hierarchical | 3 | 0.729 ± 0.004 | 0.601 ± 0.011 | 0.74 ± 0.14 | 0.082 ± 0.001 |  | 0.3, 1 |
| E5 hier+SecAgg | 3 | 0.729 ± 0.004 | 0.601 ± 0.011 | 0.74 ± 0.14 | 0.082 ± 0.001 |  | 0.3, 1 |
| E10 E5 + site intercepts | 3 | 0.748 ± 0.003 | 0.601 ± 0.011 | 0.74 ± 0.11 | 0.081 ± 0.001 |  | 0.3, 1 |
| E6 record-level DP eps=3 (all stays) | 3 | 0.764 ± 0.006 | 0.687 ± 0.020 | 0.87 ± 0.21 | 0.082 ± 0.001 | 3.00 | 0.5, 1 |
| E7 patient-level DP eps=1 | 3 | 0.643 ± 0.058 | 0.506 ± 0.083 | 0.39 ± 0.07 | 0.091 ± 0.002 | 1.00 | 0.25 |
| E7 patient-level DP eps=3 | 3 | 0.698 ± 0.004 | 0.555 ± 0.062 | 0.77 ± 0.03 | 0.084 ± 0.001 | 3.00 | 0.25, 0.5 |
| E11 E7 eps=3 + site intercepts | 3 | 0.718 ± 0.005 | 0.555 ± 0.062 | 0.78 ± 0.02 | 0.082 ± 0.001 | 3.00 | 0.25, 0.5 |
| E7 patient-level DP eps=8 | 3 | 0.714 ± 0.018 | 0.602 ± 0.039 | 0.83 ± 0.10 | 0.082 ± 0.001 | 8.00 | 0.5, 1 |
| E9 thin regions merge (min_k=4) | 3 | 0.698 ± 0.004 | 0.555 ± 0.062 | 0.77 ± 0.03 | 0.083 ± 0.001 | 3.00 | 0.25, 0.5 |
| E9 thin regions keep (min_k=4) | 3 | 0.700 ± 0.004 | 0.553 ± 0.063 | 0.77 ± 0.03 | 0.083 ± 0.001 | 3.00 | 0.25, 0.5 |

Notes: E6 trains and tests on *all* stays (a different cohort), so compare its privacy unit, not its AUROC, with E5/E7. Non-private arms tune on real validation data; DP arms tune on a public synthetic proxy network and train once on the real hospitals, so their epsilon covers one private run. E10/E11 reuse E5/E7's model with each hospital's own intercept, fitted and kept on site. Figures: `figures/privacy_utility.svg`, `figures/arms.svg`.

## E8: harmonisation faults vs the DQ gate (evaluated on clean hospitals only)

Injected: {1: 'temp_fahrenheit', 6: 'creat_unit_mislabel', 2: 'local_lab_names', 7: 'label_drift'}. Gate excluded: [1, 2, 6, 7].

| Arm | AUROC | Brier | cal. slope |
|---|---|---|---|
| E8 reference: no faults | 0.778 | 0.079 | 1.30 |
| E8 faulty sites, no DQ gate | 0.785 | 0.081 | 1.30 |
| E8 faulty sites, DQ gate on | 0.770 | 0.079 | 1.36 |

## Privacy audits

- One-run audit, noise OFF: eps lower bound 0.958 (auditor has power: True).
- One-run audit, DP eps=1.00: eps lower bound 0.012 (violation: False).
- LiRA, no DP: AUC 0.577, TPR@0.1%FPR 0.0073; with DP eps=3: AUC 0.492, TPR@0.1%FPR 0.0027.
- Gradient inversion (cosine to best-matching real record): A_single_patient_gradient 1.000, B_one_hospital_update 0.719, C_regional_secagg_sum 0.504, D_single_patient_gradient_with_dp -0.421, baseline_random_direction_vs_hospital 0.234.
