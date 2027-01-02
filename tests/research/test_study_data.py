import csv
import json
import math
import unittest
from collections import defaultdict
from itertools import product
from pathlib import Path
from statistics import mean, stdev

from src.research.__main__ import OUT, check
from src.research.contrasts import paired
from src.research.experiments import demand, headway, measure, pulse, service_stream
from src.research.model import SECOND, flow, ticks
from src.research.regret import regrets

CFG = json.loads(Path("configs/default.json").read_text(encoding="utf-8"))
K = ("0", "1", "2", "4", "inf")


class MetricsTests(unittest.TestCase):
    def test_pulse_preserves_samples_and_boundaries(self):
        for factor in (1.25, 1.75):
            left = 600 + 900 * ((4-factor)/3)
            times = [0, 599, 600, left, left+factor*900, 4200]
            cars = [(ticks(t), i+1) for i, t in enumerate(times)]
            self.assertEqual(pulse(cars, factor),
                             [(ticks(t), i+1) for i, t in enumerate([0, 599, 600, 1500, 2400, 4200])])
            sample = demand(CFG, 2400, 1, 1000)
            shifted = pulse(sample, factor)
            self.assertEqual(shifted, sorted(shifted))
            self.assertEqual([s for _, s in shifted], [s for _, s in sample])
            self.assertTrue(all((a < ticks(600)) == (b < ticks(600)) and b < ticks(4200)
                                for (a, _), (b, _) in zip(sample, shifted, strict=True)))
        with self.assertRaises(ValueError):
            pulse([], 4)

    def test_clock_boundaries(self):
        cars = [(ticks(a), SECOND) for a in (598, 600, 4198, 4199)]
        r = measure(flow(cars, 1, SECOND, 0), 1)
        self.assertEqual((r["arrivals"], r["initial"], r["departed"], r["backlog"]), (3, 1, 2, 2))
        self.assertEqual(r["net_vph"], 1)
        with self.assertRaises(ValueError):
            measure([], 1)

    def test_percentiles_and_cohorts(self):
        # One hundred increasing durations of 2..101 seconds.
        events = []
        for i in range(100):
            t = ticks(600 + 30*i)
            events.append((i+1, i+1, t, t, t+SECOND, t+SECOND,
                           t+(i+1)*SECOND, t+(i+2)*SECOND))
        r = measure(events, 1)
        self.assertEqual([r[f"p{p}_s"] for p in (50, 90, 95, 99)], [51, 91, 96, 100])
        self.assertEqual(r["gap_s"], 90)
        self.assertEqual(r["clear_s"], 31)

    def test_pairing(self):
        rows = [{"seed": i, "value": i} for i in range(40)]
        self.assertEqual(paired(rows, rows[::-1], "value"), (0, 0, 0))
        for bad in (rows[:-1], rows + rows[:1], rows[:-1] + [{"seed": 99, "value": 0}]):
            with self.assertRaises(ValueError):
                paired(rows, bad, "value")

    def test_against_official_grid(self):
        with Path("results/runs.csv").open(encoding="utf-8", newline="") as handle:
            baseline = [r for r in csv.DictReader(handle) if float(r["alpha"]) == 0.25]
        self.assertEqual(len(baseline), 900)
        for row in baseline:
            b = int(row["booths"])
            cars = demand(CFG, int(row["arrival_rate_vph"]), 1, int(row["seed"]))
            m = measure(flow(cars, b, headway(CFG, b), None), 1)
            self.assertEqual(m["departed"], float(row["throughput_vph"]))
            self.assertEqual(m["backlog"], int(row["backlog"]))
            for a, old in (("mean_s", "avg_total_time_s"), ("entry_s", "avg_wait_s"),
                           ("merge_s", "avg_merge_delay_s")):
                self.assertAlmostEqual(m[a], float(row[old]), delta=1e-7)


class DataTests(unittest.TestCase):
    def test_research_tables(self):
        check()
        expected = {}
        for name in ("flat", "peak125", "peak175"):
            for b, k in product(range(7, 12), K):
                expected[name, 2400, 1, b, k] = range(1000, 1100)
        for name, b in product(("regular", "platoon"), range(4, 13)):
            expected[name, 300, 1, b, "inf"] = range(1100, 1200)
        for hours, b, k in product((1, 8), (8, 9), K):
            expected["sustained", 2620, hours, b, k] = range(1200, 1240)

        def key(r):
            return r["profile"], int(r["rate_vph"]), int(r["hours"]), int(r["booths"]), r["spaces"]

        groups = defaultdict(list)
        cohorts = {}
        with (OUT / "trials.csv").open(encoding="utf-8", newline="") as handle:
            for r in csv.DictReader(handle):
                name, rate, hours, b, k = key(r)
                groups[key(r)].append(r)
                seed = int(r["seed"])
                n = int(r["arrivals"])
                self.assertEqual(cohorts.setdefault((seed, hours), n), n)
                self.assertEqual(n+int(r["initial"]), int(r["departed"])+int(r["backlog"]))
                self.assertEqual(float(r["net_vph"]), (n-int(r["departed"]))/hours)
                self.assertTrue(all(0 <= float(v) < math.inf for f, v in r.items()
                                    if f.endswith("_s")))
                self.assertLessEqual(float(r["blocked_s"]), float(r["merge_s"]))
                if k == "inf":
                    self.assertEqual(float(r["blocked_s"]), 0)
                if k == "0":
                    self.assertEqual(r["blocked_s"], r["merge_s"])
                p = [float(r[f"p{i}_s"]) for i in (50, 90, 95, 99)]
                self.assertEqual(p, sorted(p))
        self.assertEqual(set(groups), set(expected))
        with (OUT / "summary.csv").open(encoding="utf-8", newline="") as handle:
            for summary in csv.DictReader(handle):
                group = groups.pop(key(summary))
                self.assertEqual(sorted(int(r["seed"]) for r in group), list(expected[key(summary)]))
                self.assertEqual(int(summary["repeats"]), len(group))
                for f in list(group[0])[6:]:
                    self.assertAlmostEqual(float(summary[f]), mean(float(r[f]) for r in group), places=9)
                se = stdev(float(r["mean_s"]) for r in group) / math.sqrt(len(group))
                self.assertAlmostEqual(float(summary["se_mean_s"]), se)
        self.assertFalse(groups)

    def test_capacity_completeness_and_exit_bound(self):
        expected = set(product((8, 9), K, range(1300, 1340)))
        with (OUT / "capacity.csv").open(encoding="utf-8", newline="") as handle:
            for r in csv.DictReader(handle):
                b = int(r["booths"])
                expected.remove((b, r["spaces"], int(r["seed"])))
                self.assertTrue(0 < float(r["saturated_vph"]) <= 3600 / (1+(b-4)/16) + 1e-8)
                if (r["seed"], b, r["spaces"]) == ("1300", 8, "1"):
                    # A longer feed must give the same pre-drainage departure epochs.
                    cars = [(0, s) for s in service_stream(1300, 22100, 10)]
                    exits = [e[-1] for e in flow(cars, 8, ticks(1.25), 1)]
                    self.assertEqual(float(r["saturated_vph"]),
                                     20000 * 3600 * SECOND / (exits[21999] - exits[1999]))
        self.assertFalse(expected)

    def test_regret_against_summary(self):
        with (OUT / "trials.csv").open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        cells = defaultdict(dict)
        with (OUT / "summary.csv").open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                if row["rate_vph"] == "2400":
                    cells[row["profile"], row["spaces"]][int(row["booths"])] = row
        for field in ("mean_s", "p95_s"):
            for b, (lo, estimate, hi, relative) in regrets(reversed(rows), field).items():
                pairs = [(float(g[b][field]), min(float(x[field]) for x in g.values()))
                         for g in cells.values()]
                self.assertAlmostEqual(estimate, max(x-y for x, y in pairs))
                self.assertAlmostEqual(relative, max(x/y-1 for x, y in pairs))
                self.assertTrue(0 <= lo <= estimate <= hi)
        with self.assertRaises(ValueError):
            regrets(rows[:-1] + [rows[0]], "mean_s")
        with self.assertRaises(ValueError):
            regrets(rows[1:], "mean_s")
