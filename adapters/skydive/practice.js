// Practice consumes simulation reports. It has no controller or command interface.
import * as T from 'three'
import { createEvidence } from './perception.js'

const $=id=>document.getElementById(id)
const seconds=ms=>(ms/1000).toFixed(3)+' s'
const metres=xyz=>new T.Vector3(...xyz).multiplyScalar(.001)

function clearGroup(group){
  for(const item of group.children){
    item.geometry.dispose()
    item.material.dispose()
  }
  group.clear()
}

// The orbit view and wrist camera share the same articulated mesh transforms.
// The moving POV is a visualization. Only the worker's JPEGs enter perception.
function benchView({wrist,lens},arm,gripper,paper,surface){
  const posts=new T.Group(), path=new T.Group()
  paper.add(posts,path)
  const eye=new T.PerspectiveCamera(
    T.MathUtils.radToDeg(2*Math.atan(lens.height/(2*lens.fy))),lens.width/lens.height,.001,4)
  eye.position.copy(metres(wrist.eye_mm))
  eye.rotation.x=-T.MathUtils.degToRad(wrist.tilt_deg)
  gripper.add(eye)
  const housing=new T.Mesh(new T.BoxGeometry(...wrist.housing_half_mm.map(x=>x/500)),surface())
  housing.position.copy(metres(wrist.housing_center_mm))
  gripper.add(housing)
  const pov=new T.Scene(), copies=[]
  pov.background=new T.Color(0x314750)
  const light=new T.DirectionalLight(0xffffff,2)
  light.position.set(-.5,.25,1)
  pov.add(light,new T.HemisphereLight(0xffffff,0xc7d1db,1.7))
  const table=new T.Mesh(new T.PlaneGeometry(4,4),new T.MeshBasicMaterial({color:0x657985}))
  table.position.z=-.0001
  const grid=new T.GridHelper(4,160,0xb5c6ca,0x8298a3)
  grid.rotation.x=Math.PI/2
  pov.add(table,grid)
  arm.traverse(item=>{
    if(!item.isMesh || item===housing) return
    const color=item.parent===gripper?0xf0be3f:0x363f47
    const copy=new T.Mesh(item.geometry,new T.MeshStandardMaterial({color}))
    copy.matrixAutoUpdate=false
    pov.add(copy)
    copies.push([item,copy])
  })
  const post=new T.Mesh(new T.CylinderGeometry(1,1,1,48),[
    new T.MeshStandardMaterial({color:0x546c5b}),
    new T.MeshBasicMaterial({color:0xf13727}),
    new T.MeshBasicMaterial({color:0x546c5b})
  ])
  post.rotation.x=Math.PI/2
  pov.add(post)
  let renderer
  function render(hit,prediction){
    arm.updateMatrixWorld(true)
    const bodies=new Set(hit?.pairs.flat())
    housing.material.uniforms.kind.value=bodies.has('camera-housing')?1:.25
    for(const [mesh,copy] of copies){
      copy.matrix.copy(mesh.matrixWorld)
      mesh.material.uniforms.kind.value=bodies.has(mesh.parent.name)?1:.25
    }
    if(prediction || !$('wrist').hidden){
      if(!renderer){
        renderer=new T.WebGLRenderer({canvas:$('wrist'),antialias:true})
        renderer.setSize(lens.width,lens.height,false)
      }
      renderer.render(pov,eye)
      if(prediction) prediction.getContext('2d').drawImage(renderer.domElement,0,0,prediction.width,prediction.height)
    }
  }
  function layout(obstacle){
    housing.visible=true
    clearGroup(posts)
    post.visible=!!obstacle
    if(!obstacle) return
    const {radius_mm:r,height_mm:h,x_mm:x,y_mm:y}=obstacle
    post.scale.set(r/1000,h/1000,r/1000)
    post.position.copy(metres([x,y,h/2]))
    const body=new T.Mesh(new T.CylinderGeometry(r/1000,r/1000,h/1000,48),
      new T.MeshBasicMaterial({color:0xb95729,transparent:true,opacity:.55}))
    body.rotation.x=Math.PI/2
    body.position.copy(post.position)
    const cap=new T.Mesh(new T.CircleGeometry(r/1000,48),new T.MeshBasicMaterial({color:0xcf392d}))
    cap.position.copy(metres([x,y,h]))
    posts.add(body,cap)
  }
  // Joint-space plan and measured feedback are separate. A stopped task can
  // have a planned second leg even though it never generated a sample there.
  function route(samples,goals=[],toolAt){
    clearGroup(path)
    if(goals.length>1){
      const planned=[toolAt(goals[0])]
      for(let i=1;i<goals.length;i++){
        const start=goals[i-1], end=goals[i]
        for(let j=1;j<=24;j++) planned.push(toolAt(start.map((v,k)=>v+(end[k]-v)*j/24)))
      }
      const line=new T.Line(new T.BufferGeometry().setFromPoints(planned),
        new T.LineDashedMaterial({color:0x36569b,dashSize:.005,gapSize:.003}))
      line.computeLineDistances()
      path.add(line)
      for(let i=0;i<planned.length;i+=24){
        const node=new T.Mesh(new T.SphereGeometry(.005,12,10),
          new T.MeshBasicMaterial({color:0x36569b,wireframe:true}))
        node.position.copy(planned[i])
        path.add(node)
      }
    }
    if(samples.length<2) return
    for(let i=1;i<samples.length;i++){
      const a=metres(samples[i-1].tool_mm), b=metres(samples[i].tool_mm)
      if(a.equals(b)) continue
      const segment=new T.Mesh(new T.TubeGeometry(new T.LineCurve3(a,b),1,.0018,6,false),
        new T.MeshBasicMaterial({color:0x178f86}))
      segment.userData.at=samples[i].at_ms
      path.add(segment)
    }
  }
  function progress(ms){
    for(const item of path.children) item.visible=(item.userData.at ?? 0)<=ms
  }
  function includeBench(box){
    box.expandByObject(posts).expandByObject(path)
  }
  function leave(){
    layout(null)
    housing.visible=false
    route([])
    for(const [mesh] of copies) mesh.material.uniforms.kind.value=.25
  }
  return {render,layout,route,progress,includeBench,leave}
}

const reasons={
  blocked_goal:'Goal blocked',blocked_start:'Start blocked',need_observation:'Another view needed',
  scene_changed:'Post moved',search_exhausted:'No route found',preflight_failed:'Simulation check failed',
  path_changed:'Route changed',joint_limit:'Joint limit reached',contact:'Contact detected',
  missed_waypoint:'Waypoint missed',invalid_feedback:'Invalid feedback',stale_feedback:'Stale feedback'
}
function collisionText(hit){
  return hit.pairs.map(pair=>pair.map(name=>name.replace('post-0','post').replaceAll('_',' ')).join(' / ')).join(' · ')
}

export function createPractice({bench,profile,arm,gripper,paper,sliders,poseDegrees,degreesFromCounts,fit,draw,surface}){
  const scene=()=>$('scenario').value
  const fixture=()=>bench.scenes[scene()] || bench.wrist
  const counts=()=>sliders.map(slider=>Number(slider.value))
  const readings=sliders.map((slider,i)=>{
    const label=document.createElement('span')
    label.className='reading'
    label.hidden=true
    label.innerHTML='<span>J'+(i+1)+' · Model angle</span><b></b>'
    slider.parentElement.append(label)
    slider.addEventListener('input',()=>{ if(active) reset(true) })
    return label
  })
  let active=false, view, edited=false, pending, result, animation, clock=0, inspecting=false
  const evidence=createEvidence(bench.lens,ms=>{
    pause()
    if(result.samples.length) seek(ms)
  },(goal,canvas)=>{
    // Render a suggestion once, before restoring the measured pose below.
    poseDegrees(goal)
    view.render(null,canvas)
  })
  function status(title,detail,tone=''){
    $('verdict').dataset.tone=tone
    $('verdict').classList.toggle('summary',!!result)
    $('verdict').textContent=title
    $('route-detail').textContent=detail
  }
  function show(angles,label,ms=0,hit=null){
    const image=hit?null:result?.images.findLast(frame=>frame.at_ms<=ms)
    evidence.show(result,image)
    view.progress(ms)
    poseDegrees(angles)
    readings.forEach((el,i)=>el.lastElementChild.textContent=Number(angles[i].toFixed(1))+'°')
    $('legend').textContent=label
    const exact=image && $('decision').getAttribute('aria-pressed')==='true'
    $('decision').hidden=!image
    $('wrist').hidden=!!exact
    $('photo').hidden=!exact
    if(exact && $('photo').getAttribute('src')!==image.image) $('photo').src=image.image
    $('stamp').textContent=exact?seconds(image.at_ms):seconds(ms)
    $('source').textContent=exact?'Decision JPEG · Held until the next observation':
      'Simulated POV · Gripper mount · '+bench.lens.width+' × '+bench.lens.height
    view.render(hit)
    draw()
  }
  function pause(){
    cancelAnimationFrame(animation)
    animation=null
    $('motion').textContent='Play'
  }
  function seek(ms){
    inspecting=false
    $('inspect').textContent='Show obstruction'
    clock=ms
    $('position').value=ms
    const sample=result.samples.findLast(s=>s.at_ms<=ms)
    $('elapsed').textContent=seconds(sample.at_ms)+' / '+seconds($('position').max)
    describe(result,sample.at_ms)
    show(sample.measured_deg,'SIMULATED · '+sample.phase.toUpperCase(),sample.at_ms)
  }
  function play(){
    const end=Number($('position').max)
    if(inspecting || clock>=end) seek(0)
    let last=performance.now()
    function tick(now){
      const next=Math.min(end,clock+Math.max(0,now-last)*Number($('speed').value))
      last=now
      if(result.samples.findLast(s=>s.at_ms<=next)?.at_ms>clock) seek(next)
      else clock=next
      if(next>=end) pause()
      else animation=requestAnimationFrame(tick)
    }
    $('motion').textContent='Pause'
    animation=requestAnimationFrame(tick)
  }
  $('motion').onclick=()=>animation?pause():play()
  $('position').oninput=()=>{ pause();seek(Number($('position').value)) }
  function restore(){
    if(result?.samples.length) seek(clock)
    else {
      inspecting=false
      $('inspect').textContent='Show obstruction'
      if(result) describe(result,0)
      show(fixture().start_deg,'SIMULATED · START')
    }
  }
  $('decision').onclick=()=>{
    $('decision').setAttribute('aria-pressed',$('decision').getAttribute('aria-pressed')!=='true')
    restore()
  }
  $('inspect').onclick=()=>{
    pause()
    if(inspecting){ restore();return }
    inspecting=true
    const hit=result.direct_obstruction || result.obstruction
    $('inspect').textContent='Back to preview'
    $('decision').setAttribute('aria-pressed','false')
    show(hit.at_deg,'MARGIN VIOLATION · DIRECT PATH',0,hit)
    $('route-now').hidden=true
    $('stamp').textContent='Inspection'
  }
  function invalidate(){
    pause()
    pending?.abort()
    pending=null
    result=null
    clock=0
    inspecting=false
    evidence.clear()
    view.route([])
    $('clear-preview').hidden=$('route-now').hidden=true
    $('route-now').textContent=''
    $('plan').disabled=false
    $('plan').textContent='Check path'
    $('inspect').hidden=$('transport').hidden=$('decision').hidden=true
    $('inspect').textContent='Show obstruction'
    $('decision').setAttribute('aria-pressed','false')
    $('photo').removeAttribute('src')
  }
  function reset(custom=false){
    invalidate()
    edited=custom
    $('restore-target').hidden=!edited
    const fixed=!bench.scenes[scene()]
    const f=fixture()
    const a=profile.assumptions
    sliders.forEach((slider,i)=>{
      slider.disabled=fixed
      if(!edited){
        slider.value=Math.round(profile.center_count+(f.goal_deg[i]-a.model_deg_at_center[i])
          *profile.counts_per_turn/360/a.positive_count_direction[i])
        slider.oninput()
      }
    })
    $('status').textContent=fixed?'Fixed wrist comparison':'Goal counts · adjustable'
    $('practice-key').textContent=fixed?'The four wrist layouts share the same start and goal. Switch to a known geometry scene to edit targets.':
      'Sliders set the goal in encoder counts. Preview combined pose shows only the endpoint. Check path simulates from the scenario start.'
    let obstacle=f.posts?.[0]
    if(fixed){
      const [x_mm,y_mm]=f.layouts_xy_mm[scene()]
      obstacle={x_mm,y_mm,height_mm:f.post_height_mm,radius_mm:f.post_radius_mm}
    }
    view.layout(obstacle)
    status(edited?'Target changed':'Ready to simulate',fixed?
      'Astra will locate the red cap from a wrist image and recheck it at each waypoint.':
      'Check the whole arm against the table, itself and any post. The preview uses a '+bench.clearance_mm+' mm margin.')
    restore()
    if(!custom) fit()
  }
  $('scenario').onchange=()=>reset()
  $('restore-target').onclick=()=>reset()
  $('clear-preview').onclick=()=>reset(edited)
  function target(){
    invalidate()
    const goal=edited?degreesFromCounts(counts()):fixture().goal_deg
    status('Pose only','The path to this target has not been checked.','warn')
    show(goal,'TARGET · UNCHECKED')
    fit()
  }
  function describe(report,ms){
    const hit=report.direct_obstruction || report.obstruction
    const finished=ms>=(report.samples.at(-1)?.at_ms ?? 0)
    const stopped=report.reason!=='reached'
    const legs=report.execution?.legs.filter(leg=>leg.at_ms<=ms).length || 0
    const planned=Math.max(0,report.route_deg.length-1)
    const detail=[]
    if(hit) detail.push('Within '+report.clearance_mm+' mm on the direct path · '+collisionText(hit))
    const problem=report.views?.findLast(v=>v.at_ms<=ms)?.problem
    if(problem) detail.push(problem)
    detail.push(planned?'Blue dashes · planned route  /  Teal · measured path':'No movement simulated')
    const progress=$('route-now')
    progress.hidden=false
    progress.dataset.stopped=finished && stopped
    progress.textContent=(finished && stopped?'Stopped · ':'')+(planned?
      legs+' / '+planned+(planned===1?' leg':' legs')+' completed':'No route')
    const path=hit?'Detour':'Direct path'
    status(stopped?(reasons[report.reason] || 'Stopped'):path+' verified',
      detail.join('  ·  '),stopped?'stop':'')
  }
  function present(report){
    const hit=report.direct_obstruction || report.obstruction
    $('inspect').hidden=!hit
    $('clear-preview').textContent='Reset preview'
    view.route(report.samples,report.route_deg,angles=>{
      poseDegrees(angles)
      return gripper.localToWorld(new T.Vector3(...bench.tool_m))
    })
    $('transport').hidden=report.samples.length<2
    if(report.samples.length){
      $('position').max=report.samples.at(-1).at_ms
      seek(0)
    }else restore()
    fit()
    if(!$('transport').hidden) play()
  }
  $('plan').onclick=async()=>{
    invalidate()
    const request={scene:scene()}
    if(edited) request.goal_counts=counts()
    const controller=pending=new AbortController()
    $('clear-preview').hidden=false
    $('clear-preview').textContent='Cancel'
    $('plan').disabled=true
    $('plan').textContent='Checking…'
    status('Running MuJoCo','Testing the direct path and checking simulated joint feedback.')
    restore()
    try{
      const response=await fetch('/practice/preview',{method:'POST',
        headers:{'Content-Type':'application/json','X-Skydive':'practice'},
        body:JSON.stringify(request),signal:controller.signal})
      const report=await response.json()
      if(controller!==pending) return
      if(!response.ok) throw Error(report.error || 'Preview unavailable.')
      if(report.simulation!==true || report.motion_permitted!==false || report.arm_id!==profile.arm_id ||
          report.scene!==request.scene || report.profile!==bench.id) throw Error('Unexpected simulation report.')
      result=report
      present(report)
    }catch(error){
      if(controller!==pending) return
      invalidate()
      restore()
      status('Preview unavailable',error.message,'stop')
    }finally{
      if(controller===pending){
        pending=null
        $('plan').disabled=false
        $('plan').textContent='Check path'
      }
    }
  }
  function enter(){
    active=true
    view??=benchView(bench,arm,gripper,paper,surface)
    $('practice').hidden=$('practice-key').hidden=$('tool').hidden=false
    $('diagnostic-key').hidden=$('empty').hidden=$('signal').hidden=true
    $('model').textContent='Digital twin'
    $('sensor').textContent='Wrist camera'
    $('servo-title').textContent='Joint targets'
    $('access').textContent='ASTRA　 /　 SIMULATION ONLY'
    for(const el of readings) el.hidden=false
    reset()
  }
  function leave(){
    if(!active) return
    active=false
    invalidate()
    view.leave()
    $('practice').hidden=$('practice-key').hidden=$('wrist').hidden=true
    $('diagnostic-key').hidden=false
    $('servo-title').textContent='Servo diagnostics'
    for(const el of readings) el.hidden=true
    for(const slider of sliders) slider.disabled=false
  }
  return {get active(){return active},enter,leave,target,includeBench:box=>view.includeBench(box)}
}
