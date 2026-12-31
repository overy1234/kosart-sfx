"""Local-only FFmpeg I/O and post-encode metering for Kosart SFX."""
import json
import math
from pathlib import Path
import re
import subprocess
import wave

import numpy as np

from foley import SR


def run(args, data=None):
    p = subprocess.run([str(x) for x in args], input=data, capture_output=True)
    if p.returncode:
        raise ValueError(p.stderr.decode("utf-8", "replace")[-1600:])
    return p.stdout, p.stderr.decode("utf-8", "replace")


def probe(path):
    path = Path(path).resolve(strict=True)
    opts = "stream=index,codec_name,codec_type,start_time,duration,nb_frames,width,height," \
           "sample_rate,channels,r_frame_rate,avg_frame_rate:format=duration"
    raw, _ = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file",
                  "-show_entries", opts, "-of", "json", path])
    return json.loads(raw)


def decode(path, track=0, max_length=None):
    """Read a local audio stream into 48 kHz stereo float PCM."""
    args = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
            "-i", Path(path).resolve(strict=True),
            "-vn", "-map", f"0:a:{track}", "-ac", "2", "-ar", SR]
    if max_length is not None:
        args += ["-t", max_length]
    raw, _ = run(args + ["-f", "f32le", "pipe:1"])
    return np.frombuffer(raw, "<f4").reshape(-1, 2).copy()


def meter(source):
    """Integrated loudness and true peak on PCM samples or the final AAC stream."""
    array = isinstance(source, np.ndarray)
    if array:
        options = ["-f", "f32le", "-ar", SR, "-ac", 2, "-i", "pipe:0"]
    else:
        options = ["-protocol_whitelist", "file", "-i", Path(source).resolve(strict=True)]
    _, log = run(["ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-xerror"] + options +
                 ["-vn", "-map", "0:a:0", "-af", "ebur128=peak=true:framelog=verbose",
                  "-f", "null", "-"], source.astype("<f4", copy=False).tobytes() if array else None)
    def read(pattern):
        results = re.findall(pattern, log)
        if not results:
            raise ValueError("FFmpeg ebur128 summary unavailable")
        v = float(results[-1])
        return v if math.isfinite(v) else None
    return {"lufs": read(r"\bI:\s+([-\d.inf]+)\s+LUFS"),
            "dbtp": read(r"\bPeak:\s+([-\d.inf]+)\s+dBFS")}


def power(x):
    return round(10 * math.log10(max(1.e-15, float(np.mean(x * x, dtype=np.float64)))), 3)


def describe(path):
    meta = probe(path)
    for track, stream in enumerate(s for s in meta["streams"] if s["codec_type"] == "audio"):
        # astats scans the whole track without loading the video into memory.
        _, report = run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-xerror",
                         "-protocol_whitelist", "file", "-i",
                         Path(path).resolve(), "-vn", "-map", f"0:a:{track}", "-af",
                         "astats=measure_perchannel=none:measure_overall=Peak_level+RMS_level",
                         "-f", "null", "-"])
        for what in ("Peak", "RMS"):
            result = re.findall(what + r" level dB: ([-\d.inf]+)", report)
            if not result:
                raise ValueError(f"Could not measure audio track {track}")
            stream[what.lower() + "_dbfs"] = result[-1]
        stream["digital_silence"] = stream["peak_dbfs"] == "-inf"
        stream["track"] = track
    return meta


def write_wav(path, data):
    if not np.isfinite(data).all() or np.max(np.abs(data)) > 1.000001:
        raise ValueError(f"Invalid audio or clipping in {Path(path).name}")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setframerate(SR)
        w.setsampwidth(3)
        for i in range(0, len(data), SR * 4):
            x = np.rint(8388607. * data[i:i + 4 * SR]).astype("<i4")
            w.writeframesraw(x.view("u1").reshape(-1, 4)[:, :3].tobytes())


def video_info(path):
    info = probe(path)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    if not v:
        raise ValueError("Video stream required")
    return v, float(v.get("duration") or info["format"]["duration"])


def mux(video, audio, target):
    before, duration = video_info(video)
    origin = float(before.get("start_time", 0))
    run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-xerror", "-copyts",
         "-itsoffset", f"{-origin:.9f}", "-protocol_whitelist", "file", "-i", Path(video).resolve(),
         "-i", audio, "-map", "0:v:0", "-map", "1:a:0", "-map_metadata", -1, "-map_chapters", -1,
         "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-ar", SR, "-movflags", "+faststart",
         "-metadata:s:a:0", "title=Kosart SFX", target])
    after, out_duration = video_info(target)
    keys = ("codec_name", "width", "height", "nb_frames")
    if any(before[k] != after.get(k) for k in keys if k in before) or abs(duration-out_duration) > .04:
        raise ValueError("Picture stream or duration changed")
    if abs(float(after.get("start_time", 0))) > .005:
        raise ValueError("Could not align the first video frame with the new soundtrack")
    pcm = decode(target)
    if abs(len(pcm) / SR - duration) > .05:
        raise ValueError("Audio and video durations differ by more than 50 ms")
    if not np.isfinite(pcm).all() or not pcm.any():
        raise ValueError("Invalid or silent encoded track")
    result = meter(target)
    result["mono_rms_dbfs"] = power(pcm.mean(axis=1))
    result["stereo_rms_dbfs"] = power(pcm)
    result["decoded_samples"] = len(pcm)
    result["video"] = after
    return result
