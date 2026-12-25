// Only the loopback example server. Never use a production URL or real issues.
import assert from 'node:assert/strict'
import {chromium} from 'playwright-core'
const origin='http://127.0.0.1:8778'
const shell=process.env.SKYDIVE_HEADLESS_SHELL
const browser=await chromium.launch({...(shell?{executablePath:shell}:{channel:'chrome'}),
  headless:true,args:['--disable-background-networking']})
try{
  const page=await browser.newPage({viewport:{width:1050,height:680}})
  const errors=[]
  page.on('pageerror',e=>errors.push(String(e)))
  await page.route('**/*',route=>{
    const url=new URL(route.request().url())
    if(url.origin===origin && ['/','/astra/queue','/examples'].includes(url.pathname)) return route.continue()
    errors.push('Unexpected request '+url.pathname)
    return route.abort()
  })
  await page.goto(origin)
  const click=id=>page.locator('#'+id).click({timeout:3000})
  const count=n=>page.waitForFunction(n=>document.querySelectorAll('#astra-waiting li').length===n,n,{timeout:5000})
  const initial=await page.locator('#astra-active b').textContent({timeout:3000})
  await click('reset-examples')
  await page.waitForFunction(id=>document.querySelector('#astra-active b')?.textContent!==id,initial,{timeout:4000})
  await count(2)
  await page.waitForSelector('#astra-active b',{timeout:4000})
  const active=await page.textContent('#astra-active')
  await click('astra-clear')
  await click('astra-clear')
  await count(0)
  assert.equal(await page.textContent('#astra-active'),active)
  await page.fill('#examples input','Spot the ornament')
  await page.click('#examples button[type=submit]')
  await count(1)
  await click('astra-cancel')
  await click('astra-cancel')
  await page.waitForFunction(()=>document.querySelector('#astra-active').textContent==='No active task',null,{timeout:5000})
  await count(1)
  await click('advance')
  await count(0)
  assert.match(await page.textContent('#astra-active'),/Spot the ornament/)
  await click('reset-examples')
  await count(2)
  for(const width of [1050,390]){
    await page.setViewportSize({width,height:850})
    assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth))
    if(process.env.ASTRA_SCREEN_DIR)await page.screenshot({path:process.env.ASTRA_SCREEN_DIR+'/desk-'+width+'.png'})
  }
  assert.deepEqual(errors,[])
  console.log('Loopback demo passed clear, add, cancel, advance, reset and mobile/desktop width checks.')
}finally{await browser.close()}
