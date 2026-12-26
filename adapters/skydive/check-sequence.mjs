// Run against an offline Skydive server. All pilot and observation traffic is mocked.
import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']})
try{
  const page=await browser.newPage({viewport:{width:1280,height:900},serviceWorkers:'block'})
  page.setDefaultTimeout(5000)
  const errors=[],commands=[]
  page.on('pageerror',e=>errors.push(e))
  let id,delay=0
  const pose=[1778,1971,2609,2735,978,2090]
  const s={state:'Holding',generation:'a',busy:[],pilot:true,result:'Ready',
    bounds:pose.map(()=>[-100,100]),torque:pose.map(()=>1),faults:pose.map(()=>false),
    row:[pose,pose,pose.map(()=>0),pose.map(()=>30),pose.map(()=>0)],
    image:'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='}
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
  await page.goto('http://127.0.0.1:'+(process.env.SKYDIVE_TEST_PORT||8765))
  await page.selectOption('#mode','Live')
  await page.click('#sequence')
  const run=page.locator('#run-steps')
  await page.fill('#moves','60 0 0 0 0 0\n50 0 0 0 0 0')
  assert.ok(await run.isDisabled())
  await page.fill('#moves','10 -10 0 0 0 0\n0 0 10 0 0 0')
  await run.click()
  await page.waitForTimeout(300)
  assert.equal(commands.length,1)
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
  settle('c',commands[0].delta)
  await page.waitForSelector('#step-status:text("Moving 2")')
  await page.waitForTimeout(100)
  assert.deepEqual(commands[1].pose,s.row[0])
  assert.equal(commands[1].generation,'c')
  settle('d',commands[1].delta)
  await page.waitForSelector('#receipt:text("Sequence settled")')
  await run.click()
  await page.click('#stop')
  settle('e',commands[0].delta)
  await page.waitForTimeout(400)
  assert.deepEqual(commands.map(c=>c.action),['move','move','move','stop'])
  await run.click()
  settle('f',[5,0,0,0,0,0])
  await page.waitForTimeout(500)
  assert.equal(commands.at(-1).action,'stop')
  await run.click()
  delay=1000
  await page.waitForTimeout(1100)
  assert.deepEqual(commands.slice(-4).map(c=>c.action),['move','stop','move','stop'])
  assert.deepEqual(errors,[])
  console.log('Sequence checks passed')
}finally{await browser.close()}
