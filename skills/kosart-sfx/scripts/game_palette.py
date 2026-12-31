"""Dry source generators and reusable event recipes for interactive sound."""
import math

import numpy as np

from foley import NAMES, SR, band, foley, unit

SOURCES = NAMES + ("mail", "scrape", "fabric", "heel", "grit", "whip", "ember", "tick")


def source(name, seed):
    """Mono sample and perceptual anchor, in seconds."""
    if name in NAMES:
        return foley(name, seed)
    rng = np.random.default_rng(seed)
    times = {"mail": .48, "scrape": .91, "fabric": .51, "heel": .23,
             "grit": .36, "whip": .48, "ember": 1.23, "tick": .11}
    t = np.arange(round(SR*times[name]))/SR
    u = rng.uniform
    anchor = 0.

    def noise(lo, hi):
        a = band(rng.normal(size=len(t)), lo, hi)
        return a / max(1.e-8, np.std(a))

    def env(at, decay, attack=.0008):
        x = np.maximum(t-at, 0)
        return (1 - np.exp(-x / attack)) * np.exp(-x / decay)

    if name == "mail":
        # A small articulated clatter with non-harmonic modes and delayed contacts.
        data = np.zeros_like(t)
        for i in range(5):
            at = i*u(.011, .037)
            weight = 1/(1 + i*.78)
            base = u(400, 920)
            click = .42 * noise(2100, 10900) * env(at, .005)
            for ratio in (1, 1.7, 2.18, 3.86, 6.25, 8.6):
                mode = np.sin(math.tau*base*ratio*t + u(-3, 3))
                click += .26*mode*env(at, u(.023, .098)/(1+ratio*.16))/ratio**.24
            data += weight*click
    elif name == "scrape":
        anchor = .51
        length = u(.43, .54)
        arc = np.sin(np.pi*np.clip(t/length, 0, 1))**.62
        teeth = .54 + .35*unit(noise(17, 78)) + .23*unit(noise(90, 270))
        data = (noise(710, 4600)*.32 + noise(2700, 11500)*.17) * arc * teeth
        for ratio in (1., 1.54, 2.17, 3.7):
            f = ratio*u(520, 800)
            phase = math.tau*f*(t + .34*t*t - .18*t**3)
            data += .12*np.sin(phase)*(arc*teeth+env(anchor, .061))/ratio**.6
        data += noise(1800, 8800)*.19*env(anchor,.014)
    elif name == "fabric":
        anchor = .19
        data = np.zeros_like(t)
        for at, level in [(.076,.42), (.19,1.), (.30,.38)]:
            puff = np.exp(-((t-at)/u(.022, .070))**2)
            paper = noise(u(120, 360), u(640, 1100)) + .25*noise(900, 4600)
            data += paper*puff*level*(.72+.28*unit(noise(35,120)))
    elif name == "heel":
        base = u(74, 99)
        at = u(.019, .047)
        data = .57*np.sin(math.tau*(base*t+1.31*(1.-np.exp(-t/.009))))*env(0.,.029)
        data += .61*noise(420, 2250)*env(.001, .008)
        data += .38*noise(177, 1040)*env(at, u(.011,.027))
        data += .09*noise(2300, 10400)*env(at+.004,.012)
    elif name == "grit":
        data = .16*noise(180, 1760)*env(0.,.041)
        scratch = noise(1300,8500)
        for at in np.sort(rng.exponential(.05, 35)):
            data += u(.10,.39)*scratch*env(at, u(.0012,.008), .0003)*np.exp(-at*10)
    elif name == "whip":
        anchor = .145
        x = t-anchor
        f = u(1300, 1900)
        phase = math.tau*f*(x - .011*np.log(np.cosh(x/.027)))
        data = (.27*np.sin(phase)+.45*noise(630, 5200))*np.exp(-np.abs(x)/.028)
        data += .31*noise(180, 1050)*np.exp(-(x/.047)**2)
    elif name == "ember":
        data = (.38*noise(54, 280)+.09*noise(300, 2480))*env(0.,.25,.014)
        fizz = noise(1400, 10700)
        for at in rng.exponential(.31, 48):
            data += u(.03,.18)*fizz*env(at,u(.001,.009),.0001)*np.exp(-at*2.4)
    elif name == "tick":
        data = .26*noise(1060, 7600)*env(0., .004)
        data += np.sin(math.tau*u(770, 970)*t)*.3*env(.001,.011)
        data += np.sin(math.tau*u(230, 390)*t)*.3*env(.003,.009)
    return unit(data).astype("f4"), anchor


def layer(src, db=0, rate=1., delay_ms=0., pan=0.):
    return {"src": src, "db": db, "rate": rate, "delay_ms": delay_ms, "pan": pan}


def event(title, trigger, lead, peak, *layers):
    return dict(title=title, trigger=trigger, lead_ms=lead, peak_db=peak, layers=list(layers))


PRESETS = {
    "SwordSwing": event("검 휘두르기", "AnimNotify", 145, -7,
        layer("aircut", 0, [.94,1.19]), layer("whip", -9, [.81,1.23], 7),
        layer("fabric", -12, [1.04,1.39], -65)),
    "Greatsword": event("대검 강공격", "AnimNotify", 210, -6,
        layer("aircut", 0, [.60,.78]), layer("aircut", -7,[.86,1.08], 32),
        layer("whip", -10, [.58,.84], 3), layer("mail", -15, [.78,.92], -147)),
    "Draw": event("발도", "AnimNotify", 510, -9,
        layer("scrape", -1, [1.08,1.29]), layer("mail", -6, [.84,1.12], -464),
        layer("steel", -10, [1.1,1.35])),
    "Sheathe": event("납도", "AnimNotify", 375, -10,
        layer("scrape", -7, [1.45,1.68], -35), layer("heel", 0, [.83,1.]),
        layer("mail", -6, [.58,.83], 6)),
    "ArmorHit": event("갑옷 명중", "Hit", 0, -5,
        layer("impact", 0, [.83,1.09]), layer("steel", -7, [.61,.9], 2),
        layer("mail",-9, [.6,1.13], 11), layer("grit",-19, [1.,1.23], 15)),
    "Hurt": event("플레이어 피격", "Damage", 0, -6,
        layer("impact", 0, [.65,.82]), layer("heel", -5, [.54,.66], 3),
        layer("fabric", -7, [.95,1.19], 21)),
    "Parry": event("패링 성공", "Parry", 0, -4.5,
        layer("steel", 0, [1.05,1.3]), layer("impact", -4, [.75,.94], 3),
        layer("mail", -8, [1.,1.43], 8), layer("signal", -11, [1.49,1.81], 4)),
    "StoneStep": event("돌바닥 발걸음", "AnimNotify", 0, -12,
        layer("heel", 0, [.93,1.21]), layer("step", -5, [.88,1.07], 7),
        layer("grit", -13, [.87,1.21], 19)),
    "ArmoredStep": event("중갑 발걸음", "AnimNotify", 0, -10,
        layer("heel", 0, [.64,.81]), layer("impact", -7, [.65,.85], 2),
        layer("mail", -6, [.66,.92], 12), layer("grit", -10, [.9,1.21], 28)),
    "Dodge": event("구르기", "AnimNotify", 80, -9,
        layer("fabric", 0, [.56,.71]), layer("impact", -5, [.87,1.], 105),
        layer("mail", -9, [.62,.79], 142), layer("grit", -7, [.77,.94], 234)),
    "Land": event("착지", "Landed", 0, -7,
        layer("impact", 0, [.72,.91]), layer("heel", -4, [.59,.84], 4),
        layer("grit", -6, [.62,.93], 18), layer("dust", -14, [.74,1.3], 56)),
    "Shockwave": event("지면 충격파", "GameplayEvent", 0, -5,
        layer("shock", 0, [.81,1.08]), layer("impact", -2, [.72,.93], 2),
        layer("dust", -9, [.69,.95], 50), layer("grit", -8, [.49,.87], 20)),
    "FireBurst": event("화염 폭발", "GameplayEvent", 0, -6,
        layer("ember", 0, [.72,1.07]), layer("shock", -3, [1.15,1.56]),
        layer("ember", -5, [.66,.93], 102)),
    "UISelect": event("메뉴 선택", "UI", 0, -15,
        layer("tick", 0, [.96,1.08]), layer("heel", -16, [1.6,1.93])),
    "WindLoop": dict(event("바람 루프", "Ambience", 0, -17,
        layer("wind", 0, [.85,.99], pan=-.7), layer("wind", 0, [1.,1.15], pan=.7)),
        channels=2, loop=True, variants=1)
}
