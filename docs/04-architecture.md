> Historical design notes. See the current [course report](course/report.md), [proposal](course/proposal.md) and [demo instructions](course/runbook.md).

# 4. Architecture

## Who runs what

There are separate hospitals. Each one would install one piece of software, the **HarmoniFL node**, inside its firewall next to its existing EHR. The network running the study (for example a university or a health network) operates the **regional aggregators** and the **national coordinator**.

```mermaid
flowchart TB
  subgraph H["One hospital, inside its firewall"]
    EHR["Hospital EHR<br/>(already in use)"]
    AD["Data adapter<br/>OMOP + quality check"]
    TR["Local trainer<br/>DP-SGD"]
    RC["Risk card service<br/>CDS Hooks"]
    SC["Steward console<br/>(planned)"]
    EHR --> AD --> TR
    EHR <--> RC
    TR -- final model --> RC
  end
  RA["Regional aggregator<br/>sees masked sums only"]
  OH["Other hospitals<br/>same node installed"]
  NC["National coordinator<br/>combines regions each round"]
  ST["Study team<br/>sets task and privacy budget"]
  TR <-- "masked update / new model" --> RA
  OH <--> RA
  RA <--> NC
  ST --> NC
```

The only connection that leaves a hospital is the trainer's link to its region: masked updates out, the combined model back. Pass/fail quality results and noisy counts also leave, as described in the [pipeline](05-pipeline.md).

## Who uses which part

| Person | Uses | What they do |
|---|---|---|
| Hospital IT | The node | Installs it once and points it at an export from the EHR (eICU-style tables or FHIR R4) |
| Privacy officer / data steward | Steward console (planned) and the ledger | Approves each study, reads what was released and how much privacy budget was spent |
| Clinician | Risk card | Sees the risk inside the EHR they already use; doesn't need to know FL exists |
| Study team | Coordinator | Picks what to predict, the cohort, the model and the privacy budget |

So the product has two parts: the node each hospital installs, and the coordinator the network runs.

## Hierarchy

- **Hospital → region → nation**, following eICU's US census regions (Midwest, Northeast, South, West). Hospitals with an unknown region go into their own group.
- **Regional rounds:** each national round can run several regional rounds first (HierFAVG). `region_rounds` controls this.
- **Thin regions:** secure aggregation needs at least `min_k` hospitals in a group (default 3). A thin region is either merged into the smallest neighbouring group (`thin_policy="merge"`) or kept and flagged (`"keep"`). E9 compares the two.

## Module map

| Box in the diagram | Code |
|---|---|
| Data adapter | `harmonifl/adapters/eicu.py`, `harmonifl/adapters/fhir.py`, `harmonifl/omop.py`, `harmonifl/vocab.py`, `harmonifl/mappings/` |
| Quality check | `harmonifl/dq.py` |
| Dataset builder | `harmonifl/cohort.py` |
| Local trainer | `harmonifl/fl.py` (`Node`, `local_train`), `harmonifl/dp.py` |
| Regional aggregator | `harmonifl/secagg.py`, `harmonifl/fl.py` (`make_groups`, `run`) |
| National coordinator | `harmonifl/fl.py` (`run`), `harmonifl/analytics.py`, `harmonifl/experiments.py` |
| Ledger | `harmonifl/ledger.py` |
| Risk card service | `harmonifl/cds.py` |
| Audits (outside the federation) | `harmonifl/audit/` |
| Synthetic hospitals | `harmonifl/synth.py`, `harmonifl/network.py` |

## What's real today and what isn't

The whole system runs as **one program on one machine**. Each "hospital" is its own DuckDB file plus a Python `Node` object. Secure aggregation uses real cryptography (X25519 key agreement, HKDF, a ChaCha20 stream as the mask generator), but the masked vectors never cross a network.

| Built | Not built yet |
|---|---|
| eICU and FHIR adapters to OMOP | Network connection between hospital nodes and aggregators |
| Per-hospital OMOP databases | Packaging the node so a hospital can install it (e.g. a container) |
| Data-quality gate | Steward console |
| Cohort and features | Dropout recovery in secure aggregation |
| Patient-level DP training | Real EHR integration (the CDS service is tested with synthetic FHIR requests) |
| Per-tier secure aggregation (in process) | |
| Ledger and privacy statement | |
| Audits | |
| CDS Hooks risk card service (a real HTTP service) | |

When describing the project, call it **a simulated federation with the hospital-side parts built**, not a deployed system.

## Toward a realistic deployment

The next architectural step (see [next steps](14-meetings-and-next-steps.md)) is to split the program into separate hospital node processes and a coordinator that talk over the network, with each hospital holding its own policy file. That turns the diagram above into something that can run on separate machines.
