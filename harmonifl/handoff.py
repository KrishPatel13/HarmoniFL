"""Offline, synthetic-only sequential training rehearsal. See docs/course/handoff.md."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import uuid4

import duckdb
import numpy as np
import torch
from pydantic import BaseModel, ConfigDict, Field

from . import cohort, fl, synth
from .ledger import Ledger
from .network import build_network
from .study_policy import LocalStudy, Policy, STUDY


# Fixed before evaluation. One role generates one independent, namespaced fixture.
SITES = {"start": (1, 701), "continue": (2, 702), "evaluate": (5, 703)}
EPOCHS = 3
DIM = len(cohort.FEATURES)


class Packet(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    protocol: Literal["synthetic-icu-24h-logreg-v1"]
    run: str = Field(pattern=r"^[0-9a-f]{32}$")
    features: list[str]
    device: Literal["cpu", "cuda"]
    weights: list[float] = Field(min_length=DIM + 1, max_length=DIM + 1)


class First(Packet):
    stage: Literal["start"]
    mean: list[float] = Field(min_length=DIM, max_length=DIM)
    std: list[float] = Field(min_length=DIM, max_length=DIM)
    longer: list[float] = Field(min_length=DIM + 1, max_length=DIM + 1)


class Second(Packet):
    stage: Literal["continue"]
    parent: str = Field(pattern=r"^[0-9a-f]{64}$")


def read_packet(path, expected, kind):
    """Check the bytes that will actually be parsed against the sender's separate digest."""
    with Path(path).open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536 or hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Checkpoint size or SHA-256 mismatch")
    packet = kind.model_validate_json(raw)
    vectors = [packet.weights]
    if isinstance(packet, First):
        vectors += [packet.mean, packet.std, packet.longer]
    if any(np.max(np.abs(v)) > np.finfo(np.float32).max for v in vectors):
        raise ValueError("Checkpoint contains out-of-range model values")
    if packet.features != list(cohort.FEATURES):
        raise ValueError("Feature order mismatch")
    if isinstance(packet, First) and min(packet.std) <= 0:
        raise ValueError("Invalid normalization scale")
    return packet


def _site(stage, home, device):
    hid, seed = SITES[stage]
    cfg = synth.SynthConfig(seed=seed, regions={"Midwest": 1}, n_unknown_region=0,
                            stays_per_hospital=(500, 600), cross_hospital_rate=0)
    tables = synth.generate(cfg)
    # Independent generator calls start numbering people and hospitals at one.
    for key in ("hospital", "patient"):
        tables[key]["hospitalid"] = hid
    people = tables["patient"]
    people["uniquepid"] = f"site{hid}-" + people["uniquepid"]
    info, = build_network(tables, home)
    policy = Policy.model_validate(next(p for p in json.loads(
        Path(__file__).with_name("demo_policies.json").read_text()) if p["hospital"] == hid))
    if stage == "evaluate" and (policy.train or policy.export_weights or not policy.evaluate):
        raise PermissionError("The held-out site must allow evaluation only")
    db = Path(info.db_path)
    (db.parent / "policy.json").write_text(policy.model_dump_json())
    with duckdb.connect(info.db_path) as con:
        con.execute("CREATE TABLE study_consent AS SELECT person_id, ? AS purpose, "
                    "person_id % 7 <> 0 AS granted FROM person", [STUDY])
    return LocalStudy(info, device)


def _request(site, action, **fields):
    reply = site.handle(dict(action=action, study=STUDY, **fields))
    if reply.get("blocked"):
        raise PermissionError(f"Hospital refused {action}")
    return reply


def _train(site, weights, start):
    for step in range(start, start + EPOCHS):
        weights = _request(site, "fit", weights=weights, round=step)["weights"]
    return weights


def run(stage, out, *, first=None, first_sha=None, second=None, second_sha=None, device="cpu"):
    if stage not in SITES or device not in ("cpu", "cuda"):
        raise ValueError("Unknown role or device")
    if device == "cuda" and (stage == "evaluate" or not torch.cuda.is_available()):
        raise ValueError("CUDA requires a training role and an available GPU")
    inputs = [first, first_sha, second, second_sha]
    required = {"start": 0, "continue": 2, "evaluate": 4}[stage]
    if any(v is None for v in inputs[:required]) or any(v is not None for v in inputs[required:]):
        raise ValueError("Provide exactly the upstream packets and digests for this role")
    a = read_packet(first, first_sha, First) if first else None
    b = read_packet(second, second_sha, Second) if second else None
    if b and (b.run != a.run or b.parent != first_sha or b.weights == a.weights):
        raise ValueError("The second checkpoint does not descend from the first")
    run_id = a.run if a else uuid4().hex
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory() as tmp:
        site = _site(stage, Path(tmp), device)
        if stage == "start":
            # Only A training patients define the feature coordinates. Freeze them at B and C.
            mean, std = fl.federated_normalization([site.node], {"A": [site.node]}, False)
            mean, std = mean.tolist(), np.where(std <= 1e-6, 1., std).tolist()
        else:
            mean, std = a.mean, a.std
        permit = _request(site, "start", mean=mean, std=std)
        if not permit["quality"] or not permit["score" if stage == "evaluate" else "train"]:
            raise PermissionError("Local quality or study policy check failed")
        metadata = dict(protocol="synthetic-icu-24h-logreg-v1", features=list(cohort.FEATURES),
                        run=run_id, device=device)
        if stage == "start":
            weights = _train(site, [0.] * (DIM + 1), 0)
            longer = _train(site, weights, EPOCHS)
            result = First(**metadata, stage="start", mean=mean, std=std, weights=weights,
                           longer=longer).model_dump()
        elif stage == "continue":
            weights = _train(site, a.weights, EPOCHS)
            if weights == a.weights:
                raise ValueError("No change to the received model")
            result = Second(**metadata, stage="continue", weights=weights, parent=first_sha).model_dump()
        else:
            candidates = {"first": a.weights, "first_longer": a.longer, "continued": b.weights}
            scores = {k: _request(site, "score", weights=w) for k, w in candidates.items()}
            result = dict(run=run_id, source="synthetic", first_sha=first_sha, second_sha=second_sha,
                          held_out=SITES[stage][0], scores=scores, training_updates=0)
        if not site.log.verify():
            raise ValueError("Invalid local study ledger")
        events = site.log.entries()
        fits = sum(e["kind"] == "fit" for e in events)
        if fits != {"start": 2 * EPOCHS, "continue": EPOCHS, "evaluate": 0}[stage]:
            raise ValueError("Unexpected number of training updates")
        raw = (json.dumps(result, sort_keys=True, allow_nan=False) + "\n").encode()
        digest = hashlib.sha256(raw).hexdigest()
        name = {"start": "first.json", "continue": "second.json", "evaluate": "scores.json"}[stage]
        ledger = Ledger(out / "local.jsonl")
        for event in events:
            ledger.append("local_action", action=event["kind"], fields=event["fields"])
        ledger.append("synthetic_handoff", run=run_id, stage=stage, device=device,
                      site=site.policy.hospital, seed=SITES[stage][1], fits=fits, output=name,
                      first_sha=first_sha, second_sha=second_sha, output_sha=digest, dp=False)
        if not ledger.verify():
            raise ValueError("Invalid handoff ledger")
        (out / name).write_bytes(raw)
        receipt = {"file": name, "sha256": digest, "run": run_id, "stage": stage, "fits": fits,
                   "device": device}
        if stage == "evaluate":
            receipt["scores"] = scores
        return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="stage", required=True)
    for stage in SITES:
        cmd = sub.add_parser(stage)
        cmd.add_argument("--out", required=True, type=Path)
        if stage != "evaluate":
            cmd.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
        if stage != "start":
            cmd.add_argument("--first", required=True, type=Path)
            cmd.add_argument("--first-sha", required=True)
        if stage == "evaluate":
            cmd.add_argument("--second", required=True, type=Path)
            cmd.add_argument("--second-sha", required=True)
    args = parser.parse_args(argv)
    torch.set_num_threads(1)
    print(json.dumps(run(**vars(args)), indent=2))


if __name__ == "__main__":
    main()
