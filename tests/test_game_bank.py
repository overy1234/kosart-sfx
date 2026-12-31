"""Self-contained game bank tests. No editor, network or input footage required."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import wave

import numpy as np

SKILL = Path(__file__).resolve().parents[1]/"skills"/"kosart-sfx"
sys.path.insert(0, str(SKILL/"scripts"))
import bank
import game_palette
import media


def read(path):
    with wave.open(str(path), "rb") as w:
        assert w.getsampwidth() == 2 and w.getframerate() == 48000
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1,w.getnchannels())


class GameBank(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/"효과음 세트"
        self.root.mkdir()

    def recipe(self, doc):
        p = self.root/"recipe.json"
        p.write_text(json.dumps(doc),encoding="utf-8")
        return p

    def test_all_presets_and_manifest(self):
        out = self.root/"All"
        info = bank.build(out, variants=1)
        self.assertEqual(len(info["events"]), len(game_palette.PRESETS))
        self.assertEqual(json.loads((out/"bank.json").read_text(encoding="utf-8")), info)
        self.assertTrue((out/"Import_Kosart.py").is_file())
        self.assertTrue((out/"Unreal.md").is_file())
        for group in info["events"]:
            item, = group["files"]
            path = out/item["file"]
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), item["sha256"])
            x = read(path).astype(float)/32768
            self.assertEqual(x.shape, (item["samples"],item["channels"]))
            actual = 20*np.log10(np.max(np.abs(x)))
            self.assertAlmostEqual(actual, item["peak_dbfs"], delta=.03)
            self.assertLessEqual(actual, -2.99)
            self.assertLess(item["sync_sample"],len(x))
            if group["loop"]:
                self.assertEqual(x.shape[1],2)
                self.assertLess(abs(x[0]-x[-1]).max(),np.quantile(abs(np.diff(x,axis=0)),.999))
                self.assertFalse(np.array_equal(x[:,0],x[:,1]))
            else:
                self.assertEqual(x.shape[1],1)
                self.assertTrue((x[[0,-1]]==0).all())
            if group["trigger"] in ("Hit","Damage","Parry","Landed"):
                self.assertLess(item["onset_ms"],3)
                self.assertEqual(item["sync_sample"],0)

    def test_seed_is_independent_of_order_and_other_events(self):
        a = bank.build(self.root/"a", only=["StoneStep","SwordSwing"], variants=3)
        b = bank.build(self.root/"b", only=["SwordSwing"], variants=3)
        c = bank.build(self.root/"c", seed=20, only=["SwordSwing"], variants=3)
        self.assertEqual(a["events"][1], b["events"][0])
        self.assertNotEqual(b["events"], c["events"])
        files = b["events"][0]["files"]
        self.assertEqual(len({f["sha256"] for f in files}),3)
        self.assertEqual({f["sync_sample"] for f in files},{6960})

    def test_unsafe_names_existing_directories_and_partial_writes(self):
        for name in ("", "C:Input", "../a", "x y", "a.b"):
            with self.assertRaises(ValueError):
                bank.build(self.root/"invalid",pack=name)
        with self.assertRaises(ValueError):
            bank.build(self.root)
        with self.assertRaises(ValueError):
            bank.build(self.root/"collision",only=["Hurt","hurt"])
        with self.assertRaises(ValueError):
            bank.build(self.root/"big",variants=17)
        with self.assertRaises(KeyError):
            bank.build(self.root/"broken",only=["StoneStep","Missing"])
        self.assertEqual(list(self.root.iterdir()),[])

    def test_offline_html_escapes_titles_and_links_relative_paths(self):
        recipe = self.recipe({"events":{"Example":{"preset":"Parry","title":"</script>확인"}}})
        out = self.root/"web"
        bank.build(out,recipe=recipe,variants=1)
        html = (out/"Listen.html").read_text(encoding="utf-8")
        self.assertEqual(html.count("</script>"),1)
        self.assertNotIn(str(self.root), html)
        data = json.loads(html.split("const bank=",1)[1].split(";\n",1)[0])
        group = data["events"][0]
        self.assertEqual(group["title"],"</script>확인")
        f = group["files"][0]["file"]
        self.assertTrue((out/f).exists())
        self.assertEqual(len(data["previews"][Path(f).name]),240)
        if shutil.which("node"):
            js = html.split("<script>",1)[1].split("</script>",1)[0]
            subprocess.run(["node","--check","-"],input=js.encode(),check=True)

    def test_forge_cli(self):
        folder = self.root/"Forge"
        subprocess.run([sys.executable, str(SKILL/"scripts"/"bank.py"), str(folder),
                        "--pack","Forge","--recipe",str(SKILL/"examples"/"forge.json"),
                        "--seed","71"],check=True,capture_output=True)
        self.assertEqual(len(list((folder/"WAV").glob("*.wav"))),14)

    def test_invalid_config(self):
        for e in [{"channels":3}, {"channels":True}, {"lead_ms":-1}, {"loop":True, "lead_ms":10},
                  {"layers":[]},{"layers":[{"src":[]}]},{"layers":[{"src":"nothing"}]},
                  {"layers":[{"src":"step","pan":1}]}, {"peak_db":0}]:
            recipe = self.recipe({"events":{"X":{"preset":"StoneStep",**e}}})
            with self.assertRaises(ValueError):
                bank.build(self.root/"bad",recipe=recipe,variants=1)
            self.assertFalse((self.root/"bad").exists())

    @unittest.skipUnless(shutil.which("ffmpeg"), "Importing custom WAVs requires FFmpeg")
    def test_real_file_anchor_and_duplicate_variants(self):
        samples = np.zeros((24000,2),dtype="f4")
        samples[7200] = .9
        media.write_wav(self.root/"snap.wav",samples)
        doc = {"clips":{"snap":{"file":"snap.wav","trim":[.05,.35],"anchor":.1}},
               "events":{"Clink":{"lead_ms":60,"layers":[{"src":"snap","rate":.5}]}}}
        recipe = self.recipe(doc)
        with self.assertRaisesRegex(ValueError, "Duplicate variation"):
            bank.build(self.root/"takes",recipe=recipe,variants=2)
        out = self.root/"takes"
        event = bank.build(out,recipe=recipe,variants=1)["events"][0]
        item = event["files"][0]
        x = read(out/item["file"])
        self.assertEqual(np.argmax(np.abs(x[:,0])), 2880)
        self.assertEqual(item["sync_sample"],2880)


if __name__ == "__main__":
    unittest.main()
