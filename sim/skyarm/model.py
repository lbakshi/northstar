import xml.etree.ElementTree as ET
import numpy as np
import mujoco as mj
from mount import ROOT, ASSETS, plate, CUT, PIVOT


def vec(a):
    return " ".join(map(str, a))


def build(c):
    node = ET.SubElement
    xml = ET.parse(ROOT / "upstream/arm.xml").getroot()
    xml.find("compiler").set("meshdir", str(ASSETS))
    node(
        xml,
        "option",
        timestep="0.002",
        integrator="implicitfast",
        cone="elliptic",
        impratio="20",
    )
    world = xml.find("worldbody")
    base = world.find("body")
    world.remove(base)
    craft = node(world, "body", name="hex", pos="0 0 0.85")
    node(craft, "freejoint")
    node(
        craft,
        "inertial",
        mass=str(c["airframe_kg"]),
        pos=vec(np.array(c["airframe_com_mm"]) / 1000),
        diaginertia=vec(c["inertia_kg_m2"]),
    )
    radius = c["span_mm"] / 2000
    deck = c["deck_radius_mm"] / 1000
    half = c["deck_thickness_mm"] / 2000
    if radius <= c["prop_mm"] / 1000 or radius - deck <= c["prop_mm"] / 2000:
        raise ValueError("Propeller discs overlap each other or the central deck")
    if c["bolt_square_mm"] / np.sqrt(2) > deck * 1000 - 5:
        raise ValueError("Bolt circle outside deck")
    node(craft, "geom", type="cylinder", size=vec([deck, half]), rgba=".14 .21 .27 1")
    rotors = []
    for i in range(6):
        a = i * np.pi / 3
        p = np.array([radius * np.cos(a), radius * np.sin(a), half + 0.035])
        rotors.append(p)
        node(
            craft,
            "geom",
            type="capsule",
            fromto=vec([0, 0, 0, *p[:2], 0]),
            size=".012",
            rgba=".24 .31 .37 1",
        )
        node(
            craft,
            "geom",
            type="cylinder",
            pos=vec([*p[:2], half]),
            size=".027 .023",
            rgba=".13 .18 .2 1",
        )
        node(
            craft,
            "geom",
            type="cylinder",
            pos=vec(p),
            size=vec([c["prop_mm"] / 2000, 0.002]),
            rgba=".25 .75 .85 .18",
            name=f"disc{i}",
        )
        node(craft, "site", name=f"m{i}", pos=vec(p), size=".001")
        node(
            xml.find("actuator"),
            "motor",
            site=f"m{i}",
            gear=vec([0, 0, 1, 0, 0, (-1) ** i * c["reaction_m"]]),
            ctrlrange=vec([0, c["motor_limit_N"]]),
        )
    # Keep the lift servo and its cap. Discard the entire stationary pan
    # assembly and integrate the remaining lift cradle into the printed mount.
    shoulder = base.find("body")
    shoulder.remove(shoulder.find("joint"))
    actuators = xml.find("actuator")
    actuators.remove(actuators.find("position[@joint='shoulder_pan']"))
    base.clear()
    base.attrib.update(
        name="mount",
        pos=vec([0, 0, -half]),
        quat="0 1 0 0",
        childclass="so101_new_calib",
    )
    craft.append(base)
    base.append(shoulder)
    shoulder.set(
        "pos", vec([-0.0303992, 0, (PIVOT - CUT + c["plate_mm"] - 54.2) / 1000])
    )
    # Explicit mass and approximate inertia for the retained servo and cap.
    shoulder.remove(shoulder.find("inertial"))
    node(
        shoulder,
        "inertial",
        mass=str(c["lift_servo_cap_kg"]),
        pos="-.0303992 0 -.0417",
        diaginertia="0.000021 0.000016 0.000013",
    )
    for g in shoulder.findall("geom"):
        if g.get("mesh").startswith("rotation_pitch"):
            shoulder.remove(g)
    asset = xml.find("asset")
    for mesh in asset.findall("mesh"):
        if mesh.get("file").startswith(
            ("base_so", "waveshare", "base_motor_holder", "rotation_pitch")
        ):
            asset.remove(mesh)
    part = plate(c)
    inertia = part.moment_inertia / part.mass * c["mount_kg"] * 1e-6
    node(
        base,
        "inertial",
        mass=str(c["mount_kg"]),
        pos=vec(part.center_mass / 1000),
        fullinertia=vec(inertia[[0, 1, 2, 0, 0, 1], [0, 1, 2, 1, 2, 2]]),
    )
    node(asset, "mesh", name="flange", file="flange.stl", scale=".001 .001 .001")
    node(
        base,
        "geom",
        type="mesh",
        mesh="flange",
        rgba=".18 .8 .67 1",
        **{"class": "visual"},
    )
    # Disable internal mesh contacts (convex hulls bridge the open jaws).
    for body in base.iter("body"):
        for g in body.findall("geom"):
            if g.get("class") == "collision":
                body.remove(g)
    # Contact pads aligned with the tips at 0.4 rad opening in REACH.
    for link, pos, quat in [
        ("gripper", "-.011895 -.000413 -.084127", "-.024337 0 0 .999704"),
        (
            "moving_jaw_so101_v1",
            "-.008131 -.062494 .016828",
            ".123573 .157305 .689388 .696225",
        ),
    ]:
        node(
            base.find(f".//body[@name='{link}']"),
            "geom",
            type="box",
            name="pad_" + link,
            size=".004 .008 .016",
            pos=pos,
            quat=quat,
            friction="1.2 .005 .0001",
            condim="4",
            solref=".005 1",
            priority="1",
            rgba=".05 .07 .08 1",
        )
    # Mesh-ground contact uses the link hulls. Keep the small pads for grasping.
    for geom in shoulder.iter("geom"):
        if geom.get("mesh"):
            geom.set("contype", "2")
            geom.set("conaffinity", "0")
    node(world, "geom", type="plane", size="0 0 .01", conaffinity="3")
    for i, (x, y) in enumerate(
        ((0.86, 0.56), (0.76, -0.52), (-0.66, 0.55), (-0.72, -0.52))
    ):
        name = f"cube{i}"
        cube = node(world, "body", name=name, pos=vec([x, y, 0.021]))
        node(cube, "freejoint")
        node(
            cube,
            "geom",
            type="box",
            size=".02 .02 .02",
            mass=str(c["cube_kg"]),
            rgba=["1 .36 .16 1", ".22 .55 1 1", ".63 .36 1 1", ".95 .72 .15 1"][i],
        )

    m = mj.MjModel.from_xml_string(
        ET.tostring(xml, encoding="unicode"),
        assets={"flange.stl": part.export(file_type="stl")},
    )
    return m, np.array(rotors), part
