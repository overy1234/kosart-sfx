"""Optional PTS-based spotter for horizontal, left-filled red HUD bars.

Outputs observations, not impact sounds. Check hits, UI fades and level resets on picture.
"""
import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
import sys

import numpy as np


@dataclass(frozen=True)
class Region:
    name: str
    x: int
    y: int
    w: int
    h: int

    @classmethod
    def parse(cls, value):
        try:
            name, box = value.split(":")
            x, y, w, h = map(int, box.split(","))
        except ValueError:
            raise argparse.ArgumentTypeError("Use label:x,y,width,height") from None
        if not name.isidentifier() or min(x,y) < 0 or w < 4 or h < 2:
            raise argparse.ArgumentTypeError("Need a label and a nonempty rectangle at least 4 by 2")
        return cls(name, x, y, w, h)

    def check(self, width, height):
        if self.x + self.w > width or self.y + self.h > height:
            raise ValueError(f"{self.name} extends outside {width} x {height}")

    def fill(self, luma, red):
        # Chroma is subsampled 2:1 on each axis. Accommodate odd crop coordinates.
        x, y, endx, endy = self.x, self.y, self.x+self.w, self.y+self.h
        v = red[y//2:(endy+1)//2, x//2:(endx+1)//2].repeat(2, 0).repeat(2, 1)
        v = v[y%2:y%2+self.h, x%2:x%2+self.w]
        light = luma[y:endy, x:endx]
        hot = ((v > 163) & (light > 48) & (light < 135)).mean(0) >= .5
        # Ignore the occasional isolated wrong column. A long gap ends the bar.
        gap = np.flatnonzero(~hot[:-2] & ~hot[1:-1] & ~hot[2:])
        count = int(gap[0]) if len(gap) else len(hot)
        return count


class Changes:
    def __init__(self, width, fraction=.015, hold=3):
        self.width = width
        self.jump = max(3, round(width * fraction))
        self.hold = hold
        self.last = None
        self.pending = []

    def feed(self, frame, seconds, value):
        if self.last is None:
            self.last = value
            return None
        # A last sliver can be smaller than the ordinary noise gate. Only accept
        # the exact transition to zero and still demand the configured hold.
        vanishing = self.last > 0 and value == 0
        if abs(value-self.last) < self.jump and not vanishing:
            self.pending = []
            return None
        if self.pending and ((self.pending[0][2] == 0) != (value == 0)
                             or abs(value-self.pending[0][2]) > max(2, self.jump//2)):
            self.pending = []
        self.pending.append((frame, seconds, value))
        if len(self.pending) < self.hold:
            return None
        first, when, _ = self.pending[0]
        old = self.last
        self.last = int(np.median([r[2] for r in self.pending]))
        self.pending = []
        if self.last == 0 or old == 0:
            label = "edge"
        elif self.last < old:
            label = "drop"
        else:
            label = "rise"
        return first, round(when, 6), label, old, self.last


def analyze(path, dest, bars, fraction, hold):
    import av
    with av.open(str(path.resolve(strict=True)), options={"protocol_whitelist": "file"}) as source:
        track = source.streams.video[0]
        track.thread_type = "AUTO"
        track.thread_count = 8
        if track.width % 2 or track.height % 2:
            raise ValueError("The YUV420 spotter requires even dimensions")
        for area in bars:
            area.check(track.width, track.height)
        states = [Changes(b.w, fraction, hold) for b in bars]
        first = None
        count = 0
        with dest.open("x", newline="", encoding="utf-8") as out:
            log = csv.writer(out)
            log.writerow(["frame","at","bar","change","from_px","to_px","action","id","pan","db"])
            for i, frame in enumerate(source.decode(track)):
                if frame.pts is None:
                    raise ValueError("Missing video PTS")
                if (frame.height, frame.width) != (track.height, track.width):
                    raise ValueError("Changing video size, review manually")
                if first is None:
                    first = frame.time
                px = frame.to_ndarray(format="yuv420p")
                y = px[:frame.height]
                v = px[frame.height:].reshape(2, frame.height//2, frame.width//2)[1]
                for region, state in zip(bars, states):
                    change = state.feed(i, frame.time-first, region.fill(y, v))
                    if change:
                        log.writerow([*change[:2], region.name, *change[2:], "", "", "", ""])
                        count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--bar", type=Region.parse, action="append", required=True)
    parser.add_argument("--min-change", type=float, default=.015, help="Fraction of the bar width")
    parser.add_argument("--hold", type=int, default=3, help="Frames required to confirm a change")
    args = parser.parse_args()
    if args.hold < 1 or not 0 < args.min_change < 1:
        parser.error("Use a positive hold and a fraction between 0 and 1")
    if len({b.name for b in args.bar}) != len(args.bar):
        parser.error("Name each bar once")
    try:
        count = analyze(args.source, args.csv, args.bar, args.min_change, args.hold)
    except ImportError:
        parser.error("Install PyAV for this optional command with python -m pip install av")
    except (OSError, ValueError, IndexError) as exc:
        parser.error(str(exc))
    print(f"{count} candidate transitions. Check the footage before assigning effects.")


if __name__ == "__main__":
    sys.exit(main())
