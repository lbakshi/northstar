// Run against an offline Skydive server. All pilot and observation traffic is mocked.
import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const source=name=>readFileSync(new URL(name,import.meta.url),'utf8')
const packed=Buffer.from(source('index.html').match(/<template id="b0033-v3">([^<]+)/)[1],'base64')
let offset=0
for(const [,min,max] of JSON.parse(source('app.js').match(/const kitBoxes=(.*)\.map/)[1])){
  const vertices=packed.readUInt16LE(offset), triangles=packed.readUInt16LE(offset+2)
  offset+=4
  for(let axis=0;axis<3;axis++){
    const values=Array.from({length:vertices},(_,i)=>packed.readInt16LE(offset+6*i+2*axis))
    assert.equal(Math.min(...values),min[axis])
    assert.equal(Math.max(...values),max[axis])
  }
  offset+=6*(vertices+triangles)
}
assert.equal(offset,packed.length)
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']})
try{
  const page=await browser.newPage({viewport:{width:1280,height:900},serviceWorkers:'block'})
  page.setDefaultTimeout(5000)
  const errors=[],commands=[]
  page.on('pageerror',e=>{console.error(e);errors.push(e)})
  let id,delay=0
  const pose=[1778,1971,2609,2735,978,2090]
  const s={state:'Holding',generation:'a',busy:[],pilot:true,result:'Ready',
    bounds:pose.map(()=>[-100,100]),torque:pose.map(()=>1),faults:pose.map(()=>false),
    row:[pose,pose,pose.map(()=>0),pose.map(()=>30),pose.map(()=>0)],
    image:await page.evaluate(()=>{
      const canvas=document.createElement('canvas')
      canvas.width=800
      canvas.height=600
      const ctx=canvas.getContext('2d')
      ctx.fillStyle='#243c44'
      ctx.fillRect(0,0,800,600)
      ctx.fillStyle='#ffffff'
      ctx.font='24px system-ui'
      ctx.textAlign='center'
      ctx.fillText('Simulated camera · Hardware disconnected',400,300)
      return canvas.toDataURL()
    })}
  await page.route('**/config',async r=>{
    const config=await (await r.fetch()).json()
    id=config.profile.arm_id
    await r.fulfill({json:{...config,pi:false,physical:true,streaming:false}})
  })
  await page.route('**/live',r=>r.fulfill({json:{...s,id,ms:Date.now()-delay,capture:Date.now()-delay}}))
  await page.route('**/pilot',r=>{
    const cmd=r.request().postDataJSON()
    if(cmd.action!=='watch') commands.push(cmd)
    return r.fulfill({body:'ok'})
  })
  const requests=[]
  page.on('request',r=>requests.push(new URL(r.url()).pathname))
  await page.addInitScript(()=>{
    const original=HTMLCanvasElement.prototype.getContext
    window.glCalls=0
    HTMLCanvasElement.prototype.getContext=function(type,...args){
      if(type.includes('webgl')) window.glCalls++
      return original.call(this,type,...args)
    }
  })
  await page.goto('http://127.0.0.1:'+(process.env.SKYDIVE_TEST_PORT||8765)+'#agent')
  await page.waitForFunction(()=>document.getElementById('mode').onchange!==null)
  await page.selectOption('#mode','Live')
  const run=page.locator('#run-steps'), fields=page.locator('#move-list input')
  await page.waitForSelector('#steps')
  assert.equal(await fields.count(),6)
  assert.ok(await run.isDisabled())
  await fields.first().fill('60')
  await page.click('#preview-steps')
  assert.equal(await page.getAttribute('#route-label','data-poses'),'1')
  await page.click('#preview-steps')
  await page.click('#add-move')
  assert.equal(await fields.count(),12)
  await fields.nth(6).fill('50')
  assert.ok(await run.isDisabled())
  await fields.first().fill('10')
  await fields.nth(1).fill('-10')
  await fields.nth(6).fill('0')
  await fields.nth(8).fill('10')
  const paste=text=>fields.first().evaluate((field,text)=>{
    const data=new DataTransfer()
    data.setData('text/plain',text)
    field.dispatchEvent(new ClipboardEvent('paste',{clipboardData:data,bubbles:true,cancelable:true}))
  },text)
  await paste('60 0 0 0 0 0\n50 0 0 0 0 0')
  assert.ok(await run.isDisabled())
  s.bounds=pose.map(()=>[-600,600])
  s.generation='wide'
  await page.waitForFunction(()=>document.querySelector('#offsets input').max==='600')
  // Place a synthetic obstacle on the lens path halfway through move two.
  const camera=page.locator('#camera-path')
  await paste('50 0 0 0 0 0\n250 0 0 0 0 0')
  await page.click('#preview-steps')
  const xyz=(await camera.textContent()).match(/sequence \(2\) ([-\d/]+) mm/)[1].split('/').map(Number)
  await page.click('#preview-steps')
  assert.match(await camera.textContent(),/Arducam now/)
  await page.setViewportSize({width:920,height:720})
  assert.ok(await page.isHidden('#servos'))
  await page.waitForSelector('#joint-readings tbody tr')
  assert.equal(await page.locator('#joint-readings tbody tr').count(),6)
  const small=(await page.locator('#photo').boundingBox()).height
  await page.uncheck('#agent-details')
  assert.ok((await page.locator('#photo').boundingBox()).height>small)
  await page.check('#agent-details')
  await page.check('#agent-map')
  await page.setInputFiles('#history-file',{name:'sample.json',mimeType:'application/json',
    buffer:Buffer.from(JSON.stringify({schema:'skydive-map-v1',device_id:id,frame:'nominal_arm_base_mm',
      motion_permitted:false,capture_ms:1,points:[[...xyz,1]]}))})
  await page.waitForSelector('#history-result:text("1 prior points")')
  await paste('50 0 0 0 0 0\n500 0 0 0 0 0\n0 0 0 0 0 20')
  await page.click('#preview-steps')
  assert.match(await camera.textContent(),/possible overlap · Move 2 at [1-9]\d?%/)
  await page.uncheck('#agent-map')
  if(process.env.AGENT_SHOT) await page.screenshot({path:process.env.AGENT_SHOT})
  assert.deepEqual((await page.locator('#joint-readings tbody tr').first().locator('td').allTextContents()).slice(0,2),['1778','1778'])
  assert.ok((await page.locator('#photo').boundingBox()).width>480)
  assert.ok(await camera.isVisible())
  await page.check('#auto-path')
  await fields.first().fill('49')
  await page.waitForSelector('#route-label:text("Move 3")')
  await page.uncheck('#auto-path')
  assert.match(await page.textContent('#route-label'),/Move 3/)
  assert.equal(await page.evaluate(()=>window.glCalls),0)
  assert.deepEqual(requests.filter(x=>/three.module|OrbitControls|STLLoader|\.stl/i.test(x)),[])
  await page.setViewportSize({width:1280,height:900})
  await page.click('#human-view')
  await page.waitForSelector('#scene canvas')
  assert.equal(await fields.nth(6).inputValue(),'500')
  await page.click('#preview-steps')
  assert.match(await camera.textContent(),/possible overlap · Move 2/)
  await page.click('#agent-view')
  await page.waitForSelector('body.agent')
  assert.equal(await page.locator('#scene canvas').count(),0)
  await page.click('#human-view')
  await page.waitForSelector('#scene canvas')
  assert.equal(commands.length,0)
  await paste('230 -160 0 0 0 0\n180 -220 215 -90 80 80\n130 0 -230 0 0 0')
  assert.match(await camera.textContent(),/Arducam now/)
  assert.equal(await fields.nth(11).inputValue(),'80')
  for(const [width,height] of [[1100,660],[1280,720],[1280,900]]){
    await page.setViewportSize({width,height})
    for(const selector of ['#stop','#run-steps','#add-move','#preview-steps','#monitor','#scene']){
      const r=await page.locator(selector).boundingBox()
      assert.ok(r && r.y>=0 && r.y+r.height<=height && r.x+r.width<=width,selector+' outside cockpit')
    }
  }
  const measured=await page.textContent('#tool')
  const before=await page.locator('#scene canvas').screenshot()
  await page.click('#preview-steps')
  assert.equal(await page.getAttribute('#route-label','data-poses'),'3')
  await page.waitForSelector('#route-label:text("Move 2")')
  assert.equal(await page.textContent('#tool'),measured)
  assert.equal(commands.length,0)
  assert.ok(!before.equals(await page.locator('#scene canvas').screenshot()))
  await page.waitForSelector('#route-label:text("Final pose")')
  const destination=await page.textContent('#route-label')
  assert.match(destination,/Blue target ≈ -?\d+ \/ -?\d+ \/ -?\d+ mm/)
  await page.waitForTimeout(400)
  assert.equal(await page.textContent('#route-label'),destination)
  assert.equal(await page.textContent('#tool'),measured)
  assert.equal(commands.length,0)
  if(process.env.PREVIEW_SHOT) await page.screenshot({path:process.env.PREVIEW_SHOT})
  await page.click('#add-move')
  assert.ok(await page.isHidden('#route-label'))
  await page.getByRole('button',{name:'Remove Move 4'}).click()
  await page.getByRole('button',{name:'Remove Move 3'}).click()
  assert.equal(await fields.count(),12)
  await paste('10 -10 0 0 0 0\n0 0 10 0 0 0')
  await page.click('#agent-view')
  await run.click()
  await page.waitForTimeout(300)
  assert.equal(commands.length,1)
  assert.deepEqual(commands[0].delta,[10,-10,0,0,0,0])
  assert.ok(await fields.first().isDisabled())
  s.generation='b'
  s.state='Moving'
  await page.waitForSelector('#drive:text("Moving")')
  assert.equal(commands.length,1)
  function settle(generation,delta){
    s.state='Holding'
    s.result='Settled · measured Δ '+JSON.stringify(delta)
    s.generation=generation
    s.row[0]=s.row[1]=s.row[1].map((v,i)=>v+delta[i])
  }
  settle('checked',commands[0].delta)
  s.state='Checking'
  await page.waitForSelector('#step-status:text("Waiting for verified hold")')
  await page.waitForTimeout(200)
  assert.equal(commands.length,1)
  s.generation='c'
  s.state='Holding'
  await page.waitForSelector('#step-status:text("Moving 2")')
  await page.waitForTimeout(100)
  assert.deepEqual(commands[1].pose,s.row[0])
  assert.equal(commands[1].generation,'c')
  settle('d',commands[1].delta)
  await page.waitForSelector('#receipt:text("Sequence settled")')
  await run.click()
  await page.click('#stop')
  assert.ok(await page.isHidden('#sequence-stop'))
  await page.waitForSelector('#receipt:text("Stop button pressed")')
  settle('e',commands[0].delta)
  await page.waitForTimeout(400)
  assert.deepEqual(commands.map(c=>c.action),['move','move','move','stop'])
  await run.click()
  settle('f',[5,0,0,0,0,0])
  await page.waitForTimeout(500)
  assert.equal(commands.at(-1).action,'stop')
  assert.match(await page.innerText('#sequence-stop'),/Move 1 · Unexpected goal/)
  s.state='Stopped'
  s.result='Pilot stop'
  s.events=[{id:1,ms:Date.now(),tone:'stop',text:'Stopped by operator · press Resume when ready'}]
  await page.waitForSelector('#feedback:text("Sequence requested stop")')
  await page.waitForSelector('#toasts:has-text("Stop request received")')
  assert.doesNotMatch(await page.innerText('#toasts'),/by operator/)
  assert.equal(commands.at(-1).action,'stop')
  s.state='Holding'
  s.result='Ready'
  s.generation='recovered'
  await page.waitForSelector('#sequence-stop',{state:'hidden'})
  await run.click()
  delay=1000
  await page.waitForTimeout(1100)
  assert.deepEqual(commands.slice(-4).map(c=>c.action),['move','stop','move','stop'])
  assert.match(await page.innerText('#sequence-stop'),/Live feedback or interlock/)
  delay=0
  s.state='Holding'
  s.generation='timeout-test'
  await run.click()
  await page.waitForTimeout(150)
  settle('timeout',commands.at(-1).delta)
  s.state='Checking'
  await page.waitForSelector('#sequence-stop:text("Hold recheck timed out")')
  await page.waitForTimeout(150)
  assert.deepEqual(commands.slice(-2).map(c=>c.action),['move','stop'])
  s.state='Holding'
  s.generation='thermal-test'
  await run.click()
  s.generation='thermal'
  s.state='Checking'
  s.result='Motion cancelled · thermal pause · test'
  await page.waitForSelector('#sequence-stop:text("Controller state Checking")')
  await page.waitForTimeout(200)
  assert.deepEqual(commands.slice(-2).map(c=>c.action),['move','stop'])
  s.state='Stopped'
  const joints=['shoulder_pan','shoulder_lift','elbow_flex','wrist_flex','wrist_roll','gripper']
  for(const [i,joint] of joints.entries()){
    s.hold_ticket='local-'+i
    s.hold_joint=joint
    s.row[1]=[...s.row[0]]
    s.row[1][i]-=12
    const hold=page.locator('#match-hold')
    await hold.waitFor({state:'visible'})
    assert.equal(await hold.textContent(),'Hold '+joint.replaceAll('_',' ')+
      ' here · '+s.row[1][i]+' → '+s.row[0][i])
    const sent=page.waitForRequest(r=>r.url().endsWith('/pilot') && r.postDataJSON().action==='match_hold')
    await hold.click()
    const body=(await sent).postDataJSON()
    assert.equal(body.joint,joint)
    assert.equal(body.ticket,'local-'+i)
    delete s.hold_ticket
    await hold.waitFor({state:'hidden'})
  }
  assert.deepEqual(errors,[])
  console.log('Sequence checks passed')
}finally{await browser.close()}
