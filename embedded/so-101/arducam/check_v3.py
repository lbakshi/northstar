"""Rigid-clearance checks for the exported print and Canopy V2 camera, all units mm."""
from pathlib import Path
import xml.etree.ElementTree as ET

import manifold3d as md
import numpy as np
import trimesh as tm

HERE = Path(__file__).resolve().parent
SIM = HERE.parents[2] / 'sim'
UP = SIM / 'skyarm/upstream'
XML = ET.parse(UP/'arm.xml')


def pose(node):
    t = tm.transformations.quaternion_matrix(np.fromstring(node.get('quat'), sep=' '))
    t[:3, 3] = np.fromstring(node.get('pos'), sep=' ')*1000
    return t


def body(name):
    return XML.find(f".//body[@name='{name}']")


def meshes(name):
    for el in body(name).findall("geom[@class='visual']"):
        yield tm.load(UP/'assets'/(el.get('mesh')+'.stl')).apply_scale(1000).apply_transform(pose(el))


def solid(m):
    obj = md.Manifold(md.Mesh(np.array(m.vertices, 'f'), np.array(m.faces, 'I')))
    assert obj.status() == md.Error.NoError and not obj.is_empty()
    return obj


def load_geo(name):
    data = (SIM/'Canopy/Data'/('B0033'+name+'.geo')).read_bytes()
    n, count = np.frombuffer(data, '<i4', count=2)
    xyz = np.frombuffer(data, '<f4', offset=8, count=n*8).reshape(n,8)[:,:3]*10
    faces = np.frombuffer(data, '<i4', offset=8+n*32).reshape(count,3)[:,::-1]
    # Neutral Canopy mesh to the MJCF gripper frame.
    x, y, z = ((xyz - [224,-.1778,-210.37]) @ tm.transformations.rotation_matrix(
        -.04868,[1,0,0])[:3,:3]).T
    return tm.Trimesh(np.column_stack([-z,y,-x]),faces)


def sweep(name, max_step):
    joint = body(name).find('joint')
    assert joint.get('axis') == '0 0 1'
    a,b = np.fromstring(joint.get('range'), sep=' ')
    samples, step = np.linspace(a,b,int(np.ceil(np.degrees(b-a)/max_step))+1,retstep=True)
    return [pose(body(name)) @ tm.transformations.rotation_matrix(t,[0,0,1])
            for t in samples], step


printed = tm.load(HERE/'SO101-B0033-v3-mm.stl')
assert printed.is_volume and printed.body_count == 1 and printed.euler_number == -20
part = printed.apply_transform([[0,0,1,-15],[-1,0,0,24],[0,-1,0,-31.55],[0,0,0,1]])
assert np.allclose(part.bounds, load_geo('Mount').bounds, atol=.0001)
camera = load_geo('Camera')
hardware = load_geo('Hardware')
kit = [part,camera,hardware]
rear = max(m.bounds[1,2] for m in kit)
roll = body('gripper').find('joint')
assert roll.get('axis') == '0 0 1'
print('Roll limits (deg)', np.degrees(np.fromstring(roll.get('range'),sep=' ')))
# Rotate the fixed housing in the gripper frame. Its radius bounds the
# distance between a queried pose and the nearest point of the true sweep.
rolls, step = sweep('gripper',.5)
items = [solid(x) for m in kit for x in m.split(only_watertight=False)]
for k in meshes('wrist'):
    v = k.copy().apply_transform(np.linalg.inv(pose(body('gripper'))))
    radius = np.linalg.norm(v.vertices[:,:2],axis=1).max()
    moving = solid(k)
    gap = 10.
    for t in rolls:
        obj = moving.transform(np.linalg.inv(t)[:3])
        for item in items:
            gap = min(gap, obj.min_gap(item,gap))
    bound = gap-2*radius*np.sin(step/4)
    print('Wrist roll minimum sampled and lower bound (mm)',round(gap,3),round(bound,3))
    assert bound > 2
inv = np.linalg.inv(pose(body('gripper')))
# Bound unsampled movement by the largest chord to the nearer sampled pose.
flex, step = sweep('wrist',1)
for k in meshes('lower_arm'):
    radius = np.linalg.norm(k.vertices-pose(body('wrist'))[:3,3],axis=1).max()
    err = 2*radius*np.sin(step/4)
    gap = min((k.vertices @ row[:3]).min()+row[3] for row in
              [(inv @ np.linalg.inv(t))[2] for t in flex])-rear-err
    print('Forearm lower bound over flex and roll (mm)',round(gap,3))
    assert gap > 2

motor, stock = meshes('gripper')
assert (solid(part) ^ solid(stock)).volume() < .01
print('Servo to printed part (mm)',solid(part).min_gap(solid(motor),10))
assert solid(part).min_gap(solid(motor),10)>2
for x in (-5,3.1):
    bolt = md.Manifold.cylinder(8,1.5,quality=64).rotate([-90,0,0]).translate([x,18,-23.4])
    assert (bolt ^ solid(stock)).volume() < .001
    gap = bolt.min_gap(solid(motor),5)
    print('Stationary M3 end to gripper motor (mm)',round(gap,3))
    assert gap > .85

jaw, = meshes('moving_jaw_so101_v1')
radius = np.linalg.norm(jaw.vertices[:,:2],axis=1).max()
jaw = solid(jaw)
poses, step = sweep('moving_jaw_so101_v1',.5)
err = 2*radius*np.sin(step/4)
# The camera and hardware files contain overlapping proxy solids. Check each
# independently, including both screw heads and shanks.
for label,m in zip(['print','camera','hardware'],kit):
    items = [solid(x) for x in m.split(only_watertight=False)]
    smallest = min(jaw.transform(t[:3]).min_gap(obj,10) for t in poses for obj in items)
    print(label,'to moving jaw lower bound (mm, capped at 10 before margin)',round(smallest-err,3))
    assert smallest-err > 2
