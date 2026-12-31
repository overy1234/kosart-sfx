# Kosart timeline

Run these commands from the folder containing `SKILL.md`. Use Python 3.10+ with NumPy and a local FFmpeg build providing `ffprobe`, `ebur128` and AAC. Only the optional spotter needs PyAV.

```sh
python scripts/kosart.py render examples/duel.json take-a
python scripts/review.py take-a audition.html
python scripts/kosart.py probe capture.mp4
python scripts/kosart.py render edit.json take-b --video capture.mp4 --audio mix --track 0
python scripts/kosart.py meter take-b/game.mp4
```

## From markers to a draft

```sh
python scripts/cues.py examples/markers.csv draft.json --duration 5.8
python scripts/kosart.py render draft.json draft-a
python scripts/review.py draft-a draft.html
```

Use a UTF-8 CSV with `at` (seconds) and `action`. For a video render you can leave out `--duration`. The renderer uses the picture length. For audio only, pass the duration in seconds. Keep the marker CSV as your source of truth and make further edits to a copy of the draft.

| Action | Placement |
|---|---|
| `step`, `land`, `roll` | Foot plant, landing or cloth moving across the floor |
| `swing`, `heavy` | Fastest part of a light or heavy swing, including a miss |
| `hit`, `hurt` | Verified impact on the opponent or player, respectively |
| `parry`, `shock`, `signal` | First metal contact, shockwave onset or UI feedback |
| Empty or `skip` | No new cue |

Set optional `id`, `pan` (−1 to 1) and `db` (−60 to +6 relative to the preset). A stable `id` keeps variations and review decisions consistent when retiming. Otherwise the ID uses the action and nearest millisecond. Give simultaneous actions of the same kind distinct IDs. Use `--seed 30` to audition another set of variations. Each preset uses one or two layers. For a connecting strike mark both the blade's motion and its later contact.

## Cue timing

A clip is a reusable sound. A cue says where and how to play it. This example assumes a local file called `audio/attack.wav` next to the timeline folder's other files.

```json
{
  "duration": 4.2,
  "fps": "60000/1001",
  "lufs": -17,
  "ceiling": -2.4,
  "library": {
    "air": {"file": "audio/attack.wav", "trim": [0.3, 1.1], "anchor": 0.18},
    "strike": {"synth": "steel", "seed": 71},
    "bed": {"synth": "wind", "seed": 8}
  },
  "cues": [
    {"id":"air-01", "clip":"air", "frame":60, "bus":"blade", "rate":0.9, "pan":[0.4,-0.3], "db":-9, "send":-10},
    {"id":"contact-01", "clip":"strike", "at":1.047, "bus":"hits", "db":-6, "send":-8},
    {"id":"wind-01", "clip":"bed", "at":0, "bus":"air", "loop":4.2, "in":0.2, "out":0.3, "db":-27}
  ],
  "automation": {"air":[[0.99,0],[1.04,-5],[1.32,0]]}
}
```

**Timing rule.** The sync point, in seconds, is measured from the trimmed start. With a rate of 0.9 the sound starts 0.18 / 0.9 seconds before the event. The position is converted to a 48 kHz sample index. Clips crossing an edit boundary are cropped and recorded in `events.json`.

| Project field | Meaning |
|---|---|
| `duration` | Seconds. Required without video. With video, omit or match the picture within 50 ms. |
| `fps` | A number or rational string for zero-based frame timing on a constant-rate source. |
| `lufs` | Integrated loudness goal between −32 and −12 LUFS. Default −17. Very transient material can finish lower. |
| `ceiling` | Sample peak ceiling before encoding, −6 to −1 dBFS. Default −2.4. Inspect encoded true peak separately. |
| `automation` | Per-bus pairs of seconds and dB in strictly increasing order. Values interpolate in dB, then hold. The room return has its own fader. |

Each library entry takes one `file` or `synth`. File paths resolve from the timeline. WAV, FLAC, OGG, MP3, M4A, AIF and AIFF are decoded by FFmpeg. Optional `trim` is a start/end pair in source seconds. Supply a nonnegative integer `seed` for repeatable synthesis. The procedural palette has `aircut`, `steel`, `step`, `impact`, `dust`, `shock`, `wind` and `signal`. Aircut defaults to a 218 ms anchor. The other sounds start at zero.

| Cue field | Meaning |
|---|---|
| `id`, `clip` | Unique nonempty ID and a library key. Use IDs like `roll-003` to filter the review. |
| `at` or `frame` | Specify exactly one. `at` is in seconds. For variable frame rate use presentation timestamps. |
| `bus` | Lowercase letter followed by letters, digits, underscores or hyphens. Defaults to `effects`. Keep `source`, `room`, `master` and reserved device names free. |
| `db` | Clip peak relative to full scale before panning, from −110 to +6, default −12. Sample files are peak normalized individually. |
| `rate` | Speed and pitch multiplier 0.25–4, default 1. |
| `pan` | −1 left, 0 center, 1 right or a start/end pair for motion. Equal-power channel gains, center −3 dB per channel. |
| `send` | Optional wet-send gain, −110 to 0 dB. The diffuse stereo return is separate from the dry buses. |
| `loop` | Desired playback length in seconds, with a zero anchor. Repeats with an equal-power overlap of `crossfade` seconds, default 0.07. |
| `in`, `out` | Attack and release fades in seconds after rate change. Defaults 0.001 and 0.012. |

## HUD

```sh
python -m pip install av
python scripts/spot.py capture.mp4 candidates.csv --bar player:100,50,380,6 --bar boss:420,992,1080,6
```

Replace the example rectangles with the fill areas in your source pixels. Each argument is a label followed by x, y, width and height. Include a thin strip through the center of each red fill. Keep outlines and UI icons outside. The spotter uses a red chroma and brightness range in 8-bit YUV420, so check color, scaling and crop before interpreting results. It expects an SDR picture of even width and height.

The default minimum step is 1.5% of the width. Three frames confirm the change and the timestamp points back to the first frame. Adjust with `--min-change 0.02 --hold 4`. A final change to zero can pass below the usual threshold. `edge` includes appearing or disappearing HUD elements, a reset, or a depleted bar. Confirm what happened on screen. A miss, shield deflection or camera cut may have no useful bar data.

The CSV includes empty `action`, `id`, `pan` and `db` columns. Copy it before editing. Fill only verified rows, add new events for swings, footsteps and parries, then run `python scripts/cues.py confirmed.csv edit.json`. Unreviewed candidates cannot trigger sounds.

## Handoff

- `master.wav` and `stems/*.wav` share the same start, 48 kHz sample clock, 24-bit depth and linked gain curve. Sum the stems once at unity gain to rebuild the master. The master already contains the room return.
- `game.mp4` copies the first video stream and contains one new stereo AAC mix. `--audio replace` omits all old audio. `--audio mix --track N` includes the selected zero-based audio stream, adjusted by `--source-db` before final leveling. The original file stays intact. Other streams, chapters and global metadata are omitted.
- The renderer targets short gameplay edits and uses memory proportional to duration and stem count. Use a fresh output directory. For long captures, work in shots and preserve overlap for tails. A video codec that cannot be copied into MP4 needs separate preparation.
- `python scripts/review.py take-a compare.html --other take-b --label-a Original --label-b Revision` creates an offline player. Use matching durations and aligned cuts. Buttons switch at the same playhead, reducing the louder version to approximate level parity using integrated loudness. Browser seeking is for review. Use event samples for fine edits. Each row previews 0.55 s before and 1.05 s after its anchor. Export votes before closing. File links are relative, so keep the HTML and renders together.
- To reduce the list use `--select hit roll`, matching IDs such as `hit-021` and `roll-001`. To point at a renamed copy of the first render, use `--media final.mp4`. The report and waveform still correspond to that original render.
