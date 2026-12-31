---
name: kosart-sfx
description: "Design original video game sound effects and export reusable game audio. Use for 게임 효과음, 게임 사운드, 검격, 피격음, 패링, 발소리, UI, magic, loops, layered foley, SFX variations, WAV banks, Unreal Engine Sound Waves and Sound Cues. Also use to audition these sounds on a gameplay recording or sync SFX to video."
---

# Kosart SFX

Build effects that work when fired by a game event. A text brief is enough. Work in the user's language. Run commands from this skill folder and send outputs to a new working directory outside the skill. Keep original recordings and game projects intact.

## Plan the sounds

1. List the events, materials, scale and point of view. Separate anticipation, motion, contact and aftermath when gameplay can interrupt, miss, block or branch. A sword sweep, an armor strike and a successful parry have different triggers.
2. Choose the sync point. Reactive hits should start immediately. For a sweep or draw, give the air or scrape time to build before its accent. For footsteps consider the surface and shoe. Keep animation-driven cloth separate from contact.
3. For repeated actions prepare distinct takes, usually four or more. Vary the contact, texture, speed and tail within the same material. Favor a dry mono sound for a point in the world. Keep music, speech and environment beds separate.
4. If recordings are provided, audition them first. Use only authorized material. Trim for a single action, check the onset, and note the accent relative to that trim. For original foley, request isolated sounds with clear heads and tails. Use layered synthesis when useful.

## Build the reusable bank

Use Python 3.10+ and NumPy. The built-in bank runs offline. Local recordings and video tools also use FFmpeg and ffprobe.

```sh
python scripts/bank.py --list
python scripts/bank.py work/iron --pack Iron --only SwordSwing Greatsword ArmorHit Parry StoneStep --variants 5
python scripts/bank.py work/custom --pack Forge --recipe examples/forge.json
```

Read [bank design](references/bank.md) for custom recipes and [Unreal setup](references/unreal.md) for the handoff. Use descriptive output folder names. Vary presets to fit the brief. For a custom character or boss, build a distinct recipe for that material and scale. Keep a reproducible recipe and seed in the private work area.

- Deliver individual 48 kHz PCM16 WAV files, the event manifest and the local audition page. A ZIP containing the entire bank preserves links and the optional Unreal importer. Keep private recordings and source takes outside the public code repository.
- Listen to variations back to back and in a short burst. Check attack timing, level differences, low-end buildup, tail length, mono compatibility, loop seams and the loudest overlaps.
- On Unreal, run the optional exported `Import_Kosart.py` in an authorized project. Prefer a disposable project for verification. Reopen the assets and check actual wave references, channel count, duration, looping and the Random node. Edit an existing game only when requested. State whether you supplied WAVs, tested actual UE assets or wired the effects to gameplay.
- For a future game integration, describe what triggers each cue. A melee hit must follow confirmed contact. A missed attack should still play the sweep. Avoid playing both the hit and the parry on the same resolution.

## Optional application to video

When a recording is supplied as reference, inspect the motion and materials. If asked for an edited video, follow [the timeline guide](references/timeline.md). The same WAVs can be placed on a timeline using each file's `sync_sample / 48000` as its anchor.

Run `python scripts/kosart.py probe <video>`. Inspect each audio stream and listen to necessary tracks. Identify existing effects and speech to preserve. Use the optional red-bar detector for timing hints, confirm the picture, and put verified actions in the [marker sheet](examples/markers.csv). For variable frame rates use presentation timestamps relative to the first picture.

```sh
python scripts/cues.py confirmed.csv scene.json
python scripts/kosart.py render scene.json work/take-a --video capture.mp4 --audio mix --track 0
python scripts/review.py work/take-a work/review.html
```

Choose the right original audio stream. Use `--audio replace` for silent recordings or a requested replacement. For more than one essential stream, assemble an aligned original stem first. Keep the original file and avoid double counting tracks. Review first and last frames, repeats, interruptions, transient alignment, stereo fold-down and encoded level. Verify the copied video stream and report any untested steps.
