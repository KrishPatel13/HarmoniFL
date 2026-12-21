"""Federated analytics before any training: DP feasibility counts with small-cell suppression.

Each node answers the cohort-count question with Laplace noise (sensitivity 1 for a
patient-level count) and suppresses small cells. Every answer debits the ledger. Note: numpy's
Laplace sampler is not hardened against floating-point side channels (Mironov 2012); a
production system would use a vetted DP library.
"""
from __future__ import annotations

import duckdb
import numpy as np

from .cohort import CohortSpec, cohort_sql
from .ledger import Ledger


def dp_count(true_count: int, epsilon: float, rng: np.random.Generator, suppress_below: int = 11):
    noisy = int(round(true_count + rng.laplace(0.0, 1.0 / epsilon)))
    return None if noisy < suppress_below else noisy


def feasibility(nodes: dict[str, str], spec: CohortSpec, epsilon: float, ledger: Ledger,
                seed: int | None = None, suppress_below: int = 11) -> dict:
    """nodes: node id -> OMOP db path. Returns released per-node counts and the network total."""
    rng = np.random.default_rng(seed)
    released = {}
    for node_id, db in nodes.items():
        con = duckdb.connect(db, read_only=True)
        true = con.execute(f"SELECT count(DISTINCT person_id) FROM ({cohort_sql(spec)})").fetchone()[0]
        con.close()
        released[node_id] = dp_count(true, epsilon, rng, suppress_below)
        ledger.append("dp_count", node=node_id, query="cohort_size", spec=spec.to_dict(), epsilon=epsilon,
                      mechanism="Laplace", sensitivity=1, suppressed=released[node_id] is None)
    total = sum(v for v in released.values() if v is not None)
    return {"per_node": released, "sum_of_released_counts": total,
            "suppressed_nodes": sum(v is None for v in released.values())}
