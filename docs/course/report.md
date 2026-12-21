# HarmoniFL technical report

**Can training order change the performance of an ICU model at a new hospital?**

CS 792 / HLTH 612 · Winter 2027 · Krish Patel, Shaik Salman Basha and Hrutil Patel

## What we found

Reversing hospital order changed AUROC by **0.023 on average in absolute terms** across 75 paired tests. Forward order won 37 comparisons. Its mean advantage was only 0.004. One synthetic network favoured the reverse order. The evidence supports testing several orders before choosing one. It does not establish a universally superior sequence.

A different experiment detected four injected faults, yet excluding all affected hospitals reduced AUROC. An engineer should ask how much usable information an exclusion removes before treating detection as a model improvement.

All results are simulations. The cohort, training rules and measurement units are specified below. [Reproduction and live demonstration](runbook.md) · [Presentation](HarmoniFL.pdf) · [Proposal and literature](proposal.md)

## How data move

~~~mermaid
flowchart TB
    C[Coordinator] -->|Study ID and public scaling parameters| P
    subgraph Local hospital process
      D[OMOP database in DuckDB] --> Q[Local data quality checks]
      D --> S[Consent for this study]
      Q --> P{Local policy}
      S --> P
      P -->|Approved| F[Local model fitting]
      P -->|Refused| B[No update]
    end
    F -->|Permitted weights| C
    C -->|Final weights| T[Evaluation hospital]
    T -->|AUROC and Brier score| C
~~~

The prototype has three complementary entry points. They answer different questions and have different privacy properties.

| Command | Training and evaluation | Information available to the coordinator |
|---|---|---|
| `federate` | Five processes and local participation rules. Three eligible sources, one blocked source and one evaluation site | Policy flags, permitted feasibility responses, individual weight vectors and summary scores |
| `holdout --extended` | In-process research harness with rotating targets, training orders, FedAvg and comparison baselines | The simulator constructs all fixtures. The pooled baseline intentionally combines generated rows |
| `faults` | In-process hierarchical training with regional masked aggregation and controlled interventions | Reference totals, quality flags, aggregate updates, validation statistics and test metrics |

The Python coordinator builds the synthetic fixtures at startup. Workers use authenticated loopback TCP connections and JSON messages. The prototype does not isolate operating-system permissions, provide encrypted cross-hospital transport or implement a production cluster scheduler. Individual weight vectors may disclose information. Never interpret the loopback demonstration as a secure deployment.

## Local data and permissions

The [eICU adapter](../../harmonifl/adapters/eicu.py) and [FHIR adapter](../../harmonifl/adapters/fhir.py) convert local codes and units to a shared OMOP subset. LOINC identifies measurements, UCUM identifies units and the demonstration uses local concept IDs. The shared vocabulary covers 11 labs and 7 vitals. An unknown lab keeps its raw value locally without a canonical unit. The quality gate can detect the missing mapping and the feature query omits it.

The [cohort query](../../harmonifl/cohort.py) selects first ICU stays for adults with at least 24 hours in the ICU and known discharge disposition. Age uses year of birth. For each measurement the model receives mean, minimum, maximum and a missingness indicator from the first 24 hours. Age and a binary sex indicator bring the total to 74 features. The outcome is in-hospital death for the associated admission. First-stay ordering and demographics are simplified. The generated fixture contains no patients shared between hospitals.

The [worker](../../harmonifl/study_policy.py) reads one validated JSON policy. The synthetic consent table uses a deterministic decision per person for this study. Missing consent, a different purpose or explicit refusal excludes the patient. Feasibility rules allow a noisy count, a yes/no response, or refusal. A noisy answer debits 0.1 from the local count allowance even when suppressed. The yes/no flag has no differential privacy guarantee. A separate rule controls training, weight transfer, minimum size, update limits and quality status. The tests enumerate all 32 combinations of these five training conditions. This is a finite check of the implemented rules, not a proof of institutional compliance.

## Experiment A · Transfer to previously unseen hospitals

We generated three networks using seeds 3, 4 and 5. Each network contained five hospitals. For each target we used only the other four sites for training, standardization and validation. Within each source a fixed 60/20/20 patient split separates training, validation and testing. All eligible patients of the held-out hospital form its test set. The model receives no target feedback. Each seed uses five rounds, a local epoch per round, batch size 32 and an SGD learning rate of 0.1. The final model is scored without recalibration. Six methods × five training seeds × five targets × three networks gives 450 fits.

| Method | Mean AUROC ↑ | Mean Brier ↓ | Earlier-site loss change ↓ |
|---|---:|---:|---:|
| Sequential, ascending hospital ID | 0.7685 | 0.0923 | +0.0007 |
| Sequential, descending ID | 0.7642 | 0.0935 | +0.0046 |
| Sequential, seeded permutation | 0.7651 | 0.0936 | +0.0036 |
| Sample-weighted FedAvg | 0.7567 | 0.1425 | — |
| Centralized pooled reference | 0.7580 | 0.0927 | — |
| Pooled synthetic feature surrogate | 0.7837 | 0.1851 | — |

AUROC measures how often a positive case outranks a negative one. Brier score averages squared probability errors. The highest AUROC coincided with the largest Brier score. The surrogate estimates separate class frequencies and univariate Gaussian feature distributions from each source training set. It approximates marginal missingness but ignores feature dependence and can generate implausible combinations. Its scores cannot establish privacy or clinical realism.

In the last sequential cycle we measured the change in each earlier source’s test log loss between its own update and the end of the cycle. Positive values indicate worsening. The final site has no subsequent updates and is excluded. The small increases do not establish catastrophic forgetting.

| Network seed | Forward | Reverse | Shuffled |
|---|---:|---:|---:|
| 3 | 0.7850 | 0.7654 | 0.7753 |
| 4 | 0.7655 | 0.7487 | 0.7548 |
| 5 | 0.7549 | 0.7787 | 0.7653 |

Each paired comparison holds the network, target, initialization and source minibatch seeds fixed. The mean absolute gap was 0.0234. Matching local epochs does not equalize optimization dynamics. The pooled reference uses centralized minibatches. The training folds overlap and only three independent networks were generated. We report descriptive results without a significance claim.

## Experiment B · Quality and local training noise

We used a separate 15-site synthetic network. Four sites received one fault each, covering a temperature unit mismatch, incorrectly labelled creatinine, unrecognized lab names and incomplete outcome labels. A masked sum supplies the network reference. The quality gate withholds nonzero sensitive counts from the public summary. Rates and pass/fail flags are visible. All arms score the same 11 clean participating sites’ test patients. Ten national rounds each contain two regional rounds. The last round is retained and its intercept is fit on validation patients. Five training seeds use the same generated population.

| Intervention | Mean AUROC ± sample SD | Brier | Calibration slope |
|---|---:|---:|---:|
| Clean reference | 0.779 ± 0.004 | 0.070 | 1.27 |
| Faulty sites included | 0.787 ± 0.004 | 0.069 | 1.26 |
| Faulty sites excluded | 0.771 ± 0.006 | 0.070 | 1.34 |
| Clean data with local DP-SGD, ε target 3 | 0.778 ± 0.010 | 0.072 | 0.79 |

All four injected sites failed the gate, with zero additional exclusions. The faulty arm scored higher than the clean reference. This experiment cannot demonstrate a recoverable harmonization loss. Excluding sites simultaneously changes sample size and distribution. A useful next control is to repair known mappings locally while retaining the same hospitals and compare random exclusions matched for hospital size.

The DP budget models a single local training run using Opacus with δ = 0.00001. Preprocessing, validation, repeated runs, quality decisions and released metrics are outside that budget. Deterministic simulation seeds and a ledger provide reproducibility and traceability. They do not certify end-to-end privacy.

## Experiment C · Independent hospital workers

With default policies, hospitals 1–3 each produced nine permitted updates. Hospital 4 blocked export. Hospital 5 provided scores only. The three-round CPU run yielded AUROCs of **0.318** for equal-site averaging, **0.449** for forward transfer and **0.280** for reverse transfer. All were below chance ranking. The run demonstrates process communication and policy enforcement but fails as a predictive model. This setup differs from A in its consent filter, source selection, public scaling fixture, starting weights, optimizer settings and averaging weights. None of those differences can be singled out as the cause without controlled follow-up.

## Experiment D · Upload costs under a common feature set

A separate five-site synthetic smoke test compared three approaches using the same training and test partitions. The features were age, first-day mean heart rate and first-day mean glucose. Each used public bins and a missing category. All five sites passed the gate and mean row mapping coverage was 100%. No count query was issued. Recorded payloads count uploads only. Fit times include arm preparation and scoring in the local simulator, excluding cohort construction and networking.

| Method | AUROC | Upload bytes | Seconds |
|---|---:|---:|---:|
| Central pooling of binned features | 0.60075 | 2,348 | 0.0038 |
| Federated averaging | 0.60075 | 12,800 | 0.0032 |
| Pooled synthetic features | 0.58234 | 10,240 | 0.0138 |

The small centralized payload represents four bytes per encoded example. Federated averaging transferred 16 double-precision coefficients per site for 20 rounds. The synthetic arm sent 512 generated records per site. On this small fixture, repeated model uploads exceeded the size of the encoded training rows. Raw EHR sizes and network latency would change that comparison.

Each synthetic site used OpenDP with a target ε of 1 for one fixed tree of three label-feature histograms. Adding or removing one first stay changes the combined histogram by three unit counts. The bound applies only to that local histogram release. No DP budget is claimed for the other two arms. The simulator does not model overlapping patients across hospitals. Fresh noise changes the synthetic score. One trial cannot establish superiority or a privacy–utility curve. This benchmark uses a different split and feature set from Experiment A.

## Decision support and boundaries

The secondary CDS Hooks prototype prefers the ICU encounter and may fall back to the first observation when timing is unavailable. It checks the observation window and patient identity, withholds early scores and requires five measurements. It has not been validated against a real EHR or clinical workflow. Do not use any model for care decisions.

The [remaining limitations](../13-known-gaps.md) include clinical validation, formal privacy accounting, cross-site identity, production infrastructure, authenticated governance and deployment. See the [AI-use statement](../../AI_DISCLOSURE.md) before submitting.
