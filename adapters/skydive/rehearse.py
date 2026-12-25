"""Isolated browser-to-register test. No SSH, camera access or hardware ports."""

import base64
import io
from pathlib import Path
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))


def camera(shared):
    from PIL import Image

    frame = io.BytesIO()
    Image.new("RGB", (800, 600), "slategray").save(frame, "JPEG")
    while True:
        shared["frame"] = (
            time.time_ns() // 1_000_000,
            base64.b64encode(frame.getvalue()).decode(),
        )
        shared["new_frame"].set()
        # Leave CPU for software WebGL on the two-core runner. The real
        # freshness and input-expiry checks remain active in this rehearsal.
        time.sleep(0.16)


def worker():
    from adapters.hardware import so101_skydive as sky
    from sim.so101.serial_bus import Bus, _set_word

    class RealtimeBus(Bus):
        # Let the browser observe overlapping commands. The unit-test bus
        # otherwise runs through seconds of virtual travel in milliseconds.
        def write(self, packet):
            time.sleep(self.latency_s)
            return super().write(packet)

    bus = RealtimeBus(sky.so101.reference(), latency_s=0.001, deadband_counts=0)
    for image in bus.images.values():
        image[40] = image[41] = 1
        _set_word(image, 48, 80)
    sky.serve(bus, camera)


def rehearse():
    import server
    from unittest.mock import patch

    server.CONFIG = dict(
        profile=server.PROFILE,
        links=server.geometry(),
        frames=[],
        pi=True,
        physical=True,
        streaming=True,
        scout={},
    )
    server.LINK = server.bridge.Bridge(True, server.valid, server.PROFILE["arm_id"])
    with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as http:
        with subprocess.Popen(
            [sys.executable, "-u", __file__, "worker"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as child:
            with patch.object(server.bridge, "connect", return_value=child):
                threading.Thread(target=server.LINK.run, daemon=True).start()
                threading.Thread(target=http.serve_forever, daemon=True).start()
                try:
                    subprocess.run(
                        [
                            "node",
                            "--input-type=module",
                            "-e",
                            r"""
import { chromium } from 'playwright-core'
import assert from 'node:assert/strict'
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']})
try{
  const page=await browser.newPage({viewport:{width:1120,height:850},deviceScaleFactor:0.65})
  const posts=[]
  page.on('request',r=>{if(r.url().endsWith('/pilot')) posts.push(r.postDataJSON().action)})
  page.on('pageerror',e=>console.error(e.message))
  page.on('response',async r=>{
    if(r.url().endsWith('/pilot') && !r.ok()) console.error('Command rejected',await r.text())
  })
  page.setDefaultTimeout(6000)
  await page.goto('http://127.0.0.1:'+process.argv[1])
  await page.waitForFunction(()=>document.querySelector('#drive').textContent==='Holding')
  await page.getByText(/WebSocket · Pi/).waitFor()
  await page.getByRole('spinbutton',{name:'wrist roll'}).fill('32')
  await page.getByRole('spinbutton',{name:'gripper'}).fill('-3')
  assert.equal(await page.locator('#clear').count(),0)
  await page.click('#send')
  await page.waitForFunction(()=>document.querySelector('#feedback').textContent.includes('[0, 0, 0, 0, 32, -3]'))
  console.log(await page.textContent('#feedback'))
  await page.getByRole('button',{name:'J5 wrist roll',exact:true}).click()
  const arrow=page.locator('#raise')
  await arrow.hover()
  const box=await arrow.boundingBox()
  await page.waitForFunction(()=>document.querySelector('#drive').textContent==='Holding' &&
    document.querySelector('#knob').getAttribute('aria-disabled')==='false' &&
    Date.now()-Date.parse(document.querySelector('#stamp').textContent.split(' · ')[0])<180)
  await page.mouse.down()
  await page.mouse.move(box.x+30,box.y+35)
  try{
    await page.waitForFunction(()=>document.querySelector('#drive').textContent==='Dragging')
  }catch(error){
    console.error(await page.locator('#pilot').innerText(),await page.locator('#turn').innerText(),
      await page.locator('#stamp').innerText())
    throw error
  }
  await page.waitForTimeout(250)
  await page.mouse.up()
  await page.waitForFunction(()=>document.querySelector('#drive').textContent==='Holding')
  const result=await page.textContent('#feedback')
  console.log('Released',result)
  assert.match(result,/measured Δ \[0, 0, 0, 0, -?[1-9]\d*, 0\]/)
  await page.getByRole('spinbutton',{name:'wrist roll'}).fill('96')
  await page.click('#send')
  await page.waitForFunction(()=>document.querySelector('#drive').textContent==='Moving')
  await page.getByRole('spinbutton',{name:'gripper'}).fill('10')
  await page.getByRole('button',{name:'Add joints'}).click()
  await page.waitForFunction(()=>document.querySelector('#feedback').textContent.includes('[0, 0, 0, 0, 96, 10]'))
  console.log('Parallel',await page.textContent('#feedback'))
  assert.deepEqual(posts,[], 'Motion MUST use the authenticated WebSocket')
  await page.getByRole('spinbutton',{name:'wrist roll'}).fill('-160')
  await page.click('#send')
  await page.waitForFunction(()=>document.querySelector('#drive').textContent==='Moving')
  await page.click('#stop')
  await page.waitForFunction(()=>document.querySelector('#drive').textContent==='Stopped')
  console.log('Simulated stop confirmed')
  await page.waitForFunction(()=>document.querySelector('#toasts').textContent.includes('Stopped by operator'))
  await page.click('#resume')
  await page.waitForFunction(()=>document.querySelector('#drive').textContent==='Holding',null,{timeout:8000})
  assert.ok(await page.isHidden('#resume'),'Resume MUST hide once the hold is re-verified')
  await page.waitForFunction(()=>document.querySelector('#toasts').textContent.includes('Hold re-verified'))
  console.log('Resumed after re-verified hold')
  console.log('Toasts', await page.textContent('#toasts'))
}finally{await browser.close()}
""",
                            str(http.server_port),
                        ],
                        cwd=HERE,
                        check=True,
                        timeout=25,
                    )
                finally:
                    child.terminate()
                    http.shutdown()


if __name__ == "__main__":
    worker() if sys.argv[1:] == ["worker"] else rehearse()
