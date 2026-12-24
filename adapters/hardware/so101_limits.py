"""12 V ST-3215-C018 hardware bounds, separate from bench motion settings.

Feetech product specification 2023-07-20 sections 5 and 7-11.
The raw drive setting is not a measurement of shaft torque.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Limits:
    minimum_dv: int
    maximum_dv: int
    shutdown_c: int
    maximum_drive: int

    def check_drive(self, value):
        if type(value) is not int or not 0 <= value <= self.maximum_drive:
            raise ValueError("drive exceeds servo configuration")

    def check_electrical(self, row):
        self.check_drive(row["torque_limit_raw"])
        if not self.minimum_dv <= row["voltage_decivolts"] <= self.maximum_dv:
            raise ValueError("C018 supply outside configured limits")
        if row["fault"]:
            raise ValueError("servo fault")


def configured(raw):
    """Intersect EEPROM limits with the C018 envelope, never expand a lower setting."""
    if len(raw) != 71 or int.from_bytes(raw[3:5], "little") != 777:
        raise ValueError("expected full STS3215 register image")
    low, high = max(40, raw[15]), min(140, raw[14])
    temperature = min(70, raw[13])
    drive = min(1000, int.from_bytes(raw[16:18], "little"))
    if low >= high or not temperature or not drive:
        raise ValueError("invalid C018 configuration")
    return Limits(low, high, temperature, drive)


def pending(limits, rows, gate, record):
    """Check electrical faults immediately. Only the shared gate times heat."""
    for name, row in rows.items():
        limits[name].check_electrical(row)
        if limits[name].shutdown_c < 60 and row["temperature_c"] >= limits[name].shutdown_c:
            raise ValueError("unexpected lower servo thermal limit")
    return gate.pending(rows, record)
