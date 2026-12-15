# 1. Vision and problem

## One line

HarmoniFL lets hospitals that can't share patient data train one model together, with privacy a review board can check. ICU mortality is the first test case.

## The problem

- **One hospital rarely has enough patients.** A small or community hospital may see a few hundred ICU stays a year. That is too few to train a reliable risk model on its own. On our synthetic network, hospitals training alone averaged 0.65 AUROC, and the worst one scored 0.49, which is no better than a coin flip.
- **Pooling data is slow or impossible.** Privacy law (Ontario PHIPA, HIPAA in the US, GDPR in Europe), institutional risk and data-sharing agreements keep raw records inside each hospital.
- **Federated learning (FL) is the obvious answer, but it rarely leaves the lab.** A 2024 systematic review of 612 healthcare FL studies found only 5.2% described real-world use (Teo et al., 2024). A 2026 review put it at 3.2% and called the gap "infrastructural and organizational", not algorithmic (Pitsik et al., 2026).

## Why FL stalls in practice: three failure modes

1. **Hospitals record the same thing differently.** Local lab names, creatinine in µmol/L vs mg/dL, temperature in Fahrenheit vs Celsius, deaths recorded only in the ICU. Once updates are masked by secure aggregation, nobody can see a broken site, so bad data can quietly shape the shared model.
2. **FL alone is not private.** A model update can reveal patient records (gradient inversion), and a released model can reveal who was in the training set (membership inference).
3. **Privacy claims are rarely checkable.** Papers often leave out the privacy budget (ε, δ), the unit of privacy, or any test that the protection works.

HarmoniFL treats these three failure modes as the actual engineering problem.

## What HarmoniFL does

Each part answers a reason a hospital says no today:

| Hospital's objection | HarmoniFL's answer | Where |
|---|---|---|
| "Our codes and units differ from yours" | Each hospital converts its data to OMOP CDM 5.4 with LOINC codes and UCUM units, from eICU tables or HL7 FHIR R4 | [Harmonisation](06-harmonisation.md) |
| "Is their data any good?" | A quality check runs inside each hospital before it may join; only the results leave | [Data-quality gate](07-data-quality-gate.md) |
| "Could someone rebuild our patients?" | Patient-level differential privacy (DP-SGD), secure aggregation, and attacks we run against ourselves | [Privacy](09-privacy.md) |
| "Can you show us what was released?" | A hash-chained privacy ledger and a privacy statement generated from it | [Privacy](09-privacy.md) |
| "Who would actually use it?" | An HL7 CDS Hooks service that shows the model as a risk card inside the EHR | [CDS Hooks](11-cds-hooks.md) |

## Research question (Topic 3 in the team's list)

> How close can hospitals that can't share patient data get to a model trained on pooled data, by training one together (federated learning), when each hospital records its data differently and needs a privacy guarantee it can verify?

Short version:

> Can hospitals that can't share patient data train one model together that's nearly as good as pooling the data, with privacy each hospital can verify?

Sub-questions the experiments answer:

- How much does federated training lose compared with pooling (E2 vs E3–E5)?
- What does a regional hierarchy cost (E3 vs E4)? Does secure aggregation cost accuracy (E4 vs E5)?
- What does patient-level DP cost at ε = 1, 3, 8, and who pays (E7, worst-hospital AUROC)?
- Do harmonisation faults hurt as much as DP noise, and does the quality gate help (E8)?
- What happens in thin regions with few hospitals (E9)?
- Does a per-hospital baseline risk fix calibration (E10, E11)?

## Why ICU mortality

- eICU-CRD records it cleanly, so the label is trustworthy.
- There are published federated baselines on eICU to compare against (Pfohl et al., 2019; Tertulino et al., 2026).
- The features are a small set of standard lab and vital measurements, each with a clean LOINC code, which keeps harmonisation tractable and testable.
- eICU covers 208 US hospitals tagged by census region, so the hospital → region → nation structure is real rather than invented.

Mortality is the test load, not the point. Another prediction target could replace it.

## Honest framing (where we'd push back on ourselves)

- **As a product, a bedside mortality card is the weakest part.** ICU mortality scores like APACHE are mostly used to compare ICUs and adjust for case mix, not to change one patient's care. Two ways to make the product stand on its own:
  - make the customer the hospital network, so the platform is the product;
  - switch to a target someone acts on, such as a patient deteriorating in the next few hours.
- **None of the pieces is new on its own.** FL, DP, secure aggregation and OMOP all exist. What is new is the combination: catching bad data inside each hospital before secure aggregation hides it, patient-level DP by construction, audits as acceptance tests, and a measured comparison of harmonisation errors against DP noise.
- **Today it is a simulation.** Everything runs as one program on one machine with synthetic eICU-shaped data. See [Architecture](04-architecture.md) for what is built and what is not.

## What HarmoniFL is not

- Not a clinical tool. Synthetic results are not clinical evidence.
- Not a real multi-hospital deployment (yet).
- Not a defence against malicious hospitals (poisoning), side channels or network attacks. The threat model is honest-but-curious aggregators and outside attackers on the released model.
