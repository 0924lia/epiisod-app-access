"""Generate the V3 crest Lottie from the prototype's own SVGs and CSS timings.

    python3 tools/gen_v3_lottie.py   -> writes lottie/v3-crest.json and lottie/v3-shimmer.json

Canvas 126x126 at 60 fps with a transparent background: the 124x124 crest
fills 98% of it (1 px on every side), so the app controls the size with its
own view. The warm glow is fitted inside the frame so it never gets cut off.

Markers (play these from the app; text, countdown and the 5 s hold stay native):
  connect  0-90    outline traces round the quatrefoil, glow builds with it
  unlock   90-234  metal rises from the bottom, one light sweep, glow eases down
  relock   234-270 everything cools back to the tone-on-tone crest

The outline is a filled shape, not a stroke, so it is revealed by a matte:
a very thick circle stroke whose trim grows clockwise from 12 o'clock,
which is what the CSS conic-gradient mask does.
"""
import json, math, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
OUT = os.path.join(ROOT, "lottie", "v3-crest.json")

FR, W, H = 60, 126, 126
PAD = 1                         # crest offset inside the canvas (124 / 126 = 98%)
CX = CY = PAD + 62              # crest centre
OP = 271

# timeline (frames)
CONNECT_END = 90                # data-connect="1500"
TRACE_END = 84                  # trace 1.4 s
U = CONNECT_END                 # unlock starts
UNLOCK_END = U + 144            # halo finishes easing down at +2.4 s
RELOCK_END = UNLOCK_END + 36    # 0.6 s cool-down

# easings from index.html
TRACE_EASE = (.45, 0, .3, 1)
SOFT = (.4, 0, .2, 1)           # --ease-soft
METAL_EASE = (.3, 0, .2, 1)
SHEEN_EASE = (.45, 0, .25, 1)
IN_OUT = (.42, 0, .58, 1)       # ease-in-out
LINEAR = (0, 0, 1, 1)


# ---------- SVG path -> Lottie bezier ----------
def parse_path(d):
    toks = re.findall(r"[MCLHVZmclhvz]|-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?", d)
    subs, cur, i, cmd = [], None, 0, None
    pos = (0.0, 0.0)

    def num():
        nonlocal i
        v = float(toks[i]); i += 1
        return v

    while i < len(toks):
        t = toks[i]
        if t.isalpha():
            cmd = t; i += 1
            if cmd in "Zz":
                if cur:
                    close(cur); subs.append(cur); pos = cur["v"][0]; cur = None
                continue
        if cmd == "M":
            if cur: subs.append(cur)
            pos = (num(), num())
            cur = {"v": [pos], "i": [(0, 0)], "o": [(0, 0)], "c": False}
            cmd = "L"           # extra pairs after M are line-tos
        elif cmd == "L":
            pos = (num(), num()); add(cur, pos)
        elif cmd == "H":
            pos = (num(), pos[1]); add(cur, pos)
        elif cmd == "V":
            pos = (pos[0], num()); add(cur, pos)
        elif cmd == "C":
            c1 = (num(), num()); c2 = (num(), num()); p = (num(), num())
            p0 = cur["v"][-1]
            cur["o"][-1] = (c1[0] - p0[0], c1[1] - p0[1])
            add(cur, p, (c2[0] - p[0], c2[1] - p[1]))
            pos = p
        else:
            raise ValueError("unsupported path command " + cmd)
    if cur: subs.append(cur)
    return subs


def add(cur, p, it=(0, 0)):
    cur["v"].append(p); cur["i"].append(it); cur["o"].append((0, 0))


def close(cur):
    v = cur["v"]
    if len(v) > 1 and math.dist(v[0], v[-1]) < 1e-3:
        cur["i"][0] = cur["i"][-1]
        for k in "vio": cur[k].pop()
    cur["c"] = True


def svg_paths(name):
    """[(subpaths, attrs)] for every <path> in an asset."""
    s = open(os.path.join(ASSETS, name)).read()
    out = []
    for tag in re.findall(r"<path\b[^>]*>", s):
        d = re.search(r'\sd="([^"]*)"', tag).group(1)
        attrs = dict(re.findall(r'\s([\w-]+)="([^"]*)"', tag))
        out.append((parse_path(d), attrs))
    return out


def sh(sub, name="Path"):
    r = lambda pts: [[round(x, 4), round(y, 4)] for x, y in pts]
    return {"ty": "sh", "nm": name, "d": 1,
            "ks": {"a": 0, "k": {"c": sub["c"], "v": r(sub["v"]), "i": r(sub["i"]), "o": r(sub["o"])}}}


# ---------- small builders ----------
def st(v): return {"a": 0, "k": v}


def kf(keys, dims=1):
    """keys: [(frame, value, ease or 'hold')] -> animated property."""
    out = []
    for n, (t, v, e) in enumerate(keys):
        k = {"t": t, "s": v if isinstance(v, list) else [v]}
        if n < len(keys) - 1:
            if e == "hold":
                k["h"] = 1
            else:
                k["o"] = {"x": [e[0]] * dims, "y": [e[1]] * dims}
                k["i"] = {"x": [e[2]] * dims, "y": [e[3]] * dims}
        out.append(k)
    return {"a": 1, "k": out}


def hexrgb(h):
    h = h.lstrip("#"); return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def tr(p=(0, 0)):
    return {"ty": "tr", "p": st(list(p)), "a": st([0, 0]), "s": st([100, 100]),
            "r": st(0), "o": st(100), "sk": st(0), "sa": st(0)}


def fill(rgb, o=100): return {"ty": "fl", "nm": "Fill", "c": st(rgb + [1]), "o": st(o), "r": 1}


def grad(t, s, e, stops, alphas, hl=None):
    """stops: [(offset, rgb)], alphas: [(offset, a)]"""
    k = [x for off, rgb in stops for x in [off] + rgb] + [x for off, a in alphas for x in (off, a)]
    g = {"ty": "gf", "nm": "Gradient", "o": st(100), "r": 1, "t": t,
         "s": st(list(s)), "e": st(list(e)), "g": {"p": len(stops), "k": st(k)}}
    if t == 2: g.update({"h": st(0), "a": st(0)})
    return g


def group(name, items, p=(0, 0)):
    return {"ty": "gr", "nm": name, "it": items + [tr(p)]}


def layer(ind, name, shapes, o=None, p=None, td=False, tt=0):
    ks = {"o": o or st(100), "r": st(0), "a": st([0, 0, 0]), "s": st([100, 100, 100]),
          "p": p or st([0, 0, 0])}
    L = {"ddd": 0, "ind": ind, "ty": 4, "nm": name, "sr": 1, "ks": ks, "ao": 0,
         "shapes": shapes, "ip": 0, "op": OP, "st": 0, "bm": 0}
    if td: L["td"] = 1
    if tt: L["tt"] = tt
    return L


def crest_group(name, asset, paint):
    """All paths of one crest SVG, placed at the crest offset, with one paint."""
    items = []
    for subs, attrs in svg_paths(asset):
        items += [sh(s) for s in subs]
    stroke = None
    for _, attrs in svg_paths(asset):
        if attrs.get("stroke", "none") != "none":
            stroke = {"ty": "st", "nm": "Hairline", "c": st(hexrgb(attrs["stroke"]) + [1]), "o": st(100),
                      "w": st(float(attrs.get("stroke-width", 1))), "lc": 2, "lj": 1, "ml": 10}
            break
    items.append(paint)
    if stroke: items.append(stroke)
    return group(name, items, (PAD, PAD))


# gold gradient from v3u-logo.svg / v3c-logo.svg (same stops, gradientUnits=userSpaceOnUse)
GOLD = [(0, hexrgb("#896D42")), (.326644, hexrgb("#D0A77F")), (.535043, hexrgb("#F8F5EF")),
        (.734979, hexrgb("#D0A77F")), (1, hexrgb("#896D42"))]
gold = lambda: grad(1, (9, 26.5), (120, 102), GOLD, [(0, 1), (1, 1)])

# ---------- layers (top first) ----------
layers = []
ind = iter(range(1, 100))

# 3 — light sweep, matted to the crest
band_w = 372                                            # background-size 300% of 124
a = math.radians(115)
dx, dy = math.sin(a), -math.cos(a)
L = abs(band_w * dx) + abs(124 * dy)
c = (band_w / 2, 62)
s0 = (PAD + c[0] - dx * L / 2, PAD + c[1] - dy * L / 2)
e0 = (PAD + c[0] + dx * L / 2, PAD + c[1] + dy * L / 2)
cream = hexrgb("#FFF8EB")
sheen_band = group("Band", [
    {"ty": "rc", "nm": "Rect", "d": 1, "p": st([PAD + band_w / 2, PAD + 62]), "s": st([band_w, 124]), "r": st(0)},
    grad(1, s0, e0, [(.42, cream), (.5, cream), (.58, cream)], [(.42, 0), (.5, .9), (.58, 0)])])
S0, S1 = U + 36, U + 84                                  # .6 s delay, .8 s long
sheen_o = kf([(S0, 0, SHEEN_EASE), (S0 + 7.2, 100, SHEEN_EASE), (S1 - 7.2, 100, SHEEN_EASE), (S1, 0, None)])
sheen_p = {"s": True, "x": kf([(S0, -248, SHEEN_EASE), (S1, 0, None)]), "y": st(0)}
layers.append(layer(next(ind), "Sheen matte", [crest_group("Crest", "v3u-logo.svg", fill([1, 1, 1]))], td=True))
layers.append(layer(next(ind), "Sheen", [sheen_band], o=sheen_o, p=sheen_p, tt=1))

# 2 — metal rises from the bottom through a soft-edged matte
mh = 124 * 2.2                                           # mask-size 100% 220%
metal_matte = group("Rising edge", [
    {"ty": "rc", "nm": "Rect", "d": 1, "p": st([PAD + 62, PAD + mh / 2]), "s": st([124, mh]), "r": st(0)},
    grad(1, (0, PAD + mh * .45), (0, PAD + mh * .55), [(0, [1, 1, 1]), (1, [1, 1, 1])], [(0, 0), (1, 1)])])
metal_p = {"s": True, "x": st(0), "y": kf([(U, 0, METAL_EASE), (U + 36, 124 - mh, None)])}
metal_o = kf([(U - 1, 0, "hold"), (U, 100, "hold"), (UNLOCK_END, 100, SOFT), (RELOCK_END, 0, None)])
layers.append(layer(next(ind), "Metal matte", [metal_matte], p=metal_p, td=True))
layers.append(layer(next(ind), "Metal", [crest_group("Crest", "v3u-logo.svg", gold())], o=metal_o, tt=1))


# 1 — outline trace + comet head, revealed by a trimmed thick circle
def sweep(name, width_deg=None, opacity=100):
    """Thick circle stroke from 12 o'clock, clockwise, like conic-gradient(from 0deg)."""
    items = [{"ty": "el", "nm": "Circle", "d": 1, "p": st([CX, CY]), "s": st([92, 92])},
             {"ty": "st", "nm": "Stroke", "c": st([1, 1, 1, 1]), "o": st(opacity), "w": st(94),
              "lc": 1, "lj": 1, "ml": 4}]
    if width_deg is None:                                # growing trace: 0 -> 360 deg
        items.append({"ty": "tm", "nm": "Trim", "s": st(0), "o": st(0), "m": 1,
                      "e": kf([(0, 0, TRACE_EASE), (TRACE_END, 100, None)])})
    else:                                                # fixed window that rides just behind the tip
        off0 = -2 - width_deg
        items.append({"ty": "tm", "nm": "Trim", "s": st(0), "e": st(width_deg / 360 * 100), "m": 1,
                      "o": kf([(0, off0, TRACE_EASE), (TRACE_END, off0 + 360, None)])})
    return group(name, items)


fade_in = lambda: [(0, 0, SOFT), (36, 100, "hold")]
head_o = kf(fade_in() + [(U, 100, SOFT), (U + 36, 0, None)])
trace_o = kf(fade_in() + [(UNLOCK_END, 100, SOFT), (RELOCK_END, 0, None)])
# soft tail: stacked windows ending at the tip build up to ~0.9 alpha, like the CSS head mask
layers.append(layer(next(ind), "Head matte",
                    [sweep(f"Tail {w}", w, 45) for w in (26, 18, 10, 4)], td=True))
layers.append(layer(next(ind), "Head", [crest_group("Outline light", "v3-outline-light.svg",
                                                    fill(hexrgb("#F8F5EF")))], o=head_o, tt=1))
layers.append(layer(next(ind), "Trace matte", [sweep("Sweep")], td=True))
layers.append(layer(next(ind), "Trace", [crest_group("Outline", "v3-outline.svg", fill(hexrgb("#896D42")))],
                    o=trace_o, tt=1))

# warm gold at 40% builds with the trace
warm_o = kf([(0, 0, TRACE_EASE), (TRACE_END, 40, "hold"), (UNLOCK_END, 40, SOFT), (RELOCK_END, 0, None)])
layers.append(layer(next(ind), "Warm", [crest_group("Crest", "v3c-logo.svg", gold())], o=warm_o))

# resting crest: #B6945F at 28%, always on
layers.append(layer(next(ind), "Crest", [crest_group("Crest", "v3-logo.svg", fill(hexrgb("#B6945F")))],
                    o=st(28)))

# glow: same colours and stops as the CSS radial-gradient, scaled so its last stop (66%)
# lands on the frame edge; in the prototype it spread 34 px past the crest.
R = (W / 2) / .66
halo = group("Glow", [
    {"ty": "el", "nm": "Disc", "d": 1, "p": st([CX, CY]), "s": st([W, H])},
    grad(2, (CX, CY), (CX + R, CY),
         [(0, hexrgb("#DEBA8C")), (.4, hexrgb("#B6945F")), (.66, hexrgb("#B6945F"))],
         [(0, .14), (.4, .05), (.66, 0)])])
halo_o = kf([(0, 0, TRACE_EASE), (TRACE_END, 100, "hold"), (U + 24, 100, IN_OUT),
             (UNLOCK_END, 30, SOFT), (RELOCK_END, 0, None)])
layers.append(layer(next(ind), "Glow", [halo], o=halo_o))

data = {"v": "5.12.2", "fr": FR, "ip": 0, "op": OP, "w": W, "h": H, "nm": "EPIISOD V3 crest",
        "ddd": 0, "assets": [], "layers": layers,
        "markers": [{"tm": 0, "cm": "connect", "dr": CONNECT_END},
                    {"tm": U, "cm": "unlock", "dr": UNLOCK_END - U},
                    {"tm": UNLOCK_END, "cm": "relock", "dr": RELOCK_END - UNLOCK_END}]}

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w") as f:
    json.dump(data, f, separators=(",", ":"))
print(f"wrote {os.path.relpath(OUT, ROOT)}  {os.path.getsize(OUT) / 1024:.1f} KB, {len(layers)} layers")


# ---------- the same timeline as three separate files, each starting at frame 0 ----------
def shift(node, d):
    if isinstance(node, dict):
        k = node.get("k")
        if isinstance(k, list) and k and isinstance(k[0], dict) and "t" in k[0]:
            for key in k: key["t"] = round(key["t"] - d, 3)
        for v in node.values(): shift(v, d)
    elif isinstance(node, list):
        for v in node: shift(v, d)


def part(name, start, end, label):
    """Frames start..end of the full file; the last frame is the end state, so players stop on it."""
    p = json.loads(json.dumps(data))
    shift(p["layers"], start)
    n = end - start + 1
    for L_ in p["layers"]: L_.update({"ip": 0, "op": n, "st": 0})
    p.update({"op": n, "nm": f"EPIISOD V3 crest {label}", "markers": []})
    path = os.path.join(ROOT, "lottie", name)
    with open(path, "w") as f:
        json.dump(p, f, separators=(",", ":"))
    print(f"wrote {os.path.relpath(path, ROOT)}  {os.path.getsize(path) / 1024:.1f} KB, {n} frames ({(n - 1) / FR:.2f} s)")


# locked (default) state: the resting crest only, as one still frame. Same canvas as the others,
# and the same picture as frame 0 of connect and the last frame of relock.
locked = json.loads(json.dumps(data))
locked["layers"] = [L_ for L_ in locked["layers"] if L_["nm"] == "Crest"]
for L_ in locked["layers"]: L_.update({"ind": 1, "ip": 0, "op": 1, "st": 0})
locked.update({"op": 1, "nm": "EPIISOD V3 crest locked", "markers": []})
with open(os.path.join(ROOT, "lottie", "v3-locked.json"), "w") as f:
    json.dump(locked, f, separators=(",", ":"))
print(f"wrote lottie/v3-locked.json  {os.path.getsize(os.path.join(ROOT, 'lottie', 'v3-locked.json')) / 1024:.1f} KB, 1 frame")

part("v3-connect.json", 0, CONNECT_END, "connect")
part("v3-unlocked.json", U, UNLOCK_END, "unlocked")
part("v3-relock.json", UNLOCK_END, RELOCK_END, "relock")

# ---------- shimmer only: the full-colour crest with the same light sweep, on a loop ----------
# Same 126x126 frame as the other files. One 0.8 s sweep, then a 1.2 s rest: 2 s per loop.
SH_OP = 120
off = st([0, 0, 0])
sweep_o = kf([(0, 0, SHEEN_EASE), (7.2, 100, SHEEN_EASE), (40.8, 100, SHEEN_EASE), (48, 0, None)])
sweep_p = {"s": True, "x": kf([(0, -248, SHEEN_EASE), (48, 0, None)]), "y": st(0)}
shimmer_layers = [
    layer(1, "Sheen matte", [crest_group("Crest", "v3u-logo.svg", fill([1, 1, 1]))], p=off, td=True),
    layer(2, "Sheen", [sheen_band], o=sweep_o, p=sweep_p, tt=1),
    layer(3, "Crest", [crest_group("Crest", "v3u-logo.svg", gold())], p=off),
]
for L_ in shimmer_layers: L_["op"] = SH_OP
shimmer = {"v": "5.12.2", "fr": FR, "ip": 0, "op": SH_OP, "w": W, "h": H, "nm": "EPIISOD V3 crest shimmer",
           "ddd": 0, "assets": [], "layers": shimmer_layers,
           "markers": [{"tm": 0, "cm": "shimmer", "dr": 48}]}
OUT2 = os.path.join(ROOT, "lottie", "v3-shimmer.json")
with open(OUT2, "w") as f:
    json.dump(shimmer, f, separators=(",", ":"))
print(f"wrote {os.path.relpath(OUT2, ROOT)}  {os.path.getsize(OUT2) / 1024:.1f} KB")
