"""Worst-case excess time across 15 demand/storage scenarios at 2400 vehicles/h."""
import argparse
import csv
from collections import defaultdict
from itertools import combinations, product
from statistics import fmean

from ..study import contrast
from .__main__ import OUT, check

BOOTHS = range(7, 12)
SEEDS = range(1000, 1100)
SCENARIOS = set(product(("flat", "peak125", "peak175"), ("0", "1", "2", "4", "inf")))


def regrets(rows, field):
    """Pair every alternative by seed before taking maxima. Self regret is zero."""
    groups = defaultdict(dict)
    for r in rows:
        if int(r["rate_vph"]) != 2400:
            continue
        group = groups[r["profile"], r["spaces"]]
        key = int(r["booths"]), int(r["seed"])
        if key in group:
            raise ValueError("duplicate scenario/booth/seed")
        group[key] = float(r[field])
    keys = set(product(BOOTHS, SEEDS))
    if set(groups) != SCENARIOS or any(set(g) != keys for g in groups.values()):
        raise ValueError("incomplete paired design")

    worst = {b: [0.] * 4 for b in BOOTHS}
    for group in groups.values():
        times = {b: [group[b, s] for s in SEEDS] for b in BOOTHS}
        for a, b in combinations(BOOTHS, 2):
            lo, delta, hi = contrast(times[a], times[b])
            # The relative excess is descriptive only, without confidence bounds.
            for j, band in ((a, (lo, delta, hi, delta / fmean(times[b]))),
                            (b, (-hi, -delta, -lo, -delta / fmean(times[a])))):
                worst[j] = list(map(max, worst[j], band))
    return worst


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, epilog="Examples: python -m src.research.regret")
    parser.parse_args()
    check()
    with (OUT / "trials.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    print("metric,booths,lo_s,max_excess_s,hi_s,max_relative_excess")
    for metric in ("mean_s", "p95_s"):
        for b, values in regrets(rows, metric).items():
            print(metric, b, *(f"{x:.6f}" for x in values), sep=",")
