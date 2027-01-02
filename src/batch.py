"""Run toll plaza simulations from the repository root."""
import argparse
import csv
import hashlib
import json
import math
import platform
import shutil
import statistics
import tempfile
from fractions import Fraction
from itertools import groupby
from operator import itemgetter
from pathlib import Path

from .engine import discharge, samples, simulate, toll_completions, validate

EXAMPLES = """Examples:
  python -m src.batch --config configs/default.json --demo
  python -m src.batch --config configs/default.json --full"""
KEY = ("alpha", "arrival_rate_vph", "booths")
MEASURES = ("avg_wait_s", "avg_merge_delay_s", "avg_total_time_s", "throughput_vph", "backlog")


def feasible(config):
    # Compare decimal inputs exactly, including at the strict capacity limits.
    rate, service, cap, alpha = (Fraction(str(config[k])) for k in
                                 ("arrival_rate_vph", "service_time_s", "merge_capacity_vph", "alpha"))
    b, lanes = config["booths"], config["lanes"]
    return rate * service < 3600 * b and rate * (lanes + alpha * (b - lanes)) < cap * lanes


def experiments(config):
    validate(config)
    if config.get("version") != "1.0":
        raise ValueError("expected config version 1.0")
    repeats = config.get("repeats")
    if type(repeats) is not int or repeats < 2:
        raise ValueError("repeats must be an integer >= 2 for sample SD")
    for name, field in zip(("alpha_grid", "rate_grid", "booth_grid"), KEY):
        values = config.get(name)
        if not isinstance(values, list) or not values:
            raise ValueError(f"{name} must be a nonempty list")
        for value in values:
            validate(dict(config, **{field: value}))
        if len(set(values)) != len(values):
            raise ValueError(f"duplicate values in {name}")

    runs = []
    first = config["random_seed"]
    for rate in config["rate_grid"]:
        for seed in range(first, first + repeats):
            scenario = dict(config, arrival_rate_vph=rate, random_seed=seed)
            cars = samples(scenario)
            for booths in config["booth_grid"]:
                entry = dict(scenario, booths=booths)
                paid = toll_completions(entry, cars)
                for alpha in config["alpha_grid"]:
                    case = dict(entry, alpha=alpha)
                    validate(case)
                    row = discharge(case, paid)["metrics"]
                    if any(not math.isfinite(row[k]) or row[k] < 0 for k in MEASURES):
                        raise ValueError(f"invalid metrics for {alpha}, {rate}, {booths}, {seed}")
                    runs.append(row)

    runs.sort(key=itemgetter(*KEY, "seed"))
    summary = []
    for key, group in groupby(runs, itemgetter(*KEY)):
        rows = list(group)
        row = dict(zip(KEY, key))
        valid = int(feasible(config | row))
        row.update({k: statistics.mean(r[k] for r in rows) for k in MEASURES})
        row["sd_total_s"] = statistics.stdev(r["avg_total_time_s"] for r in rows)
        row["feasible"] = valid
        summary.append(row)

    best = []
    for (alpha, rate), group in groupby(summary, itemgetter(*KEY[:2])):
        winner = min((r for r in group if r["feasible"]),
                     key=itemgetter("avg_total_time_s", "booths"), default=None)
        best.append(dict(alpha=alpha, arrival_rate_vph=rate,
                         best_booths=winner["booths"] if winner else "",
                         status="ok" if winner else "overloaded"))
    return {"runs.csv": runs, "summary.csv": summary, "best.csv": best}


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def source_hashes():
    return {p.name: digest(p) for p in (Path(__file__), Path(__file__).with_name("engine.py"))}


def verify_manifest(directory, config):
    """Reject incomplete or stale official outputs, including interrupted publication."""
    try:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        # Dict equality conflates 4 and 4.0, but the scheduler needs integer booth IDs.
        same_config = (isinstance(manifest, dict) and
                       json.dumps(manifest.get("config"), sort_keys=True) == json.dumps(config, sort_keys=True))
    except RecursionError as exc:
        raise ValueError("manifest.json: excessive nesting") from exc
    n = len(config["rate_grid"]) * len(config["alpha_grid"])
    groups = n * len(config["booth_grid"])
    rows = {"runs.csv": groups * config["repeats"], "summary.csv": groups, "best.csv": n}
    if not same_config or manifest.get("version") != config["version"] or manifest.get("rows") != rows:
        raise ValueError("manifest.json: inconsistent configuration or row counts")
    if manifest.get("sha256_lf") != {name: digest(directory / name) for name in rows}:
        raise ValueError("manifest.json: CSV hash mismatch")
    if manifest.get("source_sha256_lf") != source_hashes():
        raise ValueError("manifest.json: simulation source changed")


def publish(tmp, out, names):
    # One writer. Replace the manifest last so interrupted sets can be detected.
    replaced = []
    try:
        for name in names:
            dest = out / name
            backup = tmp / (name + ".old")
            if dest.exists():
                shutil.copyfile(dest, backup)
            (tmp / name).replace(dest)
            replaced.append((dest, backup))
    except (OSError, KeyboardInterrupt):
        for dest, backup in reversed(replaced):
            if backup.exists():
                backup.replace(dest)
            else:
                dest.unlink()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__, usage="%(prog)s --config FILE (--demo | --full)\n" + EXAMPLES,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", required=True, type=Path, help="UTF-8 configuration file")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="write results/demo.json")
    mode.add_argument("--full", action="store_true", help="write three CSVs and results/manifest.json")
    args = parser.parse_args()
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        out = Path("results")
        out.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out) as directory:
            tmp = Path(directory)
            if args.demo:
                data = simulate(config, trace=True)
                name, info = "demo.json", data["metrics"]
                files = []
            else:
                tables = experiments(config)
                for filename, rows in tables.items():
                    with (tmp / filename).open("w", encoding="utf-8", newline="") as handle:
                        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
                        writer.writeheader()
                        writer.writerows(rows)
                files = list(tables)
                info = {k: len(v) for k, v in tables.items()}
                name = "manifest.json"
                data = dict(version=config["version"], config=config, rows=info,
                            command=["python", "-m", "src.batch", "--config", str(args.config), "--full"],
                            python=platform.python_version(), system=platform.system(),
                            machine=platform.machine(), sha256_lf={k: digest(tmp / k) for k in files},
                            source_sha256_lf=source_hashes())
            (tmp / name).write_text(json.dumps(data, allow_nan=False, indent=None if args.demo else 2)
                                    + "\n", encoding="utf-8", newline="\n")
            publish(tmp, out, files + [name])
        print(json.dumps(info))
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
