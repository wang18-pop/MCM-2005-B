"""Two-stage FCFS simulation. All timestamps are seconds from an empty start."""
import heapq
import math
import random
import sys

SIGMA = math.sqrt(math.log1p(0.3 ** 2))


def validate(config):
    if not isinstance(config, dict):
        raise ValueError("expected a configuration object")
    for key in ("lanes", "booths", "random_seed"):
        if type(config.get(key)) is not int:
            raise ValueError(f"{key} must be an integer")
    if not 1 <= config["lanes"] <= config["booths"]:
        raise ValueError("require booths >= lanes >= 1")
    for key in ("arrival_rate_vph", "service_time_s", "merge_capacity_vph",
                "duration_s", "warmup_s", "alpha"):
        x = config.get(key)
        zero_ok = key in ("warmup_s", "alpha")
        if type(x) not in (int, float) or not 0 <= x <= sys.float_info.max or (not zero_ok and x == 0):
            raise ValueError(f"{key} must be finite and {'nonnegative' if zero_ok else 'positive'}")
    end = config["warmup_s"] + config["duration_s"]
    if not config["warmup_s"] < end <= sys.float_info.max:
        raise ValueError("invalid observation window")
    if config["booths"] > sys.maxsize:
        raise ValueError("too many booths")
    rate = config["arrival_rate_vph"] / 3600
    if rate == 0 or exit_capacity(config) == 0:
        raise ValueError("rate or capacity too small")
    if rate * end > sys.maxsize:
        raise ValueError("scenario exceeds addressable list size")


def exit_capacity(config):
    return config["merge_capacity_vph"] / (
        1 + config["alpha"] * (config["booths"] / config["lanes"] - 1)
    )


def samples(config):
    """Draw once per (rate, seed), independent of booths and friction."""
    seed = config["random_seed"]
    arrivals = random.Random(f"arrival:{seed}")
    services = random.Random(f"service:{seed}")
    mu = math.log(config["service_time_s"]) - SIGMA ** 2 / 2
    rate = config["arrival_rate_vph"] / 3600
    end = config["warmup_s"] + config["duration_s"]
    cars = []
    t = 0.0
    while True:
        t += arrivals.expovariate(rate)
        if t >= end:
            return cars
        cars.append((t, services.lognormvariate(mu, SIGMA)))


def toll_completions(config, cars):
    """Without spillback, neither the entry queue nor payment order depends on alpha."""
    hi = config["warmup_s"] + config["duration_s"]
    free = [(0.0, i + 1) for i in range(config["booths"])]
    paid = []
    previous = 0.0
    for i, (arrival, service) in enumerate(cars, 1):
        if not previous <= arrival < hi or not 0 < service < math.inf:
            raise ValueError("expected ordered arrivals in [0, end) and positive finite services")
        previous = arrival
        available, booth = free[0]
        start = max(arrival, available)
        finish = start + service
        heapq.heapreplace(free, (finish, booth))
        paid.append((finish, i, booth, arrival, start))

    paid.sort()  # (finish, id) uniquely determines exit order
    return paid


def discharge(config, paid, trace=False):
    """Apply one exit headway to a payment stream without mutating it."""
    lo = config["warmup_s"]
    hi = lo + config["duration_s"]
    headway = 3600 / exit_capacity(config)
    events = [None] * len(paid) if trace else []
    count = departures = backlog = 0
    wait = delay = total = last_exit = 0.0
    for finish, i, booth, arrival, start in paid:
        merge = max(finish, last_exit)
        last_exit = merge + headway
        if not start < finish or not merge < last_exit < math.inf:
            raise ValueError("unrepresentable service or exit time")
        departures += lo <= last_exit < hi
        backlog += last_exit >= hi
        if arrival >= lo:
            count += 1
            wait += start - arrival
            delay += merge - finish
            total += last_exit - arrival
        if trace:
            events[i - 1] = dict(id=i, booth=booth, arrival_s=arrival, start_s=start,
                                 paid_s=finish, merge_s=merge, exit_s=last_exit)
    if not count:
        raise ValueError("no arrivals in the observation window")
    if not all(map(math.isfinite, (wait, delay, total))):
        raise ValueError("time accumulation overflow")
    metrics = dict(alpha=config["alpha"], arrival_rate_vph=config["arrival_rate_vph"],
                   booths=config["booths"], seed=config["random_seed"],
                   avg_wait_s=wait / count, avg_merge_delay_s=delay / count,
                   avg_total_time_s=total / count,
                   throughput_vph=departures * 3600 / config["duration_s"], backlog=backlog)
    return {"metrics": metrics, "events": events}


def schedule(config, cars, trace=False):
    """Schedule ordered (arrival, service duration) pairs from a validated scenario."""
    return discharge(config, toll_completions(config, cars), trace)


def simulate(config, trace=False):
    validate(config)
    return schedule(config, samples(config), trace)
