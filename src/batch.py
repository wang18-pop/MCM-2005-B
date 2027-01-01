"""Run toll plaza simulations from the repository root."""
import argparse
import json
import tempfile
from pathlib import Path

from .engine import simulate


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     epilog="Examples: python -m src.batch --config configs/default.json --demo")
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--demo", required=True, action="store_true", help="write results/demo.json")
    args = parser.parse_args()
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        demo = simulate(config, trace=True)
        out = Path("results")
        out.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            path = Path(tmp) / "demo.json"
            path.write_text(json.dumps(demo, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
            path.replace(out / path.name)
        print(json.dumps(demo["metrics"]))
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
