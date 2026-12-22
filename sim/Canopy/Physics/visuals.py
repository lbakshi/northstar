"""Convert upstream SO-101 visual STLs into body-local Unreal centimetres."""
from pathlib import Path
import struct
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
source = root.parent / 'skyarm/upstream'
model = ET.parse(source / 'arm.xml')
output = root / 'Saved/SO101'
output.mkdir(parents=True, exist_ok=True)


def transform(geom):
    w,x,y,z = map(float, geom.get('quat','1 0 0 0').split())
    a,b,c = map(float, geom.get('pos','0 0 0').split())
    def rotate(i,j,k):
        u,v,t = 2*(y*k-z*j),2*(z*i-x*k),2*(x*j-y*i)
        return i+w*u+y*t-z*v, j+w*v+z*u-x*t, k+w*t+x*v-y*u
    def vertex(i,j,k):
        u,v,t = rotate(i,j,k)
        return (a+u)*100,(b+v)*100,(c+t)*100
    return rotate,vertex


bodies = list(model.iter('body'))
rig = list(ET.parse(root/'Physics/x6-v1.xml').iter('body'))[1:]
assert [b.get('name') for b in bodies] == [b.get('name') for b in rig]
for index,body in enumerate(bodies):
    for motor in [False,True]:
        name = f"Link{index}{'Motor' if motor else 'Shell'}"
        geoms = [g for g in body.findall('geom') if g.get('class')=='visual'
                 and g.get('mesh').startswith('sts')==motor]
        if not geoms:
            continue
        path = output / (name+'.geo')
        files = [source/'assets'/(g.get('mesh')+'.stl') for g in geoms]
        if path.exists() and path.stat().st_mtime > max(f.stat().st_mtime for f in files+[source/'arm.xml',Path(__file__)]):
            continue
        rows,faces = bytearray(),bytearray()
        for geom,file in zip(geoms,files):
            rotate,vertex = transform(geom)
            raw = file.read_bytes()
            assert len(raw)==84+50*struct.unpack_from('<I',raw,80)[0]
            for tri in struct.iter_unpack('<12fH',raw[84:]):
                n = rotate(*tri[:3])
                start = len(rows)//32
                for i in (3,6,9):
                    rows.extend(struct.pack('<8f',*vertex(*tri[i:i+3]),*n,0,0))
                faces.extend(struct.pack('<3I',start,start+2,start+1))
        path.write_bytes(struct.pack('<2I',len(rows)//32,len(faces)//12)+rows+faces)
