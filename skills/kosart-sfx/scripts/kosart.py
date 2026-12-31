"""Kosart SFX command line. Run python kosart.py --help for usage."""
import argparse
import json
from pathlib import Path
import sys

from foley import SR
from media import describe, meter, mux, video_info, write_wav
from mixer import master, mix, number


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+"\n",
                    encoding="utf-8")


def render(args):
    doc = json.loads(args.timeline.read_text(encoding="utf-8-sig"))
    dest = args.output.resolve()
    if dest.exists():
        raise ValueError("Choose a fresh output folder to preserve previous renders")
    source = None
    if args.video:
        if not args.audio:
            raise ValueError("With video choose --audio mix or --audio replace explicitly")
        _, length = video_info(args.video)
        if "duration" in doc and abs(doc["duration"] - length) > .05:
            raise ValueError("Timeline duration differs from the video by more than 50 ms")
        if args.audio == "mix":
            if args.track < 0:
                raise ValueError("Track must be zero or greater")
            source = args.video, args.track, args.source_db
    else:
        if args.audio:
            raise ValueError("--audio requires a video")
        length = number(doc["duration"], .4, 86400, "duration")
    stems, events = mix(doc, args.timeline.resolve().parent, length, source)
    audio, report = master(stems, doc.get("lufs", -17), doc.get("ceiling", -2.4))
    dest.mkdir(parents=True, exist_ok=False)
    if not args.no_stems:
        (dest / "stems").mkdir()
        for name, data in stems.items():
            write_wav(dest/"stems"/(name+".wav"), data)
    write_wav(dest/"master.wav", audio)
    dump(dest/"events.json", events)
    output = {"mode": args.audio or "audio_only", "count": len(events),
              "buses": sorted(stems), "master": report}
    if args.video:
        output["encoded"] = mux(args.video, dest/"master.wav", dest/"game.mp4")
    result = output.get("encoded", report)
    warnings = []
    if result["dbtp"] > -1:
        warnings.append("Less than 1 dB of true-peak headroom. Lower the ceiling.")
    if result["stereo_rms_dbfs"] - result["mono_rms_dbfs"] > 4.5:
        warnings.append("Large mono loss. Check stereo polarity and width.")
    output["warnings"] = warnings
    dump(dest/"report.json", output)
    return output


def main():
    cli = argparse.ArgumentParser(description="Spot and mix game sound effects offline")
    commands = cli.add_subparsers(dest="action", required=True)
    probe = commands.add_parser("probe", help="Check every audio track for silence")
    probe.add_argument("media", type=Path)
    check = commands.add_parser("meter", help="Measure the first audio track of an export")
    check.add_argument("media", type=Path)
    job = commands.add_parser("render", help="Create 24-bit WAV stems, master, event log and optional MP4")
    job.add_argument("timeline", type=Path)
    job.add_argument("output", type=Path, help="New folder, never overwrites a previous take")
    job.add_argument("--video", type=Path)
    job.add_argument("--audio", choices=("mix", "replace"),
                     help="mix one existing stream in or use only the new effects")
    job.add_argument("--track", type=int, default=0, help="Zero-based audio index for mix")
    job.add_argument("--source-db", type=float, default=0, help="Original audio gain in dB")
    job.add_argument("--no-stems", action="store_true")
    args = cli.parse_args()
    try:
        if args.action == "probe":
            result = describe(args.media)
        elif args.action == "meter":
            result = meter(args.media)
        else:
            result = render(args)
    except (OSError, ValueError, KeyError, IndexError, TypeError, ZeroDivisionError) as exc:
        print(f"kosart: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
