"""Build a local listening room from one or two renders. No media is embedded or uploaded."""
import argparse
import json
import math
import os
from pathlib import Path
from urllib.parse import quote

import numpy as np
from media import decode


def envelope(path, columns=960):
    x = decode(path)
    if not len(x):
        raise ValueError("Empty master")
    peak = np.max(np.abs(x), axis=1)
    stride = math.ceil(len(peak)/columns)
    bars = np.pad(peak, (0, stride*columns-len(peak))).reshape(columns, stride).max(axis=1)
    return np.round(255 * np.sqrt(bars)).astype(int).tolist()


def take(path, output, label, media=None):
    folder = path.resolve()
    report = json.loads((folder/"report.json").read_text(encoding="utf-8"))
    wav = folder/"master.wav"
    if media is None:
        media = folder/"game.mp4" if (folder/"game.mp4").exists() else wav
    media = media.resolve(strict=True)
    if media.suffix.lower() not in (".mp4", ".wav"):
        raise ValueError("Choose a local MP4 or WAV")
    src = quote(Path(os.path.relpath(media, output.parent.resolve())).as_posix(), safe="/")
    video = media.suffix.lower() == ".mp4"
    levels = report["encoded"] if video and "encoded" in report else report["master"]
    return dict(label=label, src=src, video=video, level=levels["lufs"], dbtp=levels["dbtp"],
                length=report["master"]["samples"]/report["master"]["sample_rate"],
                waveform=envelope(wav))


def build(a, b, output, label_a, label_b, media=None, select=None):
    takes = [take(a, output, label_a, media)]
    if b:
        takes.append(take(b, output, label_b))
        if abs(takes[0]["length"]-takes[1]["length"]) > .05:
            raise ValueError("Compare only aligned, equal-length takes")
    events = json.loads((a/"events.json").read_text(encoding="utf-8"))
    rows = [[e["id"], e["bus"], e["seconds"]] for e in events
            if select is None or e["id"].rsplit("-", 1)[0] in select]
    if not rows:
        raise ValueError("No cues for this selection")
    data = json.dumps(dict(takes=takes, events=rows), ensure_ascii=True, allow_nan=False)
    template = Path(__file__).resolve().parents[1]/"assets"/"review.html"
    html = template.read_text(encoding="utf-8").replace("/*DATA*/null", data.replace("<",r"\u003c"))
    with output.open("x", encoding="utf-8") as f:
        f.write(html)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("render", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--other", type=Path)
    p.add_argument("--label-a", default="A")
    p.add_argument("--label-b", default="B")
    p.add_argument("--media", type=Path, help="Relative link to a renamed copy of the same master or MP4")
    p.add_argument("--select", nargs="+", help="Optional ID prefixes, excluding the last hyphen and number")
    args = p.parse_args()
    try:
        build(args.render, args.other, args.output, args.label_a, args.label_b, args.media, args.select)
    except (OSError, ValueError, KeyError) as exc:
        p.error(str(exc))
    print(args.output)


if __name__ == "__main__":
    main()
