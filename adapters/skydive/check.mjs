// Run against a local server. Intercept the feed inside this single browser context.
import { chromium } from 'playwright-core'
import assert from 'node:assert/strict'
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']})
try {
  const page=await browser.newPage({viewport:{width:1240,height:900}})
  page.setDefaultTimeout(8000)
  const errors=[]
  page.on('pageerror',e=>errors.push(e))
  let stream=false
  const commands=[]
  await page.route('**/pilot',async route=>{
    commands.push(route.request().postDataJSON())
    await route.fulfill({body:'Test receipt'})
  })
  const sample={
    image:'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=',
    row:[[1778,1971,2609,2735,978,2090],Array(6).fill(2047),
      [1024,0,1174,0,0,0],[30,61,30,30,30,30],Array(6).fill(1)],
    faults:[false,false,false,true,false,false]
  }
  await page.route('**/live',route=>route.fulfill({json:stream?
    {...sample,ms:Date.now(),capture:Date.now(),faults:Array(6).fill(false),
     bounds:Array(6).fill([-700,500]),state:'Holding',generation:'offline-test',pilot:true,result:'Test'}:null}))
  await page.route('**/config',async route=>{
    const config=await (await route.fetch()).json()
    config.pi=false
    config.air65=true
    config.radioBench=true
    config.practice_only=false
    config.frames=[{...sample,ms:1000},{...sample,ms:2000}]
    await route.fulfill({json:config})
  })
  await page.goto('http://127.0.0.1:'+(process.env.SKYDIVE_TEST_PORT || '8765'))
  await page.waitForSelector('article')
  await page.locator('#seek').fill('1')
  assert.equal(await page.locator('.fault').count(),1)
  assert.equal(await page.locator('#leaders circle').count(),6)
  assert.equal(await page.textContent('#alerts'),'J2 temperature · J3 load · J4 fault')
  await page.click('#scout')
  await page.waitForSelector('#servos',{state:'hidden'})
  assert.equal(await page.locator('#workspace-link').isVisible(),false)
  assert.equal(await page.textContent('#scout'),'AIR65 R')
  assert.equal(await page.isVisible('#arm-grid'),false)
  let stale=false
  await page.route('**/air65',route=>route.fulfill({json:{
    vehicle_id:'whoosh-01',observation_id:'bench-id',source:'usb',received_unix_ns:(Date.now()-(stale?5000:0))*1e6,
    telemetry:{craft_name:'AIR65 R',board:'BETAFPVG473_V2',firmware:'test',
      roll_deg:2,pitch_deg:-1,yaw_deg:42,detected_cells:0,reported_v:.7,transmitter:{configured_mhz:5658},
      receiver:{armed:false,rx_loss:false,telemetry_feature_enabled:true,
        switch_ranges:{arm:[{aux:1}]},input_channels:{roll:1,pitch:2,throttle:3,yaw:4},
        channels_us:[1580,1500,1420,988,1000]}}
  }}))
  await page.click('#air-toggle')
  await page.waitForSelector('#air-usb.good')
  assert.deepEqual(await page.locator('.air-channel b').allTextContents(),['1580','1500','988','1420','1000'])
  stale=true
  await page.waitForFunction(()=>document.getElementById('air-roll').textContent==='—')
  assert.equal(await page.textContent('#air-arm'),'Arm state unknown')
  assert.equal(await page.locator('.air-track i:visible').count(),0)
  assert.equal(commands.length,0)
  await page.click('#arm')
  await page.selectOption('#mode','Practice')
  const workspace=page.locator('#workspace-link')
  assert.equal(await workspace.isVisible(),true)
  assert.equal(await workspace.getAttribute('href'),'/workspace')
  await page.selectOption('#mode','Replay')
  assert.equal(await workspace.isVisible(),false)
  await page.selectOption('#mode','Practice')
  const before=await page.locator('#scene canvas').screenshot()
  await page.locator('#axes input').first().fill('2200')
  await page.click('#axes button')
  assert(!before.equals(await page.locator('#scene canvas').screenshot()))
  stream=true
  await page.selectOption('#mode','Live')
  assert.equal(await workspace.isVisible(),false)
  await page.waitForSelector('#photo')
  assert.equal(await page.locator('#practice').isVisible(),false)
  // MuJoCo's gripperframe at the measured counts above, rounded to millimetres.
  assert.equal(await page.textContent('#tool'),'Tool XYZ ≈ 158 / 60 / -4 mm')
  assert.equal(await page.locator('#tool').isVisible(),true)
  const wrist=page.getByRole('button',{name:'J5 wrist roll',exact:true})
  await wrist.click()
  const ring=page.locator('#near-arc')
  const originalArc=await ring.getAttribute('d')
  const view=await page.locator('#scene').boundingBox()
  await page.mouse.move(view.x+view.width*.25,view.y+view.height*.75)
  await page.mouse.down()
  await page.mouse.move(view.x+view.width*.5,view.y+view.height*.82,{steps:8})
  await page.mouse.up()
  assert.notEqual(await ring.getAttribute('d'),originalArc)
  await page.click('#reset')
  await page.locator('.joint-pin').first().click()
  await page.mouse.move(view.x+105,view.y+160)
  await page.mouse.down()
  await page.mouse.move(view.x+105,view.y+130)
  await page.mouse.up()
  const edge=await ring.boundingBox()
  assert(edge.height<edge.width*.12)
  const arrow=await page.locator('#raise').boundingBox()
  await page.mouse.move(arrow.x+12,arrow.y+12)
  await page.mouse.down()
  await page.mouse.move(arrow.x+12+13*Math.sign(arrow.x+12-edge.x-edge.width/2),arrow.y+12,{steps:4})
  await page.mouse.up()
  assert(Number(await page.locator('#offsets input').first().inputValue())>10)
  await page.click('#zero')
  await page.locator('.joint-pin').first().click()
  await page.click('#reset')
  await page.click('#swarm')
  await page.waitForSelector('#photo')
  assert(await page.isVisible('#airframe canvas'))
  assert(await page.isVisible('#scene canvas'))
  await page.click('#fleet summary')
  const cards=page.locator('#fleet-cards section')
  await cards.nth(3).waitFor()
  assert.equal(await cards.count(),4)
  for(let i=0;i<4;i++){
    await cards.nth(i).locator('input[type=range]').first().fill(String(i+11))
    if(i%2===0) await cards.nth(i).locator('input[type=checkbox]').check()
  }
  await page.click('#fleet-center')
  assert.deepEqual(await cards.locator('input[type=range]:first-of-type').evaluateAll(
    nodes=>nodes.filter((_,i)=>i%3===0).map(n=>Number(n.value))),[0,12,0,14])
  await page.click('#fleet summary')
  let release
  const pending=new Promise(resolve=>{release=resolve})
  await page.route('**/radio',async route=>{
    const command=route.request().postDataJSON()
    assert.equal(command.vehicle_id,'whoosh-01')
    assert.equal(command.action,'roll+')
    await pending
    await route.fulfill({body:'Center verified'})
  })
  stale=false
  await page.click('#air-toggle')
  await page.waitForSelector('#air-usb.good')
  await page.check('#stick-clear')
  await page.getByRole('button',{name:'Roll +',exact:true}).click()
  assert(await page.isEnabled('#stick-stop'))
  await page.getByRole('button',{name:'J5 wrist roll',exact:true}).click()
  const roll=page.locator('#offsets input').nth(4)
  await page.click('#raise')
  assert.equal(await roll.inputValue(),'10')
  await page.locator('#knob').press('ArrowDown')
  assert.equal(await roll.inputValue(),'0')
  await page.check('#clear')
  await page.locator('#scene').scrollIntoViewIfNeeded()
  const arcPoints=await page.locator('#near-arc').evaluate(path=>{
    const {x,y}=path.ownerSVGElement.getBoundingClientRect()
    return [.5,.54,.58,.62].map(f=>{
      const pt=path.getPointAtLength(path.getTotalLength()*f)
      return [x+pt.x,y+pt.y]
    })
  })
  await page.mouse.move(...arcPoints[0])
  await page.mouse.down()
  for(const point of arcPoints.slice(1)) await page.mouse.move(...point)
  await page.mouse.up()
  const dragged=Number(await roll.inputValue())
  assert(dragged>0 && dragged<500)
  await page.getByRole('button',{name:'J3 elbow flex',exact:true}).click()
  await page.click('#lower')
  assert.equal(await page.locator('#offsets input').nth(2).inputValue(),'-10')
  assert.equal(Number(await roll.inputValue()),dragged)
  await page.getByRole('button',{name:'J5 wrist roll',exact:true}).click()
  assert.match(await page.locator('#turn').innerText(),/Wrist roll|wrist roll/i)
  assert(!await page.isChecked('#clear'))
  assert(!commands.some(c=>c.action==='move'))
  await roll.fill('498')
  await page.click('#raise')
  assert.equal(await roll.inputValue(),'500')
  assert(await page.isDisabled('#raise'))
  await page.click('#zero')
  await page.locator('#offsets input').first().fill('440')
  await page.locator('#offsets input').nth(2).fill('-3')
  await page.check('#clear')
  await page.click('#send')
  await page.waitForFunction(()=>document.querySelector('#receipt').textContent==='Test receipt')
  assert.deepEqual(commands.find(c=>c.action==='move').delta,[440,0,-3,0,0,0])
  assert.equal(await page.isDisabled('#send'),true)
  release()
  await page.waitForFunction(()=>document.getElementById('stick-result').textContent==='Center verified')
  await page.click('#stop')
  stream=false
  await page.waitForSelector('#photo',{state:'hidden'})
  assert.equal(await page.locator('#tool').isVisible(),false)
  assert.equal(await page.locator('article').count(),0)
  assert.equal(await page.locator('.absent').count(),6)
  assert.match(await page.textContent('#legend'),/Pose unknown/)
  assert(commands.some(c=>c.action==='stop'))
  assert(commands.some(c=>c.action==='watch'))
  await page.selectOption('#mode','Practice')
  const beforeComparison=commands.length
  await workspace.click()
  await page.waitForSelector('#camera')
  await page.click('#next')
  assert.match(await page.textContent('#title'),/Detail/)
  await page.click('#truth')
  assert.match(await page.textContent('#summary'),/hidden from Astra/)
  await page.click('#next')
  assert.match(await page.textContent('#title'),/Wide/)
  await page.click('#next')
  assert.match(await page.textContent('#estimate'),/2.5 mm over/)
  await page.getByRole('button',{name:'Removed'}).click()
  await page.locator('#timeline').fill('3')
  assert.equal(await page.textContent('#title'),'Position unresolved')
  assert.equal(commands.length,beforeComparison)
  assert.deepEqual(errors,[])
  console.log('Replay, diagnostics, tabs, practice, live expiry and active perception passed')
} finally {
  await browser.close()
}
