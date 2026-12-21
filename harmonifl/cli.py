"""Command line: `harmonifl demo`, `harmonifl suite`, `harmonifl harmonize-eicu`."""
from __future__ import annotations

import argparse
import pathlib

from . import experiments, share, synth
from .network import build_network_from_eicu


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="harmonifl", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="quick end-to-end run on a small synthetic network (minutes on a laptop)")
    d.add_argument("--out", default="runs/demo")
    d.add_argument("--seeds", type=int, default=1)
    live = sub.add_parser("federate", help="start five local hospital processes for a synthetic study")
    live.add_argument("--out", type=pathlib.Path, default=pathlib.Path("runs/federation"))
    live.add_argument("--policies", type=pathlib.Path)
    live.add_argument("--rounds", type=int, default=3)
    live.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    ho = sub.add_parser("holdout", help="compare FedAvg and sequential training on unseen synthetic hospitals")
    ho.add_argument("--out", default="runs/holdout")
    ho.add_argument("--seeds", type=int, default=3)
    ho.add_argument("--extended", action="store_true", help="include pooled, surrogate, shuffled and retention")
    ho.add_argument("--networks", type=int, default=1)
    ho.add_argument("--rounds", type=int, default=5)
    fault = sub.add_parser("faults", help="paired synthetic E8 quality and training noise comparison")
    fault.add_argument("--out", type=pathlib.Path, default=pathlib.Path("runs/faults"))
    fault.add_argument("--seeds", type=int, default=5)
    s = sub.add_parser("suite", help="E1-E9 without audits; reuses OUT/network if it already exists")
    s.add_argument("--out", default="runs/suite")
    s.add_argument("--seeds", type=int, default=5)
    s.add_argument("--no-audits", action="store_true")
    s.add_argument("--no-faults", action="store_true", help="skip E8 (needed for networks built from real eICU)")
    s.add_argument("--no-gate", action="store_true", help="train on hospitals that fail the DQ gate too")
    h = sub.add_parser("harmonize-eicu", help="real eICU-CRD or the open demo -> per-hospital OMOP (LOCAL ONLY)")
    h.add_argument("--eicu-dir", required=True)
    h.add_argument("--out", required=True, help="writes OUT/network; then run `harmonifl suite --out OUT --no-faults --no-audits`")
    h.add_argument("--min-stays", type=int, default=100)
    sh = sub.add_parser("share", help="write RUN/shareable_summary.md: aggregates only, small cells suppressed")
    sh.add_argument("--run", required=True)
    x = sub.add_parser("crosssite-check", help="count patients with stays at >1 hospital (one aggregate number)")
    x.add_argument("--eicu-dir", required=True)
    fg = sub.add_parser("figures", help="redraw RUN/figures/*.svg from RUN/results.json")
    fg.add_argument("--run", required=True)
    sv = sub.add_parser("serve", help="HL7 CDS Hooks service for a released model (e.g. RUN/models/E7_eps3.npz)")
    sv.add_argument("--model", required=True)
    sv.add_argument("--port", type=int, default=8080)
    a = p.parse_args(argv)
    if getattr(a, "seeds", 1) < 1:
        p.error("--seeds must be positive")
    if a.cmd == "demo":
        experiments.main_demo(a.out, quick=True, seeds=a.seeds)
    elif a.cmd == "federate":
        from .federation import run

        result = run(a.out, a.rounds, a.device, a.policies)
        for arm, stats in result["results"].items():
            print(arm, stats)
        print(f"wrote {a.out}/federation.json")
    elif a.cmd == "holdout":
        from .holdout import run_holdout

        if min(a.seeds, a.rounds, a.networks) < 1:
            p.error("--seeds, --networks and --rounds must be positive")
        result = run_holdout(pathlib.Path(a.out), a.seeds, a.rounds, a.extended, a.networks)
        for arm, stats in result["summary"].items():
            print(arm, stats)
        print(f"wrote {a.out}/holdout.json")
    elif a.cmd == "faults":
        experiments.fault_demo(a.out, a.seeds)
    elif a.cmd == "suite":
        experiments.run_suite(a.out, synth.SynthConfig(), seeds=tuple(range(a.seeds)),
                              audits=not a.no_audits, faults=not a.no_faults, gate=not a.no_gate)
    elif a.cmd == "harmonize-eicu":
        infos = build_network_from_eicu(a.eicu_dir, pathlib.Path(a.out) / "network", min_stays=a.min_stays)
        print(f"built {len(infos)} hospital nodes under {a.out}/network")
    elif a.cmd == "share":
        share.shareable_summary(a.run)
        print(f"wrote {a.run}/shareable_summary.md")
    elif a.cmd == "figures":
        import json

        from .figures import make_figures
        make_figures(json.loads((pathlib.Path(a.run) / "results.json").read_text()), pathlib.Path(a.run) / "figures")
        print(f"wrote {a.run}/figures/privacy_utility.svg and arms.svg")
    elif a.cmd == "serve":
        import uvicorn

        from .cds import create_app
        uvicorn.run(create_app(a.model), host="127.0.0.1", port=a.port)
    elif a.cmd == "crosssite-check":
        print(f"patients with stays at more than one hospital: {share.crosssite_count(a.eicu_dir)}")


if __name__ == "__main__":
    main()
