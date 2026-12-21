> Historical design notes. See the current [course report](course/report.md), [proposal](course/proposal.md) and [demo instructions](course/runbook.md).

# 11. Decision support: the HL7 CDS Hooks risk card

## What it does

`harmonifl serve` runs a small HTTP service (FastAPI) that implements the HL7 CDS Hooks `patient-view` hook. When a clinician opens a patient's chart, a CDS Hooks–capable EHR calls the service with the patient's FHIR data. The service builds the same features the federated model was trained on and returns one card with:

- the estimated in-hospital mortality risk;
- how many of the 18 measurements and how many observations were used;
- the model's provenance: model type, number of hospitals, hierarchical FL with secure aggregation, and its privacy guarantee (e.g. patient-level (3.0, 1e-05)-DP);
- a clear "research prototype, not for clinical use" label.

No data is stored. Code: `harmonifl/cds.py`.

## Run it

```bash
harmonifl suite --out runs/demo                     # or harmonifl demo; saves runs/demo/models/*.npz
harmonifl serve --model runs/demo/models/E7_eps3.npz --port 8080
curl localhost:8080/cds-services                    # discovery document
python scripts/cds_demo_request.py                  # sends one synthetic ICU patient, prints the card
```

Two released models are saved by the suite: `E7_eps3.npz` (patient-level DP, ε = 3) and `E5_no_dp.npz`.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/cds-services` | Discovery: one service, hook `patient-view`, with prefetch templates for the Patient, the Encounter and an Observation search for the 18 LOINC codes |
| POST | `/cds-services/harmonifl-icu-mortality` | Takes a CDS Hooks request with `prefetch.patient`, `prefetch.encounter` and `prefetch.observations` (a FHIR Bundle); returns `{"cards": [...]}` |

Behaviour:

- Missing `patient` or `observations` in the prefetch → HTTP 412.
- Fewer than 5 of the 18 measurements present → an info card saying there isn't enough ICU data.
- Only Observations with status final, amended or corrected are used; units are converted to UCUM standard units; implausible values are dropped. This mirrors the training cohort.
- Indicator: `critical` at ≥ 30%, `warning` at ≥ 10%, otherwise `info`. These thresholds are illustrative, not clinically validated.
- CORS is enabled so browser-based EHR simulators (e.g. the CDS Hooks sandbox) can call it.

## Checks

- `tests/test_cds.py`: discovery, a full request, the 412 path, and that features built from FHIR match the cohort features to 1e-6.
- A live call during development returned a card with 7.7% risk from 16 of 18 inputs.

## Known gaps

1. **No 24-hour wait.** The model only saw patients who had been in the ICU for at least 24 hours, but the service scores anyone with 5 or more measurements. A patient at hour 3 gets a risk from 3 hours of data, a case the model never saw. Fix: score only once 24 hours have passed since ICU admission, or label the score provisional.
2. **ICU admission time.** The service uses `encounter.period.start` as ICU admission. That is wrong if the EHR passes the whole hospital stay as the encounter. Fix: use the ICU encounter (with `partOf`) or the ICU location's period.
3. **Not connected to a real EHR.** Tested with synthetic FHIR requests only.
4. **Actionability.** A mortality risk rarely changes one patient's care; a deterioration target would make the card more useful. See [Vision](01-vision-and-problem.md#honest-framing-where-wed-push-back-on-ourselves).
