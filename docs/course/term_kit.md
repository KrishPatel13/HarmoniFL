> Historical design notes. See the current [course report](report.md), [proposal](proposal.md) and [demo instructions](runbook.md).

# CS792 term kit: HarmoniFL

Dec 9, 2026 · Shaik Salman Basha

Everything here is a draft made with AI help. Each of you must be able to redo it unaided, because the oral defence (20%) is individual and AI-free.

## Plan for the term

The code is ahead of the syllabus, so the term's real work is verifying, running on real data and owning it. Due dates are posted on LEARN; most fall on Sundays at 11:59 PM.

**Before the term starts**

- [ ] Every teammate gets PhysioNet credentials: CITI course, supervisor as reference, signed agreement
- [ ] Every teammate runs `pytest -q` and `harmonifl demo` on their own laptop
- [ ] Each teammate rebuilds one module without AI and compares it with ours: A `cohort.py`, B `secagg.py`, C `audit/onerun.py`
- [ ] Download the open eICU demo and run `harmonifl harmonize-eicu --min-stays 1` to check the real file layout

**Weeks 1–5: individual work**

- [ ] Week 1: pick Assignment 1 angles (one per person); ask the instructors about topic approval and research-ethics review
- [ ] Week 2: Quiz 1, terminologies
- [ ] Week 3: first draft of the critique
- [ ] Week 4: Quiz 2, EHR information model and privacy
- [ ] Week 5: Quiz 3, HL7 and FHIR; Assignment 1 due (recording, reference list, critique)

**Weeks 6–9: proposal and real data**

- [ ] Week 6: move the proposal draft into the LEARN template; verify every reference by hand
- [ ] Week 7: Quiz 4, DICOM and PACS
- [ ] Week 8: proposal due; dry run of `scripts/run_local_eicu.sh` with one seed
- [ ] Week 9: revise from feedback; full five-seed run on each credentialed laptop; share only `shareable_summary.md`

**Weeks 10–13: build, demo, defend**

- [ ] Week 10: consultation with the instructors, bringing results and quality-gate exclusions; choose one stretch goal (SNOMED CT diagnosis mapping or a Flower wrapper)
- [ ] Week 11: polish the CDS Hooks demo; draft the documentation; rehearse with the question bank below
- [ ] Week 12: live demo in class and on Teams (slip days cannot be used)
- [ ] Week 13: documentation due; individual oral defence

## Assignment 1: literature review (individual, 15%)

The assignment has three parts: a recorded state-of-the-art presentation, a key reference list, and a critique of one key paper. Each teammate takes a different angle so the three reviews feed the proposal without overlapping.

| Teammate | Angle | Paper to critique |
| --- | --- | --- |
| A | Interoperability for multi-site learning: OMOP, FHIR, terminology mapping, data quality | Hripcsak et al. 2015 (OHDSI), or a federated OMOP feasibility study |
| B | Privacy-preserving federated learning in healthcare: FL, DP, secure aggregation | Pfohl, Dai & Heller 2019: FL and DP on 31 eICU hospitals |
| C | Auditing privacy claims: membership inference, DP auditing, real-world FL evidence | Teo et al. 2024: systematic review of healthcare FL |

**Core reading list** (reference numbers from the proposal): 2, 3, 4, 10, 11, 16, 17, 18, 19, 21 and 22. Add 5–8 papers of your own from 2024–2026 and verify each one.

**Questions the critique must answer**

1. What exactly is claimed, and what evidence supports each claim?
2. Data: which sites or patients were included, and what did the selection thresholds exclude?
3. Methods: is the unit of privacy, the ε value and the threat model stated?
4. Evaluation: are discrimination and calibration both reported? Per site, or only pooled?
5. Validity: what bias, leakage or tuning effects could explain the result?
6. Reproducibility: are the code, hyperparameters and splits available?
7. What would you do differently, and why does it matter for health informatics practice?

**Talk outline (about 10 minutes, 10 slides)**

1. The problem: hospitals cannot pool records
2. Why not just de-identify and pool
3. Federated learning in one picture
4. How FL leaks: gradient inversion and membership inference
5. Defences: secure aggregation, differential privacy, trusted hardware
6. Interoperability as the hidden bottleneck
7. Evidence: EXAM, FeTS, and the 5.2% deployment figure
8. Open problems
9. Where our project fits
10. Key references

## Quizzes (individual, 4 × 5%)

The quizzes are yours to take without help. Below is what each one covers; check every point against the lecture notes, which take priority.

| Quiz | Week | Know cold |
| --- | --- | --- |
| 1: Terminologies | 2 | SNOMED CT concepts, descriptions, IS-A relationships, hierarchies and post-coordination. MeSH tree structure and PubMed indexing. Classification (ICD-10, ICD-10-CA, ICD-11, CCI) versus clinical terminology (SNOMED CT). LOINC for observations. Mapping and granularity loss |
| 2: EHR information model and privacy | 4 | EHR versus EMR versus PHR. Two-level modelling (reference model plus archetypes, as in openEHR) and the HL7 RIM. PHIPA custodians, agents, circle of care, implied versus express consent. PIPEDA. De-identification. Administrative, technical and physical safeguards |
| 3: HL7 and FHIR | 5 | HL7 v2 messages and segments (MSH, PID, OBX; ADT events). v3 and CDA. FHIR resources, REST interactions, search parameters, Bundles, profiles, extensions, terminology binding. SMART on FHIR and CDS Hooks |
| 4: DICOM and PACS | 7 | Study, series and instance hierarchy. SOP classes and UIDs. Tags (group, element). DICOMweb (QIDO-RS, WADO-RS, STOW-RS). PACS components and vendor-neutral archives. IHE radiology profiles. Header de-identification |

Our project already gives you worked examples for quizzes 1 and 3: the LOINC mapping file (`harmonifl/mappings/source_to_concept_map.csv`), the FHIR renderer, and the CDS Hooks service.

## Week 12 demo script (about 12 minutes)

Pre-run `harmonifl demo --out runs/demo` the night before; live runs take minutes, and only the steps marked live run in the room. Each teammate presents the layer they own.

1. **Problem and architecture (1 min, all).** Show the architecture diagram from the proposal.
2. **Standards (2 min, A, live).** One hospital arrives as eICU tables and another as FHIR, and they become identical OMOP data. Run `pytest -q tests/test_harmonize.py -k fhir_path`, then open the LOINC mapping file.
3. **Quality gate (2 min, A).** Open the E8 table in `runs/demo/results.md`. Four injected faults (Fahrenheit, mislabelled creatinine, unmapped lab codes, missing ward deaths) are all excluded before aggregation.
4. **Training (2 min, B).** Compare E3, E4 and E5: secure aggregation leaves accuracy unchanged. Show the bytes sent per tier.
5. **Privacy (2 min, C).** Show the two figures in runs/demo/figures (privacy–utility and arms), then the audits. A single patient's gradient reconstructs exactly; with DP noise it does not.
6. **Accountability (1 min, C, live).** Open `privacy_statement.md`, edit one line of `ledger.jsonl`, then run `python -c "from harmonifl.ledger import Ledger; print(Ledger('runs/demo/ledger.jsonl').verify())"`. It prints False.
7. **Decision support (1.5 min, B, live).** Run `harmonifl serve --model runs/demo/models/E7_eps3.npz` in one terminal and `python scripts/cds_demo_request.py` in another. Read the card aloud: the risk, its inputs and its privacy provenance.
8. **Limitations (0.5 min, all).** Synthetic numbers, untuned baselines, no dropout recovery in secure aggregation, and US data from 2014–2015.

If real-eICU results exist by then, show `shareable_summary.md` in place of the synthetic tables. Never show the private run folder on screen.

## Assignment 3 documentation outline (10%)

The documentation must cover design, architecture and functionality. Most of the raw material already exists in the repository; the job is to explain it in your own words.

| Section | Content | Source in the repo |
| --- | --- | --- |
| 1. Purpose and scope | Problem, users (data stewards, privacy officers, clinicians), non-goals | Proposal: Summary, Problem |
| 2. Requirements | Functional, interoperability and privacy requirements, each with the test that checks it | `tests/` |
| 3. Architecture | Component diagram; module responsibilities; trust boundaries | Proposal diagram; module docstrings |
| 4. Data and standards | OMOP subset, LOINC/UCUM mapping, FHIR ingest rules, cohort definition | `omop.py`, `vocab.py`, `adapters/`, `cohort.py` |
| 5. Privacy design | Threat model, secure aggregation protocol, DP accounting, ledger, audits | `secagg.py`, `dp.py`, `ledger.py`, `audit/` |
| 6. Functionality and user guide | Every CLI command with an example; the CDS Hooks API | `cli.py`, README |
| 7. Validation | Test list; synthetic and real-data results; what the audits showed | `results.md`, `shareable_summary.md` |
| 8. Limitations and future work | Honest list, taken from the README and the defence questions | README: Known limitations |
| 9. AI-use statement | What AI produced, what you changed, how you verified it | Course GenAI policy |
| 10. References | Verified list | Proposal |

## Oral defence question bank (20%, no AI)

Answer each question out loud before opening its key points. If you cannot explain a point in your own words, reread the module it names. Expect questions about your own contribution first.

**Standards and data**

- Why OMOP for analysis but FHIR for exchange, rather than FHIR everywhere?

  OMOP has a fixed relational schema, standard concepts, OHDSI quality tools and portable cohort SQL. FHIR is built for exchange and APIs, and its flexible profiles make uniform analysis harder. We ingest FHIR and analyse in OMOP.
- What does LOINC 2160-0 identify, and why not use the eICU lab name?

  Mass concentration of creatinine in serum or plasma. Local names differ between sites; LOINC gives every site the same meaning (`vocab.py`, mapping CSV).
- A site reports creatinine in µmol/L. What happens?

  UCUM conversion: divide by 88.42 to get mg/dL, store the canonical unit concept, keep the source unit for provenance. The quality gate checks unit conformance.
- Why can't a unit check catch Fahrenheit temperatures in eICU?

  Vital signs in eICU have no unit column, so units are implicit. Only the plausibility check (25–45 °C) catches them, which is why the gate needs both kinds of check.
- What is concept\_id 0, and why keep unmapped rows?

  "No matching concept." Keeping the rows preserves provenance and lets the gate measure mapping coverage instead of hiding gaps.
- Which FHIR Observations are mapped, and why?

  Only final, amended and corrected ones, per the FHIR-to-OMOP guidance. Preliminary and entered-in-error results would add wrong values.
- How would Canadian diagnoses coded in ICD-10-CA fit?

  They are not in our standard vocabulary set and need CIHI or Infoway maps to SNOMED CT. This is a stated limitation for porting to Canada.

**Privacy and security**

- Why is federated learning alone not private?

  Updates leak data: our probe rebuilds one patient's record exactly from a single gradient. Released models also leak membership, which LiRA measures.
- Explain pairwise-masking secure aggregation.

  Each pair of hospitals derives a shared key (X25519 plus HKDF) and expands it into a mask with ChaCha20. The lower id adds the mask and the higher id subtracts it, in fixed point modulo 2⁶⁴. Masks cancel in the sum, so the aggregator sees random-looking vectors and only learns the total.
- What does secure aggregation not protect?

  The sum itself and the model built from it. It also gives no help against dropouts (no recovery in our version), collusion inside a thin region, or a malicious server.
- What are ε, δ and the unit of privacy here?

  (ε, δ)-differential privacy with δ = 10⁻⁵. The unit is the patient: the cohort keeps one ICU stay per patient, so per-example DP-SGD is per-patient DP.
- Why patient-level rather than hospital-level DP?

  With tens of hospitals, hiding a whole hospital needs noise as large as the signal. We protect individual patients instead and treat hospital participation as known.
- How is the noise level chosen?

  Opacus finds the noise multiplier that meets the target ε for the sampling rate q = 1/⌈n/B⌉ and the planned steps, using the RDP accountant. A test checks that our ε equals Opacus' own accountant.
- Why do small hospitals lose most under DP?

  A small hospital has a higher sampling rate and less signal, so it needs more noise for the same ε. At ε = 1 the worst hospital's AUROC fell to 0.51 ± 0.08 over 3 synthetic seeds.
- What does the ledger guarantee, and what not?

  Integrity: the hash chain exposes any edit. It cannot prove completeness (an unlogged release is invisible), and it does not enforce privacy by itself.
- Why treat model weights as personal information?

  Models can memorise and leak training data. EDPB Opinion 28/2024 says AI models are not automatically anonymous, so only DP plus attack evidence supports a claim of anonymity.

**Federated learning**

- What is FedAvg, and why weight by sample count?

  Average the locally trained weights, weighted by each hospital's number of patients, so the update approximates training on the pooled data.
- Why does a hierarchy with one regional round equal flat FedAvg?

  A weighted average of regional weighted averages is the global weighted average. A test checks this to 10⁻⁵.
- What does region\_rounds = 2 change?

  Each region aggregates twice before each national sync. That halves national traffic, but region models drift further apart.
- What happens to a region with too few hospitals?

  The min-k rule either merges it into the smallest other region or keeps it and flags it. A kept thin region relies on local DP alone; experiment E9 compares the two.

**Evaluation and audits**

- Why report calibration as well as AUROC?

  AUROC measures ranking; calibration measures whether a 20% risk really means 20%. The CDS card shows a probability, so calibration matters clinically.
- Why report worst-hospital AUROC?

  A pooled average can hide a site where the model fails. Equity across hospitals is part of the evaluation.
- What is LiRA, and why look at true positives at low false-positive rates?

  Shadow models give, for each patient, a distribution of the model's confidence when the patient was in training and when not; the likelihood ratio scores membership. Privacy harm means confidently identifying a few people, not average accuracy.
- What does the one-run audit prove, and what not?

  It gives a statistical lower bound on ε. A bound above the claimed ε proves a bug. It cannot prove the DP claim is true, and our black-box bound is loose.
- Why run the audit with the noise switched off?

  To prove the auditor has power. If it cannot detect leakage when there is no noise, then finding no violation means nothing.
- Why did the centralised arm score below FedAvg in the demo?

  In the single-seed, untuned run it did, which was a tuning gap. After tuning each arm's learning rate on validation and averaging 3 seeds, 0.735 ± 0.012 versus 0.742 ± 0.004 is within seed noise.

* Why recalibrate only the intercept, not the slope too?

  With about 75 deaths per validation split, a two-parameter fit chased noise: the validation slope became 1.00 while the test slope fell from 0.90 to 0.74. An intercept-only fit reliably makes mean predicted risk equal observed risk. It is federated: each hospital sends gradient and Hessian sums through secure aggregation.

- How do you tune a DP model without spending privacy budget?

  Every training run on private data spends ε, so three tuning runs at ε = 3 really cost up to 9. We search learning rates on a public synthetic proxy network, then train once on the hospitals. Honest accounting cost about 0.01 AUROC (0.698 versus 0.710).
- What are site intercepts, and why don't they leak?

  Each hospital shifts the shared model's intercept to its own baseline risk, fitted on its own validation patients with a ridge penalty. The shift never leaves the hospital, because the personalised model is used only there. It raised pooled AUROC by about 0.02 but did not change within-hospital ranking.
- Why is the calibration slope below 1, and will it be on real eICU?

  Too few events per feature: about 220 deaths for 74 features, roughly 3 each, so the models overfit and predictions are too extreme. Site intercepts did not fix it, which ruled out baseline-risk differences. Real eICU has roughly 20 times more events per feature, so expect slopes much nearer 1; if not, add weight decay.

**Code and choices**

- Walk through what `harmonifl suite` does.

  Build or reuse the hospital nodes, then run the quality gate and the cohorts. Release DP feasibility counts. Run each arm: normalisation from securely aggregated sums, local training, regional secure aggregation, national sum and best-validation selection. Then run the audits, write the ledger and reports, and save the released models.
- Why DuckDB with one database file per hospital?

  It is embedded and needs no server, it runs OMOP SQL, and separate files keep each hospital's rows physically apart.
- Where could information still leak in your pipeline?

  Normalisation statistics (secure-aggregated, not DP), quality-gate rates (aggregates), DP counts (ε = 0.1 each), the released model (DP), and logs or tracebacks on a credentialed machine.
- What would a real Ontario deployment need that you did not build?

  A real network with transport security, PHIPA agreements between custodians, ICD-10-CA maps, operations staff, clinical validation, ethics review and CDS governance.
- What is your project's biggest limitation?

  The numbers so far are synthetic and the baselines untuned. Secure aggregation has no dropout recovery, the gate thresholds are not yet calibrated on real data, and eICU is US data from 2014–2015.
