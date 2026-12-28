"""Local-only cockpit state machine. No device access or motion retries."""

from exploration import Guard

import math
import time

NAMES = (
    "shoulder_pan",
    "shoulder_lift",
    "elbow_flex",
    "wrist_flex",
    "wrist_roll",
    "gripper",
)


def transform(config, pose):
    """Apply MJCF local-Z transforms from distal to base. Same offsets as app.js."""
    profile = config["profile"]
    model = profile["assumptions"]

    def project(point):
        a, b, c = point
        for i in range(5, -1, -1):
            link = config["links"][i]
            if i:
                d = pose[i - 1] - profile["center_count"]
                angle = math.radians(
                    model["model_deg_at_center"][i - 1]
                    + model["positive_count_direction"][i - 1]
                    * d
                    * 360
                    / profile["counts_per_turn"]
                )
                co, si = math.cos(angle), math.sin(angle)
                a, b = co * a - si * b, si * a + co * b
            q = list(map(float, link["quat"].split()))
            w, x, y, z = (t / math.hypot(*q) for t in q)
            u, v, r = 2 * (y * c - z * b), 2 * (z * a - x * c), 2 * (x * b - y * a)
            dx, dy, dz = map(float, link["pos"].split())
            a, b, c = (
                a + w * u + y * r - z * v + dx,
                b + w * v + z * u - x * r + dy,
                c + w * r + x * v - y * u + dz,
            )
        return tuple(1000 * t for t in (a, b, c))

    return project


EYE = (0.0025, 0.065745, -0.003732)


def xyz(config, pose):
    project = transform(config, pose)
    return tuple(
        tuple(round(n) for n in project(pt))
        for pt in (config["links"][5]["tool_m"], EYE)
    )


def ray(config, pose, x, y):
    """Provisional optics from the web viewer, in the preserved image rectangle."""
    project = transform(config, pose)
    origin = project(EYE)
    tilt = math.radians(25)
    u, v = (
        ((x - 216 + 0.5) / 518 - 0.5) * 2 * math.tan(math.radians(53.5 / 2)),
        ((y - 111 + 0.5) / 388 - 0.5) * 1.5 * math.tan(math.radians(53.5 / 2)),
    )
    direction = (
        u,
        -math.sin(tilt) - v * math.cos(tilt),
        -math.cos(tilt) + v * math.sin(tilt),
    )
    end = project([a + b for a, b in zip(EYE, direction)])
    return origin, tuple(
        (a - b) / (1000 * math.hypot(*direction)) for a, b in zip(end, origin)
    )


def triangulate(first, second):
    (a, u), (b, v) = first, second

    def dot(x, y):
        return sum(i * j for i, j in zip(x, y))

    baseline = [j - i for i, j in zip(a, b)]
    d = dot(u, v)
    den = 1 - d * d
    if den < 0.0007 or math.hypot(*baseline) < 12:
        raise ValueError("Insufficient parallax. First pin retained.")
    bu, bv = dot(baseline, u), dot(baseline, v)
    t, r = (bu - d * bv) / den, (d * bu - bv) / den
    p = [i + t * j for i, j in zip(a, u)]
    q = [i + r * j for i, j in zip(b, v)]
    gap = math.dist(p, q)
    if min(t, r) < 70 or max(t, r) > 2000 or gap > min(12, 0.035 * min(t, r)):
        raise ValueError("Rays disagree. First pin retained.")
    return tuple(round((i + j) / 2) for i, j in zip(p, q)), round(gap, 1)


def sweep(config, pose, goal, rows, points):
    # Sample the V3 mount envelope at <= 1.5 degrees of summed joint travel.
    # Bound all three local kit boxes conservatively with one enclosing box.
    floor = float("inf")
    gap = float("inf")
    for row in rows:
        goal = [a + b for a, b in zip(goal, row)]
        n = max(
            1,
            math.ceil(
                sum(abs(a - b) for a, b in zip(goal[:5], pose[:5]))
                * 360
                / config["profile"]["counts_per_turn"]
                / 1.5
            ),
        )
        for step in range(n + 1):
            project = transform(
                config, [a + (b - a) * step / n for a, b in zip(pose, goal)]
            )
            origin = project((0, 0, 0))
            axes = [
                [a - b for a, b in zip(project(pt), origin)]
                for pt in ((0.001, 0, 0), (0, 0.001, 0), (0, 0, 0.001))
            ]
            bounds = ((-15, 20), (18, 89.69), (-28.05, 15.31))
            floor = min(
                floor,
                origin[2]
                + sum(min(lo * v[2], hi * v[2]) for (lo, hi), v in zip(bounds, axes)),
            )
            for point in points:
                diff = [a - b for a, b in zip(point, origin)]
                local = [sum(a * b for a, b in zip(axis, diff)) for axis in axes]
                gap = min(
                    gap,
                    math.hypot(
                        *(max(lo - p, 0, p - hi) for p, (lo, hi) in zip(local, bounds))
                    ),
                )
        pose = goal
    near = str(round(gap)) + " mm" if points else "unknown"
    return f"V3 min Z ~{round(floor)} mm. Pin gap ~{near}."


def valid_draft(rows):
    return (
        type(rows) is list
        and 1 <= len(rows) <= 24
        and all(
            type(row) is list
            and len(row) == 6
            and all(type(x) is int for x in row)
            and any(row)
            for row in rows
        )
    )


def travel(rows, bounds):
    if not valid_draft(rows) or not bounds or len(bounds) != 6:
        raise ValueError("Need six signed offsets and travel per row")
    total = [0] * 6
    for k, row in enumerate(rows):
        for i, d in enumerate(row):
            total[i] += d
            if d and not bounds[i][0] <= total[i] <= bounds[i][1]:
                raise ValueError(f"Move {k + 1} exceeds {NAMES[i]} travel")


def fresh(s, profile, now):
    try:
        return (
            s["id"] == profile["arm_id"]
            and s["pilot"] is True
            and all(
                type(t) is int and 0 <= now - t < 700 for t in (s["ms"], s["capture"])
            )
            and abs(s["ms"] - s["capture"]) <= 25
            and s["image"].startswith("data:image/jpeg;base64,")
            and len(s["row"]) == 5
            and all(len(r) == 6 for r in s["row"])
            and all(
                type(n) is int
                and profile["saved"][name]["range_min"]
                <= n
                <= profile["saved"][name]["range_max"]
                for n, name in zip(s["row"][0], NAMES)
            )
        )
    except (KeyError, TypeError, AttributeError, IndexError):
        return False


class Pilot:
    def __init__(self, config, post):
        self.config = config
        self.post = post
        self.lease = None
        self.notice = "Use draft to enter six signed offsets per move."
        self.sent = None
        self.rows = []
        self.page = 0
        self.preview = None
        self.pending = None
        self.s = {}

    def reset(self, notice):
        self.rows = []
        self.page = 0
        self.pending = self.preview = None
        self.notice = notice

    def stop(self, reason):
        self.reset(reason)
        try:
            self.post(dict(action="stop"))
        except Exception:
            self.notice = "STOP UNCONFIRMED. Check controller. " + reason

    def paired(self):
        return fresh(self.s, self.config["profile"], time.time() * 1000)

    def clear(self):
        return self.s.get("faults") == [False] * 6 and self.s.get("torque") == [1] * 6

    def feed(self):
        return (
            self.lease
            and self.paired()
            and bool(self.s.get("generation"))
            and self.clear()
            and self.s.get("dragging") is None
            and not (self.s.get("slow_scan") or {}).get("active")
        )

    def key(self):
        s = self.s
        return (
            self.lease,
            s.get("generation"),
            s.get("state"),
            s.get("row", [[], []])[1],
            s.get("hold_ticket"),
        )

    def ready(self):
        s = self.s
        return bool(
            self.feed()
            and s["state"] == "Holding"
            and s.get("busy") == []
            and s["generation"] != self.sent
            and not self.pending
        )

    def draft(self, rows):
        if self.pending:
            return
        self.reset("Draft rejected. Check six offsets per row.")
        if not self.ready():
            self.notice = "Draft refused. Need fresh powered hold and ownership."
            return
        try:
            travel(rows, self.s.get("bounds"))
        except ValueError as e:
            self.notice = str(e)
            return
        self.rows = rows
        self.notice = "Guard active. Preview before Send."

    def click(self, action, shown):
        if action == "stop":
            return self.stop("Stop requested by pilot")
        if action in ("next", "prev"):
            self.page = max(
                0,
                min(
                    (len(self.rows) - 1) // 6,
                    self.page + (1 if action == "next" else -1),
                ),
            )
            return
        if self.pending:
            return
        if action == "clear":
            return self.reset("Draft cleared")
        if not action or self.key() != shown or not self.lease or not self.paired():
            self.notice = "Control unavailable or state changed. Observe again."
            return
        s = self.s
        if (
            action in ("resume", "match")
            and s["state"] == "Stopped"
            and s.get("faults") == [False] * 6
        ):
            msg = dict(action="resume")
            if action == "match":
                if not s.get("hold_ticket") or s.get("hold_joint") not in NAMES:
                    return
                msg = dict(
                    action="match_hold",
                    capture=s["capture"],
                    ticket=s["hold_ticket"],
                    joint=s["hold_joint"],
                )
            self.reset("Check controller before proceeding")
            self.notice = self.post(msg)
        elif self.ready() and self.rows:
            travel(self.rows, s["bounds"])
            if action == "preview":
                self.preview = self.key()
                self.notice = "Preview only. No collision certification."
            elif action == "send" and self.preview == self.key():
                self.preview = None
                self.issue(0)

    def issue(self, i):
        s = self.s
        d = self.rows[i]
        try:
            travel([d], s["bounds"])
        except ValueError:
            return self.stop("Travel bounds changed during sequence")
        pose, goals = s["row"][:2]
        guard = Guard(s, d)
        problem = guard.check(s, time.time() * 1000 - s["ms"])
        if problem:
            if self.pending:
                return self.stop("Guard: " + problem)
            return self.reset("Guard refused: " + problem)
        self.sent = s["generation"]
        self.pending = dict(
            guard=guard,
            i=i,
            pose=pose,
            goal=[a + b for a, b in zip(goals, d)],
            start=time.monotonic(),
            lease=self.lease,
        )
        self.notice = f"Moving {i + 1} / {len(self.rows)}"
        try:
            self.post(
                dict(
                    action="move",
                    generation=self.sent,
                    capture=s["capture"],
                    pose=pose,
                    goals=goals,
                    delta=d,
                )
            )
        except Exception:
            self.stop("Move rejected or unconfirmed. No retry.")

    def update(self, s, lease):
        self.s = s or {}
        if self.lease != lease or (self.preview and self.preview != self.key()):
            if not self.pending:
                self.reset("Pilot or state changed. Reobserve before drafting.")
        self.lease = lease
        q = self.pending
        if not q:
            return
        if lease != q["lease"]:
            # The gateway owns stop-on-transfer. Do not stop a new owner.
            return self.reset("Pilot changed. Sequence cleared.")
        if self.s.get("state") == "Stopped":
            return self.reset("Controller stopped. Sequence cleared.")
        if not self.feed():
            return self.stop("Sequence stopped. Lost ownership or paired feedback.")
        now = time.monotonic()
        problem = q["guard"].check(s, time.time() * 1000 - s["ms"])
        if problem:
            return self.stop("Guard: " + problem)
        changed = s["generation"] != self.sent
        settled = (
            changed
            and s["result"].startswith("Settled · measured Δ")
            and "No measured change" not in s["result"]
            and s.get("busy") == []
            and s["row"][1] == q["goal"]
        )
        if now - q.get("checking", now) >= 1:
            return self.stop("Hold recheck timed out")
        if s["state"] == "Checking" and settled:
            q.setdefault("checking", now)
            return
        if s["state"] not in ("Holding", "Moving", "Settling"):
            return self.stop("Sequence interrupted by controller")
        if not changed and now - q["start"] > 2:
            return self.stop("Controller did not acknowledge new generation")
        if s["state"] == "Moving":
            self.post(
                dict(action="watch", capture=s["capture"], generation=s["generation"])
            )
        if not changed or s["state"] != "Holding":
            return
        i = q["i"]
        if not settled or any(
            d and (a - b) * d <= 0
            for d, a, b in zip(self.rows[i], s["row"][0], q["pose"])
        ):
            return self.stop("Unexpected goal or measured progress")
        if i + 1 == len(self.rows):
            return self.reset(f"Sequence settled. Last peak load change {q['guard'].peak}. Inspect wrist view.")
        self.issue(i + 1)
