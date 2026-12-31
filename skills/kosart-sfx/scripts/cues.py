"""Turn confirmed action markers into a layered draft for the Kosart mixer."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import random

from mixer import number

# Each layer is a synth type, bus, time offset in ms, peak dB, playback rate, room send.
ACTIONS = {
    "step":    (("step", "feet", 0, -14, 1., -12),),
    "swing":   (("aircut", "blade", 0, -8, 1., -11),),
    "heavy":   (("aircut", "blade", 0, -6, .72, -9),),
    "hit":     (("impact", "contact", 0, -6, 1., -11),
                ("steel", "contact", 4, -11, .87, -8)),
    "hurt":    (("impact", "enemy", 0, -5, .82, -10),
                ("dust", "enemy", 12, -17, 1.2, -14)),
    "parry":   (("steel", "events", 0, -4, 1.31, -5),
                ("impact", "events", 2, -8, 1.14, -7)),
    "roll":    (("aircut", "moves", 0, -14, .94, -18),
                ("dust", "moves", 38, -13, .88, -13)),
    "land":    (("impact", "feet", 0, -8, .81, -10),
                ("dust", "feet", 10, -14, 1., -12)),
    "shock":   (("shock", "power", 0, -3, .95, -8),
                ("dust", "power", 32, -11, .86, -9)),
    "signal":  (("signal", "events", 0, -12, 1., -6),)
}


def draft(rows, duration=None, seed=19):
    """Never infer a hit from an unconfirmed bar change. Keep IDs stable across edits."""
    doc = {"library": {}, "cues": []}
    if duration is not None:
        doc["duration"] = number(duration, .4, 86400, "duration")
    ids = set()
    for line, row in enumerate(rows, start=2):
        action = (row.get("action") or "").strip().lower()
        if action in ("", "skip"):
            continue
        if action not in ACTIONS:
            raise ValueError(f"Line {line}: unsupported action {action!r}. Choose {', '.join(ACTIONS)}")
        try:
            when = number(float(row.get("at") or ""), 0., 86400., "at")
            pan = number(float(row.get("pan") or 0), -1, 1, "pan")
            trim = number(float(row.get("db") or 0), -60, 6, "db")
        except ValueError as exc:
            raise ValueError(f"Line {line}: check at, pan and db ({exc})") from exc
        if duration is not None and when >= duration:
            raise ValueError(f"Line {line} falls beyond the picture")
        ident = (row.get("id") or "").strip() or f"{action}-{round(when*1000):07d}"
        # A local RNG per marker keeps earlier sounds unchanged when another row moves.
        key = hashlib.sha256(f"{seed}/{ident}".encode()).digest()
        rng = random.Random(key)
        for index, (sound, bus, delay, level, speed, send) in enumerate(ACTIONS[action]):
            at = round(when + delay/1000., 7)
            if index and duration is not None and at >= duration:
                continue
            cue_id = ident if index == 0 else f"{ident}-{sound}"
            if cue_id in ids:
                raise ValueError(f"Duplicate cue {cue_id!r} on line {line}. Give each marker a unique id.")
            ids.add(cue_id)
            variant = rng.randrange(1, 6)
            name = f"{sound}_{variant}"
            doc["library"][name] = {"synth": sound, "seed": variant + seed * 5}
            cue = dict(id=cue_id, clip=name, bus=bus, at=at, pan=pan,
                       db=round(level+trim, 3), rate=round(speed*rng.uniform(.94, 1.06), 4), send=send)
            doc["cues"].append(cue)
    if not doc["cues"]:
        raise ValueError("No confirmed actions. Review the picture and fill the CSV action column.")
    doc["cues"].sort(key=lambda x: x["at"])
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="Actions: " + ", ".join(ACTIONS))
    parser.add_argument("markers", type=Path, help="UTF-8 CSV with at and action columns")
    parser.add_argument("output", type=Path, help="New editable timeline JSON")
    parser.add_argument("--duration", type=float, help="Seconds, required if rendering without video")
    parser.add_argument("--seed", type=int, default=19)
    args = parser.parse_args()
    if args.seed < 0:
        parser.error("Use a nonnegative seed")
    try:
        with args.markers.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if not {"at", "action"}.issubset(reader.fieldnames or []):
                raise ValueError("Include at and action columns in the marker sheet")
            doc = draft(reader, args.duration, args.seed)
        with args.output.open("x", encoding="utf-8") as out:
            json.dump(doc, out, indent=2, ensure_ascii=False, allow_nan=False)
            out.write("\n")
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    print(f"{len(doc['cues'])} layers. Audition the draft before final export.")


if __name__ == "__main__":
    main()
