# SO-101 follower · Arducam B0033 · v3

[Print the single bracket](SO101-B0033-v3-mm.stl) at 100% in mm, as exported on its flat side. Approximate bounding box 67.69 × 42.59 × 35 mm. Suggested first print with 0.2 mm layers, four walls and 30% infill. Start without supports and inspect the horizontal holes for sag. No replacement wrist or jaw required. Prototype only, physical fit and cable routing unverified.

V3 adapts the [original SO-101 hex-nut mount](upstream/README.md) directly. Two rails bridge its window for the B0033. The four original UVC holes, 25° angle, locating boss and M3 pattern remain. A 1.6 mm extension of the straight web and small wrist and jaw edge cuts provide clearance. Do not print V1. V2 is a different design with different wrist screws.

## Check before printing

- Compare the wrist to [the stock follower part](https://github.com/TheRobotStudio/SO-ARM100/blob/main/STL/SO101/Individual/Wrist_Roll_Follower_SO101.stl). Check for two recessed M3 nuts on 8.1 mm centers.
- Check the [B0033](https://www.arducam.com/arducam-ov5647-standard-raspberry-pi-camera-b0033.html) against the nominal 25 × 24 mm Pi V1 layout. Four M2 holes should span 21 × 12.5 mm center to center. The lens is assumed centered across the board and 8 mm from the edge opposite the CSI cable. Stop if the dimensions differ.

## Dry fit with power disconnected

1. Follow the [SO-101 hex-nut guide](https://github.com/TheRobotStudio/SO-ARM100/tree/main/Optional/SO101_Wrist_Cam_Hex-Nut_Mount_32x32_UVC_Module) to expose the nut pockets under motor 6. Fit two M3 nuts. Keep the existing jaw.
2. Align the boss with its matching hole. Use two **M3 × 8 mm** socket screws with heads up to 5.3 mm in diameter and 3 mm high. Check that the heads seat in the 5.4 mm counterbores and the tips clear the motor before reinstalling it.
3. Fit the B0033 to the inner four holes on the new rails, lens toward the fingertips, CSI connector toward the far end. Use four M2 × 12 mm screws with insulating washers at the PCB, four 3 mm insulating spacers and four M2 nuts behind the plate. Keep hardware within 5.2 mm diameter. Verify connector clearance. Correct any inverted image in software.
4. Use the outer pair of unused UVC holes for a loose soft cable loop. Avoid creasing or pinching the ribbon.

## Rigid clearance verification

Run `python check_v3.py` after regeneration. It reads the exported STL, Canopy camera and fastener meshes, and local SO-101 MJCF. It tests the full −157.21° to +162.79° roll, ±95° wrist flex and −10° to +100° jaw limits. The table accounts for movement between samples by subtracting the maximum chord to the nearest pose (0.5° roll and jaw steps, 1° flex). The forearm bound uses a roll-invariant axial plane.

| Pair | Modeled gap |
| --- | --- |
| Assembly to wrist housing | ≥2.40 mm |
| Assembly to wrist motor | ≥6.30 mm |
| Assembly to forearm | ≥15.53 mm |
| Print to moving jaw | ≥2.72 mm |
| Camera and fasteners to moving jaw | ≥4.68 mm |
| Stationary M3 tips to gripper servo | 0.9 mm nominal |

These checks exclude manufacturing tolerances, wiring, external objects and distant links during full-arm folding. Verify slack at both roll limits and through flex with power disconnected. Limit movement if the cable pulls, twists tightly or catches.

## Cable to a base-mounted Pi

Allow about 1 m including joint loops. Check with a string along the intended route first. For a Pi 3/4 with a standard 15-pin port use [Adafruit 2143](https://www.adafruit.com/product/2143). For a Pi 5 or Zero with a 22-pin camera port, a candidate chain is the same 1 m cable, [15-pin coupler](https://www.adafruit.com/product/3671) at the base and a [200 mm camera cable](https://www.adafruit.com/product/5818) to the Pi. Test video before installing. Extra length and connections can affect signal integrity. Avoid the similar-looking display cable.

## Canopy

Open [Arducam.command](../../../sim/Canopy/Arducam.command) after building Canopy. This optional bench profile has a 25° inward tilt from the gripper axis, a nominal 53.5° horizontal field of view, and an optical center estimated 9 mm from the printed seat. The simulation uses the bracket mesh, a simplified camera and the wrist transform. It includes simplified fastener envelopes and omits the flex cable, focus and lens distortion. The bracket faces up in this pose. This profile raises the folded hand to 17.5 cm and groups the three stands within the narrower image. C switches to the external view.

To regenerate the STL, Canopy meshes and camera constants, run build.py with Python 3.12, numpy, scipy, trimesh 5.2.6 and manifold3d 4.0.0. Pass a local copy of the stock wrist STL in mm to check interference and screw paths. Run ./Arducam.command -BenchTest from sim/Canopy after rebuilding. Check run.log for BenchTest PASS.
