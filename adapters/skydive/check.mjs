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
     state:'Holding',generation:'offline-test',pilot:true,result:'Test'}:null}))
  await page.route('**/config',async route=>{
    const config=await (await route.fetch()).json()
    config.pi=false
    config.frames=[{...sample,ms:1000},{...sample,ms:2000}]
    await route.fulfill({json:config})
  })
  await page.goto('http://127.0.0.1:8765')
  await page.waitForSelector('article')
  await page.locator('#seek').fill('1')
  assert.equal(await page.locator('.fault').count(),1)
  assert.equal(await page.locator('#leaders circle').count(),6)
  assert.equal(await page.textContent('#alerts'),'J2 temperature · J3 load · J4 fault')
  await page.click('#scout')
  await page.waitForSelector('#servos',{state:'hidden'})
  await page.click('#arm')
  await page.selectOption('#mode','Practice')
  const before=await page.locator('canvas').screenshot()
  await page.locator('#axes input').first().fill('2200')
  await page.click('#axes button')
  assert(!before.equals(await page.locator('canvas').screenshot()))
  stream=true
  await page.selectOption('#mode','Live')
  await page.waitForSelector('#photo')
  await page.locator('#offsets input').first().fill('4')
  await page.locator('#offsets input').nth(2).fill('-3')
  await page.check('#clear')
  await page.click('#send')
  await page.waitForFunction(()=>document.querySelector('#receipt').textContent==='Test receipt')
  assert.deepEqual(commands.find(c=>c.action==='move').delta,[4,0,-3,0,0,0])
  assert.equal(await page.isDisabled('#send'),true)
  await page.click('#stop')
  stream=false
  await page.waitForSelector('#photo',{state:'hidden'})
  assert.equal(await page.locator('article').count(),0)
  assert.equal(await page.locator('.absent').count(),6)
  assert.match(await page.textContent('#legend'),/Pose unknown/)
  assert(commands.some(c=>c.action==='stop'))
  assert(commands.some(c=>c.action==='watch'))
  assert.deepEqual(errors,[])
  console.log('Replay, diagnostics, tabs, practice and live expiry passed')
} finally {
  await browser.close()
}
