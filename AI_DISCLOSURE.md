# AI-use disclosure

This project was developed with substantial help from a generative AI assistant (Claude, by Anthropic), in line with the CS792/HLTH612 GenAI policy.

## What the assistant did

- Ran two literature deep dives (privacy-preserving collaboration between hospitals; designing a course-sized system) and summarised them ([docs/02](docs/02-background-research.md), [docs/03](docs/03-design-rationale.md)).
- Wrote most of the code in `harmonifl/`, the tests, the scripts and the documentation in `docs/`.
- Drafted the course proposal and term kit ([docs/course](docs/course/)).
- Ran the synthetic experiments and audits reported in [docs/10](docs/10-experiments-and-results.md).

## What the assistant did not do

- It never accessed, processed or saw credentialed PhysioNet data (eICU-CRD or MIMIC). It worked only with code, synthetic data and aggregate outputs. Credentialed runs are done by credentialed team members on their own machines.
- It did not make decisions for the team about scope, topics or ownership.

## Hospital holdout experiment

OpenAI Codex helped implement and test the sequential training mode, the synthetic hospital holdout experiment and the unmapped lab code fix. It ran the synthetic comparison and drafted the accompanying documentation. Only code and synthetic fixtures were used for this work.

## Course branch

OpenAI Codex also helped implement the separate workers, policy and consent rules, the quality and privacy experiments, CDS input validation, tests and packaging. It ran synthetic CPU experiments and drafted the report, proposal, runbook, interactive presentation and PDF. It did not access credentialed data. The team must verify the analyses and understand the implementation before presenting or submitting it.

## The team's responsibilities

- Verify every reference before citing it; some figures in the research summaries came from secondary sources.
- Review and understand every line of code and every claim.
- Be able to explain the design and results without AI in the individual oral defence.
