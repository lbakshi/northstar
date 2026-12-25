"""Embed the V3 kit in the two-file live release. Run after rebuilding B0033."""

import base64
import math
from pathlib import Path
import re
import struct

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "sim/Canopy/Data"


def pack():
    # Same neutral Canopy cm -> MJCF gripper frame as arducam/check_v3.py.
    c, s = math.cos(-0.04868), math.sin(-0.04868)
    out = bytearray()
    for part in ("Mount", "Hardware", "Camera"):
        data = (DATA / f"B0033{part}.geo").read_bytes()
        count, faces = struct.unpack_from("<II", data)
        out.extend(struct.pack("<HH", count, faces))
        for x, y, z, *_ in struct.iter_unpack("<8f", data[8 : 8 + 32 * count]):
            x, y, z = x * 10 - 224, y * 10 + 0.1778, z * 10 + 210.37
            # Signed hundredths of a millimetre. The reflection undoes the Canopy winding reversal.
            xyz = (y * s - z * c, y * c + z * s, -x)
            out.extend(struct.pack("<hhh", *(round(v * 100) for v in xyz)))
        for a, b, d in struct.iter_unpack("<III", data[8 + 32 * count :]):
            out.extend(struct.pack("<HHH", a, b, d))
    return base64.b64encode(out).decode()


if __name__ == "__main__":
    page = HERE / "index.html"
    html, n = re.subn(
        r'(<template id="b0033-v3">).*?(</template>)',
        lambda m: m[1] + pack() + m[2],
        page.read_text(),
        flags=re.S,
    )
    if n != 1:
        raise ValueError("Expected one V3 mesh template")
    page.write_text(html)
