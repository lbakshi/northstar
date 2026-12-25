"""Deterministic STS3215 register bus for offline controller checks only."""

from adapters.hardware import so101


def _checksum(fields):
    return (~sum(fields)) & 0xff


def _word(image, address):
    return int.from_bytes(image[address:address + 2], "little")


def _set_word(image, address, value):
    image[address:address + 2] = value.to_bytes(2, "little")


def _image(arm, servo_id):
    joint = arm["joints"][so101.JOINTS[servo_id - 1]]
    image = bytearray(71)
    image[:9] = bytes((3, 10, 0, 9, 3, servo_id, 0, 0, 1))
    _set_word(image, 9, joint["range_min"])
    _set_word(image, 11, joint["range_max"])
    image[13:31] = bytes((70, 140, 40, 232, 3, 12, 44, 47, 32, 32, 0, 16, 0, 1, 1, 54, 1, 1))
    offset = joint["homing_offset"]
    _set_word(image, 31, abs(offset) | (0x800 if offset < 0 else 0))
    image[34:40] = bytes((20, 200, 80, 10, 200, 200))
    _set_word(image, 42, 2047)
    _set_word(image, 46, 42)
    _set_word(image, 48, 120)
    image[55] = 1
    _set_word(image, 56, 2047)
    image[62:64] = bytes((127, 33))
    return image


class Bus:
    """Minimal serial stream with an explicit virtual clock and six addressable IDs."""

    def __init__(self, arm, *, latency_s=0.002, deadband_counts=1):
        if latency_s < 0 or deadband_counts < 0:
            raise ValueError("Invalid synthetic bus timing")
        self.arm = arm
        self.latency_s = latency_s
        self.deadband_counts = deadband_counts
        self.images = {i: _image(arm, i) for i in range(1, 7)}
        self.packets = []
        self._time = 0.0
        self._reply = bytearray()
        self._fraction = {i: 0.0 for i in self.images}

    def now(self):
        return self._time

    def sleep(self, seconds):
        if seconds < 0:
            raise ValueError("Virtual time cannot go backwards")
        self._advance(seconds)

    def _advance(self, seconds):
        self._time += seconds
        for servo_id, image in self.images.items():
            current = _word(image, 56)
            goal = _word(image, 42)
            gap = goal - current
            if image[40] != 1 or abs(gap) <= self.deadband_counts:
                image[66] = 0
                _set_word(image, 58, 0)
                self._fraction[servo_id] = 0.0
                continue
            # The synthetic motor deliberately lags a bounded goal stream.
            rate = min(_word(image, 46) or 35, 35)
            available = self._fraction[servo_id] + seconds * rate
            travel = min(abs(gap), int(available))
            self._fraction[servo_id] = available - int(available)
            signed = travel if gap > 0 else -travel
            _set_word(image, 56, current + signed)
            remaining = goal - _word(image, 56)
            image[66] = int(abs(remaining) > self.deadband_counts)
            speed = rate if image[66] else 0
            _set_word(image, 58, speed if gap > 0 else speed | 0x8000)

    @property
    def in_waiting(self):
        return len(self._reply)

    def write(self, packet):
        packet = bytes(packet)
        # A controller can still transmit an emergency disable with unread
        # input. Preserve that input so the ACK cannot imply a clean release.
        if self._reply and packet[4:-1] != bytes((3, 40, 0)):
            raise RuntimeError("Previous response was not consumed")
        if (len(packet) < 6 or packet[:2] != b"\xff\xff" or packet[2] not in self.images
                or packet[3] != len(packet) - 4 or packet[-1] != _checksum(packet[2:-1])):
            raise ValueError("Invalid addressed packet")
        servo_id = packet[2]
        instruction = packet[4]
        parameters = packet[5:-1]
        image = self.images[servo_id]
        if instruction == 2:
            if parameters != b"\x00\x47":
                raise ValueError("Only the 71-byte register image can be read")
            data = bytes(image)
        elif instruction == 3:
            if servo_id not in (5, 6) or not parameters:
                raise ValueError("Only end-joint volatile writes are supported")
            address, values = parameters[0], parameters[1:]
            if address == 41 and len(values)==7 and values[3:]==bytes(4):
                if servo_id!=5 or image[40]!=1:
                    raise ValueError("Expected powered roll")
                joint=self.arm["joints"]["wrist_roll"]
                if not joint["range_min"]<=int.from_bytes(values[1:3],"little")<=joint["range_max"]:
                    raise ValueError("Goal outside saved range")
            elif address == 42 and len(values) == 6 and values[2:] == bytes(4):
                pass
            elif (address, len(values)) not in {(40, 1), (41, 1), (42, 2), (46, 2), (48, 2)}:
                raise ValueError("Unsupported register write")
            if address == 40 and values not in (b"\x00", b"\x01"):
                raise ValueError("Torque write must be zero or one")
            if address == 42 and image[40] != 1:
                raise ValueError("Goal write requires enabled torque")
            if address == 42:
                joint = self.arm["joints"][so101.JOINTS[servo_id - 1]]
                goal = int.from_bytes(values[:2], "little")
                if not joint["range_min"] <= goal <= joint["range_max"]:
                    raise ValueError("Goal outside saved range")
            image[address:address + len(values)] = values
            data = b""
        else:
            raise ValueError("Unsupported instruction")
        self.packets.append(packet)
        self._advance(self.latency_s)
        fields = bytes((servo_id, 2 + len(data), 0)) + data
        self._reply.extend(b"\xff\xff" + fields + bytes((_checksum(fields),)))
        return len(packet)

    def read(self, count):
        if count < 0:
            raise ValueError("Invalid read length")
        result = bytes(self._reply[:count])
        del self._reply[:count]
        return result


class ColdGripperBus(Bus):
    """Synthetic cold boot where a measured ID 6 goal can energize the jaw."""

    energizes = True

    def __init__(self, arm, **kwargs):
        super().__init__(arm, **kwargs)
        for image in self.images.values():
            _set_word(image, 42, 0)

    def write(self, packet):
        if packet[2] == 6 and packet[4:6] == bytes((3, 42)) and not self.images[6][40]:
            if _word(packet, 6) != _word(self.images[6], 56):
                raise ValueError("First goal must match the measured gripper")
            self.images[6][40] = 1
            try:
                count = super().write(packet)
            except Exception:
                self.images[6][40] = 0
                raise
            if not self.energizes:
                self.images[6][40] = 0
            return count
        return super().write(packet)
