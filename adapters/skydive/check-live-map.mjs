// Entirely local, synthetic Live fixture. No Pi, pilot endpoint or network.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {resolve} from 'node:path'
import {chromium} from 'playwright-core'
import * as T from 'three'

const here=fileURLToPath(new URL('.',import.meta.url))
const root=resolve(here,'../..')
const read=name=>readFileSync(resolve(root,name))
// Exercise the actual image matching and ray intersection functions without a
// browser or hardware. The browser fixture below covers their Live wiring.
const source=read('adapters/skydive/app.js').toString()
const sweep=Function('T',source.slice(source.indexOf('function cameraSweep('),source.indexOf('const kitBoxes='))+';return cameraSweep')(T)
const box=new T.Box3(new T.Vector3(-.005,.06,-.01),new T.Vector3(.005,.07,.01))
const around=([deg])=>new T.Matrix4().makeRotationZ(deg*Math.PI/180)
const probe=(a,b,y)=>sweep([a],[b],around,[{box,name:'kit'}],[new T.Vector3(0,y,0)])
assert.equal(probe(-90,-90,.065).hit.gap>0,true)
assert.equal(probe(90,90,.065).hit.gap>0,true)
assert.equal(probe(-90,90,.065).hit.gap,0,'wrist arc crosses obstacle between separated endpoints')
assert(Math.abs(probe(0,0,.085).hit.gap-.015)<1e-8)
assert.equal(probe(0,0,.5).hit,null)
const geometry=source.slice(source.indexOf('  function features(rgba,'),source.indexOf('  // A rolling display cache'))
assert(geometry.includes('function triangulate'))
const {features,matches,triangulate,wristSurface}=Function('T',`const size=160;${geometry};return {features,matches,triangulate,wristSurface}`)(T)
const a={origin:new T.Vector3(),right:new T.Vector3(1,0,0),down:new T.Vector3(0,1,0),forward:new T.Vector3(0,0,1)}
const b={...a,origin:new T.Vector3(.03,0,0)}
const focal=160/(2*Math.tan(53.5*Math.PI/360))
const point=new T.Vector3(.04,.01,.4)
const pixel=cam=>({x:79.5+focal*(point.x-cam.origin.x)/point.z,y:59.5+focal*point.y/point.z})
assert(triangulate(a,b,pixel(a),pixel(b)).distanceTo(point)<1e-9,'parallax reconstructs a point')
assert.equal(triangulate(a,a,pixel(a),pixel(a)),null,'stationary camera has no depth')
assert.equal(triangulate(a,b,pixel(a),{x:pixel(b).x+15,y:pixel(b).y}),null,'bad correspondence is rejected')
const image=offset=>{
  const rgba=new Uint8ClampedArray(160*120*4)
  for(let y=0;y<120;y++)for(let x=0;x<160;x++){
    const i=4*(y*160+x),v=((x+offset)*13+y*29+((x+offset)*y)%41)%210+20
    rgba[i]=rgba[i+1]=rgba[i+2]=v;rgba[i+3]=255
  }
  return rgba
}
assert(matches(features(image(0)),features(image(3))).length>=8,'translated texture produces sparse matches')
assert.equal(matches(features(new Uint8ClampedArray(160*120*4)),features(image(0))).length,0,
  'flat image has no supported matches')
const stereo=(cam,offset)=>{
  const rgb=image(offset), gray=new Uint8Array(19200)
  features(rgb,gray)
  return {cam,rgb,gray,capture:123}
}
const left=stereo(a,0),right=stereo(b,12)
const seeds=[]
for(let v=15;v<110;v+=15) for(let u=15;u<135;u+=15){
  const one={x:u+12,y:v},xyz=triangulate(a,b,one,{x:u,y:v})
  seeds.push({u,v,one,xyz,depth:xyz.z})
}
const plane=wristSurface(left,right,seeds)
assert(plane.triangles.length>500,'textured plane generates dense geometry')
assert(plane.vertices.every(v=>Math.abs(v.xyz.z-focal*.03/12)<1e-6))
assert.equal(wristSurface(left,left,seeds).triangles.length,0,'no stationary depth')
assert.equal(wristSurface(left,{...right,gray:new Uint8Array(19200)},seeds).triangles.length,0,'no flat fill')
// Measured stationary speck, two roll angles and an independent translated view.
// Gripper rotation matrices from encoder FK, optical centres in mm. No images.
{
  const factory=source.slice(source.indexOf('  function cameraPose('),source.indexOf("  $('fit-surface').onclick"))+
    source.slice(source.indexOf('  function pinCamera('),source.indexOf('  function projectPin('))
  const gripper=new T.Object3D()
  const pin=Function('T','gripper','p','size',factory+';return pinCamera')(T,gripper,{arm_id:'so101-bench-01'},160)
  function view(xyz,matrix){
    gripper.quaternion.setFromRotationMatrix(new T.Matrix4().setFromMatrix3(new T.Matrix3().set(...matrix)))
    gripper.position.fromArray(xyz).multiplyScalar(.001).sub(new T.Vector3(.0025,.065745,-.003732).applyQuaternion(gripper.quaternion))
    return pin()
  }
  const a=view([327.812,40.146,187.278],[.880446,.375632,-.289335,-.386385,.92209,.021343,.27481,.093004,.95699])
  const b=view([244.719,-49.584,164.157],[-.46428,-.837095,-.289335,.871153,-.490547,.021343,-.159799,-.242147,.95699])
  const c=view([316.198,73.558,179.506],[.94368,.278789,-.17817,-.28469,.958587,-.007931,.16858,.058208,.983968])
  const pixel=(x,y)=>({x:79.5+(x-267)*160/535,y:59.5+(y-203)*160/535})
  const point=triangulate(a,b,pixel(316,87),pixel(228,152))
  assert(point && point.z>=0 && point.z<.035)
  const v=point.clone().sub(c.origin)
  const scale=c.pinFocal*535/160/v.dot(c.forward)
  assert(Math.hypot(267+scale*v.dot(c.right)-398,203+scale*v.dot(c.down)-157)<10)
}
if(process.env.SKYDIVE_GEOMETRY_ONLY){console.log('Live map geometry and image checks passed');process.exit(0)}
const profile=JSON.parse(read('sim/so101/twin/bench-v1.json'))
profile.center_count=2047
profile.counts_per_turn=4096
profile.assumptions={model_deg_at_center:Array(6).fill(0),positive_count_direction:Array(6).fill(1)}
const names=Object.keys(profile.saved)
const links=Array.from({length:7},(_,i)=>({
  name:'test-link-'+i,quat:'1 0 0 0',pos:i?'0.03 0 0':'0 0 0',
  parts:[{mesh:'sts-test-'+i,quat:'1 0 0 0',pos:'0 0 0'}],
}))
const stl=Buffer.from('solid test\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex .01 0 0\nvertex 0 .01 0\nendloop\nendfacet\nendsolid test\n')
const assets={
  '/':['adapters/skydive/index.html','text/html'],
  '/three.module.js':['adapters/skydive/node_modules/three/build/three.module.js','text/javascript'],
  '/three.core.js':['adapters/skydive/node_modules/three/build/three.core.js','text/javascript'],
  '/orbit.js':['adapters/skydive/node_modules/three/examples/jsm/controls/OrbitControls.js','text/javascript'],
  '/loader.js':['adapters/skydive/node_modules/three/examples/jsm/loaders/STLLoader.js','text/javascript'],
}
const shell=process.env.SKYDIVE_HEADLESS_SHELL
const browser=await chromium.launch({...(shell?{executablePath:shell}:{channel:'chrome'}),headless:true,
  args:['--enable-unsafe-swiftshader','--disable-background-networking']})
try{
  const page=await browser.newPage({viewport:{width:1200,height:850}})
  const origin='http://127.0.0.1:9934',errors=[],requests=[],commands=[]
  let live=null, relay=false, snapshot=null
  page.on('console',e=>{if(e.type()==='error') errors.push(e.text())})
  page.on('pageerror',error=>errors.push(error.message))
  await page.route('**/*',route=>{
    const url=new URL(route.request().url())
    assert.equal(url.origin,origin,'unexpected external request')
    requests.push(url.pathname)
    if(url.pathname==='/config') return route.fulfill({json:{profile,links,frames:[],scout:{},
      pi:false,physical:relay,scene_v1:relay,peer:false,streaming:false,practice:null,practice_only:false}})
    if(relay && url.pathname==='/astra/scene'){
      assert.equal(route.request().method(),'GET')
      return route.fulfill({json:snapshot})
    }
    if(url.pathname==='/live') return route.fulfill({json:live})
    if(url.pathname==='/pilot'){
      commands.push(JSON.parse(route.request().postData()))
      return route.fulfill({body:'Synthetic receipt'})
    }
    if(url.pathname==='/link') return route.fulfill({body:'Synthetic link'})
    if(url.pathname.endsWith('.stl')) return route.fulfill({body:stl,contentType:'model/stl'})
    if(url.pathname==='/app.js') return route.fulfill({contentType:'text/javascript',
      body:source+'\nwindow.twin={scene,arm,gripper,camera,renderer,draw,surroundings,T}'})
    if(assets[url.pathname]){
      const [file,contentType]=assets[url.pathname]
      return route.fulfill({body:read(file),contentType})
    }
    errors.push('Unexpected '+url.pathname)
    return route.abort()
  })
  await page.goto(origin)
  await page.waitForSelector('#identity:has-text("so101-bench-01")')
  assert.equal(await page.locator('#live-map').count(),0,'the separate Wrist mapping section is removed')
  assert.equal(await page.locator('#live-map-reference, #live-map-progress').count(),0,
    'the duplicate reference thumbnail and travel widget are removed')
  assert.equal(await page.isVisible('#live-map-display'),false,'Live controls stay hidden outside Live')
  // Points lie on a synthetic textured plane in front of two nominal camera
  // poses. Their pixel coordinates come only from pinhole projection.
  const frames=await page.evaluate(()=>{
    const width=160,height=120,tilt=25*Math.PI/180,f=width/(2*Math.tan(53.5*Math.PI/360))
    const camera=a=>{
      const c=Math.cos(a),s=Math.sin(a),ct=Math.cos(tilt),st=Math.sin(tilt)
      return {o:[.03+c*.1225-s*.065745,s*.1225+c*.065745,-.003732],
        r:[c,s,0],d:[s*ct,-c*ct,st],z:[s*st,-c*st,-ct]}
    }
    const dot=(a,b)=>a.reduce((n,v,i)=>n+v*b[i],0)
    const add=(...vectors)=>vectors[0].map((_,i)=>vectors.reduce((n,v)=>n+v[i],0))
    const mul=(a,n)=>a.map(v=>v*n)
    const first=camera(0),second=camera(15*Math.PI/180),points=[]
    let seed=17
    const rand=()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296}
    for(let y=20;y<105;y+=12) for(let x=22;x<145;x+=12){
      const world=add(first.o,mul(first.r,(x-79.5)/f*.48),mul(first.d,(y-59.5)/f*.48),mul(first.z,.48))
      const pattern=Array.from({length:81},()=>35+Math.floor(rand()*215))
      points.push({world,pattern})
    }
    function image(cam){
      const canvas=document.createElement('canvas');canvas.width=800;canvas.height=600
      const small=document.createElement('canvas');small.width=width;small.height=height
      const context=small.getContext('2d');context.fillStyle='#303b38';context.fillRect(0,0,width,height)
      for(const point of points){
        const delta=point.world.map((v,i)=>v-cam.o[i]),depth=dot(delta,cam.z)
        const u=Math.round(79.5+f*dot(delta,cam.r)/depth),v=Math.round(59.5+f*dot(delta,cam.d)/depth)
        if(u<6||u>153||v<6||v>113)continue
        for(let dy=-4;dy<=4;dy++)for(let dx=-4;dx<=4;dx++){
          const value=point.pattern[(dy+4)*9+dx+4]
          context.fillStyle=`rgb(${value},${Math.max(0,value-15)},${Math.min(255,value+12)})`
          context.fillRect(u+dx,v+dy,1,1)
        }
      }
      const out=canvas.getContext('2d');out.imageSmoothingEnabled=false;out.drawImage(small,0,0,800,600)
      return canvas.toDataURL('image/png')
    }
    return [image(first),image(second),image(camera(64*2*Math.PI/4096))]
  })
  const counts=angle=>[2047+Math.round(angle*4096/360),...Array(5).fill(2047)]
  const sample=(image,angle,capture=Date.now())=>({id:profile.arm_id,image,ms:capture,capture,
    row:[counts(angle),counts(angle),Array(6).fill(0),Array(6).fill(30),Array(6).fill(0)],
    faults:Array(6).fill(false),torque:Array(6).fill(1),busy:[]})
  const mapCount=async()=>Number((await page.textContent('#live-map-count')).match(/\d+ points/)?.[0].match(/\d+/)?.[0]||0)
  const pairCount=async()=>Number((await page.textContent('#live-map-count')).match(/\d+ pairs?/)?.[0].match(/\d+/)?.[0]||0)
  // The arm and surroundings must share one renderer, orbit and scene. Inspect
  // the actual WebGL pixels on the drawing turn, before the browser clears them.
  const mapVisual=()=>page.evaluate(()=>{
    const {scene,arm,gripper,camera,renderer,draw,T}=window.twin
    draw()
    const group=scene.getObjectByName('Live surroundings')
    const cloud=group.children.find(c=>c.isPoints)
    const mesh=group.children.find(c=>c.isMesh)
    const xyz=cloud?.geometry.attributes.position
    const world=Array.from({length:xyz?.count||0},(_,i)=>
      new T.Vector3().fromBufferAttribute(xyz,i).applyMatrix4(cloud.matrixWorld).toArray())
    const canvas=renderer.domElement,gl=renderer.getContext()
    const pixels=new Uint8Array(canvas.width*canvas.height*4)
    gl.readPixels(0,0,canvas.width,canvas.height,gl.RGBA,gl.UNSIGNED_BYTE,pixels)
    let teal=0,amber=0
    const near=(i,r,g,b)=>Math.abs(pixels[i]-r)<3 && Math.abs(pixels[i+1]-g)<3 && Math.abs(pixels[i+2]-b)<3
    for(let i=0;i<pixels.length;i+=4){
      if(near(i,5,79,69)) teal++
      if(near(i,173,82,3)) amber++
    }
    return {teal,amber,world,faces:(mesh?.geometry.index.count||0)/3,
      width:canvas.width,height:canvas.height,visible:group.visible && group.parent===arm.parent,
      wrist:gripper.getWorldPosition(new T.Vector3()).toArray(),eye:camera.position.toArray(),
      colors:cloud?Array.from(cloud.geometry.attributes.rgb.array):[]}
  })
  await page.selectOption('#mode','Live')
  assert(await page.isVisible('#live-map-display'),'mapping controls appear with the twin')
  assert.deepEqual(await page.locator('#arm-grid > section:visible > .row > h2')
    .evaluateAll(nodes=>nodes.map(node=>node.dataset.id)),['01','02'],
    'Live has only the twin and wrist camera panels')
  assert.equal(await page.getByRole('heading',{name:'Wrist mapping'}).count(),0)
  for(const id of ['live-map-status','live-map-origin','live-map-save']){
    assert.equal(await page.locator(`section:has(#scene) #live-map-display #${id}`).count(),1,
      `${id} stays with the integrated twin`)
  }
  assert.equal(await page.isVisible('#live-map-save'),false,'no export before a match')
  await page.click('#live-map-toggle')
  assert.equal(await page.textContent('#live-map-count'),'','no matched points have an empty count')
  live=sample(frames[0],0)
  await page.waitForFunction(()=>document.querySelector('#live-map-status').textContent.includes('another angle'))
  await page.waitForTimeout(240)
  assert.equal((await mapVisual()).visible,false,'stationary repeat has no depth')
  await page.evaluate(()=>{
    window.mapStatuses=[]
    new MutationObserver(()=>window.mapStatuses.push(document.querySelector('#live-map-status').textContent))
      .observe(document.querySelector('#live-map-status'),{childList:true,subtree:true})
  })
  live=sample(frames[1],15)
  try{await page.waitForFunction(()=>/\d+ points/.test(document.querySelector('#live-map-count').textContent),null,{timeout:5000})}
  catch(error){
    console.error('Live map status:',await page.textContent('#live-map-status'),
      'history:',await page.evaluate(()=>window.mapStatuses),'live requests:',requests.filter(x=>x==='/live').length,'errors:',errors)
    throw error
  }
  assert.equal(await page.locator('#scene canvas').count(),1)
  assert.equal(await page.locator('#live-map-canvas').count(),0,'no second surroundings viewer')
  assert(await page.isVisible('#live-map-save'),'matched geometry can be exported')
  const firstCount=await mapCount(),firstPairs=await pairCount()
  assert(firstCount>=8,'first synthetic pair reconstructs at least eight points')
  assert.equal(firstPairs,1,'first accepted comparison is one pair')
  const initialMesh=await mapVisual()
  assert(initialMesh.faces>0 && !initialMesh.teal,'live triangles render before optional landmarks')
  assert.match(await page.textContent('#live-map-surface'),/^Wrist · [1-9]\d* image splats$/)
  const splatPixels=()=>page.evaluate(()=>{
    const {scene,renderer,draw}=window.twin
    const mesh=scene.getObjectByName('Wrist image splats')
    const gl=renderer.getContext()
    function read(){
      draw()
      const bytes=new Uint8Array(gl.drawingBufferWidth*gl.drawingBufferHeight*4)
      gl.readPixels(0,0,gl.drawingBufferWidth,gl.drawingBufferHeight,gl.RGBA,gl.UNSIGNED_BYTE,bytes)
      return bytes
    }
    const on=read()
    mesh.visible=false
    const off=read()
    mesh.visible=true
    draw()
    return on.reduce((n,x,i)=>n+Number(i%4===0 && Math.abs(x-off[i])>8),0)
  })
  const coverage=await splatPixels()
  assert(coverage>100,'image splats contribute actual WebGL pixels')
  console.log('Changed red-channel pixels from live splats:',coverage)
  await page.uncheck('#splats')
  assert.equal(await page.textContent('#live-map-surface'),'Wrist mesh · '+initialMesh.faces+' triangles')
  assert.deepEqual((await mapVisual()).world,initialMesh.world,'switching renderers preserves geometry')
  await page.check('#splats')
  assert(await page.isVisible('#fit-surface'))
  await page.check('#live-map-landmarks')
  const visual=await mapVisual()
  assert(visual.width>=600 && visual.height>=230,'map has a useful desktop canvas size')
  assert(visual.visible && visual.teal>0,'the twin shows recent matches with contrasting rims')
  assert.equal(visual.world.length,firstCount)
  assert.equal(visual.faces,initialMesh.faces,'landmarks preserve the same surface')
  assert(visual.colors.some((c,i)=>i%3===0 && c!==visual.colors[i+1]),'captured color survives')
  live=sample(frames[1],16)
  live.row[1]=counts(0)
  await page.waitForFunction(x=>document.getElementById('stamp').textContent.includes(x),
    new Date(live.ms).toISOString().slice(11,23))
  const changed=await mapVisual()
  assert.notDeepEqual(changed.wrist,visual.wrist,'measured joints update the wrist')
  assert.deepEqual(changed.world,visual.world,'the existing map stays fixed in base metres')
  assert.deepEqual(changed.eye,visual.eye,'joint feedback does not reset the shared camera')
  await page.locator('#live-map-opacity').fill('35')
  assert.equal((await mapVisual()).teal,0,'opacity changes actual map pixels')
  assert.equal(await mapCount(),firstCount)
  await page.locator('#live-map-opacity').fill('100')
  assert((await mapVisual()).teal>0)
  assert.equal(await page.isVisible('#live-map-history'),false,'new matched points are current')
  live=sample(frames[0],0)
  await page.waitForFunction(()=>/2 pairs/.test(document.querySelector('#live-map-count').textContent),null,{timeout:5000})
  const secondCount=await mapCount()
  await page.check('#survey')
  assert.match(await page.textContent('#live-map-surface'),/^Survey history · /)
  assert((await mapVisual()).faces>=initialMesh.faces)
  await page.uncheck('#survey')
  assert.match(await page.textContent('#live-map-surface'),/^Wrist · .*image splats/)
  assert(secondCount>=firstCount,'a second accepted pair retains the first point set')
  await page.click('#live-map-toggle')
  assert.equal(await page.textContent('#live-map-toggle'),'Start map')
  assert.equal(await mapCount(),secondCount,'Stop map keeps the accumulated points')
  assert((await mapVisual()).visible,'Stop map keeps the canvas visible')
  assert(await page.isVisible('#live-map-history'),'stopped points are labeled as history')
  live=sample(frames[0],0)
  await page.click('#live-map-toggle')
  assert.equal(await page.textContent('#live-map-toggle'),'Stop map')
  assert.equal(await mapCount(),secondCount,'restart keeps historical points')
  await page.waitForFunction(()=>document.querySelector('#live-map-status').textContent.includes('another angle'))
  assert.equal(await pairCount(),2,'restart requires a new reference before matching')
  live=sample(frames[2],5.625)
  await page.waitForFunction(()=>/3 pairs/.test(document.querySelector('#live-map-count').textContent),null,{timeout:5000})
  assert((await mapCount())>=secondCount,'restart comparison keeps older points')
  assert((await mapVisual()).visible,'one synthetic 64-count baseline produces points')
  assert.equal(await page.isVisible('#live-map-history'),false,'a successful new match restores current state')
  assert.deepEqual(commands,[],'map viewing makes no pilot requests')
  const pilotSample=(overrides={})=>({...sample(frames[1],15),pilot:true,pilot_socket:false,
    state:'Holding',generation:'synthetic-1',bounds:Array.from({length:6},()=>[-200,200]),
    slow_scan:{version:1,limit_counts:64,active:false},...overrides})
  live=pilotSample({slow_scan:undefined})
  await page.waitForFunction(()=>document.querySelector('#scan-status').textContent.includes('unavailable'))
  assert.equal(await page.isEnabled('#scan-right'),false,'older controller cannot scan')
  assert.equal(await page.isVisible('#scan-controls'),false,'no turn controls for an unsupported controller')
  const prior={schema:'skydive-map-v1',device_id:profile.arm_id,frame:'nominal_arm_base_mm',
    capture_ms:1,points:[[1,2,3,1]],motion_permitted:false}
  const restore=data=>page.setInputFiles('#history-file',{name:'points.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data))})
  await restore({...prior,device_id:'other'})
  await page.waitForFunction(()=>document.querySelector('#history-result').textContent.includes('rejected'))
  await restore(prior)
  await page.waitForFunction(()=>document.querySelector('#history-result').textContent.includes('1 prior'))
  await page.click('#sequence')
  await page.locator('#offsets input').nth(4).fill('120')
  assert.match(await page.textContent('#camera-path'),/Arducam plan .*Gaps unknown/)
  assert(commands.every(c=>c.action==='watch'),'preview sends no motion')
  await page.locator('#offsets input').nth(4).fill('0')
  live=pilotSample({state:'Moving'})
  await page.waitForFunction(()=>document.querySelector('#scan-status').textContent.includes('Holding pilot'))
  assert.equal(await page.isEnabled('#scan-right'),false,'moving pilot cannot scan')
  live=pilotSample({bounds:[[0,60],...Array.from({length:5},()=>[-200,200])]})
  await page.waitForFunction(()=>document.querySelector('#scan-status').textContent.includes('bounds'))
  assert.equal(await page.isEnabled('#scan-right'),false,'travel bound blocks +64')
  live=pilotSample({row:[counts(15),[counts(15)[0]-180,...counts(15).slice(1)],
    Array(6).fill(0),Array(6).fill(30),Array(6).fill(0)]})
  await page.waitForFunction(()=>document.querySelector('#scan-status').textContent.includes('bounds'))
  assert.equal(await page.isEnabled('#scan-right'),false,'goal-relative bound blocks +64')
  live=pilotSample({faults:[true,...Array(5).fill(false)]})
  await page.waitForTimeout(250)
  assert.equal(await page.isEnabled('#scan-right'),false,'fault blocks scan')
  live=pilotSample()
  await page.waitForFunction(()=>!document.querySelector('#scan-right').disabled)
  assert(await page.isVisible('#pilot'),'the powered Live pilot remains visible')
  assert(await page.isVisible('section:has(#monitor) #scan-controls'),'supported scans stay by the wrist feed')
  assert.equal(await page.locator('#pilot h2').getAttribute('data-id'),'03')
  assert.match(await page.locator('#pilot h2').textContent(),/Joint pilot/)
  for(const id of ['stop','offsets','send']){
    assert.equal(await page.locator(`#pilot #${id}`).count(),1,
      `Joint pilot keeps ${id}`)
  }
  assert.equal(commands.filter(x=>x.action==='scan').length,0,'Start map remains passive')
  await page.click('#scan-right')
  await page.waitForFunction(()=>document.querySelector('#scan-status').textContent.includes('progress'))
  assert.equal(await page.isEnabled('#send'),false,'group movement blocked during scan')
  assert.equal(await page.isEnabled('#scan-left'),false,'second scan blocked during scan')
  assert.deepEqual(commands.filter(x=>x.action==='scan').map(x=>x.delta),[[64,0,0,0,0,0]])
  const sent=commands.find(x=>x.action==='scan')
  assert.equal(sent.generation,'synthetic-1')
  assert.deepEqual(sent.pose,live.row[0]);assert.deepEqual(sent.goals,live.row[1])
  live=pilotSample({slow_scan:{version:1,limit_counts:64,active:true}})
  await page.waitForTimeout(250)
  await page.click('#scan-stop')
  assert(commands.some(x=>x.action==='stop'),'Stop remains available during scan')
  live=pilotSample({generation:'synthetic-2'})
  await page.waitForFunction(()=>!document.querySelector('#scan-left').disabled)
  await page.click('#scan-left')
  assert.deepEqual(commands.filter(x=>x.action==='scan').map(x=>x.delta),
    [[64,0,0,0,0,0],[-64,0,0,0,0,0]],'reverse turn is separate one-shot scan')
  // Move only this synthetic page's clock. A fresh stationary wrist frame
  // must not expire the spatial history after fifteen seconds.
  let fixtureNow=await page.evaluate(()=>{
    window.fixtureNow=Date.now()
    Date.now=()=>window.fixtureNow
    return window.fixtureNow
  })
  const beforeAge=await mapCount(),pairsBeforeAge=await pairCount()
  assert(beforeAge>0,'the age check starts with retained points')
  fixtureNow+=16000
  await page.evaluate(now=>window.fixtureNow=now,fixtureNow)
  live=sample(frames[1],15,fixtureNow)
  // The old feed can time out before the next poll. Wait for the actual
  // stationary reference, not just the history badge from that outage.
  await page.waitForFunction(stamp=>!document.querySelector('#live-map-history').hidden &&
    document.querySelector('#live-map-origin').textContent.includes(stamp),
    new Date(fixtureNow).toISOString().slice(11,23),{timeout:5000})
  assert.equal(await mapCount(),beforeAge,'fresh stationary frames retain points older than 15 seconds')
  const aged=await mapVisual()
  assert(aged.visible && aged.amber>0 && !aged.teal,'aged points stay visible as uncertain history')
  assert.equal(await pairCount(),pairsBeforeAge,'stationary view does not create a comparison')
  fixtureNow+=300
  await page.evaluate(now=>window.fixtureNow=now,fixtureNow)
  live=sample(frames[0],0,fixtureNow)
  await page.waitForFunction(before=>{
    const text=document.querySelector('#live-map-count').textContent
    return Number(text.match(/(\d+) pairs?/)?.[1]||0)>before
  },pairsBeforeAge,{timeout:5000})
  assert((await mapCount())>=beforeAge,'new match adds to aged spatial history')
  assert.equal(await page.isVisible('#live-map-history'),false,'new match clears the history-only label')
  const beforeOutage=await mapCount(),pairsBeforeOutage=await pairCount()
  fixtureNow+=3000
  await page.evaluate(now=>window.fixtureNow=now,fixtureNow)
  live=sample(frames[1],15,fixtureNow-3000)
  await page.waitForFunction(()=>document.querySelector('#live-map-status').textContent.includes('No fresh paired sample'))
  assert.equal(await mapCount(),beforeOutage,'feed loss retains spatial history')
  assert((await mapVisual()).visible,'feed loss keeps historical points visible')
  assert(await page.isVisible('#live-map-history'),'feed loss labels points as history')
  fixtureNow+=300
  await page.evaluate(now=>window.fixtureNow=now,fixtureNow)
  live=sample(frames[0],0,fixtureNow)
  await page.waitForFunction(()=>document.querySelector('#live-map-status').textContent.includes('another angle'))
  assert.equal(await mapCount(),beforeOutage,'first frame after outage is a reference, not a comparison')
  assert.equal(await pairCount(),pairsBeforeOutage,'no cross-outage pair is counted')
  fixtureNow+=300
  await page.evaluate(now=>window.fixtureNow=now,fixtureNow)
  live=sample(frames[2],5.625,fixtureNow)
  await page.waitForFunction(before=>Number(document.querySelector('#live-map-count').textContent.match(/(\d+) pairs?/)?.[1]||0)>before,
    pairsBeforeOutage,{timeout:5000})
  assert.equal(await page.isVisible('#live-map-history'),false,'recovered match is current')
  await page.click('#reset')
  const fitted=await mapVisual(),fitCount=await mapCount(),fitPairs=await pairCount()
  const box=await page.locator('#scene canvas').boundingBox()
  await page.mouse.move(box.x+box.width/2,box.y+box.height/2)
  await page.mouse.down()
  await page.mouse.move(box.x+box.width/2+70,box.y+box.height/2+35,{steps:3})
  await page.mouse.up()
  const turned=await mapVisual()
  assert.notDeepEqual(turned.eye,fitted.eye,'orbit changes the shared camera')
  await page.locator('#scene canvas').dispatchEvent('wheel',{deltaY:-300,deltaMode:0})
  assert.notDeepEqual((await mapVisual()).eye,turned.eye,'scroll zooms the shared view')
  await page.click('#reset')
  assert.deepEqual((await mapVisual()).eye,fitted.eye,'Fit view restores the shared framing')
  assert.equal(await mapCount(),fitCount,'Fit view keeps all points')
  assert.equal(await pairCount(),fitPairs,'Fit view does not create a pair')
  await page.click('#live-map-clear')
  assert.equal(await page.isVisible('#survey'),false)
  assert.equal(await page.getAttribute('#live-map-toggle','aria-pressed'),'true','Clear map leaves capture enabled')
  assert.equal(await page.textContent('#live-map-count'),'','Clear map removes all points and pair counts')
  assert.equal(await page.isVisible('#live-map-save'),false,'cleared geometry cannot be exported')
  assert.deepEqual((await mapVisual()).world,[],'Clear map releases all geometry')
  assert(await page.isVisible('#scene canvas'),'the arm is still visible')
  assert.equal(await page.isVisible('#live-map-history'),false,'Clear map removes the history label')
  assert.equal(await pairCount(),0)
  // Hold the same pose until a new reference has actually been captured.
  await page.waitForFunction(()=>document.querySelector('#live-map-status').textContent.includes('another angle'))
  assert.equal(await page.textContent('#live-map-count'),'','Clear map requires a fresh reference')
  fixtureNow+=300
  await page.evaluate(now=>window.fixtureNow=now,fixtureNow)
  live=sample(frames[0],0,fixtureNow)
  await page.waitForFunction(()=>/\d+ points/.test(document.querySelector('#live-map-count').textContent),null,{timeout:5000})
  assert((await mapCount())>=8,'map can rebuild after Clear map')
  assert.equal(commands.filter(x=>x.action==='scan').length,2,'map controls never send pilot scan commands')
  await page.selectOption('#mode','Practice')
  assert.equal(await page.isVisible('#live-map-display'),false)
  await page.selectOption('#mode','Live')
  assert.equal(await page.getAttribute('#live-map-toggle','aria-pressed'),'false','mode switch resets the map')
  assert.equal((await mapVisual()).visible,false)
  assert.equal(await page.textContent('#live-map-count'),'','mode switch removes every point')
  assert.equal(await page.isVisible('#live-map-history'),false,'mode switch removes history')
  assert.equal(commands.filter(x=>x.action==='move').length,0,'scan never falls back to move')
  // A newly opened tab has no starting image. It can still display the
  // runner's last published geometry, with no pilot write or user click.
  const sentBefore=commands.length
  relay=true
  live=null
  const now=Date.now()-300
  snapshot={device_id:profile.arm_id,frame:'nominal_arm_base_mm',capture_ms:now,
    points:[[38,12,76,40,40,40,now-25000],[75,15,48,190,20,40,now-25000]]}
  await page.reload()
  await page.selectOption('#mode','Live')
  await page.waitForFunction(()=>document.querySelector('#live-map-count').textContent.includes('2 points'))
  assert.equal(await page.getAttribute('#live-map-toggle','aria-pressed'),'true')
  assert(await page.isVisible('#live-map-history'))
  assert.equal(await page.isVisible('#live-map-recognition'),false,'older relays have no visual confidence')
  await page.click('#live-map-visibility')
  assert.equal((await mapVisual()).visible,false)
  snapshot={...snapshot,capture_ms:now+1,points:[...snapshot.points,[23,22,10,2,5,8,now]],
    recognition:{status:'recognized',environment:'a1b2c3d4e5f60718',confidence:.81}}
  await page.waitForFunction(()=>document.querySelector('#live-map-count').textContent.includes('3 points'))
  assert.match(await page.textContent('#live-map-recognition'),/a1b2c3d4 · recognized · 81% visual confidence/)
  await page.click('#live-map-visibility')
  assert((await mapVisual()).visible)
  const late=await mapVisual()
  assert(late.amber>0 && late.teal===0,'restored points are history')
  assert.deepEqual(late.world[0].map(v=>Math.round(v*1000)),[38,12,76])
  assert.deepEqual(late.colors.slice(3,6),[190,20,40])
  assert.equal(late.faces,0,'no patches inferred between isolated points')
  const old=now-25000
  snapshot={...snapshot,capture_ms:now+2,points:[
    [38,12,76,190,20,40,old],[58,12,76,190,20,40,old],
    [38,32,76,190,20,40,old],[58,32,76,190,20,40,old]],
    patches:[[0,1,2],[0,1,9]],objects:[{kind:'red',indices:[0,1,2,3]}]}
  await page.waitForFunction(()=>document.querySelector('#live-map-count').textContent.includes('4 points'))
  assert.equal((await mapVisual()).faces,1,'only a supported face survives late arrival')
  assert.match(await page.textContent('#live-map-details'),/1 red/)
  await page.setViewportSize({width:390,height:850})
  await page.waitForFunction(()=>document.querySelector('#scene canvas').clientWidth<390)
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  assert((await mapVisual()).amber>0,'history remains legible on a phone')
  // Look down at the inside of the base STL triangle. Test a centered marker
  // on either side, then sample a patch interior away from all three markers.
  const pixels=await page.evaluate(()=>{
    const {T,camera,renderer,surroundings}=window.twin
    camera.up.set(0,1,0)
    camera.position.set(.0025,.0025,.065)
    camera.lookAt(.0025,.0025,0)
    const point=(x,y,z)=>({xyz:new T.Vector3(x,y,z),capture:1,color:[232,38,60]})
    function center(points,patches=[]){
      surroundings.replace({points,patches,objects:[]},1)
      const gl=renderer.getContext(),pixel=new Uint8Array(4)
      gl.readPixels(gl.drawingBufferWidth/2,gl.drawingBufferHeight/2,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
      return Array.from(pixel)
    }
    const triangle=[point(-.01,-.01,.008),point(.015,-.01,.008),point(.0025,.015,.008)]
    return {behind:center([point(.0025,.0025,-.004)]),front:center([point(.0025,.0025,.008)]),
      empty:center(triangle),patch:center(triangle,[triangle])}
  })
  assert.deepEqual(pixels.front,[232,38,60,255],'pixel matches the captured RGB bytes')
  assert.deepEqual(pixels.behind,pixels.empty,'the opaque arm depth hides a point behind the base')
  assert(pixels.patch[0]>pixels.patch[1]+60 && pixels.patch[3]<255,'only the supplied patch fills the gap')
  await page.click('#live-map-clear')
  assert.equal(await page.isVisible('#live-map-recognition'),false)
  assert.deepEqual((await mapVisual()).world,[],'clear removes restored geometry too')
  const next=Date.now()
  snapshot={...snapshot,capture_ms:next,points:[...snapshot.points,[55,34,12,5,10,20,next]],
    recognition:{status:'recognized',environment:'invalid',confidence:2}}
  await page.waitForFunction(()=>document.querySelector('#live-map-count').textContent.startsWith('1 '),null,{timeout:5000})
  assert.equal((await mapVisual()).world.length,1,'a later relay reply cannot restore cleared observations')
  assert.equal(await page.isVisible('#live-map-recognition'),false,'invalid metadata stays hidden')
  live=pilotSample({pilot:false})
  await page.waitForFunction(()=>document.querySelector('#pin-note').textContent.includes('Tap a stationary'))
  await page.click('#monitor')
  assert.match(await page.textContent('#pin-note'),/Pinned 50%, 50%/)
  assert((await page.locator('#pin-note').boundingBox()).width>180)
  await page.click('#monitor')
  assert.match(await page.textContent('#pin-note'),/Too close/)
  await page.click('#pin-reset')
  assert.equal(await page.isVisible('#pin-reset'),false)
  assert.equal(commands.length,sentBefore,'late view and visibility never command the arm')
  assert.deepEqual(errors,[])
  console.log('Live map: persistent synthetic points, age, outage, clear, fit, contrast, scan gating and mode reset passed')
}finally{await browser.close()}
