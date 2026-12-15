# 2. Background research

This is a condensed summary of the first literature deep dive (December 2026) on how hospitals can learn from each other without raw patient data leaving any site. It is written in our own words; check the primary sources before citing anything in the report.

## Bottom line

No single technique is enough. The strongest current design is a layered stack:

1. **Cross-silo federated learning** for the computation, often hierarchical (hospital → region → nation).
2. **Secure aggregation** (or an attested trusted-execution aggregator) so no party sees one hospital's update.
3. **Patient-level differential privacy** inside each hospital, so the released model carries a provable bound.
4. **Federated analytics and DP synthetic data** for exploration and feasibility, not for the final model.

Two warnings run through the literature: federated learning by itself is not a privacy guarantee, and synthetic data without DP is not automatically anonymous. The main barrier to deployment is infrastructure and governance, not algorithms.

## Federated learning basics

- **Horizontal FL** (same features, different patients) is the usual hospital setting. **Vertical FL** (same patients, different features, e.g. hospital + lab + pharmacy) needs private record linkage first.
- Hospitals are **cross-silo** clients: few (2–100), reliable, with large datasets and full participation every round. That matters for DP: there is no client-subsampling amplification, and DP at the level of a whole hospital destroys utility when only 5–30 hospitals take part.
- Optimisers for uneven (non-IID) hospital data: FedAvg (baseline), FedProx (limits drift), SCAFFOLD (corrects drift), FedNova, FedAdam/FedYogi, FedBN (keeps BatchNorm local). Personalised FL (Ditto, FedPer/FedRep) keeps part of the model at each site.
- **Federated analytics** (counts, histograms, means, one-shot regression) should come before training. Examples: OHDSI network studies on OMOP, DataSHIELD, i2b2/SHRINE, Vantage6.

## Hierarchical FL ("local level → outer level")

- Typical tiers: devices or departments → hospital → regional hub → national aggregator. HierFAVG (Liu et al., 2020) aggregates often and cheaply inside a region and rarely across regions.
- **Where to add privacy matters.** Anything computed from a DP output stays DP (post-processing). Whoever sees an un-noised, unmasked update must be trusted. DP-SGD inside each hospital is the most robust choice, because the guarantee survives every tier above it.
- **The unit of privacy should be the patient**, not the record. Record-level DP is too weak when one patient has many stays. A patient treated at three hospitals, each running ε-DP, can lose up to 3ε. Few papers account for this.
- Popular frameworks (e.g. Flower) configure secure aggregation and DP globally rather than per tier, so tier-specific protection needs custom code.

## Privacy-enhancing technologies

| Technology | Protects against | Cost | Healthcare fit |
|---|---|---|---|
| FL alone | Raw data moving | Low | Necessary, not sufficient |
| DP-SGD (record or patient level) | Inference from released model and updates | 1.5–3× compute, some accuracy | Default output protection |
| Secure aggregation | Curious server seeing one hospital's update | Low to moderate (≈13% runtime in one Flower measurement) | Cheap win, no output guarantee |
| Homomorphic encryption | Curious aggregator | High | Good for linear statistics |
| Multi-party computation | Curious parties | High | Small exact computations |
| Trusted execution environments | Curious or compromised host | Low on CPU | Fast-maturing; side-channel caveats |
| DP synthetic data | Downstream data sharing | Generator training | Exploration, code development, teaching |

Evidence that DP can be affordable: on 193,311 chest radiographs, DP models reached about 97% of the non-private AUROC (Tayebi Arasteh et al., 2024). Ziller et al. (2024) argue that not using DP at all is negligent.

## Attacks

- **Gradient inversion** can rebuild inputs from updates, including medical images (Hatamizadeh et al., 2023). How practical this is remains contested, but it should be treated as a plausible worst case.
- **Malicious servers** can plant weights that extract individual samples ("Robbing the Fed", Boenisch et al. 2023).
- **Membership inference** (LiRA, Carlini et al., 2022) is the current standard test of whether a model leaks who was in training.
- **Faulty hospitals** (label mismatches, unit errors) are more likely in practice than malicious ones. Robust aggregation conflicts with secure aggregation (the server can't inspect updates) and with DP (noise hides outliers). Per-site validation is the practical answer, which is what motivated our data-quality gate.

## Synthetic data

- Releasing samples from a non-DP generator leaks; distance-to-closest-record checks are unreliable ("The DCR Delusion", 2025).
- Marginal-based DP synthesizers (MST, AIM) are the most reliable for low-dimensional tables.
- Head-to-head evidence of synthetic data vs FL in medicine is thin. The general pattern: models trained on DP synthetic data underperform FL on real data at the same ε. Use synthetic data for exploration and pipeline development, FL + DP for the final model.

## Regulation (summary, verify dates before relying on them)

- **EDPB Opinion 28/2024:** AI models trained on personal data cannot always be considered anonymous. Treat FL updates and weights as personal data unless DP and attack evidence support otherwise.
- **European Health Data Space (Regulation (EU) 2025/327):** secondary use through access bodies and secure processing environments.
- **HIPAA:** neither model updates nor synthetic data are explicitly addressed; Expert Determination backed by DP and audits is the defensible route.
- **Canada:** PIPEDA, Ontario PHIPA, Quebec Law 25.
- **NIST SP 800-226 (2025):** guidance on evaluating DP claims; user-level privacy gives stronger guarantees than event-level.

## Real deployments

Landmark multi-site studies show FL can approach centralised performance: EXAM (20 sites, COVID-19), FeTS (71 sites, glioblastoma MRI), Owkin's triple-negative breast cancer study (4 centres), PriMIA (secure aggregation + DP + encrypted inference, 3 nodes). But genuine deployments remain rare.

## Open problems relevant to us

1. Patient-level DP across hospitals when the same patient appears at several sites.
2. Where to put noise across tiers when regions have only a few hospitals.
3. Fairness: DP hurts small hospitals and rare subgroups more.
4. Verifiable privacy claims (audits, attestation).

## Key references

- Teo et al. (2024). Federated machine learning in healthcare: a systematic review. Cell Reports Medicine. https://www.cell.com/cell-reports-medicine/fulltext/S2666-3791(24)00042-9
- Pitsik et al. (2026). EPJ Special Topics. https://link.springer.com/article/10.1140/epjs/s11734-026-02475-9
- Tayebi Arasteh, Ziller et al. (2024). Communications Medicine. https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10940659/
- Ziller et al. (2024). Nature Machine Intelligence. https://nature.com/articles/s42256-024-00858-y
- EDPB Opinion 28/2024. https://www.edpb.europa.eu/system/files/2024-12/edpb_opinion_202428_ai-models_en.pdf
- NIST SP 800-226. https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-226.pdf
- Kaissis et al. (2021). PriMIA. Nature Machine Intelligence. https://www.nature.com/articles/s42256-021-00337-8
- Dayan et al. (2021). EXAM. Nature Medicine. https://nature.com/articles/s41591-021-01506-3
- Systematization of gradient inversion (2025). https://arxiv.org/pdf/2508.19819
- The DCR Delusion (2025). https://arxiv.org/pdf/2505.01524
- Flower analysis of per-tier configuration (2026). https://arxiv.org/pdf/2611.09277
- Steinke, Nasr & Jagielski (2023). Privacy auditing with one training run. https://openreview.net/pdf?id=q15zG9CHi8
