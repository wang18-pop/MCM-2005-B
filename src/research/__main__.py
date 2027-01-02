"""Reproduce the paired stress study. Run from the repository root (Python 3.11)."""
import argparse
import csv
import json
import platform
import tempfile
from pathlib import Path

from ..batch import digest, publish
from ..study import check_design
from .experiments import capacity, summarize, trials

OUT = Path("results/research")
CFG = Path("configs/default.json")
FILES = {"trials.csv": 10100, "summary.csv": 113, "capacity.csv": 400}
SOURCES = [CFG, *(Path("src") / f for f in
           ("engine.py", "batch.py", "study.py", "research/model.py",
            "research/experiments.py", "research/__main__.py",
            "research/contrasts.py", "research/regret.py"))]


def generate(config):
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as directory:
        tmp = Path(directory)
        rows = list(trials(config))
        tables = {"trials.csv": rows, "summary.csv": list(summarize(rows)),
                  "capacity.csv": list(capacity(config))}
        for name, table in tables.items():
            if len(table) != FILES[name]:
                raise ValueError(f"unexpected row count in {name}")
            with (tmp / name).open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=table[0].keys(), lineterminator="\n")
                writer.writeheader()
                writer.writerows(table)
        manifest = dict(command="python -m src.research --run", python=platform.python_version(),
                        rows=FILES, source_sha256_lf={p.as_posix(): digest(p) for p in SOURCES},
                        sha256_lf={name: digest(tmp / name) for name in FILES})
        (tmp / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                           encoding="utf-8", newline="\n")
        publish(tmp, OUT, [*FILES, "manifest.json"])


def check():
    manifest = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    if manifest["rows"] != FILES:
        raise ValueError("unexpected research manifest")
    for path in SOURCES:
        if digest(path) != manifest["source_sha256_lf"][path.as_posix()]:
            raise ValueError(f"source changed: {path}")
    for name, count in FILES.items():
        path = OUT / name
        if digest(path) != manifest["sha256_lf"][name]:
            raise ValueError(f"hash mismatch: {path}")
        with path.open(encoding="utf-8", newline="") as handle:
            if sum(1 for _ in csv.DictReader(handle)) != count:
                raise ValueError(f"row count mismatch: {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, usage="%(prog)s (--run | --check)\n"
                                     "Examples: python -m src.research --check\n"
                                     "          python -m src.research --run")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", action="store_true", help="regenerate only results/research data")
    mode.add_argument("--check", action="store_true", help="verify source, hashes and row counts")
    args = parser.parse_args()
    try:
        config = json.loads(CFG.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("expected a configuration object")
        check_design(config)
        if args.run:
            generate(config)
        check()
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(FILES))


if __name__ == "__main__":
    main()
