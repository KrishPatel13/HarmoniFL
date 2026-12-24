# 22. How it works: a study guide to the code

This guide walks through HarmoniFL's code in pipeline order, one part per section. Each section answers the same five questions: what the part does, why it is there, which few functions to read, a tiny example you can run, and what it does not protect. Read it next to the code: the functions it names are where the detail is.

Every example runs as written once the package is installed ([docs/20](20-tutorial.md), step 1) and prints exactly the output shown under it. `tests/test_docs.py` checks that, and that every function, test and file the guide names still exists.

This guide explains the code. It does not give answers for the individual assessments (the oral defence, the quizzes and Assignment 1), which are done alone and without AI. It was written with an AI assistant ([AI_DISCLOSURE.md](../AI_DISCLOSURE.md)).

| # | Part | Main code | Section |
|---|---|---|---|
| 1 | Harmonise | `adapters/`, `vocab.py`, `omop.py`, `network.py` | [below](#1-harmonise-every-hospital-onto-the-same-codes-and-units) |
| 2 | Quality gate | `dq.py` | [below](#2-quality-gate-each-hospital-checks-its-own-data-before-it-may-join) |
| 3 | Cohort and features | `cohort.py` | not written yet |
| 4 | Federated learning | `fl.py` | not written yet |
| 5 | Secure aggregation | `secagg.py` | not written yet |
| 6 | Differential privacy | `dp.py` | not written yet |
| 7 | Audits | `audit/` | not written yet |
| 8 | Ledger | `ledger.py` | not written yet |
| 9 | Risk card | `cds.py` | not written yet |

## 1. Harmonise: every hospital onto the same codes and units

**What it does.** Inside each hospital, it turns that hospital's own records into an OMOP CDM 5.4 database, one DuckDB file per hospital. eICU-layout tables go through `harmonifl.adapters.eicu.to_omop`; a hospital that sends FHIR R4 goes through `harmonifl.adapters.fhir.to_omop`; both fill the same tables. Each lab and vital becomes a `measurement` row with a LOINC concept, a value in one standard UCUM unit and a timestamp, and the name, value and unit as the hospital recorded them are kept beside it. A name the concept map doesn't know is kept with concept 0, not dropped. Nothing leaves the hospital at this step.

**Why.** Every later step runs the same code at every hospital: the gate's checks, the cohort's features, the training. That only means something if creatinine is the same concept in the same unit everywhere. Once updates are masked by secure aggregation, nobody can see which hospital sent a bad one, so differences have to be removed before training, not found afterwards ([docs/06](06-harmonisation.md#why-it-matters)). Keeping the source values lets the gate measure how much was mapped, converted or assumed.

**Read these**, in this order:

1. `harmonifl.vocab.MEASURES`: the 18 measurements, each with its LOINC code, its standard unit and a plausible range. `harmonifl.vocab.UNIT_CONVERSIONS` lists every unit spelling the code converts, and `harmonifl.vocab.normalize` does one conversion: value × scale + offset, or nothing for a spelling it doesn't know.
2. `harmonifl/mappings/source_to_concept_map.csv`, loaded by `harmonifl.omop.load_source_to_concept_map`: eICU lab names, eICU vital columns and one FHIR hospital's local codes, each to a LOINC code.
3. `harmonifl.adapters.eicu.to_omop`: the eICU conversion, one OMOP table at a time. It calls `harmonifl.adapters.eicu.stay_times`, which turns eICU's minute offsets into timestamps, and `harmonifl.adapters.eicu.normalize_values`, which converts the units of many rows at once.
4. `harmonifl.adapters.fhir.to_omop`: the FHIR ingest. It maps only Observations whose status is final, amended or corrected; takes a LOINC coding first and otherwise looks a local code up in the map; converts by the `valueQuantity`'s UCUM code; and treats an Encounter with `partOf` as an ICU stay. `harmonifl.adapters.fhir.render` is the simulator's side: it writes a hospital's eICU tables as FHIR, with some entered-in-error duplicates and, at one hospital, local codes.
5. `harmonifl.omop.create_node_db`, which creates the tables in `harmonifl.omop.DDL`, and `harmonifl.omop.insert`, which loads them. `harmonifl.omop.person_id` makes the patient id.
6. `harmonifl.network.build_network`: for each synthetic hospital, the eICU or the FHIR path, then one database. `harmonifl.network.build_network_from_eicu` does the same for real eICU on your own machine ([docs/12](12-real-eicu-runbook.md)).

The tests are in `tests/test_harmonize.py`. `test_fhir_path_equals_eicu_path` shows that the two paths give the same patients, concepts, times and values.

**A tiny example.** One patient with one ICU stay, three labs and three vitals, as eICU tables with only the columns `to_omop` reads:

```python
import pandas as pd
from harmonifl.adapters import eicu
from harmonifl.omop import load_source_to_concept_map
from harmonifl.vocab import Vocabulary

vocab = Vocabulary()
stcm = load_source_to_concept_map(vocab)
tables = {
    "hospital": pd.DataFrame({"hospitalid": [7]}),
    "patient": pd.DataFrame({
        "patientunitstayid": [1001], "patienthealthsystemstayid": [501], "uniquepid": ["002-12345"],
        "gender": ["Female"], "age": ["> 89"], "ethnicity": ["Hispanic"], "hospitaladmitoffset": [-180],
        "hospitaldischargeyear": [2015], "hospitaldischargeoffset": [7200], "unitdischargeoffset": [2880],
        "hospitaldischargelocation": ["Home"], "hospitaldischargestatus": ["Alive"]}),
    "lab": pd.DataFrame({
        "patientunitstayid": [1001, 1001, 1001], "labresultoffset": [120, 120, 240],
        "labname": ["creatinine", "glucose", "troponin - I"], "labresult": [150.0, 140.0, 0.05],
        "labmeasurenamesystem": ["umol/L", None, "ng/mL"]}),
    "vitalPeriodic": pd.DataFrame({"patientunitstayid": [1001], "observationoffset": [60],
                                   "heartrate": [88.0], "temperature": [98.6]}),
    "vitalAperiodic": pd.DataFrame({"patientunitstayid": [1001], "observationoffset": [60],
                                    "noninvasivesystolic": [112.0]}),
}
omop = eicu.to_omop(tables, vocab, stcm)

p = omop["person"].iloc[0]
print("person", p.person_id, "born", p.year_of_birth, "gender", p.gender_concept_id,
      "race", p.race_concept_id, "ethnicity", p.ethnicity_concept_id)
stay, icu = omop["visit_occurrence"].iloc[0], omop["visit_detail"].iloc[0]
print("hospital stay", stay.visit_start_datetime, "to", stay.visit_end_datetime)
print("ICU stay     ", icu.visit_detail_start_datetime, "to", icu.visit_detail_end_datetime)
code = {cid: c for (_, c), cid in vocab.ids.items()} | {0: "0"}  # concept id -> LOINC or UCUM code
for m in omop["measurement"].itertuples():
    unit = m.unit_source_value if isinstance(m.unit_source_value, str) else "-"
    print(f"{m.measurement_source_value:>19} {m.value_source_value:>6} {unit:>6} ->"
          f" {m.value_as_number:7.3f} {code[m.unit_concept_id]:>6}  LOINC {code[m.measurement_concept_id]:<7}"
          f" {m.measurement_datetime}")
```

Output:

```text
person 2767070922733989729 born 1925 gender 8532 race 0 ethnicity 38003563
hospital stay 2015-03-26 00:00:00 to 2015-03-31 03:00:00
ICU stay      2015-03-26 03:00:00 to 2015-03-28 03:00:00
         creatinine  150.0 umol/L ->   1.696  mg/dL  LOINC 2160-0  2015-03-26 05:00:00
            glucose  140.0      - -> 140.000  mg/dL  LOINC 2345-7  2015-03-26 05:00:00
       troponin - I   0.05  ng/mL ->   0.050      0  LOINC 0       2015-03-26 07:00:00
          heartrate   88.0      - ->  88.000   /min  LOINC 8867-4  2015-03-26 04:00:00
        temperature   98.6      - ->  98.600    Cel  LOINC 8310-5  2015-03-26 04:00:00
noninvasivesystolic  112.0      - -> 112.000 mm[Hg]  LOINC 8480-6  2015-03-26 04:00:00
```

What it shows:

- The person id is a hash of eICU's `uniquepid` (`person_id`). eICU writes ages over 89 as "> 89", which becomes 90, so the year of birth is 2015 − 90 = 1925. Gender 8532 is OMOP's female concept. "Hispanic" gives the ethnicity concept 38003563 and leaves race unknown (0), because eICU's one field names one or the other ([docs/06](06-harmonisation.md#race-and-ethnicity)).
- eICU has no dates, only minutes counted from ICU admission. `stay_times` puts the hospital admission on 1 January of the discharge year plus a shift computed from the patient's id (84 days here, so 26 March), the ICU admission 180 minutes later (`hospitaladmitoffset` is −180), the ICU discharge 2,880 minutes after that and the hospital discharge 7,200. Each measurement sits at its own offset from ICU admission: the labs at +120 minutes are at 05:00.
- Creatinine in µmol/L is divided by 88.42, so 150 becomes 1.696 mg/dL. Glucose came with no unit, so eICU's usual unit for glucose, mg/dL, is assumed (`EICU_DEFAULT_LAB_UNITS`). Its source unit stays empty, which is how the gate counts assumed units.
- The concept map has no troponin, so that row keeps its value with concept 0 for both the measurement and the unit. The gate's `mapping_coverage_codes` and `mapping_coverage_rows` checks count rows like it.
- 98.6 is a Fahrenheit temperature, but eICU's vital columns carry no unit, so the adapter reads it as Celsius and passes it on unchanged. Nothing here catches it. The gate's `value_plausibility_worst_measure` check does, from the plausible range in `MEASURES` (25 to 45 °C): a synthetic hospital that records Fahrenheit fails it (`test_faults_fail_the_gate`).

**What it does not protect.**

- It is not a privacy step. Each hospital's OMOP database holds every patient's rows in full. It stays inside the hospital ([docs/05](05-pipeline.md)), and keeping it safe there is the hospital's own security. The person id is a SHA-256 hash of the `uniquepid` with no secret key, so anyone who knows a `uniquepid` can compute it: a stable pseudonym, not anonymity.
- It doesn't check that values are right. A Fahrenheit vital passes through, an assumed lab unit can be wrong, a unit spelling missing from `UNIT_CONVERSIONS` keeps its raw value with unit concept 0, and a lab recorded under the wrong name gets the wrong concept. The gate looks for these (section 2).
- The dates are invented. Intervals within a hospital stay are kept, and a patient's stays keep their order if eICU orders them by discharge year and then hospital stay id, which is unverified ([docs/13](13-known-gaps.md#data-and-harmonisation)). The calendar date, season and weekday mean nothing.
- Only 18 measurements are mapped. Anything else is concept 0 and never becomes a feature. The concept ids are local placeholders (2,000,000,001 and up) until the OHDSI vocabulary is loaded with `harmonifl.vocab.Vocabulary.load_athena`.
- eICU records race and ethnicity in one field, so at least one of the two is unknown for every patient ([docs/13](13-known-gaps.md#data-and-harmonisation)).

## 2. Quality gate: each hospital checks its own data before it may join

**What it does.** Inside each hospital, before any training, it runs twelve checks on the hospital's OMOP database and decides whether the hospital may join. Eleven need only the hospital's own data (`harmonifl.dq.local_checks`). The twelfth (`harmonifl.dq.reference_checks`) compares the hospital with the whole network, through two network totals summed under secure aggregation. Each check gives a value and compares it with a threshold. A hospital that fails any critical check sits out of training (`gate_excluded` in the results); two checks are only warnings. What leaves the hospital is the summary from `harmonifl.dq.gate`: the verdict and, for each check, its name, value, threshold and result, except that the two checks that are raw patient counts give their value only when it is 0.

**Why.** The mistakes section 1 lets through (a Fahrenheit vital, a unit labelled wrongly, a lab name the map lacks) don't stop the pipeline: they turn into features. Once updates are masked by secure aggregation, nobody can see which hospital sent a bad one, so a broken hospital has to be caught before training, where its data is ([docs/07](07-data-quality-gate.md#why-it-runs-inside-the-hospital)). The network comparison is for a fault no hospital can see on its own: recording only the deaths that happen in the ICU. A hospital's death rate can't show it, because hospitals' patients differ in how sick they are. Its share of deaths after ICU discharge, set against the network's, can.

**Read these**, in this order:

1. `harmonifl.dq.local_checks`: one SQL query per check, in the three groups OHDSI's DataQualityDashboard uses (conformance, completeness, plausibility). Each measurement's expected unit and plausible range come from `harmonifl.vocab.MEASURES`. Every check goes through `_check`, which rounds the value to four decimals and turns a missing value into 0, so a hospital with no measurements fails instead of passing. [docs/07](07-data-quality-gate.md#the-checks-harmonifldqpy) lists every check with its threshold.
2. `harmonifl.dq.reference_contribution`: the two counts a hospital adds to the network totals, its in-hospital deaths and how many of them came more than an hour after the end of the hospital stay's last ICU stay.
3. `harmonifl.dq.network_reference`: groups the hospitals by region, merges regions too small for secure aggregation (`harmonifl.secagg.merge_thin_groups`), adds each group's pairs with `harmonifl.secagg.secure_sum` (section 5) and adds up the group totals. Over the network, `harmonifl.coordinator.run` does the same over HTTP.
4. `harmonifl.dq.reference_checks`: the hospital's share of deaths after ICU discharge, divided by the network's. It passes at 0.25 or more ([docs/07](07-data-quality-gate.md#the-network-comparison)).
5. `harmonifl.dq.gate`: the summary that leaves the hospital. `passed` is true when every critical check passed. A check marked `is_count` gives its value only when it is 0, and `local=True` is the hospital's own view, with every value.
6. Where it runs: in the simulator, `harmonifl.experiments.prepare` gates every hospital and `harmonifl.experiments.run_suite` trains only on those that passed. On the network, each node answers with `harmonifl.node_service.HospitalNode.dq_gate`, which first checks that the hospital's policy allows a `dq_summary` release and then records the release in the node's ledger. `harmonifl.synth.inject_fault` plants the four faults the gate is tested against.

The tests are in `tests/test_dq_cohort.py`. `test_faults_fail_the_gate` plants each fault in turn and checks that the right check fails, `test_clean_network_passes_gate` passes every clean hospital, and `test_small_counts_leave_only_as_pass_fail` covers the count rule.

**A tiny example.** Three hospitals in one region, 150 to 200 ICU stays each: one clean, one that records temperatures in Fahrenheit and one that records only the deaths that happen in the ICU. The table is what each hospital sends out. The last line is arithmetic the coordinator can do with it, and the line above it gives the counts each hospital keeps inside, to compare:

```python
import itertools
import tempfile

import duckdb

from harmonifl import dq, synth
from harmonifl.network import build_network
from harmonifl.vocab import Vocabulary

tables = synth.generate(synth.SynthConfig(seed=1, regions={"West": 3}, n_unknown_region=0,
                                          stays_per_hospital=(150, 200)))
clean, fahrenheit, drift = sorted(tables["hospital"].hospitalid)
tables = synth.inject_fault(tables, fahrenheit, "temp_fahrenheit")
tables = synth.inject_fault(tables, drift, "label_drift")
names = {clean: "clean", fahrenheit: "Fahrenheit", drift: "ICU deaths only"}
with tempfile.TemporaryDirectory() as tmp:
    infos = build_network(tables, tmp, fhir_regions=())
    cons = {i.hospital_id: duckdb.connect(i.db_path, read_only=True) for i in infos}
    own = {h: dq.reference_contribution(con) for h, con in cons.items()}  # stays inside each hospital
    reference = dq.network_reference({str(h): v for h, v in own.items()},  # summed under secure aggregation
                                     {str(i.hospital_id): i.region for i in infos})
    shared = {h: dq.gate(dq.local_checks(con, Vocabulary()) + dq.reference_checks(con, reference))
              for h, con in cons.items()}  # what each hospital sends out
    for con in cons.values():
        con.close()

print(f"network: {reference[0]:.0f} in-hospital deaths, {reference[1]:.0f} of them after ICU discharge")
print(f"{'check':36}{'threshold':>9}" + "".join(f"{n:>17}" for n in names.values()))
for k, c in enumerate(shared[clean]["checks"]):
    cells = [shared[h]["checks"][k] for h in names]
    print(f"{c['name'] + ('' if c['critical'] else ' (warning)'):36}{c['threshold']:>9}"
          + "".join(f"{str(x['value']) + ('' if x['passed'] else ' FAIL'):>17}" for x in cells))
print(f"{'passed: joins training':45}" + "".join(f"{str(shared[h]['passed']):>17}" for h in names))

# The coordinator holds the totals and every shared ratio. Which counts fit them all?
D, W = (int(x) for x in reference)
ratio = {h: next(c["value"] for c in shared[h]["checks"] if c["name"] == "ward_death_share_vs_network")
         for h in names}
fits = {h: [(d, w) for d in range(D + 1) for w in range(min(d, W) + 1)
            if round(w / max(d, 1) / (W / D), 4) == ratio[h]] for h in names}
solutions = [combo for combo in itertools.product(*fits.values())
             if sum(d for d, _ in combo) == D and sum(w for _, w in combo) == W]
print("kept inside, (deaths, after ICU discharge):", [tuple(int(x) for x in own[h]) for h in names])
print("all counts that fit what the coordinator holds:", solutions)
```

Output:

```text
network: 53 in-hospital deaths, 15 of them after ICU discharge
check                               threshold            clean       Fahrenheit  ICU deaths only
mapping_coverage_codes                   0.95              1.0              1.0              1.0
mapping_coverage_rows                    0.98              1.0              1.0              1.0
required_measures_present                 0.9              1.0              1.0              1.0
unit_conformance                         0.99              1.0              1.0              1.0
value_plausibility_worst_measure         0.99              1.0         0.0 FAIL              1.0
lab_units_assumed_share (warning)         0.5              0.0              0.0              0.0
gender_completeness (warning)            0.95              1.0              1.0              1.0
outcome_completeness                     0.95              1.0              1.0              1.0
measurement_within_visit                 0.99              1.0              1.0              1.0
death_before_admission                      0              0.0              0.0              0.0
label_leakage_deaths_in_window              0              0.0              0.0              0.0
ward_death_share_vs_network              0.25           1.7667           1.1398         0.0 FAIL
passed: joins training                                    True            False            False
kept inside, (deaths, after ICU discharge): [(10, 5), (31, 10), (12, 0)]
all counts that fit what the coordinator holds: [((10, 5), (31, 10), (12, 0))]
```

What it shows:

- The network totals came from one secure sum over the three hospitals, which share a region. The clean hospital passes every check.
- The Fahrenheit hospital's temperatures all lie outside 25 to 45 °C, so its worst measurement has no plausible values (0.0). Its `unit_conformance` is still 1.0, because the adapter labelled those values Celsius (section 1): the unit is right on paper and the numbers aren't.
- The hospital that records only ICU deaths has 12 in-hospital deaths and none after ICU discharge, so its share is 0 and it fails. The other two score above 1 partly because its missing deaths pull the network's share down: the network totals count every hospital, the faulty ones too.
- The two count checks are 0, so their values leave. Had one been 2, the hospital would send `None` in its place and fail; the 2 would appear only in `dq.gate(checks, local=True)`.
- Every other value leaves exactly, to four decimals, not just as pass or fail. The last two lines show what that costs (below).

**What it does not protect.**

- **The ward-death ratio gives back the counts the secure sum hides.** The coordinator computed the network totals, so it can multiply each hospital's `ward_death_share_vs_network` by the network's share (15/53 here) and get that hospital's own share, a fraction of two of its counts. In the example only one set of counts fits the three shared ratios and the two totals, and it is each hospital's exact pair, which `reference_contribution` sent only masked. Four of those six counts are under 11, below which the project otherwise withholds counts. With only the network totals, the same arithmetic gives every hospital's pair on the `--small` network (6 of 6) and 5 of the 15 on the demo network, and narrows each of the other 10 to between 2 and 22 pairs. The networked coordinator also learns each region's totals, which can only narrow it further ([docs/13](13-known-gaps.md#data-quality-gate-doc)). Sending this check as pass/fail only, as the count checks are, would close the gap. It hasn't been done.
- **The totals reach every hospital.** Over the network, the coordinator sends the totals to each node to compare with, so a hospital can subtract its own pair. In a study of three hospitals, any two together learn the third's.
- **A hospital grades itself.** Each hospital runs the checks on its own data and reports the values; nothing checks that they are what its data gives. Malicious hospitals are outside the threat model ([docs/03](03-design-rationale.md#threat-model)).
- **It sees only what it measures.** A wrong value inside the plausible range passes (temperatures recorded 2 °C too high), and so does a measurement with at most 1% of its values out of range. The thresholds are DataQualityDashboard-style defaults, not calibrated on real eICU (#25). The network comparison is relative: if most hospitals lost their ward deaths, the network's share would be low too, and none of them would fail.
- **It protects calibration, not ranking.** In E8 (5 seeds), the planted faults didn't lower AUROC on the clean hospitals, and leaving the faulty hospitals out cost a little. What the gate removed was the faults' shift in calibration ([docs/07](07-data-quality-gate.md#what-e8-shows)).
