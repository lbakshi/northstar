// Offline mode transition regression. Every browser request is fulfilled from
// local fixtures. WebSocket is synthetic and no Skydive server is contacted.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {resolve} from 'node:path'
import {chromium} from 'playwright-core'

const here=fileURLToPath(new URL('.',import.meta.url))
const root=resolve(here,'../..')
const read=name=>readFileSync(resolve(root,name))
const profile=JSON.parse(read('sim/so101/twin/bench-v1.json'))
const practice={...JSON.parse(read('sim/so101/planning/bench-v1.json')),
  lens:JSON.parse(read('adapters/vision/wrist-v1.json')),tool_m:[0,0,0]}
const scout=JSON.parse(read('adapters/hardware/whoosh-v2.json'))
const links=Array.from({length:7},(_,i)=>({
  name:'test-link-'+i,quat:'1 0 0 0',pos:i?'0.03 0 0':'0 0 0',
  parts:[{mesh:'sts-test-'+i,quat:'1 0 0 0',pos:'0 0 0'}],
  ...(i===5?{tool_m:[0,0,0]}:{}),
}))
const stl=Buffer.from('solid test\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex .01 0 0\nvertex 0 .01 0\nendloop\nendfacet\nendsolid test\n')
const assets={
  '/': ['adapters/skydive/index.html','text/html'],
  '/app.js': ['adapters/skydive/app.js','text/javascript'],
  '/practice.js': ['adapters/skydive/practice.js','text/javascript'],
  '/perception.js': ['adapters/skydive/perception.js','text/javascript'],
  '/three.module.js': ['adapters/skydive/node_modules/three/build/three.module.js','text/javascript'],
  '/three.core.js': ['adapters/skydive/node_modules/three/build/three.core.js','text/javascript'],
  '/orbit.js': ['adapters/skydive/node_modules/three/examples/jsm/controls/OrbitControls.js','text/javascript'],
  '/loader.js': ['adapters/skydive/node_modules/three/examples/jsm/loaders/STLLoader.js','text/javascript'],
}
const shell=process.env.SKYDIVE_HEADLESS_SHELL
const browser=await chromium.launch({...(shell?{executablePath:shell}:{channel:'chrome'}),headless:true,
  args:['--enable-unsafe-swiftshader','--disable-background-networking']})
try{
  for(const [stream,peer] of [[false,false],[true,false],[true,true]]){
    const origin=peer?'https://skydive.test':'http://127.0.0.1:9933'
    const page=await browser.newPage({viewport:{width:1000,height:750}})
    const errors=[], requests=[], launches=[]
    page.on('pageerror',e=>errors.push(e.message))
    await page.addInitScript(()=>{
      window.__sockets=[]
      class FakeSocket{
        static OPEN=1
        constructor(url){this.url=url;this.readyState=1;window.__sockets.push(this)}
        close(){this.readyState=3;queueMicrotask(()=>this.onclose?.())}
        send(){}
      }
      window.WebSocket=FakeSocket
    })
    await page.context().route('**/*',route=>{
      const url=new URL(route.request().url())
      if(url.href==='http://127.0.0.1:8767/'){
        launches.push(route.request())
        // A missing simulator must leave the public tab in Practice.
        return route.fulfill({status:503,contentType:'text/html',body:'Simulator offline'})
      }
      assert.equal(url.origin,origin,'unexpected external request')
      const path=url.pathname
      requests.push(path)
      if(path==='/config') return route.fulfill({json:{profile,links,frames:[],scout,
        pi:stream,physical:peer,peer,streaming:stream,practice:stream?null:practice,practice_only:false}})
      if(path==='/live') return route.fulfill({json:null})
      if(path==='/link') return route.fulfill({body:'Synthetic link'})
      if(path.endsWith('.stl')) return route.fulfill({body:stl,contentType:'model/stl'})
      if(assets[path]){
        const [file,contentType]=assets[path]
        return route.fulfill({body:read(file),contentType})
      }
      errors.push('unexpected '+path)
      return route.abort()
    })
    // Arm the listener before the transition. The first request can arrive
    // during selectOption and the repeat is scheduled only after processing it.
    async function enterPollingLive(){
      const before=requests.length
      let replies=0
      await Promise.all([
        page.waitForResponse(response=>response.url()===origin+'/live' &&
          response.ok() && ++replies===2,{timeout:5000}),
        page.selectOption('#mode','Live')
      ])
      assert.equal(await page.inputValue('#mode'),'Live')
      assert(requests.slice(before).filter(p=>p==='/live').length>=2,'Live should poll repeatedly')
    }
    await Promise.all([
      stream && page.waitForResponse(origin+'/link',{timeout:5000}),
      page.goto(origin)
    ])
    await page.waitForFunction(()=>document.querySelector('#identity').textContent.includes('so101-bench-01'))
    if(stream){
      await page.waitForFunction(()=>window.__sockets.length===1)
      await page.waitForFunction(()=>document.querySelector('#mode').value==='Live')
      assert.equal(requests.filter(p=>p==='/live').length,0)
      assert(requests.includes('/link'))
    }else{
      await enterPollingLive()
    }
    const launcher=page.locator('#local-practice a')
    assert(!await launcher.isVisible())
    await page.selectOption('#mode','Practice')
    const stopped=requests.length
    assert.equal(await page.locator('#practice').isVisible(),!stream)
    assert.equal(await launcher.isVisible(),peer)
    assert.equal(launches.length,0,'No background probes to loopback')
    if(peer){
      await page.setViewportSize({width:390,height:844})
      await page.locator('#axes input').first().fill('2000')
      const [tab]=await Promise.all([page.context().waitForEvent('page'),launcher.click()])
      await tab.waitForSelector('body:has-text("Simulator offline")')
      assert.equal(launches.length,1)
      assert.equal(launches[0].method(),'GET')
      assert(launches[0].isNavigationRequest())
      assert.equal(await launches[0].headerValue('referer'),null)
      assert(await tab.evaluate(()=>window.opener===null && document.referrer===''))
      await tab.close()
      assert.equal(await page.inputValue('#mode'),'Practice')
      assert.equal(await page.locator('#axes input').first().inputValue(),'2000')
      await page.click('#scout')
      assert(!await launcher.isVisible())
      await page.click('#arm')
      assert(await launcher.isVisible())
    }
    if(stream){
      await page.evaluate(()=>{
        const ws=window.__sockets[0]
        ws.onclose?.()
        ws.onmessage?.({data:new TextEncoder().encode(JSON.stringify({
          capture:Date.now(),id:'so101-bench-01'})+'\n')})
      })
      await page.waitForTimeout(650)
      assert.equal(await page.evaluate(()=>window.__sockets.length),1,'stale close must not reconnect')
      // The old Live link timer is due three seconds after its first response.
      await page.waitForTimeout(2600)
    }else{
      await page.waitForTimeout(450)
      await page.click('#scout')
      await page.waitForTimeout(260)
    }
    assert.deepEqual(requests.slice(stopped),[],'Practice emitted a Live or control request')
    assert.equal(launches.length,Number(peer))
    assert(!requests.some(p=>['/pilot','/stream'].includes(p)))
    assert.deepEqual(errors,[])
    if(!stream){
      await page.click('#arm')
      await enterPollingLive()
    }
    await page.close()
  }
  console.log('Synthetic Live polling and WebSocket transitions stayed isolated in Practice')
}finally{await browser.close()}
