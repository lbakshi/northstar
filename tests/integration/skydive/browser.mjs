// Only run against the fresh loopback instance created by run.py.
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'

const require = createRequire(new URL('../../../adapters/skydive/package.json', import.meta.url))
const { chromium } = require('playwright-core')
const port = Number(process.argv[2])
assert(Number.isInteger(port) && port > 0 && port <= 65535)
const origin = 'http://127.0.0.1:' + port
const shell = process.env.SKYDIVE_HEADLESS_SHELL
const browser = await chromium.launch({
  ...(shell ? { executablePath: shell } : { channel: 'chrome' }),
  headless: true,
  args: ['--enable-unsafe-swiftshader', '--disable-background-networking']
})

try {
  const context = await browser.newContext({ serviceWorkers: 'block', viewport: {width: 1360, height: 960} })
  const errors = [], runs = []
  await context.routeWebSocket(/.*/, socket => {
    errors.push('Unexpected WebSocket')
    return socket.close()
  })
  await context.route('**/*', route => {
    const request = route.request()
    const url = new URL(request.url())
    const asset = request.method() === 'GET' &&
      (/^\/(config)?$/.test(url.pathname) || /\.(js|stl)$/.test(url.pathname))
    const preview = request.method() === 'POST' && url.pathname === '/practice/preview'
    if (url.origin === origin && (asset || preview)) return route.continue()
    errors.push('Blocked unexpected ' + request.method() + ' request to ' + url.pathname)
    return route.abort()
  })
  const page = await context.newPage()
  page.on('pageerror', e => errors.push(e.message))
  page.setDefaultTimeout(45000)
  const el = id => page.locator('#' + id)
  const config = page.waitForResponse(origin + '/config')
  await page.goto(origin)
  const setup = await (await config).json()
  assert.equal(setup.practice_only, true)
  assert(!setup.pi && !setup.peer && !setup.physical && !setup.streaming)
  assert.equal(setup.frames.length, 0)
  await el('practice').waitFor()
  assert.equal(await el('mode').inputValue(), 'Practice')
  assert.deepEqual(await page.locator('#mode option:enabled').allTextContents(), ['Practice'])

  async function checkScene(scene, reason, legs, verdict) {
    await el('scenario').selectOption(scene)
    assert.equal(await el('transport').isVisible(), false)
    assert.equal(await el('photo').getAttribute('src'), null)
    const response = page.waitForResponse(origin + '/practice/preview')
    await el('plan').click()
    const result = await response
    assert.equal(result.status(), 200, scene)
    const report = await result.json()
    assert.equal(report.scene, scene)
    assert.equal(report.simulation, true)
    assert.equal(report.motion_permitted, false)
    assert.equal(report.reason, reason, scene)
    assert.equal(report.execution?.legs.length ?? 0, legs, scene)
    if (legs) assert.deepEqual(report.execution.contacts, [])
    else assert.equal(report.execution, null)
    await page.waitForSelector('#plan:enabled')
    assert.equal(await el('verdict').textContent(), verdict)
    assert.equal(await el('pilot').isVisible(), false)
    assert.equal(await el('transport').isVisible(), legs > 0)
    assert.deepEqual(errors, [])
    return report
  }

  async function checkWrist(scene, reason, legs, verdict) {
    const report = await checkScene(scene, reason, legs, verdict)
    const {images, views, samples} = report
    assert.equal(images.length, scene === 'wrist' || scene === 'wrist-occluded' ? 2 : 1)
    assert.deepEqual(images.map(f => f.at_ms), views.map(v => v.at_ms))
    if (legs) {
      assert.equal(samples.at(-1).at_ms, report.execution.legs.at(-1).at_ms)
      assert(samples.every((sample, i) => !i || sample.at_ms > samples[i - 1].at_ms))
      await el('position').fill('0')
    }
    await el('decision').click()
    const frames = []
    for (const [i, view] of views.entries()) {
      // Scrub to just before the new observation. Future evidence must stay hidden.
      if (i) {
        await el('position').fill(String(view.at_ms - 1))
        assert(await el('photo').getAttribute('src') === images[i - 1].image)
        await el('position').fill(String(view.at_ms))
      }
      const angles = (await page.locator('.reading b').allTextContents()).map(parseFloat)
      assert.equal(angles.length, 6)
      assert(angles.every((a, j) => Math.abs(a - view.measured_deg[j]) <= 0.051))
      assert.equal(await el('stamp').textContent(), (view.at_ms / 1000).toFixed(3) + ' s')
      await el('photo').waitFor()
      const image = await el('photo').evaluate(async node => {
        await node.decode()
        return node.getAttribute('src')
      })
      assert(image === images[i].image, 'Displayed JPEG differs from the decision image')
      const {at_ms, camera_id, calibration} = view
      frames.push({at_ms, camera_id, calibration, image})
    }
    runs.push({scene, arm_id: report.arm_id, frames})
  }

  const direct = await checkScene('direct', 'reached', 1, 'Direct path verified')
  await checkScene('crossing', 'reached', 2, 'Detour verified')
  await checkScene('blocked', 'blocked_goal', 0, 'Goal blocked')
  await checkWrist('wrist', 'reached', 2, 'Detour verified')
  await checkWrist('wrist-clear', 'reached', 1, 'Direct path verified')
  await checkWrist('wrist-hidden', 'need_observation', 0, 'Another view needed')
  await checkWrist('wrist-occluded', 'need_observation', 1, 'Another view needed')
  // The browser must discard an otherwise successful result from the wrong mode.
  await el('scenario').selectOption('direct')
  await page.route(origin + '/practice/preview', route =>
    route.fulfill({json: {...direct, motion_permitted: true}}), {times: 1})
  await el('plan').click()
  await page.waitForFunction(() => document.querySelector('#verdict').textContent === 'Preview unavailable')
  assert(!await el('transport').isVisible())
  assert(!await el('pilot').isVisible())

  // Deliver a late simulated result after leaving the arm. It cannot revive the old route.
  let release
  const gate = new Promise(resolve => { release = resolve })
  let settled
  const delivered = new Promise(resolve => { settled = resolve })
  await page.route(origin + '/practice/preview', async route => {
    await gate
    try {
      await route.fulfill({json: direct})
    } finally {
      settled()
    }
  }, {times: 1})
  const request = page.waitForRequest(origin + '/practice/preview')
  await el('plan').click()
  await request
  await el('scout').click()
  release()
  await delivered
  assert(!await el('practice').isVisible())
  await el('arm').click()
  assert.equal(await el('verdict').textContent(), 'Ready to simulate')
  assert(!await el('transport').isVisible())
  assert(!await el('pilot').isVisible())
  assert.equal(await el('photo').getAttribute('src'), null)
  await context.close()
  assert.deepEqual(errors, [])
  console.error('Practice passed all seven scenes. No live, pilot, WebSocket or external traffic.')
  process.stdout.write(JSON.stringify(runs))
} finally {
  await browser.close()
}
