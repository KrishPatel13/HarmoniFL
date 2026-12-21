"""Leave one synthetic hospital out. No external registry, model export or real data."""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

import duckdb
import numpy as np

from . import cohort, fl, synth
from .ledger import Ledger
from .metrics import summarize
from .network import build_network
from .vocab import Vocabulary


def _score(target: fl.Node, result: fl.RunResult) -> dict:
    # All eligible patients at the unseen hospital are test patients. Never use
    # its cached X, which may have been standardised for an earlier fold.
    labels, predictions = [], []
    for split in ("train", "val", "test"):
        x = target.transform(split, *result.norm)
        labels.append(target.y[split])
        predictions.append(fl.predict(result.cfg.model, result.weights, x))
    return summarize(np.concatenate(labels), np.concatenate(predictions))


def evaluate_folds(nodes: list[fl.Node], seeds: int, rounds: int) -> list[dict]:
    """Paired comparisons on a fixed synthetic network with disjoint patients."""
    if len(nodes) < 3 or len({n.id for n in nodes}) != len(nodes):
        raise ValueError("Need at least three distinct hospitals")
    if seeds < 1 or rounds < 1 or any(not n.n() or not n.n("val") for n in nodes):
        raise ValueError("Need positive seeds and rounds and nonempty train/validation splits")
    ordered = sorted(nodes, key=lambda n: n.info.hospital_id)
    rows = []
    for target in ordered:
        sources = [n for n in ordered if n.id != target.id]
        for seed in range(seeds):
            for arm, mode, sites in (("fedavg", "flat", sources),
                                     ("forward", "sequential", sources),
                                     ("reverse", "sequential", sources[::-1])):
                cfg = fl.FLConfig(mode=mode, rounds=rounds, seed=seed, select_best=False)
                result = fl.run(sites, cfg)
                rows.append({"held_out": target.id, "seed": seed, "arm": arm,
                             "sources": [n.id for n in sites], "metrics": _score(target, result)})
    return rows


def _summary(rows: list[dict]) -> dict:
    """Give hospitals equal weight. Single-class sites have no AUROC."""
    summary = {}
    for arm in sorted({r["arm"] for r in rows}):
        scores = [r["metrics"] for r in rows if r["arm"] == arm]
        valid = [s for s in scores if "auroc" in s]
        summary[arm] = {"folds": len(scores), "scored_folds": len(valid),
                        "mean_auroc": mean(s["auroc"] for s in valid) if valid else None,
                        "mean_brier": mean(s["brier"] for s in valid) if valid else None}
    return summary


def run_holdout(out: Path, seeds: int = 3, rounds: int = 5) -> dict:
    """Generate a fresh network, even if the output directory contains another run."""
    config = synth.SynthConfig(seed=3, regions={"Midwest": 2, "South": 2, "West": 1},
                               n_unknown_region=0, stays_per_hospital=(250, 450), cross_hospital_rate=0)
    vocab = Vocabulary()
    nodes = []
    with TemporaryDirectory() as tmp:
        for info in build_network(synth.generate(config), tmp, vocab=vocab):
            with duckdb.connect(info.db_path, read_only=True) as con:
                nodes.append(fl.Node(info, cohort.build(con, vocab)))
    rows = evaluate_folds(nodes, seeds, rounds)
    result = {"source": "synthetic", "network": asdict(config), "seeds": seeds, "rounds": rounds,
              "summary": _summary(rows), "rows": rows}
    out.mkdir(parents=True, exist_ok=True)
    (out / "holdout.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    Ledger(out / "holdout_ledger.jsonl").append("synthetic_evaluation", artifact_id="holdout.json",
                                               seeds=seeds, rounds=rounds, model_exported=False)
    return result
