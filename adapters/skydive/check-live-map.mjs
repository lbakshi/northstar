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
const geometry=source.slice(source.indexOf('  function features(rgba){'),source.indexOf('  function paint(){'))
assert(geometry.includes('function triangulate'))
const {features,matches,triangulate}=Function('T',`const size=160;${geometry};return {features,matches,triangulate}`)(T)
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
  '/app.js':['adapters/skydive/app.js','text/javascript'],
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
    if(assets[url.pathname]){
      const [file,contentType]=assets[url.pathname]
      return route.fulfill({body:read(file),contentType})
    }
    errors.push('Unexpected '+url.pathname)
    return route.abort()
  })
  await page.goto(origin)
  await page.waitForSelector('#identity:has-text("so101-bench-01")')
  assert.equal(await page.isVisible('#live-map'),false)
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
  const mapVisual=()=>page.evaluate(()=>{
    const canvas=document.querySelector('#live-map-canvas'),ctx=canvas.getContext('2d')
    const {data}=ctx.getImageData(0,0,canvas.width,canvas.height)
    let mint=0
    for(let i=0;i<data.length;i+=4){
      if(Math.abs(data[i]-147)<12 && Math.abs(data[i+1]-255)<12 && Math.abs(data[i+2]-219)<12) mint++
    }
    return {image:canvas.toDataURL(),width:canvas.width,height:canvas.height,
      background:[...data.slice(0,3)],mint}
  })
  await page.selectOption('#mode','Live')
  await page.click('#live-map-toggle')
  assert.equal(await page.textContent('#live-map-count'),'','no matched points have an empty count')
  live=sample(frames[0],0)
  await page.waitForFunction(()=>document.querySelector('#live-map-status').textContent.includes('another angle'))
  await page.waitForTimeout(240)
  assert.equal(await page.isVisible('#live-map-canvas'),false,'stationary repeat has no depth')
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
  assert(await page.isVisible('#live-map-canvas'))
  const firstCount=await mapCount(),firstPairs=await pairCount()
  assert(firstCount>=8,'first synthetic pair reconstructs at least eight points')
  assert.equal(firstPairs,1,'first accepted comparison is one pair')
  const visual=await mapVisual()
  assert(visual.width>=600 && visual.height>=230,'map has a useful desktop canvas size')
  assert.deepEqual(visual.background,[16,43,41],'canvas uses the dark map background')
  assert(visual.mint>0,'newest points have visible high-contrast mint rings')
  assert.equal(await page.isVisible('#live-map-history'),false,'new matched points are current')
  live=sample(frames[0],0)
  await page.waitForFunction(()=>/2 pairs/.test(document.querySelector('#live-map-count').textContent),null,{timeout:5000})
  const secondCount=await mapCount()
  assert(secondCount>=firstCount,'a second accepted pair retains the first point set')
  await page.click('#live-map-toggle')
  assert.equal(await page.textContent('#live-map-toggle'),'Start map')
  assert.equal(await mapCount(),secondCount,'Stop map keeps the accumulated points')
  assert(await page.isVisible('#live-map-canvas'),'Stop map keeps the canvas visible')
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
  assert(await page.isVisible('#live-map-canvas'),'one synthetic 64-count baseline produces points')
  assert.equal(await page.isVisible('#live-map-history'),false,'a successful new match restores current state')
  assert.deepEqual(commands,[],'map viewing makes no pilot requests')
  const pilotSample=(overrides={})=>({...sample(frames[1],15),pilot:true,pilot_socket:false,
    state:'Holding',generation:'synthetic-1',bounds:Array.from({length:6},()=>[-200,200]),
    slow_scan:{version:1,limit_counts:64,active:false},...overrides})
  live=pilotSample({slow_scan:undefined})
  await page.waitForFunction(()=>document.querySelector('#scan-status').textContent.includes('unavailable'))
  assert.equal(await page.isEnabled('#scan-right'),false,'older controller cannot scan')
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
  assert(await page.isVisible('#live-map-canvas'),'aged points stay on the canvas')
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
  assert(await page.isVisible('#live-map-canvas'),'feed loss keeps historical points visible')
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
  const fitted=await mapVisual(),fitCount=await mapCount(),fitPairs=await pairCount()
  const box=await page.locator('#live-map-canvas').boundingBox()
  await page.mouse.move(box.x+box.width/2,box.y+box.height/2)
  await page.mouse.down()
  await page.mouse.move(box.x+box.width/2+70,box.y+box.height/2+35,{steps:3})
  await page.mouse.up()
  await page.locator('#live-map-canvas').dispatchEvent('wheel',{deltaY:-300,deltaMode:0})
  assert.notEqual((await mapVisual()).image,fitted.image,'manual orbit and zoom change the drawing')
  await page.click('#live-map-fit')
  assert.equal((await mapVisual()).image,fitted.image,'Fit map restores the initial orbit and framing')
  assert.equal(await mapCount(),fitCount,'Fit map keeps all points')
  assert.equal(await pairCount(),fitPairs,'Fit map does not create a pair')
  await page.click('#live-map-clear')
  assert.equal(await page.getAttribute('#live-map-toggle','aria-pressed'),'true','Clear map leaves capture enabled')
  assert.equal(await page.textContent('#live-map-count'),'','Clear map removes all points and pair counts')
  assert.equal(await page.isVisible('#live-map-canvas'),false,'Clear map hides empty canvas')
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
  assert.equal(await page.isVisible('#live-map'),false)
  await page.selectOption('#mode','Live')
  assert.equal(await page.getAttribute('#live-map-toggle','aria-pressed'),'false','mode switch resets the map')
  assert.equal(await page.isVisible('#live-map-canvas'),false)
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
  await page.click('#live-map-visibility')
  assert.equal(await page.isVisible('#live-map-canvas'),false)
  snapshot={...snapshot,capture_ms:now+1,points:[...snapshot.points,[23,22,10,2,5,8,now]]}
  await page.waitForFunction(()=>document.querySelector('#live-map-count').textContent.includes('3 points'))
  await page.click('#live-map-visibility')
  assert(await page.isVisible('#live-map-canvas'))
  assert.equal(commands.length,sentBefore,'late view and visibility never command the arm')
  assert.deepEqual(errors,[])
  console.log('Live map: persistent synthetic points, age, outage, clear, fit, contrast, scan gating and mode reset passed')
}finally{await browser.close()}
