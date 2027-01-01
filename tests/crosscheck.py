"""Independent replay of all default CSV measurements. Run python tests/crosscheck.py."""
import csv
import math
import random
from itertools import product


def tolls(rate, seed, booths):
    arrivals = random.Random(f"arrival:{seed}")
    services = random.Random(f"service:{seed}")
    sigma = math.sqrt(math.log(1.09))
    free = [0.] * booths
    t = 0.
    paid = []
    while True:
        t -= math.log(1 - arrivals.random()) / (rate / 3600)
        if t >= 4200:
            return sorted(paid)
        j = free.index(min(free))
        start = max(t, free[j])
        service = 10 * math.exp(sigma * services.normalvariate(0, 1) - sigma**2 / 2)
        free[j] = start + service
        paid.append((free[j], len(paid), t, start))


def reference(paid, alpha, booths):
    h = 1 + alpha * (booths - 4) / 4
    offset = 0.
    exits = backlog = 0
    observed = []
    for i, (c, _, a, b) in enumerate(paid):
        # Unroll the single-server recurrence into a cumulative maximum.
        offset = max(offset, c - i*h)
        e = offset + (i+1)*h
        exits += 600 <= e < 4200
        backlog += e >= 4200
        if a >= 600:
            observed.append((b-a, e-h-c, e-a))
    return [math.fsum(column)/len(observed) for column in zip(*observed)] + [exits, backlog]


if __name__ == "__main__":
    with open("results/runs.csv", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        next(reader)
        rows = {}
        for row in reader:
            values = tuple(map(float, row))
            if len(values) != 9 or not all(map(math.isfinite, values)):
                raise ValueError(f"invalid run at line {reader.line_num}")
            if values[:4] in rows:
                raise ValueError(f"duplicate run at line {reader.line_num}")
            rows[values[:4]] = list(values[4:])
    worst = 0
    for rate, seed, b in product([900, 1350, 1800, 2400, 3000], range(42, 62), range(4, 13)):
        paid = tolls(rate, seed, b)
        for a in [0, 0.125, 0.25, 0.375]:
            key = a, rate, b, seed
            actual = rows.pop(key)
            expected = reference(paid, a, b)
            error = max(abs(x-y) for x, y in zip(actual[:3], expected[:3]))
            if error > 1e-8 or actual[3:] != expected[3:]:
                raise AssertionError((key, actual, expected))
            worst = max(worst, error)
    if rows:
        raise AssertionError("unexpected scenarios")
    print(f"3600 runs: max absolute error {worst:.3g} s, all departure/backlog counts match")
