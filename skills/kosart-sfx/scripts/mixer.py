"""Kosart SFX timeline: anchored samples, stereo motion, group automation, common limiting."""
from fractions import Fraction
import math
import re

import numpy as np

from foley import SR, foley, reflections
from media import decode, meter, power, probe


def number(x, lo, hi, label):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not lo <= x <= hi:
        raise ValueError(f"{label} must be between {lo} and {hi}, got {x!r}")
    return float(x)


def samples(seconds):
    return round(seconds * SR)


def amp(db):
    return 10 ** (db / 20.)


def fade(x, attack, release):
    a, b = min(len(x), samples(attack)), min(len(x), samples(release))
    if a:
        x[:a] *= np.linspace(0., 1., a, dtype="f4")[:, None]
    if b:
        x[-b:] *= np.linspace(1., 0., b, dtype="f4")[:, None]
    return x


def loop_audio(x, size, overlap):
    if size <= len(x):
        return x[:size].copy()
    k = min(samples(overlap), len(x) // 3)
    if k < 2:
        raise ValueError("Loop must have a nonzero crossfade and at least six samples")
    out = np.empty((size, 2), dtype="f4")
    out[:len(x)] = x
    a = np.linspace(0, math.pi / 2, k, dtype="f4")[:, None]
    c, s = np.cos(a), np.sin(a)
    end = len(x)
    while end < size:
        out[end-k:end] = out[end-k:end] * c + x[:k] * s
        n = min(len(x)-k, size-end)
        out[end:end+n] = x[k:k+n]
        end += n
    return out


def playback(x, rate):
    if rate == 1:
        return x.copy()
    # Anti-alias faster playback before interpolation.
    if rate > 1:
        hz = np.fft.rfftfreq(len(x), 1 / SR)
        response = np.clip((SR / (2 * rate) - hz) / 1600, 0, 1)
        x = np.fft.irfft(np.fft.rfft(x, axis=0) * response[:, None], len(x), axis=0)
    new = np.arange(round(len(x) / rate)) * rate
    old = np.arange(len(x))
    return np.stack([np.interp(new, old, ch) for ch in x.T], axis=1).astype("f4")


def stereo(x, pan):
    if isinstance(pan, list):
        if len(pan) != 2:
            raise ValueError("Use one pan number or [start, end]")
        left, right = [number(t, -1, 1, "pan") for t in pan]
        p = np.linspace(left, right, len(x), dtype="f4")
    else:
        p = number(pan, -1, 1, "pan")
    angle = (p + 1.) * math.pi / 4
    x[:, 0] *= np.cos(angle)
    x[:, 1] *= np.sin(angle)
    return x


def local_clip(root, item, cache):
    if ("file" in item) == ("synth" in item):
        raise ValueError("Choose one file or synth for each library entry")
    if "synth" in item:
        seed = item.get("seed", 0)
        if type(seed) is not int or seed < 0:
            raise ValueError("A synth seed must be a nonnegative integer")
        data, at = foley(item["synth"], seed)
        x = np.column_stack([data, data])
    else:
        path = (root / item["file"]).resolve()
        if path.suffix.lower() not in {".wav", ".flac", ".ogg", ".mp3", ".m4a", ".aiff", ".aif"}:
            raise ValueError(f"Unsupported audio extension {path.suffix!r}")
        if path not in cache:
            cache[path] = decode(path)
        x = cache[path]
        at = 0.
        if "trim" in item:
            a, b = item["trim"]
            if not 0 <= a < b <= len(x) / SR + 1.e-7:
                raise ValueError(f"Bad trim for {path.name}")
            x = x[samples(a):samples(b)]
    if not len(x) or not np.isfinite(x).all() or not x.any():
        raise ValueError("Empty, nonfinite or silent library clip")
    at = number(item.get("anchor", at), 0, (len(x)-1) / SR, "clip anchor")
    return x, at


def position(cue, fps):
    if ("at" in cue) == ("frame" in cue):
        raise ValueError("Specify exactly one of at or frame")
    if "at" in cue:
        return samples(number(cue["at"], 0, 86400, "at"))
    frame = cue["frame"]
    if type(frame) is not int or frame < 0 or fps <= 0:
        raise ValueError("Frame positions require zero-based frame and positive project fps")
    return round(frame * SR / fps)


def safe_bus(label):
    if not isinstance(label, str) or not re.fullmatch("[a-z][a-z0-9_-]{0,39}", label):
        raise ValueError(f"Bad bus name {label!r}")
    if label in {"con", "prn", "aux", "nul", "master", "room", "source"} or re.fullmatch("(com|lpt)[1-9]", label):
        raise ValueError(f"Reserved bus name {label!r}")
    return label


def automation(x, points):
    previous, prev_db = 0, 0.
    for j, (seconds, db) in enumerate(points):
        at = samples(number(seconds, 0, len(x)/SR + 1.e-5, "automation point"))
        db = number(db, -96, 12, "automation gain")
        if j and at <= previous:
            raise ValueError("Automation points must be in increasing order")
        if at > previous:
            x[previous:at] *= amp(np.linspace(prev_db, db, at-previous, endpoint=False, dtype="f4"))[:, None]
        previous, prev_db = at, db
    x[previous:] *= amp(prev_db)


def mix(doc, root, length, source=None):
    size = samples(length)
    if size <= 0:
        raise ValueError("Duration must be positive")
    fps = Fraction(str(doc.get("fps", 0)))
    cues = doc["cues"]
    if not cues:
        raise ValueError("No cues")
    cache, library, stems, log, used = {}, {}, {}, [], set()
    sends = np.zeros((size, 2), dtype="f4")
    for cue in cues:
        ident = cue["id"]
        if not isinstance(ident, str) or not ident or ident in used:
            raise ValueError(f"Missing or duplicate cue ID {ident!r}")
        used.add(ident)
        pos = position(cue, fps)
        if pos >= size:
            raise ValueError(f"{ident} outside timeline")
        name = cue["clip"]
        bus = safe_bus(cue.get("bus", "effects"))
        if bus not in stems:
            stems[bus] = np.zeros_like(sends)
        if name not in library:
            library[name] = local_clip(root, doc["library"][name], cache)
        sample, anchor = library[name]
        rate = number(cue.get("rate", 1), .25, 4., "rate")
        x = playback(sample, rate)
        sync = samples(anchor / rate)
        if "loop" in cue:
            if sync:
                raise ValueError("Set anchor to 0 for loops")
            x = loop_audio(x, samples(number(cue["loop"], .001, length+.0001, "loop")),
                           number(cue.get("crossfade", .07), .001, 10, "crossfade"))
        if len(x) < 2 or not np.isfinite(x).all() or not x.any():
            raise ValueError(f"{ident} is too short or silent after playback processing")
        x *= amp(number(cue.get("db", -12), -110, 6, "db")) / np.max(np.abs(x))
        fade(x, number(cue.get("in", .001), 0, length, "fade in"),
             number(cue.get("out", .012), 0, length, "fade out"))
        stereo(x, cue.get("pan", 0.))
        start = pos - sync
        lo, hi = max(start, 0), min(size, start+len(x))
        part = x[lo-start:hi-start]
        if hi <= lo or not part.any():
            raise ValueError(f"{ident} has no audible samples")
        stems[bus][lo:hi] += part
        if "send" in cue:
            sends[lo:hi] += part * amp(number(cue["send"], -110, 0, "send"))
        log.append(dict(id=ident, clip=name, bus=bus, seconds=round(pos/SR, 7),
                        sample=pos, start=lo, end=hi, cropped_head=lo > start,
                        cropped_tail=hi < start+len(x)))
    if source is not None:
        video, track, level = source
        meta = probe(video)
        tracks = [s for s in meta["streams"] if s["codec_type"] == "audio"]
        if not 0 <= track < len(tracks):
            raise ValueError(f"Audio track {track} is missing. Run probe to check the available tracks.")
        a = tracks[track]
        v = next(s for s in meta["streams"] if s["codec_type"] == "video")
        offset = samples(float(a.get("start_time", 0)) - float(v.get("start_time", 0)))
        p, q = max(0, offset), max(0, -offset)
        # Preserve the end of the picture even if audio began before its first frame.
        if p >= size:
            raise ValueError("Selected audio starts after picture ends")
        raw = decode(video, track, (size + q - p) / SR)
        n = min(len(raw)-q, size-p)
        if n <= 0:
            raise ValueError("Selected audio does not overlap picture")
        stems["source"] = np.zeros_like(sends)
        stems["source"][p:p+n] = raw[q:q+n] * amp(number(level,-90,12,"source dB"))
    if sends.any():
        stems["room"] = reflections(sends)
    for bus, points in doc.get("automation", {}).items():
        automation(stems[bus], points)
    for bus, x in stems.items():
        fade(x, .004, min(.035, length/10))
    return stems, sorted(log, key=lambda row: row["sample"])


def final_gain(total, stems, gain, ceiling):
    """A single lookahead curve shared by the print and every stem."""
    block = 96  # 2 ms. Adjacent blocks are linked so interpolation cannot expose a peak.
    size = len(total)
    envelope = np.max(np.abs(total), axis=1)
    # Extremely high cancellation must never overflow an individual 24-bit stem.
    for x in stems.values():
        np.maximum(envelope, np.max(np.abs(x), axis=1) * ceiling, out=envelope)
    values = np.pad(envelope, (0, (-size) % block)).reshape(-1, block).max(1)
    reduction = np.maximum(1, values * gain / ceiling)
    reduction = np.maximum(reduction, np.r_[reduction[1:], 1.])
    ahead = math.exp(-block / (.0035 * SR))
    recover = math.exp(-block / (.081 * SR))
    for i in range(len(reduction)-2, -1, -1):
        reduction[i] = max(reduction[i], 1 + (reduction[i+1]-1) * ahead)
    for i in range(1, len(reduction)):
        reduction[i] = max(reduction[i], 1 + (reduction[i-1]-1) * recover)
    # Mark both endpoints of a block at least as low as its required gain.
    guard = np.maximum(np.r_[1., reduction], np.r_[reduction, 1.])
    return np.interp(np.arange(size), np.arange(len(guard)) * block, gain/guard).astype("f4")


def master(stems, target=-17, ceiling=-2.4):
    target = number(target, -32, -12, "loudness")
    ceiling = amp(number(ceiling, -6, -1, "ceiling"))
    total = sum(stems.values())
    if not total.any() or not np.isfinite(total).all():
        raise ValueError("Empty or invalid mix")
    before = meter(total)
    if before["lufs"] is None or before["lufs"] <= -69.9:
        raise ValueError("Mix is too quiet or short to meter")
    db = min(target - before["lufs"], 25)
    for _ in range(2):
        curve = final_gain(total, stems, amp(db), ceiling)
        result = total * curve[:, None]
        measured = meter(result)
        if target - measured["lufs"] < .55 or db >= 25:
            break
        db = min(25, db + min(2.5, target - measured["lufs"]))
    if measured["dbtp"] > -1.6:
        curve *= amp(-1.7 - measured["dbtp"])
        result = total * curve[:, None]
        measured = meter(result)
    for stem in stems.values():
        stem *= curve[:, None]
    measured.update(pre_lufs=before["lufs"], min_gain_db=round(20*math.log10(curve.min()), 3),
                    max_gain_db=round(20*math.log10(curve.max()), 3), stereo_rms_dbfs=power(result),
                    mono_rms_dbfs=power(result.mean(axis=1)), sample_rate=SR, samples=len(result))
    return result, measured
