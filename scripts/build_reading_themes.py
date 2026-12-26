"""Build app/assets/reading-themes.css: the four reading themes (Bleu ciel, Papier creme, Vert sauge, Soiree douce).

The style sheets of the app contain many colours written for a dark background. This script reads them,
keeps only the colour declarations, and replaces each fixed colour with a token (ink, surface, blue text,
red background...). reading-themes-tokens.css gives each token its value for each theme.
Every rule keeps its specificity (:where) and its order, and applies only under html[data-read].
Run it again after changing study.css, interactive-board.css or welcome.css:
    python scripts/build_reading_themes.py
"""
import re, sys, colorsys
from pathlib import Path
A = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "app" / "assets"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else A / "reading-themes.css"
TOKENS = Path(__file__).resolve().parent / "reading-themes-tokens.css"
SOURCES = ["study.css", "interactive-board.css", "welcome/welcome.css"]
# Icons, portraits and pictures keep their own colours.
KEEP = re.compile(r"nav-ico|concept-icon|mindmap-node-icon|\.prof-|avatar-portrait|avatar-stage|avatar-aura|avatar-choice-icon|video-avatar|"
                  r"brand-mark|brand-orbit|orbit-|originkit-bg-canvas|pdfImage|::backdrop|::-webkit-slider|voice-mic")
OTHER = re.compile(r"\[data-theme=\"?(emerald|night|midnight|paper|day)\"?\]")
PROPS = re.compile(r"^(color|background(-.*)?|-webkit-background-clip|-webkit-text-fill-color|border(-(top|right|bottom|left|block|inline)(-(start|end))?)?(-color|-width|-style)?|"
                   r"outline(-color|-width|-style)?|box-shadow|text-shadow|fill|stroke|caret-color|accent-color|text-decoration(-color)?|scrollbar-color|column-rule.*)$")
LIT = re.compile(r"#[0-9a-fA-F]{8}\b|#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3,4}\b|rgba?\([^()]*\)|(?<![-\w])(?:white|black)(?![-\w])")

def parse(s):
    """-> list of (prelude, body) with body str (declarations) or list (nested), in order."""
    out, buf, i = [], "", 0
    while i < len(s):
        c = s[i]
        if c in "\"'":
            j = s.index(c, i + 1); buf += s[i:j + 1]; i = j + 1; continue
        if c == "(":
            d, j = 1, i + 1
            while d: d += (s[j] == "(") - (s[j] == ")"); j += 1
            buf += s[i:j]; i = j; continue
        if c == "{":
            d, j = 1, i + 1
            while d: d += (s[j] == "{") - (s[j] == "}"); j += 1
            out.append((buf.strip(), parse(s[i + 1:j - 1]))); buf = ""; i = j; continue
        if c == ";":
            out.append((None, buf.strip())); buf = ""; i += 1; continue
        buf += c; i += 1
    if buf.strip(): out.append((None, buf.strip()))
    return out

def rgba(x):
    x = x.lower()
    if x == "white": return 255, 255, 255, 1
    if x == "black": return 0, 0, 0, 1
    if x[0] == "#":
        h = x[1:]
        if len(h) < 6: h = "".join(c * 2 for c in h)
        return int(h[:2], 16), int(h[2:4], 16), int(h[4:6], 16), (int(h[6:8], 16) / 255 if len(h) == 8 else 1)
    n = re.findall(r"[\d.]+%?", x)
    v = [float(k.rstrip("%")) / (100 if k.endswith("%") else 1) for k in n]
    return v[0], v[1], v[2], (v[3] if len(v) > 3 else 1)

def lum(r, g, b):
    f = lambda c: c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4
    return .2126 * f(r / 255) + .7152 * f(g / 255) + .0722 * f(b / 255)

def hue(r, g, b):
    if max(r, g, b) - min(r, g, b) < 48: return None
    h = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)[0] * 360
    for top, name in ((18, "red"), (68, "amber"), (158, "green"), (187, "teal"), (228, "blue"), (290, "violet"), (345, "pink")):
        if h < top: return name
    return "red"

def bg(x):
    r, g, b, a = rgba(x); L, h = lum(r, g, b), hue(r, g, b)
    if a == 0: return x, "none"
    if h is None:
        if a < .35: return "var(--rd-veil)", "veil"
        if L > .5: return ("var(--rd-sheet)" if min(r, g, b) > 250 else "var(--rd-sheet-2)"), "sheet"
        if L > .12: return "var(--surface-raised)", "surface"
        return ("var(--rd-well)" if max(r, g, b) < 30 else "var(--surface-raised)"), "surface"
    if a < .5 or L < .07: return f"var(--rd-b-{h})", "tint"
    if L > .6 and min(r, g, b) > 170: return f"var(--rd-sb-{h})", "sheet"
    if L > .45 and h == "amber": return x, "bright"
    return f"var(--rd-s-{h})", "solid"

def text(x, kind):
    r, g, b, a = rgba(x); L, h = lum(r, g, b), hue(r, g, b)
    if a == 0: return x
    if kind == "bright": return x
    if kind == "solid": return "var(--rd-on-solid)"
    if h is None:
        if L > .55: return "var(--ink)" if a > .55 else "var(--muted)"
        if L > .1: return "var(--rd-sheet-muted)" if kind == "sheet" else "var(--muted)"
        return "var(--rd-sheet-ink)"
    return f"var(--rd-{'st' if L < .2 or kind == 'sheet' else 't'}-{h})"

def line(x):
    r, g, b, a = rgba(x); L, h = lum(r, g, b), hue(r, g, b)
    if a == 0: return x
    if h: return f"var(--rd-l-{h})"
    return "var(--rd-sheet-line)" if a == 1 and L > .4 else "var(--rd-line)"

def shadow(x):
    r, g, b, a = rgba(x); h = hue(r, g, b)
    if a == 0: return x
    if h: return f"var(--rd-g-{h})"
    return "var(--rd-hi)" if lum(r, g, b) > .5 else "var(--rd-shadow)"

def declarations(items, sheet_file):
    decls = [d for p, d in items if p is None and ":" in d]
    pairs = [(d.split(":", 1)[0].strip(), d.split(":", 1)[1].strip()) for d in decls]
    clip = any("background-clip" in p and "text" in v for p, v in pairs)
    kinds = [bg(m)[1] for p, v in pairs if p in ("background", "background-color", "background-image") for m in LIT.findall(v)]
    kind = next((k for k in ("bright", "solid", "sheet", "tint", "surface") if k in kinds), None)
    if any(p.startswith("background") and re.search(r"--(cta-grad|accent(-2|-3)?)\)", v) and "color-mix" not in v for p, v in pairs): kind = "solid"
    out = []
    for p, v in pairs:
        if p.startswith("--"):
            if not LIT.search(v): continue
            f = (lambda m: text(m[0], None)) if "bg" not in p and re.search(r"ink|text|good|bad|accent|muted|mint|soft|pink", p) else (lambda m: line(m[0])) if re.search(r"edge|line", p) else (lambda m: bg(m[0])[0])
        elif not PROPS.match(p): continue
        elif p in ("color", "fill", "stroke", "caret-color", "-webkit-text-fill-color"): f = lambda m: text(m[0], kind)
        elif p.startswith("background"):
            # a gradient that mixes solid and tinted stops becomes solid, so its text is readable from end to end
            f = (lambda m: text(m[0], None)) if clip else (lambda m: bg(m[0])[0].replace("--rd-b-", "--rd-s-") if kind == "solid" and rgba(m[0])[3] >= .5 else bg(m[0])[0])
        elif p == "text-shadow": out.append((p, "none" + (" !important" if "!important" in v else ""))); continue
        elif p == "box-shadow": f = lambda m: shadow(m[0])
        elif p == "accent-color": f = lambda m: "var(--accent)"
        else: f = lambda m: line(m[0])
        v = LIT.sub(f, v)
        if kind == "bright" and p == "color" and "var(" in v: v = "#1a1405" + (" !important" if "!important" in v else "")
        out.append((p, v))
    return out

def split_selectors(s):
    out, d, cur = [], 0, ""
    for c in s:
        d += (c in "([") - (c in ")]")
        if c == "," and d == 0: out.append(cur.strip()); cur = ""
        else: cur += c
    return out + [cur.strip()]

def scope(sel):
    if OTHER.search(re.sub(r":not\([^()]*\)|:is\([^()]*originkit[^()]*\)", "", sel)): return None
    if KEEP.search(sel): return None
    m = re.match(r"(html|:root)", sel)
    if m: return "html:where([data-read])" + sel[4:] if m[1] == "html" else "html:where([data-read])" + sel[5:]
    if re.match(r"\[data-theme", sel): return "html:where([data-read])" + sel
    return ":where(html[data-read]) " + sel

def emit(items, ind="", nested=False, name=""):
    out = []
    for p, body in items:
        if p is None: continue
        if p.startswith("@"):
            if p.startswith(("@media", "@supports", "@container")):
                inner = emit(body, ind + "  ", nested, name)
                if inner: out.append(f"{ind}{p} {{\n{inner}{ind}}}\n")
            continue
        sels = [re.sub(r"\s+", " ", s) for s in split_selectors(p)]
        if not nested:
            sels = [s for s in (scope(s) for s in sels) if s]
            if re.fullmatch(r":root(,\s*html\[data-theme=\"originkit\"\])?|html\[data-skin=\"aurora\"\]", re.sub(r"\s+", " ", p)): continue
        if not sels: continue
        ds = declarations(body, name)
        kids = emit([x for x in body if x[0] is not None], ind + "  ", True, name)
        if not ds and not kids: continue
        out.append(f"{ind}{', '.join(sels)} {{ {' '.join(f'{a}: {b};' for a, b in ds)}{chr(10) + kids + ind if kids else ' '}}}\n")
    return "".join(out)

def build():
    parts = ["/* GENERATED by scripts/build_reading_themes.py - do not edit. Change the tokens in scripts/reading-themes-tokens.css. */\n"]
    tokens = TOKENS.read_text(encoding="utf-8")
    head, tail = tokens.split("/* === AFTER GENERATED RULES === */")
    parts.append(head)
    for name in SOURCES:
        css = re.sub(r"/\*.*?\*/", "", (A / name).read_text(encoding="utf-8"), flags=re.S)
        parts.append(f"\n/* ---- from {name} ---- */\n" + emit(parse(css), name=name))
    parts.append("\n" + tail.strip() + "\n")
    return "".join(parts)

if __name__ == "__main__":
    css = build()
    OUT.write_text(css, encoding="utf-8", newline="\n")
    print(OUT, len(css), "bytes", css.count("{"), "blocks")
