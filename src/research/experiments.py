"""Predefined paired stress experiments, separate from the v1.0 grid."""
import math
import random
from itertools import groupby
from statistics import fmean, stdev

from ..engine import SIGMA, exit_capacity, samples
from .model import SECOND, flow, ticks

BUFFERS = (0, 1, 2, 4, None)
WARM = 600 * SECOND
PEAK_END = WARM + 1800 * SECOND
KEY = ("profile", "rate_vph", "hours", "booths", "spaces")


def headway(cfg, b):
    return ticks(3600 / exit_capacity(dict(cfg, booths=b)))


def demand(cfg, rate, hours, seed):
    case = dict(cfg, arrival_rate_vph=rate, random_seed=seed, duration_s=hours * 3600)
    return [(ticks(a), ticks(s)) for a, s in samples(case)]


def pulse(cars, factor):
    """Inverse integrated intensity. Peak in the second quarter of the observed hour."""
    if factor not in (1.25, 1.75):
        raise ValueError("expected a 1.25 or 1.75 peak multiplier")
    low = (4 - factor) / 3
    quarter = 900 * SECOND
    left, right = round(low * quarter), round((low + factor) * quarter)
    shifted = []
    for arrival, service in cars:
        t = arrival - WARM
        if t < 0:
            mapped = t
        elif t < left:
            mapped = round(t / low)
        elif t < right:
            mapped = quarter + round((t - left) / factor)
        else:
            mapped = 2 * quarter + round((t - right) / low)
        shifted.append((WARM + mapped, service))
    return shifted


def measure(events, hours):
    """Arrival cohort tracked through drainage. Flow and stock use clock-time boundaries."""
    end = WARM + hours * 3600 * SECOND
    totals = []
    waits = [0] * (hours * 12)
    counts = [0] * len(waits)
    entry = blocked = merge_wait = before = after = departed = last_pre = 0
    for _, _, a, start, paid, release, merge, exit_at in events:
        if not 0 <= a < end or not a <= start < paid <= release <= merge < exit_at:
            raise ValueError("invalid event chronology")
        before += a < WARM <= exit_at
        after += exit_at >= end
        departed += WARM <= exit_at < end
        if a < PEAK_END:
            last_pre = max(last_pre, exit_at)
        if a >= WARM:
            totals.append(exit_at - a)
            entry += start - a
            blocked += release - paid
            merge_wait += merge - paid  # includes blocked time
            j = (a - WARM) // (300 * SECOND)
            waits[j] += (start - a) + (merge - paid)
            counts[j] += 1
    n = len(totals)
    if not n or before + n != after + departed:
        raise ValueError("empty cohort or violated vehicle balance")
    totals.sort()
    means = [w / c for w, c in zip(waits, counts) if c]
    result = dict(arrivals=n, departed=departed, initial=before, backlog=after,
                  net_vph=(after-before)/hours, entry_s=entry/n/SECOND,
                  blocked_s=blocked/n/SECOND, merge_s=merge_wait/n/SECOND,
                  mean_s=sum(totals)/n/SECOND, gap_s=(max(means)-min(means))/SECOND,
                  clear_s=max(0, last_pre-PEAK_END)/SECOND)
    for p in (50, 90, 95, 99):
        result[f"p{p}_s"] = totals[(n*p-1)//100] / SECOND
    return result


def service_stream(seed, count, mean):
    service = random.Random(f"service:{seed}")
    mu = math.log(mean) - SIGMA**2 / 2
    return [ticks(service.lognormvariate(mu, SIGMA)) for _ in range(count)]


def scenarios(cfg):
    for seed in range(1000, 1100):
        cars = demand(cfg, 2400, 1, seed)
        for profile, traffic in (("flat", cars), ("peak125", pulse(cars, 1.25)),
                                 ("peak175", pulse(cars, 1.75))):
            yield profile, 2400, 1, seed, traffic, range(7, 12), BUFFERS

    for seed in range(1100, 1200):
        services = service_stream(seed, 350, cfg["service_time_s"])
        uniform = [(ticks(12*i), s) for i, s in enumerate(services)]
        platoon = [(ticks(60*(i//5) + i%5), s) for i, s in enumerate(services)]
        for name, cars in (("regular", uniform), ("platoon", platoon)):
            yield name, 300, 1, seed, cars, cfg["booth_grid"], (None,)

    for seed in range(1200, 1240):
        cars = demand(cfg, 2620, 8, seed)
        short = [item for item in cars if item[0] < WARM + 3600 * SECOND]
        for hours, traffic in ((1, short), (8, cars)):
            yield "sustained", 2620, hours, seed, traffic, (8, 9), BUFFERS


def trials(cfg):
    for profile, rate, hours, seed, cars, booths, buffers in scenarios(cfg):
        for b in booths:
            h = headway(cfg, b)
            for k in buffers:
                m = measure(flow(cars, b, h, k), hours)
                yield dict(profile=profile, rate_vph=rate, hours=hours, booths=b,
                           spaces="inf" if k is None else str(k), seed=seed, **m)


def capacity(cfg):
    """Saturated departures per hour over 20,000 gaps after 2,000 departures."""
    for seed in range(1300, 1340):
        # Up to nine in-service jobs can be overtaken. Keep charging supplied
        # through the 22000th payment; later payments cannot pass it at exit.
        cars = [(0, s) for s in service_stream(seed, 22000 + 9, cfg["service_time_s"])]
        for b in (8, 9):
            for k in BUFFERS:
                for i, event in enumerate(flow(cars, b, headway(cfg, b), k), 1):
                    if i == 2000:
                        start = event[-1]
                    if i == 22000:
                        break
                yield dict(booths=b, spaces="inf" if k is None else str(k), seed=seed,
                           saturated_vph=20000 * 3600 * SECOND / (event[-1] - start))


def summarize(rows):
    def key(r):
        return tuple(r[k] for k in KEY)

    for values, group in groupby(sorted(rows, key=key), key=key):
        batch = list(group)
        row = dict(zip(KEY, values))
        row["repeats"] = len(batch)
        for field in batch[0]:
            if field not in KEY and field != "seed":
                row[field] = fmean(r[field] for r in batch)
        row["se_mean_s"] = stdev(r["mean_s"] for r in batch) / math.sqrt(len(batch))
        yield row
