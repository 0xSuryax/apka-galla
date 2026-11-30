"""Generate the app's Lottie animations (bodymovin JSON v5) from code.

    python3 scripts/make_lottie.py   -> src/lottie/*.json

Hand-built so the animations are original, tiny (a few KB) and on-brand:
  wave.json   listening waveform (7 bars, neon on black pill)
  idle.json   resting waveform for the dock
  think.json  three brutalist blocks hopping (thinking)
  check.json  science-blue stamp + neon burst + check draw (saved)
"""
import json
import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src" / "lottie"
INK = [0.067, 0.067, 0.067, 1]
BLUE = [0, 0.255, 0.792, 1]          # #0041CA
NEON = [0.784, 1, 0.18, 1]           # #C8FF2E
PAPER = [1, 0.992, 0.941, 1]         # #FFFDF0
EASE_I = {"x": [0.45], "y": [1]}
EASE_O = {"x": [0.55], "y": [0]}


def kf(frames):
    """frames: [(t, value_list)] -> animated property with smooth easing."""
    out = []
    for i, (t, v) in enumerate(frames):
        k = {"t": t, "s": v}
        if i < len(frames) - 1:
            n = len(v)
            k["i"] = {"x": [0.45] * n, "y": [1] * n}
            k["o"] = {"x": [0.55] * n, "y": [0] * n}
        out.append(k)
    return {"a": 1, "k": out}


def static(v):
    return {"a": 0, "k": v}


def tr(p=(0, 0), s=(100, 100), r=0, o=100):
    return {"ty": "tr", "p": static(list(p)), "a": static([0, 0]), "s": static(list(s)), "r": static(r),
            "o": static(o), "sk": static(0), "sa": static(0)}


def rect(w, h, r, fill=None, stroke=None, sw=0, size=None):
    it = [{"ty": "rc", "d": 1, "s": size or static([w, h]), "p": static([0, 0]), "r": static(r)}]
    if fill:
        it.append({"ty": "fl", "c": static(fill), "o": static(100), "r": 1})
    if stroke:
        it.append({"ty": "st", "c": static(stroke), "o": static(100), "w": static(sw), "lc": 2, "lj": 2})
    it.append(tr())
    return {"ty": "gr", "it": it}


def ellipse(d, fill=None, stroke=None, sw=0):
    it = [{"ty": "el", "d": 1, "s": static([d, d]), "p": static([0, 0])}]
    if fill:
        it.append({"ty": "fl", "c": static(fill), "o": static(100), "r": 1})
    if stroke:
        it.append({"ty": "st", "c": static(stroke), "o": static(100), "w": static(sw), "lc": 2, "lj": 2})
    it.append(tr())
    return {"ty": "gr", "it": it}


def layer(ind, name, shapes, p, s=None, o=None, r=None, op=60):
    return {"ddd": 0, "ind": ind, "ty": 4, "nm": name, "sr": 1, "ao": 0, "ip": 0, "op": op, "st": 0, "bm": 0,
            "ks": {"o": o or static(100), "r": r or static(0), "p": p if isinstance(p, dict) else static(list(p) + [0]),
                   "a": static([0, 0, 0]), "s": s or static([100, 100, 100])},
            "shapes": shapes}


def comp(name, w, h, layers, op=60, fr=60):
    # Lottie draws the first layer on top; callers list back-to-front, so reverse.
    layers = list(reversed(layers))
    for i, l in enumerate(layers, 1):
        l["ind"] = i
        l["op"] = op
    return {"v": "5.7.4", "fr": fr, "ip": 0, "op": op, "w": w, "h": h, "nm": name, "ddd": 0, "assets": [], "layers": layers}


def bars(name, color, n, w, h, bar_w, gap, lo, hi, op, phase_step, pill=None):
    layers = []
    if pill:
        layers.append(layer(0, "pill", [rect(w - 4, h - 4, (h - 4) / 2, fill=pill, stroke=INK, sw=3)], (w / 2, h / 2)))
    total = n * bar_w + (n - 1) * gap
    x0 = (w - total) / 2 + bar_w / 2
    for i in range(n):
        frames = []
        steps = 4
        for k in range(steps + 1):
            t = round(op * k / steps)
            amp = (math.sin((k / steps) * 2 * math.pi + i * phase_step) + 1) / 2
            frames.append((t, [100, lo + (hi - lo) * amp, 100]))
        frames[-1] = (op, frames[0][1])
        layers.append(layer(0, f"bar{i}", [rect(bar_w, h * 0.62, bar_w / 2, fill=color)], (x0 + i * (bar_w + gap), h / 2),
                            s=kf(frames)))
    return comp(name, w, h, layers, op=op)


def think():
    w, h, op = 120, 60, 54
    layers = []
    colors = [BLUE, NEON, INK]
    for i, c in enumerate(colors):
        x = 30 + i * 30
        d = i * 8
        pos = kf([(0, [x, 36, 0]), (8 + d, [x, 36, 0]), (18 + d, [x, 16, 0]), (28 + d, [x, 36, 0]), (op, [x, 36, 0])])
        rot = kf([(0, [0]), (8 + d, [0]), (28 + d, [90]), (op, [90])])
        layers.append(layer(0, f"block{i}", [rect(18, 18, 4, fill=c, stroke=INK, sw=3)], pos, r=rot))
    return comp("think", w, h, layers, op=op)


def check():
    w = h = 120
    op = 50
    burst = layer(0, "burst", [ellipse(70, stroke=NEON, sw=8)], (60, 60),
                  s=kf([(4, [60, 60, 100]), (26, [150, 150, 100])]), o=kf([(4, [100]), (26, [0])]))
    shadow = layer(0, "shadow", [ellipse(70, fill=INK)], (65, 65),
                   s=kf([(0, [0, 0, 100]), (12, [112, 112, 100]), (20, [100, 100, 100])]))
    stamp = layer(0, "stamp", [ellipse(70, fill=BLUE, stroke=INK, sw=4)], (60, 60),
                  s=kf([(0, [0, 0, 100]), (12, [112, 112, 100]), (20, [100, 100, 100])]))
    path = {"ty": "gr", "it": [
        {"ty": "sh", "ks": static({"i": [[0, 0]] * 3, "o": [[0, 0]] * 3, "v": [[-15, 1], [-4, 12], [16, -11]], "c": False})},
        {"ty": "st", "c": static(PAPER), "o": static(100), "w": static(8), "lc": 2, "lj": 2},
        {"ty": "tm", "s": static(0), "e": kf([(14, [0]), (30, [100])]), "o": static(0), "m": 1},
        tr()]}
    tick = layer(0, "tick", [path], (60, 60))
    return comp("check", w, h, [burst, shadow, stamp, tick], op=op)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    files = {
        "wave.json": bars("wave", NEON, 9, 150, 56, 7, 6, 18, 100, 36, 0.9, pill=INK),
        "idle.json": bars("idle", INK, 14, 120, 40, 3.5, 4, 25, 70, 120, 0.55),
        "think.json": think(),
        "check.json": check(),
    }
    for name, data in files.items():
        (OUT / name).write_text(json.dumps(data, separators=(",", ":")))
        print(name, len(json.dumps(data)), "bytes")


if __name__ == "__main__":
    main()
