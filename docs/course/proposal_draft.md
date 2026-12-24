# HarmoniFL: what patient-level privacy costs each hospital in a federated ICU risk model, and what it can repair on site

Dec 23, 2026 (first draft Dec 9) · Shaik Salman Basha

## Status and AI-use disclosure

This is a draft of Assignment 2 (group proposal) for CS792/HLTH612, Winter 2027. Team members: names to be added.

This draft, the literature search behind it and the prototype code were produced with substantial help from a generative AI assistant (Claude). Under the course GenAI policy, the team will revise the text, verify every reference, and be ready to explain every claim, design choice and line of code without AI in the individual oral defence.

The December 23 revision puts the core study (E13, [docs/21](../21-calibration-study.md)) at the centre and takes its numbers from [docs/results](../results/). The assistant checked the closest work against the papers themselves on that date; every reference it did not check is marked \[verify\].

All results under "Preliminary results" come from synthetic datasets shaped like eICU. They demonstrate that the software works; they are not clinical evidence.

## Summary

ICU hospitals could build a better risk model together than alone, but patient records can't leave a hospital. Federated learning (FL) trains one model where the data lives, and differential privacy (DP) bounds what that model can reveal about any one patient. DP is also known to distort a model's predicted probabilities. For a bedside risk score that matters as much as ranking patients well, and we found no study that measures it hospital by hospital in an ICU federation (our search was not exhaustive).

Our main question (E13): **across real ICU hospitals, what does patient-level differential privacy cost in calibration and in ranking, who pays, and how much can each hospital repair on site?** Calibration and ranking are separated on purpose. Rescaling a hospital's risks keeps its patients in the same order, so on-site recalibration can repair calibration and cannot change that hospital's AUROC.

We answer it with HarmoniFL, a system we have built and tested on synthetic data. Every hospital maps its own data (eICU tables or HL7 FHIR R4) into the OMOP Common Data Model with LOINC and UCUM codes, checks its own data quality and trains with patient-level DP-SGD. The network combines the updates hospital → census region → nation, with secure aggregation at each tier. Each hospital runs as its own service, which the coordinator reaches over mutual TLS; it applies its own policy file to every request and keeps a hash-chained privacy ledger. The released model returns to clinicians as an HL7 CDS Hooks risk card.

The real-data run uses eICU-CRD, whose 208 US hospitals are tagged by census region, so the hospital → region → nation structure is real rather than invented. It runs on a credentialed team member's own machine, and only aggregate, small-cell-suppressed summaries leave it.

## Problem and significance

Hospitals hold the data a robust ICU risk model needs, but privacy law (Ontario's PHIPA, HIPAA, GDPR), institutional risk and data-sharing agreements keep raw records where they are. FL trains a shared model where the data lives. Yet of the 612 healthcare FL studies in a 2024 systematic review, only 5.2% (32) had a real-life application (Teo et al., 2024). The barriers it names include the infrastructure every site needs, data that can't be checked and cleaned directly inside FL, remaining privacy risks, and governance.

Four problems stand between a federated model and the bedside:

- **FL alone is not private.** Model updates can reveal patient records through gradient inversion (Hatamizadeh et al., 2023), and released models can leak who was in the training set through membership inference (Carlini et al., 2022). DP-SGD (Abadi et al., 2016) bounds that leak, at a price.
- **The price includes calibration, which is rarely reported.** DP-SGD miscalibrates models, even logistic regression, and per-example gradient clipping is a major cause (Zhang et al., 2022). A risk score is read as a probability: one that says 5% when the risk is 20% misleads. The federated DP studies on hospital data that we checked report only ranking or accuracy measures (see Innovation).
- **Sites encode the same thing differently, and secure aggregation hides a faulty site.** Local lab names, µmol/L versus mg/dL, Fahrenheit versus Celsius, and deaths recorded only in the ICU. Because secure aggregation stops the coordinator from inspecting any one site's update, data checks have to run inside each hospital, before anything is aggregated.
- **Privacy claims are rarely checkable.** Papers often omit the privacy budget (ε, δ), the unit of privacy, or any test that the protection works. One recent hierarchical eICU study with secure aggregation and DP that we checked reports no ε or δ (Vatani and Ebrahimi Atani, 2025).

HarmoniFL is significant because it states the per-hospital price of a stated privacy guarantee, and what each hospital can recover without releasing anything more. It gives Canadian health networks weighing FL a reference architecture with its costs measured rather than assumed.

## Main question and hypotheses (E13)

> Across real ICU hospitals, what does patient-level differential privacy cost in calibration and in ranking, who pays, and how much can each hospital repair on site?

One set of trained models is scored four ways: raw; one shared intercept; each hospital's own intercept; and its own intercept and slope. The last two are fitted on the hospital's validation patients and never leave it. The arms are local-only, federated without DP, clipping only (the DP code with noise off: a control, not private), and ε = 8, 3 and 1 per hospital (δ = 10⁻⁵, one stay per patient). The main measure is each hospital's log loss, paired against the federated model without DP; we also report within-hospital AUROC, calibration in the large and calibration slope. "Small" hospitals are the quarter with the fewest training patients, fixed before looking at results. Intervals resample hospitals after averaging seeds.

The hypotheses come from the synthetic results below, so only real data can test them. They were written before any run on real eICU ([docs/21](../21-calibration-study.md)); the team agrees on them before the run and does not edit them afterwards.

1. **Direction:** the raw model at ε = 3 predicts risks that are too low (pooled calibration-in-the-large above 0).
2. **Cause:** clipping only accounts for at least 80% of the raw log-loss cost at ε = 3.
3. **Repair:** each hospital's own intercept removes at least 80% of that cost.
4. **Not repairable:** the AUROC cost is larger at ε = 1 than at ε = 8.
5. **Worth joining:** at ε = 3, the smallest quarter still has lower log loss than with their own local models (interval below 0).

## Specific aims

1. **Measure the per-hospital cost of patient-level privacy and its on-site repair (E13).** Test the five hypotheses on real eICU. In anything shared, every hospital average rests on at least 4 hospitals.
2. **Standards-first harmonisation with a data-quality gate.** Each hospital converts its native format (eICU tables or FHIR R4 NDJSON) to OMOP CDM 5.4 with LOINC and UCUM codes, and a quality gate runs inside the hospital before it may join. Measured by mapping coverage, unit conformance, whether the two ingest paths produce identical OMOP data, and the faults the gate catches (E8).
3. **A privacy-protected, accountable hierarchical federation.** Train hospital → census region → nation, with secure aggregation in each tier and patient-level DP-SGD in each hospital. Attack-based audits (LiRA membership inference, a one-run canary audit and a gradient-inversion probe) run as acceptance tests, and a hash-chained ledger generates the privacy statement. Measured by AUROC, AUPRC, calibration and worst-hospital AUROC against local-only and centralised baselines (E1–E12), audit results and ledger integrity.
4. **Decision support in the clinical workflow.** Serve the released model as an HL7 CDS Hooks service on the `patient-view` hook. It reads FHIR Observations and returns a risk card with its inputs and caveats. Measured by valid cards on test patients and response time.

## Innovation

Each building block exists on its own, and so do several combinations. The closest work we found, checked against the papers on December 23, 2026:

| Work | Hospitals and task | Privacy | Calibration |
| --- | --- | --- | --- |
| Pfohl et al. 2019 (extended abstract) | 31 eICU hospitals, each with more than 1,000 admissions in its training data; in-hospital mortality and prolonged stay; FedAvg | DP-SGD inside each hospital; the unit is one record; δ = 10⁻⁵ | Not reported (AUROC only) |
| Kerkouche et al. 2021 | 314 hospitals of the Premier Healthcare Database, each with at least 1,000 patients; in-hospital mortality | DP-SGD protecting each patient record (one record is the unit), ε = 1, 2 and 4, with compressed updates | Not reported (balanced accuracy and AUROC) |
| Vatani and Ebrahimi Atani 2025, FedSelect-ME (preprint) | eICU hospitals under five regional edge servers, one of them for the "unknown" region; mortality | Secure aggregation by homomorphic encryption and noise on the aggregated updates, both at the edges; no ε or δ reported | Not reported (F1, AUROC, a fairness index) |
| Tertulino et al. 2026 (preprint) | 49 eICU hospitals with at least 100 deaths each, and 12 care units of one MIMIC-IV hospital; in-hospital mortality; seven aggregation strategies | None ("no formal privacy guarantee, such as differential privacy, was applied") | Brier score, calibration intercept and slope, ECE, before and after Platt scaling fitted on the pooled validation set |

So hierarchical FL with secure aggregation and DP on eICU's regions has been done (FedSelect-ME), as has FL with DP-SGD across eICU hospitals (Pfohl et al.) and across 314 Premier hospitals (Kerkouche et al.), and calibration and recalibration of federated eICU models (Tertulino et al.). That DP-SGD miscalibrates models, and that clipping is a major cause, is also known (Zhang et al., 2022). We claim to be first with none of these.

What we add, as far as our search found:

- **The per-hospital calibration cost of a stated privacy guarantee.** None of the four reports calibration together with DP. E13 reports both, per hospital, at ε = 8, 3 and 1, with δ and the unit (one patient) stated, and separates clipping from noise with a clipping-only control.
- **Repair that releases nothing.** Tertulino et al. fit one recalibration on the pooled validation set. E13 compares one shared intercept with each hospital's own intercept (and slope), fitted on its own validation patients and kept there, and asks whether joining still beats going alone for the smallest hospitals.
- **Hypotheses fixed before the real-data run,** with the group of small hospitals and the measures chosen in advance ([docs/21](../21-calibration-study.md)).
- **Checkable privacy claims.** Every release is recorded with its ε, δ, accountant and unit in a hash-chained ledger, which generates the privacy statement, and attacks against our own release run as acceptance tests.
- **Quality checks before secure aggregation.** Because secure aggregation hides each site's update, the data-quality gate runs inside each hospital and only its verdict leaves. On synthetic data the faults mattered for calibration, not ranking (E8, below).

## Approach 1: data, terminologies and standards

**Data.** The main dataset is eICU-CRD v2.0 (Pollard et al., 2018): about 200,000 ICU stays from 208 US hospitals in 2014–2015. Its hospital table records region, teaching status and bed size. Development and the public repository use only open data: the eICU demo, MIMIC-IV demo (raw, FHIR and OMOP versions) and a synthetic generator with eICU's schema. The credentialed run happens on a team member's own machine with `scripts/run_local_eicu.sh` ([docs/12](../12-real-eicu-runbook.md)). Every team member needs individual PhysioNet credentials.

**Cohort.** Adults (18 or older), first ICU stay of at least 24 hours, known discharge status. The label is death in hospital. Features summarise 11 labs and 7 vital signs from the first 24 hours, plus age and sex (74 features). Discharge-coded diagnoses are excluded because they leak the outcome.

| Standard | Role in HarmoniFL |
| --- | --- |
| OMOP CDM 5.4 | Common analytic model inside every hospital node (one DuckDB database each) |
| HL7 FHIR R4 | Exchange format for some hospitals; input to the CDS Hooks service |
| HL7 US Core | Race and ethnicity extensions on a FHIR hospital's Patients, mapped to OMOP race and ethnicity concepts |
| LOINC | Codes for the 18 measurements, e.g. 2160-0 serum creatinine, 8867-4 heart rate |
| UCUM | Units and conversions, e.g. µmol/L to mg/dL for creatinine |
| OHDSI vocabularies (Athena) | Map LOINC/UCUM codes to standard concept IDs; local IDs are used until loaded |
| SNOMED CT and ICD | Stretch: map eICU ICD-9 admission diagnoses to SNOMED CT standard concepts through OMOP mappings |
| HL7 CDS Hooks | Delivers the risk score into the clinician's EHR view |
| IHE PIXm/PDQm (discussion) | Patient-identity matching that cross-site privacy accounting would need in a real deployment |

The FHIR-to-OMOP mapping follows the HL7 FHIR-to-OMOP ("Vulcan") guidance. Only final, amended or corrected Observations are mapped. LOINC codes are preferred, and local codes go through a source-to-concept map. Canadian hospitals code diagnoses in ICD-10-CA and CCI (CIHI), so porting to Canada needs Canada-specific maps. We list that as a limitation.

## Approach 2: privacy, security and governance

The privacy guarantee lives inside each hospital: patient-level DP-SGD (Opacus, RDP accountant, δ = 10⁻⁵), with one stay per patient so that one training example is one patient. A hospital node draws its sampling and noise from the operating system's cryptographic generator, never from a seed the coordinator could know. Secure aggregation adds protection against curious aggregators, and the audits test both.

| Adversary | What they can see | Protection |
| --- | --- | --- |
| Curious regional aggregator | Masked updates from its hospitals | Pairwise-masking secure aggregation (X25519 key agreement, ChaCha20 masks), double-masked with Shamir shares so the sum survives hospitals that drop out; refuses groups smaller than each hospital's minimum |
| Curious national coordinator | Regional sums, quality-gate verdicts, DP counts | Never receives a single hospital's update; a hospital sends its test-set size and death rate only if its test deaths and survivors are each 0 or at least its minimum cell size |
| External model user | The released model | Patient-level DP; audited with LiRA membership inference and a one-run audit |
| Impostor node or eavesdropper on the network | Traffic between nodes and the coordinator | Mutual TLS: a node answers only the coordinator's certificate, the coordinator accepts each node only as the hospital its certificate names, and each hospital can keep its own key, sending only a signing request |
| Regional aggregator colluding with all but one hospital in a thin region | That hospital's update, unmasked | Only local DP remains; quantified in experiment E9 |

Each hospital also sets its own rules in a policy file, such as its minimum cell size and its budget for counts. The rules are enforced on every request, and refusals are logged.

Out of scope: a malicious aggregator, hospitals that deliberately poison the model, side-channel attacks, trusted hardware, and certificate revocation (not built). The full list of known gaps is in [docs/13](../13-known-gaps.md).

**Governance.** We follow the PHIPA principle that the custodian keeps personal health information and only protected aggregates leave. In line with EDPB Opinion 28/2024, we treat model updates and weights as personal information unless DP and attack evidence support anonymity. Under the PhysioNet credentialed data use agreement, access is individual and no credentialed data goes to online services, AI assistants included. Only aggregate, small-cell-suppressed summaries leave a team member's machine. We will ask the instructors whether research-ethics review is needed for de-identified credentialed data.

## Approach 3: architecture and preliminary results

*Diagram: Patient rows stay inside each hospital; only masked updates move up (HarmoniFL architecture · hospital, region and national tiers)*

Each hospital runs the whole pipeline inside its own boundary; the privacy guarantee (accented) is applied before anything leaves. Regions with fewer than three hospitals are merged before secure aggregation. Each hospital is a separate HTTP service, and the coordinator runs the quality gate, normalisation, training rounds and release against those services over mutual TLS. A study carries on without a node that stops answering. So far the services have run as separate processes on one machine (six hospitals and a coordinator in about a minute), not across real hospitals.

**Preliminary results.** The prototype runs end to end and passes 122 automated tests (December 23, 2026). Every number below is from synthetic data and shows the software working, not clinical performance.

*The core study (E13): 40 synthetic hospitals of 500 to 3,000 stays, 5 seeds ([full tables](../results/calibration_study_synthetic.md)).* AUROC and log loss are averages over hospitals.

| Model | AUROC | Log loss, raw | Log loss, own intercept | Pooled calibration in the large, raw |
| --- | --- | --- | --- | --- |
| Local-only | 0.761 | 0.286 | 0.283 | −0.19 |
| Federated, no DP | 0.814 | 0.266 | 0.259 | −0.06 |
| Clipping only (not private) | 0.813 | 0.330 | 0.266 | +1.48 |
| ε = 8 | 0.811 | 0.329 | 0.265 | +1.48 |
| ε = 3 | 0.809 | 0.330 | 0.266 | +1.49 |
| ε = 1 | 0.799 | 0.335 | 0.267 | +1.55 |

- **The raw private model badly understates risk.** +1.49 means the odds of death are about 4.4 times what it predicts.
- **Clipping does it, not noise.** The clipping-only control shows the same damage.
- **Each hospital's own intercept repairs about 90% of it** (log-loss cost +0.065 → +0.007 at ε = 3), and it never leaves the hospital.
- **The ranking loss is small but can't be repaired on site:** −0.004 AUROC at ε = 3, −0.014 at ε = 1.
- **Joining still pays for the smallest quarter** at ε = 3: log loss −0.024 (−0.051 to −0.002) against their own local models, an interval close to 0.

This synthetic network favours an own-intercept repair: one hidden severity drives every feature, and baseline risks differ between hospitals by design. A check on a second synthetic network (22 smaller hospitals, 2 seeds, ε = 3; [results](../results/clip_norm_check_synthetic.md)) found that the result depends on the clip norm, which stays at 1.0 for the real-data run. The raw log-loss cost was +0.035 at clip norm 0.5 and +0.022, +0.011 and +0.005 at 1, 2 and 5, with no visible AUROC price. On that network the own intercept repaired only about a third of the cost at clip norm 1, so hypothesis 3 held on one synthetic network and not on the other.

*Supporting experiments: 15 synthetic hospitals, 3 seeds ([full output](../results/demo_results.md)).* Each arm's learning rate was tuned on federated validation loss, and each model's intercept was then recalibrated on validation data.

| Arm (mean ± SD, 3 seeds) | Pooled AUROC | Worst-hospital AUROC | ε (max) |
| --- | --- | --- | --- |
| E1 local-only | 0.646 ± 0.005 | 0.487 ± 0.015 |  |
| E2 centralised | 0.735 ± 0.012 | 0.611 ± 0.013 |  |
| E3 flat FedAvg | 0.742 ± 0.004 | 0.621 ± 0.002 |  |
| E5 hierarchical + secure aggregation | 0.729 ± 0.004 | 0.601 ± 0.011 |  |
| E10 E5 + site intercepts | 0.748 ± 0.003 | 0.601 ± 0.011 |  |
| E7 patient-level DP | 0.714 ± 0.018 | 0.602 ± 0.039 | 8 |
| E7 patient-level DP | 0.698 ± 0.004 | 0.555 ± 0.062 | 3 |
| E11 E7 + site intercepts | 0.718 ± 0.005 | 0.555 ± 0.062 | 3 |
| E7 patient-level DP | 0.643 ± 0.058 | 0.506 ± 0.083 | 1 |

Federated training beats local-only training by about 0.10 AUROC, and centralised and flat federated training are within seed noise of each other. The hierarchy costs a little (0.729 against 0.742), and secure aggregation leaves the model unchanged (E5 equals E4). DP arms choose their learning rate on a public synthetic proxy network and then train once on the hospitals, so ε covers the only private run; tuning on private validation data instead scored 0.710 at ε = 3 but would have spent up to ε = 9. Giving each hospital its own intercept, fitted and kept on site, raised pooled AUROC by about 0.02 without sharing anything new. Calibration slopes stay near 0.75: with about 3 deaths per feature these small models overfit, and real eICU has far more events per feature.

**The quality gate (E8, 5 seeds; [results](../results/e8_e12_5_seeds.md)).** The gate excluded all four hospitals with injected faults and no clean one. The faults did not lower AUROC: on the clean hospitals, the model trained with the faulty sites scored 0.787 ± 0.004, against 0.779 ± 0.004 with no faults and 0.771 ± 0.006 with the gate on. What the faults did, in every seed, was shift calibration in the large (by −0.06 to −0.08) and raise the Brier score; the gate removed that shift. On synthetic data, then, the faults mattered for calibration, not ranking.

**Audits.** With noise off the one-run audit finds ε ≥ 1.63, so it has the power to detect leakage; at ε = 1 it finds ε ≥ 0 (no violation). Membership-inference (LiRA) AUC fell from 0.577 without DP to 0.492 at ε = 3, and DP noise stopped the exact reconstruction of a single patient's gradient. Without DP, the networked federation reproduces the simulator's weights to 10⁻⁶.

## Evaluation plan and success criteria

Each experiment answers one question. The success criteria are written down before the real-data runs, so results cannot quietly move the goalposts.

| ID | Setting | Question | Success criterion |
| --- | --- | --- | --- |
| E13 | Local-only, federated, clipping only and ε = 8, 3, 1, each scored raw and with three recalibrations | What does patient-level DP cost each hospital in calibration and ranking, and what can it repair on site? | The five hypotheses above, each judged as written |
| E1 / E2 | Local-only / centralised | Lower and upper bounds | Reference points only |
| E3 / E4 | Flat FedAvg / hierarchical | What the hierarchy costs | E4 within 0.02 AUROC of E3, using fewer national rounds |
| E5 | E4 + per-region secure aggregation | Does secure aggregation cost accuracy? | Same weights as E4 to 10⁻⁶ |
| E6 | DP on all stays (record level) | How much weaker is record-level DP for multi-stay patients? | Reported with a patient-level attacker |
| E7 | Patient-level DP, ε = 1, 3, 8 | Privacy–utility curve; who pays | At ε = 3, pooled AUROC drop ≤ 0.05; worst-hospital AUROC reported |
| E8 | Four faulty sites ± quality gate | Harmonisation errors versus DP noise | Gate catches all 4 fault types with no false alarms on clean sites |
| E9 | Thin regions merged versus kept | Collusion margin versus utility | Trade-off reported |
| E10 / E11 | E5 / E7 at ε = 3 + each hospital's own intercept | Does a local baseline risk help? | Comparison reported |
| E12 | Each hospital releases DP synthetic data once; one model on the pooled rows | Synthetic data versus federated versus central at equal ε | Comparison reported |
| CDS | CDS Hooks service on test patients | Does the model reach the workflow? | Valid card for every test request; p95 response under 500 ms on a laptop |

**Metrics.** AUROC and AUPRC per hospital, region and pooled; log loss, Brier score, calibration in the large (the calibration intercept with the slope fixed at 1), calibration slope and ECE (10 bins with about equal numbers of patients); worst-hospital AUROC (among hospitals with at least 5 test deaths); for each federated arm, its difference from centralised training seed by seed; ε, δ, accountant and unit of privacy; LiRA AUC and true-positive rate at 0.1% false positives; the one-run ε lower bound; bytes moved per hospital node.

**Protocol.** Patient-level 60/20/20 train/validation/test splits inside each hospital, the same in every arm. Five seeds per arm; a seed changes the training randomness, not the splits, so the spread over seeds shows how much training varies, not how much the test set could. Model chosen at the best federated-validation round, by the same rule for every arm, then its intercept recalibrated on validation data through secure aggregation. Non-private arms tune learning rates on validation data. DP arms tune on a public synthetic proxy network, so their ε covers a single private training run; every run is logged in the ledger. E13 makes no hidden use of validation data: training stops at a fixed round, learning rates come from the proxy network, and validation patients are used only to fit the recalibrations. Privacy audits must pass: the one-run lower bound may never exceed the claimed ε, and the noise-off run must exceed 0.5.

## Timeline

*Diagram: Experiments on real eICU start only after every member is credentialed (Project roadmap · course weeks 6–13)*

Weeks 1–5 go to individual work: four quizzes and the Assignment 1 literature review. Graded project milestones are the proposal (15%, week 8), the demo (20%, week 12), and the documentation (10%) and individual oral defence (20%) in week 13.

## Team roles, resources and budget

Each member owns one layer and must also be able to explain the other two in the oral defence.

| Role | Owns | Code modules |
| --- | --- | --- |
| A: Standards and data | eICU and FHIR adapters, LOINC/UCUM mapping, Athena vocabularies, quality gate, cohort | `adapters/`, `vocab.py`, `dq.py`, `cohort.py` |
| B: Privacy and learning | Hierarchical FL, secure aggregation, DP-SGD, ledger, CDS Hooks service | `fl.py`, `secagg.py`, `dp.py`, `ledger.py` |
| C: Evaluation and audit | Audits, metrics, seeds and statistics, demo script, documentation | `audit/`, `metrics.py`, `experiments.py` |

A two-person team splits role C between A and B. Modules added since the first draft still need an owner: the hospital node service and coordinator (`node_service.py`, `coordinator.py`, `pki.py`), the policy and query layers (`policy.py`, `query.py`), the core study (`calstudy.py`) and DP synthetic data (`dpsynth.py`).

**Resources.** Laptops are enough: the synthetic demo runs in about 5 minutes on two CPU cores. Each member needs PhysioNet credentials. The software stack is open source: Python, DuckDB, PyTorch, Opacus, the `cryptography` library, and FastAPI with uvicorn for the hospital services. Code lives in a GitHub repository with a pre-commit hook that blocks data files.

**Budget.** No cost. There is no cloud compute, paid data or licensed software.

## Risks and mitigations

| Risk | Likelihood | Mitigation |
| --- | --- | --- |
| A member's PhysioNet credentialing is late | Medium | Apply in week 1. Members without access work on the open demo, synthetic data and audit code |
| DP makes the model useless at small hospitals | Medium–high | Simple models, an ε sweep up to 8, minimum hospital size. E13 fixes the smallest quarter in advance and tests whether joining still pays for it; a collapse at small sites is reported as a finding |
| The calibration cost depends on the clip norm | High | The clip norm is fixed at 1.0 before the run, as the hypotheses assume; the synthetic clip-norm check is reported as a limit, not tuned on real data |
| Quality-gate thresholds exclude too many real hospitals | Medium | Thresholds follow DataQualityDashboard defaults; calibrate on the open demo and report every exclusion |
| eICU has no calendar dates; stay order is assumed | Medium | Use first stay per patient. Document the assumption and test sensitivity |
| Real-data run fails on schema details or runs out of resources | Medium | Validate on the open eICU demo first; the pipeline reads the PhysioNet file layout directly. The script first checks every column it reads (header lines only), free disk and memory, and a rerun carries on from the step that failed. It was rehearsed on synthetic files in eICU's layout |
| A shared summary reveals a hospital | Low, but severe | `harmonifl share` writes aggregates only: small cells suppressed, and every hospital average in E13's summary rests on at least 4 hospitals |
| Credentialed data leaks to an online AI tool | Low, but severe | Written team rule; AI sees code and synthetic data only; data stays outside synced folders; pre-commit guard |
| A member cannot explain AI-assisted code in the oral defence | Medium | Weekly code walkthroughs and the step-by-step tutorial ([docs/20](../20-tutorial.md)). Each member rebuilds one module from scratch and answers the defence question bank |
| Scope creep: trusted hardware, blockchain, dashboards | High | Explicit non-goals list; the dashboard is a static report generated from the ledger. The system is built; the remaining work is the real-data run and the write-up |

## Feasibility, socioeconomic impact and ethics

**Feasibility.** The prototype is feasible: it runs on a laptop in minutes. The real-data script was rehearsed on synthetic files in eICU's layout at 10% and 22% of eICU's stays, on 2 cores and 7.8 GiB of memory. No step needed more than 1.8 GiB, and extrapolated to eICU's size the whole script takes at most about 5 to 6 hours on 2 cores ([docs/12](../12-real-eicu-runbook.md)). A real deployment is a different matter. It needs network links between hospitals, legal agreements, staff to maintain terminology mappings, and agreement on who runs the aggregators. Our results do not capture those costs, and the discussion will say so.

**Who benefits.** Small hospitals gain the most from joining. On the 40-hospital synthetic network, hospitals averaged AUROC 0.761 alone and 0.814 federated (0.809 at ε = 3). The on-site repair leaves the smallest quarter a slightly larger remaining cost than the average hospital (log loss +0.011, interval +0.004 to +0.019, against +0.007 for all hospitals at ε = 3), and joining beat going alone for them by an interval close to 0. Equity and privacy can pull in opposite directions, so the trade-off must be reported hospital by hospital rather than averaged away.

**Risks of harm.**

- Privacy numbers can give false reassurance if read without their unit and threat model.
- A private model that understates risk, as the raw one did on synthetic data, could falsely reassure clinicians. This is why E13 measures calibration hospital by hospital.
- A model trained on US data from 2014–2015 may not transfer to Canadian ICUs today.
- A risk score in the EHR can invite automation bias. The CDS card therefore shows its inputs, its validation scope and that it is a research prototype.

**Ethics.** We use only de-identified data under the PhysioNet agreement, make no re-identification attempts, and publish code and synthetic data only.

## References

Entries without \[verify\] were checked by the AI assistant against the source on December 23, 2026: title, authors, venue and every detail this draft cites. Entries marked \[verify\] were not checked against their source. The team still checks every entry by hand before submission. Numbers 1–23 are kept from the first draft, because the term kit's reading list uses them; 24–27 were added in this revision.

1. Abadi M, Chu A, Goodfellow I, et al. Deep learning with differential privacy. ACM CCS 2016. \[verify\]
2. Bonawitz K, Ivanov V, Kreuter B, et al. Practical secure aggregation for privacy-preserving machine learning. ACM CCS 2017. \[verify\]
3. Carlini N, Chien S, Nasr M, Song S, Terzis A, Tramèr F. Membership inference attacks from first principles. IEEE S&P 2022. \[verify\]
4. Dayan I, Roth HR, Zhong A, et al. Federated learning for predicting clinical outcomes in patients with COVID-19. Nature Medicine 2021;27:1735–1743. \[verify\]
5. European Data Protection Board. Opinion 28/2024 on certain data protection aspects related to the processing of personal data in the context of AI models. December 2024. \[verify\]
6. Hatamizadeh A, Yin H, Molchanov P, et al. Do gradient inversion attacks make federated learning unsafe? IEEE Transactions on Medical Imaging 2023. \[verify\]
7. HL7 International. CDS Hooks specification. [cds-hooks.hl7.org](https://cds-hooks.hl7.org/) \[verify\]
8. HL7 International. FHIR R4. [hl7.org/fhir/R4](https://hl7.org/fhir/R4/) \[verify\]
9. HL7 International. FHIR to OMOP Implementation Guide (Vulcan), v1.0.0, 2026. \[verify\] [hl7.org/fhir/uv/omop](https://hl7.org/fhir/uv/omop/)
10. Hripcsak G, Duke JD, Shah NH, et al. Observational Health Data Sciences and Informatics (OHDSI): opportunities for observational researchers. Studies in Health Technology and Informatics 2015;216:574–578. \[verify\]
11. Kaissis G, Ziller A, Passerat-Palmbach J, et al. End-to-end privacy preserving deep learning on multi-institutional medical imaging. Nature Machine Intelligence 2021;3:473–484. \[verify\]
12. Liu L, Zhang J, Song SH, Letaief KB. Client-edge-cloud hierarchical federated learning. IEEE ICC 2020. \[verify\]
13. McMahan B, Moore E, Ramage D, Hampson S, Agüera y Arcas B. Communication-efficient learning of deep networks from decentralized data. AISTATS 2017. \[verify\]
14. NIST. SP 800-226: Guidelines for evaluating differential privacy guarantees. March 2025. \[verify\]
15. Ontario. Personal Health Information Protection Act, 2004 (PHIPA). \[verify\]
16. Pati S, Baid U, Edwards B, et al. Federated learning enables big data for rare cancer boundary detection. Nature Communications 2022;13:7346. \[verify\]
17. Pfohl SR, Dai AM, Heller K. Federated and differentially private learning for electronic health records. Machine Learning for Health (ML4H) at NeurIPS 2019, extended abstract. [arXiv:1911.05861](https://arxiv.org/abs/1911.05861)
18. Pollard TJ, Johnson AEW, Raffa JD, et al. The eICU Collaborative Research Database, a freely available multi-center database for critical care research. Scientific Data 2018;5:180178. \[verify\]
19. Rieke N, Hancox J, Li W, et al. The future of digital health with federated learning. npj Digital Medicine 2020;3:119. \[verify\]
20. Sheller MJ, Edwards B, Reina GA, et al. Federated learning in medicine: facilitating multi-institutional collaborations without sharing patient data. Scientific Reports 2020;10:12598. \[verify\]
21. Steinke T, Nasr M, Jagielski M. Privacy auditing with one (1) training run. NeurIPS 2023. \[verify\]
22. Teo ZL, Jin L, Li S, et al. Federated machine learning in healthcare: a systematic review on clinical applications and technical architecture. Cell Reports Medicine 2024;5(2):101419. [doi:10.1016/j.xcrm.2024.101419](https://doi.org/10.1016/j.xcrm.2024.101419)
23. Yousefpour A, Shilov I, Sablayrolles A, et al. Opacus: user-friendly differential privacy library in PyTorch. arXiv:2109.12298, 2021. \[verify\]
24. Kerkouche R, Ács G, Castelluccia C, Genevès P. Privacy-preserving and bandwidth-efficient federated learning: an application to in-hospital mortality prediction. ACM Conference on Health, Inference, and Learning (CHIL) 2021. [doi:10.1145/3450439.3451859](https://doi.org/10.1145/3450439.3451859) (checked against the open-access HAL copy, hal-03160473)
25. Tertulino R, Alencar L, Almeida R. Protocol choices matter more than the aggregation algorithm: federated learning for in-hospital mortality prediction in care-unit and multi-hospital federations. Preprint, 2026. [arXiv:2610.17265](https://arxiv.org/abs/2610.17265)
26. Vatani H, Ebrahimi Atani R. FedSelect-ME: a secure multi-edge federated learning framework with adaptive client scoring. Preprint, 2025. [arXiv:2511.01898](https://arxiv.org/abs/2511.01898)
27. Zhang H, Li X, Sen P, Roukos S, Hashimoto T. A closer look at the calibration of differentially private learners. NeurIPS 2022 workshop on Algorithmic Fairness through the Lens of Causality and Privacy. [arXiv:2210.08248](https://arxiv.org/abs/2210.08248)
