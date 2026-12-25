// This scene has its own camera, coordinate frame and controls. There is no
// transform from relative stereo units to the simulated arm's millimetres.
import * as T from 'three'
import { OrbitControls } from './orbit.js'

const $=id=>document.getElementById(id)
const seconds=ms=>(ms/1000).toFixed(3)+' s'
const reasons={
  missing_surface:'Move sideways to check areas with missing depth.',
  check_disagreement:'Compare an overlapping view where the map disagrees.',
  reveal_marker:'Look around the jaw to see the whole marker again.',
  need_observation:'The marker cannot be located. Another observation is needed.',
  scene_changed:'The marker moved outside the estimate.',
  clearance_unresolved:'The approach to another view is unresolved.',
  no_checked_view:'No candidate view passed the motion checks.',
  budget_exhausted:'The observation budget is exhausted.',
  view_checked:'The current evidence meets the viewing check.'
}

// Each supported patch stores a centre, two tangent half-vectors and RGBA8.
// Orient the first camera right, up, back for the viewer. No depth is filled in.
function patches(snapshot){
  const n=snapshot.patch_count
  const bytes=Uint8Array.from(atob(snapshot.patches_b64),c=>c.charCodeAt(0))
  if(!Number.isSafeInteger(n) || n<1 || bytes.length!==n*40) throw Error('Invalid patch count')
  const data=new DataView(bytes.buffer)
  const xyz=new Float32Array(n*12), rgb=new Float32Array(n*12)
  const indices=new Uint32Array(n*6), color=new T.Color()
  for(let i=0;i<n;i++){
    const base=i*40, k=i*4
    color.setRGB(bytes[base+36]/255,bytes[base+37]/255,bytes[base+38]/255,T.SRGBColorSpace)
    for(let j=0;j<4;j++){
      color.toArray(rgb,3*(k+j))
      for(let a=0;a<3;a++){
        const offset=base+a*4
        const p=data.getFloat32(offset,true), u=data.getFloat32(offset+12,true), v=data.getFloat32(offset+24,true)
        const value=p+(j===0 || j===3?-u:u)+(j<2?-v:v)
        if(!Number.isFinite(value)) throw Error('Invalid relative position')
        xyz[3*(k+j)+a]=a===0?value:-value
      }
    }
    indices.set([k,k+1,k+2,k,k+2,k+3],i*6)
  }
  const geometry=new T.BufferGeometry()
  geometry.setAttribute('position',new T.BufferAttribute(xyz,3))
  geometry.setAttribute('color',new T.BufferAttribute(rgb,3))
  geometry.setIndex(new T.BufferAttribute(indices,1))
  geometry.computeBoundingSphere()
  return geometry
}

function relativeMap(){
  const canvas=$('map')
  const camera=new T.PerspectiveCamera(39,1,.001,1000)
  const scene=new T.Scene()
  const material=new T.MeshBasicMaterial({vertexColors:true,side:T.DoubleSide})
  const controls=new OrbitControls(camera,canvas)
  let mesh,renderer
  function draw(){
    if(mesh && !canvas.hidden) renderer.render(scene,camera)
  }
  function fit(){
    if(!mesh || !canvas.clientWidth || !canvas.clientHeight) return
    const {center,radius}=mesh.geometry.boundingSphere
    const distance=Math.max(radius,.001)*3/Math.min(1,camera.aspect)
    controls.target.copy(center)
    camera.position.copy(center).addScaledVector(new T.Vector3(.32,.18,1).normalize(),distance)
    camera.near=distance/1000
    camera.far=distance*100
    camera.updateProjectionMatrix()
    controls.update()
    draw()
  }
  function resize(){
    if(!mesh || !canvas.clientWidth || !canvas.clientHeight) return
    renderer.setSize(canvas.clientWidth,canvas.clientHeight,false)
    camera.aspect=canvas.clientWidth/canvas.clientHeight
    fit()
  }
  controls.addEventListener('change',draw)
  new ResizeObserver(resize).observe(canvas)
  $('map-fit').onclick=fit
  function clear(){
    if(mesh){
      mesh.removeFromParent()
      mesh.geometry.dispose()
      mesh=null
      renderer.clear()
    }
    canvas.hidden=$('map-fit').hidden=true
    $('map-empty').hidden=false
    $('map-count').textContent=$('map-warning').textContent=$('map-time').textContent=''
    delete canvas.dataset.patches
  }
  function replace(frame){
    clear()
    const s=frame.surface
    $('map-time').textContent=seconds(frame.at_ms)
    $('map-reason').textContent=frame.surface_error || 'A second overlapping view is needed.'
    if(!s) return
    if(s.frame!=='first_camera_right_down_forward' || s.units!=='initial_baseline'){
      $('map-reason').textContent='Unrecognized map coordinates.'
      return
    }
    $('map-count').textContent=s.landmark_count.toLocaleString()+' landmarks · '+s.patch_count.toLocaleString()+' patches'
    $('map-warning').textContent=[s.disputed?'Disputed evidence':'',s.stale?'Stale evidence':''].filter(Boolean).join(' · ')
    canvas.dataset.patches=s.patch_count
    if(!s.patch_count){
      if(s.status!=='first_view') $('map-reason').textContent=s.reason || 'No supported surface pairs.'
      return
    }
    try{
      renderer??=new T.WebGLRenderer({canvas,antialias:true,alpha:true})
      renderer.setPixelRatio(Math.min(devicePixelRatio,2))
      mesh=new T.Mesh(patches(s),material)
      scene.add(mesh)
      canvas.hidden=$('map-fit').hidden=false
      $('map-empty').hidden=true
      resize()
    }catch{
      clear()
      $('map-reason').textContent='Could not display this reconstruction.'
    }
  }
  return {clear,replace}
}

export function createEvidence(lens,jump,renderProposal){
  const map=relativeMap()
  let current
  function clear(){
    current=null
    map.clear()
    $('evidence').hidden=$('reconstruction').hidden=$('predicted').hidden=true
    $('exposure').removeAttribute('src')
    $('exposures').replaceChildren()
    $('predicted').getContext('2d').clearRect(0,0,400,300)
    for(const id of ['observation-note','observation-problem','proposal-title','proposal-reason','proposal-pose','proposal-note']){
      $(id).textContent=''
    }
    delete $('evidence').dataset.atMs
    delete $('evidence').dataset.reason
  }
  function show(report,frame){
    if(current===frame || (!current && !frame)) return
    if(!frame){clear();return}
    current=frame
    $('evidence').hidden=$('reconstruction').hidden=false
    $('evidence').dataset.atMs=frame.at_ms
    $('exposure').src=frame.image
    const i=report.images.indexOf(frame)
    const observed=report.views[i]
    $('observation-problem').textContent=observed.problem || ''
    $('observation-note').textContent='JPEG at '+seconds(frame.at_ms)+' · Held until the next observation'
    $('exposures').replaceChildren(...report.images.map((image,j)=>{
      const button=document.createElement('button')
      button.textContent=seconds(image.at_ms)
      button.setAttribute('aria-pressed',i===j)
      button.onclick=()=>jump(image.at_ms)
      return button
    }))
    const paired=item=>item?.simulation===true && item.motion_permitted===false &&
      item.at_ms===frame.at_ms && item.vehicle_id===lens.vehicle_id &&
      item.camera_id===lens.camera_id && item.calibration===lens.calibration
    map.replace(paired(frame.surface)?frame:{...frame,surface:null,
      surface_error:frame.surface_error || 'No paired surface snapshot.'})
    const v=paired(frame.viewpoint)?frame.viewpoint:null
    const goal=v?.viewpoint_deg
    $('evidence').dataset.reason=v?.reason || 'unavailable'
    $('proposal-title').textContent=goal?'Proposed view':'No view proposed'
    $('proposal-reason').textContent=v?(reasons[v.reason] || v.reason):frame.viewpoint_error || 'No paired proposal.'
    $('predicted').hidden=!goal
    $('proposal-pose').textContent=goal?'J1–J6 · '+goal.map(n=>Number(n.toFixed(1))+'°').join(' / '):''
    $('proposal-note').textContent=goal?'Rendered prediction · Advisory only · No movement':''
    if(goal) renderProposal(goal,$('predicted'))
  }
  return {clear,show}
}
