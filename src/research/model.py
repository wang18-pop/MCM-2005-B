"""Blocking after service. Integer nanoseconds throughout the event calendar."""
from collections import deque
from heapq import heappop, heappush
from math import isfinite

SECOND = 1_000_000_000


def ticks(seconds):
    if isinstance(seconds, bool) or not isfinite(seconds) or seconds < 0:
        raise ValueError("time must be finite and nonnegative")
    return round(seconds * SECOND)


def flow(cars, booths, headway, spaces):
    """Yield (id, booth, arrival, start, paid, release, merge, exit) in payment order.

    cars contains ordered integer (arrival, service) pairs. K waiting places
    exclude the exit server. None disables blocking. All times are in ns.
    """
    if type(booths) is not int or booths < 1 or type(headway) is not int or headway < 1:
        raise ValueError("booths and headway must be positive integers")
    if spaces is not None and (type(spaces) is not int or spaces < 0):
        raise ValueError("spaces must be None or a nonnegative integer")
    free = [(0, j + 1) for j in range(booths)]
    pending = []
    starts = deque(maxlen=spaces) if spaces else None
    previous = last_exit = i = 0
    while i < len(cars) or pending:
        # No pending booth can be released before it finishes charging.
        # Resolve ties before assignment, even if the newly released ID is smaller.
        if i < len(cars) and free and (not pending or free[0][0] < pending[0][0]):
            a, service = cars[i]
            if type(a) is not int or type(service) is not int or a < previous or service <= 0:
                raise ValueError("expected ordered arrivals and positive services in integer ns")
            previous = a
            ready, booth = heappop(free)
            start = max(a, ready)
            i += 1
            heappush(pending, (start + service, i, booth, a, start))
            continue

        paid, car, booth, a, start = heappop(pending)
        merge = max(paid, last_exit)
        last_exit = merge + headway
        release = paid
        if spaces == 0:
            release = merge
        elif spaces is not None:
            # The i-K th merge start makes room for the i th paid vehicle.
            if len(starts) == spaces:
                release = max(paid, starts[0])
            starts.append(merge)
        heappush(free, (release, booth))
        yield car, booth, a, start, paid, release, merge, last_exit
