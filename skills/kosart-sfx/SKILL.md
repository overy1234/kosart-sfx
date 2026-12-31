---
name: kosart-sfx
description: "Build or retime original sound effects for gameplay video. Use for game SFX, 효과음, 검격과 패링, 발소리, 피격음, or a silent capture that needs a frame-accurate soundtrack. Includes an offline Python mixer, optional HUD spotter, video export, stems and local A/B review."
---

# Kosart SFX

Treat the picture as the edit clock. Preserve the source and put renders in new folders.
Use the user's language for the handoff. Keep sound design separate from music and speech unless the user also asks for those.

## Work from the actual recording

- Run `python scripts/kosart.py probe <video>` from this skill directory. Check every audio stream, including silent placeholders. A capture can contain the same mix twice or separate voice and game channels. Listen to the relevant streams and decide what must stay.
- View the entire action at low sampling density, then examine frames around fast motion, damage, occlusion, cuts and UI changes. Mark where the effect becomes audible and which instant to synchronize. In variable frame rate media use presentation time relative to the first picture.
- For a left-filled red health bar, run the optional [spotter](references/timeline.md#hud) to obtain candidate timestamps. Compare the hit flash, animation, bar and reset state. Treat a vanished bar as ambiguous until checked. Detect a successful block independently of damage.
- Write an editable cue sheet with stable IDs. For a swing, center the air rush near maximum blade speed. Add contact only where confirmed. Give the surface its own decay. A shockwave may follow an earlier hit and can still occur on a miss. For movement, place steps at foot plants, varying the contact material and perspective. Stop scheduled sounds when a state ends.

## Design and render

Read [timeline fields and commands](references/timeline.md) when editing JSON. For a first pass, put confirmed actions in [a marker sheet](examples/markers.csv) and run `python scripts/cues.py markers.csv scene.json`. Leave uncertain actions blank. Add a separate row for a swing even when it also connects. Audition the layers, adjust timing and replace generic sounds where needed. For an example with a moving stereo image and ambience, see [the five-second duel](examples/duel.json). Keep local source material and exports separate from the distributable skill.

Use the built-in procedural sounds for previews or design custom effects from authorized recordings and new foley. When generating custom takes, request clean single actions with some head and tail room. Listen before trimming. Use a clip's anchor to sync its transient even after changing speed. Slice a sustained effect into entry, crossfaded body and release as needed. Separate world, footsteps, weapons and impacts into buses. Move narrow effects with the picture and check the mix in mono.

- Silent footage or confirmed full replacement → `python scripts/kosart.py render scene.json take-a --video clip.mp4 --audio replace`
- An original audio stream to retain → `python scripts/kosart.py render scene.json take-a --video clip.mp4 --audio mix --track 0 --source-db -3`. Choose the verified index and gain. For several important tracks, make an aligned source stem first and account for each track exactly once.
- For an audio-only handoff omit the video and audio options. The output includes a synchronized master and separate WAV stems unless disabled.

## Check the result

Compare picture, rendered contacts and the encoded track in quiet and dense passages. Audition the first and last seconds, close repeats, loops, gaps, simultaneous hits, interruptions and the loudest section. Read `report.json` for loudness, true peak, mono loss and picture metadata. Fix overload or audible masking at its source before raising the overall level. Compare source and export frame count or copied video stream hashes.

For quick jumps and repeat playback run `python scripts/review.py take-a review.html`. With `--other take-b`, align the same cut, keep event IDs stable, label both revisions, and export decisions per selected cue. Unreviewed events have no decision.

Deliver the requested video or audio and any requested handoff files. State the original audio treatment and any gaps in verification. Keep private recordings, local project paths and unpublished takes out of a shared skill.
