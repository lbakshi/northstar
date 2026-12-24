"""One private, read-only SO-101 bus diagnostic. Never produces a pose or a motion permit."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import time

from . import so101, so101_read


DIAGNOSTICS = so101.HERE / "Saved/diagnostics"


def _inspect(arm, row, data):
    try:
        reading = so101.decode(data)
    except ValueError:
        row.update(status="invalid_data", issues=["Invalid STS register encoding"])
        return
    if reading["id"] != row["id"] or reading["model_number"] != arm["model_number"]:
        row.update(status="invalid_data", issues=["Register ID or model differs from reference"])
        return

    issues = so101.inspect_joint(arm, row["joint"], reading, allow_unset=True)
    # Same single-sample screening bands as so101_control. Never qualify a stop or a pose.
    if not 105 <= reading["voltage_decivolts"] <= 130:
        issues.append("Voltage outside controller range (10.5–13.0 V)")
    if not so101.temperature_ok(reading["temperature_c"]):
        issues.append("Temperature below 5 C or at least 60 C")
    if reading["current_raw"] >= 100:
        issues.append("Current at or above controller limit (100 raw)")
    goal = reading["goal_counts"]
    gap = goal - reading["position_counts"] if goal else None
    if not goal:
        issues.append("Zero goal. Check startup state separately")
    elif gap:
        issues.append(f"Stored goal minus position {gap:+d} counts")
    row.update(status="review" if issues else "read", issues=issues,
               reading=reading, goal_gap_counts=gap)


def _query(stream, arm, row):
    try:
        data = so101_read.read_servo(stream, row["id"])
    except so101_read.ReplyTimeout as exc:
        row.update(status="partial" if exc.received else "silent",
                   issues=[f"{exc.received} of {so101_read.REPLY_LENGTH} bytes before timeout"])
    except so101_read.InvalidReply as exc:
        status = "status_error" if isinstance(exc, so101_read.StatusError) else "invalid_reply"
        row.update(status=status, issues=[str(exc)])
    else:
        _inspect(arm, row, data)


def scan(stream, arm):
    """One attempt per known ID. A lost port or operator interrupt ends the pass."""
    rows = [dict(id=arm["joints"][name]["id"], joint=name, status="not_attempted",
                 reading=None, issues=[]) for name in so101.JOINTS]
    report = dict(so101.identity(arm), kind="bus-diagnostic", motion_permitted=False,
                  captured_utc=datetime.now(timezone.utc).isoformat(), baud=arm["baud"], rows=rows)
    start = time.monotonic_ns()
    for index, row in enumerate(rows):
        try:
            # A rejected frame can leave a tail. Never search that tail for a new reply.
            # Unsolicited bytes on an otherwise clean stream still stop the pass.
            if index and rows[index - 1]["status"] in ("silent", "partial", "invalid_reply", "status_error"):
                if stream.in_waiting:
                    stream.reset_input_buffer()
                    rows[index - 1]["issues"].append("Discarded buffered input after failed reply")
            _query(stream, arm, row)
        except KeyboardInterrupt:
            row.update(status="interrupted", issues=["Operator stopped the diagnostic"])
            break
        except (OSError, RuntimeError):
            row.update(status="io_error", issues=["Port error or unsolicited input. Check exclusive access"])
            break
        finally:
            row["elapsed_ns"] = time.monotonic_ns() - start
    report["read_count"] = sum(row["reading"] is not None for row in rows)
    return report


def display(report):
    print(f'SO-101  |  {report["read_count"]}/6 decoded  |  read only, no motion authorized')
    print("ID  Joint          Result           V   °C   Iraw  Pos  Goal  Torque  Fault")
    for row in report["rows"]:
        label = f'{row["id"]:2}  {row["joint"]:<13}  {row["status"]:<13}'
        r = row["reading"]
        if r is None:
            print(label)
        else:
            print(f'{label} {r["voltage_decivolts"] / 10:5.1f} {r["temperature_c"]:4}'
                  f' {r["current_raw"]:6} {r["position_counts"]:4} {r["goal_counts"]:5}'
                  f' {r["torque"]:7} {r["fault"]:6}')
    for row in report["rows"]:
        for issue in row["issues"]:
            print(f'  ID {row["id"]}  {issue}')
    if all(row["status"] == "silent" for row in report["rows"]):
        print("No reply bytes. Check shared power, USB mode, port and cabling. Voltage unknown.")
    elif report["read_count"] < len(report["rows"]):
        print("Blank readings are unknown. Check each result before drawing conclusions.")


def run(port, arm, *, as_json=False):
    DIAGNOSTICS.mkdir(parents=True, exist_ok=True)
    with so101_read.open_port(port, arm["baud"]) as stream:
        report = scan(stream, arm)
    text = json.dumps(report, indent=2, allow_nan=False)
    if as_json:
        print(text)
    else:
        display(report)
    stamp = datetime.fromisoformat(report["captured_utc"]).strftime("%Y%m%dT%H%M%SZ")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=DIAGNOSTICS,
                                     prefix=stamp + "-", suffix=".json", delete=False) as saved:
        saved.write(text + "\n")
    print(f"Private report at adapters/hardware/Saved/diagnostics/{Path(saved.name).name}", file=sys.stderr)
    if any(row["status"] == "interrupted" for row in report["rows"]):
        return 130
    return 0 if all(row["status"] == "read" for row in report["rows"]) else 1
