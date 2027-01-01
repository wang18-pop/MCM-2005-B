import json
import random
import unittest
from pathlib import Path

from src.engine import simulate, schedule

CONFIG = json.loads(Path("configs/default.json").read_text(encoding="utf-8"))


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.one = dict(CONFIG, lanes=1, booths=1, alpha=0, warmup_s=0, merge_capacity_vph=1800)

    def test_single_booth(self):
        result = schedule(self.one, [(0, 3), (1, 3)], True)
        self.assertEqual([e["exit_s"] for e in result["events"]], [5, 8])
        self.assertEqual(result["metrics"]["avg_wait_s"], 1)

    def test_overtake_and_ties(self):
        two = dict(self.one, booths=2)
        events = schedule(two, [(0, 4), (1, 1), (2, 2), (4, 1)], True)["events"]
        self.assertEqual([e["booth"] for e in events], [1, 2, 2, 1])
        self.assertEqual([e["exit_s"] for e in events], [6, 4, 8, 10])

    def test_cutoffs_and_drain(self):
        cfg = dict(self.one, warmup_s=5, duration_s=5)
        result = schedule(cfg, [(0, 3), (5, 3), (9, 1)], True)
        self.assertEqual([e["exit_s"] for e in result["events"]], [5, 10, 12])
        m = result["metrics"]
        self.assertEqual((m["throughput_vph"], m["backlog"], m["avg_total_time_s"]), (720, 2, 4))
        with self.assertRaisesRegex(ValueError, "no arrivals"):
            schedule(cfg, [(1, 10)])
        with self.assertRaises(ValueError):
            schedule(cfg, [(10, 1)])

    def test_replay(self):
        cfg = CONFIG.copy()
        state = random.getstate()
        result = simulate(cfg, True)
        self.assertEqual(result, simulate(cfg, True))
        self.assertEqual(simulate(cfg), dict(result, events=[]))
        self.assertEqual(random.getstate(), state)
        self.assertEqual(cfg, CONFIG)
        other = simulate(dict(cfg, booths=4, alpha=0), True)
        for a, b in zip(result["events"], other["events"], strict=True):
            self.assertEqual(a["arrival_s"], b["arrival_s"])
            self.assertAlmostEqual(a["paid_s"] - a["start_s"], b["paid_s"] - b["start_s"])

    def test_invalid(self):
        for k, v in (("lanes", 0), ("booths", 3), ("booths", 5.0), ("alpha", -1),
                     ("warmup_s", -1), ("random_seed", True), ("duration_s", 0),
                     ("arrival_rate_vph", 0), ("service_time_s", None), ("service_time_s", 10**400),
                     ("merge_capacity_vph", 0), ("alpha", float("nan")), ("duration_s", float("inf"))):
            with self.subTest(k=k), self.assertRaises(ValueError):
                simulate(dict(CONFIG, **{k: v}))

    def test_event_invariants(self):
        for b, rate in [(4, 3000), (8, 1800), (12, 3000)]:
            result = simulate(dict(CONFIG, booths=b, arrival_rate_vph=rate), True)
            events = result["events"]
            available = [0] * b
            for i, e in enumerate(events, 1):
                a, start, paid, merge, end = (e[k + "_s"] for k in
                                              ("arrival", "start", "paid", "merge", "exit"))
                self.assertEqual(e["id"], i)
                self.assertTrue(0 <= a < 4200 and a <= start < paid <= merge < end)
                self.assertAlmostEqual(end - a, (start-a) + (paid-start) + (merge-paid) + (end-merge))
                j = available.index(min(available))
                self.assertEqual(e["booth"], j + 1)
                self.assertEqual(start, max(a, available[j]))
                available[j] = paid
            last = 0
            for e in sorted(events, key=lambda x: x["paid_s"]):
                self.assertEqual(e["merge_s"], max(last, e["paid_s"]))
                last = e["exit_s"]
                self.assertAlmostEqual(last - e["merge_s"], 1 + 0.25 * (b/4 - 1))
            m = result["metrics"]
            before = sum(e["exit_s"] < 600 for e in events)
            self.assertEqual(len(events), before + m["throughput_vph"] + m["backlog"])
            self.assertEqual(m["backlog"], sum(e["exit_s"] >= 4200 for e in events))
