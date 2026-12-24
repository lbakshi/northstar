import * as T from 'three'
import { OrbitControls } from './orbit.js'
import { STLLoader } from './loader.js'

const $ = id => document.getElementById(id)
const {profile:p, links, frames, scout, pi, physical} = await (await fetch('/config')).json()
const names = Object.keys(p.saved)
const scene = new T.Scene(), renderer = new T.WebGLRenderer({antialias:true, alpha:true})
$('scene').append(renderer.domElement)
renderer.setPixelRatio(Math.min(devicePixelRatio,2))
const camera = new T.PerspectiveCamera(38,1,.002,8)
camera.up.set(0,0,1)
const controls = new OrbitControls(camera,renderer.domElement)
const grid = new T.GridHelper(2,40,0x899fb2,0xc9d6df)
grid.material.transparent=true
grid.material.opacity=.52
grid.rotation.x = Math.PI/2
const light = new T.DirectionalLight(0xffffff,2.6)
light.position.set(2,-3,4)
scene.add(grid,light,new T.HemisphereLight(0xffffff,0xb7cbe5,1.8))
const arm = new T.Group(), drone = new T.Group()
scene.add(arm,drone)
const loader = new STLLoader(), assets = new Map(), joints = [], motors = []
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
  if(i) joints.push([parent,parent.quaternion.clone()])
  for(const part of link.parts){
    const motor = part.mesh.startsWith('sts')
    const material = new T.MeshStandardMaterial({color:motor?0x3b566e:0xadc4d5,
      transparent:true,opacity:motor ? .95 : .46,depthWrite:motor})
    if(motor) motors[i] = material
    if(!assets.has(part.mesh)) assets.set(part.mesh,loader.loadAsync('/'+part.mesh+'.stl'))
    const container = parent
    assets.get(part.mesh).then(g=>{
      const mesh=mount(container,part,new T.Mesh(g,material))
      if(!motor) mesh.add(new T.LineSegments(new T.EdgesGeometry(g,42),
        new T.LineBasicMaterial({color:0x456078,transparent:true,opacity:.48})))
    })
  }
}
await Promise.all(assets.values())

// Topology only. No measured scout dimensions in the USB profile.
function piece(shape,x,y,color){
  const mesh = new T.Mesh(shape,new T.MeshStandardMaterial({color}))
  mesh.position.set(x,y,.04)
  drone.add(mesh)
}
piece(new T.BoxGeometry(.09,.18,.064),0,0,0x486176)
for(const x of [-.09,.09]) for(const y of [-.09,.09]){
  piece(new T.TorusGeometry(.086,.009,12,64),x,y,0xdbe7ec)
  piece(new T.BoxGeometry(.15,.018,.012),x,y,0x658aa0)
}
let isScout=false, timer, epoch=0, last=null
const draw = ()=>{
  renderer.render(scene,camera)
  const overlay=$('leaders')
  if(isScout || !arm.visible){overlay.replaceChildren();return}
  const w=overlay.clientWidth,h=overlay.clientHeight
  const points=joints.map(([j],i)=>{
    const p=j.getWorldPosition(new T.Vector3()).project(camera)
    return {i,x:(p.x+1)*w/2,y:(1-p.y)*h/2,z:p.z}
  }).filter(({x,y,z})=>x>0&&x<w&&y>0&&y<h&&Math.abs(z)<1)
  const groups=[points.filter(p=>p.x<w/2),points.filter(p=>p.x>=w/2)]
  const shapes=[]
  groups.forEach((group,side)=>{
    const end=side?w-32:32
    group.sort((a,b)=>a.y-b.y)
    let lastY=43
    group.forEach(({i,x,y},index)=>{
      const yy=Math.min(h-20-(group.length-index-1)*28,Math.max(lastY+28,y))
      lastY=yy
      const color=motors[i].userData.signal || '#506b80'
      const elbow=end+(side?-1:1)*Math.max(24,Math.abs(x-end)*.56)
      shapes.push(`<g stroke="${color}" fill="#fff">
        <path d="M${x},${y} L${elbow},${yy} H${end}" fill="none" opacity=".72"/>
        <circle cx="${x}" cy="${y}" r="3.5"/>
        <rect x="${end-16}" y="${yy-10}" width="32" height="20" rx="3"/>
        <text x="${end}" y="${yy+4}" text-anchor="middle" stroke="none" fill="${color}">J${i+1}</text></g>`)
    })
  })
  overlay.innerHTML=shapes.join('')
}

function fit(){
  const box = new T.Box3().setFromObject(isScout?drone:arm)
  box.getCenter(controls.target)
  const radius = box.getSize(new T.Vector3()).length()/2
  camera.position.copy(controls.target).addScaledVector(
    new T.Vector3(.65,-1,.55).normalize(),radius*(document.body.classList.contains("missing") && camera.aspect>1.4 ? 2.34 : 2.85)/Math.min(camera.aspect,1))
  controls.update()
  draw()
}
$('reset').onclick=fit
controls.addEventListener('change',draw)
new ResizeObserver(()=>{
  const {clientWidth:w,clientHeight:h}=$('scene')
  renderer.setSize(w,h,false)
  camera.aspect=w/h
  camera.updateProjectionMatrix()
  fit()
}).observe($('scene'))

function pose(counts){
  const a=p.assumptions
  joints.forEach(([joint,neutral],i)=>{
    const degrees=a.model_deg_at_center[i]+a.positive_count_direction[i]*
      (counts[i]-p.center_count)*360/p.counts_per_turn
    joint.quaternion.copy(neutral)
    joint.rotateZ(T.MathUtils.degToRad(degrees))
  })
}
let sentGeneration='', pilotSession='', watching=false
const offsets=names.map(name=>{
  const label=document.createElement('label')
  label.textContent=name.replace('_',' ')
  const input=document.createElement('input')
  Object.assign(input,{type:'number',min:-20,max:20,value:0,required:true})
  input.oninput=()=>{ $('clear').checked=false; buttons() }
  label.append(input)
  $('offsets').append(label)
  return input
})
function zero(){
  offsets.forEach(input=>input.value=0)
  $('clear').checked=false
  buttons()
}
$('zero').onclick=zero
$('clear').onchange=buttons
function buttons(){
  const passive=last?.state==='Passive'
  $('send').textContent=passive?'Engage measured hold':'Send group'
  $('send').disabled=!(last?.pilot && last.generation && sentGeneration!==last.generation &&
    $('clear').checked && Date.now()-last.capture<700 && !last.faults.some(Boolean) &&
    (passive || (last.state==='Holding' && offsets.every(i=>i.validity.valid) &&
      offsets.some(i=>Number(i.value)))))
  offsets.forEach(input=>input.disabled=passive || !last?.pilot || last.state!=='Holding')
  $('clear').disabled=!last?.pilot || !last.generation || !['Passive','Holding'].includes(last.state)
}
const pilotWindow=crypto.randomUUID()
async function post(body){
  const response=await fetch('/pilot',{method:'POST',headers:{'Content-Type':'application/json',
    'X-Skydive':'pilot','X-Pilot-Window':pilotWindow},body:JSON.stringify(body),signal:AbortSignal.timeout(1000)})
  const message=await response.text()
  if(!response.ok) throw Error(message)
  return message
}
$('stop').onclick=async()=>{
  zero()
  try{ $('receipt').textContent=await post({action:'stop'}) }
  catch{ $('receipt').textContent='Stop unconfirmed · check local controller' }
}
$('send').onclick=async()=>{
  buttons()
  if($('send').disabled) return
  const {generation,capture,row,state}=last
  sentGeneration=generation
  const delta=offsets.map(i=>Number(i.value))
  zero()
  try{
    $('receipt').textContent=await post({action:state==='Passive'?'engage':'move',
      generation,capture,pose:row[0],goals:row[1],delta})
  }catch(e){ $('receipt').textContent='Check controller · '+e.message }
}
function pilot(sample){
  const enabled=!!sample?.pilot
  $('pilot').hidden=!enabled && !(physical && !isScout && $('mode').value==='Live')
  $('stop').disabled=!enabled && !physical
  $('access').textContent=enabled?'ASTRA　 /　 PHYSICAL PILOT':'ASTRA　 /　 READ ONLY'
  if(!enabled || sample.generation!==pilotSession){
    zero()
    pilotSession=enabled?sample.generation:''
  }
  $('drive').textContent=enabled?sample.state:'Offline'
  $('feedback').textContent=enabled?sample.result:'Command link unavailable'
  if(enabled && sample.generation && !watching && !document.hidden){
    watching=true
    post({action:'watch',generation:sample.generation,capture:sample.capture})
      .catch(()=>{}).finally(()=>watching=false)
  }
  buttons()
}
function show(sample,message='No fresh paired sample'){
  last=sample
  pilot(sample)
  const missing=!sample && !isScout && $('mode').value==='Live'
  document.body.classList.toggle('missing',missing)
  $('signal').hidden=!!sample
  $('signal').textContent=missing?'Wrist feed unavailable':isScout?'No flight data':'Practice mode'
  $('source').hidden=!$('timeline').hidden
  $('source').textContent=isScout?'USB profile · No live link':missing?'No recent camera or joint sample':
    sample?'Wrist camera · Paired observation':'Camera off · Geometry preview'
  $('legend').textContent=isScout?'Airframe reference':missing?'REFERENCE ONLY · Pose unknown':
    sample?($('mode').value==='Replay'?'RECORDED POSE':'MEASURED POSE'):'PRACTICE POSE'
  $('feedback').classList.toggle('danger',sample?.state==='Stopped'||sample?.state==='Stop requested')
  $('alerts').classList.toggle('fatal',!!sample?.faults?.some(Boolean))
  $('photo').hidden=!sample
  $('empty').hidden=!!sample
  $('empty').textContent=message
  $('stamp').textContent=sample?new Date(sample.ms).toISOString().replace('T',' '):missing?'NO SIGNAL':''
  $('stats').replaceChildren()
  $('alerts').textContent=''
  $('status').textContent=sample?.torque?'Torque · '+sample.torque.map(x=>x?'ON':'OFF').join(' / '):
    sample?'Raw observations':missing?'6 / 6 joint readings missing':'Geometry only'
  motors.forEach(m=>{
    m.userData.signal=''
    m.color.setHex(0x3b566e)
    m.opacity=missing ? .65 : .95
  })
  if(!sample){
    if(missing) $('stats').innerHTML=names.map((name,i)=>
      `<div class="absent"><small>J${i+1}</small>　${name.replace('_',' ')}<small>— No data</small></div>`).join('')
    $('photo').removeAttribute('src')
    draw()
    return
  }
  $('photo').src=sample.image
  if(sample.capture) $('stamp').textContent+=' · '+Math.round(Date.now()-sample.capture)+' ms'
  const [counts,goals,raw,temp,current]=sample.row
  pose(counts)
  const warnings=[]
  names.forEach((name,i)=>{
    const load=raw[i]&1023
    const flags=[]
    if(sample.faults?.[i]) flags.push('fault')
    if(temp[i]>=60||temp[i]<5) flags.push('temperature')
    if(load>=120) flags.push('load')
    const card=document.createElement('article')
    if(flags.length){
      const fault=sample.faults?.[i]
      motors[i].userData.signal=fault?'#b31d35':'#af5000'
      motors[i].color.setHex(fault?0xe52139:0xf0780c)
      card.className=fault?'hot fault':'hot'
      warnings.push('J'+(i+1)+' '+flags.join(' + '))
    }
    card.innerHTML=`<small>J${i+1}</small>　${name.replace('_',' ')}<br>
      <b>${temp[i]}°C</b>　Load ${load}
      <div class="bar"><div style="width:${Math.min(load/1.5,100)}%"></div></div>
      <small>${counts[i]} ct　Δ ${goals[i]-counts[i]}　I ${current[i]}</small>`
    $('stats').append(card)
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
preview.onclick=()=>{pose(sliders.map(s=>Number(s.value)));fit()}
$('axes').append(preview)

async function poll(token){
  let sample
  try{
    sample=await (await fetch('/live',{signal:AbortSignal.timeout(1200)})).json()
    if(sample) {
      const image=new Image()
      image.src=sample.image
      await image.decode()
    }
  }catch{ sample=null }
  if(token!==epoch) return
  if(sample && fresh(sample)){
    const initial=!last
    arm.visible=true
    show(sample)
    if(initial) fit()
  }else if(!last || !fresh(last)) offline()
  setTimeout(()=>poll(token),180)
}
function fresh(s){
  return [s.ms,s.capture].every(t=>Date.now()>=t && Date.now()-t<2000)
}
function offline(){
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
  if(!isScout && $('mode').value==='Live' && last && !fresh(last)) offline()
},100)
function select(scoutMode){
  pilotSession=''
  epoch++
  pause()
  isScout=scoutMode
  const mode=$('mode').value
  $('arm').setAttribute('aria-pressed',!isScout)
  $('scout').setAttribute('aria-pressed',isScout)
  $('mode').hidden=$('servos').hidden=isScout
  $('axes').hidden=mode!=='Practice'
  $('timeline').hidden=isScout||mode!=='Replay'
  $('title').textContent=isScout?scout.craft_name:'SO-101 follower'
  $('identity').textContent=isScout?scout.vehicle_id+' · USB v'+scout.revision:p.arm_id+' · '+mode
  $('quality').textContent=isScout?'Schematic · no scale':'Provisional alignment'
  $('model').textContent=isScout?'Airframe':'Joint schematic'
  $('sensor').textContent=isScout?'Flight controller':'Wrist camera'
  $('hint').textContent='Drag to orbit · Scroll to zoom'+(isScout?'':' · Grid 50 mm')
  drone.visible=isScout
  grid.visible=!isScout
  arm.visible=!isScout && mode!=='Live'
  if(isScout) show(null,scout.board+' · No feed connected')
  else if(mode==='Replay') replay()
  else if(mode==='Live'){offline();poll(epoch)}
  else {
    show(null,'Practice · Geometry only')
    preview.click()
  }
  if(isScout||arm.visible) fit()
}
$('arm').onclick=()=>select(false)
$('scout').onclick=()=>select(true)
$('mode').onchange=()=>select(false)
if(!frames.length){
  $('mode').options[0].disabled=true
  $('mode').value='Practice'
}
if(pi) $('mode').value='Live'
select(false)
