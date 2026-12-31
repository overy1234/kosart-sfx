"""Run the exported Import_Kosart.py in the Unreal Editor with Python enabled."""
import hashlib
import json
from pathlib import Path
import re
import wave

import unreal


def check(condition, message):
    if not condition:
        raise RuntimeError("Kosart: " + message)


def probe_pack(folder):
    manifest = json.loads((folder/"bank.json").read_text(encoding="utf-8"))
    check(manifest["format"] == "kosart-sfx/1", "Unexpected bank format")
    pack = manifest["pack"]
    check(re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,39}", pack), "Invalid pack name")
    names = set()
    check(manifest["events"] and manifest["rate"] == 48000 and manifest["bits"] == 16,
          "Expected a nonempty 48 kHz PCM16 bank")
    for group in manifest["events"]:
        key = group["event"]
        check(re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,39}", key), "Invalid event name")
        check(key.lower() not in names and group["cue"] == f"SC_{pack}_{key}", "Duplicate or invalid cue")
        names.add(key.lower())
        check(1 <= len(group["files"]) <= 16, "Invalid variation count")
        for i, item in enumerate(group["files"], 1):
            rel = f"WAV/S_{pack}_{key}_{i:02d}.wav"
            check(item["file"] == rel, "Unexpected WAV path")
            file = folder/rel
            check(file.resolve().parent == (folder/"WAV") and file.is_file(), "Missing or redirected WAV")
            check(hashlib.sha256(file.read_bytes()).hexdigest() == item["sha256"], "WAV changed: " + rel)
            with wave.open(str(file), "rb") as w:
                check(w.getsampwidth() == 2 and w.getframerate() == 48000 and
                      w.getnchannels() == item["channels"] and w.getnframes() == item["samples"],
                      "Incorrect PCM metadata: " + rel)
    return manifest


def import_pack(folder):
    folder = folder.resolve()
    data = probe_pack(folder)
    base = "/Game/Audio/Kosart/" + data["pack"]
    lib = unreal.EditorAssetLibrary
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    waves = base + "/Waves"
    cues = base + "/Cues"
    todo = []
    # Inspect all targets first. Never replace assets, even after a partial run.
    for group in data["events"]:
        targets = [waves + "/" + Path(item["file"]).stem for item in group["files"]]
        targets.append(cues + "/" + group["cue"])
        todo.extend(targets)
    existing = [target for target in todo if lib.does_asset_exist(target)]
    if existing:
        unreal.log("KOSART_SKIPPED existing assets. Use a new pack name. First conflict: " + existing[0])
        return
    for path in (waves, cues):
        if not lib.does_directory_exist(path):
            check(lib.make_directory(path), "Could not create " + path)
    tasks = []
    for group in data["events"]:
        for item in group["files"]:
            task = unreal.AssetImportTask()
            task.set_editor_property("filename", str(folder/item["file"]))
            task.set_editor_property("destination_path", waves)
            task.set_editor_property("automated", True)
            task.set_editor_property("replace_existing", False)
            task.set_editor_property("save", True)
            tasks.append(task)
    tools.import_asset_tasks(tasks)
    for group in data["events"]:
        sounds = []
        for item in group["files"]:
            target = waves + "/" + Path(item["file"]).stem
            asset = lib.load_asset(target)
            check(isinstance(asset, unreal.SoundWave), "Missing Sound Wave " + target)
            check(asset.get_editor_property("num_channels") == item["channels"], "Channel mismatch " + target)
            check(asset.get_editor_property("imported_sample_rate") == 48000, "Rate mismatch " + target)
            check(abs(asset.duration-item["samples"]/48000) < .005, "Length mismatch " + target)
            if group["loop"]:
                asset.set_editor_property("looping", True)
                check(lib.save_loaded_asset(asset, only_if_is_dirty=False), "Could not save loop")
            sounds.append(asset)
        factory = unreal.SoundCueFactoryNew()
        factory.set_editor_property("edit_after_new", False)
        factory.set_editor_property("initial_sound_waves", sounds)
        cue = tools.create_asset(group["cue"], cues, unreal.SoundCue, factory)
        check(isinstance(cue, unreal.SoundCue), "Failed to create " + group["cue"])
        node = cue.first_node
        if len(sounds) > 1:
            check(isinstance(node, unreal.SoundNodeRandom), "Missing Random node")
            node.set_editor_property("randomize_without_replacement", True)
            players = list(node.child_nodes)
        else:
            players = [node]
        check(len(players) == len(sounds), "Variation count mismatch in " + group["cue"])
        for player in players:
            check(isinstance(player, unreal.SoundNodeWavePlayer), "Expected a Wave Player")
            player.set_editor_property("looping", bool(group["loop"]))
        cue.set_editor_property("volume_multiplier", 1.0)
        check(lib.save_loaded_asset(cue, only_if_is_dirty=False), "Could not save " + group["cue"])
    unreal.log(f"KOSART_IMPORTED {len(tasks)} waves, {len(data['events'])} cues in {base}")


if __name__ == "__main__":
    import_pack(Path(__file__).parent)
