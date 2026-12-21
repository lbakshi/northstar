"""Convert source geometry into triangle streams in Unreal centimetres."""
import sys, json, struct
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'Saved/py312'),str(root.parent/'skyarm')]
from PIL import Image
from model import build,mj
import trimesh as tm
src=root/'Saved/source'
out=root/'Data'
out.mkdir(exist_ok=True)
def write(name,p,n,uv,f):
    with open(out/(name+'.geo'),'wb') as file:
        file.write(struct.pack('<ii',len(p),len(f)))
        np.column_stack([p,n,uv]).astype('<f').tofile(file)
        np.asarray(f,'<u4').tofile(file)

def solid(name,m):
    p=m.vertices.copy()
    p[:,1]*=-1
    n=m.vertex_normals.copy()
    n[:,1]*=-1
    write(name,p*.1,n,np.zeros((len(p),2)),m.faces)

def texture(name,diff,alpha=None,normal=None):
    pic=Image.open(src/(diff+'.jpg')).convert('RGB')
    if alpha:pic.putalpha(Image.open(src/(alpha+'.jpg')).convert('L'))
    pic.save(out/(name+'.png' if alpha else name+'.jpg'),quality=93)
    if normal:Image.open(src/(normal+'_n.jpg')).convert('RGB').save(out/(name+'N.jpg'),quality=94)

texture('Needles','fir_tree_01_twig_diff','fir_tree_01_twig_alpha')
texture('Fern','fern_02_diff_1k','fern_02_Alpha')
texture('Bark','pine_bark_Diffuse',normal='pine_bark')
texture('Soil','forest_ground_04_Diffuse',normal='forest_ground_04')
texture('Rock','rock_moss_set_01_diff_1k',normal='rock_moss_set_01')
texture('Stump','tree_stump_01_diff_1k',normal='tree_stump_01')
def scan(name,source,index):
    j=json.load(open(src/(source+'.gltf')))
    buf=(src/(source+'.bin')).read_bytes()
    def read(i):
        a=j['accessors'][i]
        v=j['bufferViews'][a['bufferView']]
        return np.frombuffer(buf,dtype={5123:'<u2',5125:'<u4',5126:'<f'}[a['componentType']],offset=v.get('byteOffset',0)+a.get('byteOffset',0),count=a['count']*{'VEC3':3,'VEC2':2,'SCALAR':1}[a['type']]).reshape(a['count'],-1)
    g=j['meshes'][index]['primitives'][0]
    p,n,uv=(read(g['attributes'][k]) for k in ['POSITION','NORMAL','TEXCOORD_0'])
    p=p[:,[0,2,1]]*100
    print(name,p.min(0),p.max(0))
    write(name,p,n[:,[0,2,1]],uv,read(g['indices']).reshape(-1,3))
scan('Fern','fern_02',0)
scan('Rock','rock_moss_set_01',0)
scan('Stump','tree_stump_01',0)
rng=np.random.default_rng(421)
def tube(name,radius,height,steps,rows):
    p=[];uv=[];f=[];n=[]
    for j in range(rows+1):
        for i in range(steps+1):
            a=2*np.pi*i/steps; z=height*j/rows
            x,y=np.cos(a),np.sin(a)
            r=radius*(1-.55*j/rows+.46*np.exp(-z/50)+.04*np.sin(a*7+z/145))
            p.append([x*r+z*.015,y*r,z-6]);uv.append([i/steps,1-z/180]);n.append([x,y,.012])
            b=j*(steps+1)+i
            if i<steps and j<rows:f.extend([[b,b+steps+1,b+1],[b+1,b+steps+1,b+steps+2]])
    if height>500:
        # Tapered bark-covered limbs and older broken-off lower branches.
        for j in range(96):
            a=j*2.4
            v=np.array([np.cos(a),np.sin(a),0])
            side=np.array([-v[1],v[0],0])
            up=np.array([0,0,1])
            z=112+j*13 if j>=18 else 88+j*16
            length=48+12*np.sin(j) if j<18 else 128+75*np.sin(.46*j)
            b=len(p)
            for row in range(4):
                t=row/3
                middle=up*(z+length*(t*.38-.21*t*t))+v*(length*t+13)
                for q in range(6):
                    ang=q*2*np.pi/5
                    normal=side*np.cos(ang)+up*np.sin(ang)
                    p.append(middle+(5.6-4.8*t)*normal)
                    n.append(normal)
                    uv.append([.04*q,t])
                    start=b+q+row*6
                    if q<5 and row<3:f.extend([[start,start+1,start+6],[start+1,start+7,start+6]])
    write(name,p,n,uv,f)
tube('Trunk',31,1850,17,28)
tube('Log',27,144,19,5)
def boughs():
    p=[];n=[];uv=[];f=[]
    for j in range(56):
        a=j*2.4
        d=np.array([np.cos(a),np.sin(a),0])
        t=np.array([-d[1],d[0],0])
        up=np.array([0,0,1.])
        length=(1-j/74)**.7*rng.uniform(170,360)
        start=up*(480+22*j)+d*9
        for k in range(6):
            tip=start+length*(d*(.52+.095*k)+up*(.13-.04*k))
            for sign in [-1,1]:
                stem=(d*.66+t*sign*.55+up*rng.uniform(-.12,.26))*.53*length
                side=(t*.63-d*.53*sign+up*rng.uniform(-.55,.55))*.28*length
                b=len(p)
                p.extend([tip-stem-side,tip-stem+side,tip+side,tip-side])
                u,v,w,h=[(.635,.45,.963,.847),(.65,.018,.957,.377),(.306,.419,.636,.791)][k%3]
                uv.extend([(u,h),(w,h),(w,v),(u,v)])
                n.extend([up]*4);f.extend([[b,b+2,b+1],[b,b+3,b+2]])
    write('Branches',p,n,uv,f)
boughs()
p=[];uv=[];f=[];n=[]
for i in range(81):
    for j in range(61):
        x=i*150-3500;y=j*150-4500
        z=-2+2*np.sin(x/190)*np.cos(y/135)+np.clip((abs(y)-700)/550,0,1)*(130+100*np.sin(x/550)+110*np.sin(y/312+x/280))
        p.append([x,y,z]);uv.append([x/390,y/390]);n.append([0,0,1])
        b=i*61+j
        if i<80 and j<60:f.extend([[b,b+1,b+61],[b+61,b+1,b+62]])
write('Floor',p,n,uv,f)

# Millimetre model. X6 mounting pattern below the deck is an unverified assumption.
cfg=json.load(open(root.parent/'skyarm/demo.json'))
cfg.update(span_mm=960,prop_mm=457.2,deck_radius_mm=164,deck_thickness_mm=40)
model,_,cradle=build(cfg)
d=mj.MjData(model)
mj.mj_forward(model,d)
def box(x,y,z,c):return tm.creation.box([x,y,z]).apply_translation(c)
def cyl(r,h,c):return tm.creation.cylinder(r,h,sections=28).apply_translation(c)
bridge=box(154,84,6,[0,0,3])
for sx in [-1,1]:
    for sy in [-1,1]:
        for x,y,r in [(sx*33,sy*33,2),(sx*60,sy*30,2.3)]:
            bridge=bridge.difference(cyl(r,10,[x,y,3]))
    bridge=bridge.difference(box(12,37,12,[sx*46,0,3]))
assert bridge.is_volume and bridge.body_count==1
bridge.export(out/'X6-adapter-mm.stl')
cradle.export(out/'SO101-cradle-mm.stl')
pieces={}
def add(name,m):pieces.setdefault(name,[]).append(m)
add('Alloy',bridge.apply_translation([0,0,-26]))
for i,idx in enumerate(model.geom_dataid):
    if idx<0:continue
    a=model.mesh_vertadr[idx];b=model.mesh_faceadr[idx]
    verts=model.mesh_vert[a:a+model.mesh_vertnum[idx]]@d.geom_xmat[i].reshape(3,3).T + d.geom_xpos[i]-d.xpos[1]
    faces=model.mesh_face[b:b+model.mesh_facenum[idx]]
    mesh=tm.Trimesh((verts-[0,0,.006])*1000,faces)
    if len(faces)>6000: mesh=mesh.simplify_quadric_decimation(face_count=4700)
    bid=model.geom_bodyid[i]
    add('Arm%d%s'%(max(3,bid),'Black' if 'sts' in model.mesh(idx).name else 'White'),mesh)
def rotated(m,a):
    return m.apply_transform(tm.transformations.rotation_matrix(a,[0,0,1]))
for z in [-18,17]:
    add('Carbon',cyl(164,4,[0,0,z]))
for a in np.arange(6)*np.pi/3:
    def arm(name,m):add(name,rotated(m,a))
    arm('Carbon',cyl(13,373,[0,0,0]).apply_transform(tm.transformations.rotation_matrix(np.pi/2,[0,1,0])).apply_translation([296,0,0]))
    for x in [117,153,427,452]:
        arm('Black',box(17,40,36,[x,0,0]))
        for y in [-14,14]:arm('Alloy',cyl(3,8,[x,y,21]))
    arm('Carbon',box(80,57,7,[461,0,16]))
    arm('Black',cyl(28,29,[480,0,34]))
    arm('Alloy',cyl(29,4,[480,0,43]))
    arm('Black',cyl(9,12,[480,0,53]))
    arm('Red' if np.cos(a)>.25 else 'White',box(43,38,15,[480,0,-14]))
    for j in range(9):
        arm('Alloy',cyl(3.3,4,[480+20*np.cos(j*.698),20*np.sin(j*.698),49]))
for sign in [-1,1]:
    add('Black',box(166,55,49,[0,sign*100,44]))
    for x in [-49,49]:add('Carbon',box(13,58,51,[x,sign*100,45]))
    # Folded skids, clear of the gripper's workspace.
    add('Alloy',box(50,53,42,[0,sign*125,-34]))
    add('Carbon',rotated(cyl(11,345,[0,0,0]).apply_transform(tm.transformations.rotation_matrix(np.pi/2,[0,1,0])),np.pi/2).apply_translation([0,sign*285,-50]))
    add('Carbon',cyl(9,375,[0,0,0]).apply_transform(tm.transformations.rotation_matrix(np.pi/2,[0,1,0])).apply_translation([0,sign*455,-50]))
    add('Black',box(40,28,28,[0,sign*455,-50]))
add('Black',box(115,100,55,[0,0,48]))
add('White',box(100,86,9,[0,0,77]))
add('Alloy',cyl(4,99,[-93,0,69]))
add('Black',cyl(32,14,[-93,0,125]))
add('Red',cyl(33,5,[-93,0,130]))
add('Red',box(20,74,12,[27,0,82]))
add('White',box(44,45,5,[0,0,84]))
scene=tm.Scene()
for name,items in pieces.items():
    mesh=tm.util.concatenate(items)
    solid(name,mesh)
    mesh.visual.face_colors=([185,192,185,255] if 'White' in name else [140,136,126,255] if name=='Alloy' else [209,55,24,255] if name=='Red' else [39,42,44,255])
    scene.add_geometry(mesh,node_name=name)
for i in range(6):
    a=i*np.pi/3
    scene.add_geometry(rotated(box(457.2,24,4,[0,0,0]),a+.32).apply_translation([480*np.cos(a),480*np.sin(a),60]))
scene.apply_scale(.001)
scene.apply_transform(tm.transformations.rotation_matrix(-np.pi/2,[1,0,0]))
scene.export(out/'Canopy-X6.glb')
