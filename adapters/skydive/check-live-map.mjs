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
  let live=null
  page.on('pageerror',error=>errors.push(error.message))
  await page.route('**/*',route=>{
    const url=new URL(route.request().url())
    assert.equal(url.origin,origin,'unexpected external request')
    requests.push(url.pathname)
    if(url.pathname==='/config') return route.fulfill({json:{profile,links,frames:[],scout:{},
      pi:false,physical:false,peer:false,streaming:false,practice:null,practice_only:false}})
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
  await page.selectOption('#mode','Live')
  await page.click('#live-map-toggle')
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
  try{await page.waitForFunction(()=>document.querySelector('#live-map-count').textContent.includes('points'),null,{timeout:5000})}
  catch(error){
    console.error('Live map status:',await page.textContent('#live-map-status'),
      'history:',await page.evaluate(()=>window.mapStatuses),'live requests:',requests.filter(x=>x==='/live').length,'errors:',errors)
    throw error
  }
  assert(await page.isVisible('#live-map-canvas'))
  assert(Number((await page.textContent('#live-map-count')).match(/\d+/)[0])>=8)
  await page.click('#live-map-toggle')
  live=sample(frames[0],0)
  await page.click('#live-map-toggle')
  await page.waitForFunction(()=>document.querySelector('#live-map-status').textContent.includes('another angle'))
  live=sample(frames[2],5.625)
  await page.waitForFunction(()=>document.querySelector('#live-map-count').textContent.includes('points'),null,{timeout:5000})
  assert(await page.isVisible('#live-map-canvas'),'one synthetic 64-count baseline produces points')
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
  live=sample(frames[1],15,Date.now()-3000)
  await page.waitForFunction(()=>document.querySelector('#live-map-status').textContent.includes('No fresh paired sample'))
  assert.equal(await page.isVisible('#live-map-canvas'),false,'stale feed clears spatial evidence')
  await page.selectOption('#mode','Practice')
  assert.equal(await page.isVisible('#live-map'),false)
  await page.selectOption('#mode','Live')
  assert.equal(await page.getAttribute('#live-map-toggle','aria-pressed'),'false','mode switch resets the map')
  assert.equal(await page.isVisible('#live-map-canvas'),false)
  assert.equal(commands.filter(x=>x.action==='move').length,0,'scan never falls back to move')
  assert.deepEqual(errors,[])
  console.log('Live map: synthetic points, passive viewing, scan gating, Stop and reset passed')
}finally{await browser.close()}
