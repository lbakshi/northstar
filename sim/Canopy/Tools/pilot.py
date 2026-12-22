"""Request a visible onboard image or send one normalized image point."""
import argparse
import os
from pathlib import Path
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('feed', type=int, choices=range(14))
parser.add_argument('point', nargs='*', type=float, metavar='UV')
args = parser.parse_args()
base = Path(__file__).resolve().parents[1] / 'Saved' / f'Yule-{args.feed}'
if args.point:
    if len(args.point) != 2 or not all(0 <= v <= 1 for v in args.point):
        parser.error('expected u v within [0,1]')
    tmp = base.with_suffix(f'.{os.getpid()}.tmp')
    tmp.write_text(' '.join(map(str, args.point)))
    tmp.replace(base.with_suffix('.point'))
else:
    frame = base.with_suffix('.png')
    previous = frame.stat().st_mtime_ns if frame.exists() else None
    base.with_suffix('.snap').touch()
    for _ in range(100):
        try:
            if frame.stat().st_mtime_ns != previous:
                print(frame)
                break
        except FileNotFoundError:
            pass
        time.sleep(.05)
    else:
        parser.error('no fresh frame, check -YuleCrew and feed visibility')
