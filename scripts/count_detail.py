"""What extra detail costs: one question answered from tables of growing detail.

    python scripts/count_detail.py runs/detail/network

"How many patients died?" can be read from any table that is split by outcome. The averages follow
from the noise distribution and the default policy, so no answers are simulated. Synthetic networks
only, because the exact counts are read.
"""
import argparse
import pathlib
import sys

import duckdb
import numpy as np

from harmonifl.network import load_registry
from harmonifl.policy import Policy
from harmonifl.query import CountQuery, _cells, too_detailed

EPSILONS = (0.1, 0.3, 1.0)
TABLES = (("Died", ("died",), 10), ("Sex, died", ("sex", "died"), 10),
          ("20-year ages, died", ("age_band", "died"), 20), ("10-year ages, died", ("age_band", "died"), 10),
          ("10-year ages, sex, died", ("age_band", "sex", "died"), 10),
          ("5-year ages, sex, died", ("age_band", "sex", "died"), 5))


def shown(counts, epsilon, min_cell):
    """Average and variance of what the query shows for cells that hold `counts` patients."""
    noise = np.arange(-1000, 1001)
    p = np.exp(-epsilon * np.abs(noise))
    p /= p.sum()  # discrete Laplace, as in analytics.discrete_laplace
    noisy = np.asarray(counts)[..., None] + noise
    noisy = np.where(noisy >= min_cell, noisy, 0)  # a hidden cell adds nothing to a total
    average = noisy @ p
    return average, noisy ** 2 @ p - average ** 2


def measure(network, policy=Policy()):
    if (network / "SOURCE").read_text().strip() != "synthetic":
        raise ValueError("Synthetic networks only: the exact counts are read")
    sites = [duckdb.connect(site.db_path, read_only=True) for site in load_registry(network)]
    rows = []
    for name, groups, width in TABLES:
        grids = [_cells(con, CountQuery(group_by=groups, age_band_years=width), width) for con in sites]
        counts = np.array([list(grid.values()) for grid in grids])
        died = np.array([key[-1] == 1 for key in grids[0]])
        row = {"table": name, "cells": len(died), "exact": int(counts[:, died].sum()), "deaths": [], "warned": []}
        for epsilon in EPSILONS:
            average, variance = shown(counts, epsilon, policy.min_cell)
            row["deaths"].append((average[:, died].sum(), variance[:, died].sum() ** 0.5))
            row["warned"].append(too_detailed([{"cells": [{"count": total}], "suppressed_cells": len(died) - 1,
                                                "min_cell": policy.min_cell, "epsilon": epsilon}
                                               for total in average.sum(1)]))
        rows.append(row)
    for con in sites:
        con.close()
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("network", type=pathlib.Path)
    try:
        rows = measure(parser.parse_args().network)
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
    print(f"Exact answer: {rows[0]['exact']:,} deaths. Each entry: deaths shown on average, plus or minus one "
          "standard deviation.\n")
    print("| Table | Cells per hospital | " + " | ".join(f"epsilon {e:g}" for e in EPSILONS) + " | Warning |")
    print("|---|---:|" + "---:|" * len(EPSILONS) + "---|")
    for r in rows:
        warning = "yes" if all(r["warned"]) else "at some epsilons" if any(r["warned"]) else "no"
        print(f"| {r['table']} | {r['cells']} | " + " | ".join(f"{a:,.0f} ± {sd:,.0f}" for a, sd in r["deaths"])
              + f" | {warning} |")


if __name__ == "__main__":
    main()
