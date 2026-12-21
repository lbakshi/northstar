"""Integrate the SO-101 lift cradle into a direct, pan-free deck mount."""

from pathlib import Path
import json
import trimesh as tm

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "upstream/assets"
CUT = 39.0  # stock Rotation_Pitch Y, above the pan drive
PIVOT = 100.6  # lift axis in the same coordinates


def plate(c):
    stock = tm.load(ASSETS / "rotation_pitch_so101_v1.stl")
    stock.apply_scale(1000)
    stock.process(validate=True)
    stock.fix_normals()
    t = c["plate_mm"]
    r = c["hole_mm"] / 2
    h = c["bolt_square_mm"] / 2
    if not (30 <= h <= 55 and 1 <= r <= 3 and 3 <= t <= 10):
        raise ValueError("Unsupported flange dimensions")

    def box(ext, center):
        return tm.creation.box(ext).apply_translation(center)

    # Map the upstream cradle to the print bed. Center the lift axis
    # between the horns, with the flange at Z=0 and forward along X.
    stock.vertices = stock.vertices[:, [0, 2, 1]] * [-1, 1, 1] + [-42.6, 0, t - CUT]
    # Crop the redundant rear pan-horn ear along with the old drive end.
    cradle = stock.intersection(box([40, 120, 100], [0, 0, t + 50]))
    part = cradle.union(box([2 * h + 16, 2 * h + 16, t + 0.05], [0, 0, (t + 0.05) / 2]))
    for x in (-h, h):
        for y in (-h, h):
            hole = tm.creation.cylinder(r, t + 2, sections=64)
            part = part.difference(hole.apply_translation([x, y, t / 2]))
    part.process(validate=True)
    if not part.is_volume or part.body_count != 1:
        raise ValueError("Invalid print mesh")
    return part


if __name__ == "__main__":
    import sys

    p = plate(json.loads(Path(sys.argv[1]).read_text()))
    p.export(sys.argv[2])
    print(p.bounds, p.volume, p.is_volume, p.body_count)
