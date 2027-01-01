import json
import math
import statistics
import unittest
from pathlib import Path

from src.batch import experiments, feasible
from src.engine import schedule, simulate
from src.study import check_design, compare, contrast

CFG = json.loads(Path("configs/default.json").read_text(encoding="utf-8"))


class StudyTests(unittest.TestCase):
    def test_fixed_validation_design(self):
        check_design(CFG)
        for key, value in [("service_time_s", 8), ("merge_capacity_vph", 4200),
                           ("random_seed", 82), ("rate_grid", [900]), ("warmup_s", 0)]:
            with self.assertRaisesRegex(ValueError, key):
                check_design(dict(CFG, **{key: value}))

    def test_overload_recovery_boundaries(self):
        for field, limit, direction, first in [("merge_capacity_vph", 3937.5, 1, 9),
                                               ("alpha", 0.16, -1, 9),
                                               ("service_time_s", 8.4, -1, 7)]:
            for step, expected in [(0, []), (direction * 1e-8, [first])]:
                cfg = dict(CFG, arrival_rate_vph=3000, **{field: limit + step})
                valid = [b for b in cfg["booth_grid"] if feasible(dict(cfg, booths=b))]
                self.assertEqual(valid, expected)

    def test_reuse_matches_direct_runs(self):
        cfg = dict(CFG, rate_grid=[1800], booth_grid=[8, 4], alpha_grid=[0.375, 0], repeats=2)
        for row in experiments(cfg)["runs.csv"]:
            direct = simulate(dict(cfg, booths=row["booths"], alpha=row["alpha"],
                                   random_seed=row["seed"]))
            self.assertEqual(row, direct["metrics"])

    def test_headway_identity_with_overtaking_and_idle_gaps(self):
        cfg = dict(CFG, warmup_s=0)
        events = schedule(cfg, [(0, 4), (1, 1), (1, 1), (2, 1), (20, 1)], True)["events"]
        for q in (0, 0.25, 0.5, 1):
            last = -math.inf
            for e in sorted(events, key=lambda x: x["paid_s"]):
                last = max(e["paid_s"] + 1 + q*0.25, last + 1.25)
                self.assertAlmostEqual(last, e["exit_s"] - (1-q)*0.25)

    def test_envelope_and_tie_break(self):
        # Equal formal times at 4 and 5. At q=0, booth 6 beats both.
        row = compare({6: [10.25]*100, 5: [10.]*100, 4: [10.]*100}, {4: 0, 5: 0.5, 6: 1}, 4)
        self.assertEqual((row["best_q1"], row["best_q0"]), (4, 6))
        self.assertEqual(row["threshold"], (1, 1, 1))
        self.assertEqual(row["margin"], (0, 0, 0))
        # The last competitor to lose to 4 need not be the fastest one at q=1.
        row = compare({4: [10]*100, 5: [10.25]*100, 6: [10.375]*100}, {4: 0, 5: 0.5, 6: 1}, None)
        self.assertEqual(row["threshold"], (0.625,)*3)
        self.assertEqual(row["gain"], (-0.25,)*3)

    def test_paired_band(self):
        lo, mid, hi = contrast([0, 2]*50, [1]*100)
        self.assertEqual(mid, 0)
        self.assertAlmostEqual(hi, 4/math.sqrt(99))
        self.assertEqual(lo, -hi)
        for n in (0, 99, 101):
            with self.assertRaises(ValueError):
                contrast([1]*n, [2]*n)
        with self.assertRaises(ValueError):
            contrast([1]*100, [2]*99)

    def test_single_server_analytic_wait(self):
        # Pollaczek-Khinchine: lambda E[S^2] / (2(1-rho)), no exit feedback.
        cfg = dict(CFG, lanes=1, booths=1, arrival_rate_vph=180, warmup_s=3600, duration_s=72000)
        waits = [simulate(dict(cfg, random_seed=s))["metrics"]["avg_wait_s"] for s in range(182, 222)]
        target = 0.05 * (10**2 + 3**2) / (2 * (1 - 0.05 * 10))
        self.assertLess(abs(statistics.mean(waits) - target), 0.05 * target)
