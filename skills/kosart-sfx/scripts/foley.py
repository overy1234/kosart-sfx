"""Small deterministic sound palette. All envelopes use seconds, all audio is float."""
import math
import numpy as np

SR = 48000
NAMES = ("aircut", "steel", "step", "impact", "dust", "shock", "wind", "signal")


def unit(x):
    return x / max(1e-9, float(np.max(np.abs(x))))


def band(x, lo=0, hi=None):
    """Smooth FFT bandpass for short design layers. Fade endpoints after processing."""
    f = np.fft.rfftfreq(len(x), 1 / SR)
    shape = np.ones_like(f)
    if lo:
        shape *= 1 / np.sqrt(1 + (lo / np.maximum(f, 0.1)) ** 6)
    if hi:
        shape *= 1 / np.sqrt(1 + (f / hi) ** 6)
    return np.fft.irfft(np.fft.rfft(x) * shape, len(x))


def foley(name, seed):
    """Return samples and the sync point in seconds, measured from the first sample."""
    if name not in NAMES:
        raise ValueError(f"Unknown sound {name!r}, choose from {NAMES}")
    rng = np.random.default_rng(seed)
    duration = dict(aircut=.63, steel=.95, step=.29, impact=.53, dust=.9,
                    shock=1.68, wind=6.4, signal=1.75)[name]
    t = np.arange(round(SR * duration)) / SR
    def noise(lo, hi):
        v = band(rng.standard_normal(len(t)), lo, hi)
        return v / (v.std() + 1e-9)
    def chirp(floor, spread, tau):
        return np.sin(math.tau * (floor * t + tau * spread * (1 - np.exp(-t / tau))))
    def env(attack, decay):
        return (1 - np.exp(-t / attack)) * np.exp(-t / decay)
    anchor = 0.
    if name == "aircut":
        anchor = .218
        u = t - anchor
        burst = np.exp(-(u / np.where(u < 0, .079, .1)) ** 2)
        phase = math.tau * (365 * u - 132 * .048 * np.log(np.cosh(u / .048)))
        out = (.30 * noise(115, 670) + .08 * noise(2300, 10500)
               + .10 * np.sin(phase)) * burst
        out += .39 * noise(62, 215) * np.exp(-((u - .023) / .057) ** 2)
    elif name in ("steel", "signal"):
        accent = name == "steel"
        base = rng.uniform(390, 510) if accent else rng.uniform(188, 204)
        out = np.zeros_like(t)
        # Distinct inharmonic resonances of a struck plate.
        for i, ratio in enumerate((1, 1.43, 2.08, 3.34, 4.12, 5.48, 7.61, 9.29, 11.3)):
            hz = base * ratio * rng.uniform(.965, 1.035)
            out += np.sin(math.tau * hz * t + rng.uniform(-1, 1)) * (
                env(.00065 if accent else .014, (.16 if accent else .42) / (1 + i * .12))
                / (1 + .3 * i))
        out += (1.1 if accent else .26) * noise(1200, 10000) * env(.0003, .017)
    elif name == "step":
        out = .56 * noise(140, 840) * env(.0013, .021)
        out += .67 * chirp(83, 168, .014) * env(.001, .030)
        out += .13 * noise(1150, 8200) * np.exp(-((t - .042) / .017)**2)
    elif name == "impact":
        out = chirp(rng.uniform(61, 85), 145, .017) * env(.0011, .063)
        out += .61 * noise(85, 350) * env(.001, .065)
        out += .49 * noise(600, 8600) * env(.0006, .013)
    elif name == "shock":
        out = chirp(39, 106, .048) * env(.003, .185)
        out += .48 * noise(42, 190) * env(.002, .245)
        out += .29 * noise(240, 3900) * env(.003, .127)
        out += .1 * noise(1650, 14000) * env(.072, .18)
    elif name == "dust":
        out = .028 * noise(1300, 8800) * env(.013, .228)
        for _ in range(53):
            at = int(rng.uniform(.003, .76)**1.3 * SR)
            size = int(rng.uniform(.008, .054) * SR)
            u = t[:size]
            ping = np.sin(math.tau * rng.uniform(700, 6300) * u)
            chip = (ping + .48 * rng.standard_normal(size)) * np.exp(-u * 172)
            out[at:at + size] += chip * rng.uniform(.01, .26) * np.exp(-3 * t[at])
    else:
        breeze = .75 + .13 * np.sin(t * 2.45) + .12 * np.sin(4.16 * t)
        out = breeze * (.6 * noise(88, 390) + .16 * noise(338, 1710))
    out *= np.minimum(1., t / .0003) * np.clip((duration - t) / .027, 0, 1)
    return unit(out).astype("f4"), anchor


def reflections(dry, seed=19):
    """Short stone courtyard. Early returns and decorrelated diffuse tails, wet only."""
    if not dry.any():
        return np.zeros_like(dry)
    rng = np.random.default_rng(seed)
    t = np.arange(round(.94 * SR)) / SR
    wet = np.zeros_like(dry)
    n = 131072
    hop = n - len(t) + 1
    for channel in range(2):
        h = band(rng.standard_normal(len(t)), 190, 4800)
        h *= np.exp(-t * 7.5) * np.clip((t - .028) / .039, 0, 1)
        h *= .55 / np.sqrt(np.sum(h * h))
        for ms, gain in [(19, .34), (36, -.23), (58, .15), (87, .09)]:
            h[int((ms + rng.uniform(-4, 4)) * SR / 1000)] += gain
        transfer = np.fft.rfft(h, n=n)
        source = dry[:, channel] * .66 + dry[:, 1 - channel] * .34
        for i in range(0, len(source), hop):
            stop = min(i + n, len(source))
            block = np.fft.rfft(source[i:i+hop], n=n) * transfer
            wet[i:stop, channel] += np.fft.irfft(block, n)[:stop-i]
    return wet
