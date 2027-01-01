import csv
import hashlib
import itertools
import json
import math
import tempfile
import unittest
from pathlib import Path

from src.batch import experiments, feasible, publish
from src.engine import simulate

CFG = json.loads(Path("configs/default.json").read_text(encoding="utf-8"))
OUT = Path("results")
FIELDS = "avg_wait_s avg_merge_delay_s avg_total_time_s throughput_vph backlog".split()


class BatchTests(unittest.TestCase):
    def test_capacity_equality(self):
        self.assertFalse(feasible(dict(CFG, booths=5)))
        self.assertFalse(feasible(dict(CFG, arrival_rate_vph=2880)))
        self.assertTrue(feasible(dict(CFG, arrival_rate_vph=2879.99999999999)))

    def test_invalid_grid(self):
        for key, value in (("rate_grid", []), ("booth_grid", [4, 4]), ("alpha_grid", [None]),
                           ("repeats", 1), ("repeats", True), ("version", "2.0")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                experiments(dict(CFG, **{key: value}))

    def test_failed_publish_restores_prior_set(self):
        with tempfile.TemporaryDirectory() as root:
            out = Path(root)
            tmp = out / "tmp"
            tmp.mkdir()
            (out / "runs.csv").write_bytes(b"prior")
            (tmp / "runs.csv").write_bytes(b"new")
            (tmp / "best.csv").write_bytes(b"partial")
            with self.assertRaises(FileNotFoundError):
                publish(tmp, out, ["runs.csv", "best.csv", "missing"])
            self.assertEqual((out / "runs.csv").read_bytes(), b"prior")
            self.assertFalse((out / "best.csv").exists())

    def test_manifest(self):
        manifest = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["config"], CFG)
        self.assertEqual(manifest["rows"], {"runs.csv": 3600, "summary.csv": 180, "best.csv": 20})
        for folder, key, names in [(OUT, "sha256_lf", manifest["rows"]),
                                   (Path("src"), "source_sha256_lf", ["batch.py", "engine.py"])]:
            for name in names:
                raw = (folder / name).read_bytes().replace(b"\r\n", b"\n")
                self.assertEqual(hashlib.sha256(raw).hexdigest(), manifest[key][name])

    def test_all_rows(self):
        def read(name, fields):
            with (OUT / name).open(encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(reader.fieldnames, fields)
                rows = list(reader)
                self.assertTrue(all(None not in r and None not in r.values() for r in rows))
                return iter(rows)

        key = ["alpha", "arrival_rate_vph", "booths"]
        runs = read("runs.csv", key + ["seed"] + FIELDS)
        summaries = read("summary.csv", key + FIELDS + ["sd_total_s", "feasible"])
        choices = read("best.csv", key[:2] + ["best_booths", "status"])
        demo = json.loads((OUT / "demo.json").read_text(encoding="utf-8"))
        self.assertEqual(demo, simulate(CFG, True))
        for a, rate in itertools.product(CFG["alpha_grid"], CFG["rate_grid"]):
            candidates = []
            for b in CFG["booth_grid"]:
                group = []
                for seed in range(42, 62):
                    r = next(runs)
                    self.assertEqual(tuple(float(r[k]) for k in key + ["seed"]), (a, rate, b, seed))
                    self.assertTrue(all(0 <= float(r[k]) < math.inf for k in FIELDS))
                    if (a, rate, b, seed) == (0.25, 1800, 8, 42):
                        self.assertEqual({k: float(v) for k, v in r.items()}, demo["metrics"])
                    group.append(r)
                s = next(summaries)
                self.assertEqual(tuple(float(s[k]) for k in key), (a, rate, b))
                for k in FIELDS:
                    mean = math.fsum(float(x[k]) for x in group) / 20
                    self.assertAlmostEqual(float(s[k]), mean, places=10)
                t = float(s["avg_total_time_s"])
                sd = math.sqrt(sum((float(x["avg_total_time_s"]) - t)**2 for x in group) / 19)
                self.assertAlmostEqual(float(s["sd_total_s"]), sd, places=10)
                upper = 4 * (1 + (3600 / rate - 1) / a) if a else math.inf
                ok = rate / 360 < b < upper and rate < 3600
                self.assertEqual(s["feasible"], str(int(ok)))
                if ok:
                    candidates.append((t, b))
            best = next(choices)
            self.assertEqual((float(best["alpha"]), float(best["arrival_rate_vph"])), (a, rate))
            expected = (str(min(candidates)[1]), "ok") if candidates else ("", "overloaded")
            self.assertEqual((best["best_booths"], best["status"]), expected)
        for table in (runs, summaries, choices):
            self.assertIsNone(next(table, None))
