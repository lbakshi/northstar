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
    if(name==='/app.js') body=body.replace(local,actual)+'\nwindow.probe=()=>surroundings.group.children.find(c=>c.isPoints)?.geometry.attributes.position.count||0'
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
    await change('clear')
    await page.reload()
    await page.waitForFunction(()=>document.querySelector('#live-map-saved')?.textContent==='No saved scan')
    assert.equal(await page.evaluate(()=>window.probe()),0)
  }catch(e){console.error('Companion status',await opener.textContent('output'),errors);throw e}
  assert.deepEqual(commands,[])
  assert.deepEqual(errors,[])
  console.log('Restored history, refreshed to newer points, respected local and library clears. No pilot requests.',browser.version())
}finally{
  if(server && server.exitCode===null){server.stdin.end();await once(server,'exit')}
  await browser.close()
}
