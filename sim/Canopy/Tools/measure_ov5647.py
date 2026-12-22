"""Run on the Pi with python3. Emits aggregate statistics only. No frame files."""
import json
import time
import numpy as np
from picamera2 import Picamera2

width, height = 640, 480
camera = Picamera2()
config = camera.create_video_configuration(
    main={"size": (width, height), "format": "YUV420"},
    controls={"FrameRate": 30}, buffer_count=6, queue=False)
camera.configure(config)
samples, times, delivered, gains, exposures = [], [], [], [], []
camera.start()
try:
    time.sleep(2)
    for _ in range(241):
        request = camera.capture_request()
        try:
            delivered.append(time.clock_gettime_ns(time.CLOCK_BOOTTIME))
            meta = request.get_metadata()
            times.append(meta["SensorTimestamp"])
            gains.append(meta["AnalogueGain"])
            exposures.append(meta["ExposureTime"])
            image = request.make_array("main")
            # Spatial sampling, after ISP and before any network encoder.
            samples.append(np.stack([image[:height:4, ::4],
                image[height:height+height//4].reshape(height//2, width//2)[::2, ::2],
                image[height+height//4:].reshape(height//2, width//2)[::2, ::2]]))
        finally:
            request.release()
finally:
    camera.stop()
    camera.close()

data = np.asarray(samples, dtype=np.float32)
y = np.median(data[:, 0], axis=0)
# Exclude most edges and moving regions. Subtract frame-wide drift from differences.
edge = np.maximum(np.abs(np.diff(y, axis=0, prepend=y[:1])),
                  np.abs(np.diff(y, axis=1, prepend=y[:, :1])))
flat = (edge <= 6) & (np.std(data[:, 0], axis=0) < 12)
if np.sum(flat) < 200:
    raise RuntimeError("Too few stable patches. Hold camera still and try again.")

def stats(x):
    return [round(float(t), 4) for t in np.percentile(x, [5, 50, 95])]

def noise(mask):
    # Robust per-pixel temporal RMS, detrended over 10-frame windows.
    d = data[:240, :, mask].reshape(24, 10, 3, -1)
    d = d - d.mean(axis=1, keepdims=True)
    d -= np.median(d, axis=3, keepdims=True)
    rms = np.sqrt((d*d).mean(axis=(0,1)) * (10/9))
    return [round(float(t), 3) for t in np.median(rms, axis=1)]

sensor = np.diff(times)/1e6
latency = (np.asarray(delivered)-np.asarray(times))/1e6
arrival = np.diff(delivered)/1e6
print(json.dumps(dict(sensor="ov5647", size=[width,height], frames=len(samples),
    sensor_to_request_ms=stats(latency), sensor_ms=stats(sensor), delivery_ms=stats(arrival), intervals_ms=[round(x, 2) for x in arrival],
    fps=round(1000/np.mean(arrival),3), exposure_us=stats(exposures),
    analogue_gain=stats(gains), luma=stats(y), stable_pixels=int(np.sum(flat)), yuv_rms=noise(flat),
    bands=[dict(lo=lo,hi=hi,n=int(mask.sum()),rms=noise(mask) if mask.sum()>=150 else None)
           for lo,hi in [(0,64),(64,128),(128,192),(192,256)]
           for mask in [flat & (y>=lo) & (y<hi)]])))
