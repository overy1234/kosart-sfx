"""Local unit and round-trip tests. Fixtures use only generated effects and solid colors."""
import argparse
import csv
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import wave

import numpy as np

SKILL = Path(__file__).resolve().parents[1] / "skills" / "kosart-sfx"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import cues
import foley
import media
import mixer
import review
import spot

SR = foley.SR
FF = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def run(*args, ok=True):
    p = subprocess.run([str(a) for a in args], capture_output=True)
    if (p.returncode == 0) != ok:
        raise AssertionError((p.returncode, p.stderr.decode("utf-8", "replace")[-1000:]))
    return p.stdout if ok else p.stderr


def cli(*args, ok=True):
    return run(sys.executable, SCRIPTS / "kosart.py", *args, ok=ok)


def video_hash(path):
    raw = run("ffmpeg", "-nostdin", "-v", "error", "-i", path, "-map", "0:v:0",
              "-c:v", "copy", "-f", "hash", "-hash", "sha256", "-")
    return raw.strip()


class Timeline(unittest.TestCase):
    def test_draft_skips_unconfirmed_and_keeps_marker_variation(self):
        hit = {"at": "1.220", "action": "hit", "id": "hit-021"}
        unconfirmed = {"at": "1.900", "change": "edge", "action": ""}
        step = {"at": ".2", "action": "step"}
        a = cues.draft([hit, unconfirmed])["cues"]
        b = cues.draft([step, hit, unconfirmed])["cues"]
        self.assertEqual(a, b[1:])
        self.assertEqual([item["at"] for item in a], [1.22, 1.224])
        self.assertEqual(len(cues.draft([hit], duration=1.222)["cues"]), 1)
        for rows in [[unconfirmed], [dict(hit, action="unknown")], [hit, hit],
                     [dict(step, pan="nan")], [dict(hit, at="")]]:
            with self.assertRaises(ValueError):
                cues.draft(rows)

    def test_all_draft_actions_mix(self):
        rows = [{"at": str(.2+i*.3), "action": action} for i, action in enumerate(cues.ACTIONS)]
        doc = cues.draft(rows, duration=4)
        stems, log = mixer.mix(doc, SKILL, doc["duration"])
        self.assertTrue(all(x.any() for x in stems.values()))
        self.assertGreater(len(log), len(rows))

    def test_seed_and_finite_audio(self):
        for name in foley.NAMES:
            with self.subTest(name=name):
                data, anchor = foley.foley(name, 42)
                self.assertTrue(0 <= anchor < len(data) / SR)
                self.assertTrue(np.isfinite(data).all())
                self.assertAlmostEqual(float(abs(data).max()), 1.0)
                np.testing.assert_array_equal(data, foley.foley(name, 42)[0])
        self.assertFalse(np.array_equal(foley.foley("step", 1)[0], foley.foley("step", 2)[0]))

    def test_rational_frames(self):
        fps = Fraction("60000/1001")
        self.assertEqual(mixer.position({"frame": 60}, fps), 48048)
        self.assertEqual(mixer.position({"frame": 60000}, fps), 48048000)
        self.assertEqual(mixer.position({"at": .0125}, 0), 600)
        for cue in [{}, {"frame": 1, "at": 1}, {"frame": -1}, {"frame": True},
                    {"frame": .5}, {"at": -1}, {"at": float("nan")}]:
            with self.subTest(cue=cue), self.assertRaises(ValueError):
                mixer.position(cue, fps)

    def test_cue_and_filename_validation(self):
        for label in ["..", "../x", "a/b", "aux", "lpt5", "source", "room", "master", ""]:
            with self.subTest(bus=label), self.assertRaises(ValueError):
                mixer.safe_bus(label)
        cue = {"id": "a", "at": .01, "clip": "move"}
        clip = {"move": {"synth": "aircut"}}
        for cues in [[], [cue, cue], [dict(cue, at=1)], [dict(cue, loop=.3)]]:
            with self.assertRaises(ValueError):
                mixer.mix({"library": clip, "cues": cues}, Path.cwd(), 1)
        _, log = mixer.mix({"library": clip, "cues": [cue]}, Path.cwd(), .2)
        self.assertTrue(log[0]["cropped_head"] and log[0]["cropped_tail"])

    def test_loop_and_automation(self):
        x = np.ones((2400, 2), dtype="f4")
        loop = mixer.loop_audio(x, 7980, .008)
        self.assertEqual(loop.shape, (7980, 2))
        self.assertGreaterEqual(loop.min(), .999)
        self.assertLessEqual(loop.max(), 1.415)
        mixer.automation(x, [[0., -6], [.04, 0]])
        self.assertAlmostEqual(float(x[960, 0]), mixer.amp(-3), places=5)
        self.assertAlmostEqual(float(x[-1, 1]), 1.0)
        with self.assertRaises(ValueError):
            mixer.automation(x, [[.01, 0], [.01, -2]])

    def test_common_limiter_guards_cancellation(self):
        rng = np.random.default_rng(55)
        a = rng.normal(0, .7, size=(7683, 2)).astype("f4")
        b = -a * .98
        b[2303:2305, 0] = 6
        gain = mixer.final_gain(a + b, {"a": a, "b": b}, 4, .72)[:, None]
        self.assertLessEqual(abs((a+b)*gain).max(), .720001)
        self.assertLessEqual(abs(a*gain).max(), 1.000001)
        self.assertLessEqual(abs(b*gain).max(), 1.000001)
        np.testing.assert_allclose(a*gain + b*gain, (a+b)*gain, atol=2e-7)

    def test_hud_ignores_blip_and_includes_last_sliver(self):
        ch = spot.Changes(1000, hold=3)
        series = [100, 100, 1, 100, 6, 6, 6, 0, 0, 0]
        events = [ch.feed(i, i * .02, n) for i, n in enumerate(series)]
        self.assertEqual([e for e in events if e],
                         [(4, .08, "drop", 100, 6), (7, .14, "edge", 6, 0)])

    def test_odd_hud_crop_and_bounds(self):
        area = spot.Region.parse("boss:1,3,17,3")
        area.check(20, 8)
        y = np.full((8, 20), 76)
        v = np.full((4, 10), 124)
        v[:, :5] = 210
        self.assertEqual(area.fill(y, v), 9)
        with self.assertRaises(ValueError):
            area.check(16, 8)
        with self.assertRaises(argparse.ArgumentTypeError):
            spot.Region.parse("bad:-1,3,17,3")


@unittest.skipUnless(FF, "Integration tests require FFmpeg and ffprobe")
class LocalMedia(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name) / "편집 확인"
        cls.folder.mkdir()
        cls.duel = SKILL / "examples" / "duel.json"
        cls.take = cls.folder / "a"
        cls.report = json.loads(cli("render", cls.duel, cls.take))
        cls.video = cls.folder / "scene.mp4"
        run("ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
            "color=size=160x90:rate=30:duration=5.3", "-f", "lavfi", "-i",
            "anullsrc=r=48000:cl=stereo:d=5.3", "-i", cls.take / "master.wav",
            "-map", "0:v", "-map", "1:a", "-map", "2:a", "-c:v", "mpeg4",
            "-c:a", "aac", cls.video)

    def test_demo_stem_round_trip(self):
        self.assertEqual(self.report["count"], 10)
        self.assertEqual(self.report["warnings"], [])
        self.assertLess(self.report["master"]["dbtp"], -1)
        self.assertAlmostEqual(self.report["master"]["lufs"], -18, delta=1)
        wav = self.take / "master.wav"
        with wave.open(str(wav), "rb") as f:
            self.assertEqual((f.getnframes(), f.getnchannels(), f.getsampwidth(), f.getframerate()),
                             (254400, 2, 3, 48000))
        stems = list((self.take / "stems").glob("*.wav"))
        self.assertEqual(len(stems), 5)
        np.testing.assert_allclose(sum(media.decode(f) for f in stems), media.decode(wav), atol=1e-6)
        self.assertIn(b"fresh output", cli("render", self.duel, self.take, ok=False))

    def test_sheet_to_mix(self):
        timeline = self.folder/"edit.json"
        run(sys.executable, SCRIPTS/"cues.py", SKILL/"examples"/"markers.csv",
            timeline, "--duration", "5.8")
        output = json.loads(cli("render", timeline, self.folder/"markers", "--no-stems"))
        self.assertEqual(output["count"], 13)
        self.assertEqual(output["warnings"], [])

    def test_file_anchor_after_trim_and_speed_change(self):
        pcm = np.zeros((SR // 2, 2), dtype="f4")
        pcm[9600] = .5
        media.write_wav(self.folder/"clink.wav", pcm)
        doc = {"fps": "60/1", "library": {
            "fx": {"file": "clink.wav", "trim": [.1, .4], "anchor": .1}},
            "cues": [{"id": "x", "clip": "fx", "frame": 30, "rate": .5}]}
        tracks, log = mixer.mix(doc, self.folder, 1.)
        self.assertEqual(log[0]["start"], 14400)
        self.assertEqual(log[0]["sample"], 24000)
        self.assertEqual(np.argmax(np.abs(tracks["effects"][:, 0])), 24000)

    def test_review_relative_links_labels_and_selection(self):
        target = self.folder/"local.html"
        review.build(self.take, self.take, target, "A</script>", "B", select=["miss"])
        html = target.read_text(encoding="utf-8")
        self.assertNotIn("A</script>", html)
        self.assertEqual(html.count("</script>"), 1)
        data = json.loads(html.split("const edit=", 1)[1].split(";\n", 1)[0])
        self.assertEqual(data["takes"][0]["src"], "a/master.wav")
        self.assertEqual(len(data["takes"]), 2)
        self.assertEqual(data["events"][0][0], "miss")
        self.assertEqual(len(data["events"]), 1)
        with self.assertRaises(FileExistsError):
            review.build(self.take, None, target, "A", "B")

    def test_audio_lead_does_not_cut_the_tail_or_shift_picture(self):
        raw = self.folder/"lead.wav"
        x = np.zeros((SR * 2, 2), dtype="f4")
        x[round(1.35*SR):round(1.36*SR)] = .2
        media.write_wav(raw, x)
        vid = self.folder/"lead.mp4"
        run("ffmpeg", "-v", "error", "-nostdin", "-itsoffset", "0.5",
            "-f", "lavfi", "-i", "color=size=160x90:rate=30:duration=1",
            "-i", raw, "-c:v", "mpeg4", "-fps_mode", "passthrough", "-c:a", "aac", vid)
        doc = {"library": {"a": {"synth": "step"}},
               "cues": [{"at": .1, "id": "a", "clip": "a"}]}
        with self.assertRaisesRegex(ValueError, "track 1"):
            mixer.mix(doc, self.folder, 1., (vid, 1, 0))
        tracks, _ = mixer.mix(doc, self.folder, 1., (vid, 0, 0))
        peak = np.flatnonzero(abs(tracks["source"][:, 0]) > .1)
        self.assertGreater(len(peak), 300)
        self.assertAlmostEqual(peak[0] / SR, .85, delta=.001)
        export, master = self.folder/"aligned.mp4", self.folder/"aligned.wav"
        media.write_wav(master, tracks["source"])
        result = media.mux(vid, master, export)
        self.assertAlmostEqual(float(result["video"]["start_time"]), 0)
        self.assertEqual(video_hash(vid), video_hash(export))

    def test_select_audio_and_copy_video(self):
        source_hash = hashlib.sha256(self.video.read_bytes()).digest()
        streams = [s for s in json.loads(cli("probe", self.video))["streams"]
                   if s["codec_type"] == "audio"]
        self.assertEqual([s["digital_silence"] for s in streams], [True, False])
        self.assertIn(b"explicitly", cli("render", self.duel, self.folder/"bad",
                                         "--video", self.video, ok=False))
        before = video_hash(self.video)
        for mode in ["mix", "replace"]:
            dest = self.folder/mode
            args = ["--track", "1", "--source-db", "-6"] if mode == "mix" else ["--no-stems"]
            report = json.loads(cli("render", self.duel, dest, "--video", self.video,
                                    "--audio", mode, *args))
            self.assertEqual(video_hash(dest/"game.mp4"), before)
            self.assertLess(report["encoded"]["dbtp"], -1)
            self.assertEqual(report["encoded"]["video"]["nb_frames"], "159")
            self.assertEqual(len(media.probe(dest/"game.mp4")["streams"]), 2)
            if mode == "mix":
                self.assertGreater(np.abs(media.decode(dest/"stems"/"source.wav")).max(), .01)
            else:
                self.assertNotIn("source", report["buses"])
                self.assertFalse((dest/"stems").exists())
        self.assertEqual(hashlib.sha256(self.video.read_bytes()).digest(), source_hash)

    @unittest.skipUnless(importlib.util.find_spec("av"), "Optional PyAV test")
    def test_spotter_reports_first_pts_after_debounce(self):
        vid, log = self.folder/"bar.mp4", self.folder/"bar.csv"
        run("ffmpeg", "-v", "error", "-f", "lavfi", "-i",
            "color=size=160x90:rate=25:duration=1.0", "-vf",
            "drawbox=x=0:y=2:w=120:h=8:color=red:t=fill:enable='lt(n,10)',"
            "drawbox=x=0:y=2:w=60:h=8:color=red:t=fill:enable='between(n,10,19)'",
            "-c:v", "mpeg4", vid)
        run(sys.executable, SCRIPTS/"spot.py", vid, log, "--bar", "actor:0,4,140,4")
        with log.open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([(int(r["frame"]), float(r["at"]), r["change"]) for r in rows],
                         [(10, .4, "drop"), (20, .8, "edge")])


if __name__ == "__main__":
    unittest.main()
