// Live smoke test, with no pilot requests or public credentials in output.
import {chromium} from 'playwright-core'
import {readFile} from 'node:fs/promises'
import {homedir} from 'node:os'
import assert from 'node:assert/strict'
const origin='https://skydive-watch.northstar-bench.workers.dev'
const [,username,password]= (await readFile(homedir()+'/Library/Application Support/Skydive/peer-access.txt','utf8')).trim().split(/\r?\n/)
assert.equal((await fetch(origin+'/frame')).status,401)
const browser=await chromium.launch({channel:'chrome'})
try{
  const ctx=await browser.newContext({httpCredentials:{origin,username,password}})
  const page=await ctx.newPage()
  await page.goto(origin)
  await page.waitForFunction(()=>document.querySelector('img')?.naturalWidth===1200)
  const first=await page.locator('span').textContent()
  await page.waitForFunction(s=>document.querySelector('span').textContent!==s&&document.querySelector('img')?.naturalWidth===1200,first)
  console.log(first,await page.locator('span').textContent())
  await page.route('**/frame',route=>route.abort())
  await page.waitForFunction(()=>!document.querySelector('img').hasAttribute('src'))
  console.log(await page.locator('span').textContent())
}finally{await browser.close()}
