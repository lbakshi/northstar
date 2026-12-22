"""Build the task-only inertial model from the vendored SO-101 MJCF."""
from pathlib import Path
import xml.etree.ElementTree as ET
from math import pi, sin, cos

here = Path(__file__).resolve().parent
src = ET.parse(here / '../../skyarm/upstream/arm.xml')
model = ET.fromstring('''<mujoco model="Canopy X6 v1">
 <compiler angle="radian" autolimits="true"/>
 <option timestep="0.0020833333333333333" integrator="implicitfast"/>
 <worldbody>
  <geom type="plane" size="0 0 .1"/>
  <body name="carrier" pos="0 0 1">
   <freejoint/>
   <inertial mass="4.5" pos="0 0 0" diaginertia=".19 .19 .34"/>
   <geom type="cylinder" size=".164 .045" contype="2" conaffinity="1"/>
  </body>
 </worldbody>
 <actuator/>
</mujoco>''')
# Only the stationary obstacles within reach during a decoration trial.
world = model.find('worldbody')
ET.SubElement(world,'geom',type='cylinder',pos='2.5 .46 .95',size='.033 .95')
ET.SubElement(world,'geom',type='cylinder',pos='2.5 .46 1.975',size='.008 .075')
for line in (here/'../Source/Canopy/Yule/Grove.inc').read_text().splitlines():
    if line.startswith('TIMBER('):
        *axis, radius = line[7:-1].split(',')
        ET.SubElement(world,'geom',type='capsule',fromto=' '.join(axis),size=radius)
for i in range(24):
    a = i*pi/12
    ET.SubElement(world,'geom',type='box',pos=f'{.70+.26*cos(a)} {-.25+.26*sin(a)} .18',
                  size='.006 .035 .18',euler=f'0 0 {a}')
deck = model.find('worldbody/body')
motors = model.find('actuator')
for i in range(6):
    a = i*pi/3
    name = f'rotor{i}'
    ET.SubElement(deck, 'site', name=name, pos=f'{.48*cos(a)} {.48*sin(a)} 0')
    ET.SubElement(deck,'geom',type='capsule',fromto=f'0 0 0 {.48*cos(a)} {.48*sin(a)} 0',size='.012',contype='2',conaffinity='1')
    ET.SubElement(motors, 'motor', site=name, gear=f'0 0 1 0 0 {(-1)**i*.018}',
                  ctrllimited='true', ctrlrange='0 18')
base = src.find('worldbody/body[@name="base"]')
base.set('quat','0 1 0 0')
base.set('pos','0 0 -.045')
base.attrib.pop('childclass',None)
deck.append(base)
for body in base.iter('body'):
    for item in list(body):
        if item.tag in ('body','inertial') or item.get('name')=='gripperframe':
            continue
        if item.tag=='joint':
            item.attrib.pop('class',None)
            item.attrib.update(damping='.60', armature='.028', frictionloss='.052')
        else:
            body.remove(item)
    child = body.find('body')
    if child is not None and body.get('name') != 'gripper':
        ET.SubElement(body,'geom',type='capsule',fromto='0 0 0 '+child.get('pos'),
                      size='.015',contype='2',conaffinity='1')
    if body.get('name')=='gripper':
        ET.SubElement(body,'geom',type='capsule',fromto='0 0 0 -.0079 0 -.09',
                      size='.008',contype='2',conaffinity='1')
# Upstream gripperframe lies on the fixed tooth (x=-7.9 mm).
# Place the nominal pickup site halfway across a 32 mm bulb.
base.find(".//site[@name='gripperframe']").set('pos','.0081 -.000218121 -.0981274')
for motor in src.findall('actuator/position'):
    motor.attrib.pop('class',None)
    motor.attrib.update(kp='90',kv='2.731')
    motors.append(motor)
ET.indent(model)
ET.ElementTree(model).write(here/'x6-v1.xml')
