"""Build a playable game SFX bank without a video, a timeline or an online service."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
import wave

import numpy as np

from foley import SR
from game_palette import PRESETS, SOURCES, source
from mixer import amp, local_clip, number, playback, samples

SKILL = Path(__file__).resolve().parents[1]


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,39}", value):
        raise ValueError(f"Use a short ASCII identifier starting with a letter: {value!r}")
    return value


def count(value):
    if type(value) is not int or not 1 <= value <= 16:
        raise ValueError("Choose an integer from 1 to 16 for variants")
    return value


def stable_seed(seed, key, index):
    text = f"{seed}/{key}/{index}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(text).digest()[:8], "little")


def choose_rate(value, rng):
    if isinstance(value, list):
        low, high = value
        return rng.uniform(number(low, .25, 4, "min rate"), number(high, .25, 4, "max rate"))
    return number(value, .25, 4, "rate")


def read_source(key, root, clips, cache, rng):
    if isinstance(key, list):
        if not key:
            raise ValueError("Empty layer pool")
        key = key[int(rng.integers(len(key)))]
    if key in clips:
        entry = clips[key]
        if "file" not in entry:
            raise ValueError("Custom clips must point to a local file")
        return local_clip(root, entry, cache)
    if key not in SOURCES:
        raise ValueError(f"Unknown source {key!r}. Check the recipe or run bank.py --list")
    x, anchor = source(key, int(rng.integers(1 << 31)))
    return np.column_stack((x, x)), anchor


def stitch(x):
    """Join a bed with an equal-power seam, keeping adjacent samples at the wrap."""
    k = min(samples(.45), len(x)//4)
    if k < samples(.02):
        raise ValueError("Loop material is too short")
    u = np.linspace(0, math.pi/2, k, dtype="f4")[:, None]
    seam = x[-k:]*np.cos(u) + x[:k]*np.sin(u)
    return np.vstack((x[k:-k], seam))


def design(event, root, clips, cache, rng):
    channels = event.get("channels", 1)
    if type(channels) is not int or channels not in (1, 2):
        raise ValueError("Game assets can be mono or stereo")
    loop = event.get("loop", False)
    if type(loop) is not bool:
        raise ValueError("loop must be true or false")
    lead = samples(number(event.get("lead_ms", 0), 0, 5000, "lead_ms")/1000)
    if loop and lead:
        raise ValueError("Loops use zero lead time")
    parts = []
    for spec in event["layers"]:
        original, anchor = read_source(spec["src"], root, clips, cache, rng)
        rate = choose_rate(spec.get("rate", 1), rng)
        delay = number(spec.get("delay_ms", 0), -5000, 5000, "delay_ms")/1000
        gain = amp(number(spec.get("db", 0), -90, 6, "layer db"))
        pan = number(spec.get("pan", 0), -1., 1., "pan")
        x = playback(original, rate)
        if channels == 1:
            if pan != 0:
                raise ValueError("Use pan only for stereo events")
            x = x.mean(axis=1, keepdims=True)
        else:
            angle = (pan+1) * math.pi/4
            x *= np.array([math.cos(angle), math.sin(angle)], dtype="f4")
        # Align by contact or whoosh center after rate changes. A reactive hit
        # starts at the event itself, even if the original take had a long lead.
        offset = lead + samples(delay) - samples(anchor / rate)
        if len(x) < 2 or not np.isfinite(x).all() or not x.any():
            raise ValueError("Check the source length or mono compatibility")
        x *= gain / np.max(np.abs(x))
        cut = max(0, -offset)
        if cut >= len(x):
            raise ValueError("A layer ends before playback starts. Increase lead_ms.")
        x = x[cut:]
        k = min(len(x), samples(.006 if lead else .00045))
        x[:k] *= np.linspace(0, 1, k, dtype="f4")[:, None]
        parts.append((max(0, offset), x))
    if not parts:
        raise ValueError("An event needs a layer")
    length = (min if loop else max)(pos+len(x) for pos,x in parts)
    if length <= lead + 2:
        raise ValueError("Event is too short for its sync point")
    total = np.zeros((length,channels), dtype="f4")
    for pos, x in parts:
        if pos >= length:
            raise ValueError("Layer starts beyond the loop")
        sample = x[:length-pos]
        total[pos:pos+len(sample)] += sample
    total -= total.mean(axis=0, dtype=np.float64)
    if loop:
        total = stitch(total)
    else:
        energy = np.max(np.abs(total), axis=1)
        audible = np.flatnonzero(energy > max(1.e-8, float(energy.max())*.0008))
        if not len(audible):
            raise ValueError("All layers cancel out")
        total = total[:max(lead+2, int(audible[-1])+samples(.025))]
        n = min(len(total)//3, samples(.021))
        if not n:
            raise ValueError("Empty event")
        total[-n:] *= np.linspace(1, 0, n, dtype="f4")[:,None]
        total[0] = total[-1] = 0
    peak = float(np.max(np.abs(total)))
    if not math.isfinite(peak) or peak < 1.e-7:
        raise ValueError("Silent or non-finite sound")
    target = number(event.get("peak_db",-8), -36, -3, "event peak_db")
    # Gentle saturation before final headroom. Dither only once at PCM export.
    total = np.tanh(total*(.79/peak))
    total *= amp(target)/np.max(np.abs(total))
    return total, lead


def pcm16(file, x, loop, rng):
    dither = rng.random(x.shape, dtype="f4") - rng.random(x.shape, dtype="f4")
    data = np.rint(x*32767 + dither).astype("<i2")
    if not loop:
        data[0] = data[-1] = 0
    if not data.any() or np.max(np.abs(data.astype("i4"))) >= 32767:
        raise ValueError("Invalid PCM export")
    with wave.open(str(file),"wb") as f:
        f.setnchannels(data.shape[1])
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(data.tobytes())
    return hashlib.sha256(file.read_bytes()).hexdigest()


def build(dest, *, pack="Combat", only=None, variants=None, seed=19, recipe=None):
    dest = Path(dest).resolve()
    if dest.exists():
        raise ValueError("Use a fresh bank folder")
    if type(seed) is not int or seed < 0:
        raise ValueError("Use a nonnegative integer seed")
    identifier(pack)
    root, clips, library = Path.cwd(), {}, PRESETS
    if recipe:
        root = Path(recipe).resolve().parent
        doc = json.loads(Path(recipe).read_text(encoding="utf-8-sig"))
        clips = doc.get("clips", {})
        library = {}
        for key, config in doc["events"].items():
            base = PRESETS[config["preset"]] if "preset" in config else {}
            library[key] = {**base, **config}
    keys = list(library) if only is None else list(only)
    if not keys or len({identifier(k).lower() for k in keys}) != len(keys):
        raise ValueError("Choose distinct event names, ignoring case")
    meta = {"format": "kosart-sfx/1", "pack": pack, "rate": SR, "bits": 16,
            "seed": seed, "events": []}
    cache, previews = {}, {}
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".kosart-", dir=dest.parent) as tmp:
        stage = Path(tmp)/"output"
        waves = stage/"WAV"
        waves.mkdir(parents=True)
        for key in keys:
            spec = library[key]
            n = count(spec.get("variants", 4) if variants is None else variants)
            loop = spec.get("loop", False)
            group = dict(event=key, title=spec.get("title",key), trigger=spec.get("trigger","GameplayEvent"),
                         cue=f"SC_{pack}_{key}", loop=loop, files=[])
            digests = set()
            for i in range(1, n+1):
                rng = np.random.default_rng(stable_seed(seed, key, i))
                x, lead = design(spec, root, clips, cache, rng)
                # Dither alone is not an audible new variation.
                signature = hashlib.sha256(np.rint(x*32767).astype("<i2").tobytes()).digest()
                if signature in digests:
                    raise ValueError(f"Duplicate variation in {key}. Vary the rate or set variants to 1.")
                digests.add(signature)
                path = waves/f"S_{pack}_{key}_{i:02d}.wav"
                sha = pcm16(path, x, loop, rng)
                peak = np.max(np.abs(x), axis=1)
                first = int(np.flatnonzero(peak >= .01 * peak.max())[0])
                steps = min(240, len(x))
                edges = (np.arange(steps)*len(x))//steps
                previews[path.name] = np.rint(255*np.sqrt(np.maximum.reduceat(peak, edges)/peak.max())).astype(int).tolist()
                group["files"].append(dict(file=path.relative_to(stage).as_posix(), sha256=sha,
                    channels=x.shape[1], samples=len(x), sync_sample=lead,
                    onset_ms=round(first*1000/SR, 2), peak_dbfs=round(20*math.log10(float(peak.max())), 2)))
            meta["events"].append(group)
        raw = json.dumps(meta, ensure_ascii=False, indent=2, allow_nan=False)
        (stage/"bank.json").write_text(raw+"\n", encoding="utf-8")
        template = (SKILL/"assets"/"bank.html").read_text(encoding="utf-8")
        page = json.dumps({**meta, "previews": previews}, ensure_ascii=False, allow_nan=False)
        (stage/"Listen.html").write_text(template.replace("/*BANK*/null", page.replace("<",r"\u003c")), encoding="utf-8")
        shutil.copyfile(SKILL/"scripts"/"import_unreal.py", stage/"Import_Kosart.py")
        shutil.copyfile(SKILL/"references"/"unreal.md", stage/"Unreal.md")
        if dest.exists():
            raise ValueError("Output folder appeared during export")
        stage.rename(dest)
    return meta


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path, help="New output folder")
    p.add_argument("--list", action="store_true", help="List built-in events and individual synth sources")
    p.add_argument("--pack", default="Combat", help="Portable asset name prefix")
    p.add_argument("--only", nargs="+", help="Render these case-sensitive event names")
    p.add_argument("--variants", type=int, help="Override every event's variation count (1 to 16)")
    p.add_argument("--seed", type=int, default=19)
    p.add_argument("--recipe", type=Path, help="Optional event definitions and local effects")
    a = p.parse_args()
    if a.list:
        print("Events:", ", ".join(PRESETS))
        print("Sources:", ", ".join(SOURCES))
        return
    if not a.folder:
        p.error("Specify a new output folder")
    try:
        data = build(a.folder, pack=a.pack, only=a.only, variants=a.variants, seed=a.seed, recipe=a.recipe)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        p.error(str(exc))
    total = sum(len(e["files"]) for e in data["events"])
    print(f"{total} PCM WAV files in {len(data['events'])} groups at {a.folder}")
    print("Audition Listen.html before importing. Read Unreal.md for optional Sound Cue setup.")


if __name__ == "__main__":
    main()
