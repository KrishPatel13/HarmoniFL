> Historical design notes. See the current [course report](report.md), [proposal](proposal.md) and [demo instructions](runbook.md).

# HarmoniFL: a standards-first, privacy-audited hospital federation for ICU risk prediction

Dec 9, 2026 · Shaik Salman Basha

## Status and AI-use disclosure

This is a draft of Assignment 2 (group proposal) for CS792/HLTH612, Winter 2027. Team members: names to be added.

This draft, the literature search behind it and the prototype code were produced with substantial help from a generative AI assistant (Claude). Under the course GenAI policy, the team will revise the text, verify every reference, and be ready to explain every claim, design choice and line of code without AI in the individual oral defence.

All results under "Preliminary results" come from a synthetic dataset shaped like eICU. They demonstrate that the software works; they are not clinical evidence.

## Summary

HarmoniFL lets ICU hospitals train one mortality-risk model without any patient record leaving a hospital. It also measures what each privacy and interoperability safeguard costs and protects. Every hospital maps its own data (eICU tables or HL7 FHIR R4) into the OMOP Common Data Model with LOINC and UCUM codes, then checks its own data quality and shares only pass/fail results.

The network trains the model hospital → census region → nation (hierarchical federated learning). It protects that training with secure aggregation and patient-level differential privacy. It then attacks its own guarantees and records every release in a tamper-evident privacy ledger. The final model returns to clinicians as an HL7 CDS Hooks decision-support service.

We use eICU-CRD, which covers 208 US hospitals tagged by census region, so the hospital → region → nation structure is real rather than invented.

## Problem and significance

Hospitals hold the data a robust ICU risk model needs, but privacy law (Ontario's PHIPA, HIPAA, GDPR), institutional risk and data-sharing agreements keep raw records where they are. Federated learning (FL) trains a shared model where the data lives. Yet only 5.2% of 612 healthcare FL studies in a 2024 systematic review described real-world use (Teo et al., 2024). The barriers it names are infrastructure, governance and data harmonisation, not algorithms.

Three failure modes explain the gap:

- **Sites encode the same thing differently.** Local lab names, µmol/L versus mg/dL, Fahrenheit versus Celsius, and deaths recorded only in the ICU. Secure aggregation then hides a faulty site from the coordinator, so bad data silently shapes the shared model.
- **FL alone is not private.** Model updates can reveal patient records through gradient inversion (Hatamizadeh et al., 2023), and released models can leak who was in the training set through membership inference (Carlini et al., 2022).
- **Privacy claims are rarely checkable.** Papers often omit the privacy budget (ε, δ), the unit of privacy, or any test that the protection actually works.

HarmoniFL is significant because it shows, with numbers, how standards work (OMOP, FHIR, LOINC) and privacy engineering interact. It gives Canadian health networks weighing FL a reference architecture with its costs stated rather than assumed.

## Specific aims

1. **Standards-first harmonisation.** Each hospital converts its native format (eICU tables or FHIR R4 NDJSON) to OMOP CDM 5.4 with LOINC and UCUM codes. Measured by mapping coverage, unit conformance, and whether the two ingest paths produce identical OMOP data.
2. **Privacy-protected hierarchical federation.** Train hospital → census region → nation, with secure aggregation inside each region and patient-level DP-SGD inside each hospital. Measured by AUROC, calibration and worst-hospital AUROC against local-only and centralised baselines, across a privacy budget sweep.
3. **Accountability by design.** A data-quality gate runs before aggregation. Attack-based audits (LiRA membership inference, a one-run canary audit and a gradient-inversion probe) run as acceptance tests. A hash-chained ledger generates the privacy statement. Measured by faults caught, audit results and ledger integrity.
4. **Decision support in the clinical workflow.** Serve the final model as an HL7 CDS Hooks service on the `patient-view` hook. It reads FHIR Observations and returns a risk card with its inputs and caveats. Measured by valid cards on test patients and response time.

## Innovation

Each building block exists on its own. FL with differential privacy on eICU was studied across 31 hospitals by Pfohl et al. (2019), and FL has run on OMOP research networks. Hierarchical FL with privacy has been simulated on generic data. To our knowledge, no prior work combines them as follows:

- **Quality gate before secure aggregation.** Secure aggregation stops the coordinator from inspecting any one site's update. So fault detection moves into the hospital, before anything is aggregated.
- **Per-tier secure aggregation on a real hierarchy.** eICU's census regions include a thin Northeast region, which tests the collusion risk of a region with few hospitals.
- **Patient-level privacy by design.** One ICU stay per patient makes per-example DP equal to per-patient DP. A second experiment shows how much weaker record-level DP is when patients have several stays.
- **Audits as acceptance tests.** No privacy claim enters the ledger without an attack result next to it.
- **Harmonisation errors versus DP noise.** We measure both as competing sources of utility loss. To our knowledge, no published study reports this comparison.

## Approach 1: data, terminologies and standards

**Data.** The main dataset is eICU-CRD v2.0 (Pollard et al., 2018): about 200,000 ICU stays from 208 US hospitals in 2014–2015. Its hospital table records region, teaching status and bed size. Development and the public repository use only open data: the eICU demo, MIMIC-IV demo (raw, FHIR and OMOP versions) and a synthetic generator with eICU's schema. Individual credentials would be needed for any controlled-data work.

**Cohort.** Adults (18 or older), first ICU stay of at least 24 hours, known discharge status. The label is death in hospital. Features are 11 labs and 7 vital signs from the first 24 hours, plus age and sex. Discharge-coded diagnoses are excluded because they leak the outcome.

| Standard | Role in HarmoniFL |
| --- | --- |
| OMOP CDM 5.4 | Common analytic model inside every hospital node (one DuckDB database each) |
| HL7 FHIR R4 | Exchange format for some hospitals; input to the CDS Hooks service |
| LOINC | Codes for the 18 measurements, e.g. 2160-0 serum creatinine, 8867-4 heart rate |
| UCUM | Units and conversions, e.g. µmol/L to mg/dL for creatinine |
| OHDSI vocabularies (Athena) | Map LOINC/UCUM codes to standard concept IDs; local IDs are used until loaded |
| SNOMED CT and ICD | Stretch: map eICU ICD-9 admission diagnoses to SNOMED CT standard concepts through OMOP mappings |
| HL7 CDS Hooks | Delivers the risk score into the clinician's EHR view |
| IHE PIXm/PDQm (discussion) | Patient-identity matching that cross-site privacy accounting would need in a real deployment |

The FHIR-to-OMOP mapping follows the HL7 FHIR-to-OMOP ("Vulcan") guidance. Only final, amended or corrected Observations are mapped. LOINC codes are preferred, and local codes go through a source-to-concept map. Canadian hospitals code diagnoses in ICD-10-CA and CCI (CIHI), so porting to Canada needs Canada-specific maps. We list that as a limitation.

## Approach 2: privacy, security and governance

The privacy guarantee lives inside each hospital: patient-level DP-SGD (Opacus, RDP accountant, δ = 10⁻⁵). Secure aggregation adds protection against curious aggregators, and the audits test both.

| Adversary | What they can see | Protection |
| --- | --- | --- |
| Curious regional aggregator | Masked updates from its hospitals | Pairwise-masking secure aggregation (X25519 key agreement, ChaCha20 masks); refuses regions with fewer than k hospitals |
| Curious national coordinator | Regional sums, quality-gate pass/fail flags, DP counts | Never receives a single hospital's update |
| External model user | The released model | Patient-level DP; audited with LiRA membership inference |
| Regional aggregator colluding with all but one hospital in a thin region | That hospital's update, unmasked | Only local DP remains; quantified in experiment E9 |

Out of scope: hospitals that deliberately poison the model, side-channel attacks, trusted hardware, and network transport security.

**Governance.** We follow the PHIPA principle that the custodian keeps personal health information and only protected aggregates leave. In line with EDPB Opinion 28/2024, we treat model updates and weights as personal information unless DP and attack evidence support anonymity. Under the PhysioNet credentialed data use agreement, access is individual and no credentialed data goes to online services, AI assistants included. Only aggregate, small-cell-suppressed summaries leave a team member's machine. We will ask the instructors whether research-ethics review is needed for de-identified credentialed data.

## Approach 3: architecture and preliminary results

*Diagram: Patient rows stay inside each hospital; only masked updates move up (HarmoniFL architecture · hospital, region and national tiers)*

Each hospital runs the whole pipeline inside its own boundary; the privacy guarantee (accented) is applied before anything leaves. Regions with fewer than three hospitals are merged before secure aggregation.

**Preliminary results.** The prototype runs end to end and passes 29 automated tests. The numbers below come from a synthetic 15-hospital network, averaged over 3 seeds. Each arm's learning rate was tuned on federated validation loss, and each model's intercept was then recalibrated on validation data. They show the software working, not clinical performance.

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

Federated training beats local-only training by about 0.10 AUROC, and centralised and flat federated training are within seed noise of each other. Two regional rounds per national round cost 0.013 AUROC while halving national traffic. Secure aggregation matched plain aggregation to about 10⁻⁸, and the quality gate excluded all four faulty hospitals and no clean one.

On privacy, DP models choose their learning rate on a public synthetic proxy network and then train once on the hospitals, so ε = 3 covers the only private run. Tuning on private validation data instead scored 0.710 but would have spent up to ε = 9, so honest accounting costs about 0.01 AUROC. Membership-inference AUC fell from 0.577 without DP to 0.492 at ε = 3, and DP noise stopped the exact single-patient reconstruction.

Giving each hospital its own intercept, fitted and kept on site, raised pooled AUROC by about 0.02 without sharing anything new. Calibration slopes stay near 0.75. The synthetic network has only about 3 deaths per feature, so these small models overfit; real eICU will have roughly 20 times more events per feature.

## Evaluation plan and success criteria

Each experiment answers one question. The success criteria are written down before the real-data runs, so results cannot quietly move the goalposts.

| ID | Setting | Question | Success criterion |
| --- | --- | --- | --- |
| E1 / E2 | Local-only / centralised | Lower and upper bounds | Reference points only |
| E3 / E4 | Flat FedAvg / hierarchical | What the hierarchy costs | E4 within 0.02 AUROC of E3, using fewer national rounds |
| E5 | E4 + per-region secure aggregation | Does secure aggregation cost accuracy? | Same weights as E4 to 10⁻⁶ |
| E6 | DP on all stays (record level) | How much weaker is record-level DP for multi-stay patients? | Reported with a patient-level attacker |
| E7 | Patient-level DP, ε = 1, 3, 8 | Privacy–utility curve; who pays | At ε = 3, pooled AUROC drop ≤ 0.05; worst-hospital AUROC reported |
| E8 | Four faulty sites ± quality gate | Harmonisation errors versus DP noise | Gate catches all 4 fault types with no false alarms on clean sites |
| E9 | Thin regions merged versus kept | Collusion margin versus utility | Trade-off reported |
| CDS | CDS Hooks service on test patients | Does the model reach the workflow? | Valid card for every test request; p95 response under 500 ms on a laptop |

**Metrics.** AUROC and AUPRC per hospital, region and pooled; Brier score and calibration slope; worst-hospital AUROC; ε, δ, accountant and unit of privacy; LiRA AUC and true-positive rate at 0.1% false positives; the one-run ε lower bound; bytes sent per tier.

**Protocol.** Patient-level train/validation/test splits inside each hospital. Five seeds per arm. Model chosen at the best federated-validation round, by the same rule for every arm, then its intercept recalibrated on validation data through secure aggregation. Non-private arms tune learning rates on validation data. DP arms tune on a public synthetic proxy network, so their ε covers a single private training run; every run is logged in the ledger. Privacy audits must pass: the one-run lower bound may never exceed the claimed ε, and the noise-off run must exceed 0.5.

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

A two-person team splits role C between A and B.

**Resources.** Laptops are enough: the full synthetic demo runs in about 3 minutes on two CPU cores. Each member needs PhysioNet credentials. The software stack is open source: Python, DuckDB, PyTorch, Opacus and the `cryptography` library. Code lives in a GitHub repository with a pre-commit hook that blocks data files.

**Budget.** No cost. There is no cloud compute, paid data or licensed software.

## Risks and mitigations

| Risk | Likelihood | Mitigation |
| --- | --- | --- |
| A member's PhysioNet credentialing is late | Medium | Apply in week 1. Members without access work on the open demo, synthetic data and audit code |
| DP makes the model useless at small hospitals | Medium–high | Simple models, an ε sweep up to 8, minimum hospital size. A collapse at small sites is reported as a finding |
| Quality-gate thresholds exclude too many real hospitals | Medium | Thresholds follow DataQualityDashboard defaults; calibrate on the open demo and report every exclusion |
| eICU has no calendar dates; stay order is assumed | Medium | Use first stay per patient. Document the assumption and test sensitivity |
| Real-data run fails on schema details | Medium | Validate on the open eICU demo first; the pipeline reads the PhysioNet file layout directly |
| Credentialed data leaks to an online AI tool | Low, but severe | Written team rule; AI sees code and synthetic data only; data stays outside synced folders; pre-commit guard |
| A member cannot explain AI-assisted code in the oral defence | Medium | Weekly code walkthroughs. Each member rebuilds one module from scratch and answers the defence question bank |
| Scope creep: trusted hardware, blockchain, dashboards | High | Explicit non-goals list; the dashboard is a static report generated from the ledger |

## Feasibility, socioeconomic impact and ethics

**Feasibility.** The prototype is feasible: it runs on a laptop in minutes. A real deployment is a different matter. It needs network links between hospitals, legal agreements, staff to maintain terminology mappings, and agreement on who runs the aggregators. Our results do not capture those costs, and the discussion will say so.

**Who benefits.** Small hospitals gain the most. In the synthetic preliminary run, local-only training reached AUROC 0.646, while federated training reached 0.742 (means over 3 seeds). But DP costs fall hardest on those same small sites: at ε = 1, the worst hospital's AUROC fell to 0.51 ± 0.08. Equity and privacy pull in opposite directions, so the trade-off must be made explicit rather than averaged away.

**Risks of harm.**

- Privacy numbers can give false reassurance if read without their unit and threat model.
- A model trained on US data from 2014–2015 may not transfer to Canadian ICUs today.
- A risk score in the EHR can invite automation bias. The CDS card therefore shows its inputs, its validation scope and that it is a research prototype.

**Ethics.** We use only de-identified data under the PhysioNet agreement, make no re-identification attempts, and publish code and synthetic data only.

## References

Check every entry against the original before submission; items marked \[verify\] came from AI-assisted search and were not checked by hand.

1. Abadi M, Chu A, Goodfellow I, et al. Deep learning with differential privacy. ACM CCS 2016.
2. Bonawitz K, Ivanov V, Kreuter B, et al. Practical secure aggregation for privacy-preserving machine learning. ACM CCS 2017.
3. Carlini N, Chien S, Nasr M, Song S, Terzis A, Tramèr F. Membership inference attacks from first principles. IEEE S&P 2022.
4. Dayan I, Roth HR, Zhong A, et al. Federated learning for predicting clinical outcomes in patients with COVID-19. Nature Medicine 2021;27:1735–1743.
5. European Data Protection Board. Opinion 28/2024 on certain data protection aspects related to the processing of personal data in the context of AI models. December 2024.
6. Hatamizadeh A, Yin H, Molchanov P, et al. Do gradient inversion attacks make federated learning unsafe? IEEE Transactions on Medical Imaging 2023.
7. HL7 International. CDS Hooks specification. [cds-hooks.hl7.org](https://cds-hooks.hl7.org/)
8. HL7 International. FHIR R4. [hl7.org/fhir/R4](https://hl7.org/fhir/R4/)
9. HL7 International. FHIR to OMOP Implementation Guide (Vulcan), v1.0.0, 2026. \[verify\] [hl7.org/fhir/uv/omop](https://hl7.org/fhir/uv/omop/)
10. Hripcsak G, Duke JD, Shah NH, et al. Observational Health Data Sciences and Informatics (OHDSI): opportunities for observational researchers. Studies in Health Technology and Informatics 2015;216:574–578.
11. Kaissis G, Ziller A, Passerat-Palmbach J, et al. End-to-end privacy preserving deep learning on multi-institutional medical imaging. Nature Machine Intelligence 2021;3:473–484.
12. Liu L, Zhang J, Song SH, Letaief KB. Client-edge-cloud hierarchical federated learning. IEEE ICC 2020.
13. McMahan B, Moore E, Ramage D, Hampson S, Agüera y Arcas B. Communication-efficient learning of deep networks from decentralized data. AISTATS 2017.
14. NIST. SP 800-226: Guidelines for evaluating differential privacy guarantees. March 2025.
15. Ontario. Personal Health Information Protection Act, 2004 (PHIPA).
16. Pati S, Baid U, Edwards B, et al. Federated learning enables big data for rare cancer boundary detection. Nature Communications 2022;13:7346.
17. Pfohl SR, Dai AM, Heller K. Federated and differentially private learning for electronic health records. arXiv:1911.05861, 2019.
18. Pollard TJ, Johnson AEW, Raffa JD, et al. The eICU Collaborative Research Database, a freely available multi-center database for critical care research. Scientific Data 2018;5:180178.
19. Rieke N, Hancox J, Li W, et al. The future of digital health with federated learning. npj Digital Medicine 2020;3:119.
20. Sheller MJ, Edwards B, Reina GA, et al. Federated learning in medicine: facilitating multi-institutional collaborations without sharing patient data. Scientific Reports 2020;10:12598.
21. Steinke T, Nasr M, Jagielski M. Privacy auditing with one (1) training run. NeurIPS 2023.
22. Teo ZL, Jin L, Liu N, et al. Federated machine learning in healthcare: a systematic review on clinical applications and technical architecture. Cell Reports Medicine 2024;5(2):101419.
23. Yousefpour A, Shilov I, Sablayrolles A, et al. Opacus: user-friendly differential privacy library in PyTorch. arXiv:2109.12298, 2021.
