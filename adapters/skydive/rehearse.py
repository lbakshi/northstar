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

from adapters.hardware import so101
from sim.so101.serial_bus import Bus, _checksum, _set_word, _word


class ScanBus(Bus):
    """Rehearsal-only pan transport with the slow-scan packet envelope."""

    PAN_SPEED = 16
    PAN_LEAD = 4
    PAN_SPAN = 64

    def __init__(self, arm, **kwargs):
        super().__init__(arm, **kwargs)
        _set_word(self.images[1], 46, self.PAN_SPEED)
        self.pan_origin = None

    def write(self, packet):
        packet = bytes(packet)
        if len(packet) < 6 or packet[2:3] != b"\x01" or packet[4:5] != b"\x03":
            return super().write(packet)
        if self._reply:
            raise RuntimeError("Previous response was not consumed")
        if (packet[:2] != b"\xff\xff" or packet[3] != len(packet) - 4
                or packet[-1] != _checksum(packet[2:-1])):
            raise ValueError("Invalid addressed packet")
        parameters = packet[5:-1]
        if not parameters or parameters[0] != 42:
            raise ValueError("Only pan goal writes are supported")
        values = parameters[1:]
        image = self.images[1]
        if image[40] != 1:
            raise ValueError("Pan goal requires enabled torque")
        if len(values) not in (2, 6):
            raise ValueError("Pan goal must be a slow scan or measured hold")
        goal = int.from_bytes(values[:2], "little")
        joint = self.arm["joints"][so101.JOINTS[0]]
        measured = _word(image, 56)
        if not joint["range_min"] <= goal <= joint["range_max"]:
            raise ValueError("Pan goal outside saved range")
        if len(values) == 6:
            if values[2:] != bytes((0, 0, self.PAN_SPEED, 0)):
                raise ValueError("Pan scan requires zero time and speed 16")
            origin = measured if self.pan_origin is None else self.pan_origin
            if abs(goal - measured) > self.PAN_LEAD or abs(goal - origin) > self.PAN_SPAN:
                raise ValueError("Pan scan exceeds lead or total envelope")
            self.pan_origin = origin
        else:
            if abs(goal - measured) > 1:
                raise ValueError("Pan hold must use measured position")
            self.pan_origin = None
        image[42:42 + len(values)] = values
        self.packets.append(packet)
        self._advance(self.latency_s)
        fields = bytes((1, 2, 0))
        self._reply.extend(b"\xff\xff" + fields + bytes((_checksum(fields),)))
        return len(packet)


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

    class RealtimeBus(ScanBus):
        # Let the browser observe overlapping commands. The unit-test bus
        # otherwise runs through seconds of virtual travel in milliseconds.
        def write(self, packet):
            time.sleep(self.latency_s)
            return super().write(packet)

        def _advance(self, seconds):
            now = time.monotonic()
            last = getattr(self, "_last_wall", now)
            self._last_wall = now
            super()._advance(max(seconds, now - last))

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
const shell=process.env.SKYDIVE_HEADLESS_SHELL
const browser=await chromium.launch({...(shell?{executablePath:shell}:{channel:'chrome'}),headless:true,
  args:['--enable-unsafe-swiftshader','--disable-background-networking']})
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
  await page.click('#sequence')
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
  await page.waitForFunction(()=>document.querySelector('#toasts').textContent.includes('Stop request received'))
  await page.click('#resume')
  await page.waitForFunction(()=>document.querySelector('#drive').textContent==='Holding',null,{timeout:8000})
  assert.ok(await page.isHidden('#resume'),'Resume MUST hide once the hold is re-verified')
  await page.waitForFunction(()=>document.querySelector('#toasts').textContent.includes('Hold re-verified'))
  console.log('Resumed after re-verified hold')
  console.log('Toasts', await page.textContent('#toasts'))
  const sample=()=>page.evaluate(async()=>await (await fetch('/live',{cache:'no-store'})).json())
  async function untilSample(matches){
    const deadline=Date.now()+12000
    let s
    while(Date.now()<deadline){
      s=await sample()
      if(s && matches(s)) return s
      if(s?.state==='Stopped') break
      await page.waitForTimeout(80)
    }
    throw Error('Missing scan feedback: '+JSON.stringify([s?.state,s?.result,s?.row?.[0],
      await page.textContent('#receipt'),await page.textContent('#scan-status')]))
  }
  assert.equal(await page.getAttribute('#live-map-toggle','aria-pressed'),'true','physical Live maps automatically')
  assert(!posts.includes('scan'),'automatic mapping never requests a physical scan')
  await page.locator('#scan-right').waitFor({state:'visible'})
  await page.waitForFunction(()=>!document.querySelector('#scan-right').disabled,null,{timeout:8000})
  const before=await sample()
  await page.click('#scan-right')
  await untilSample(s=>s.slow_scan?.active===true)
  const completed=await untilSample(s=>s.state==='Holding' && s.slow_scan?.active===false &&
    s.generation!==before.generation)
  assert.ok(completed.capture-before.capture>=4000,'64 counts cannot be issued in under 4s')
  assert.ok(Math.abs(completed.row[0][0]-before.row[0][0]-64)<=2,'scan must finish at measured +64')
  assert.deepEqual(completed.row[0].slice(1),before.row[0].slice(1),'scan must move only pan')
  assert.match(completed.result,/Settled · measured Δ \[6[2-4], 0, 0, 0, 0, 0\]/)
  console.log('Measured pan-only scan',completed.result)
  await page.waitForFunction(()=>!document.querySelector('#scan-left').disabled,null,{timeout:8000})
  await page.click('#scan-left')
  await untilSample(s=>s.slow_scan?.active===true && s.row[0][0]<=completed.row[0][0]-8)
  await page.click('#stop')
  await page.waitForFunction(()=>document.querySelector('#drive').textContent==='Stopped')
  const stopped=await sample()
  await page.waitForTimeout(550)
  const still=await sample()
  assert.ok(Math.abs(still.row[0][0]-stopped.row[0][0])<=1,'stopped scan must not continue')
  await page.click('#resume')
  await page.waitForFunction(()=>document.querySelector('#drive').textContent==='Holding',null,{timeout:8000})
  const resumed=await sample()
  assert.ok(Math.abs(resumed.row[0][0]-still.row[0][0])<=1,'resume must hold measured pan')
  assert.deepEqual(resumed.row[0].slice(1),before.row[0].slice(1))
  console.log('Stopped scan and resumed measured hold',resumed.row[0][0])
}finally{await browser.close()}
""",
                            str(http.server_port),
                        ],
                        cwd=HERE,
                        check=True,
                        timeout=45,
                    )
                finally:
                    child.terminate()
                    http.shutdown()


if __name__ == "__main__":
    worker() if sys.argv[1:] == ["worker"] else rehearse()
