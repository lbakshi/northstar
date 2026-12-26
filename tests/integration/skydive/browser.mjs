// Only run against the fresh loopback instance created by run.py.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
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
  assert.equal(await page.title(), 'Skydive · Local simulator')
  assert(!await el('local-practice').isVisible(), 'The simulator must not link to itself')
  assert.equal(await el('mode').inputValue(), 'Practice')
  assert.deepEqual(await page.locator('#mode option:enabled').allTextContents(), ['Practice'])

  async function checkScene(scene, reason, legs, verdict, target) {
    await el('scenario').selectOption(scene)
    if (target) {
      const controls = page.locator('#axes input')
      assert.equal(await controls.count(), 6)
      for (const [i, value] of target.entries()) await controls.nth(i).fill(String(value))
    }
    assert.equal(await el('transport').isVisible(), false)
    assert.equal(await el('photo').getAttribute('src'), null)
    const response = page.waitForResponse(origin + '/practice/preview')
    await el('plan').click()
    const result = await response
    if (target) assert.deepEqual(result.request().postDataJSON(), {scene, goal_counts: target})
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
    if (legs) await el('position').fill(String(report.samples.at(-1).at_ms))
    assert.equal(await el('verdict').textContent(), verdict)
    assert.equal(await el('route-now').getAttribute('data-stopped'), String(reason !== 'reached'))
    assert.equal(await el('pilot').isVisible(), false)
    assert.equal(await el('transport').isVisible(), legs > 0)
    assert.deepEqual(errors, [])
    return report
  }

  async function checkEvidence(frame) {
    const {surface, viewpoint, at_ms} = frame
    assert(surface && viewpoint, 'Practice is missing a surface or a proposed-view report')
    assert.equal(await el('evidence').getAttribute('data-at-ms'), String(at_ms))
    assert(await el('exposure').getAttribute('src') === frame.image)
    assert.equal(await el('map-time').textContent(), (at_ms / 1000).toFixed(3) + ' s')
    assert.equal(await el('map').getAttribute('data-patches'), String(surface.patch_count))
    assert.equal(await el('map').isVisible(), surface.patch_count > 0)
    assert.equal(await el('map-empty').isVisible(), surface.patch_count === 0)
    assert.equal(await el('evidence').getAttribute('data-reason'), viewpoint.reason)
    assert.equal(await el('predicted').isVisible(), !!viewpoint.viewpoint_deg)
    const pose = await el('proposal-pose').textContent()
    const shown = Array.from(pose.matchAll(/(-?[\d.]+)°/g), match => Number(match[1]))
    const goal = viewpoint.viewpoint_deg ?? []
    assert.equal(shown.length, goal.length)
    assert(shown.every((a, j) => Math.abs(a - goal[j]) <= 0.051))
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
        await checkEvidence(images[i - 1])
        await el('position').fill(String(view.at_ms))
      }
      await checkEvidence(images[i])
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
      const {at_ms, camera_id, calibration, measured_deg} = view
      const {surface, viewpoint} = images[i]
      assert.deepEqual(images[i].measured_deg, measured_deg)
      frames.push({at_ms, camera_id, calibration, measured_deg, image, surface, viewpoint})
    }
    if (images.length > 1) {
      await el('position').fill('0')
      await checkEvidence(images[0])
      assert.equal(await el('route-now').getAttribute('data-stopped'), 'false')
      await el('position').fill(String(images[1].at_ms))
      await checkEvidence(images[1])
      if (scene === 'wrist-occluded') {
        assert.equal(report.route_deg.length, 3, 'Expected two planned legs')
        assert.equal(samples.at(-1).at_ms, images[1].at_ms, 'Task continued past the occlusion')
        assert.equal(await el('position').getAttribute('max'), String(images[1].at_ms))
        assert.equal(await el('verdict').textContent(), verdict)
        assert.equal(await el('route-now').getAttribute('data-stopped'), 'true')
      }
      if (process.env.SKYDIVE_PRACTICE_SHOTS === '1') {
        await page.screenshot({ path: 'adapters/skydive/Saved/integration/' + scene + '.png', fullPage: true })
      }
    }
    await el('clear-preview').click()
    assert(!await el('evidence').isVisible())
    assert(!await el('reconstruction').isVisible())
    assert.equal(await el('exposure').getAttribute('src'), null)
    assert.equal(await el('map').getAttribute('data-patches'), null)
    runs.push({scene, arm_id: report.arm_id, frames})
    return report
  }

  const direct = await checkScene('direct', 'reached', 1, 'Direct path verified')
  if (process.argv[3] === '--tree') {
    // Practice Direct starts afresh each time. Match each endpoint to the
    // independent, continuous simulated trajectory chosen by the model.
    const poses = JSON.parse(readFileSync(0, 'utf8'))
    assert(poses.length > 0 && poses.length <= 6)
    for (const {target, measured} of poses) {
      const report = await checkScene('direct', 'reached', 1, 'Direct path verified', target)
      const last = report.samples.at(-1)
      const shown = (await page.locator('.reading b').allTextContents()).map(parseFloat)
      assert.equal(shown.length, 6)
      assert(shown.every((v, i) => Math.abs(v - last.measured_deg[i]) < 0.051))
      assert(last.measured_deg.every((v, i) => Math.abs(v - measured[i]) <= 0.25))
    }
    console.error('Practice verified all', poses.length, 'tree framing endpoints.')
  }
  await checkScene('crossing', 'reached', 2, 'Detour verified')
  await checkScene('blocked', 'blocked_goal', 0, 'Goal blocked')
  await checkWrist('wrist', 'reached', 2, 'Detour verified')
  await checkWrist('wrist-clear', 'reached', 1, 'Direct path verified')
  await checkWrist('wrist-hidden', 'need_observation', 0, 'Another view needed')
  const partial = await checkWrist('wrist-occluded', 'need_observation', 1, 'Another view needed')

  // A late map and a proposal for another camera cannot override a stopped route.
  const mixed = structuredClone(partial)
  mixed.images[1].surface.at_ms = mixed.images[0].at_ms
  mixed.images[1].viewpoint.camera_id = 'other-camera'
  await page.route(origin + '/practice/preview', route => route.fulfill({json: mixed}), {times: 1})
  await checkScene('wrist-occluded', 'need_observation', 1, 'Another view needed')
  assert(await el('exposure').getAttribute('src') === partial.images[1].image)
  assert.equal(await el('map').getAttribute('data-patches'), null)
  assert(!await el('map').isVisible())
  assert(!await el('predicted').isVisible())
  assert.equal(await el('proposal-pose').textContent(), '')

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
  process.stdout.write(JSON.stringify({runs, lens: setup.practice.lens}))
} finally {
  await browser.close()
}
