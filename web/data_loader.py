"""Read the paired experiment tables without ranking the candidates again."""

import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "web/tests/fixtures"
MEASURES = ("avg_wait_s", "avg_merge_delay_s", "avg_total_time_s",
            "throughput_vph", "backlog", "sd_total_s")


def capacities(config, alpha, rate, booths):
    toll = 3600 * booths / config["service_time_s"]
    exit_vph = config["merge_capacity_vph"] / (
        1 + alpha * (booths / config["lanes"] - 1)
    )
    reasons = {
        (False, False): "",
        (True, False): "收费能力不足",
        (False, True): "出口合流能力不足",
        (True, True): "收费能力与出口合流能力两者均不足",
    }
    return dict(toll_capacity_vph=toll, exit_capacity_vph=exit_vph,
                bottleneck_capacity_vph=min(toll, exit_vph),
                overload_reason=reasons[rate >= toll, rate >= exit_vph])


def matching_rows(path, alpha, rate):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("invalid CSV header")
        for row in reader:
            if float(row["alpha"]) == alpha and int(row["arrival_rate_vph"]) == rate:
                yield row


def compare(baseline, recommended, rows):
    diff = None
    if recommended is None:
        counts = {}
        for row in rows:
            reason = row["overload_reason"]
            counts[reason] = counts.get(reason, 0) + 1
        reasons = "，".join(f"{n} 个方案{reason}" for reason, n in counts.items())
        message = f"{reasons}。没有可行窗口数，无法与每车道一窗比较节时。"
    else:
        diff = recommended["avg_total_time_s"] - baseline["avg_total_time_s"]
        change = f"减少 {-diff:.3f} s" if diff < 0 else f"增加 {diff:.3f} s"
        if diff == 0:
            change = "相同"
        message = f"与每车道一窗（4 窗）相比，推荐方案平均每车总时间{change}。"
        message += ("两种方案均可行。" if baseline["feasible"] else
                    "4 窗已过载，差值仅适用于本次观察时段。")
    return dict(delta_total_s=diff, both_feasible=bool(recommended and baseline["feasible"]),
                conclusion=message)


def read_summary(directory, config, alpha, arrival_rate_vph):
    rate = arrival_rate_vph
    pair = dict(alpha=alpha, arrival_rate_vph=rate)
    rows = []
    for raw in matching_rows(directory / "summary.csv", alpha, rate):
        b = int(raw["booths"])
        values = {key: float(raw[key]) for key in MEASURES}
        if not all(math.isfinite(x) and x >= 0 for x in values.values()):
            raise ValueError("invalid measure")
        capacity = capacities(config, alpha, rate, b)
        feasible = int(raw["feasible"])
        if feasible != int(not capacity["overload_reason"]):
            raise ValueError("inconsistent feasibility flag")
        rows.append(dict(**pair, booths=b, feasible=feasible, **values, **capacity))
    rows.sort(key=lambda r: r["booths"])
    if [r["booths"] for r in rows] != sorted(config["booth_grid"]):
        raise ValueError("incomplete or duplicate booth grid")

    record, = matching_rows(directory / "best.csv", alpha, rate)
    status = record["status"]
    best_b = None if record["best_booths"] == "" else int(record["best_booths"])
    feasible_rows = {r["booths"]: r for r in rows if r["feasible"]}
    if not ((status == "ok" and best_b in feasible_rows) or
            (status == "overloaded" and best_b is None and not feasible_rows)):
        raise ValueError("inconsistent recommendation")
    baseline = next(r for r in rows if r["booths"] == config["lanes"])
    return dict(**pair, rows=rows, best=dict(**pair, best_booths=best_b, status=status),
                baseline_one_per_lane=baseline,
                comparison_vs_baseline=compare(baseline, feasible_rows.get(best_b), rows))
