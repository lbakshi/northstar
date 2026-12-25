// Run against "npm run practice" only. No live feed, recorded frames or pilot requests.
import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'

const origin='http://127.0.0.1:8767'
const shell=process.env.SKYDIVE_HEADLESS_SHELL
const browser=await chromium.launch({...(shell?{executablePath:shell}:{channel:'chrome'}),headless:true,
  args:['--enable-unsafe-swiftshader','--disable-background-networking']})
try{
  const context=await browser.newContext({viewport:{width:1360,height:960},serviceWorkers:'block'})
  const errors=[], requests=[]
  context.setDefaultTimeout(40000)
  context.on('weberror',error=>errors.push(error.error().message))
  await context.routeWebSocket(/.*/,socket=>{
    errors.push('Unexpected WebSocket')
    return socket.close()
  })
  await context.route('**/*',route=>{
    const {origin:host,pathname}=new URL(route.request().url())
    requests.push(pathname)
    if(host!==origin || ['/pilot','/link','/live','/stream'].includes(pathname)){
      errors.push(pathname)
      return route.abort()
    }
    return route.continue()
  })
  // Serve a synthetic peer page from the same checkout. Only the new tab can
  // navigate to the simulator. Never request a public page or a real Pi feed.
  const portal=await context.newPage()
  const peer='https://skydive.test'
  const config=await (await context.request.get(origin+'/config',{maxRedirects:0})).json()
  assert(config.practice_only && config.practice && !config.frames.length)
  assert(!config.pi && !config.physical && !config.peer && !config.streaming)
  await portal.addInitScript(()=>{ window.WebSocket=class {close(){}} })
  await portal.route(peer+'/**',async route=>{
    const path=new URL(route.request().url()).pathname
    if(path==='/config') return route.fulfill({json:{
      profile:config.profile,links:config.links,scout:config.scout,frames:[],
      pi:true,physical:true,streaming:true,peer:true,practice_only:false
    }})
    if(path==='/link') return route.fulfill({json:'Mock link'})
    if(path==='/' || /\.(js|stl)$/.test(path)){
      const response=await context.request.get(origin+path,{maxRedirects:0})
      return route.fulfill({response})
    }
    errors.push('Unexpected peer request '+path)
    return route.abort()
  })
  await portal.goto(peer)
  await portal.waitForFunction(()=>document.querySelector('#mode').value==='Live')
  await portal.selectOption('#mode','Practice')
  assert.deepEqual(requests,[],'No loopback probes from the peer page')
  const [page]=await Promise.all([context.waitForEvent('page'),portal.click('#local-practice a')])
  await page.waitForSelector('#practice')
  assert.equal(page.url(),origin+'/')
  assert(await page.evaluate(()=>window.opener===null && document.referrer===''))
  assert.equal(await portal.inputValue('#mode'),'Practice')
  await portal.close()
  const text=id=>page.textContent('#'+id)
  const visible=id=>page.locator('#'+id).isVisible()
  const scenario=name=>page.selectOption('#scenario',name)
  async function run(reason){
    const response=page.waitForResponse(r=>r.url()===origin+'/practice/preview')
    await page.click('#plan')
    const result=await (await response).json()
    await page.waitForSelector('#plan:enabled')
    assert.equal(result.reason,reason)
    assert.equal(result.simulation,true)
    assert.equal(result.motion_permitted,false)
    assert.equal(await visible('transport'),result.samples.length>1)
    if(await text('motion')==='Pause') await page.click('#motion')
    return result
  }
  async function verifySample(sample){
    await page.locator('#position').fill(String(sample.at_ms))
    assert.equal(await text('stamp'),(sample.at_ms/1000).toFixed(3)+' s')
    const shown=(await text('tool')).match(/-?\d+/g).map(Number)
    assert.equal(shown.length,3)
    shown.forEach((n,i)=>assert(Math.abs(n-sample.tool_mm[i])<.51))
    const angles=await page.locator('.reading b').allTextContents()
    // The display normalizes a rounded negative zero to 0°.
    assert.deepEqual(angles.map(parseFloat),sample.measured_deg.map(n=>Number(n.toFixed(1)) || 0))
  }
  async function verifyEvidence(frame){
    assert(await visible('evidence'))
    assert.equal(await page.getAttribute('#exposure','src'),frame.image)
    assert.equal(await page.getAttribute('#evidence','data-at-ms'),String(frame.at_ms))
    assert.equal(await text('map-time'),(frame.at_ms/1000).toFixed(3)+' s')
    assert.equal(frame.surface.at_ms,frame.at_ms)
    assert.equal(frame.viewpoint.at_ms,frame.at_ms)
    assert.equal(await page.getAttribute('#evidence','data-reason'),frame.viewpoint.reason)
    assert.equal(await page.getAttribute('#map','data-patches'),String(frame.surface.patch_count))
    assert.equal(await visible('map'),frame.surface.patch_count>0)
    assert.equal(await visible('map-empty'),frame.surface.patch_count===0)
    assert.equal(await visible('predicted'),!!frame.viewpoint.viewpoint_deg)
    assert.match(await text('reconstruction'),/Excluded from clearance/)
    if(frame.viewpoint.viewpoint_deg){
      assert.match(await text('proposal-note'),/Advisory only/)
      assert(await page.locator('#predicted').evaluate(node=>
        node.getContext('2d').getImageData(100,100,1,1).data[3]>0))
    }
  }
  assert.equal(await page.inputValue('#mode'),'Practice')
  assert.equal(await page.locator('#mode option:disabled').count(),2)
  assert(!await visible('pilot'))
  assert.equal(await page.inputValue('#scenario'),'wrist')
  const wrist=await run('reached')
  assert.equal(await text('verdict'),'Detour verified')
  const waypoint=wrist.samples.find(f=>f.phase==='recheck')
  assert(waypoint)
  await verifySample(wrist.samples[0])
  await verifyEvidence(wrist.images[0])
  assert.equal(wrist.images[0].surface.patch_count,0)
  assert.match(await text('route-now'),/0 \/ 2/)
  const first=await page.locator('#wrist').screenshot()
  await verifySample(waypoint)
  await verifyEvidence(wrist.images[1])
  assert(wrist.images[1].surface.patch_count>0)
  assert.match(await text('route-now'),/1 \/ 2/)
  assert(!first.equals(await page.locator('#wrist').screenshot()))
  await page.click('#decision')
  assert.equal(await page.getAttribute('#photo','src'),wrist.images[1].image)
  await page.locator('#position').fill('0')
  await verifyEvidence(wrist.images[0])
  assert.equal(await page.getAttribute('#photo','src'),wrist.images[0].image)
  await page.click('#decision')
  await page.click('#motion')
  await page.waitForFunction(()=>document.querySelector('#motion').textContent==='Play')
  await verifySample(wrist.samples.at(-1))
  await verifyEvidence(wrist.images[1])
  assert.match(await text('route-now'),/2 \/ 2/)
  await page.click('#inspect')
  assert(!await visible('evidence'))
  await page.click('#inspect')
  await verifyEvidence(wrist.images[1])
  await scenario('wrist-occluded')
  const partial=await run('need_observation')
  assert.equal(partial.execution.legs.length,1)
  await verifySample(partial.samples.at(-1))
  await verifyEvidence(partial.images[1])
  assert.equal(partial.images[1].viewpoint.reason,'reveal_marker')
  assert.match(await text('route-now'),/Stopped · 1 \/ 2/)
  assert.match(await text('route-detail'),/Incomplete/)
  await page.locator('#position').fill(String(partial.images[1].at_ms-1))
  await verifyEvidence(partial.images[0])
  assert.doesNotMatch(await text('route-detail'),/Incomplete/)
  assert.doesNotMatch(await text('route-now'),/Stopped/)
  await page.locator('#exposures button').last().click()
  await verifyEvidence(partial.images[1])
  for(const width of [390,320,1360]){
    await page.setViewportSize({width,height:900})
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  }
  await page.click('#clear-preview')
  assert(!await visible('evidence'))
  assert(!await visible('reconstruction'))
  assert.equal(await page.getAttribute('#map','data-patches'),null)
  assert.equal(await page.getAttribute('#exposure','src'),null)
  await scenario('wrist-hidden')
  const hidden=await run('need_observation')
  await verifyEvidence(hidden.images[0])
  assert(!await visible('predicted'))
  assert(!await visible('map'))
  assert.equal(await text('verdict'),'Another view needed')
  assert(await visible('decision'))
  await scenario('wrist-clear')
  const clear=await run('reached')
  await verifyEvidence(clear.images[0])
  assert(!await visible('map'))
  assert.equal(await text('verdict'),'Direct path verified')
  await scenario('crossing')
  const crossing=await run('reached')
  assert(!await visible('evidence'))
  assert(!await visible('decision'))
  assert.match(await text('route-detail'),/lower arm/)
  await verifySample(crossing.samples[3])
  const tool=await text('tool')
  await page.click('#inspect')
  assert.match(await text('legend'),/MARGIN VIOLATION/)
  assert.notEqual(await text('tool'),tool)
  await page.click('#inspect')
  assert.equal(await text('tool'),tool)
  await scenario('direct')
  await run('reached')
  const slider=page.locator('#axes input').first()
  await slider.fill('2047')
  assert(!await visible('transport'))
  assert.equal(await text('verdict'),'Target changed')
  const edited=await run('reached')
  assert.equal(edited.goal_deg[0],0)
  await page.click('#restore-target')
  assert(!await visible('transport'))
  await scenario('blocked')
  await run('blocked_goal')
  assert.equal(await text('verdict'),'Goal blocked')
  assert(await visible('inspect'))
  for(const width of [390,320]){
    await page.setViewportSize({width,height:850})
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  }
  // Cancellation must discard even a completed response with a valid map.
  await scenario('wrist')
  let finish
  const gate=new Promise(resolve=>{finish=resolve})
  await page.route('**/practice/preview',async route=>{
    await gate
    await route.fulfill({json:wrist}).catch(()=>{})
  },{times:1})
  const sent=page.waitForRequest(r=>r.url()===origin+'/practice/preview')
  await page.click('#plan')
  await sent
  await page.click('#clear-preview')
  finish()
  assert.equal(await text('verdict'),'Ready to simulate')
  assert(!await visible('evidence'))
  // A late result must not overwrite another scene or follow the user into Whoosh.
  let release
  const delayed=new Promise(resolve=>{release=resolve})
  await page.route('**/practice/preview',async route=>{
    await delayed
    await route.fulfill({json:crossing}).catch(()=>{})
  })
  await scenario('crossing')
  const waiting=page.waitForRequest(r=>r.url()===origin+'/practice/preview')
  await page.click('#plan')
  await waiting
  await page.click('#scout')
  assert(!await visible('practice'))
  release()
  await page.click('#arm')
  assert.equal(await text('verdict'),'Ready to simulate')
  assert(!await visible('transport'))
  assert(!await visible('pilot'))
  assert(requests.includes('/practice/preview'))
  assert.deepEqual(errors,[])
  console.log('Seven scenes, edited target, measured pose, paired JPEGs, maps, proposals, stops, rewind, cancellation, small screens and isolation passed')
}finally{await browser.close()}
