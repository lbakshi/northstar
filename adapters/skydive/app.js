// Agent uses only transforms and spatial arithmetic. Load the display stack on demand.
import * as core from '/three.core.js'
let T=core, OrbitControls
const $ = id => document.getElementById(id)
const {profile:p, links, frames, scout, air65, radioBench, pi, physical, peer, streaming, ownership, practice, practice_only, scene_v1} =
  await (await fetch('/config')).json()
const names = Object.keys(p.saved)
let agent=location.hash==='#agent' && !practice_only && !(practice && !pi && !peer && !physical)
let scene,renderer,camera,controls,grid,faces,paper,pen,surface,renderOutlines,surroundings
let trace,contact,routeLine,routeMarker,routeScene={visible:false},endpoints=[],viewKey='',disposeDisplay
const mapLayer=1
const arm = new T.Group()
const joints=[], motors=[], nodes=[]
function mount(parent, node, child){
  const [w,x,y,z] = node.quat.split(' ').map(Number)
  child.quaternion.set(x,y,z,w).normalize()
  child.position.fromArray(node.pos.split(' ').map(Number))
  parent.add(child)
  return child
}
// MJCF metres, Z up. Each encoder rotates about its local Z after the neutral transform.
let parent = arm
for(const [i,link] of links.entries()){
  parent = mount(parent,link,new T.Group())
  parent.name=link.name
  nodes.push(parent)
  if(i) joints.push([parent,parent.quaternion.clone()])

}
// The V3 mount bolts to the wrist roll follower, upstream of the moving jaw.
const gripper=joints[4][0]
const wristKit=new T.Group()
wristKit.name='Arducam B0033 · V3'
gripper.add(wristKit)
function attachCamera(){
  const bytes=Uint8Array.from(atob($('b0033-v3').content.textContent),c=>c.charCodeAt(0))
  const data=new DataView(bytes.buffer)
  let offset=0
  function word(){offset+=2;return data.getUint16(offset-2,true)}
  for(const name of ['V3 mount','Fasteners','B0033 board and lens']){
    const vertices=word(), triangles=word()
    const xyz=new Float32Array(vertices*3)
    for(let i=0;i<xyz.length;i++,offset+=2) xyz[i]=data.getInt16(offset,true)/100000
    const geo=new T.BufferGeometry()
    geo.setAttribute('position',new T.BufferAttribute(xyz,3))
    geo.setIndex(Array.from({length:triangles*3},word))
    const flat=geo.toNonIndexed()
    flat.computeVertexNormals()
    const material=surface()
    material.uniforms.kind.value=.5
    const mesh=new T.Mesh(flat,material)
    mesh.name=name
    wristKit.add(mesh)
  }
}


let swarm=false, isScout=false, timer, epoch=0, last=null, demo
const draw = ()=>{
  if(agent || !renderer) return
  renderOutlines()
  const overlay=$('leaders')
  if(isScout || !arm.visible){
    pins.forEach(pin=>pin.hidden=true)
    hideDial()
    overlay.replaceChildren()
    return
  }
  const w=overlay.clientWidth,h=overlay.clientHeight
  const points=joints.map(([j],i)=>{
    const p=j.getWorldPosition(new T.Vector3()).project(camera)
    return {i,x:(p.x+1)*w/2,y:(1-p.y)*h/2,z:p.z}
  }).filter(({x,y,z})=>x>0&&x<w&&y>0&&y<h&&Math.abs(z)<1)
  pins.forEach((pin,i)=>pin.hidden=!last?.pilot || !points.some(point=>point.i===i))
  if(selectedJoint===null || pins[selectedJoint].hidden) hideDial()
  const groups=[points.filter(p=>p.x<w/2),points.filter(p=>p.x>=w/2)]
  const shapes=[]
  surroundings.labels(shapes,w,h)
  groups.forEach((group,side)=>{
    const end=side?w-32:32
    group.sort((a,b)=>a.y-b.y)
    let lastY=43
    group.forEach(({i,x,y},index)=>{
      const yy=Math.min(h-20-(group.length-index-1)*28,Math.max(lastY+28,y))
      lastY=yy
      const color=motors[i].userData.signal || '#346556'
      const pin=pins[i]
      if(last?.pilot){
        pin.style.left=end+'px'
        pin.style.top=yy+'px'
        pin.style.color=color
        pin.setAttribute('aria-pressed',String(i===selectedJoint))
        if(i===selectedJoint) positionDial(w,h)
      }
      const elbow=end+(side?-1:1)*Math.max(24,Math.abs(x-end)*.56)
      shapes.push(`<g stroke="${color}" fill="#fff">
        <path d="M${x},${y} L${elbow},${yy} H${end}" fill="none" opacity=".72"/>
        <circle data-joint="${i}" cx="${x}" cy="${y}" r="3.5"/>
        <rect x="${end-16}" y="${yy-10}" width="32" height="20" rx="3"/>
        <text x="${end}" y="${yy+4}" text-anchor="middle" stroke="none" fill="${color}">J${i+1}</text></g>`)
    })
  })
  overlay.innerHTML=shapes.join('')
  overlay.classList.toggle('pickable',!!last?.pilot)
}
$('leaders').onpointerdown=e=>{
  if(e.button===0 && last?.pilot && e.target.hasAttribute('data-joint'))
    selectJoint(Number(e.target.dataset.joint))
}

let inspecting=false
function fit(){
  if(agent || !renderer) return
  inspecting=false
  const box = new T.Box3().setFromObject(arm)
  if(surroundings.group.visible) box.expandByObject(surroundings.group)
  if(demo?.active) demo.includeBench(box)
  camera.up.set(0,0,1)
  box.getCenter(controls.target)
  const radius = box.getSize(new T.Vector3()).length()/2
  const reference=document.body.classList.contains('missing') && camera.aspect>1.4
  const distance=radius*(surroundings.group.visible ? 3.3 : reference ? 2.34 : 2.85)/Math.min(camera.aspect,1)
  // A wide sweep can put the fitted camera beyond the original 8 m clip.
  camera.far=Math.max(8,distance+2*radius)
  pen.uniforms.clip.value.y=camera.far
  camera.updateProjectionMatrix()
  camera.position.copy(controls.target).addScaledVector(
    new T.Vector3(.65,-1,.55).normalize(),distance)
  controls.update()
  draw()
}
$('reset').onclick=fit
$('wrist-detail').onclick=()=>{
  inspecting=true
  const center=new T.Box3().setFromObject(wristKit).getCenter(controls.target)
  const q=gripper.getWorldQuaternion(new T.Quaternion())
  camera.up.set(0,1,0).applyQuaternion(q)
  const side=new T.Vector3(.72,-.42,-1).normalize().applyQuaternion(q)
  camera.position.copy(center).addScaledVector(side,.165/Math.min(camera.aspect,1))
  controls.update()
  draw()
}
const tool=links[5].tool_m
function degreesFromCounts(counts){
  const a=p.assumptions
  return counts.map((v,i)=>a.model_deg_at_center[i]+a.positive_count_direction[i]*
      (v-p.center_count)*360/p.counts_per_turn)
}
function pose(counts){ poseDegrees(degreesFromCounts(counts)) }
function poseDegrees(angles){
  joints.forEach(([joint,neutral],i)=>{
    joint.quaternion.copy(neutral)
    joint.rotateZ(T.MathUtils.degToRad(angles[i]))
  })
  if(tool){
    const xyz=gripper.localToWorld(new T.Vector3(...tool)).multiplyScalar(1000)
    $('tool').textContent='Tool XYZ ≈ '+xyz.toArray().map(Math.round).join(' / ')+' mm'
  }
}
// Only connect neighbours observed together in one accepted stereo pair.
// A patch needs a fourth local point supporting the same plane. Never span
// gaps with a convex hull or triangulate unrelated historical observations.
function localEvidence(batch){
  const patches=[], objects=[], seen=new Set(), visited=new Set()
  const near=batch.map(a=>batch.filter(b=>a!==b &&
    Math.hypot(a.u-b.u,a.v-b.v)<=19 && Math.abs(a.depth-b.depth)<=.025 &&
    a.xyz.distanceToSquared(b.xyz)<=.055**2))
  const index=new Map(batch.map((p,i)=>[p,i]))
  const adjacent=(a,b)=>near[index.get(a)].includes(b)
  for(const [i,a] of batch.entries()){
    const close=near[i].sort((b,c)=>a.xyz.distanceToSquared(b.xyz)-a.xyz.distanceToSquared(c.xyz)).slice(0,7)
    for(const b of close){
      const c=close.find(p=>p!==b && adjacent(b,p) &&
        Math.abs((b.u-a.u)*(p.v-a.v)-(b.v-a.v)*(p.u-a.u))>=24)
      if(!c) continue
      const n=b.xyz.clone().sub(a.xyz).cross(c.xyz.clone().sub(a.xyz))
      if(n.length()<.0001) continue
      n.normalize()
      if(!close.some(p=>p!==b && p!==c && adjacent(b,p) && adjacent(c,p) &&
        Math.abs(n.dot(p.xyz.clone().sub(a.xyz)))<.005)) continue
      const key=[i,index.get(b),index.get(c)].sort((x,y)=>x-y).join(',')
      if(!seen.has(key)){seen.add(key);patches.push([a,b,c])}
      break
    }
  }
  // Appearance groups are possible objects, not semantic identities. Require
  // local support in both image and base coordinates, including similar RGB.
  for(const a of batch){
    if(visited.has(a)) continue
    const group=[a]
    visited.add(a)
    for(const member of group) for(const b of near[index.get(member)]){
      if(visited.has(b) || b.xyz.distanceTo(a.xyz)>.09 ||
        Math.hypot(...b.color.map((v,k)=>v-a.color[k]))>65) continue
      visited.add(b);group.push(b)
    }
    if(group.length<4) continue
    const [r,g,b]=a.color.map((_,k)=>group.reduce((s,p)=>s+p.color[k],0)/group.length)
    const high=Math.max(r,g,b)
    const kind=high<42?'dark':high-Math.min(r,g,b)<30?'neutral':
      Math.min(r,g)>b+30 && Math.abs(r-g)<35?'yellow':
      r>g+20 && r>b+20?'red':g>r+20 && g>b+20?'green':b>r+20 && b>g+20?'blue':'mixed'
    objects.push({kind,group})
  }
  return {patches,objects}
}

// One representative per nominal base-frame cell. Coarsen at capacity
// rather than dropping the oldest part of a long sweep.
function sessionCloud(){
  let spacing=.005, cells=new Map(), patches=[], objects=[]
  function insert(point){
    cells.set(point.xyz.toArray().map(v=>Math.round(v/spacing)).join(','),point)
  }
  function merge(batch){
    batch.forEach(insert)
    while(cells.size>4096){
      const old=cells
      spacing*=2;cells=new Map()
      old.forEach(insert)
    }
    const kept=new Set(cells.values())
    const added=localEvidence(batch.filter(p=>kept.has(p)))
    patches=patches.filter(face=>face.every(p=>kept.has(p))).concat(added.patches).slice(-4096)
    objects=objects.filter(o=>o.group.every(p=>kept.has(p))).concat(added.objects).slice(-12)
    return {points:[...kept],patches,objects}
  }
  return {merge}
}
function mapSnapshot(device_id,capture_ms,{points,patches,objects}){
  const index=new Map(points.map((p,i)=>[p,i]))
  const indices=group=>group.map(p=>index.get(p))
  return {schema:'skydive-map-v1',device_id,frame:'nominal_arm_base_mm',capture_ms,
    points:points.map(p=>[...p.xyz.toArray().map(v=>Math.round(v*1000)),p.capture]),
    patches:patches.map(indices),objects:objects.map(o=>({kind:o.kind,indices:indices(o.group)})),
    motion_permitted:false}
}
// The mapper already registered every observation in Z-up base metres at
// exposure time. This group is a sibling of the arm, never a wrist child.
// Render short, image-aligned Gaussian footprints in base metres. The texture
// atlas is local to this view and never contributes to the clearance cloud.
function wristSplats(scans,alpha){
  const cols=Math.ceil(Math.sqrt(scans.length)),width=160*cols,height=240*Math.ceil(scans.length/cols)
  const pixels=new Uint8Array(width*height*4)
  const positions=[],uv=[],corners=[],centers=[],other=[],tiles=[]
  const f=160/(2*Math.tan(53.5*Math.PI/360))
  scans.forEach(({rgb,cam,samples,prior},slot)=>{
    const x0=slot%cols*160,y0=Math.floor(slot/cols)*120
    for(let y=0;y<120;y++){
      pixels.set(rgb.subarray(y*640,(y+1)*640),4*((y0+y)*width+x0))
      pixels.set(prior.rgb.subarray(y*640,(y+1)*640),4*((height/2+y0+y)*width+x0))
    }
    for(const {xyz,u,v,depth} of samples){
      // Bound the patch by the source frame and by a 20 mm physical radius.
      const scale=depth/f
      const r=Math.min(9, .020/scale,u,v,159-u,119-v)
      if(!(r>0)) continue
      centers.push(xyz)
      for(const [i,j] of [[-1,-1],[1,-1],[1,1],[-1,1]]){
        const point=xyz.clone().addScaledVector(cam.right,i*r*scale).addScaledVector(cam.down,j*r*scale)
        positions.push(point.x,point.y,point.z)
        // Interpolate in homogeneous coordinates so the second projection
        // stays perspective correct when the viewer orbits the surface.
        point.sub(prior.cam.origin)
        other.push(f*point.dot(prior.cam.right),f*point.dot(prior.cam.down),point.dot(prior.cam.forward))
        tiles.push(x0,y0+height/2)
        corners.push(i,j)
        uv.push((x0+u+.5+i*r)/width,(y0+v+.5+j*r)/height)
      }
    }
  })
  const atlas=new T.DataTexture(pixels,width,height)
  atlas.magFilter=atlas.minFilter=T.LinearFilter
  atlas.needsUpdate=true
  const geometry=new T.BufferGeometry()
  geometry.setAttribute('position',new T.Float32BufferAttribute(positions,3))
  geometry.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
  geometry.setAttribute('corner',new T.Float32BufferAttribute(corners,2))
  geometry.setAttribute('otherView',new T.Float32BufferAttribute(other,3))
  geometry.setAttribute('tileOrigin',new T.Float32BufferAttribute(tiles,2))
  const indices=new Uint32Array(centers.length*6)
  geometry.setIndex(new T.BufferAttribute(indices,1))
  const shader=new T.ShaderMaterial({
    transparent:true,depthWrite:false,side:T.DoubleSide,forceSinglePass:true,
    uniforms:{alpha,atlas:{value:atlas},armDepth:{value:faces.depthTexture}},
    vertexShader:`attribute vec2 corner,tileOrigin;
      attribute vec3 otherView;
      varying vec2 local,tex,tile;
      varying vec3 projected;
      void main(){
        local=corner;tex=uv;projected=otherView;tile=tileOrigin;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
      }`,
    fragmentShader:`uniform sampler2D atlas,armDepth;
      uniform float alpha;
      varying vec2 local,tex,tile;
      varying vec3 projected;
      void main(){
        float r2=dot(local,local);
        if(r2>1. || gl_FragCoord.z>texelFetch(armDepth,ivec2(gl_FragCoord.xy),0).r) discard;
        if(projected.z<=0.) discard;
        vec2 pixel=vec2(80.,60.)+projected.xy/projected.z;
        if(any(lessThan(pixel,vec2(.5))) || any(greaterThan(pixel,vec2(159.5,119.5)))) discard;
        vec3 color=texture2D(atlas,tex).rgb;
        vec3 reference=texture2D(atlas,(tile+pixel)/vec2(textureSize(atlas,0))).rgb;
        float error=length(color-reference);
        float support=1.-smoothstep(.10,.32,error);
        float weight=exp(-2.35*r2)*(1.-smoothstep(.72,1.,r2));
        gl_FragColor=vec4(color,alpha*weight*support);
      }`
  })
  const mesh=new T.Mesh(geometry,shader)
  mesh.name='Wrist image splats'
  const order=centers.map((_,i)=>i),depths=new Float32Array(order.length)
  const last=new T.Vector3(),axis=new T.Vector3()
  mesh.onBeforeRender=(_renderer,_scene,view)=>{
    view.getWorldDirection(axis)
    if(axis.distanceToSquared(last)<1e-8) return
    last.copy(axis)
    centers.forEach((c,i)=>depths[i]=axis.dot(c))
    order.sort((a,b)=>depths[b]-depths[a])
    order.forEach((id,k)=>{
      const i=id*4
      const offset=k*6
      indices[offset]=indices[offset+3]=i
      indices[offset+1]=i+1
      indices[offset+2]=indices[offset+4]=i+2
      indices[offset+5]=i+3
    })
    geometry.index.needsUpdate=true
  }
  geometry.addEventListener('dispose',()=>{atlas.dispose();shader.dispose()})
  return mesh
}
function createSurroundings(){
  const group=new T.Group()
  group.name='Live surroundings'
  scene.add(group)
  group.visible=false
  const show=$('live-map-visibility'), opacity=$('live-map-opacity')
  const landmarks=$('live-map-landmarks'), landmarksControl=$('live-map-landmarks-control')
  const splats=$('splats')
  const alpha={value:1}
  function material(markers,surface=false){
    return new T.ShaderMaterial({
      transparent:true, depthWrite:markers || surface, side:T.DoubleSide, forceSinglePass:true,
      uniforms:{armDepth:{value:faces.depthTexture},alpha,dpr:{value:renderer.getPixelRatio()}},
      defines:markers?{MARKERS:1}:surface?{SAVED_SURFACE:1}:{},
      vertexShader:`
        uniform float dpr;
        attribute vec3 rgb;
        attribute float recent;
        varying vec3 captured;
        varying float current;
        void main(){
          current=recent;
          captured=rgb;
          vec4 view=modelViewMatrix*vec4(position,1.);
          gl_Position=projectionMatrix*view;
          gl_PointSize=dpr*clamp(6./-view.z,9.,16.)*(1.+.16*recent);
        }`,
      fragmentShader:`
        uniform sampler2D armDepth;
        uniform float alpha;
        varying vec3 captured;
        varying float current;
        void main(){
          // The arm's outline pass has the true joint and camera depths.
          if(gl_FragCoord.z>texelFetch(armDepth,ivec2(gl_FragCoord.xy),0).r) discard;
          #ifdef MARKERS
            vec2 p=abs(2.*gl_PointCoord-1.);
            float r=current>.5 ? length(p) : p.x+p.y;
            if(r>1.) discard;
            vec3 rim=current>.5 ? vec3(.02,.31,.27) : vec3(.68,.32,.01);
            vec3 color=r<.55 ? captured : r<.70 ? vec3(1.) : rim;
            gl_FragColor=vec4(color,alpha*(1.-smoothstep(.86,1.,r)));
          #else
            #ifdef SAVED_SURFACE
              gl_FragColor=vec4(captured,alpha*.90);
            #else
              gl_FragColor=vec4(captured,alpha*mix(.25,.51,current));
            #endif
          #endif
        }`
    })
  }
  const dots=material(true), patchMaterial=material(false), surfaceMaterial=material(false,true)
  let snapshot=null, dense=null, recentTime=null, firstView=false
  function display(){
    group.visible=show.checked && !!(snapshot || dense)
    $('fit-surface').hidden=!dense || !show.checked
    opacity.disabled=!show.checked
    alpha.value=Number(opacity.value)/100
    $('live-map-percent').value=opacity.value+'%'
    const images=!!dense?.images?.length && splats.checked
    if(dense?.images){
      const name=dense.survey?'Survey history':recentTime===dense.capture?'Wrist':'Earlier wrist'
      const count=dense.images.reduce((n,scan)=>n+scan.samples.length,0)
      $('live-map-surface').textContent=images?name+' · '+count+' image splats':
        (dense.survey?name:name+' mesh')+' · '+dense.triangles.length+' triangles'
    }
    for(const child of group.children){
      if(child.name==='Wrist image splats') child.visible=images
      else if(child.isMesh && dense?.images) child.visible=!images
    }
    for(const child of group.children) if(child.name==='Sparse landmarks')
      child.visible=!dense || landmarks.checked || (!images && !dense.triangles.length)
    // Frame the first visible batch once. Feedback must not pull the camera
    // away from a manual inspection or change the projection during a drag.
    if(firstView && group.visible && !inspecting && !dragStart) fit()
    else draw()
    if(group.visible) firstView=false
  }
  show.onchange=display
  opacity.oninput=display
  landmarks.onchange=splats.onchange=display
  function replace(data,latest=null,surface=null){
    if(snapshot===data && recentTime===latest && dense===surface) return
    if(!snapshot && !dense) firstView=true
    for(const child of group.children) child.geometry.dispose()
    group.clear()
    snapshot=data
    dense=surface
    recentTime=latest
    $('splat-control').hidden=!surface?.images?.length
    landmarksControl.hidden=!surface
    $('live-map-surface').hidden=!surface
    if(surface){
      const geometry=new T.BufferGeometry()
      geometry.setAttribute('position',new T.Float32BufferAttribute(
        surface.vertices.flatMap(v=>v.xyz.toArray()),3))
      geometry.setAttribute('rgb',new T.Uint8BufferAttribute(
        surface.vertices.flatMap(v=>v.color),3,true))
      geometry.setAttribute('recent',new T.Float32BufferAttribute(
        surface.vertices.map(()=>0),1))
      geometry.setIndex(surface.triangles.flat())
      const mesh=new T.Mesh(geometry,surfaceMaterial)
      mesh.name=surface.survey?'Survey history':surface.wrist?'Live wrist surface':'Estimated historical surface'
      group.add(mesh)
      if(surface.images?.length) group.add(wristSplats(surface.images,alpha))
      if(!surface.wrist) $('live-map-surface').textContent='Estimated surface · '+
        (surface.provisional?'Provisional':surface.historical?'Historical':'Recent')
    }
    if(data){
      const {points,patches}=data
      const vertices=new T.BufferGeometry()
      vertices.setAttribute('position',new T.Float32BufferAttribute(points.flatMap(p=>p.xyz.toArray()),3))
      // The unlit shader writes the camera's sRGB bytes directly to the display.
      vertices.setAttribute('rgb',new T.Uint8BufferAttribute(points.flatMap(p=>p.color),3,true))
      vertices.setAttribute('recent',new T.Float32BufferAttribute(points.map(p=>Number(p.capture===latest)),1))
      if(patches.length && !surface){
        const index=new Map(points.map((point,i)=>[point,i]))
        const triangles=new T.BufferGeometry()
        for(const [key,attribute] of Object.entries(vertices.attributes)) triangles.setAttribute(key,attribute)
        triangles.setIndex(patches.flatMap(face=>face.map(p=>index.get(p))))
        group.add(new T.Mesh(triangles,patchMaterial))
      }
      const cloud=new T.Points(vertices,dots)
      cloud.name='Sparse landmarks'
      cloud.renderOrder=1
      group.add(cloud)
    }
    for(const child of group.children) child.layers.set(mapLayer)
    display()
  }
  function labels(shapes,w,h){
    if(!group.visible) return
    if(dense && !landmarks.checked) return
    snapshot?.objects.forEach((object,i)=>{
      const v=object.group[0].xyz.clone().project(camera)
      if(Math.abs(v.z)>1) return
      const x=(v.x+1)*w/2,y=(1-v.y)*h/2
      shapes.push(`<g opacity="${alpha.value}" transform="translate(${x},${y})" fill="#183f37">
        <path d="M4 -4 L14 -14" stroke="#183f37"/>
        <rect x="6" y="-24" width="20" height="18" rx="5" stroke="white"/>
        <text x="16" y="-11" text-anchor="middle" fill="white">${i+1}</text></g>`)
    })
  }
  return {group,replace,labels}
}


// Local comparisons use the paired Live image and measured encoder pose.
// The B0033 V3 transform and 53.5° lens are nominal. Neither local points
// nor the optional runner snapshot enter pilot requests.
function createLiveMap(){
  const panel=$('live-map-display')
  const work=document.createElement('canvas'), size=160
  work.width=size;work.height=120
  const pixels=work.getContext('2d',{willReadFrequently:true})
  const button=$('live-map-toggle')
  const history=$('live-map-history')
  const status=$('live-map-status'), count=$('live-map-count')
  const waiting='Waiting for fresh paired wrist views'
  let enabled=false, previous=null, lastFresh=0, lastWork=-Infinity, pending=null
  let cloud=sessionCloud(), sceneData=null, pairs=0, matchTime=0, matchedShift=0
  let remoteStamp=0, clearedThrough=0, remote=[], local=null
  let remotePatches=[], remoteGroups=[], savedPort=null, savedSurface=null, savedSignature='', savedPreview=false
  const saved=$('live-map-saved')
  let interrupted=true
  function setStatus(message){
    if(status.textContent!==message) status.textContent=message
    $('live-map-clear').disabled=!sceneData && !previous && !imported.length
  }
  function updateAge(){
    if(!sceneData) return
    const age=Math.max(0,Date.now()-matchTime)
    const historical=interrupted || age>15000 || matchTime>Date.now()
    const label='Last match '+Math.floor(age/1000)+' s ago'+(matchedShift?' · '+matchedShift.toFixed(1)+' mm':'')
    if($('live-map-age').textContent!==label) $('live-map-age').textContent=label
    if(history.hidden===historical){
      history.hidden=!historical
      $('live-map-latest').hidden=historical
      $('live-map-earlier').hidden=!historical && sceneData.points.every(p=>p.capture===matchTime)
      paint()
    }
  }
  function resetPair(message){
    clearTimeout(pending);pending=null
    previous=null;lastFresh=0;lastWork=-Infinity;interrupted=true
    $('live-map-origin').textContent=''
    setStatus(message)
    updateAge()
    paint()
  }
  function noFeed(message='No fresh paired sample'){
    if(pinFrame) clearPin()
    if((enabled || sceneData) && (lastFresh || status.textContent!==message)) resetPair(message)
  }
  function clear(keepPort=false){
    clearPin()
    if(!keepPort){savedPort?.postMessage('close');savedPort?.close();savedPort=null}
    saved.hidden=true
    savedSurface=null;savedSignature='';savedPreview=false
    imported=[];$('history-result').textContent=''
    if(trace) contact.visible=trace.visible=false
    previousCloud=null
    scans=[];imageScans=[];liveMesh=null;survey.checked=false;lastComparison=0
    cloud=sessionCloud();sceneData=null;pairs=0;matchTime=0
    remote=[];remotePatches=[];remoteGroups=[];local=null
    count.textContent=''
    history.hidden=$('live-map-key').hidden=true
    $('live-map-age').textContent=''
    showRecognition(null)
    $('live-map-details').textContent=''
    $('live-map-save').hidden=true
    resetPair(enabled?waiting:'Off')
  }
  function activate(show){
    panel.hidden=!show
    if(!show){stopScan();enabled=false;button.setAttribute('aria-pressed','false');button.textContent='Start map';clear();remoteStamp=0}
    else {
      if(physical && !agent && !enabled) start(true)
      if(scene_v1) readScene(epoch)
      if(physical && peer && window.opener && location.origin==='https://skydive.northstar-bench.workers.dev'){
        requestHistory(epoch)
      }
    }
    updateScan()
  }
  function start(active){
    if(!active) stopScan()
    enabled=active
    if(!enabled) clearPin()
    button.setAttribute('aria-pressed',String(enabled))
    button.textContent=enabled?'Stop map':'Start map'
    resetPair(enabled?waiting:sceneData?'Mapping stopped · Previous estimates retained':'Off')
    updateScan()
  }
  button.onclick=()=>start(!enabled)
  $('live-map-clear').onclick=()=>{
    clearedThrough=Date.now()
    clear()
  }
  $('live-map-save').onclick=()=>{
    if(!sceneData) return
    const data=mapSnapshot(p.arm_id,matchTime,sceneData)
    const url=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}))
    const link=document.createElement('a')
    link.href=url;link.download='skydive-map-'+matchTime+'.json';link.click()
    setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  function setReference(current){
    previous=current
    shift(0)
  }
  function shift(mm){
    const time=new Date(previous.capture).toISOString().slice(11,23)
    $('live-map-origin').textContent='Reference '+time+' UTC · '+(Math.floor(mm*10)/10).toFixed(1)+' / 12 mm'
  }
  function accept(batch,current,mm){
    local=cloud.merge(batch)
    pairs++;matchTime=current.capture;matchedShift=mm;interrupted=false
    setReference(current)
    present('Matched views · Waiting for another angle')
  }
  function present(message){
    const cells=new Map()
    for(const point of remote) cells.set(point.xyz.toArray().map(v=>Math.round(v*200)).join(','),point)
    for(const point of local?.points || []) cells.delete(point.xyz.toArray().map(v=>Math.round(v*200)).join(','))
    const base=local || {points:[],patches:[],objects:[]}
    const extra=[...cells.values()].slice(0,4096-base.points.length), kept=new Set(extra)
    // References to hidden, replaced or cleared points invalidate a face.
    sceneData={points:base.points.concat(extra),
      patches:base.patches.concat(remotePatches.filter(p=>p.every(v=>kept.has(v)))).slice(0,4096),
      objects:base.objects.concat(remoteGroups.filter(o=>o.group.every(v=>kept.has(v)))).slice(0,12)}
    const {points,patches,objects}=sceneData
    count.textContent=(savedSurface?savedSurface.triangles.length+' surface '+
      (savedSurface.triangles.length===1?'triangle':'triangles')+' · ':'')+
      points.length+(points.length===1?' point':' points')+
      (pairs?' · '+pairs+(pairs===1?' pair':' pairs'):' · Astra')
    $('live-map-key').hidden=$('live-map-latest').hidden=false
    $('live-map-save').hidden=!points.length
    $('live-map-earlier').hidden=points.every(p=>p.capture===matchTime)
    history.hidden=true
    $('live-map-details').textContent=(savedSurface || liveMesh?'Colored surface · ':
      patches.length+' estimated patches · ')+
      (objects.length?'Possible groups · '+objects.map((o,i)=>(i+1)+' '+o.kind).join(', '):'Object identities unknown')
    setStatus(message)
    updateAge();paint()
  }
  function showRecognition(result){
    const label=$('live-map-recognition')
    const {status,environment,confidence}=result || {}
    const valid=['recognized','distinct','learning','inconclusive'].includes(status) &&
      (environment===null || typeof environment==='string' && /^[0-9a-f]{16}$/.test(environment)) &&
      Number.isFinite(confidence) && confidence>=0 && confidence<=1
    label.hidden=!valid
    label.textContent=valid?'Last environment check'+(environment?' · '+environment.slice(0,8):'')+
      ' · '+status+' · '+Math.round(confidence*100)+'% visual confidence':''
  }
  // Only a companion that opened this authenticated Live tab receives the
  // reply port. No website credentials, photos or telemetry leave this page.
  function requestHistory(token){
    const {port1,port2}=new MessageChannel()
    savedPort?.postMessage('close');savedPort?.close()
    savedPort=port1
    port1.onmessage=({data})=>{
      if(token!==epoch || panel.hidden || savedPort!==port1) return
      if(data?.sync==='busy') return
      if(data?.status==='saved' && data.scene){
        const signature=JSON.stringify(data.scene)
        if(signature!==savedSignature || savedPreview!==!!data.preview){
          const accepted=scene_v1 ? applySavedSurface(data.scene,token,!!data.preview) :
            applyScene(data.scene,token,true,true,!!data.preview)
          if(accepted){savedSignature=signature;savedPreview=!!data.preview}
          else {saved.textContent='Saved map unavailable';saved.hidden=false;return}
        }
        saved.textContent=(data.preview?'Provisional scan':'Saved scan')+' · '+
          new Date(data.scene.capture_ms).toISOString().slice(0,19).replace('T',' ')+' UTC'+
          (data.sync==='offline'?' · Offline copy':'')
      }else{
        if(data?.status==='empty' || data?.status==='ambiguous'){
          savedSignature='';savedPreview=false
          savedSurface=null
          if(scene_v1){
            if(remote.length || local) present(status.textContent)
            else clear(true)
          }
          else if(local) {remote=[];remotePatches=[];remoteGroups=[];remoteStamp=0;present(status.textContent)}
          else {remoteStamp=0;clear(true)}
        }
        saved.textContent=data?.status==='empty'?'No saved scan':
          data?.status==='ambiguous'?'Saved environment uncertain':'Saved map unavailable'
      }
      saved.hidden=false
    }
    window.opener.postMessage('skydive.saved-scene.v1','http://127.0.0.1:8781',[port2])
  }
  // These triangles are visual history. They never enter mapSnapshot, sparse
  // recognition, hazard checks or control messages.
  function parseSavedSurface(value,capture,historical=true){
    if(value==null) return null
    if(typeof value!=='object' || Array.isArray(value) ||
      Object.keys(value).sort().join(',')!=='triangles,vertices' ||
      !Array.isArray(value.vertices) || value.vertices.length<3 || value.vertices.length>8192 ||
      !Array.isArray(value.triangles) || value.triangles.length<1 || value.triangles.length>14500) return false
    const vertices=value.vertices
    if(!vertices.every(v=>Array.isArray(v) && v.length===7 &&
      v.slice(0,3).every(x=>Number.isInteger(x) && Math.abs(x)<=3000) &&
      v.slice(3,6).every(x=>Number.isInteger(x) && x>=0 && x<=255) &&
      Number.isSafeInteger(v[6]) && v[6]>=1_000_000_000_000 && v[6]<=capture)) return false
    if(!value.triangles.every(face=>Array.isArray(face) && face.length===3 &&
      face.every(i=>Number.isInteger(i) && i>=0 && i<vertices.length) &&
      new Set(face).size===3 &&
      face.every(i=>vertices[i][6]===vertices[face[0]][6]) &&
      new T.Vector3(...vertices[face[1]].slice(0,3)).sub(new T.Vector3(...vertices[face[0]].slice(0,3)))
        .cross(new T.Vector3(...vertices[face[2]].slice(0,3))
          .sub(new T.Vector3(...vertices[face[0]].slice(0,3)))).lengthSq()>0)) return false
    return {vertices:vertices.map(v=>({xyz:new T.Vector3(...v.slice(0,3)).multiplyScalar(.001),
      color:v.slice(3,6),capture:v[6]})),triangles:value.triangles,historical}
  }
  function applySavedSurface(data,token,preview=false){
    if(token!==epoch || panel.hidden || data?.device_id!==p.arm_id ||
      data.frame!=='nominal_arm_base_mm' || !Number.isSafeInteger(data.capture_ms) ||
      data.capture_ms<=clearedThrough || data.capture_ms>Date.now()) return false
    const parsed=parseSavedSurface(data.surface,data.capture_ms)
    if(parsed===false) return false
    savedSurface=parsed
    if(savedSurface) savedSurface.provisional=preview
    if(!savedSurface && !remote.length && !local){
      clear(true)
    }else if(!sceneData && savedSurface){
      matchTime=data.capture_ms;interrupted=true
      present('Astra map · Historical surface')
    }else present(status.textContent)
    return true
  }
  function applyScene(data,token,historical=false,allowEqual=false,preview=false){
    if(token!==epoch || panel.hidden || !data || data.device_id!==p.arm_id ||
      data.frame!=='nominal_arm_base_mm' || !Number.isSafeInteger(data.capture_ms) ||
      data.capture_ms<=clearedThrough ||
      (data.capture_ms<remoteStamp && !(historical && savedPreview && !preview)) ||
      (!allowEqual && data.capture_ms===remoteStamp) || data.capture_ms>Date.now() ||
      !Array.isArray(data.points) || data.points.length>4096) return
    const rows=data.points
    if(!rows.every(r=>Array.isArray(r) && r.length===7 &&
      r.slice(0,3).every(x=>Number.isFinite(x) && Math.abs(x)<=3000) &&
      r.slice(3,6).every(x=>Number.isInteger(x) && x>=0 && x<=255) &&
      Number.isSafeInteger(r[6]) && r[6]>0 && r[6]<=data.capture_ms)) return
    const parsed=historical?parseSavedSurface(data.surface,data.capture_ms):null
    if(parsed===false) return
    if(historical){
      savedSurface=parsed
      if(savedSurface) savedSurface.provisional=preview
    }
    else if(data.surface!==undefined){
      const liveSurface=parseSavedSurface(data.surface,data.capture_ms,false)
      if(liveSurface===false) return
      savedSurface=liveSurface
    }
    remoteStamp=data.capture_ms
    const observed=rows.map(r=>({
      xyz:new T.Vector3(...r.slice(0,3)).multiplyScalar(.001),color:r.slice(3,6),capture:r[6]}))
    remote=observed.filter(p=>p.capture>clearedThrough)
    const supported=(indices,min,max)=>Array.isArray(indices) && indices.length>=min && indices.length<=max &&
      indices.every(i=>Number.isInteger(i) && observed[i] && observed[i].capture===observed[indices[0]].capture) &&
      new Set(indices).size===indices.length
    const lookup=i=>observed[i]
    remotePatches=Array.isArray(data.patches)?data.patches.slice(0,4096)
      .filter(indices=>supported(indices,3,3)).map(indices=>indices.map(lookup)):[]
    remoteGroups=Array.isArray(data.objects)?data.objects.slice(0,12)
      .filter(o=>['neutral','dark','mixed','red','green','blue','yellow'].includes(o?.kind) &&
        supported(o.indices,4,160)).map(o=>({kind:o.kind,group:o.indices.map(lookup)})):[]
    if(!remote.length && !local && !savedSurface && sceneData) clear(true)
    showRecognition(remoteStamp>clearedThrough ? data.recognition : null)
    if(!remote.length && !local && !savedSurface) return
    const latest=Math.max(0,...remote.map(p=>p.capture))
    if(!local || latest>matchTime){
      matchTime=latest || data.capture_ms;matchedShift=0
      interrupted=historical || !lastFresh || latest!==remoteStamp
    }
    if(!enabled && !historical) $('live-map-origin').textContent='Astra task map · Automatic updates'
    present(enabled || historical?status.textContent:'Astra map · Nominal base frame')
    return true
  }
  // Astra owns this snapshot even if no browser is open. Read only on a
  // capable Live portal. A new snapshot replaces removed or disputed points.
  async function readScene(token){
    if(token!==epoch || panel.hidden) return
    try{
      const reply=await fetch('/astra/scene',{cache:'no-store',signal:AbortSignal.timeout(1800)})
      if(!reply.ok) return
      const data=await reply.json()
      applyScene(data,token)
    }catch{
      if(token===epoch && remote.length){interrupted=true;updateAge()}
    }finally{
      if(token===epoch && !panel.hidden) setTimeout(()=>readScene(token),1500)
    }
  }
  function measured(sample){
    if(!sample) return false
    const counts=sample?.row?.[0]
    return (sample?.id==null || sample.id===p.arm_id) && Number.isFinite(sample.capture) && Number.isFinite(sample.ms) &&
      Math.abs(sample.capture-sample.ms)<=250 && fresh(sample) && Array.isArray(counts) &&
      counts.length===names.length && counts.every((v,i)=>Number.isInteger(v) &&
        v>=p.saved[names[i]].range_min && v<=p.saved[names[i]].range_max)
  }
  function cameraPose(tiltDegrees=25){
    gripper.updateWorldMatrix(true,false)
    const origin=gripper.localToWorld(new T.Vector3(.0025,.065745,-.003732))
    const q=gripper.getWorldQuaternion(new T.Quaternion()), tilt=tiltDegrees*Math.PI/180
    const right=new T.Vector3(1,0,0).applyQuaternion(q)
    const down=new T.Vector3(0,-Math.cos(tilt),Math.sin(tilt)).applyQuaternion(q)
    const forward=new T.Vector3(0,-Math.sin(tilt),-Math.cos(tilt)).applyQuaternion(q)
    return {origin,right,down,forward}
  }
  $('fit-surface').onclick=()=>{
    const surface=visibleSurface()
    if(agent || !surface || !surroundings.group.visible) return
    const box=new T.Box3()
    if(surface.images){
      for(const scan of surface.images) for(const sample of scan.samples) box.expandByPoint(sample.xyz)
    }else for(const vertex of surface.vertices) box.expandByPoint(vertex.xyz)
    if(box.isEmpty()) return
    const wrist=cameraPose()
    inspecting=true
    box.getCenter(controls.target)
    const distance=box.getSize(new T.Vector3()).length()*.98/Math.min(camera.aspect,1)
    // Look just above the jaws once. The scan never follows the wrist.
    camera.up.copy(wrist.down).negate()
    const direction=wrist.forward.clone().negate().addScaledVector(camera.up,.45).normalize()
    camera.position.copy(controls.target).addScaledVector(direction,distance)
    camera.far=Math.max(8,distance*2)
    pen.uniforms.clip.value.y=camera.far
    camera.updateProjectionMatrix()
    controls.update()
    draw()
  }
  function features(rgba,gray=new Uint8Array(size*120)){
    const candidates=[]
    for(let i=0;i<gray.length;i++) gray[i]=Math.round((rgba[4*i]*3+rgba[4*i+1]*6+rgba[4*i+2])/10)
    // A sparse corner score favors texture that can be identified in both
    // frames; flat and one-directional edges provide no reliable match.
    // Slow scans often shift a feature by an odd number of pixels. Sample
    // both parities on the small image, retaining the same 160-feature cap.
    for(let y=5;y<115;y++) for(let x=5;x<155;x++){
      const i=y*size+x, dx=Math.abs(gray[i-2]-gray[i+2]),dy=Math.abs(gray[i-2*size]-gray[i+2*size])
      const cross=Math.abs(gray[i-2*size-2]-gray[i+2*size+2])
      const score=Math.min(dx+cross,dy+cross)
      if(score>20) candidates.push({x,y,score})
    }
    candidates.sort((a,b)=>b.score-a.score)
    const chosen=[]
    for(const point of candidates){
      if(chosen.length===160) break
      if(chosen.some(q=>Math.abs(q.x-point.x)<6 && Math.abs(q.y-point.y)<6)) continue
      point.patch=[]
      let sum=0
      for(let dy=-2;dy<=2;dy++) for(let dx=-2;dx<=2;dx++){const v=gray[(point.y+dy)*size+point.x+dx];point.patch.push(v);sum+=v}
      point.patch=point.patch.map(v=>v-sum/25)
      point.color=[rgba[4*(point.y*size+point.x)],rgba[4*(point.y*size+point.x)+1],rgba[4*(point.y*size+point.x)+2]]
      chosen.push(point)
    }
    return chosen
  }
  function distance(a,b){let value=0;for(let i=0;i<25;i++){const d=a.patch[i]-b.patch[i];value+=d*d}return value/25}
  function matches(a,b){
    const candidates=[]
    for(const one of a){
      let first=Infinity,second=Infinity,choice=null
      for(const two of b){
        const d=distance(one,two)
        if(d<first){second=first;first=d;choice=two}else if(d<second) second=d
      }
      if(first<900 && first<second*.65) candidates.push({one,two:choice,cost:first})
    }
    candidates.sort((a,b)=>a.cost-b.cost)
    const used=new Set()
    return candidates.filter(match=>{if(used.has(match.two)) return false;used.add(match.two);return true})
  }
  const focal=size/(2*Math.tan(53.5*Math.PI/360))
  function ray(cam,feature){
    const scale=cam.pinFocal ?? focal
    return cam.right.clone().multiplyScalar((feature.x-(size-1)/2)/scale)
      .addScaledVector(cam.down,(feature.y-59.5)/scale).add(cam.forward).normalize()
  }
  function triangulate(a,b,one,two){
    const u=ray(a,one),v=ray(b,two),baseline=b.origin.clone().sub(a.origin)
    const dot=u.dot(v),den=1-dot*dot
    if(den<.0007) return null // less than ~1.5° intersection angle
    const bu=baseline.dot(u),bv=baseline.dot(v)
    const ta=(bu-dot*bv)/den,tb=(dot*bu-bv)/den
    if(ta<.07 || tb<.07 || ta>2 || tb>2) return null
    const pa=a.origin.clone().addScaledVector(u,ta),pb=b.origin.clone().addScaledVector(v,tb)
    const gap=pa.distanceTo(pb)
    if(gap>.012 || gap>Math.min(ta,tb)*.035) return null
    const xyz=pa.add(pb).multiplyScalar(.5)
    for(const [cam,pixel] of [[a,one],[b,two]]){
      const delta=xyz.clone().sub(cam.origin),depth=delta.dot(cam.forward)
      if(depth<=0) return null
      const scale=cam.pinFocal ?? focal
      const x=(size-1)/2+scale*delta.dot(cam.right)/depth
      const y=59.5+scale*delta.dot(cam.down)/depth
      if(Math.hypot(x-pixel.x,y-pixel.y)>2.5) return null
    }
    return xyz
  }
  // Seed local stereo from verified matches. Sample both images independently
  // and require a unique, reversible match before projecting around a triangulated seed.
  // No depth or edge is borrowed from another frame pair.
  function wristSurface(a,b,seeds){
    const grid=new Map(), tried=new Set(), vertices=[], triangles=[]
    const step=3, inside=(x,y)=>x>=2 && x<size-2 && y>=2 && y<118
    function find(src,dst,x,y,tx,ty){
      let best=Infinity,next=Infinity,hit
      for(let j=ty-2;j<=ty+2;j++) for(let i=tx-2;i<=tx+2;i++){
        if(!inside(i,j)) continue
        let sum=0,sq=0
        for(let v=-2;v<=2;v++) for(let u=-2;u<=2;u++){
          const d=src[(y+v)*size+x+u]-dst[(j+v)*size+i+u]
          sum+=d;sq+=d*d
        }
        const cost=sq-sum*sum/25
        if(cost<best){next=best;best=cost;hit={x:i,y:j}}
        else if(cost<next) next=cost
      }
      return best<25*225 && best<next*.72 ? hit : null
    }
    if(a.cam.origin.distanceToSquared(b.cam.origin)<.012**2) return {vertices,triangles}
    for(const seed of seeds){
      const {u,v,one}=seed
      for(let y=Math.ceil((v-9)/step)*step;y<=v+9;y+=step)
        for(let x=Math.ceil((u-9)/step)*step;x<=u+9;x+=step){
          const key=y*size+x
          if(!inside(x,y) || tried.has(key) || tried.size>=1800) continue
          tried.add(key)
          const first=find(b.gray,a.gray,x,y,one.x+x-u,one.y+y-v)
          if(!first || Math.hypot(first.x-x,first.y-y)<2) continue
          const back=find(a.gray,b.gray,first.x,first.y,x,y)
          if(!back || back.x!==x || back.y!==y) continue
          // At a short baseline a single pixel of disparity can mean several
          // centimetres of depth noise. Fit a small front-facing patch at the
          // seed depth only where the other view supports that projection.
          const direction=ray(b.cam,back),depth=seed.depth
          const xyz=b.cam.origin.clone().addScaledVector(direction,depth/direction.dot(b.cam.forward))
          if(xyz.distanceToSquared(seed.xyz)>.032**2) continue
          const delta=xyz.clone().sub(a.cam.origin),z=delta.dot(a.cam.forward)
          if(z<=0 || Math.hypot(79.5+focal*delta.dot(a.cam.right)/z-first.x,
            59.5+focal*delta.dot(a.cam.down)/z-first.y)>1.35) continue
          grid.set(key,vertices.length)
          vertices.push({xyz,depth,u:x,v:y,color:Array.from(b.rgb.subarray(4*key,4*key+3)),capture:b.capture})
        }
    }
    function face(i,j,k){
      if(i==null || j==null || k==null) return
      const p=vertices[i],q=vertices[j],r=vertices[k]
      if(Math.max(p.depth,q.depth,r.depth)-Math.min(p.depth,q.depth,r.depth)>.012) return
      if(Math.max(p.xyz.distanceToSquared(q.xyz),p.xyz.distanceToSquared(r.xyz),
          q.xyz.distanceToSquared(r.xyz))>.021**2) return
      triangles.push([i,j,k])
    }
    for(const [key,i] of grid){
      const j=grid.get(key+step),k=grid.get(key+step*size),l=grid.get(key+step*size+step)
      if(j!=null && k!=null){face(i,j,k);face(j,l,k)}
      else {face(i,j,l);face(i,l,k)}
    }
    return {vertices,triangles}
  }
  // A rolling display cache only. Keep the sparse export and saved maps independent.
  const survey=$('survey')
  let obstacles=[],imported=[],scans=[],imageScans=[], liveMesh=null, lastComparison=0
  const file=$('history-file')
  $('load-history').onclick=()=>file.click()
  file.onchange=async()=>{
    const item=file.files[0], token=epoch
    file.value=''
    if(!item) return
    try{
      if(item.size>2000000) throw Error()
      const data=JSON.parse(await item.text())
      if(token!==epoch || panel.hidden) return
      if(data.schema!=='skydive-map-v1' || data.device_id!==p.arm_id ||
        data.frame!=='nominal_arm_base_mm' || data.motion_permitted!==false ||
        !Number.isSafeInteger(data.capture_ms) || data.capture_ms>Date.now() ||
        !Array.isArray(data.points) || !data.points.length || data.points.length>4096 ||
        !data.points.every(r=>Array.isArray(r) && r.length===4 &&
          r.slice(0,3).every(x=>Number.isFinite(x) && Math.abs(x)<=3000) &&
          Number.isSafeInteger(r[3]) && r[3]>0 && r[3]<=data.capture_ms)) throw Error()
      imported=data.points.map(r=>new T.Vector3(...r.slice(0,3)).multiplyScalar(.001))
      $('history-result').textContent=imported.length+' prior points · path only'
      paint()
      buttons()
    }catch{$('history-result').textContent='History rejected'}
  }
  function refreshSurface(batch){
    if(batch.capture<lastComparison){scans=[];imageScans=[]}
    lastComparison=batch.capture
    // Independent retention: image-only observations must never evict
    // triangle batches used in the existing mount clearance estimate.
    if(batch.triangles.length) scans.push({vertices:batch.vertices,triangles:batch.triangles,capture:batch.capture})
    imageScans.push(batch)
    if(imageScans.length>64) imageScans.shift()
    let faces=scans.reduce((n,s)=>n+s.triangles.length,0)
    while(scans.length>1 && (scans.length>64 || faces>12000)) faces-=scans.shift().triangles.length
    buildSurface()
  }
  function buildSurface(){
    const recent=list=>survey.checked?list:list.slice(-8).filter(s=>lastComparison-s.capture<15000)
    const selected=recent(scans)
    const vertices=[],triangles=[]
    for(const scan of selected){
      const offset=vertices.length
      for(const face of scan.triangles) triangles.push(face.map(i=>offset+i))
      vertices.push(...scan.vertices)
    }
    let budget=24000
    const images=[]
    for(const scan of recent(imageScans).slice().reverse()){
      if(scan.samples.length>budget) break
      budget-=scan.samples.length
      images.unshift(scan)
    }
    liveMesh=images.length?{vertices,triangles,images,wrist:true,survey:survey.checked,capture:images.at(-1).capture}:null
  }
  const archive=$('map-archive')
  function visibleSurface(){
    return liveMesh && !archive.checked ? liveMesh : savedSurface || liveMesh
  }
  survey.onchange=()=>{archive.checked=false;buildSurface();paint()}
  archive.onchange=()=>{
    if(archive.checked){survey.checked=false;buildSurface()}
    paint()
  }
  function paint(){
    const cells=new Map()
    function include(xyz){
      cells.set(xyz.toArray().map(v=>Math.round(v*200)).join(','),xyz)
    }
    imported.forEach(include)
    for(const pt of sceneData?.points || []) include(pt.xyz)
    for(const scan of scans) for(const vertex of scan.vertices) include(vertex.xyz)
    for(const vertex of savedSurface?.vertices || []) include(vertex.xyz)
    obstacles=[...cells.values()]
    if(imported.length) $('live-map-clear').disabled=false
    $('survey-control').hidden=!imageScans.length
    $('map-archive-control').hidden=!(imageScans.length && savedSurface)
    if(!savedSurface) archive.checked=false
    if(!agent) surroundings.replace(sceneData,sceneData && history.hidden?matchTime:null,visibleSurface())
  }
  // A hand-picked landmark uses the same paired poses and ray checks as the cloud.
  // Keep it local and separate from automatic matches and pilot commands.
  const dot=$('pin-dot'), note=$('pin-note'), resetPin=$('pin-reset')
  let pinFrame=null, anchor=null, estimate=null
  function clearPin(){
    pinFrame=anchor=estimate=null
    dot.hidden=resetPin.hidden=true
    note.textContent=''
  }
  resetPin.onclick=clearPin
  function imageBox(image){
    const width=Math.min(image.clientWidth,image.clientHeight*4/3)
    return {width,left:(image.clientWidth-width)/2,top:(image.clientHeight-width*.75)/2}
  }
  // Provisional bench fit from paired wrist views (ledger, 2026-12-26).
  // Keep imported scans and automatic matching on their original projection.
  function pinCamera(){
    if(p.arm_id!=='so101-bench-01') return cameraPose()
    const cam=cameraPose(32.85)
    cam.pinFocal=size*433/535
    return cam
  }
  function projectPin(cam,image){
    const scale=cam.pinFocal ?? focal
    const v=estimate.clone().sub(cam.origin), z=v.dot(cam.forward)
    const u=.5+scale*v.dot(cam.right)/(size*z), y=.375+scale*v.dot(cam.down)/(size*z)
    dot.hidden=!(z>0 && u>=0 && u<=1 && y>=0 && y<=.75)
    if(!dot.hidden){
      const box=imageBox(image)
      dot.style.left=box.left+box.width*u+'px'
      dot.style.top=box.top+box.width*y+'px'
    }
  }
  $('monitor').addEventListener('pointerdown',event=>{
    if(event.button!==0 || !enabled || panel.hidden || !pinFrame) return
    const {sample,cam,image}=pinFrame
    if(image!==$('photo') || !measured(sample) || sample.state!=='Holding') return
    const rect=image.getBoundingClientRect(), box=imageBox(image)
    const u=(event.clientX-rect.left-box.left)/box.width
    const v=(event.clientY-rect.top-box.top)/box.width
    if(!(u>=0 && u<=1 && v>=0 && v<=.75)) return
    const pixel={x:u*size-.5,y:v*size-.5}
    resetPin.hidden=false
    if(!anchor){
      anchor={cam,pixel}
      note.textContent='Pinned '+Math.round(u*100)+'%, '+Math.round(v*100/.75)+'% · Move 12+ mm and tap same point'
      return
    }
    if(estimate){
      const offset=estimate.clone().sub(cam.origin)
      const error=offset.cross(ray(cam,pixel)).length()*1000
      note.textContent='Pin · '+error.toFixed(1)+' mm from sightline · Clear if shifted'
      return
    }
    if(cam.origin.distanceTo(anchor.cam.origin)<.012){
      note.textContent='Too close · Move camera 12+ mm'
      return
    }
    estimate=triangulate(anchor.cam,cam,anchor.pixel,pixel)
    if(estimate && p.arm_id==='so101-bench-01' && estimate.z<0){
      estimate=null
      note.textContent='Below bench · Clear pin and recheck for movement'
      return
    }
    if(!estimate){note.textContent='Views disagree · Recheck point or clear pin';return}
    note.textContent=(cam.pinFocal?'Bench fit · XYZ ≈ ':'Base XYZ ≈ ')+estimate.toArray().map(x=>Math.round(x*1000)).join(' / ')+' mm · Tap to check'
    projectPin(cam,image)
  })
  function offer(sample,image){
    if(panel.hidden || (!enabled && !remote.length)) return
    if(!measured(sample) || !image?.naturalWidth || image.naturalWidth*3!==image.naturalHeight*4){
      noFeed('Invalid or stale paired image and pose');return
    }
    if(lastFresh && sample.capture-lastFresh>=2000) resetPair(waiting)
    if(sample.capture<lastFresh) return
    if(enabled && physical){
      pinFrame={sample,image:$('photo'),cam:pinCamera()}
      if(estimate) projectPin(pinFrame.cam,image)
      else if(!anchor) note.textContent='Tap a stationary landmark to pin'
    }
    lastFresh=sample.capture
    updateAge()
    if(!enabled || pending!==null || performance.now()-lastWork<160) return
    if(previous && sample.capture<=previous.capture) return
    // Keep the measured transform paired to this image across the async turn.
    lastWork=performance.now()
    const cam=cameraPose()
    pending=setTimeout(()=>{
      pending=null
      if(!fresh(sample)){noFeed();return}
      try{
        pixels.drawImage(image,0,0,size,120)
        const rgb=pixels.getImageData(0,0,size,120).data, gray=new Uint8Array(size*120)
        const current={capture:sample.capture,cam,rgb,gray,features:features(rgb,gray)}
        if(!previous){
          setReference(current)
          setStatus('Reference captured · Waiting for another angle')
          return
        }
        const baseline=previous.cam.origin.distanceTo(current.cam.origin)
        const elapsed=current.capture-previous.capture
        if(baseline>.25 || elapsed>12000){
          setReference(current)
          setStatus('Reference replaced · Previous views too far apart')
          return
        }
        shift(baseline*1000)
        if(baseline<.012){
          // Avoid losing the start of a small movement to a reference refresh.
          if(baseline<.00001 && elapsed>3000) setReference(current)
          setStatus('Waiting for another angle')
          return
        }
        const estimates=[]
        for(const match of matches(previous.features,current.features)){
          if(Math.hypot(match.one.x-match.two.x,match.one.y-match.two.y)<2) continue
          const xyz=triangulate(previous.cam,current.cam,match.one,match.two)
          if(xyz) estimates.push({xyz,one:match.one,color:match.two.color,capture:sample.capture,
            u:match.two.x,v:match.two.y,depth:xyz.clone().sub(cam.origin).dot(cam.forward)})
        }
        if(estimates.length<8){setStatus('Insufficient matched 3D detail');return}
        const cells=new Set(estimates.map(point=>{
          const v=point.xyz.clone().sub(current.cam.origin)
          return Math.floor(v.dot(current.cam.right)*10)+','+Math.floor(v.dot(current.cam.down)*10)
        }))
        if(cells.size<3){setStatus('Detail too concentrated');return}
        if(agent){accept(estimates,current,baseline*1000);return}
        const mesh=wristSurface(previous,current,estimates)
        for(const point of estimates) delete point.one
        // Sparse matches retain texture even if no triangle survives.
        const samples=mesh.vertices.concat(estimates)
        refreshSurface({...mesh,samples,rgb,cam,prior:{cam:previous.cam,rgb:previous.rgb},capture:current.capture})
        accept(estimates,current,baseline*1000)
      }catch{noFeed('Image comparison unavailable')}
    },0)
  }
  return {paint,offer,activate,noFeed,obstacles:()=>obstacles,active:()=>enabled && !panel.hidden,paired:measured,
    stale(){if(lastFresh && Date.now()-lastFresh>=2000) noFeed();else updateAge()}}
}
const liveMap=createLiveMap()
// Sweep conservative, wrist-local part bounds without disturbing measured joints.
function cameraSweep(start,end,frameAt,boxes,points){
  const travel=start.reduce((n,x,i)=>n+Math.abs(x-end[i]),0)
  const steps=Math.ceil(travel/1.5)
  const path=[],inverse=new T.Matrix4(),local=new T.Vector3(),nearest=new T.Vector3()
  let hit=null,best=.10
  for(let i=0;i<=steps;i++){
    const t=steps?i/steps:0
    const frame=frameAt(start.map((x,j)=>x+(end[j]-x)*t))
    const eye=new T.Vector3(.0025,.065745,-.003732).applyMatrix4(frame)
    path.push(eye)
    inverse.copy(frame).invert()
    for(const point of points){
      if(point.distanceToSquared(eye)>.25**2) continue
      local.copy(point).applyMatrix4(inverse)
      for(const {box,name} of boxes){
        box.clampPoint(local,nearest)
        const gap=nearest.distanceTo(local)
        if(gap<best){
          best=gap
          hit={gap,name,t,point,near:nearest.clone().applyMatrix4(frame)}
        }
      }
    }
  }
  return {path,hit}
}
// B0033 V3 local bounds in 0.01 mm, checked against every packed vertex in check-sequence.
const kitBoxes=[["V3 mount", [-1500, 2200, -2805], [2000, 8969, 1454]], ["Fasteners", [-1060, 1800, -2605], [1560, 8118, 1531]], ["B0033 board and lens", [-1000, 6061, -596], [1500, 8278, 509]]].map(([name,min,max])=>{
  const corner=v=>new T.Vector3(...v.map(x=>Math.fround(x/100000)))
  return {name,box:new T.Box3(corner(min),corner(max))}
})
function kitFrame(angles){
  const frame=new T.Matrix4(),rotation=new T.Matrix4()
  joints[0][0].parent.updateWorldMatrix(true,false)
  frame.copy(joints[0][0].parent.matrixWorld)
  angles.forEach((angle,i)=>{
    const [joint,neutral]=joints[i]
    frame.multiply(rotation.makeRotationFromQuaternion(neutral).setPosition(joint.position))
    frame.multiply(rotation.makeRotationZ(T.MathUtils.degToRad(angle)))
  })
  return frame
}
let previousPath='',previousCloud=null,routePoses=null
function previewKit(){
  const output=$('camera-path'),points=liveMap.obstacles()
  const valid=last?.pilot && fresh(last) && liveMap.paired(last) && last.row?.[0]?.length===6 && last.row?.[1]?.length===6
  const delta=offsets.map(input=>Number(input.value))
  const staged=!!routePoses || delta.some(Boolean)
  const key=valid && routePoses ? routePoses : valid && offsets.every(i=>i.disabled || i.validity.valid)?
    [last.row[0],last.row[1],delta,last.state].join('|'):''
  if(previousPath===key && previousCloud===points) return
  previousPath=key;previousCloud=points
  if(trace) trace.visible=contact.visible=false
  output.style.color=''
  output.hidden=!last?.pilot
  if(!key){
    output.textContent='Arducam · Path unavailable'
    return
  }
  const from=last.row[0], to=last.row[1].map((v,i)=>delta[i]?v+delta[i]:from[i])
  const poses=routePoses || [from,to]
  const path=[]
  let hit=null
  for(let i=1;i<poses.length;i++){
    const sweep=cameraSweep(degreesFromCounts(poses[i-1]).slice(0,5),
      degreesFromCounts(poses[i]).slice(0,5),kitFrame,kitBoxes,points)
    for(const point of sweep.path) path.push(point)
    if(sweep.hit && (!hit || sweep.hit.gap<hit.gap)) hit={...sweep.hit,move:i}
  }
  const color=hit?.gap<=.02?0xb52727:0xa76919
  if(!agent && staged && path.length>1){
    trace.geometry.dispose()
    trace.geometry=new T.BufferGeometry().setFromPoints(path)
    trace.material.color.setHex(color)
    trace.visible=true
  }
  if(hit && !agent){
    contact.position.copy(hit.point)
    contact.material.color.setHex(color)
    contact.visible=true
  }
  if(hit?.gap<=.02) output.style.color='#b52727'
  const position=path.at(-1).toArray().map(x=>Math.round(x*1000)).join('/')
  const label=routePoses?'sequence ('+(poses.length-1)+')':staged?'plan':'now'
  output.textContent='Arducam '+label+' '+position+' mm'+' · '+(hit?
    hit.name+' '+(hit.gap===0?'possible overlap':'≈ '+Math.round(hit.gap*1000)+' mm')+
    (routePoses?' · Move '+hit.move:'')+
    (staged?' at '+Math.round(hit.t*100)+'%':''):points.length?'No nearby samples':'Unmapped')+' · Gaps unknown'
}

let sentGeneration='', pilotSession='', watching=false
let scanGeneration='', scanStopRequested=false
function scanning(){return !!scanGeneration || !!last?.slow_scan?.active}
function stopScan(){
  if(!scanGeneration || scanStopRequested) return
  scanStopRequested=true
  requestStop('Automatic scan stop').catch(()=>{$('receipt').textContent='Stop unconfirmed · check local controller'})
  updateScan()
}
function updateScan(){
  const support=last?.slow_scan?.version===1 && last.slow_scan.limit_counts===64 &&
    typeof last.slow_scan.active==='boolean'
  const paired=liveMap.paired(last) && last.id===p.arm_id && Math.abs(last.ms-last.capture)<=25 &&
    Date.now()-Math.min(last.capture,last.ms)<350
  const powered=last?.torque?.length===6 && last.torque.every(v=>v===1) &&
    last.faults?.length===6 && last.faults.every(v=>v===false)
  const ready=!plan && liveMap.active() && support && last?.pilot && last?.state==='Holding' &&
    last.generation && Array.isArray(last.bounds?.[0]) &&
    powered && last.busy?.length===0 && last.dragging==null && !dragStart && sentGeneration!==last.generation &&
    paired && !document.hidden && !scanning()
  for(const [id,sign] of [['scan-left',-1],['scan-right',1]]){
    const [low,high]=last?.bounds?.[0] || [0,0]
    const target=last?.row?.[0]?.[0]+sign*64
    const fromGoal=target-last?.row?.[1]?.[0]
    $(id).disabled=!ready || sign*64<low || sign*64>high ||
      !Number.isInteger(target) || target<p.saved[names[0]].range_min ||
      target>p.saved[names[0]].range_max || fromGoal<low || fromGoal>high
  }
  $('scan-controls').hidden=$('live-map-display').hidden || (!support && !scanning())
  $('scan-stop').hidden=!scanning()
  const status=!liveMap.active()?'Start map to check slow scan availability':
    !support?'Slow scan unavailable on this controller':scanStopRequested?'Stop requested · verify hold':scanning()?'Slow scan in progress · '+(last.remaining ?? '…')+' counts left':
    !paired?'Waiting for fresh paired wrist image and pose':
    !last?.pilot || last.state!=='Holding' || !powered || last.busy?.length!==0?'Waiting for paired Holding pilot':
    $('scan-left').disabled && $('scan-right').disabled?'Base turn outside current bounds':
    'Each click starts one physical turn'
  if($('scan-status').textContent!==status) $('scan-status').textContent=status
}
async function requestScan(sign){
  updateScan()
  if($(sign<0?'scan-left':'scan-right').disabled) return
  const {generation,capture,row}=last
  scanStopRequested=false
  scanGeneration=generation
  endDrag();buttons();updateScan()
  try{
    $('receipt').textContent=await post({action:'scan',generation,capture,pose:row[0],goals:row[1],
      delta:[sign*64,0,0,0,0,0]})
  }catch(e){
    if(e.refused && scanGeneration===generation) scanGeneration=''
    else if(scanGeneration===generation) stopScan()
    $('receipt').textContent=(e.refused?'Scan refused · ':'Scan unconfirmed · verify Stop · ')+e.message
    buttons();updateScan()
  }
}
$('scan-stop').onclick=()=>$('stop').click()
$('scan-left').onclick=()=>requestScan(-1)
$('scan-right').onclick=()=>requestScan(1)
const offsets=names.map(name=>{
  const label=document.createElement('label')
  label.textContent=name.replace('_',' ')
  const input=document.createElement('input')
  Object.assign(input,{type:'number',value:0,required:true})
  input.oninput=buttons
  const range=document.createElement('small')
  label.append(input,range)
  $('offsets').append(label)
  return input
})
let selectedJoint=null, dragStart=null
const knob=$('knob')
const pins=names.map((name,i)=>{
  const button=document.createElement('button')
  button.className='joint-pin'
  button.textContent='J'+(i+1)
  button.title=name.replace('_',' ')+' · Select and drag along ring'
  button.setAttribute('aria-label',button.textContent+' '+name.replace('_',' '))
  button.hidden=true
  button.onclick=()=>selectJoint(i)
  $('scene').append(button)
  return button
})
function selectJoint(i){
  endDrag()
  selectedJoint=selectedJoint===i?null:i
  draw()
}
function hideDial(){
  endDrag()
  $('rotary').hidden=$('turn').hidden=true
}
// Same local XY plane and encoder sense as poseDegrees. Project every point
// through the scene camera so the handle foreshortens even at grazing angles.
let gizmo
function positionDial(w,h){
  const i=selectedJoint, joint=joints[i][0]
  const eye=joint.worldToLocal(camera.position.clone())
  const matrix=joint.matrixWorld.clone(), viewProjection=camera.projectionMatrix.clone().multiply(camera.matrixWorldInverse)
  const front=Math.atan2(eye.y,eye.x)
  const sense=p.assumptions.positive_count_direction[i]
  const depth=-joint.getWorldPosition(new T.Vector3()).applyMatrix4(camera.matrixWorldInverse).z
  const radius=2*depth*Math.min(68,h*.21,w*.18)/(h*camera.projectionMatrix.elements[5])
  const project=angle=>{
    const t=front+sense*angle
    const v=new T.Vector3(Math.cos(t)*radius,Math.sin(t)*radius,0)
    v.applyMatrix4(matrix).applyMatrix4(viewProjection)
    return new T.Vector2((1+v.x)*w/2,(1-v.y)*h/2)
  }
  const xy=v=>v.x.toFixed(2)+','+v.y.toFixed(2)
  function arc(start,end){
    const steps=Math.max(1,Math.ceil(Math.abs(end-start)*20))
    return 'M'+Array.from({length:steps+1},(_,k)=>xy(project(start+(end-start)*k/steps))).join(' L')
  }
  const half=Math.PI/2
  const near=arc(-half,half),far=arc(half,3*half)
  $('rotary').hidden=$('turn').hidden=false
  $('near-arc').setAttribute('d',near)
  $('far-arc').setAttribute('d',far)
  knob.setAttribute('d',near+far)
  // Arrowheads follow the projected tangent. Keep their tips legible edge-on.
  const arrows=[-1,1].map(sign=>{
    const t=sign*.48, tip=project(t)
    const tangent=tip.clone().sub(project(t-sign*.025)).normalize()
    const base=tip.clone().addScaledVector(tangent,-13)
    const normal=new T.Vector2(-tangent.y,tangent.x)
    const button=$(sign>0?'raise':'lower')
    button.style.left=(tip.x-6*tangent.x)+'px'
    button.style.top=(tip.y-6*tangent.y)+'px'
    return 'M'+xy(tip)+' L'+xy(base.clone().addScaledVector(normal,5))+' L'+xy(base.addScaledVector(normal,-5))+' Z'
  })
  $('arrows').setAttribute('d',arrows.join(' '))
  gizmo={project,arc,edge:Math.abs(eye.z)/eye.length()<.12}
  drawDial()
}
function overlapping(){
  return Array.isArray(last?.busy) && ['Moving','Dragging','Settling'].includes(last.state)
}
function available(i){
  return last?.state==='Holding' || (overlapping() && !last.busy.includes(i))
}
function drawDial(){
  if(selectedJoint===null) return
  const input=offsets[selectedJoint]
  const title=names[selectedJoint].replace('_',' ')
  const d=dragStart
  const count=d?d.target-d.base:0, degrees=count*360/p.counts_per_turn
  const valid=!scanning() && !!last?.drag_ms && !!last.bounds?.[selectedJoint] && !last.faults.some(Boolean) &&
    (available(selectedJoint) || (d && overlapping()) || (d && last.state==='Dragging'))
  if(!valid) endDrag()

  $('turn').textContent=title+' · '+(valid?(d?'Target Δ '+degrees.toFixed(2)+'°':'Live drag'):last?.busy?.includes(selectedJoint)?'Moving':'Unavailable')
  $('sweep').setAttribute('d',valid && count && gizmo?gizmo.arc(0,T.MathUtils.degToRad(degrees)):'')
  $('raise').disabled=!valid || Number(input.max)<=0
  $('lower').disabled=!valid || Number(input.min)>=0
  knob.setAttribute('aria-label',title+' live movement')
  knob.setAttribute('aria-disabled',String(!valid))
  knob.setAttribute('aria-valuetext',$('turn').textContent)
  for(const [attr,value] of Object.entries({min:input.min,max:input.max,now:count}))
    knob.setAttribute('aria-value'+attr,value)
}
function canStart(){
  return !routeScene.visible && !plan && !scanning() && last?.pilot && last.drag_ms && last.generation && available(selectedJoint) &&
    (overlapping() || last.generation!==sentGeneration) && !document.hidden && !last.faults.some(Boolean) &&
    Date.now()-last.capture<last.drag_ms && last.bounds?.[selectedJoint]
}
function nudge(sign){
  if(!canStart() || dragStart) return
  const [low,high]=last.bounds[selectedJoint]
  const delta=names.map((_,i)=>i===selectedJoint?Math.max(low,Math.min(high,sign*10)):0)
  if(delta[selectedJoint]*sign>0) dispatchMove(delta)
}
function endDrag(){
  const d=dragStart
  dragStart=null
  if(!d?.sent) return
  // Wait only for initial ownership. Later responses cannot reopen a released drag.
  if(d.ordered || !d.busy || d.accepted) releaseDrag(d)
}
function releaseDrag(d){
  if(d.released) return
  d.released=true
  post({action:'release',generation:d.generation,gesture:d.gesture}).catch(()=>{
    $('receipt').textContent='Release unconfirmed · check feedback'
  })
}
async function followPointer(){
  const d=dragStart
  if(!d || (d.busy && !d.ordered) || (!d.sent && d.target===d.base)) return
  if(document.hidden || last?.generation!==d.generation || !last.pilot ||
      !['Holding','Dragging','Moving','Settling'].includes(last.state) || last.faults.some(Boolean) ||
      Date.now()-last.capture>=last.drag_ms) return endDrag()
  if(d.sent===last.capture) return
  d.ordered=!!last.pilot_socket
  d.sent=last.capture
  d.busy=true
  sentGeneration=d.generation
  try{
    await post({action:'drag',gesture:d.gesture,joint:d.joint,target:d.target,generation:d.generation,
      capture:last.capture,pose:last.row[0],goals:last.row[1]})
    d.accepted=true
  }catch(e){
    $('receipt').textContent='Drag interrupted · '+e.message
    if(d===dragStart) endDrag()
  }finally{
    d.busy=false
    if(d!==dragStart) releaseDrag(d)
  }
}
window.addEventListener('blur',endDrag)
window.addEventListener('pagehide',()=>{endDrag();stopScan()})
for(const [button,sign] of [[$('raise'),1],[$('lower'),-1]]){
  button.onclick=e=>{if(!e.detail) nudge(sign)}
  button.onpointerdown=e=>startDrag(e,sign)
}
knob.onkeydown=e=>{
  if(!['ArrowUp','ArrowDown'].includes(e.key)) return
  e.preventDefault()
  nudge(e.key==='ArrowUp'?1:-1)
}
function pointer(e){
  const box=$('rotary').getBoundingClientRect()
  return new T.Vector2(e.clientX-box.left,e.clientY-box.top)
}
// Find the closest point on the perspective curve, keeping the same branch
// across the angle wrap. At edge-on views use motion along the front tangent.
function nearest(point,project,center,span){
  let best=center, distance=Infinity
  for(let k=-64;k<=64;k++){
    const t=center+k*span/64, d=project(t).distanceToSquared(point)
    if(d<distance){best=t;distance=d}
  }
  return span>.001?nearest(point,project,best,span/64):best
}
knob.onpointerdown=e=>startDrag(e,0)
function startDrag(e,sign){
  if(!canStart() || dragStart || e.button!==0 || !e.isPrimary || knob.getAttribute('aria-disabled')==='true') return
  knob.setPointerCapture(e.pointerId)
  const start=pointer(e),{project,edge}=gizmo
  const angle=nearest(start,project,0,Math.PI)
  // Lock the projected direction at the grab. Off-axis motion is harmless
  // even as the arm moves or the pointer passes outside the canvas.
  const t=edge?0:sign?sign*.48:angle
  const tangent=project(t+.01).sub(project(t-.01)).normalize()
  const base=last.row[1][selectedJoint]
  dragStart={id:e.pointerId,sign,start,tangent,travel:0,previous:0,gesture:crypto.randomUUID(),
    base,target:base,joint:selectedJoint,generation:last.generation,bounds:last.bounds[selectedJoint]}
  buttons()
}
knob.onpointermove=e=>{
  const d=dragStart
  if(d?.id!==e.pointerId) return
  const point=pointer(e)
  if(point.distanceTo(d.start)>=3) d.sign=0
  const distance=point.sub(d.start).dot(d.tangent)
  if(!d.moved && Math.abs(distance)<3) return
  d.moved=true
  d.sign=0
  d.travel+=(distance-d.previous)*(e.shiftKey?1:4)
  d.previous=distance
  const delta=Math.round(d.travel)
  d.target=d.base+Math.max(d.bounds[0],Math.min(d.bounds[1],delta))
  drawDial()
  followPointer()
}
knob.onpointerup=e=>{
  if(dragStart?.id!==e.pointerId) return
  const sign=dragStart.sign
  endDrag()
  if(sign) nudge(sign)
  buttons()
}
knob.onlostpointercapture=knob.onpointercancel=endDrag
function zero(){
  endDrag()
  offsets.forEach(input=>input.value=0)
  buttons()
}
$('zero').onclick=zero
function buttons(){
  $('view-switch').disabled=switching || !!dragStart || !!plan || scanning() || !!last?.busy?.length
  const passive=last?.state==='Passive'
  $('send').textContent=passive?'Engage measured hold':overlapping()?'Add joints':'Send group'
  offsets.forEach((input,i)=>{
    const bounds=last?.bounds?.[i]
    if(!bounds){
      input.disabled=true
      input.nextElementSibling.textContent=last?.pilot?'Range unknown':'—'
      return
    }
    const [min,max]=bounds
    input.min=Math.min(min,0)
    input.max=Math.max(max,0)
    input.disabled=scanning() || !last?.pilot || !available(i)
    if(input.disabled) input.value=0
    const degrees=Number(input.value)*360/p.counts_per_turn
    input.nextElementSibling.textContent=last?.pilot?
      (input.validity.valid?degrees.toFixed(2)+'°':'Out of range')+' · '+min+'…+'+max:'—'
  })
  previewKit()
  drawDial()
  $('send').disabled=scanning() || !(last?.pilot && last.generation && (overlapping() || sentGeneration!==last.generation) &&
    (!dragStart || overlapping()) && Date.now()-last.capture<700 && !last.faults.some(Boolean) &&
    (passive || ((last.state==='Holding' || overlapping()) && offsets.every(i=>i.disabled || i.validity.valid) &&
      offsets.some(i=>Number(i.value)))))
}
// Sequence editor. Keep only one outstanding move on the existing pilot channel.
let plan=null
const moveList=$('move-list'), playRoute=$('preview-steps')
// Render each endpoint once into a depth-tested silhouette. Composite the
// silhouettes at uniform opacity so overlapping internal parts stay invisible.
async function startDisplay(){
  const [three,orbit,{STLLoader}]=await Promise.all([import('three'),import('./orbit.js'),import('./loader.js')])
  T=three
  OrbitControls=orbit.OrbitControls
  const loader=new STLLoader(), assets=new Map()
  for(const link of links) for(const {mesh} of link.parts){
    if(!assets.has(mesh)) assets.set(mesh,loader.loadAsync('/'+mesh+'.stl'))
  }
  await Promise.all(assets.values())
  scene = new T.Scene()
  renderer = new T.WebGLRenderer({antialias:true, alpha:true})
  $('scene').append(renderer.domElement)
  renderer.setPixelRatio(Math.min(devicePixelRatio,2))
  camera = new T.PerspectiveCamera(38,1,.002,8)
  camera.up.set(0,0,1)
  controls = new OrbitControls(camera,renderer.domElement)

  renderer.domElement.tabIndex=0
  renderer.domElement.setAttribute('aria-label','SO-101 twin. Drag or Shift + arrows to orbit. Scroll or pinch to zoom.')
  controls.listenToKeyEvents(renderer.domElement)
  grid = new T.GridHelper(2,40,0x92afa2,0xc6d9d0)
  grid.material.transparent=true
  grid.material.opacity=.35
  grid.rotation.x = Math.PI/2
  // Encode visible face normals and the alarm class offscreen. The final pass
  // draws silhouettes, depth breaks and hard creases only, with no surface fill.
  faces=new T.WebGLRenderTarget(1,1,{
    depthTexture:new T.DepthTexture(1,1),
    minFilter:T.NearestFilter,magFilter:T.NearestFilter
  })
  surface=function(){
    return new T.ShaderMaterial({
      uniforms:{kind:{value:.25}},
      vertexShader:`
        varying vec3 n;
        void main(){
          n=normalize(normalMatrix*normal);
          gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
        }`,
      fragmentShader:`
        uniform float kind;
        varying vec3 n;
        void main(){gl_FragColor=vec4(normalize(n)*.5+.5,kind);}`
    })
  }
  const sheet=new T.Scene(), flat=new T.OrthographicCamera(-1,1,1,-1,0,1)
  pen=new T.ShaderMaterial({
    uniforms:{
      faces:{value:faces.texture},depthMap:{value:faces.depthTexture},
      pixel:{value:new T.Vector2()},clip:{value:new T.Vector2(camera.near,camera.far)}
    },
    transparent:true,depthWrite:false,depthTest:false,
    vertexShader:`
      varying vec2 at;
      void main(){at=uv;gl_Position=vec4(position.xy,0.,1.);}`,
    fragmentShader:`
      varying vec2 at;
      uniform sampler2D faces,depthMap;
      uniform vec2 pixel,clip;
      float distanceAt(vec2 p){
        return clip.x*clip.y/(clip.y-texture2D(depthMap,p).x*(clip.y-clip.x));
      }
      void main(){
        vec4 center=texture2D(faces,at);
        if(center.a<.1) discard;
        float z=distanceAt(at);
        float ink=0.;
        for(int i=0;i<4;i++){
          vec2 dir=i==0?vec2(1,0):i==1?vec2(-1,0):i==2?vec2(0,1):vec2(0,-1);
          vec2 q=at+pixel*dir;
          vec4 adj=texture2D(faces,q);
          if(adj.a<.1 || distanceAt(q)-z>z*pixel.y*7.) ink=1.;
          else if(i%2==0 && distance(center.rgb,adj.rgb)>.66) ink=max(ink,.53);
        }
        if(ink==0.) discard;
        vec3 color=center.a>.85?vec3(.78,.05,.14):
                   center.a>.6?vec3(.88,.39,.01):
                   center.a>.4?vec3(.02,.40,.50):vec3(.025,.24,.19);
        gl_FragColor=vec4(color,ink);
      }`
  })
  sheet.add(new T.Mesh(new T.PlaneGeometry(2,2),pen))
  paper=new T.Scene()
  paper.add(grid)
  renderOutlines=function(){
    renderer.setRenderTarget(faces)
    renderer.render(scene,camera)
    renderer.setRenderTarget(null)
    renderer.render(paper,camera)
    renderer.autoClear=false
    if(surroundings.group.visible || contact.visible || trace.visible){
      // Render the same scene in color, excluding the normal-encoded arm.
      // The grid is a scale reference and must never hide evidence.
      renderer.clearDepth()
      camera.layers.set(mapLayer)
      renderer.render(scene,camera)
      camera.layers.set(0)
    }
    if(routeScene.visible){
      drawShadows()
      renderer.clearDepth()
      renderer.render(routeScene,camera)
    }
    renderer.render(sheet,flat)
    renderer.autoClear=true
  }
  routeScene=new T.Scene()
  routeScene.visible=false
  scene.add(arm)
  for(const [i,link] of links.entries()){
    const parent=nodes[i]
    for(const part of link.parts){
      const motor = part.mesh.startsWith('sts')
      const material = surface()
      if(motor) motors[i] = material
      mount(parent,part,new T.Mesh(await assets.get(part.mesh),material))
    }
  }
  attachCamera()
  surroundings=createSurroundings()
  trace=new T.Line(new T.BufferGeometry(),new T.LineBasicMaterial({depthTest:false}))
  contact=new T.Mesh(new T.SphereGeometry(.006,12,8),new T.MeshBasicMaterial({depthTest:false}))
  for(const part of [trace,contact]){
    part.visible=false
    part.layers.set(mapLayer)
    part.renderOrder=10
    scene.add(part)
  }
  const ghostScene=new T.Scene(), ghostArm=arm.clone()
  const ghostAxes=joints.map(([joint])=>ghostArm.getObjectByName(joint.name))
  ghostArm.visible=true
  ghostArm.traverse(node=>{if(node.isMesh) node.visible=false})
  ghostAxes[0].traverse(node=>{if(node.isMesh) node.visible=node.name!=='Fasteners'})
  ghostScene.add(ghostArm)
  ghostScene.overrideMaterial=new T.ShaderMaterial({
    vertexShader:`
      varying vec3 n;
      void main(){
        n=normalMatrix*normal;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
      }`,
    fragmentShader:`
      varying vec3 n;
      void main(){
        float light=.5+.5*dot(normalize(n),normalize(vec3(.3,.8,.45)));
        gl_FragColor=vec4(vec3(.006,.13,.67)*(.65+.55*light),1.);
      }`
  })
  const silhouette=new T.WebGLRenderTarget(1,1)
  const trail=new T.WebGLRenderTarget(1,1,{depthBuffer:false})
  // The cached layer stores premultiplied RGB. Undo that before sRGB output.
  const trailScene=new T.Scene()
  trailScene.add(new T.Mesh(new T.PlaneGeometry(2,2),new T.ShaderMaterial({
    uniforms:{layer:{value:trail.texture}},
    transparent:true,depthWrite:false,depthTest:false,
    vertexShader:`
      varying vec2 at;
      void main(){at=uv;gl_Position=vec4(position.xy,0.,1.);}`,
    fragmentShader:`
      uniform sampler2D layer;
      varying vec2 at;
      void main(){
        vec4 c=texture2D(layer,at);
        if(c.a<.001) discard;
        gl_FragColor=vec4(c.rgb/c.a,c.a);
        #include <colorspace_fragment>
      }`
  })))
  const overlayScene=new T.Scene()
  const overlayMaterial=new T.MeshBasicMaterial({transparent:true,depthTest:false,depthWrite:false})
  overlayScene.add(new T.Mesh(new T.PlaneGeometry(2,2),overlayMaterial))

  function drawShadows(){
    const key=[faces.width,faces.height,...camera.matrixWorld.elements,...camera.projectionMatrix.elements].join()
    if(key!==viewKey){
      silhouette.setSize(faces.width,faces.height)
      trail.setSize(faces.width,faces.height)
      renderer.setRenderTarget(trail)
      renderer.clear()
      overlayMaterial.map=silhouette.texture
      endpoints.forEach((angles,index)=>{
        angles.forEach((angle,i)=>{
          ghostAxes[i].quaternion.copy(joints[i][1])
          ghostAxes[i].rotateZ(T.MathUtils.degToRad(angle))
        })
        renderer.setRenderTarget(silhouette)
        renderer.clear()
        renderer.render(ghostScene,camera)
        renderer.setRenderTarget(trail)
        overlayMaterial.opacity=index===endpoints.length-1 ? .30 : .06+.12*(index+1)/endpoints.length
        renderer.render(overlayScene,flat)
      })
      renderer.setRenderTarget(null)
      viewKey=key
    }
    renderer.render(trailScene,flat)
  }
  routeLine=new T.Line(new T.BufferGeometry(),new T.LineBasicMaterial({color:0x0069bf,depthTest:false,transparent:true}))
  routeLine.renderOrder=9
  routeMarker=new T.Mesh(new T.SphereGeometry(.004,12,8),new T.MeshBasicMaterial({color:0x094aaf,depthTest:false}))
  routeScene.add(routeLine,routeMarker)
  controls.addEventListener('start',()=>{inspecting=true})
  renderer.domElement.addEventListener('keydown',e=>{
    if(e.key.startsWith('Arrow')) inspecting=true
  })
  controls.addEventListener('change',draw)
  const observer=new ResizeObserver(()=>{
    const {clientWidth:w,clientHeight:h}=$('scene')
    if(!w || !h) return
    renderer.setSize(w,h,false)
    const buffer=renderer.getDrawingBufferSize(new T.Vector2())
    faces.setSize(buffer.x,buffer.y)
    pen.uniforms.pixel.value.set(1/w,1/h)
    camera.aspect=w/h
    camera.updateProjectionMatrix()
    fit()
  })
  observer.observe($('scene'))

  disposeDisplay=()=>{
    observer.disconnect()
    controls.dispose()
    renderer.dispose()
    renderer.forceContextLoss()
    renderer.domElement.remove()
    for(const node of [...nodes,wristKit]) for(const child of [...node.children]) if(child.isMesh) node.remove(child)
    scene.remove(arm)
    motors.length=0
    for(const id of ['live-map-visibility','live-map-landmarks','splats']) $(id).onchange=null
    $('live-map-opacity').oninput=null
    scene=renderer=camera=controls=grid=faces=paper=pen=surface=renderOutlines=surroundings=null
    trace=contact=routeLine=routeMarker=disposeDisplay=null
    routeScene={visible:false}
  }
}

let animation=0, previewGeneration, pasteError
function clearRoute(){
  if(!routeScene.visible) return
  cancelAnimationFrame(animation)
  routeScene.visible=false
  endpoints=[]
  routePoses=null
  previewKit()
  $('route-label').hidden=true
  playRoute.textContent='Preview'
  for(const row of moveList.children) row.classList.remove('current')
  draw()
}
playRoute.onclick=()=>{
  if(routeScene.visible) return clearRoute()
  const steps=reviewSteps()
  if(!steps) return
  const generation=last.generation, poses=[last.row[0].slice()], points=[]
  const goals=last.row[1].slice()
  for(const delta of steps){
    const from=poses.at(-1)
    const to=delta.map((d,i)=>d?(goals[i]+=d):from[i])
    poses.push(to)
    for(let k=agent?24:0;k<=24;k++){
      const angles=degreesFromCounts(to.map((v,i)=>from[i]+(v-from[i])*k/24))
      points.push(new T.Vector3(...(tool||[0,0,0])).applyMatrix4(kitFrame(angles.slice(0,5))))
    }
  }
  if(!agent){
    routeLine.geometry.dispose()
    routeLine.geometry=new T.BufferGeometry().setFromPoints(points)
  }
  routePoses=poses
  previewKit()
  previewGeneration=generation
  routeScene.visible=true
  playRoute.textContent='Clear'
  $('route-label').hidden=false
  endpoints=poses.slice(1).map(degreesFromCounts)
  viewKey=''
  $('route-label').dataset.poses=String(endpoints.length)
  const xyz=points.at(-1).toArray().map(v=>Math.round(v*1000)).join(' / ')
  if(agent){
    $('route-label').textContent=poses.slice(1).map((_,i)=>
      'Move '+(i+1)+' ≈ '+points[i].toArray().map(v=>Math.round(v*1000)).join('/')).join(' · ')+' mm'
    return
  }
  const start=performance.now()
  function tick(now){
    if(!routeScene.visible) return
    if(!sequenceFeed(last)||last.state!=='Holding'||last.generation!==generation) return clearRoute()
    const t=Math.min(steps.length,(now-start)/1100)
    const i=Math.min(Math.floor(t),steps.length-1)
    const done=t===steps.length
    const segment=(t-i)*24
    const k=Math.min(23,Math.floor(segment))
    routeMarker.position.lerpVectors(points[i*25+k],points[i*25+k+1],segment-k)
    $('route-label').textContent=(done?'Final pose':'Move '+(i+1)+' / '+steps.length+' · Illustrative timing')+
      ' · Blue target ≈ '+xyz+' mm'
    if(!moveList.children[i].classList.contains('current')){
      moveList.querySelector('.current')?.classList.remove('current')
      moveList.children[i].classList.add('current')
    }
    draw()
    if(t<steps.length) animation=requestAnimationFrame(tick)
  }
  tick(start)
}
const labels=['Pan','Lift','Elbow','Wrist flex','Roll','Grip']
function numberRows(){
  Array.from(moveList.children).forEach((row,i)=>{
    const title='Move '+(i+1)
    row.setAttribute('aria-label',title)
    row.querySelector('b').textContent=title+' · counts'
    row.querySelector('button').setAttribute('aria-label','Remove '+title)
  })
}
function addMove(values=names.map(()=>0)){
  const row=document.createElement('fieldset')
  const head=document.createElement('div'), title=document.createElement('b'), remove=document.createElement('button')
  head.className='move-head'
  remove.textContent='×'
  remove.onclick=()=>{
    pasteError=null
    clearRoute()
    row.remove()
    if(!moveList.children.length) addMove()
    numberRows()
    reviewSteps()
  }
  head.append(title,remove)
  row.append(head)
  names.forEach((name,i)=>{
    const label=document.createElement('label'),input=document.createElement('input')
    label.textContent=labels[i]
    input.type='number'
    input.required=true
    input.value=values[i]
    input.setAttribute('aria-label',name.replaceAll('_',' '))
    input.onfocus=()=>input.select()
    label.append(input)
    row.append(label)
  })
  moveList.append(row)
  numberRows()
  return row
}
addMove()
$('add-move').onclick=()=>{
  clearRoute()
  addMove().querySelector('input').focus({preventScroll:true})
  moveList.scrollTop=moveList.scrollHeight
  reviewSteps()
}
let previewTimer
function schedulePreview(){
  clearTimeout(previewTimer)
  if(!agent || !$('auto-path').checked) return
  previewTimer=setTimeout(()=>{
    if(agent && !plan && !routeScene.visible && !$('steps').hidden && !playRoute.disabled) playRoute.click()
  },200)
}
$('auto-path').onchange=schedulePreview
moveList.oninput=()=>{pasteError=null;clearRoute();reviewSteps();schedulePreview()}
moveList.onpaste=e=>{
  const text=e.clipboardData.getData('text').trim()
  if(!/[\s,]/.test(text)) return
  e.preventDefault()
  if(plan) return
  try{
    const rows=readSteps(text,last?.bounds)
    pasteError=null
    clearRoute()
    moveList.replaceChildren()
    rows.forEach(addMove)
    reviewSteps()
    schedulePreview()
  }catch(err){pasteError=err;reviewSteps()}
}
function lockSteps(lock){
  for(const row of moveList.children) row.disabled=lock
  $('add-move').disabled=$('sequence').disabled=lock
}
function readSteps(text,bounds){
  const total=names.map(()=>0)
  if(!text.trim()) throw Error('Enter six signed counts per row.')
  return text.trim().split(/\r?\n/).map((line,k)=>{
    const fields=line.trim().split(/\s*,\s*|\s+/)
    const delta=fields.map(Number)
    if(fields.length!==names.length || fields.some(v=>!/^[-+]?\d+$/.test(v)) ||
       !delta.every(Number.isSafeInteger) || !delta.some(Boolean))
      throw Error('Row '+(k+1)+' needs six integers and some travel.')
    delta.forEach((d,i)=>{
      total[i]+=d
      const [lo,hi]=bounds?.[i] || []
      if(d && !(lo<=total[i] && total[i]<=hi))
        throw Error('Row '+(k+1)+' exceeds '+names[i]+' travel.')
    })
    return delta
  })
}
function sequenceFeed(s){
  return !document.hidden && $('mode').value==='Live' && s?.pilot && s.generation &&
    s.id===p.arm_id && liveMap.paired(s) && Math.abs(s.ms-s.capture)<=25 &&
    Date.now()-Math.min(s.ms,s.capture)<700 && !scanning() && !dragStart &&
    s.torque?.length===6 && s.torque.every(t=>t===1) &&
    s.faults?.length===6 && !s.faults.some(Boolean) && s.row[1]?.length===6
}
function reviewSteps(){
  if($('steps').hidden || plan) return
  if(routeScene.visible && previewGeneration!==last?.generation) clearRoute()
  $('step-status').removeAttribute('aria-invalid')
  $('run-steps').disabled=playRoute.disabled=true
  try{
    if(!sequenceFeed(last) || last.state!=='Holding' || last.busy?.length!==0 ||
       last.generation===sentGeneration) throw Error('Waiting for fresh powered hold')
    if(pasteError){
      $('step-status').setAttribute('aria-invalid','true')
      throw pasteError
    }
    const text=Array.from(moveList.children,row=>Array.from(row.querySelectorAll('input'),input=>
      input.validity.valid?input.value:'?').join(' ')).join('\n')
    if(text==='0 0 0 0 0 0') throw Error('Enter relative counts for each move.')
    const steps=readSteps(text,last.bounds)
    $('step-status').textContent=steps.length+(steps.length===1?' move':' moves')+' · Relative to prior goals'
    $('run-steps').disabled=playRoute.disabled=false
    return steps
  }catch(e){clearRoute();$('step-status').textContent=e.message}
}
function finishSteps(message){
  if(!plan) return
  clearInterval(plan.timer)
  plan=null
  lockSteps(false)
  $('receipt').textContent=message
  reviewSteps()
}
function abortSteps(reason='Live view changed'){
  if(!plan) return
  const why=typeof reason==='string'?reason:'Live view changed'
  $('sequence-stop').textContent='Sequence requested stop · Move '+(plan.index+1)+' · '+why
  $('sequence-stop').hidden=false
  finishSteps('Sequence cancelled')
  stopPilot($('sequence-stop').textContent)
}
function advanceSteps(){
  const q=plan,s=last
  if(!q) return
  if(!sequenceFeed(s)) return abortSteps('Live feedback or interlock check failed')
  if(q.checkingSince!=null && performance.now()-q.checkingSince>=1000) return abortSteps('Hold recheck timed out')
  // A settled endpoint may briefly recheck encoder quietness. Never
  // advance through Checking or accept a resume, thermal pause or reset.
  if(s.state==='Checking' && q.goal && s.generation!==q.generation &&
     s.result?.startsWith('Settled · measured Δ') && !s.result.includes('No measured change') &&
     s.busy?.length===0 && q.goal.every((v,i)=>v===s.row[1][i])){
    q.checkingSince??=performance.now()
    $('step-status').textContent='Move '+(q.index+1)+' · Waiting for verified hold'
    return
  }
  if(!['Holding','Moving','Settling'].includes(s.state)) return abortSteps('Controller state '+s.state)
  if(q.goal){
    if(s.generation===q.generation){
      if(Date.now()-q.start>2000) abortSteps('No new controller generation in 2 s')
      return
    }
    if(s.state!=='Holding' || !q.accepted) return
    if(!s.result?.startsWith('Settled · measured Δ') || s.result.includes('No measured change'))
      return abortSteps('Settling not confirmed')
    if(s.busy?.length!==0) return abortSteps('Joint still busy')
    if(!q.goal.every((v,i)=>v===s.row[1][i])) return abortSteps('Unexpected goal')
    const missed=q.steps[q.index].findIndex((d,i)=>d && (s.row[0][i]-q.pose[i])*d<=0)
    if(missed>=0) return abortSteps(labels[missed]+' did not progress in the requested direction')
    if(++q.index===q.steps.length) return finishSteps('Sequence settled · inspect wrist view')
  }
  const delta=q.steps[q.index]
  try{readSteps(delta.join(' '),s.bounds)}catch{return abortSteps('Travel check failed')}
  q.generation=sentGeneration=s.generation
  q.pose=s.row[0].slice()
  q.goal=s.row[1].map((v,i)=>v+delta[i])
  q.checkingSince=null
  q.start=Date.now()
  q.accepted=false
  $('step-status').textContent='Moving '+(q.index+1)+' / '+q.steps.length+' · Stop cancels all'
  post({action:'move',generation:s.generation,capture:s.capture,pose:q.pose,goals:s.row[1],delta})
    .then(()=>{q.accepted=true}).catch(()=>{if(plan===q) abortSteps('Command rejected or unconfirmed')})
}
$('sequence').onclick=()=>{
  const open=$('steps').hidden
  clearRoute()
  zero()
  $('steps').hidden=!open
  for(const id of ['add-move','preview-steps','run-steps']) $(id).hidden=!open
  if(open) $('sequence-heading').append($('sequence'))
  else $('group-mode').prepend($('sequence'))
  for(const id of ['offsets','send','zero']) $(id).hidden=open
  $('sequence').textContent=open?'Single group':'Sequence'
  $('sequence').setAttribute('aria-expanded',String(open))
  reviewSteps()
}
$('run-steps').onclick=()=>{
  const steps=reviewSteps()
  if(!steps) return
  $('sequence-stop').hidden=true
  plan={steps,index:0,timer:setInterval(()=>{
    if(plan && !sequenceFeed(last)) abortSteps('Live feedback or interlock check failed')
  },100)}
  clearRoute()
  lockSteps(true)
  playRoute.disabled=$('run-steps').disabled=true
  zero()
  advanceSteps()
}
window.addEventListener('pagehide',abortSteps)
document.addEventListener('visibilitychange',()=>{if(document.hidden) abortSteps()})
// End sequence editor
const pilotWindow=crypto.randomUUID()
let authority=null,accessRequest=0
function applyOwnership(info){
  const old=authority
  authority=info
  if(old?.lease && old.lease!==info?.lease){
    finishSteps('Pilot changed · sequence cleared')
    clearRoute()
    selectedJoint=null
    hideDial()
    zero()
    moveList.replaceChildren()
    addMove()
    if(last) last.pilot=false
    buttons()
  }
  $('pilot-menu').hidden=false
  $('owner-actions').hidden=!info?.admin
  $('takeover').hidden=!info?.peer
  $('takeover').textContent=info?.mine?'Release control':'Take over'
  $('takeover').dataset.release=String(!!info?.mine)
  if(info?.mode!=='Invite' || info.token){
    $('pilot-link').value=info?.token?'https://skydive.northstar-bench.workers.dev/invite#'+info.token:''
    $('invite-box').hidden=!info?.token
    $('copy-pilot').textContent='Copy link'
  }
  const title=info?info.mode+(info.mine?' · You':' · View only'):'Link unavailable'
  $('pilot-menu').textContent='Pilot · '+title
  $('pilot-state').textContent=title+(info?.remaining!=null?' · '+Math.ceil(info.remaining/60)+' min remaining':'')
  for(const b of $('owner-actions').querySelectorAll('[data-op]')){
    b.setAttribute('aria-pressed',String(b.dataset.op===info?.mode))
  }
  $('pilot-help').textContent=info?.mine?
    'Keep Live visible. A missing heartbeat ends control after 10 seconds. Switching pilots never resumes a stopped arm.':
    info?.peer?'Take over gives this tab exclusive control. If moving, the arm is asked to stop first. Anyone signed in can take over from you.':
    info?.admin?'If the arm is moving, Take back stops it first. Select Manual when stationary.':'The Mac owner manages pilot access. Stop remains available while connected.'
}
async function ownershipRequest(op='status'){
  const id=++accessRequest
  try{
    const response=await fetch('/ownership',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({op,window:pilotWindow,lease:op==='Release'?authority?.lease:undefined,visible:!document.hidden && $('mode').value==='Live' && !isScout}),
      signal:AbortSignal.timeout(3000)})
    const data=await response.json()
    if(id!==accessRequest) return
    if(!response.ok) throw Error(data.error || 'Access unavailable')
    if(op!=='status' || !authority) $('handoff-error').textContent=''
    applyOwnership(data)
    if(data.notice){
      $('handoff-error').textContent=data.notice
      $('handoff').showPopover()
    }
  }catch(error){
    if(id!==accessRequest) return
    if(op==='status') applyOwnership(null)
    $('handoff-error').textContent=error.message
    if(op==='Take over'||op==='Release') $('handoff').showPopover()
  }
}
function setupOwnership(){
  let changing=false
  $('takeover').onclick=async()=>{
    if(changing || !authority?.peer) return
    changing=true
    $('takeover').disabled=true
    try{await ownershipRequest(authority.mine?'Release':'Take over')}
    finally{changing=false;$('takeover').disabled=false}
  }
  for(const b of $('owner-actions').querySelectorAll('[data-op]')){
    b.onclick=async()=>{
      if(changing) return
      changing=true
      try{await ownershipRequest(b.dataset.op)}finally{changing=false}
    }
  }
  $('copy-pilot').onclick=async()=>{
    try{await navigator.clipboard.writeText($('pilot-link').value);$('copy-pilot').textContent='Copied'}
    catch{$('pilot-link').select()}
  }
  $('export-notes').onclick=()=>{
    const link=document.createElement('a')
    link.download='northstar-experiment.txt'
    link.href=URL.createObjectURL(new Blob([$('pilot-notes').value],{type:'text/plain'}))
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),1000)
  }
  async function pollAccess(){
    if(!changing) await ownershipRequest()
    setTimeout(pollAccess,1800)
  }
  pollAccess()
}
const receipts=new Map()
let sequence=0
function socketCommand(ws,body){
  return new Promise((resolve,reject)=>{
    if(ws?.readyState!==WebSocket.OPEN) return reject(Error('Live link unavailable'))
    const seq=++sequence
    const timeout=setTimeout(()=>finish(false,'Command unconfirmed · check telemetry'),1000)
    function finish(ok,message,refused=false){
      clearTimeout(timeout)
      receipts.delete(seq)
      if(ok) resolve(message)
      else reject(Object.assign(Error(message),{refused}))
    }
    receipts.set(seq,{ws,finish})
    try{ ws.send(JSON.stringify({...body,seq,window:pilotWindow})) }
    catch(e){finish(false,e.message)}
  })
}
async function post(body){
  if(ownership && body.action!=='stop'){
    if(!authority?.mine) throw Error('View only · pilot changed')
    body={...body,lease:authority.lease}
  }
  // Never replay a motion through a second transport on failure.
  if(last?.pilot_socket && !['stop','resume','match_hold'].includes(body.action)) return socketCommand(socket,body)
  const response=await fetch('/pilot',{method:'POST',headers:{'Content-Type':'application/json',
    'X-Skydive':'pilot','X-Pilot-Window':pilotWindow},body:JSON.stringify(body),signal:AbortSignal.timeout(1000)})
  const message=await response.text()
  if(!response.ok) throw Error(message)
  return message
}
// Older controllers use the same Pilot stop event for every stop request.
// Keep the initiating cause in this tab. Never use attribution to authorize motion.
let stopCause='',sawHalt=false
async function requestStop(cause){
  sawHalt=false
  stopCause=cause
  const receipt=await post({action:'stop'})
  return cause+' · '+receipt
}
$('stop').onclick=()=>{
  $('sequence-stop').hidden=true
  return stopPilot('Stop button pressed')
}
async function stopPilot(cause){
  clearRoute()
  finishSteps('Sequence stopped')
  if(scanGeneration) scanStopRequested=true
  zero()
  try{ $('receipt').textContent=await requestStop(cause) }
  catch{ $('receipt').textContent='Stop unconfirmed · check local controller' }
}
$('match-hold').onclick=async()=>{
  if($('match-hold').disabled || !last?.hold_ticket || !fresh(last)) return
  const {capture,hold_ticket:ticket,hold_joint:joint}=last
  $('match-hold').disabled=true
  clearRoute()
  finishSteps('Sequence stopped')
  zero()
  try{ $('receipt').textContent=await post({action:'match_hold',capture,ticket,joint}) }
  catch(e){ $('receipt').textContent='Hold not confirmed · '+e.message }
}
$('resume').onclick=async()=>{
  // Re-admission only. The Pi re-verifies the powered hold and commands nothing.
  zero()
  $('resume').disabled=true
  try{ $('receipt').textContent=await post({action:'resume'}) }
  catch(e){ $('receipt').textContent='Resume refused · '+e.message }
}
$('send').onclick=async()=>{
  buttons()
  if($('send').disabled) return
  dispatchMove(offsets.map(i=>Number(i.value)))
}
async function dispatchMove(delta){
  if(plan || scanning()) return
  const {generation,capture,row,state}=last
  sentGeneration=generation
  const add=overlapping()
  if(add){
    offsets.forEach(input=>input.value=0)
    buttons()
  }else zero()
  try{
    $('receipt').textContent=await post({action:state==='Passive'?'engage':add?'add':'move',
      generation,capture,pose:row[0],goals:row[1],delta})
  }catch(e){ $('receipt').textContent='Check controller · '+e.message }
}
// Display history uses measured timestamps. Never count a stale frame twice.
const hotSince=[]
let previousStamp,previousMode
function temperatureHistory(sample){
  const stamp=sample?.ms,mode=$('mode').value
  if(mode!==previousMode || !Number.isFinite(stamp) || stamp<previousStamp ||
     stamp-previousStamp>(mode==='Live'?500:1000)) hotSince.length=0
  previousMode=mode
  previousStamp=stamp
  sample?.row[3].forEach((value,i)=>{
    if(Number.isFinite(value) && value>70) hotSince[i]??=stamp
    else hotSince[i]=undefined
  })
}
const thermalCancel='Motion cancelled · thermal pause · '
const toastSeen=new Set()
const toastTitles={repair:'Self-correcting',ok:'Recovered',stop:'Stopped',operator:'Needs operator'}
function toasts(sample){
  // Each event once. Skip history older than 30 s, e.g. on page load.
  for(const e of sample?.events || []){
    const key=e.id+':'+e.ms
    if(toastSeen.has(key)) continue
    toastSeen.add(key)
    if(Date.now()-e.ms>30000 || e.text.startsWith(thermalCancel)) continue
    const card=document.createElement('div')
    card.dataset.tone=e.tone
    const title=document.createElement('b')
    title.textContent=toastTitles[e.tone] || 'Controller'
    const message=e.text.startsWith('Stopped by operator') ?
      'Stop request received · verify hold before resuming' : e.text
    card.append(title,document.createTextNode(message.replaceAll('_',' ')))
    $('toasts').append(card)
    while($('toasts').childElementCount>4) $('toasts').firstElementChild.remove()
    setTimeout(()=>card.remove(),e.tone==='operator'?20000:8000)
  }
}
function pilot(sample){
  if(scanGeneration && sample?.slow_scan?.active===false && sample.generation!==scanGeneration){
    scanGeneration='';scanStopRequested=false
  }
  if(scanGeneration && (!sample?.pilot || !liveMap.active() || !fresh(sample) ||
      sample.slow_scan?.version!==1 || sample.faults?.some(Boolean))) stopScan()
  toasts(sample)
  const enabled=!!sample?.pilot
  if(enabled) $('hint').textContent=sample.drag_ms?'Drag to move · Shift for fine control':'Use the joint pilot'
  else if(!demo?.active) $('hint').textContent='Drag to orbit · Scroll to zoom · Grid 50 mm'
  $('pilot').hidden=!enabled && !(physical && !isScout && $('mode').value==='Live')
  $('stop').disabled=!enabled && !physical
  const halted=enabled && (sample.state==='Stopped' || sample.state==='Stop requested')
  const axis=names.indexOf(sample?.hold_joint)
  const match=halted && axis>=0 && sample.state==='Stopped' && sample.hold_ticket &&
    ['127.0.0.1','localhost','[::1]'].includes(location.hostname)
  $('match-hold').hidden=!match
  $('match-hold').disabled=!match || !fresh(sample) || !!sample.faults?.some(Boolean)
  if(match) $('match-hold').textContent='Hold '+names[axis].replaceAll('_',' ')+
    ' here · '+sample.row[1][axis]+' → '+sample.row[0][axis]
  $('resume').hidden=!halted || !!authority?.guest
  $('resume').disabled=!halted || !!sample.faults?.some(Boolean)
  $('access').textContent=enabled?'ASTRA　 /　 PHYSICAL PILOT':radioBench && (isScout||swarm)?'ASTRA　 /　 DISARMED CHECKS':'ASTRA　 /　 READ ONLY'
  if(!enabled || sample.generation!==pilotSession){
    if(!enabled) selectedJoint=null
    zero()
    pilotSession=enabled?sample.generation:''
  }
  $('drive').textContent=sample?.state || 'Offline'
  if(halted) sawHalt=true
  if(sawHalt && enabled && sample.state==='Holding' && sample.generation && fresh(sample)){
    sawHalt=false
    stopCause=''
    $('sequence-stop').hidden=true
  }
  const result=halted && stopCause ? stopCause+' · '+sample.result :
    sample?.result?.startsWith(thermalCancel) && !halted
    ? 'Motion cancelled · controller temperature check' : sample?.result
  $('feedback').textContent=enabled?result:ownership && sample?'View only · '+result:'Command link unavailable'
  if(enabled && sample.state==='Moving') $('feedback').textContent=sample.remaining+' counts to target · measured'
  if(enabled && !plan && (sample.state==='Stopped' || sentGeneration && sentGeneration!==sample.generation)){
    $('receipt').textContent=sample.state+' · '+result
  }
  if(enabled && sample.generation && !watching && !document.hidden && !scanStopRequested &&
      (!streaming || sample.state==='Moving' || sample.slow_scan?.active)){
    watching=true
    post({action:'watch',generation:sample.generation,capture:sample.capture})
      .catch(()=>{}).finally(()=>watching=false)
  }
  buttons()
  updateScan()
  followPointer()
}
function show(sample,message='No fresh paired sample'){
  if(ownership && sample?.pilot && !authority?.mine) sample={...sample,pilot:false}
  if(scanning() && (!sample?.pilot || !fresh(sample))) stopScan()
  last=sample
  temperatureHistory(sample)
  pilot(sample)
  if(plan) advanceSteps()
  else reviewSteps()
  $('tool').hidden=!sample || !tool
  const missing=!sample && !isScout && $('mode').value==='Live'
  document.body.classList.toggle('missing',missing)
  $('signal').hidden=!!sample
  $('signal').textContent=missing?'Wrist feed unavailable':'Practice mode'
  $('source').hidden=!$('timeline').hidden
  $('source').textContent=missing?'No recent camera or joint sample':
    sample?'Wrist camera · Paired observation':'Camera off · Geometry preview'
  $('legend').textContent=missing?'REFERENCE ONLY · Pose unknown':
    sample?($('mode').value==='Replay'?'RECORDED POSE':'MEASURED POSE'):'PRACTICE POSE'
  $('feedback').classList.toggle('danger',sample?.state==='Stopped'||sample?.state==='Stop requested')
  $('alerts').classList.toggle('fatal',!!sample?.faults?.some(Boolean))
  if(!sample){
    $('timing-detail').textContent=''
    $('joint-readings').tBodies[0].replaceChildren()
  }
  $('photo').hidden=!sample
  $('empty').hidden=!!sample
  $('empty').textContent=message
  $('stamp').textContent=sample?new Date(sample.ms).toISOString().replace('T',' '):missing?'NO SIGNAL':''
  const stats=$('stats')
  if(!sample || stats.childElementCount!==names.length || !stats.firstElementChild?.matches('article')) stats.replaceChildren()
  $('alerts').textContent=''
  $('status').textContent=sample?.torque?'Torque · '+sample.torque.map(x=>x?'ON':'OFF').join(' / ')+
    (sample.drive?.length===6?' · Drive '+sample.drive.join('/'):''):
    sample?'Raw observations':missing?'6 / 6 joint readings missing':'Geometry only'
  motors.forEach(m=>{
    m.userData.signal=''
    m.uniforms.kind.value=.25
  })
  if(!sample){
    if(missing) $('stats').innerHTML=names.map((name,i)=>
      `<div class="absent"><small>J${i+1}</small>　${name.replace('_',' ')}<small>— No data</small></div>`).join('')
    $('photo').removeAttribute('src')
    draw()
    return
  }
  if(sample.image) $('photo').src=sample.image
  if(sample.capture) $('stamp').textContent+=' · '+Math.round(Date.now()-sample.capture)+' ms'
  if(sample.capture && (!sample.image || agent)){
    $('source').textContent=(sample.image?'Paired':'WebSocket')+' · Pi frame / pose skew '+Math.abs(sample.capture-sample.ms)+' ms'+(Number.isFinite(sample.sweep_us)?' · Sweep '+(sample.sweep_us/1000).toFixed(1)+' ms':'')
  }
  $('timing-detail').textContent=sample.capture && Number.isFinite(sample.ms)?'Frame '+new Date(sample.capture).toISOString().slice(11,23)+' · Pose '+new Date(sample.ms).toISOString().slice(11,23)+' UTC':''
  const [counts,goals,raw,temp,current]=sample.row
  pose(counts)
  const warnings=[]
  names.forEach((name,i)=>{
    const load=raw[i]&1023
    const flags=[]
    if(sample.faults?.[i]) flags.push('fault')
    if(temp[i]<5 || sample.ms-hotSince[i]>=5000) flags.push('temperature')
    if(load>=120) flags.push('load')
    let severity=''
    if(flags.length){
      const fault=sample.faults?.[i]
      if(motors[i]) motors[i].userData.signal=fault?'#b31d35':'#af5000'
      if(motors[i]) motors[i].uniforms.kind.value=fault?1:.7
      severity=fault?'hot fault':'hot'
      warnings.push('J'+(i+1)+' '+flags.join(' + '))
    }
    if(agent){
      const body=$('joint-readings').tBodies[0]
      const row=body.rows[i] || body.insertRow()
      if(row.className!==severity) row.className=severity
      if(!row.cells.length){
        const title=document.createElement('th')
        title.scope='row'
        title.textContent=name.replaceAll('_',' ')
        row.append(title)
      }
      const values=[counts[i],goals[i],goals[i]-counts[i],load,temp[i],current[i]]
      values.forEach((v,k)=>{
        const cell=row.cells[k+1] || row.insertCell()
        if(cell.textContent!==String(v)) cell.textContent=v
      })
      return
    }
    const card=stats.children[i] || document.createElement('article')
    card.className=severity
    const markup=`<small>J${i+1}</small>　${name.replace('_',' ')}<br>
      <b>${temp[i]}°C</b>　Load ${load}
      <div class="bar"><div style="width:${Math.min(load/1.5,100)}%"></div></div>
      <small>${counts[i]} ct　Δ ${goals[i]-counts[i]}　I ${current[i]}</small>`
    if(card.dataset.reading!==markup){
      card.innerHTML=markup
      card.dataset.reading=markup
    }
    if(!card.parentNode) stats.append(card)
  })
  $('alerts').textContent=warnings.join(' · ')
  draw()
}
function replay(){
  const i=Number($('seek').value)
  $('index').textContent=(i+1)+' / '+frames.length
  show(frames[i])
}
function pause(){
  clearInterval(timer)
  timer=null
  $('play').textContent='Play'
}
$('seek').max=Math.max(0,frames.length-1)
$('seek').value=0
$('seek').oninput=replay
$('play').onclick=()=>{
  if(timer) return pause()
  $('play').textContent='Pause'
  timer=setInterval(()=>{
    $('seek').value=(Number($('seek').value)+1)%frames.length
    replay()
  },650)
}

const sliders=names.map((name,i)=>{
  const j=p.saved[name], label=document.createElement('label')
  label.innerHTML=`${name.replace('_',' ')} <input type="range" min="${j.range_min}" max="${j.range_max}" value="${p.recorded_rest_counts[i]}"><output></output>`
  $('axes').append(label)
  const input=label.querySelector('input')
  input.oninput=()=>label.querySelector('output').value=input.value
  input.oninput()
  return input
})
const preview=document.createElement('button')
preview.textContent='Preview combined pose'
preview.onclick=()=>{
  if(demo?.active) demo.target()
  else {pose(sliders.map(s=>Number(s.value)));fit()}
}
$('axes').append(preview)
if(!agent){
  try{await startDisplay()}
  catch(error){
    if(!pi && !physical && !peer) throw error
    console.warn('3D unavailable',error)
    agent=true
  }
}
if(practice && !pi && !peer && !physical){
  const {createPractice}=await import('./practice.js')
  if(practice_only) $('scenario').value='wrist'
  demo=createPractice({bench:practice,profile:p,arm,gripper,paper,sliders,
    poseDegrees,degreesFromCounts,fit,draw,surface})
}

let socket=null
function connectStream(token){
  const url=new URL('/stream',location.href)
  url.protocol=location.protocol==='https:'?'wss:':'ws:'
  const ws=socket=new WebSocket(url)
  ws.binaryType='arraybuffer'
  let newest=-1
  const active=()=>socket===ws && epoch===token
  ws.onmessage=async event=>{
    if(typeof event.data==='string'){
      const reply=JSON.parse(event.data)
      const entry=receipts.get(reply.seq)
      if(entry?.ws===ws) entry.finish(reply.ok,reply.message,reply.ok===false)
      return
    }
    const bytes=new Uint8Array(event.data)
    const split=bytes.indexOf(10)
    if(split<1) return ws.close()
    const s=JSON.parse(new TextDecoder().decode(bytes.subarray(0,split)))
    const image=new Image()
    const src=URL.createObjectURL(new Blob([bytes.subarray(split+1)],{type:'image/jpeg'}))
    try{
      if(!active() || !fresh(s) || s.capture<=newest || s.id!==p.arm_id) return
      image.src=src
      await image.decode()
      if(!active() || !fresh(s) || s.capture<=newest) return
      newest=s.capture
      const initial=!last
      // Commit an already decoded image and its matching measured pose in
      // one browser turn. Never extrapolate motion from requested targets.
      image.id='photo'
      image.alt='Wrist observation'
      $('photo').replaceWith(image)
      arm.visible=true
      show(s)
      liveMap.offer(s,image)
      if(initial) fit()
    }catch(e){
      if(active()) ws.close()
    }finally{
      URL.revokeObjectURL(src)
      if(ws.readyState===WebSocket.OPEN) ws.send(String(s.capture))
    }
  }
  ws.onclose=()=>{
    for(const entry of receipts.values()) if(entry.ws===ws) entry.finish(false,'Live link closed')
    if(!active()) return
    socket=null
    offline()
    setTimeout(()=>{if(epoch===token) connectStream(token)},500)
  }
}

async function poll(token){
  // A queued poll may fire after Live has been replaced by Practice or Replay.
  if(token!==epoch || isScout || $('mode').value!=='Live') return
  let sample,image
  try{
    sample=await (await fetch('/live',{signal:AbortSignal.timeout(1200)})).json()
    if(sample) {
      image=new Image()
      image.src=sample.image
      await image.decode()
    }
  }catch{ sample=null }
  if(token!==epoch) return
  if(sample && fresh(sample)){
    const initial=!last
    arm.visible=true
    show(sample)
    liveMap.offer(sample,image)
    if(initial) fit()
  }else if(!last || !fresh(last)) offline()
  if(token===epoch && !isScout && $('mode').value==='Live') setTimeout(()=>poll(token),180)
}
function fresh(s){
  return [s.ms,s.capture].every(t=>Date.now()>=t && Date.now()-t<2000)
}
function offline(){
  liveMap.noFeed()
  if(arm.visible && !last && document.body.classList.contains("missing")) return
  const reset=!arm.visible||!!last
  arm.visible=true
  pose(names.map(()=>p.center_count))
  if(reset) fit()
  show(null,pi?'Connecting to paired Pi…':'No fresh paired sample')
  const token=epoch
  async function link(){
    if(token!==epoch || last) return
    try{
      const message=await (await fetch('/link')).json()
      if(token===epoch && !last) $('empty').textContent=message
    }catch{}
    if(token===epoch && !last) setTimeout(link,3000)
  }
  if(pi) link()
}
setInterval(()=>{
  if(!isScout && $('mode').value==='Live' && last){
    if(!fresh(last)) offline()
    else {
      liveMap.stale()
      if(Date.now()-last.capture>=700) $('send').disabled=true
      updateScan()
    }
  }
},100)
// Unscaled local body frame: X forward, Y left, Z up. No translation estimate.
function airModel(host,rotors=4){
  const view=new T.WebGLRenderer({antialias:true,alpha:true})
  view.setPixelRatio(Math.min(devicePixelRatio,2))
  host.append(view.domElement)
  const world=new T.Scene(), body=new T.Group(), eye=new T.PerspectiveCamera(33,1,.05,80)
  const orbit=new OrbitControls(eye,view.domElement)
  orbit.minDistance=3.5; orbit.maxDistance=15; orbit.enablePan=false
  const ink=0x15483d, shell=0xe9efe5, gold=0xe3b45b
  const add=(geometry,color,x,y,z,edges=true)=>{
    const m=new T.Mesh(geometry,new T.MeshStandardMaterial({color,roughness:.69}))
    m.position.set(x,y,z)
    if(edges) m.add(new T.LineSegments(new T.EdgesGeometry(geometry,32),new T.LineBasicMaterial({color:ink})))
    body.add(m)
    return m
  }
  const box=(dx,dy,dz,...args)=>add(new T.BoxGeometry(dx,dy,dz),...args)
  const hub=(radius,height,...args)=>{
    const m=add(new T.CylinderGeometry(radius,radius,height,32),...args)
    m.rotation.x=Math.PI/2
    return m
  }
  for(let i=0;i<rotors;i++){
    const a=(i+.5)*2*Math.PI/rotors, radius=rotors===4 ? .69 : .46
    const x=Math.cos(a),y=Math.sin(a)
    box(1,.12,.09,ink,x/2,y/2,-.13).rotation.z=a
    const rim=new T.Shape()
    rim.absarc(0,0,radius,0,Math.PI*2,false)
    const hole=new T.Path()
    hole.absarc(0,0,radius-.042,0,Math.PI*2,true)
    rim.holes.push(hole)
    add(new T.ExtrudeGeometry(rim,{depth:.2,bevelEnabled:false,curveSegments:48}),shell,x,y,-.09)
    for(let j=0;j<3;j++){
      const t=a+j*2*Math.PI/3
      box(radius,.036,.03,ink,x+radius/2*Math.cos(t),y+radius/2*Math.sin(t),-.085).rotation.z=t
    }
    const bladeColor=i===0||i===rotors-1?gold:0x568d7d
    for(let j=0;j<3;j++){
      const t=a+.42+j*2*Math.PI/3
      const blade=add(new T.SphereGeometry(1,24,10),bladeColor,
        x+radius*.48*Math.cos(t),y+radius*.48*Math.sin(t),.06,false)
      blade.scale.set(radius*.437,radius*.133,.024)
      blade.rotation.set(i%2 ? .21 : -.21,0,t,'ZYX')
    }
    hub(.136,.26,ink,x,y,-.06)
    hub(.092,.05,0xad683c,x,y,-.165)
    hub(.072,.07,shell,x,y,.095)
  }
  // Air65 II Racing layout. Mounts and camera tilt are illustrative.
  box(.62,.62,.09,ink,0,0,-.045).rotation.z=Math.PI/4
  for(const side of [-1,1]){
    box(.84,.04,.18,ink,0,side*.19,-.16)
    box(.84,.11,.034,ink,0,side*.15,-.25)
    box(.18,.05,.08,shell,side*.707,0,-.03).rotation.z=Math.PI/2
    box(.18,.05,.08,shell,0,side*.707,-.03)
    const rail=new T.CatmullRomCurve3([
      new T.Vector3(-.44,0,0),new T.Vector3(-.24,side*.132,.29),
      new T.Vector3(.08,side*.175,.385),new T.Vector3(.29,side*.16,.27),
      new T.Vector3(.32,side*.16,0)])
    add(new T.TubeGeometry(rail,28,.043,10,false),ink,0,0,0,false)
    hub(.045,.07,gold,.32,side*.16,.032)
  }
  box(.32,.315,.27,ink,.167,0,.22).rotation.y=-.37
  for(const [r,h,color,d] of [[.145,.158,shell,.195],[.128,.042,0x102923,.287],[.086,.022,0x48829a,.311]]){
    const lens=add(new T.CylinderGeometry(r,r,h,32),color,.167+d*Math.cos(.37),0,.22+d*Math.sin(.37))
    lens.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),new T.Vector3(Math.cos(.37),0,Math.sin(.37)))
  }
  box(.85,.028,.028,ink,-.62,0,.21).rotation.y=.39
  box(.34,.047,.047,0xb77546,-.94,0,.345).rotation.y=.39
  body.add(new T.ArrowHelper(new T.Vector3(1,0,0),new T.Vector3(.62,0,.22),.79,0xa22540,.2,.15))
  world.add(body,new T.HemisphereLight(0xffffff,0xc2d6d0,2))
  const sun=new T.DirectionalLight(0xffffff,2.1)
  sun.position.set(4,-3,7);world.add(sun)
  eye.up.set(0,0,1)
  const draw=()=>view.render(world,eye)
  function fit(){eye.position.set(3.3,-4.5,4.45);orbit.update();draw()}
  orbit.addEventListener('change',draw)
  const resize=new ResizeObserver(()=>{
    const w=host.clientWidth,h=host.clientHeight
    if(!w||!h)return
    eye.aspect=w/h;eye.updateProjectionMatrix()
    view.setSize(w,h,false);draw()
  })
  resize.observe(host);fit()
  return {fit,dispose(){
    resize.disconnect()
    orbit.dispose()
    view.dispose()
    view.forceContextLoss()
    view.domElement.remove()
  },pose(t){
    const rad=Math.PI/180
    body.rotation.set((t?.roll_deg||0)*rad,-(t?.pitch_deg||0)*rad,-(t?.yaw_deg||0)*rad,'ZYX')
    draw()
  }}
}
// Independent local pose previews. IDs never enter a hardware request.
const previews=new Map()
$('fleet').ontoggle=()=>{
  if(!$('fleet').open||previews.size) return
  for(const [id,label,n] of [['sim-carrier','Mothership',6],['sim-01','Scout 01',4],
                              ['sim-02','Scout 02',4],['sim-03','Scout 03',4]]){
    const card=document.createElement('section')
    card.dataset.vehicle=id
    card.innerHTML='<div class="row"><label><input type="checkbox"> <b></b></label><small class="end"></small></div><div class="body-view"></div>'
    card.querySelector('b').textContent=label
    $('fleet-cards').append(card)
    const model=airModel(card.querySelector('.body-view'),n)
    const angles={roll_deg:0,pitch_deg:0,yaw_deg:0}
    function refresh(){
      model.pose(angles)
      card.querySelector('small').textContent=Object.values(angles).map(x=>x+'°').join(' / ')
    }
    for(const axis of ['roll','pitch','yaw']){
      const line=document.createElement('label'), slider=document.createElement('input')
      slider.type='range';slider.min=-90;slider.max=90;slider.value=0
      slider.setAttribute('aria-label',label+' '+axis)
      slider.oninput=()=>{angles[axis+'_deg']=Number(slider.value);refresh()}
      line.append(axis,slider);card.append(line)
    }
    const choose=card.querySelector('input')
    choose.onchange=()=>{$('fleet-center').disabled=![...previews.values()].some(item=>item.choose.checked)}
    previews.set(id,{model,choose,center(){
      for(const slider of card.querySelectorAll('input[type=range]')){
        slider.value=0;slider.oninput()
      }
    }})
    refresh()
  }
}
$('fleet-center').onclick=()=>{
  for(const item of previews.values()) if(item.choose.checked) item.center()
}

let airView
$('air-fit').onclick=()=>airView?.fit()

// The installed website and isolated practice server only have the profile.
// Only the loopback dual observer advertises an AIR65 observation endpoint.
let airSession=0, airExpiry, airRequest, airPending
const channelNames=['Roll','Pitch','Throttle','Yaw','Arm']
const airRows=channelNames.map((label,index)=>{
  const row=document.createElement('div')
  row.className='air-channel'
  row.innerHTML='<small></small><span></span><div class="air-track"><i hidden></i></div><b>—</b>'
  row.children[0].textContent='CH'+(index+1)
  row.children[1].textContent=label
  $('air-channels').append(row)
  return row
})
function instrument(id,text,style=''){
  const el=$('air-'+id)
  el.textContent=text
  el.className=style
}
let airObservation, checking=false, freshAir=false, stamp=0
const checkButtons=[]
function updateSticks(){
  for(const button of checkButtons)
    button.disabled=checking || !freshAir || !$('stick-clear').checked
  $('stick-stop').disabled=!checking
}
async function radioRequest(action,observation_id){
  const response=await fetch('/radio',{method:'POST',keepalive:action==='cancel',headers:{'Content-Type':'application/json',
    'X-Skydive':'radio'},body:JSON.stringify({vehicle_id:scout.vehicle_id,action,observation_id,confirmed:!!observation_id}),signal:AbortSignal.timeout(28000)})
  return response.text()
}
$('stick-clear').onchange=updateSticks
$('stick-stop').onclick=async()=>{
  try{await radioRequest('cancel')}catch{$('stick-result').textContent='Cancel not verified · Check the receiver'}
}
for(const axis of ['Roll','Pitch','Yaw']) for(const sign of [-1,1]){
  const button=document.createElement('button')
  button.textContent=axis+(sign<0?' −':' +')
  button.onclick=async()=>{
    // Finish a pending read before asking the radio check to own the USB port.
    const token=airSession
    await airPending
    if(token!==airSession||checking||!freshAir||!$('stick-clear').checked||Date.now()-stamp>2000)return
    const id=airObservation
    checking=true
    $('stick-clear').checked=false
    leaveAir()
    updateSticks()
    $('stick-result').textContent='Checking '+button.textContent+' · USB reserved for verification'
    try{$('stick-result').textContent=await radioRequest(axis.toLowerCase()+(sign<0?'-':'+'),id)}
    catch{$('stick-result').textContent='Result unavailable · Check the receiver'}
    finally{
      checking=false;$('air-toggle').disabled=false;updateSticks()
      if((isScout||swarm)&&!document.hidden) $('air-toggle').click()
    }
  }
  checkButtons.push(button);$('stick-buttons').append(button)
}
$('stick-panel').hidden=!radioBench

function displayAir(t,reason='Profile only',timestamp){
  const rx=t?.receiver
  airView?.pose(t)
  $('air-pose').textContent=t?'Measured attitude · Approximate geometry':'Approximate geometry · Drag to orbit'
  freshAir=rx?.armed===false && t.detected_cells===0 && t.reported_v<1
  stamp=timestamp
  if(!freshAir) $('stick-clear').checked=false
  updateSticks()
  instrument('usb',t?'USB · MSP live':reason,t?'good':'')
  instrument('arm',rx?.armed==null?'Arm state unknown':rx.armed?'ARMED':'Disarmed',
    rx?.armed==null?'':rx.armed?'bad':'good')
  instrument('rx',!rx?'Receiver unknown':rx.rx_loss?'Receiver · Signal lost':'Receiver · Signal present',
    !rx?'':rx.rx_loss?'bad':'good')
  $('air-clock').textContent=t?'USB sample · '+new Date(timestamp).toISOString().slice(11,23)+' UTC':''
  $('air-board').textContent=scout.board
  for(const key of ['roll','pitch','yaw']){
    $('air-'+key).textContent=t?t[key+'_deg'].toFixed(1)+'°':'—'
  }
  $('air-fw').textContent=t?'Betaflight '+t.firmware:'Betaflight · Bench profile'
  $('air-cells').textContent=!t?'—':t.detected_cells?t.detected_cells+'S · '+t.reported_v.toFixed(2)+' V':'No cells detected'
  $('air-tlm').textContent=!rx?'—':rx.telemetry_feature_enabled?'Enabled on FC':'Disabled on FC'
  $('air-vtx').textContent=t?t.transmitter.configured_mhz+' MHz · Configured':'5658 MHz · Bench setting'
  const map=rx?.input_channels
  const armRanges=rx?.switch_ranges.arm
  const arm=armRanges?.length===1?armRanges[0].aux:null
  const order=[map?.roll,map?.pitch,map?.throttle,map?.yaw,arm==null?null:4+arm]
  airRows.forEach((row,i)=>{
    row.children[0].textContent=rx?(order[i]?'CH'+order[i]:'—'):'CH'+(i+1)
    const idx=i===4?(arm==null?null:3+arm):[0,1,3,2][i]
    const us=idx==null||rx?.rx_loss?null:rx?.channels_us?.[idx]
    row.lastElementChild.textContent=us??'—'
    const mark=row.querySelector('i')
    mark.hidden=us==null
    if(us!=null) mark.style.left='calc('+Math.max(0,Math.min(100,(us-1000)/10))+'% - 3px)'
  })
  $('air-note').textContent=!rx?'Bench mapping · No live input values':
    rx.rx_loss?'No radio signal · Fallback values hidden':'Live channels · Receiver order'
}
function leaveAir(){
  airSession++
  airRequest?.abort()
  clearTimeout(airExpiry)
  $('air-toggle').disabled=checking
  $('air-toggle').textContent='Read USB'
  displayAir(null,air65?'USB idle':'Profile only')
}
async function pollAir(token){
  if(token!==airSession || (!isScout&&!swarm)) return
  airRequest=new AbortController()
  const timeout=setTimeout(()=>airRequest.abort(),1500)
  try{
    const res=await fetch('/air65',{cache:'no-store',signal:airRequest.signal})
    const sample=await res.json()
    if(token!==airSession) return
    const ms=sample.received_unix_ns/1e6
    const age=Date.now()-ms
    if(!res.ok || sample.vehicle_id!==scout.vehicle_id || sample.source!=='usb'
       || sample.telemetry?.board!==scout.board || sample.telemetry.craft_name!==scout.craft_name
       || !(age>=-1 && age<2000)){
      displayAir(null,sample.error||'No fresh reading')
    }else{
      clearTimeout(airExpiry)
      airObservation=sample.observation_id
      displayAir(sample.telemetry,null,ms)
      airExpiry=setTimeout(()=>displayAir(null,'Reading expired'),2000-age)
    }
  }catch{
    if(token===airSession) displayAir(null,'USB unavailable')
  }finally{
    clearTimeout(timeout)
  }
  if(token===airSession) setTimeout(()=>{if(token===airSession) airPending=pollAir(token)},450)
}
$('air-toggle').hidden=!air65
$('air-toggle').onclick=()=>{
  if((!isScout&&!swarm)||!air65||checking) return
  if($('air-toggle').textContent==='Pause USB') return leaveAir()
  $('air-toggle').textContent='Pause USB'
  airPending=pollAir(++airSession)
}
document.addEventListener('visibilitychange',()=>{
  if(document.hidden){endDrag();stopScan()}
  if(document.hidden && (isScout||swarm)){
    if(checking) $('stick-stop').click()
    leaveAir()
  }
})

function select(scoutMode,combined=false){
  clearRoute()
  abortSteps()
  if(checking && !combined && !scoutMode) $('stick-stop').click()
  swarm=combined
  $('fleet').hidden=!swarm
  document.body.classList.toggle('swarm',swarm)
  $('swarm').setAttribute('aria-pressed',swarm)
  $('view-switch').hidden=swarm || scoutMode || practice_only || !!demo
  if(scoutMode||swarm) airView??=airModel($('airframe'))
  demo?.leave()
  pilotSession=''
  epoch++
  socket?.close()
  socket=null
  pause()
  isScout=scoutMode
  leaveAir()
  $('air').hidden=!isScout&&!swarm
  $('arm-grid').hidden=isScout
  const mode=$('mode').value
  liveMap.activate(!isScout && mode==='Live')
  $('arm').setAttribute('aria-pressed',!isScout&&!swarm)
  $('scout').setAttribute('aria-pressed',isScout)
  $('mode').hidden=$('servos').hidden=isScout
  $('workspace-link').hidden=isScout || mode!=='Practice' || !!pi || !!peer
  $('local-practice').hidden=!peer || isScout || swarm || mode!=='Practice' || !!demo
  $('axes').hidden=mode!=='Practice'
  $('timeline').hidden=isScout||mode!=='Replay'
  $('title').textContent=swarm?'Swarm':isScout?scout.craft_name:'SO-101 follower'
  $('identity').textContent=swarm?'2 embodiments · Independent controls':isScout?'BETAFPV Air65 II Racing · '+scout.vehicle_id:p.arm_id+' · '+mode
  $('quality').textContent='Provisional alignment'
  $('model').textContent=mode==='Live'?'Digital twin':'Joint schematic'
  $('sensor').textContent='Wrist camera'
  $('hint').textContent='Drag to orbit · Scroll to zoom'+' · Grid 50 mm'
  if(grid) grid.visible=!isScout
  arm.visible=!isScout && mode!=='Live'
  if(isScout){
    last=null
    pilot(null)
    document.body.classList.remove('missing')
  }
  else if(mode==='Replay') replay()
  else if(mode==='Live'){offline();if(pi && streaming) connectStream(epoch);else poll(epoch)}
  else {
    show(null,'Practice · Geometry only')
    if(demo) demo.enter()
    else preview.click()
  }
  if(arm.visible) fit()
}
$('arm').onclick=()=>select(false)
$('scout').onclick=()=>select(true)
$('swarm').onclick=()=>select(false,true)
$('mode').onchange=()=>select(false,swarm)
if(!frames.length){
  $('mode').options[0].disabled=true
  $('mode').value='Practice'
}
if(pi || (agent && physical)) $('mode').value='Live'
if(practice_only){
  $('mode').options[1].disabled=true
  document.title='Northstar · Local simulator'
}
// Switching the presentation must not restart the socket, change the goals or
// synthesize a command. Sequence drafts and any loaded landmarks stay in memory.
const switcher=$('view-switch')
let switching=false
function displayMode(){
  $('stats').replaceChildren()
  document.body.classList.toggle('agent',agent)
  document.body.classList.toggle('details',$('agent-details').checked)
  $('joint-readings').tBodies[0].replaceChildren()
  $('agent-view').setAttribute('aria-pressed',String(agent))
  $('human-view').setAttribute('aria-pressed',String(!agent))
  $('agent-options').hidden=!agent
  $('view-error').textContent=''
  const host=agent?$('path-text'):$('scene')
  host.prepend($('route-label'))
  if(agent) $('path-text').append($('tool'),$('camera-path'),$('alerts'),$('status'))
  else {
    $('servo-title').after($('alerts'),$('status'))
    $('hint').after($('tool'))
    $('history-result').before($('camera-path'))
  }
  previousPath=null
  liveMap.paint()
  previewKit()
  fit()
}
async function switchDisplay(next){
  if(agent===next || switching || dragStart || plan || scanning() || last?.busy?.length) return
  switching=true
  switcher.disabled=true
  clearRoute()
  selectedJoint=null
  hideDial()
  try{
    if(next){
      disposeDisplay()
      airView?.dispose()
      airView=null
      for(const item of previews.values()) item.model.dispose()
      previews.clear()
      $('fleet-cards').replaceChildren()
      $('fleet').open=false
    }
    else await startDisplay()
    agent=next
    history.replaceState(null,'',agent?'#agent':location.pathname)
    displayMode()
  }catch(error){
    console.error(error)
    $('view-error').textContent='View unavailable · '+error.message
  }finally{
    switching=false
    switcher.disabled=false
  }
}
$('agent-view').onclick=()=>switchDisplay(true)
$('human-view').onclick=()=>switchDisplay(false)
const wide=matchMedia('(min-width:1051px)')
function sizeCockpit(){document.body.classList.toggle('wide',wide.matches)}
wide.addEventListener('change',sizeCockpit)
sizeCockpit()
$('agent-details').onchange=()=>document.body.classList.toggle('details',$('agent-details').checked)
$('agent-map').onchange=()=>document.body.classList.toggle('map-open',$('agent-map').checked)
displayMode()
$('mode').disabled=switcher.disabled=false
select(location.hash==='#air65',location.hash==='#swarm')
if(ownership) setupOwnership()
