# Current limitations and issue status

See the [course report](course/report.md) for measured results and scope. The checklist below records the starting version.

| Area | Course branch status |
|---|---|
| Separate processes | Five policy-controlled processes and loopback TCP demonstrated. A CPU Dockerfile is included. Real hospital networks, CUDA execution and Docker execution remain unvalidated. |
| Consent and release | Purpose-specific local opt-in, eligibility or noisy count, blocked export and release limits in the worker demo. No full policy language, formal institutional compliance proof or production identity service. |
| Quality checks | Simulated masked reference sum in the suite, flags only, unmapped code handling fixed. The process demo runs local checks only. |
| Fault study | Five training seeds, matched clean test sites, intercept calibration, separate DP-SGD arm. Exclusion reduced AUROC. |
| Transfer | Six methods and 450 synthetic fits, held-out sites excluded. The small live demo performed below chance. |
| CDS | Explicit ICU encounter, matched subject, minimum time and age, observation filtering tested on synthetic requests. No real EHR or clinical validation. |
| Vocabularies | Local IDs remain the default. No licensed Athena dataset was supplied. |
| Privacy and operations | No end-to-end DP, production transport, recovery from lost workers, clinical approval or administrator console. |
| Real data | No credentialed patient data used. Real-site generalization and applicability remain unknown. |

## Original implementation checklist

Be upfront about these in reports, meetings and the oral defence. Each links to where it is discussed.

## System and deployment

| Gap | Impact | Fix |
|---|---|---|
| Everything runs as one program on one machine | It is a simulated federation, not a deployment | Split into separate hospital node processes and a coordinator that talk over the network ([next steps](14-meetings-and-next-steps.md)) |
| No packaging for hospital install | Can't hand a node to a hospital | Container image for the node |
| No steward console | Privacy officers can't approve studies or browse the ledger in a UI | Build after the node/coordinator split |
| No per-hospital policy file | Rules (small-cell threshold, ε budget, allowed detail, consent) are hard-coded | Machine-readable policy per node (the "express policy" layer) |
| In-process orchestration, not Flower | Not a standard framework | Wrapping `fl.local_train` in a Flower client is a stretch goal |

## Data and harmonisation

| Gap | Impact |
|---|---|
| Synthetic data only so far | Numbers show the software works, not clinical performance |
| eICU stay ordering assumed (discharge year, then hospital stay id) | Unverified on real eICU |
| Race/ethnicity not mapped | Concept 0 |
| Vitals have implicit units in eICU | A Fahrenheit site is caught only by plausibility checks |
| Missing lab units are assumed from eICU's usual unit | Share is reported by the gate; plausibility catches wrong guesses |
| Only an OMOP subset, local concept ids until Athena is loaded | No concept hierarchies yet |

## Data-quality gate ([doc](07-data-quality-gate.md))

| Gap | Impact |
|---|---|
| Network death-share counts summed in plain view in the simulator | Design says secure aggregation; code doesn't use it there |
| Check values leave, including two raw counts that can be under 11 | Breaks the project's own small-cell rule at failing sites |
| E8 is one seed and inconclusive | Can't claim the gate improves accuracy yet |
| Thresholds not calibrated on real eICU | Gate may exclude too many or too few real hospitals |

## Privacy ([doc](09-privacy.md))

| Gap | Impact |
|---|---|
| Secure aggregation has no dropout recovery and assumes an honest-but-curious aggregator | A dropped hospital stalls the round; a malicious aggregator is out of scope |
| A single-hospital group isn't protected by secure aggregation | Flagged as thin; merge or keep (E9) |
| Normalisation statistics are secure-aggregated but not DP | Stated in the ledger |
| Laplace counts use numpy's sampler | Not hardened against floating-point attacks |
| Validation patients are not covered by DP | Round selection and recalibration use them without noise |
| One-run audit uses input canaries and a pure-DP bound | Lower bounds are loose |
| Cross-site patients can lose up to k·ε | Measured by `crosssite-check` on real eICU |
| Learning-rate grid is small (3 values) and DP arms tune on a proxy | The chosen rate may be suboptimal on real data; that's the price of an honest ε |

## Model and evaluation

| Gap | Impact |
|---|---|
| Calibration slope about 0.75 on synthetic data | About 3 deaths per feature; full Platt recalibration overfit (test slope 0.90 → 0.74), so intercept-only is the default |
| Only 3 seeds in the demo | Use 5+ for the report |
| Simple first-24-hour summary features | No trends |

## Decision support ([doc](11-cds-hooks.md))

| Gap | Impact |
|---|---|
| Doesn't wait for hour 24 of the ICU stay | Scores patients the model never saw |
| Encounter start assumed to be ICU admission | Wrong if the EHR passes the hospital encounter |
| Not tested against a real EHR | Synthetic requests only |
| Mortality isn't very actionable at the bedside | Consider a deterioration target |
