"""Run python scripts/cost_report.py results.json [ledger.jsonl] locally."""
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean


def render(data, events=None):
    groups = defaultdict(list)
    for row in data["rows"]:
        groups[row["experiment"]].append(row)
    rates = [c["value"] for site in data.get("dq", {}).values() for c in site["checks"]
             if c["name"] == "mapping_coverage_rows" and c.get("value") is not None]
    excluded = data.get("gate_excluded")
    refused = None if events is None else sum(e["kind"] == "refusal" and e.get("request") == "stratified_count"
                                             for e in events)
    lines = ["# Study costs", "", "| Arm | Runs | Mean AUROC | Max ε per run | Mean uploaded B | Mean seconds |",
             "|---|---:|---:|---:|---:|---:|"]
    for arm, rows in sorted(groups.items()):
        def fmt(key, statistic=mean):
            values = [r.get(key) for r in rows]
            return "n/a" if None in values else f"{statistic(values):.5g}"
        lines.append(f"| {arm} | {len(rows)} | {fmt('auroc')} | {fmt('epsilon_max', max)} | "
                     f"{fmt('bytes_up')} | {fmt('seconds')} |")
    lines += ["", f"- Mean available site mapping coverage by row is {mean(rates):.2%}." if rates
              else "- Mapping coverage unavailable.",
              f"- Sites excluded by the quality gate — {len(excluded) if excluded is not None else 'n/a'}",
              f"- Stratified count refusals in the supplied ledger — {refused if refused is not None else 'n/a'}",
              "", "Prepare local schemas and mappings, run quality checks, then time each fit. "
              "Central pooling requires permission to transfer rows. Federated training needs a coordinator. "
              "Synthetic pooling requires a generator and a release budget at each site.",
              "", "Times and uploads use the runner's instrumented scope. Suite counters omit raw central "
              "transfers, setup, downloads and transport overhead. Zero logged bytes can mean unmetered. "
              "Epsilon covers a specific release or training run only. Missing values imply no guarantee. "
              "Compare arms only within the same runner and split."]
    if "benchmark" in data:
        lines += comparison(data, events)
    return "\n".join(lines)


def comparison(data, events):
    """Run-scoped three-way benchmark. Count only this run's ledger entries."""
    meta = data["benchmark"]
    if not events or events[-1].get("hash") != meta["ledger_head"]:
        raise ValueError("Provide the matching benchmark ledger")
    from harmonifl.ledger import _digest
    previous = "genesis"
    for event in events:
        if event["prev_hash"] != previous or event["hash"] != _digest(event):
            raise ValueError("Invalid benchmark ledger")
        previous = event["hash"]
    releases = [e for e in events if e["kind"] == "synthetic_release"]
    if len(releases) != meta["sites"] or len({e["hospital"] for e in releases}) != meta["sites"]:
        raise ValueError("Expected one synthetic release per participating site")
    if sum(e["kind"] == "benchmark" for e in events) != 3:
        raise ValueError("Expected one ledger for the three-arm run")
    rows = {r["experiment"]: r for r in data["rows"]}
    if len(data["rows"]) != 3 or set(rows) != {"central", "federated", "synthetic"}:
        raise ValueError("Expected three distinct arms")
    lines = ["", "## Matched synthetic comparison", "",
             f"Shared preparation took {meta['setup_seconds']:.4f} seconds. "
             f"{meta['sites']} sites participated for {meta['rounds']} optimizer rounds. "
             "Accuracy uses a fixed 0.5 threshold. "
             f"Always predicting survival scores {meta['survival_accuracy']:.3%}.", "",
             "| Arm | Accuracy | Down B | Total B | Setup |",
             "|---|---:|---:|---:|---|"]
    setup = {"central": "Pool encoded training rows", "federated": "Exchange weights each round",
             "synthetic": "Release local histograms, then pool generated rows"}
    for arm, step in setup.items():
        row = rows[arm]
        lines.append(f"| {arm} | {row['accuracy']:.3%} | {row['bytes_down']:,} | {row['bytes_total']:,} | {step} |")
    counts = sum(e["kind"] == "dp_count" for e in events)
    refused = sum(e["kind"] == "refusal" for e in events)
    lines += ["", f"All arms share the same gate and mapping checks. Count releases: {counts}. "
              f"Refusals: {refused}. No eligibility queries are needed for this fixture.",
              "The synthetic arm made one local histogram release per participating site "
              f"(maximum recorded ε {max(e['epsilon'] for e in releases):.4g}, δ 0). "
              "Central and federated training have no DP guarantee.",
              "Total bytes count training arrays in both directions, including one weight broadcast "
              "per round per site. Evaluation, serving, protocol overhead and network latency are excluded."]
    return lines


def benchmark(out):
    """Create a fresh generated network. Never reuse an input registry or ledger."""
    import time
    from tempfile import TemporaryDirectory
    from harmonifl.experiments import prepare
    from harmonifl.ledger import Ledger
    from harmonifl.synth import SynthConfig
    from harmonifl.synthetic_arm import compare

    out.mkdir(parents=True, exist_ok=False)
    ledger = Ledger(out / "ledger.jsonl")
    config = SynthConfig(seed=3, regions={"Midwest": 2, "South": 2, "West": 1},
                         n_unknown_region=0, stays_per_hospital=(150, 250))
    start = time.perf_counter()
    with TemporaryDirectory() as tmp:
        _, gates, frames, _ = prepare(Path(tmp), config)
    local = {k: f for k, f in frames["first"].items() if gates[k]["passed"]}
    meta = dict(sites=len(local), rounds=20, setup_seconds=time.perf_counter() - start)
    data = dict(benchmark=meta, dq=gates, gate_excluded=[k for k in gates if k not in local],
                rows=compare(local, ledger, rounds=meta["rounds"]))
    if not ledger.verify():
        raise ValueError("Invalid benchmark ledger")
    meta["ledger_head"] = ledger.entries()[-1]["hash"]
    labels = [int(y) for f in local.values() for y in f.loc[f.person_id % 5 == 0, "label"]]
    meta["survival_accuracy"] = 1 - mean(labels)
    (out / "results.json").write_text(json.dumps(data, indent=2, allow_nan=False))
    report = render(data, ledger.entries())
    (out / "costs.md").write_text(report + "\n")
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path, nargs="?")
    parser.add_argument("ledger", type=Path, nargs="?")
    parser.add_argument("--benchmark", type=Path, help="run the generated fixture in a new directory")
    args = parser.parse_args()
    if args.benchmark is not None:
        if args.results:
            parser.error("Do not supply input files with --benchmark")
        print(benchmark(args.benchmark))
    elif args.results:
        events = [json.loads(line) for line in args.ledger.read_text().splitlines() if line.strip()] if args.ledger else None
        print(render(json.loads(args.results.read_text()), events))
    else:
        parser.error("Specify a results file or --benchmark")
