// Run from adapters/skydive. A loopback companion and a fully intercepted
// Skydive origin exercise the cross-tab handoff without pilot or camera access.
import assert from 'node:assert/strict'
import {readFileSync,mkdtempSync,mkdirSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {pathToFileURL} from 'node:url'
import {chromium,firefox} from 'playwright-core'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {createInterface} from 'node:readline'

const origin='https://skydive.northstar-bench.workers.dev'
const local='http://127.0.0.1:8781'
const profile=JSON.parse(readFileSync('../../sim/so101/twin/bench-v1.json'))
const assets={
  '/':'index.html','/app.js':'app.js',
  '/three.module.js':'node_modules/three/build/three.module.js',
  '/three.core.js':'node_modules/three/build/three.core.js',
  '/orbit.js':'node_modules/three/examples/jsm/controls/OrbitControls.js',
  '/loader.js':'node_modules/three/examples/jsm/loaders/STLLoader.js',
}
const isFirefox=!!process.env.SKYDIVE_FIREFOX
const shell=process.env.SKYDIVE_HEADLESS_SHELL
async function launch(){
  if(!isFirefox) return chromium.launch({...(shell?{executablePath:shell}:{channel:'chrome'}),headless:true,
    args:['--enable-unsafe-swiftshader','--disable-background-networking']})
  const home=mkdtempSync(join(tmpdir(),'skydive-firefox-'))
  for(const name of ['Application Support','Caches'])
    mkdirSync(join(home,'Library',name,'Firefox/Profiles'),{recursive:true})
  return firefox.launch({headless:true,executablePath:process.env.SKYDIVE_FIREFOX,
    env:{...process.env,HOME:home,CFFIXED_USER_HOME:home,MOZ_HEADLESS:'1',MOZ_LEGACY_PROFILES:'1'}})
}

const browser=await launch()
let server
try{
  const ctx=await browser.newContext({serviceWorkers:'block'})
  await ctx.addInitScript(()=>{
    const Original=window.MessageChannel
    window.MessageChannel=class extends Original{
      constructor(){super();window.testSavedPort=this.port1}
    }
  })
  const errors=[],commands=[]
  ctx.on('weberror',e=>errors.push(e.error().message))
  ctx.on('page',p=>p.on('crash',()=>console.error('Headless browser crashed')))
  server=spawn(process.env.SKYDIVE_PYTHON||'sim/so101/Saved/venv/bin/python',['-B','-u','-c',`
from adapters.skydive.map_companion import LAUNCHER, handler, launcher
from http.server import ThreadingHTTPServer
from pathlib import Path
import json, secrets, sys
import tempfile, threading
from adapters.skydive.environment_agent import library_at
from adapters.skydive import server
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    library=library_at(root)
    env='a'*16
    rows=[[100+i*10,25,180,10,40,50,1700000000000] for i in range(3)]
    version=library.save(env,rows)
    ticket=secrets.token_hex(32)
    with ThreadingHTTPServer(('127.0.0.1',0),handler(root,ticket)) as http:
        authority='%s:%s'%http.server_address
        path=root/LAUNCHER
        path.write_bytes(launcher(authority,ticket))
        threading.Thread(target=http.serve_forever,daemon=True).start()
        print(json.dumps([str(path),authority,server.geometry()]))
        for cmd in sys.stdin:
            if cmd.strip()=='new':
                version=library.save(env,rows+[[125,25,165,25,70,95,1700000001000]],parent=version)
            elif cmd.strip()=='mesh':
                vertices=[[x,y,170,205,82,35,1700000001000] for x,y in [(90,0),(140,0),(90,50)]]
                version=library.save(env,rows,parent=version,
                                     surface=dict(vertices=vertices,triangles=[[0,1,2]]))
            elif cmd.strip()=='clear':
                library.clear()
            print('ready')
`],{cwd:'../..',stdio:['pipe','pipe','inherit']})
  const output=createInterface({input:server.stdout})[Symbol.asyncIterator]()
  const [path,host,links]=JSON.parse((await output.next()).value)
  const actual='http://'+host
  for(const [route,headers] of [['/',{}],['/refresh',{Origin:actual}],['/refresh',{Origin:origin}],['/pilot',{}]]){
    const reply=await fetch(actual+route,{method:'POST',headers})
    assert([403,404].includes(reply.status),'no public scene or pilot endpoint')
  }
  const change=async command=>{server.stdin.write(command+'\n');assert.equal((await output.next()).value,'ready')}
  await ctx.route('**/*',r=>{
    const u=new URL(r.request().url())
    if(u.origin===actual || u.protocol==='file:') return r.continue()
    if(u.origin!==origin || r.request().method()!=='GET'){
      commands.push(u.pathname)
      return r.abort()
    }
    const name=u.pathname
    if(name==='/config') return r.fulfill({json:{profile,links,frames:[],scout:{},pi:true,physical:true,peer:true,streaming:false}})
    if(name==='/live') return r.fulfill({json:null})
    if(name==='/link') return r.fulfill({body:'Fixture'})
    if(name.endsWith('.stl') && /^\/[\w.-]+\.stl$/.test(name))
      return r.fulfill({path:'../../sim/skyarm/upstream/assets'+name,contentType:'model/stl'})
    if(!assets[name]){errors.push(name);return r.abort()}
    let body=readFileSync(assets[name],'utf8')
    if(name==='/app.js') body=body.replace(local,actual)+`\nwindow.probe=()=>surroundings.group.children.find(c=>c.isPoints)?.geometry.attributes.position.count||0
window.probeSurface=()=>{const mesh=surroundings.group.children.find(c=>c.name==='Estimated historical surface')
const dots=surroundings.group.children.find(c=>c.name==='Sparse landmarks')
return {triangles:mesh?.geometry.index.count/3||0,world:mesh?.geometry.attributes.position.array.slice(0,3)||[],
 color:mesh?.geometry.attributes.rgb.array.slice(0,3)||[],visible:!!mesh?.visible&&surroundings.group.visible,
 landmarks:!!dots?.visible}}
window.probeSurfacePixels=()=>{draw();const gl=renderer.getContext()
 const w=gl.drawingBufferWidth,h=gl.drawingBufferHeight,rgba=new Uint8Array(w*h*4)
 gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,rgba)
 let colored=0;for(let i=0;i<rgba.length;i+=4)
   if(rgba[i]>180&&rgba[i]<240&&rgba[i+1]>70&&rgba[i+1]<140&&rgba[i+2]>20&&rgba[i+2]<100)colored++
 return colored}
`
    const headers=name==='/'?{'Content-Security-Policy':"default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; style-src 'unsafe-inline'; img-src 'self' data: blob:; script-src 'self' 'sha256-p9ruqrrvUoHk8B1W8x6/urtDxl5eLM2f53RCknrG03c='; connect-src 'self' wss://"+u.host}:{}
    return r.fulfill({body,headers,contentType:name==='/'?'text/html':'text/javascript'})
  })
  const opener=await ctx.newPage()
  ctx.setDefaultTimeout(8000)
  await opener.goto(pathToFileURL(path).href,{waitUntil:'commit'})
  await opener.waitForURL(actual+'/')
  const button=opener.getByRole('button',{name:/Open Skydive/})
  await button.waitFor()
  const [page]=await Promise.all([ctx.waitForEvent('page'),button.click()])
  const check=async n=>{
    await page.waitForFunction(n=>window.probe?.()===n,n)
    assert(await page.isVisible('#live-map-history'))
    assert.match(await page.textContent('#live-map-saved'),/Saved scan/)
  }
  try{
    await check(3)
    await page.selectOption('#mode','Practice')
    assert.equal(await page.isVisible('#live-map-display'),false)
    assert.equal(await page.evaluate(()=>window.probe()),0)
    await page.selectOption('#mode','Live')
    await check(3)
    await change('new')
    await page.reload()
    await check(4)
    await page.click('#live-map-clear')
    assert.equal(await page.evaluate(()=>window.probe()),0)
    await page.reload()
    await check(4)
    // Real companion poll, with no reload or simulated MessagePort event.
    await change('mesh')
    await page.waitForFunction(()=>window.probeSurface?.().triangles===1)
    await page.click('#fit-surface')
    await page.click('#reset')
    assert((await page.evaluate(()=>window.probeSurfacePixels()))>20)
    await page.reload()
    await page.waitForFunction(()=>window.probeSurface?.().triangles===1)
    await change('clear')
    await page.waitForFunction(()=>window.probeSurface?.().triangles===0)
    assert.equal(await page.isVisible('#fit-surface'),false)
    await page.reload()
    await page.waitForFunction(()=>document.querySelector('#live-map-saved')?.textContent==='No saved scan')
    assert.equal(await page.evaluate(()=>window.probe()),0)
    const capture=1700000001000
    const points=[[100,25,180,10,40,50,capture]]
    const vertices=[[90,0,170,205,82,35,capture],[140,0,170,205,82,35,capture],
      [90,50,170,205,82,35,capture]]
    let surface={vertices,triangles:[[0,1,2]]}
    let preview=false
    await ctx.route(new RegExp('^'+actual+'/(refresh|watch)$'),route=>route.fulfill({json:{
      status:'saved',sync:'current',
      preview,
      scene:{device_id:profile.arm_id,frame:'nominal_arm_base_mm',capture_ms:capture,
        points:preview?[]:points,surface,patches:[],objects:[]}}}))
    await page.reload()
    await page.waitForFunction(()=>window.probeSurface?.().triangles===1)
    assert.equal(await page.isVisible('#live-map-surface'),true)
    assert.equal(await page.isVisible('#live-map-landmarks-control'),true)
    assert.match(await page.textContent('#live-map-count'),/1 surface triangle ·/)
    let mesh=await page.evaluate(()=>window.probeSurface())
    assert(Math.abs(mesh.world[0]-.09)<.00001)
    assert.deepEqual(Array.from(mesh.color),[205,82,35])
    assert.equal(mesh.visible,true)
    assert.equal(mesh.landmarks,false)
    assert((await page.evaluate(()=>window.probeSurfacePixels()))>20)
    await page.check('#live-map-landmarks')
    assert.equal((await page.evaluate(()=>window.probeSurface())).landmarks,true)
    await page.uncheck('#live-map-visibility')
    assert.equal((await page.evaluate(()=>window.probeSurface())).visible,false)
    await page.check('#live-map-visibility')
    surface={vertices:[...vertices,[140,50,170,205,82,35,capture]],
      triangles:[[0,1,2],[1,3,2]]}
    await page.reload()
    await page.waitForFunction(()=>window.probeSurface?.().triangles===2)
    assert.match(await page.textContent('#live-map-count'),/2 surface triangles/)
    preview=true
    await page.reload()
    await page.waitForFunction(()=>document.querySelector('#live-map-saved')?.textContent.includes('Provisional scan'))
    assert.equal((await page.evaluate(()=>window.probeSurface())).triangles,2)
    assert.equal(await page.evaluate(()=>window.probe()),0)
    assert.match(await page.textContent('#live-map-surface'),/Provisional/)
    // The same port can replace a provisional map with older final history.
    const final={status:'saved',sync:'current',preview:false,
      scene:{device_id:profile.arm_id,frame:'nominal_arm_base_mm',capture_ms:capture-1000,
        points:[],surface:{vertices:vertices.map(v=>[...v.slice(0,6),capture-1000]),
          triangles:[[0,1,2]]},patches:[],objects:[]}}
    await page.evaluate(value=>window.testSavedPort.dispatchEvent(
      new MessageEvent('message',{data:value})),final)
    await page.waitForFunction(()=>document.querySelector('#live-map-saved')?.textContent.includes('Saved scan'))
    assert.equal((await page.evaluate(()=>window.probeSurface())).triangles,1)
    await page.evaluate(()=>window.testSavedPort.dispatchEvent(
      new MessageEvent('message',{data:{status:'empty',sync:'current',scene:null}})))
    await page.waitForFunction(()=>window.probeSurface?.().triangles===0)
    preview=false
    await page.reload()
    await page.waitForFunction(()=>window.probeSurface?.().triangles===2)
    await page.selectOption('#mode','Practice')
    assert.equal((await page.evaluate(()=>window.probeSurface())).triangles,0)
    await page.selectOption('#mode','Live')
    await page.waitForFunction(()=>window.probeSurface?.().triangles===2)
    await page.click('#live-map-clear')
    assert.equal((await page.evaluate(()=>window.probeSurface())).triangles,0)
  }catch(e){console.error('Companion status',await opener.textContent('output'),errors);throw e}
  assert.deepEqual(commands,[])
  assert.deepEqual(errors,[])
  console.log('Restored history, refreshed to newer points, respected local and library clears. No pilot requests.',browser.version())
}finally{
  if(server && server.exitCode===null){server.stdin.end();await once(server,'exit')}
  await browser.close()
}
