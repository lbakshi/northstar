"""Read-only validation of a stationary powered bench handoff."""


def snapshot(events, now):
    """Require consecutive fresh idle evidence from the outgoing bench."""
    if len(events) != 4:
        raise ValueError("need four holds")
    last = None
    for stamp, kind, data in events:
        if kind not in ("hold", "monitor") or not 0 <= now - stamp <= 3_000_000_000:
            raise ValueError("stale or busy")
        if last is not None and not 0 < stamp - last <= 800_000_000:
            raise ValueError("coverage")
        positions, goals, _, temperatures, currents = data
        if (any(len(field) != 6 for field in data)
                or any(not 5 <= value < 60 for value in temperatures)
                or any(not 0 <= value < 100 for value in currents)
                or last is not None and data[:2] != expected):
            raise ValueError("unstable or out of bounds")
        last, expected = stamp, data[:2]
    return expected


def validate(read, check, names, expected):
    """Use the controller's complete powered checks, including its drive limits."""
    previous = None
    count = 0
    for _ in range(5000):
        row = read()
        if list(row) != list(names) or len(row) != 6:
            raise ValueError("incomplete sweep")
        steady = check(row, previous)
        actual = [[v[key] for v in row.values()] for key in ("position_counts", "goal_counts")]
        if (actual != expected
                or any(v["moving"] or v["speed_raw"] or v["torque"] != 1
                       or v["temperature_c"] < 5 for v in row.values())):
            raise ValueError("powered hold changed")
        # The live check owns the sustained alarm and coverage watchdog.
        if any(v["temperature_c"] >= 60 for v in row.values()):
            count = 0
        elif previous is not None and not steady:
            raise ValueError("unstable hold")
        else:
            count += 1
        previous = row
        if count == 40:
            return previous
    raise RuntimeError("no stable window")
