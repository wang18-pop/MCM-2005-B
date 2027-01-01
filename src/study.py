"""Validate the default four-lane recommendations on 100 unused paired seeds."""
import argparse
import csv
import json
import statistics
from pathlib import Path

from .batch import digest, experiments


def check_design(cfg):
    # This supplement's comparisons and confidence bands are specific to v1.0.
    design = dict(version="1.0", lanes=4, alpha=0.25, random_seed=42, repeats=20,
                  service_time_s=10, merge_capacity_vph=3600, warmup_s=600, duration_s=3600,
                  booth_grid=list(range(4, 13)), rate_grid=[900, 1350, 1800, 2400, 3000])
    for key, expected in design.items():
        if cfg.get(key) != expected:
            raise ValueError(f"study requires default {key}={expected}")


def contrast(left, right):
    """Conservative simultaneous band for a paired mean, 100 runs, df=99."""
    diff = [x - y for x, y in zip(left, right, strict=True)]
    if len(diff) != 100:
        raise ValueError("the study requires 100 paired runs")
    mean = statistics.mean(diff)
    radius = 4 * statistics.stdev(diff) / 10
    return mean - radius, mean, mean + radius


def compare(times, extra, incumbent):
    """times[b] is the ordered vector of run means for one feasible booth count."""
    def winner(q):
        return min(times, key=lambda b: (statistics.mean(times[b]) - (1-q)*extra[b], b))

    row = {"best_q1": winner(1), "best_q0": winner(0)}
    if 4 in times and len(times) > 1:
        gains = {b: contrast(times[4], times[b]) for b in times if b > 4}
        # T_b(q) = T_b(1) - (1-q)*extra[b]. Take the envelope over ALL alternatives.
        row["gain"] = tuple(map(max, zip(*gains.values())))
        row["threshold"] = tuple(max(1 + band[i] / extra[b] for b, band in gains.items())
                                 for i in range(3))
    if incumbent is not None and len(times) > 1:
        margins = [contrast(v, times[incumbent]) for b, v in times.items() if b != incumbent]
        row["margin"] = tuple(map(min, zip(*margins)))
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="Examples: python -m src.study")
    parser.parse_args()
    try:
        cfg = json.loads(Path("configs/default.json").read_text(encoding="utf-8"))
        if not isinstance(cfg, dict):
            parser.error("expected a configuration object")
        check_design(cfg)
        manifest = json.loads(Path("results/manifest.json").read_text(encoding="utf-8"))
        best = Path("results/best.csv")
        if cfg != manifest["config"] or digest(best) != manifest["sha256_lf"][best.name]:
            parser.error("configuration or best.csv differs from manifest, verify the formal results")
        with best.open(encoding="utf-8", newline="") as handle:
            choices = {int(r["arrival_rate_vph"]): int(r["best_booths"]) if r["best_booths"] else None
                       for r in csv.DictReader(handle) if float(r["alpha"]) == cfg["alpha"]}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(f"cannot read formal experiment: {exc}")
    if set(choices) != set(cfg["rate_grid"]):
        parser.error("missing or unexpected rates for the primary scenario")
    rates = sorted(set(range(300, 900, 50)) | set(cfg["rate_grid"]))
    data = experiments(dict(cfg, rate_grid=rates, alpha_grid=[cfg["alpha"]],
                            random_seed=82, repeats=100))
    extra = {b: 3600 / cfg["merge_capacity_vph"] * cfg["alpha"] * (b / cfg["lanes"] - 1)
             for b in cfg["booth_grid"]}
    print("rate best_q1 best_q0 gain_s[lo,mean,hi] q_star[lo,estimate,hi] official margin_s[lo,mean,hi]")
    for rate in rates:
        times = {s["booths"]: [] for s in data["summary.csv"]
                 if s["arrival_rate_vph"] == rate and s["feasible"]}
        for r in data["runs.csv"]:
            if r["arrival_rate_vph"] == rate and r["booths"] in times:
                times[r["booths"]].append(r["avg_total_time_s"])
        if not times:
            print(rate, "overloaded")
            continue
        incumbent = choices.get(rate)
        row = compare(times, extra, incumbent)

        def band(key):
            return ",".join(f"{x:.6f}" for x in row[key]) if key in row else "-"

        print(rate, row["best_q1"], row["best_q0"], band("gain"), band("threshold"),
              incumbent or "-", band("margin"))


if __name__ == "__main__":
    main()
