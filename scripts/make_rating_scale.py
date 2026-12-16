"""Draw restaurants/static/restaurants/rating-scale.svg, the rating scale on the About page.

0 at the top, 5 at the bottom, a star for each step from 1 to 5 that grows and
gets fancier as the rating goes up.

Run: python scripts/make_rating_scale.py restaurants/static/restaurants/rating-scale.svg
"""
import math, sys

STEP = 108                     # px per rating point: every step is the same length
TOP = 40
BAR_X = 100
Y = {n: TOP + n * STEP for n in range(6)}
W, H = 450, Y[5] + 62
FONT = 'system-ui, -apple-system, &quot;Segoe UI&quot;, Roboto, sans-serif'
BAND = {"bad": "#dc2626", "ok": "#facc15", "great": "#22c55e"}
TEXT = {"bad": "#b91c1c", "ok": "#a16207", "great": "#15803d"}
INK = "#44403c"


def pts(cx, cy, R, r, rot=0):
    out = []
    for i in range(10):
        rad = R if i % 2 == 0 else r
        a = -math.pi / 2 + i * math.pi / 5 + rot
        out.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    return out


def poly(points, **attrs):
    a = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in attrs.items())
    return f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in points)}" {a}/>'


def faceted_star(cx, cy, R, light, dark, edge, ratio=0.45, stroke=2):
    """A bevelled star: each arm is split into a light and a dark half."""
    p = pts(cx, cy, R, R * ratio)
    out = []
    for i in range(10):
        tri = [(cx, cy), p[i], p[(i + 1) % 10]]
        out.append(poly(tri, fill=light if i % 2 == 0 else dark))
    out.append(poly(p, fill="none", stroke=edge, stroke_width=stroke, stroke_linejoin="round"))
    return "\n".join(out)


def leaf(x, y, angle, length, width, fill, edge):
    """A laurel leaf with a rounded base and a pointed tip, the tip at ``angle``."""
    L, w = length / 2, width / 2
    d = (f"M{L:.1f},0 C{L / 3:.1f},{-w * 1.1:.1f} {-L:.1f},{-w:.1f} {-L:.1f},0 "
         f"C{-L:.1f},{w:.1f} {L / 3:.1f},{w * 1.1:.1f} {L:.1f},0 Z")
    return (f'<path d="{d}" fill="{fill}" stroke="{edge}" stroke-width="1" stroke-linejoin="round" '
            f'transform="translate({x:.1f},{y:.1f}) rotate({angle:.1f})"/>')


def laurel(cx, cy, radius, start, end, count, length, width, fill, edge, tilt=25):
    """Leaves along both sides of an arc under the star, like a wreath, tips pointing up."""
    out = []
    for side in (-1, 1):
        for k in range(count):
            t = start + (end - start) * k / max(count - 1, 1)     # degrees from straight down
            a = math.radians(90 + side * t)
            x, y = cx + radius * math.cos(a), cy + radius * math.sin(a)
            # Along the arc, away from the bottom, and turned a little more upwards.
            tx, ty = -side * math.sin(a), side * math.cos(a)
            k_t, k_up = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
            angle = math.degrees(math.atan2(ty * k_t - k_up, tx * k_t))
            out.append(leaf(x, y, angle, length, width, fill, edge))
    return "\n".join(out)


def sparkle(x, y, s, fill):
    p = [(x, y - s), (x + s * .22, y - s * .22), (x + s, y), (x + s * .22, y + s * .22),
         (x, y + s), (x - s * .22, y + s * .22), (x - s, y), (x - s * .22, y - s * .22)]
    return poly(p, fill=fill)


def tier(n, cx, cy):
    if n == 0:   # the start of the scale: no star, just a plain marker
        return f'<circle cx="{cx}" cy="{cy}" r="9" fill="#fff" stroke="{INK}" stroke-width="2.5"/>'
    if n == 1:   # plain and dull
        return poly(pts(cx, cy, 13, 5.8), fill="#a8a29e", stroke="#57534e", stroke_width=2, stroke_linejoin="round")
    if n == 2:   # bronze, bevelled
        return faceted_star(cx, cy, 16, "#e0a872", "#a8642c", "#6b3a16")
    if n == 3:   # silver, bevelled, on a round badge
        return "\n".join([
            f'<circle cx="{cx}" cy="{cy}" r="21" fill="#e2e8f0" stroke="#64748b" stroke-width="2"/>',
            f'<circle cx="{cx}" cy="{cy}" r="16.5" fill="none" stroke="#94a3b8" stroke-width="1" stroke-dasharray="2 2.5"/>',
            faceted_star(cx, cy, 19, "#f8fafc", "#94a3b8", "#334155"),
        ])
    if n == 4:   # gold, bevelled, badge and laurel branches
        return "\n".join([
            laurel(cx, cy + 2, 30, 30, 115, 5, 13, 6, "#4ade80", "#15803d"),
            f'<circle cx="{cx}" cy="{cy}" r="23" fill="url(#g4)" stroke="#b45309" stroke-width="2"/>',
            faceted_star(cx, cy, 22, "#fde68a", "#d97706", "#92400e"),
            f'<circle cx="{cx}" cy="{cy}" r="3" fill="#fff7ed"/>',
        ])
    # 5: the works. Bright gold with a glow, sunburst, full wreath, a gem and sparkles.
    rays = []
    for i in range(16):
        a = i * math.pi / 8
        long = 54 if i % 2 == 0 else 42
        w = 0.09
        p = [(cx + 14 * math.cos(a - w), cy + 14 * math.sin(a - w)),
             (cx + long * math.cos(a), cy + long * math.sin(a)),
             (cx + 14 * math.cos(a + w), cy + 14 * math.sin(a + w))]
        rays.append(poly(p, fill="#facc15", opacity=".9"))
    return "\n".join([
        f'<circle cx="{cx}" cy="{cy}" r="56" fill="url(#glow)"/>',
        *rays,
        laurel(cx, cy + 2, 37, 22, 130, 7, 15, 7, "#22c55e", "#166534"),
        f'<circle cx="{cx}" cy="{cy}" r="27" fill="url(#g5)" stroke="#b45309" stroke-width="2.5"/>',
        f'<circle cx="{cx}" cy="{cy}" r="23" fill="none" stroke="#fef3c7" stroke-width="1.5"/>',
        faceted_star(cx, cy, 28, "#fff3b0", "#f59e0b", "#92400e", stroke=2.5),
        poly([(cx, cy - 6), (cx + 5, cy), (cx, cy + 6), (cx - 5, cy)], fill="#ef4444", stroke="#7f1d1d", stroke_width=1.2),
        poly([(cx, cy - 6), (cx + 5, cy), (cx, cy)], fill="#fca5a5"),
        sparkle(cx + 34, cy - 30, 7, "#fff"),
        sparkle(cx + 34, cy - 30, 4.5, "#fde047"),
        sparkle(cx - 36, cy - 22, 5, "#fde047"),
    ])


def brace(x, y1, y2, d=18):
    ym, h, r = (y1 + y2) / 2, d / 2, min(12, (y2 - y1) / 4)
    return (f'<path d="M{x},{y1} Q{x + h},{y1} {x + h},{y1 + r} L{x + h},{ym - r} Q{x + h},{ym} {x + d},{ym} '
            f'Q{x + h},{ym} {x + h},{ym + r} L{x + h},{y2 - r} Q{x + h},{y2} {x},{y2}" '
            f'fill="none" stroke="{INK}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>')


BANDS = [
    ("bad", 0, 3, "Don't go", []),
    ("ok", 3, 4, "Interesting", ["If you like the particular food", "type, but I probably won't be", "coming back."]),
    ("great", 4, 5, "Great", ["Places where it's hard to miss."]),
]
GAP = {0: 14, 1: 18, 2: 20, 3: 26, 4: 30, 5: 34}   # keep braces clear of each star

o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}">',
     '<title>What the overall rating means</title>',
     "<desc>A scale from 0 at the top to 5 at the bottom, with a star for each step from 1 to 5 that gets bigger and "
     "fancier. 0 to 3: don&#8217;t go. 3 to 4: interesting if you like the particular food type, but I probably "
     "won&#8217;t be coming back. 4 to 5: great places where it&#8217;s hard to miss.</desc>",
     '<defs>',
     '<radialGradient id="glow"><stop offset="0" stop-color="#fde047" stop-opacity=".9"/>'
     '<stop offset=".55" stop-color="#fde047" stop-opacity=".35"/><stop offset="1" stop-color="#fde047" stop-opacity="0"/></radialGradient>',
     '<radialGradient id="g4" cx=".4" cy=".35"><stop offset="0" stop-color="#fef3c7"/><stop offset="1" stop-color="#fbbf24"/></radialGradient>',
     '<radialGradient id="g5" cx=".4" cy=".35"><stop offset="0" stop-color="#fffbeb"/><stop offset="1" stop-color="#f59e0b"/></radialGradient>',
     '</defs>']
for key, a, b, *_ in BANDS:
    o.append(f'<rect x="{BAR_X - 6}" y="{Y[a]}" width="12" height="{Y[b] - Y[a]}" fill="{BAND[key]}"/>')
for key, a, b, title, lines in BANDS:
    o.append(brace(BAR_X + 52, Y[a] + GAP[a], Y[b] - GAP[b]))
    ym = (Y[a] + Y[b]) / 2
    top = ym - (30 + 20 * len(lines)) / 2
    tx = BAR_X + 84
    o.append(f'<text x="{tx}" y="{top + 24:.0f}" font-size="27" font-weight="700" fill="{TEXT[key]}">{title.replace(chr(39), "&#8217;")}</text>')
    for i, line in enumerate(lines):
        o.append(f'<text x="{tx}" y="{top + 48 + 20 * i:.0f}" font-size="15.5" fill="{INK}">{line.replace(chr(39), "&#8217;")}</text>')
for n in range(6):
    o.append(f'<g>{tier(n, BAR_X, Y[n])}</g>')
    o.append(f'<text x="{BAR_X - 56}" y="{Y[n] + 7}" font-size="20" font-weight="700" fill="#57534e" text-anchor="end">{n}</text>')
o.append('</svg>')
open(sys.argv[1], "w").write("\n".join(o) + "\n")
