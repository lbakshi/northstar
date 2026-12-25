// Standalone local queue desk with synthetic responses; no server or hardware.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {resolve} from 'node:path'
import {chromium} from 'playwright-core'

const here=fileURLToPath(new URL('.',import.meta.url))
const template=readFileSync(resolve(here,'astra_desk.html'),'utf8')
assert(!template.includes('<!--STYLE-->') && !template.includes('<!--PANEL-->') &&
  !template.includes('/*QUEUE*/'),'desk must be self-contained')
assert(template.includes('/*DEMO*/'),'server retains only its demo switch')
const shell=process.env.SKYDIVE_HEADLESS_SHELL
const browser=await chromium.launch({...(shell?{executablePath:shell}:{channel:'chrome'}),headless:true,
  args:['--disable-background-networking']})
try{
  const origin='http://127.0.0.1:9935',page=await browser.newPage({viewport:{width:1050,height:800}})
  const errors=[],requests=[],posts=[]
  let demo=false,queue={online:false},slow=false,conflict=false,lost=false
  page.on('pageerror',error=>errors.push(error.message))
  await page.route('**/*',async route=>{
    const url=new URL(route.request().url())
    assert.equal(url.origin,origin,'no external browser request')
    requests.push([route.request().method(),url.pathname])
    if(url.pathname==='/') return route.fulfill({body:template.replace('/*DEMO*/',String(demo)),contentType:'text/html'})
    if(url.pathname==='/astra/queue'){
      if(route.request().method()==='POST'){
        assert.equal(await route.request().headerValue('x-skydive'),'astra')
        assert.equal(await route.request().headerValue('content-type'),'application/json')
        posts.push(route.request().postDataJSON())
        if(conflict){queue={...queue,session:'s2',active:{id:'issue-51-new',goal:'Another shot'}}
          return route.fulfill({status:409,json:{ok:false}})}
        if(lost) return route.abort()
        return route.fulfill({json:{ok:true}})
      }
      if(slow) await new Promise(resolve=>setTimeout(resolve,3200))
      return route.fulfill({json:queue})
    }
    if(url.pathname==='/examples') return route.fulfill({json:{message:'Example updated'}})
    errors.push('Unexpected '+url.pathname)
    return route.abort()
  })
  await page.goto(origin)
  assert(await page.isVisible('#astra-queue'))
  assert.equal(await page.textContent('#heading'),'Astra queue monitor')
  assert.equal(await page.locator('#context a').count(),2)
  assert.equal(await page.locator('#context a').nth(0).getAttribute('href'),
    'https://github.com/lbakshi/northstar/issues/new?labels=astra-task&template=astra-task.md')
  assert.equal(await page.locator('#context a').nth(1).getAttribute('href'),
    'https://github.com/lbakshi/northstar/issues?q=is%3Aissue+is%3Aclosed+label%3Aastra-task')
  assert((await page.textContent('#context')).includes('the arm can move automatically'))
  assert((await page.textContent('#context')).includes('even with Terminal closed'))
  assert((await page.textContent('#context')).includes('Stop Astra Background.command'))
  assert((await page.textContent('#context')).includes('Reapply astra-task to approve one new attempt'))
  assert((await page.textContent('#context')).includes('closes completed issues'))
  assert((await page.textContent('#context')).includes('task failure or stop, Astra checks the next eligible issue'))
  assert((await page.textContent('#context')).includes('Issues closed by anyone leave this queue'))
  await page.waitForFunction(()=>document.querySelector('#astra-state').textContent==='Offline')
  assert(await page.isDisabled('#astra-clear'))
  assert(await page.isDisabled('#astra-cancel'))
  queue={online:true,session:'s1',active:{id:'issue-42-abc',goal:'<img src=x onerror=window.injected=1>'},
    waiting:[{id:'issue-43-def',goal:'Find angle'},{id:'issue-44-ghi',goal:'Film star'}],
    action:'Inspect <script>unsafe</script>',clearing:false,cancelling:false}
  await page.waitForFunction(()=>document.querySelector('#astra-state').textContent==='Connected')
  await page.evaluate(()=>{
    window.queueMessages=[]
    new MutationObserver(()=>window.queueMessages.push(document.querySelector('#astra-message').textContent))
      .observe(document.querySelector('#astra-message'),{childList:true,subtree:true})
  })
  assert.equal(await page.locator('#astra-active img').count(),0)
  assert.equal(await page.evaluate(()=>window.injected),undefined)
  assert.equal(await page.textContent('#astra-active'),'#42'+queue.active.goal)
  assert.equal(await page.locator('#astra-active a').getAttribute('href'),
    'https://github.com/lbakshi/northstar/issues/42')
  assert.equal(await page.locator('#astra-waiting a').count(),2)
  assert.equal(await page.textContent('#astra-action'),queue.action)
  // A fresh GitHub snapshot drops both a manually closed active issue and a closed waiting issue.
  const initialQueue=queue
  await page.click('#astra-cancel')
  assert.equal(await page.textContent('#astra-cancel'),'Confirm cancel')
  assert.equal(posts.length,0,'first click is only a confirmation')
  queue={...queue,active:null,waiting:[queue.waiting[1]],action:'No claimed goal'}
  await page.waitForFunction(()=>document.querySelector('#astra-active').textContent==='No active task' &&
    document.querySelector('#astra-wait-count').textContent==='1')
  assert.equal(await page.textContent('#astra-waiting'),'#44Film star')
  assert.equal(await page.textContent('#astra-action'),'No claimed goal')
  assert.equal(await page.textContent('#astra-cancel'),'Cancel active','closed active task clears confirmation')
  assert.equal(await page.textContent('#astra-message'),'Queue changed · Review current tasks')
  assert(await page.isDisabled('#astra-cancel'))
  assert.equal(posts.length,0,'refresh sends no cancellation')
  queue={...queue,waiting:[]}
  await page.waitForFunction(()=>document.querySelector('#astra-wait-count').textContent==='0')
  assert(await page.isDisabled('#astra-clear'),'closed waiting task leaves no clear action')
  assert.equal(posts.length,0,'refresh sends no label writes')
  queue=initialQueue
  await page.waitForFunction(()=>document.querySelector('#astra-active').textContent.includes('#42') &&
    document.querySelector('#astra-wait-count').textContent==='2')
  await page.click('#astra-clear')
  assert.equal(posts.length,0,'first click does not send')
  queue={...queue,waiting:[queue.waiting[0],{id:'issue-45-jkl',goal:'Changed waiting issue'}]}
  await page.waitForFunction(()=>document.querySelector('#astra-waiting').textContent.includes('#45'))
  assert.equal(await page.textContent('#astra-clear'),'Clear waiting','changed IDs invalidate confirmation')
  await page.click('#astra-clear')
  await page.waitForFunction(()=>document.querySelector('#astra-clear').textContent==='Clear waiting',
    null,{timeout:10000})
  assert.equal(posts.length,0,'confirmation expires without sending')
  await page.click('#astra-clear')
  await page.click('#astra-clear')
  await page.waitForFunction(()=>window.queueMessages.some(x=>x.includes('Request received')))
  assert.deepEqual(posts[0],{op:'clear',session:'s1',ids:['issue-43-def','issue-45-jkl']})
  assert.equal(await page.textContent('#astra-wait-count'),'2','receipt is not queue completion')
  queue={...queue,waiting:[]}
  await page.waitForFunction(()=>document.querySelector('#astra-wait-count').textContent==='0')
  assert.equal(await page.textContent('#astra-message'),'Queue current','fresh snapshot clears receipt')
  conflict=true
  await page.click('#astra-cancel')
  assert.equal(posts.length,1)
  await page.click('#astra-cancel')
  await page.waitForFunction(()=>document.querySelector('#astra-active b')?.textContent==='#51')
  assert.deepEqual(posts[1],{op:'cancel',session:'s1',id:'issue-42-abc'})
  assert.equal(posts.length,2,'409 never resends against another session')
  conflict=false;lost=true
  await page.click('#astra-cancel')
  await page.click('#astra-cancel')
  await page.waitForFunction(()=>window.queueMessages.some(x=>x.includes('reply lost')))
  assert.deepEqual(posts[2],{op:'cancel',session:'s2',id:'issue-51-new'})
  lost=false
  queue={...queue,active:null}
  await page.waitForFunction(()=>document.querySelector('#astra-active').textContent==='No active task')
  assert.equal(posts.length,3,'lost reply is not retried')
  queue={...queue,waiting:[{id:'issue-54-valid',goal:'New request'}]}
  await page.waitForFunction(()=>document.querySelector('#astra-wait-count').textContent==='1')
  slow=true
  await page.waitForFunction(()=>document.querySelector('#astra-state').textContent==='Unavailable',null,{timeout:6000})
  assert(await page.isDisabled('#astra-clear'),'stale data disables controls')
  assert(await page.isDisabled('#astra-cancel'))
  slow=false;queue={...queue,waiting:[{id:'example-1',goal:'Local task'}]}
  await page.waitForFunction(()=>document.querySelector('#astra-waiting').textContent.includes('example-1'))
  assert.equal(await page.locator('#astra-waiting a').count(),0)
  for(const width of [1050,390]){
    await page.setViewportSize({width,height:800})
    assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),'desk fits viewport')
  }
  demo=true
  await page.reload()
  assert(await page.isVisible('#examples'))
  assert.equal(await page.locator('#context a').count(),0)
  assert(!(await page.textContent('#context')).includes('the arm can move automatically'))
  await page.fill('#examples input','Spot the ornament')
  await page.click('#examples button[type=submit]')
  await page.waitForFunction(()=>document.querySelector('#local-feedback').textContent==='Example updated')
  assert.equal(requests.filter(x=>x[1]==='/pilot').length,0)
  assert.deepEqual(errors,[])
  console.log('Local Astra desk: safe issue links, clear, cancel, 409, lost reply, stale and demo passed')
}finally{await browser.close()}
