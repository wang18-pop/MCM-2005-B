"""Cross-check small integer timelines by advancing one nanosecond at a time."""
import random
import unittest
from collections import deque

from src.research.model import flow, ticks


def reference(cars, booths, headway, spaces):
    free = {b: 0 for b in range(1, booths + 1)}
    paying = []
    blocked, waiting = deque(), deque()
    events = []
    now = next_id = exit_free = 0

    def release():
        row = blocked.popleft()
        free[row[1]] = now
        return (*row, now)

    while len(events) < len(cars):
        # Cars started in ID order, so simultaneous completions keep that order.
        blocked.extend(row for row in paying if row[4] == now)
        paying = [row for row in paying if row[4] > now]
        if now >= exit_free and (waiting or blocked):
            row = waiting.popleft() if waiting else release()
            exit_free = now + headway
            events.append((*row, now, exit_free))
        while blocked and (spaces is None or len(waiting) < spaces):
            waiting.append(release())
        while free and next_id < len(cars) and cars[next_id][0] <= now:
            arrival, service = cars[next_id]
            booth = min(free, key=lambda b: (free[b], b))
            del free[booth]
            next_id += 1
            paying.append((next_id, booth, arrival, now, now + service))
        now += 1
    return events


class EventTests(unittest.TestCase):
    def test_first_waiting_space(self):
        cars = [(0, 1), (0, 1), (0, 6)]
        for spaces, release, end in [(0, 5, 15), (1, 2, 13)]:
            with self.subTest(spaces=spaces):
                _, second, third = flow(cars, 1, 4, spaces)
                self.assertEqual(second[5:7], (release, 5))
                self.assertEqual((third[3], third[7]), (release, end))

    def test_invalid_timelines(self):
        for cars in ([(0, 0)], [(1, 1), (0, 1)], [(-1, 1)], [(0, 1.5)]):
            with self.assertRaises(ValueError):
                list(flow(cars, 1, 1, 0))
        for params in ((0, 1, None), (1, 0, 1), (1, 1, -1), (1, 1, False)):
            with self.assertRaises(ValueError):
                list(flow([], *params))

    def test_decimal_tie_and_cutoff(self):
        cars = [(0, ticks(0.8)), (ticks(0.1), ticks(0.7))]
        events = list(flow(cars, 2, ticks(0.1), None))
        self.assertEqual([(e[0], e[4], e[7]) for e in events],
                         [(1, 800_000_000, 900_000_000), (2, 800_000_000, 1_000_000_000)])
        self.assertEqual(sum(e[7] >= ticks(0.9) for e in events), 2)

    def test_simultaneous_release_and_blocking(self):
        # At t=2 car 2 (booth 2) and car 3 (booth 1) pay together.
        cars = [(0, 1), (0, 2), (1, 1), (2, 2), (2, 1), (4, 1)]
        for headway in (1, 4):
            for spaces in (None, 0, 1, 2):
                with self.subTest(headway=headway, spaces=spaces):
                    self.assertEqual(list(flow(cars, 2, headway, spaces)),
                                     reference(cars, 2, headway, spaces))

    def test_small_timelines(self):
        rng = random.Random(509)
        for i in range(100):
            arrivals = sorted(rng.randrange(20) for _ in range(i % 17))
            cars = [(a, rng.randint(1, 6)) for a in arrivals]
            booths, headway = rng.randint(1, 4), rng.randint(1, 7)
            for spaces in (None, 0, 1, 3):
                with self.subTest(case=i, spaces=spaces):
                    self.assertEqual(list(flow(cars, booths, headway, spaces)),
                                     reference(cars, booths, headway, spaces))
