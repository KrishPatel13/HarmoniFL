# Automation log

An hourly scheduled task works on the `dev` branch: one increment per run, tests green before every push, an entry here for every run. Nothing is merged into `main` automatically; review the rolling pull request from `dev` into `main` and merge when you're happy.

Rules the runs follow: synthetic data only (never credentialed PhysioNet data); no `course` or `real-data` issues, and no teammates' topics (#15, #16); never push to `main`, force-push, merge, delete branches or change repository settings.

| Date (UTC) | Issue | What changed | Tests |
|---|---|---|---|
| 2026-12-22 | — | Set up `dev`, this log and the rolling pull request | 44 passed |
