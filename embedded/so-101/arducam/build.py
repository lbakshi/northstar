"""Generate B0033 v3 in mm. Run with Python 3.12, numpy, trimesh, scipy, manifold3d."""
from pathlib import Path
import struct
import sys
import numpy as np
import trimesh as tm
import manifold3d as md

out = Path(__file__).resolve().parent
sim = out.parents[2] / 'sim/Canopy'
# Design frame: X across plate, H outward from nut face, D toward fingertips.
# Origin is on the face, centered on the wrist axis in X, at the M3 row in D.
degrees = 25
tilt = np.deg2rad(degrees)
c, s = np.cos(tilt), np.sin(tilt)
axis = np.array([0, -s, c])
up = np.array([0, c, s])
# Remix of TheRobotStudio's SO-101 hex-nut mount. See upstream/README.md.
import hashlib
source = out / 'upstream/SO-ARM101_camera_wrist_mount.stl'
assert hashlib.sha256(source.read_bytes()).hexdigest() == 'e17a626158951ac8cdf8d960962c1a3c8bf23b64635a02f88b62016fe895cef8'
original = tm.load(source)
base = md.Manifold(md.Mesh(np.array(original.vertices,'f'),np.array(original.faces,'I')))
# Insert 1.6 mm in the straight 4 mm web, keeping both end interfaces intact.
extra = 1.6
foot, head = base.split_by_plane([1,0,0],-6)
web = md.Manifold.cube([extra+.1,4,35]).translate([-6-extra-.05,-26.5,0])
bracket = (foot + web + head.translate([-extra,0,0])).transform(
    [[0,0,1,-15],[-1,0,0,0],[0,1,0,8.15]])
# Shave only the rear lip and the edge alongside the moving jaw.
bracket -= md.Manifold.cube([50,12,40]).translate([-25,-8,-56.1])
bracket -= md.Manifold.cube([25,10,45]).translate([6.6,-7,-21])
# Original front face center. Preserve the four UVC holes and open cable channel.
center = np.array([2.5,47.574+extra,-26.134])
seat = center-4*up
for dx in (-10.5,10.5):
    # Bridge the window with two local rails recessed 0.05 mm from the face.
    bracket += md.Manifold.cube([5.6,18,4.1],center=True).rotate([degrees,0,0]).translate(
        center+[dx,0,0]-2.1*axis)
    for u in (-6,6.5):
        bracket -= md.Manifold.cylinder(12,1.2,quality=64,center=True).rotate(
            [degrees,0,0]).translate(seat+[dx,0,0]+u*up-2*axis)
m = bracket.to_mesh()
part = tm.Trimesh(m.vert_properties[:,:3],m.tri_verts)
assert part.is_volume and part.body_count == 1
# Return to the reference STL's flat side on the print bed.
printed = part.copy().apply_transform(np.array([[0,-1,0,0],[0,0,1,-8.15],[1,0,0,15],[0,0,0,1]]))
stl = out / 'SO101-B0033-v3-mm.stl'
printed.export(stl)
check = tm.load(stl)
assert check.is_volume and check.body_count == 1
print('mm',check.extents,'solid cc',check.volume/1000, 'Euler',check.euler_number)

# Design to stock Wrist_Roll_Follower_SO101.stl, then to Arm7White neutral cm.
stock = np.array([[1,0,0,0],[0,-1,0,-24.218214],[0,0,1,24.349706],[0,0,0,1]])
if len(sys.argv)>1:
    wrist = tm.load(sys.argv[1])
    fitted = part.copy().apply_transform(stock)
    assert abs(tm.boolean.intersection([wrist,fitted],engine='manifold').volume)<.01
    for x in (-5,3.1):
        bolt=tm.creation.cylinder(radius=1.5,height=8,sections=48)
        bolt.apply_transform(tm.transformations.rotation_matrix(-np.pi/2,[1,0,0]))
        bolt.apply_translation([x,-2,0]).apply_transform(stock)
        assert tm.boolean.intersection([wrist,bolt],engine='manifold').volume < .001
    print('Stock wrist and M3 shanks clear')
skew = -.04868
neutral = tm.transformations.translation_matrix([224,-.1778,-210.37]) @ (
    tm.transformations.rotation_matrix(skew,[1,0,0]) @
    np.array([[0,0,1,-.949706],[0,-1,0,-.218214],[-1,0,0,0],[0,0,0,1]]) @ stock)
def geo(mesh, name):
    # Canopy uses reflected coordinates and reversed winding.
    mesh = mesh.copy().apply_transform(neutral)
    with (sim/'Data'/(name+'.geo')).open('wb') as f:
        f.write(struct.pack('<ii',len(mesh.vertices),len(mesh.faces)))
        np.column_stack([mesh.vertices*.1,mesh.vertex_normals,np.zeros((len(mesh.vertices),2))]).astype('<f').tofile(f)
        mesh.faces[:,::-1].astype('<u4').tofile(f)
geo(part,'B0033Mount')
# 3 mm spacers, 1 mm board, nominal optical center 5 mm ahead of PCB face.
pcb = tm.creation.box([25,24,1]).apply_translation([0,4,3.5])
lens = tm.creation.cylinder(radius=4,height=5).apply_translation([0,0,6.5])
camera = tm.util.concatenate([pcb,lens])
camera.apply_transform(tm.transformations.rotation_matrix(tilt,[1,0,0])).apply_translation(seat)
geo(camera,'B0033Camera')
# Conservative fastener envelopes. Nut, spacer and washer lie within these cylinders.
def post(x,u):
    m=tm.creation.cylinder(radius=2.6,height=14,sections=48)
    return m.apply_transform(tm.transformations.rotation_matrix(tilt,[1,0,0])).apply_translation(
        seat+[x,0,0]+u*up-axis)
hardware=[post(x,u) for x in (-10.5,10.5) for u in (-6,6.5)]
for x in (-5,3.1):
    for radius,height,h in [(1.5,8,-2),(2.65,3,3.5)]:
        hardware.append(tm.creation.cylinder(radius=radius,height=height,sections=48)
            .apply_transform(tm.transformations.rotation_matrix(-np.pi/2,[1,0,0]))
            .apply_translation([x,h,0]))
geo(tm.util.concatenate(hardware),'B0033Hardware')
eye = (neutral @ np.r_[seat+9*axis,1])[:3]/10
forward = neutral[:3,:3] @ axis
def vec(v):
    return ','.join(f'{x:.9f}' for x in v)
(sim/'Source/Canopy/B0033.h').write_text(f'''// Generated by embedded/so-101/arducam/build.py. Neutral Arm7 frame in cm.
#pragma once
#include "CoreMinimal.h"
namespace B0033 {{
inline const FVector Eye({vec(eye)});
inline const FVector Forward({vec(forward)});
constexpr double Roll = {-np.pi/2-skew:.9f};
constexpr float HorizontalFov = 53.5f;
}}
''')
