"""Paired estimates from the verified stress trials. No simulation or file writes."""
import argparse
import csv
from collections import defaultdict
from math import sqrt
from statistics import fmean, stdev

from .__main__ import OUT, check


def paired(left, right, field):
    """Match by explicit seed, never by file order. Two-sided pointwise t bands."""
    def index(rows):
        by_seed = {int(r["seed"]): float(r[field]) for r in rows}
        if len(by_seed) != len(rows):
            raise ValueError("duplicate seed")
        return by_seed

    a, b = index(left), index(right)
    if a.keys() != b.keys() or len(a) not in (40, 100):
        raise ValueError("missing or unmatched seeds")
    delta = [a[s] - b[s] for s in sorted(a)]
    mean = fmean(delta)
    radius = {40: 2.023, 100: 1.985}[len(a)] * stdev(delta) / sqrt(len(a))
    return mean, mean - radius, mean + radius


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     epilog="Examples: python -m src.research.contrasts")
    parser.parse_args()
    check()
    groups = defaultdict(list)
    for name in ("trials.csv", "capacity.csv"):
        with (OUT / name).open(encoding="utf-8", newline="") as handle:
            for r in csv.DictReader(handle):
                groups[r.get("profile", "saturated"), int(r.get("hours", 0)),
                       int(r["booths"]), r["spaces"]].append(r)

    def show(label, left, right, field):
        band = paired(groups[left], groups[right], field)
        print(label, field, *(f"{v:.6f}" for v in band), sep=",")

    print("comparison,metric,delta,lo95,hi95")
    show("primary_peak125_B8_K0-minus-inf", ("peak125", 1, 8, "0"),
         ("peak125", 1, 8, "inf"), "mean_s")
    for k in ("0", "1", "2", "4", "inf"):
        show(f"saturated_K{k}_B9-minus-8", ("saturated", 0, 9, k),
             ("saturated", 0, 8, k), "saturated_vph")
    for name in ("regular", "platoon"):
        show(f"{name}_B4-minus-5", (name, 1, 4, "inf"), (name, 1, 5, "inf"), "mean_s")
    for b, k in ((8, "0"), (9, "0"), (8, "1")):
        show(f"sustained_B{b}_K{k}_8h-minus-1h", ("sustained", 8, b, k),
             ("sustained", 1, b, k), "mean_s")
    for field in ("mean_s", "p95_s", "gap_s", "clear_s"):
        show("peak175-minus-flat_B8_K0", ("peak175", 1, 8, "0"), ("flat", 1, 8, "0"), field)


if __name__ == "__main__":
    main()
