#!/usr/bin/env python3
"""Zikui AI founder HUD: writes hud-dark.svg and hud-light.svg.

Live data comes from the GitHub GraphQL API when GITHUB_TOKEN is set; it is
cached to stats.json, which is used as a fallback when the token is missing or
the API call fails. Standard library only.

    GITHUB_TOKEN=... python3 build_hud.py            # live + cache
    python3 build_hud.py                             # from stats.json
    python3 build_hud.py --out some/dir              # write SVGs elsewhere
"""
import base64
import datetime as dt
import json
import math
import os
import sys
import urllib.request

LOGIN = "TheDevDapper"
HERE = os.path.dirname(os.path.abspath(__file__))
STATS = os.path.join(HERE, "stats.json")
LOGO = os.path.join(HERE, "logo-176.png")  # downscaled from public/icon-512.png

W, H = 1200, 722
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
NB = "&#160;"


# --------------------------------------------------------------------------- data
def fetch_calendar(token):
    q = ('query{user(login:"%s"){contributionsCollection{contributionCalendar{'
         'totalContributions weeks{contributionDays{date contributionCount}}}}}}' % LOGIN)
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": q}).encode(),
        headers={"Authorization": "bearer " + token, "User-Agent": "zikui-hud-generator",
                 "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors"):
        raise RuntimeError(data["errors"])
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def compute(cal):
    days = [(d["date"], d["contributionCount"]) for w in cal["weeks"] for d in w["contributionDays"]]
    days.sort()
    last365 = days[-365:]
    active = sum(1 for _, c in last365 if c > 0)
    # current streak: today may still be zero, so skip it in that case
    i = len(days) - 1
    if days[i][1] == 0:
        i -= 1
    streak = 0
    while i >= 0 and days[i][1] > 0:
        streak += 1
        i -= 1
    bdate, bcount = max(days, key=lambda x: (x[1], x[0]))
    weeks = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in cal["weeks"]]
    return {
        "login": LOGIN,
        "total": cal["totalContributions"],
        "active_days": active,
        "streak": streak,
        "busiest_date": bdate,
        "busiest_count": bcount,
        "weekly": weeks[-52:],
        "daily": [[d, c] for d, c in days[-371:]],
        "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def load_stats():
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        try:
            s = compute(fetch_calendar(token))
            with open(STATS, "w") as f:
                json.dump(s, f, indent=1)
            print("live data fetched", file=sys.stderr)
            return s
        except Exception as e:  # noqa: BLE001
            print("API failed, using cache: %s" % e, file=sys.stderr)
    with open(STATS) as f:
        print("using cached stats.json", file=sys.stderr)
        return json.load(f)


# --------------------------------------------------------------------------- helpers
def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def fmt(n):
    return "{:,}".format(n)


def nice_date(iso, year=True):
    d = dt.date.fromisoformat(iso)
    s = d.strftime("%b ") + str(d.day)
    return s + (", " + str(d.year) if year else "")


WARN = []


def tw(text, size, bold=False, mono=False, ls=0.0):
    """Rough text width estimate, used only to assert that text fits its tile."""
    if mono:
        w = 0.61 * size * len(text)
    else:
        narrow = sum(1 for ch in text if ch in "iljtfrI.,:;' |!1")
        wide = sum(1 for ch in text if ch in "mwMWQGOD@%")
        upper = sum(1 for ch in text if ch.isupper() and ch not in "IMWQGOD")
        rest = len(text) - narrow - wide - upper
        w = size * (0.30 * narrow + 0.86 * wide + 0.68 * upper + 0.56 * rest)
        if bold:
            w *= 1.07
    return w + ls * max(len(text) - 1, 0)


def fit(text, x, size, limit, **kw):
    end = x + tw(text, size, **kw)
    if end > limit:
        WARN.append("overflow: %r ends ~%.0f > %.0f" % (text, end, limit))


def smooth_path(pts):
    """Catmull-Rom to cubic bezier."""
    d = "M%.1f,%.1f" % pts[0]
    for i in range(len(pts) - 1):
        p0 = pts[i - 1] if i else pts[i]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[i + 2] if i + 2 < len(pts) else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += " C%.1f,%.1f %.1f,%.1f %.1f,%.1f" % (c1 + c2 + p2)
    return d


def arc(cx, cy, r, a0, a1):
    """Arc path, angles in degrees, 0 = 12 o'clock, clockwise."""
    def pt(a):
        t = math.radians(a - 90)
        return cx + r * math.cos(t), cy + r * math.sin(t)
    x0, y0 = pt(a0)
    x1, y1 = pt(a1)
    large = 1 if (a1 - a0) % 360 > 180 else 0
    return "M%.2f,%.2f A%.2f,%.2f 0 %d 1 %.2f,%.2f" % (x0, y0, r, r, large, x1, y1)


# --------------------------------------------------------------------------- themes
THEMES = {
    "dark": dict(
        bg0="#060a14", bg1="#0a1326", blob1="#1d4ed8", blob1o=0.40, blob2="#06b6d4", blob2o=0.22,
        blob3="#7c3aed", blob3o=0.20, grid="#8fb4ff", grido=0.06,
        tile0="#ffffff", tile0o=0.065, tile1="#ffffff", tile1o=0.018,
        edge0="#7cc4ff", edge0o=0.55, edge1="#7cc4ff", edge1o=0.07,
        text="#eef4ff", sub="#a9b8d3", muted="#6f81a3", label="#7fb2ff",
        a1="#3b82f6", a2="#22d3ee", a3="#818cf8", hot="#7dd3fc",
        heat=["#ffffff0d", "#173a7a", "#1f5fd6", "#3b8cff", "#8be0ff"],
        pill="#ffffff", pillo=0.05, pille="#7cc4ff", pilleo=0.25,
        scan=0.07, glow=0.9, noise=0.045, gaugeTrack="#ffffff", gaugeTracko=0.08,
        cardEdge="#7cc4ff", cardEdgeo=0.22, shadow=0.0,
    ),
    "light": dict(
        bg0="#f7faff", bg1="#eaf1fd", blob1="#60a5fa", blob1o=0.30, blob2="#22d3ee", blob2o=0.20,
        blob3="#a78bfa", blob3o=0.18, grid="#1e3a8a", grido=0.05,
        tile0="#ffffff", tile0o=0.92, tile1="#ffffff", tile1o=0.62,
        edge0="#2563eb", edge0o=0.38, edge1="#2563eb", edge1o=0.08,
        text="#0b1530", sub="#3c4c6b", muted="#6b7a96", label="#2563eb",
        a1="#2563eb", a2="#0891b2", a3="#6366f1", hot="#0ea5e9",
        heat=["#dfe7f3", "#bcd6fb", "#6aa6f8", "#2563eb", "#1e3a8a"],
        pill="#ffffff", pillo=0.9, pille="#2563eb", pilleo=0.22,
        scan=0.05, glow=0.45, noise=0.03, gaugeTrack="#1e3a8a", gaugeTracko=0.08,
        cardEdge="#2563eb", cardEdgeo=0.18, shadow=0.10,
    ),
}


# --------------------------------------------------------------------------- render
def render(s, mode, logo_b64):
    T = THEMES[mode]
    o = []
    add = o.append
    WARN.clear()

    # ---------- layout
    M, G = 24, 16
    R1y, R1h = 60, 236
    R2y, R2h = R1y + R1h + G, 104
    R3y, R3h = R2y + R2h + G, 116
    R4y, R4h = R3y + R3h + G, 138
    hero = (M, R1y, 452, R1h)
    contrib = (M + 452 + G, R1y, 452, R1h)
    gauge = (M + 904 + 2 * G, R1y, W - M - (M + 904 + 2 * G), R1h)
    tw3 = (W - 2 * M - 2 * G) / 3
    r2 = [(M + i * (tw3 + G), R2y, tw3, R2h) for i in range(3)]
    mission = (M, R3y, W - 2 * M, R3h)
    heat = (M, R4y, 740, R4h)
    stack = (M + 740 + G, R4y, W - 2 * M - 740 - G, R4h)

    css = """
.sans{font-family:%(SANS)s}.mono{font-family:%(MONO)s}
.t{fill:%(text)s}.s{fill:%(sub)s}.m{fill:%(muted)s}.lb{fill:%(label)s}
.lbl{font-family:%(MONO)s;font-size:11px;letter-spacing:2.2px;fill:%(label)s;font-weight:600}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes pulse{0%%,100%%{opacity:1}50%%{opacity:.25}}
@keyframes ping{0%%{transform:scale(1);opacity:.75}80%%,100%%{transform:scale(3.2);opacity:0}}
@keyframes breathe{0%%,100%%{opacity:%(glow)s}50%%{opacity:%(glowlo)s}}
@keyframes scan{0%%{transform:translateY(-140px)}100%%{transform:translateY(%(H)spx)}}
@keyframes flow{to{stroke-dashoffset:-1000}}
@keyframes flowS{to{stroke-dashoffset:-40}}
@keyframes sweepX{0%%{transform:translateX(-160px)}100%%{transform:translateX(860px)}}
@keyframes flick{0%%,93%%,100%%{opacity:1}94%%{opacity:.35}95%%{opacity:1}96.5%%{opacity:.55}97.5%%{opacity:1}}
@keyframes ghost{0%%,93%%,98%%,100%%{opacity:0;transform:translateX(0)}94%%{opacity:.7;transform:translateX(3px)}96%%{opacity:.5;transform:translateX(-2px)}}
@keyframes blink{0%%,100%%{opacity:1}50%%{opacity:.35}}
@keyframes shine{0%%{transform:translateX(-140px)}60%%,100%%{transform:translateX(420px)}}
@keyframes eq{0%%{transform:scaleY(.3)}100%%{transform:scaleY(1)}}
@keyframes rise{0%%,100%%{transform:translateY(0)}50%%{transform:translateY(-3px)}}
.ping{transform-box:fill-box;transform-origin:center;animation:ping 2.4s cubic-bezier(0,0,.2,1) infinite}
.pulse{animation:pulse 2.4s ease-in-out infinite}
.breathe{animation:breathe 4s ease-in-out infinite}
.scan{animation:scan 7s linear infinite}
.flow{animation:flow 6s linear infinite}
.flowS{animation:flowS 1.6s linear infinite}
.sweepX{animation:sweepX 5.5s linear infinite}
.flick{animation:flick 7s linear infinite}
.flick2{animation:flick 7s linear 2.3s infinite}
.flick3{animation:flick 7s linear 4.6s infinite}
.ghost{animation:ghost 7s linear infinite}
.blink{animation:blink 1.6s ease-in-out infinite}
.shine{animation:shine 6s ease-in-out infinite}
""" % dict(SANS=SANS, MONO=MONO, H=H, glowlo=round(T["glow"] * 0.55, 2), **T)

    add('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'width="%d" height="%d" viewBox="0 0 %d %d" role="img" '
        'aria-label="Elisha Vas, Founder of Zikui AI: live GitHub stats and what Zikui AI does">' % (W, H, W, H))
    add("<title>Elisha Vas · Founder, Zikui AI · %s contributions in the last year</title>" % fmt(s["total"]))
    add("<style>%s</style>" % css)

    # ---------- defs
    add("<defs>")
    add('<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="%s"/>'
        '<stop offset="1" stop-color="%s"/></linearGradient>' % (T["bg0"], T["bg1"]))
    for i, (c, op) in enumerate([(T["blob1"], T["blob1o"]), (T["blob2"], T["blob2o"]), (T["blob3"], T["blob3o"])]):
        add('<radialGradient id="blob%d"><stop offset="0" stop-color="%s" stop-opacity="%s"/>'
            '<stop offset="1" stop-color="%s" stop-opacity="0"/></radialGradient>' % (i, c, op, c))
    add('<linearGradient id="tile" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="%s" stop-opacity="%s"/>'
        '<stop offset="1" stop-color="%s" stop-opacity="%s"/></linearGradient>'
        % (T["tile0"], T["tile0o"], T["tile1"], T["tile1o"]))
    add('<linearGradient id="edge" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="%s" stop-opacity="%s"/>'
        '<stop offset=".45" stop-color="%s" stop-opacity="%s"/><stop offset="1" stop-color="%s" stop-opacity="%s"/></linearGradient>'
        % (T["edge0"], T["edge0o"], T["edge1"], T["edge1o"], T["edge0"], T["edge0o"] * 0.45))
    add('<linearGradient id="accent" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="%s"/>'
        '<stop offset=".55" stop-color="%s"/><stop offset="1" stop-color="%s"/></linearGradient>' % (T["a3"], T["a1"], T["a2"]))
    add('<linearGradient id="num" x1="0" y1="0" x2="0" y2="1"><stop offset=".15" stop-color="%s"/>'
        '<stop offset="1" stop-color="%s"/></linearGradient>' % ((T["text"], "#9fd2ff") if mode == "dark" else (T["text"], "#1d4ed8")))
    add('<linearGradient id="accentV" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="%s"/>'
        '<stop offset="1" stop-color="%s"/></linearGradient>' % (T["a2"], T["a1"]))
    add('<linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="%s" stop-opacity=".55"/>'
        '<stop offset=".6" stop-color="%s" stop-opacity=".12"/><stop offset="1" stop-color="%s" stop-opacity="0"/></linearGradient>'
        % (T["a1"], T["a1"], T["a1"]))
    add('<linearGradient id="scan" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="%s" stop-opacity="0"/>'
        '<stop offset=".5" stop-color="%s" stop-opacity="%s"/><stop offset="1" stop-color="%s" stop-opacity="0"/></linearGradient>'
        % (T["a2"], T["a2"], T["scan"], T["a2"]))
    add('<linearGradient id="sheen" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
        '<stop offset=".5" stop-color="#fff" stop-opacity="%s"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        % (0.35 if mode == "dark" else 0.45))
    add('<linearGradient id="radar" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="%s" stop-opacity="0"/>'
        '<stop offset="1" stop-color="%s" stop-opacity="%s"/></linearGradient>' % (T["a2"], T["a2"], 0.38 if mode == "dark" else 0.22))
    add('<radialGradient id="halo"><stop offset="0" stop-color="%s" stop-opacity=".75"/><stop offset=".45" stop-color="%s" stop-opacity=".25"/>'
        '<stop offset="1" stop-color="%s" stop-opacity="0"/></radialGradient>' % (T["a1"], T["a1"], T["a1"]))
    add('<pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 0H0V24" fill="none" '
        'stroke="%s" stroke-opacity="%s" stroke-width="1"/></pattern>' % (T["grid"], T["grido"]))
    add('<radialGradient id="gridfade" cx=".5" cy=".35" r=".75"><stop offset="0" stop-color="#fff"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>')
    add('<mask id="gridmask"><rect width="%d" height="%d" fill="url(#gridfade)"/></mask>' % (W, H))
    add('<filter id="noise" x="0" y="0" width="100%%" height="100%%"><feTurbulence type="fractalNoise" baseFrequency=".85" '
        'numOctaves="2" stitchTiles="stitch"/><feColorMatrix values="0 0 0 0 .5  0 0 0 0 .6  0 0 0 0 .8  0 0 0 %s 0"/></filter>'
        % T["noise"])
    add('<filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3.2" result="b"/>'
        '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>')
    add('<filter id="glowL" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="7" result="b"/>'
        '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>')
    add('<filter id="shadow" x="-10%%" y="-10%%" width="120%%" height="130%%"><feDropShadow dx="0" dy="6" stdDeviation="9" '
        'flood-color="#1e3a8a" flood-opacity="%s"/></filter>' % T["shadow"])
    add('<clipPath id="card"><rect width="%d" height="%d" rx="22"/></clipPath>' % (W, H))
    add("</defs>")

    # ---------- background
    add('<g clip-path="url(#card)">')
    add('<rect width="%d" height="%d" fill="url(#bg)"/>' % (W, H))
    add('<circle cx="170" cy="120" r="420" fill="url(#blob0)"/>')
    add('<circle cx="1120" cy="80" r="360" fill="url(#blob1)"/>')
    add('<circle cx="760" cy="720" r="420" fill="url(#blob2)"/>')
    add('<rect width="%d" height="%d" fill="url(#grid)" mask="url(#gridmask)"/>' % (W, H))
    add('<rect width="%d" height="%d" filter="url(#noise)" opacity="1"/>' % (W, H))

    # ---------- header
    hy = 34
    add('<g class="mono" font-size="12" letter-spacing="2">')
    add('<circle cx="%d" cy="%d" r="4" fill="%s" class="ping"/>' % (M + 4, hy - 4, T["a2"]))
    add('<circle cx="%d" cy="%d" r="4" fill="%s" filter="url(#glow)"/>' % (M + 4, hy - 4, T["a2"]))
    add('<text x="%d" y="%d" class="t" font-weight="700">Zikui AI</text>' % (M + 18, hy))
    add('<text x="%d" y="%d" class="m">/</text>' % (M + 110, hy))
    add('<text x="%d" y="%d" class="lb">FOUNDER COMMAND CENTER</text>' % (M + 128, hy))
    synced = "LIVE%sSYNCED %s" % (NB + "·" + NB, nice_date(s["updated"]).upper())
    add('<text x="%d" y="%d" class="m" text-anchor="end">%s</text>' % (W - M, hy, synced))
    add('<text x="%d" y="%d" class="m" text-anchor="end">github.com/%s</text>' % (W - M - 300, hy, LOGIN))
    add("</g>")
    # header rule with travelling light
    add('<line x1="%d" y1="46" x2="%d" y2="46" stroke="%s" stroke-opacity=".18"/>' % (M, W - M, T["label"]))
    add('<line x1="%d" y1="46" x2="%d" y2="46" stroke="url(#accent)" stroke-width="1.5" pathLength="1000" '
        'stroke-dasharray="120 880" class="flow" filter="url(#glow)"/>' % (M, W - M))

    def tile(x, y, w, h, brackets=False):
        add('<g filter="url(#shadow)"><rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="16" fill="url(#tile)"/></g>' % (x, y, w, h))
        add('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="16" fill="none" stroke="url(#edge)"/>' % (x + .5, y + .5, w - 1, h - 1))
        # inner top highlight
        add('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#fff" stroke-opacity="%s"/>'
            % (x + 18, y + 1.5, x + w - 18, y + 1.5, 0.12 if mode == "dark" else 0.9))
        if brackets:
            L = 14
            for (cx, cy, dx, dy) in [(x + 8, y + 8, 1, 1), (x + w - 8, y + 8, -1, 1), (x + 8, y + h - 8, 1, -1), (x + w - 8, y + h - 8, -1, -1)]:
                add('<path d="M%.1f,%.1f V%.1f H%.1f" fill="none" stroke="%s" stroke-width="1.5" stroke-opacity=".8"/>'
                    % (cx, cy + dy * L, cy, cx + dx * L, T["a2"]))

    def label(x, y, text, limit):
        add('<rect x="%.1f" y="%.1f" width="6" height="6" rx="1.5" fill="url(#accent)"/>' % (x, y - 8))
        add('<text x="%.1f" y="%.1f" class="lbl">%s</text>' % (x + 13, y, text))
        fit(text, x + 13, 11, limit, mono=True, ls=2.2)

    # ================================================================ HERO
    x, y, w, h = hero
    tile(x, y, w, h, brackets=True)
    cx, cy = x + 112, y + h / 2
    # circuit traces converging on the logo
    traces = [
        "M%.1f,%.1f H%.1f L%.1f,%.1f" % (x, y + 52, x + 34, x + 60, y + 78),
        "M%.1f,%.1f H%.1f L%.1f,%.1f" % (x, y + h - 52, x + 34, x + 60, y + h - 78),
        "M%.1f,%.1f V%.1f L%.1f,%.1f" % (x + 112, y, y + 18, x + 112, y + 28),
        "M%.1f,%.1f V%.1f" % (x + 112, y + h, y + h - 28),
    ]
    for i, d in enumerate(traces):
        add('<path d="%s" fill="none" stroke="%s" stroke-opacity=".28" stroke-width="1.2"/>' % (d, T["a1"]))
        add('<path d="%s" fill="none" stroke="%s" stroke-width="2" stroke-linecap="round" pathLength="100" '
            'stroke-dasharray="14 86" style="animation:flow 2.6s linear %.1fs infinite" filter="url(#glow)"/>'
            % (d, T["a2"], i * 0.65))
    for (px, py) in [(x + 60, y + 78), (x + 60, y + h - 78), (x + 112, y + 28), (x + 112, y + h - 28)]:
        add('<circle cx="%.1f" cy="%.1f" r="2.6" fill="%s"/>' % (px, py, T["a2"]))
    # halo + radar sweep
    add('<circle cx="%.1f" cy="%.1f" r="96" fill="url(#halo)" class="breathe"/>' % (cx, cy))
    add('<g><path d="M%.1f,%.1f L%.1f,%.1f A86,86 0 0 1 %.1f,%.1f Z" fill="url(#radar)"/>'
        '<animateTransform attributeName="transform" type="rotate" from="0 %.1f %.1f" to="360 %.1f %.1f" dur="5s" repeatCount="indefinite"/></g>'
        % (cx, cy, cx + 86, cy, cx + 86 * math.cos(math.radians(55)), cy + 86 * math.sin(math.radians(55)), cx, cy, cx, cy))
    # rings
    add('<circle cx="%.1f" cy="%.1f" r="86" fill="none" stroke="%s" stroke-opacity=".22"/>' % (cx, cy, T["a1"]))
    add('<circle cx="%.1f" cy="%.1f" r="72" fill="none" stroke="%s" stroke-opacity=".35" stroke-dasharray="2 6"/>' % (cx, cy, T["a2"]))
    # tick ring
    ticks = "".join('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>' % (
        cx + 80 * math.cos(math.radians(a)), cy + 80 * math.sin(math.radians(a)),
        cx + (86 if a % 30 == 0 else 83) * math.cos(math.radians(a)), cy + (86 if a % 30 == 0 else 83) * math.sin(math.radians(a)))
        for a in range(0, 360, 10))
    add('<g stroke="%s" stroke-opacity=".5" stroke-width="1.2">%s</g>' % (T["a2"], ticks))
    # orbiting arcs
    add('<g filter="url(#glow)"><path d="%s" fill="none" stroke="url(#accent)" stroke-width="2.5" stroke-linecap="round"/>'
        '<circle cx="%.1f" cy="%.1f" r="3.5" fill="%s"/>'
        '<animateTransform attributeName="transform" type="rotate" from="0 %.1f %.1f" to="360 %.1f %.1f" dur="9s" repeatCount="indefinite"/></g>'
        % (arc(cx, cy, 86, 20, 110), cx + 86 * math.cos(math.radians(20)), cy + 86 * math.sin(math.radians(20)), T["hot"], cx, cy, cx, cy))
    add('<g><path d="%s" fill="none" stroke="%s" stroke-width="2" stroke-linecap="round" stroke-opacity=".8"/>'
        '<animateTransform attributeName="transform" type="rotate" from="360 %.1f %.1f" to="0 %.1f %.1f" dur="14s" repeatCount="indefinite"/></g>'
        % (arc(cx, cy, 72, 200, 250), T["a3"], cx, cy, cx, cy))
    # logo
    ls = 120
    add('<image x="%.1f" y="%.1f" width="%d" height="%d" href="data:image/png;base64,%s" xlink:href="data:image/png;base64,%s" filter="url(#glowL)"/>'
        % (cx - ls / 2, cy - ls / 2 - 2, ls, ls, logo_b64, logo_b64))
    # text block
    tx = x + 226
    lim = x + w - 20
    label(tx, y + 62, "FOUNDER", lim)
    add('<text x="%.1f" y="%.1f" class="sans t" font-size="38" font-weight="800" letter-spacing="-.8">Elisha Vas</text>' % (tx, y + 108))
    fit("Elisha Vas", tx, 38, lim, bold=True)
    add('<text x="%.1f" y="%.1f" class="sans" font-size="18" font-weight="700" fill="url(#accent)">Founder, Zikui AI</text>' % (tx, y + 138))
    fit("Founder, Zikui AI", tx, 18, lim, bold=True)
    add('<text x="%.1f" y="%.1f" class="sans s" font-size="14.5">AI that beats bureaucracy</text>' % (tx, y + 164))
    fit("AI that beats bureaucracy", tx, 14.5, lim)
    # status chip
    chip_w = 168
    add('<rect x="%.1f" y="%.1f" width="%d" height="28" rx="14" fill="%s" fill-opacity=".10" stroke="%s" stroke-opacity=".35"/>'
        % (tx, y + 186, chip_w, T["a2"], T["a2"]))
    add('<circle cx="%.1f" cy="%.1f" r="3.5" fill="#34d399" class="ping"/><circle cx="%.1f" cy="%.1f" r="3.5" fill="#34d399"/>'
        % (tx + 15, y + 200, tx + 15, y + 200))
    add('<text x="%.1f" y="%.1f" class="mono s" font-size="11" letter-spacing="1.6">BUILDING%sDAILY</text>' % (tx + 27, y + 204, NB))
    fit("BUILDING DAILY", tx + 27, 11, tx + chip_w - 8, mono=True, ls=1.6)

    # ================================================================ CONTRIBUTIONS
    x, y, w, h = contrib
    tile(x, y, w, h)
    label(x + 24, y + 32, "CONTRIBUTIONS · LAST 12 MONTHS", x + w - 20)
    big = fmt(s["total"])
    sub = '<tspan dx="12" font-size="14" font-weight="400" letter-spacing="0" class="s" fill="%s">commits, PRs, issues%sand reviews</tspan>' % (T["sub"], NB)
    add('<text x="%.1f" y="%.1f" class="sans flick" fill="url(#num)" font-size="54" font-weight="800" letter-spacing="-1.5">%s%s</text>' % (x + 22, y + 92, big, sub))
    add('<text x="%.1f" y="%.1f" class="sans ghost" font-size="54" font-weight="800" letter-spacing="-1.5" fill="%s">%s</text>' % (x + 22, y + 92, T["a2"], big))
    fit(big + " commits, PRs, issues and reviews", x + 22, 20.5, x + w - 20)
    # area chart
    wk = s["weekly"]
    cx0, cx1, cyt, cyb = x + 24, x + w - 24, y + 120, y + h - 30
    mx = max(wk) or 1
    pts = [(cx0 + (cx1 - cx0) * i / (len(wk) - 1), cyb - (cyb - cyt) * (v / mx) ** 0.75) for i, v in enumerate(wk)]
    for gy in (0, 0.5, 1):
        yy = cyt + (cyb - cyt) * gy
        add('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-opacity=".10" stroke-dasharray="3 5"/>' % (cx0, yy, cx1, yy, T["text"]))
    line = smooth_path(pts)
    add('<path d="%s L%.1f,%.1f L%.1f,%.1f Z" fill="url(#area)"/>' % (line, cx1, cyb, cx0, cyb))
    add('<path d="%s" fill="none" stroke="url(#accent)" stroke-width="2.4" stroke-linejoin="round" filter="url(#glow)"/>' % line)
    add('<path d="%s" fill="none" stroke="%s" stroke-width="3.2" stroke-linecap="round" pathLength="1000" stroke-dasharray="70 930" '
        'class="flow" filter="url(#glowL)"/>' % (line, T["hot"]))
    # peak marker
    pi = max(range(len(wk)), key=lambda i: wk[i])
    px, py = pts[pi]
    add('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-opacity=".5" stroke-dasharray="2 3"/>' % (px, py, px, cyb, T["a2"]))
    add('<circle cx="%.1f" cy="%.1f" r="4" fill="%s" class="ping"/><circle cx="%.1f" cy="%.1f" r="4.2" fill="%s" stroke="%s" stroke-width="2"/>'
        % (px, py, T["a2"], px, py, T["bg0"], T["hot"]))
    pk = "PEAK WEEK%s%s" % (NB, fmt(wk[pi]))
    pkw = tw("PEAK WEEK " + fmt(wk[pi]), 10.5, mono=True, ls=1.2)
    anchor, lx = ("end", px - 10) if px + 10 + pkw > x + w - 20 else ("start", px + 10)
    add('<text x="%.1f" y="%.1f" class="mono lb" font-size="10.5" letter-spacing="1.2" text-anchor="%s">%s</text>' % (lx, py + 4, anchor, pk))
    # end dot (now)
    ex, ey = pts[-1]
    add('<circle cx="%.1f" cy="%.1f" r="3.5" fill="%s" class="blink"/>' % (ex, ey, T["hot"]))
    add('<text x="%.1f" y="%.1f" class="mono m" font-size="10" letter-spacing="1.5">52 WEEKS AGO</text>' % (cx0, y + h - 12))
    add('<text x="%.1f" y="%.1f" class="mono m" font-size="10" letter-spacing="1.5" text-anchor="end">THIS WEEK</text>' % (cx1, y + h - 12))

    # ================================================================ GAUGE
    x, y, w, h = gauge
    tile(x, y, w, h)
    label(x + 22, y + 32, "ACTIVE DAYS", x + w - 16)
    gx, gy, gr = x + w / 2, y + 128, 64
    frac = s["active_days"] / 365
    a0, a1 = -135, 135
    av = a0 + (a1 - a0) * frac
    add('<path d="%s" fill="none" stroke="%s" stroke-opacity="%s" stroke-width="12" stroke-linecap="round"/>'
        % (arc(gx, gy, gr, a0, a1), T["gaugeTrack"], T["gaugeTracko"]))
    # segment ticks outside
    gt = "".join('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>' % (
        gx + (gr + 12) * math.cos(math.radians(a - 90)), gy + (gr + 12) * math.sin(math.radians(a - 90)),
        gx + (gr + 16) * math.cos(math.radians(a - 90)), gy + (gr + 16) * math.sin(math.radians(a - 90)))
        for a in range(-135, 136, 27))
    add('<g stroke="%s" stroke-opacity=".45" stroke-width="1.4">%s</g>' % (T["label"], gt))
    add('<path d="%s" fill="none" stroke="url(#accentV)" stroke-width="12" stroke-linecap="round" filter="url(#glow)"/>' % arc(gx, gy, gr, a0, av))
    add('<path d="%s" fill="none" stroke="#fff" stroke-opacity=".85" stroke-width="4" stroke-linecap="round" pathLength="100" '
        'stroke-dasharray="6 94" style="animation:flow 3.2s linear infinite;stroke-dashoffset:0"/>' % arc(gx, gy, gr, a0, av))
    ex = gx + gr * math.cos(math.radians(av - 90))
    ey = gy + gr * math.sin(math.radians(av - 90))
    add('<circle cx="%.1f" cy="%.1f" r="6" fill="%s" class="ping"/><circle cx="%.1f" cy="%.1f" r="5" fill="#fff" stroke="%s" stroke-width="2.5"/>'
        % (ex, ey, T["a2"], ex, ey, T["a2"]))
    add('<g class="flick2"><text x="%.1f" y="%.1f" class="sans" fill="url(#num)" font-size="40" font-weight="800" text-anchor="middle" letter-spacing="-1">%d</text></g>'
        % (gx, gy + 10, s["active_days"]))
    add('<text x="%.1f" y="%.1f" class="mono m" font-size="10.5" letter-spacing="1.8" text-anchor="middle">OF%s365</text>' % (gx, gy + 30, NB))
    pct = round(frac * 100)
    add('<text x="%.1f" y="%.1f" class="sans s" font-size="13.5" text-anchor="middle"><tspan font-weight="700" fill="url(#accent)">%d%%</tspan>%sof the year</text>'
        % (gx, y + h - 22, pct, NB))

    # ================================================================ ROW 2
    daily = s["daily"]

    def bars(x0, y0, wd, ht, vals, lit, hi=None):
        n = len(vals)
        step = wd / n
        bwid = step * 0.62
        mv = max(vals) or 1
        for i, v in enumerate(vals):
            bh = max(3, ht * (v / mv) ** 0.6) if v else 3
            on = lit(i)
            fill = "url(#accentV)" if on else T["text"]
            op = 1 if on else 0.12
            extra = ' filter="url(#glow)"' if i == hi else ""
            add('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="1.6" fill="%s" fill-opacity="%s"%s/>'
                % (x0 + i * step, y0 + ht - bh, bwid, bh, fill, op, extra))

    # streak
    x, y, w, h = r2[0]
    tile(x, y, w, h)
    label(x + 22, y + 30, "CURRENT STREAK", x + w - 20)
    st = str(s["streak"])
    unit = "day" if s["streak"] == 1 else "days"
    add('<text x="%.1f" y="%.1f" class="sans flick3" fill="url(#num)" font-size="42" font-weight="800" letter-spacing="-1">%s'
        '<tspan dx="9" font-size="15" font-weight="600" letter-spacing="0" class="s">%s</tspan></text>' % (x + 20, y + 80, st, unit))
    fit(st + " " + unit, x + 20, 30, x + w - 186, bold=True)
    last = daily[-21:]
    sk = s["streak"]
    end_idx = len(last) - (2 if last[-1][1] == 0 else 1)
    bars(x + w - 178, y + 36, 156, 40, [c for _, c in last], lambda i: end_idx - sk < i <= end_idx)
    add('<text x="%.1f" y="%.1f" class="mono m" font-size="9.5" letter-spacing="1.4" text-anchor="end">LAST 21 DAYS</text>' % (x + w - 22, y + h - 10))

    # busiest
    x, y, w, h = r2[1]
    tile(x, y, w, h)
    label(x + 22, y + 30, "BUSIEST DAY", x + w - 20)
    bc = fmt(s["busiest_count"])
    add('<text x="%.1f" y="%.1f" class="sans flick" fill="url(#num)" font-size="42" font-weight="800" letter-spacing="-1">%s'
        '<tspan dx="9" font-size="14" font-weight="600" letter-spacing="0" class="s">contributions</tspan></text>' % (x + 20, y + 80, bc))
    fit(bc + " contributions", x + 20, 24, x + w - 150, bold=True)
    dates = [d for d, _ in daily]
    bi = dates.index(s["busiest_date"]) if s["busiest_date"] in dates else len(daily) - 1
    lo = max(0, min(bi - 7, len(daily) - 15))
    win = daily[lo:lo + 15]
    bars(x + w - 136, y + 36, 114, 40, [c for _, c in win], lambda i: i == bi - lo, hi=bi - lo)
    add('<text x="%.1f" y="%.1f" class="mono lb" font-size="9.5" letter-spacing="1.4" text-anchor="end">%s</text>'
        % (x + w - 22, y + h - 10, esc(nice_date(s["busiest_date"]).upper())))

    # building since
    x, y, w, h = r2[2]
    tile(x, y, w, h)
    label(x + 22, y + 30, "BUILDING SINCE", x + w - 20)
    add('<text x="%.1f" y="%.1f" class="sans" fill="url(#num)" font-size="38" font-weight="800" letter-spacing="-1">Jan 2026</text>' % (x + 20, y + 80))
    fit("Jan 2026", x + 20, 38, x + w - 160, bold=True)
    # timeline Jan 2026 -> now
    start = dt.date(2026, 1, 1)
    now = dt.date.fromisoformat(s["updated"])
    months = (now.year - 2026) * 12 + now.month  # month index, Jan 2026 = 1
    span = max(12, months)
    lx0, lx1, ly = x + w - 160, x + w - 24, y + 62
    add('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-opacity=".15" stroke-width="4" stroke-linecap="round"/>' % (lx0, ly, lx1, ly, T["text"]))
    prog = min(1, ((now - start).days + 1) / ((dt.date(2026 + (span - 1) // 12, (span - 1) % 12 + 1, 28) - start).days + 3))
    pxn = lx0 + (lx1 - lx0) * prog
    add('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="url(#accent)" stroke-width="4" stroke-linecap="round" filter="url(#glow)"/>' % (lx0, ly, pxn, ly))
    for i in range(span + 1):
        tx_ = lx0 + (lx1 - lx0) * i / span
        add('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-opacity=".35"/>' % (tx_, ly - 9, tx_, ly - 5, T["text"]))
    add('<circle cx="%.1f" cy="%.1f" r="5" fill="%s" class="ping"/><circle cx="%.1f" cy="%.1f" r="5" fill="#fff" stroke="%s" stroke-width="2"/>'
        % (pxn, ly, T["a2"], pxn, ly, T["a2"]))
    add('<text x="%.1f" y="%.1f" class="mono m" font-size="9.5" letter-spacing="1.2">JAN</text>' % (lx0 - 2, ly + 22))
    add('<text x="%.1f" y="%.1f" class="mono lb" font-size="9.5" letter-spacing="1.2" text-anchor="end">NOW</text>' % (lx1 + 2, ly + 22))
    add('<text x="%.1f" y="%.1f" class="mono m" font-size="9.5" letter-spacing="1.4" text-anchor="end">MONTH%s%d</text>' % (x + w - 22, y + h - 10, NB, months))

    # ================================================================ MISSION
    x, y, w, h = mission
    tile(x, y, w, h)
    label(x + 24, y + 30, "WHAT ZIKUI AI HANDLES", x + 400)
    # online indicator: bouncing equalizer
    ex0 = x + w - 24 - 80
    for k in range(4):
        add('<rect x="%.1f" y="%.1f" width="3" height="12" rx="1.5" fill="url(#accentV)" style="transform-box:fill-box;transform-origin:bottom;'
            'animation:eq 1.%ds ease-in-out %.2fs infinite alternate"/>' % (ex0 + k * 5, y + 19, 1 + k * 2, k * 0.17))
    add('<text x="%.1f" y="%.1f" class="mono lb" font-size="10.5" letter-spacing="1.8" text-anchor="end">ONLINE</text>' % (x + w - 24, y + 30))
    cells = [
        ("~250", "local authorities", None, "city"),
        ("Israel Police", None, None, "badge"),
        ("Public transport", None, None, "bus"),
        ("Law-based appeals", "Traffic Regulations,", "municipal bylaws", "scale"),
        ("Filed in your name", None, None, "sign"),
    ]
    cw = (w - 48) / 5
    iy = y + 74
    # pipeline line through icons
    add('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-opacity=".18"/>' % (x + 24 + 22, iy, x + 24 + 4 * cw + 22, iy, T["a1"]))
    add('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="url(#accent)" stroke-width="2" pathLength="1000" stroke-dasharray="90 910" class="flow" filter="url(#glow)"/>'
        % (x + 24 + 22, iy, x + 24 + 4 * cw + 22, iy))

    def icon(kind, cx, cy):
        c = T["a2"] if mode == "dark" else T["a1"]
        g = '<g fill="none" stroke="%s" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' % c
        if kind == "city":
            g += ('<path d="M%.1f,%.1f v-11 h6 v11 M%.1f,%.1f v-16 h7 v16 M%.1f,%.1f v-8 h5 v8 M%.1f,%.1f h22"/>'
                  % (cx - 10, cy + 8, cx - 4, cy + 8, cx + 3, cy + 8, cx - 11, cy + 8))
        elif kind == "badge":
            g += ('<path d="M%.1f,%.1f l9,3.5 v6 c0,6 -4,9.5 -9,11.5 c-5,-2 -9,-5.5 -9,-11.5 v-6 z"/>'
                  '<path d="M%.1f,%.1f l1.6,3.2 3.5,.5 -2.5,2.4 .6,3.5 -3.2,-1.7 -3.2,1.7 .6,-3.5 -2.5,-2.4 3.5,-.5 z" stroke-width="1.2"/>'
                  % (cx, cy - 10, cx, cy - 5.5))
        elif kind == "bus":
            g += ('<rect x="%.1f" y="%.1f" width="18" height="17" rx="3.5"/><path d="M%.1f,%.1f h18 M%.1f,%.1f v3 M%.1f,%.1f v3"/>'
                  '<circle cx="%.1f" cy="%.1f" r="1"/><circle cx="%.1f" cy="%.1f" r="1"/>'
                  % (cx - 9, cy - 10, cx - 9, cy - 1, cx - 5, cy + 7, cx + 5, cy + 7, cx - 4.5, cy + 3, cx + 4.5, cy + 3))
        elif kind == "scale":
            g += ('<path d="M%.1f,%.1f v19 M%.1f,%.1f h10 M%.1f,%.1f h18 M%.1f,%.1f l-4,8 h8 z M%.1f,%.1f l-4,8 h8 z"/>'
                  % (cx, cy - 10, cx - 5, cy + 9, cx - 9, cy - 6, cx - 9, cy - 6, cx + 9, cy - 6))
        elif kind == "sign":
            g += ('<path d="M%.1f,%.1f c3,-8 6,-10 7,-6 c1,4 -5,8 -2,9 c3,1 5,-5 8,-5 c2,0 1,4 3,4 M%.1f,%.1f h20"/>'
                  % (cx - 10, cy + 2, cx - 10, cy + 8))
        g += "</g>"
        add(g)

    for i, (title, l1, l2, kind) in enumerate(cells):
        ccx = x + 24 + i * cw
        icx = ccx + 22
        add('<circle cx="%.1f" cy="%.1f" r="21" fill="%s" fill-opacity="%s" stroke="%s" stroke-opacity=".45"/>'
            % (icx, iy, T["bg0"] if mode == "dark" else "#ffffff", 0.92, T["a2"] if mode == "dark" else T["a1"]))
        add('<circle cx="%.1f" cy="%.1f" r="21" fill="none" stroke="url(#accent)" stroke-width="1.6" pathLength="100" stroke-dasharray="22 78" '
            'filter="url(#glow)"><animateTransform attributeName="transform" type="rotate" from="0 %.1f %.1f" to="360 %.1f %.1f" dur="%ss" repeatCount="indefinite"/></circle>'
            % (icx, iy, icx, iy, icx, iy, 4 + i * 0.7))
        icon(kind, icx, iy)
        txx = ccx + 54
        limit = ccx + cw - 6
        if title == "~250":
            add('<text x="%.1f" y="%.1f" class="sans" fill="url(#num)" font-size="26" font-weight="800" letter-spacing="-.5">~250</text>' % (txx, iy + 2))
            add('<text x="%.1f" y="%.1f" class="sans s" font-size="13">local authorities</text>' % (txx, iy + 21))
            fit("local authorities", txx, 13, limit)
        elif l1:
            add('<text x="%.1f" y="%.1f" class="sans t" font-size="15.5" font-weight="700">%s</text>' % (txx, iy - 6, esc(title)))
            add('<text x="%.1f" y="%.1f" class="sans m" font-size="12">%s</text>' % (txx, iy + 11, esc(l1)))
            add('<text x="%.1f" y="%.1f" class="sans m" font-size="12">%s</text>' % (txx, iy + 26, esc(l2)))
            fit(title, txx, 15.5, limit, bold=True)
            fit(l1, txx, 12, limit)
        else:
            add('<text x="%.1f" y="%.1f" class="sans t" font-size="15.5" font-weight="700">%s</text>' % (txx, iy + 5.5, esc(title)))
            fit(title, txx, 15.5, limit, bold=True)

    # ================================================================ HEAT GRID
    x, y, w, h = heat
    tile(x, y, w, h)
    label(x + 24, y + 28, "365 DAYS OF SHIPPING", x + 400)
    days = daily[-371:]
    first = dt.date.fromisoformat(days[0][0])
    offset = (first.weekday() + 1) % 7  # GitHub weeks start on Sunday
    nz = sorted(c for _, c in days if c > 0)
    qs = [nz[int(len(nz) * q)] for q in (0.25, 0.5, 0.8)] if nz else [1, 2, 3]

    def lvl(c):
        if c <= 0:
            return 0
        return 1 + sum(1 for q in qs if c > q)

    ncols = (offset + len(days) + 6) // 7
    step = 13.05
    cell = 10.2
    gx0 = x + 24
    gy0 = y + 40
    gw = ncols * step
    if gx0 + gw > x + w - 18:
        WARN.append("heat grid overflows: %.0f" % (gx0 + gw))
    cells_svg = []
    for k, (d, c) in enumerate(days):
        col, row = divmod(k + offset, 7)
        lv = lvl(c)
        cells_svg.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="2.4" fill="%s"/>'
                         % (gx0 + col * step, gy0 + row * step, cell, cell, T["heat"][lv]))
    add("<g>%s</g>" % "".join(cells_svg))
    # today cell
    col, row = divmod(len(days) - 1 + offset, 7)
    add('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="3" fill="none" stroke="%s" stroke-width="1.6" class="blink"/>'
        % (gx0 + col * step - 2, gy0 + row * step - 2, cell + 4, cell + 4, T["hot"]))
    # sweeping shimmer
    add('<clipPath id="heatclip"><rect x="%.1f" y="%.1f" width="%.1f" height="%.1f"/></clipPath>' % (gx0, gy0, gw, 7 * step))
    add('<g clip-path="url(#heatclip)"><rect x="%.1f" y="%.1f" width="120" height="%.1f" fill="url(#sheen)" class="sweepX" opacity="%s"/></g>'
        % (gx0 - 120, gy0, 7 * step, 0.55 if mode == "dark" else 0.75))
    # legend
    lgx = x + w - 24 - 5 * 13 - 34
    add('<text x="%.1f" y="%.1f" class="mono m" font-size="10" letter-spacing="1" text-anchor="end">LESS</text>' % (lgx - 6, y + 28))
    for i in range(5):
        add('<rect x="%.1f" y="%.1f" width="9.8" height="9.8" rx="2.4" fill="%s"/>' % (lgx + i * 13, y + 19.5, T["heat"][i]))
    add('<text x="%.1f" y="%.1f" class="mono m" font-size="10" letter-spacing="1">MORE</text>' % (lgx + 5 * 13 + 4, y + 28))
    # month labels on the right side column? keep minimal: start / end markers
    # ================================================================ STACK
    x, y, w, h = stack
    tile(x, y, w, h)
    label(x + 22, y + 28, "STACK", x + w - 20)
    pills = [("TypeScript", "#3b82f6"), ("Next.js", T["text"]), ("PostgreSQL", "#6aa6f8"),
             ("Playwright", "#34d399"), ("Docker", "#38bdf8"), ("Cloudflare", "#f59e0b")]
    pw = (w - 44 - 2 * 10) / 3
    for i, (name, dot) in enumerate(pills):
        r, c = divmod(i, 3)
        px_ = x + 22 + c * (pw + 10)
        py_ = y + 44 + r * 40
        add('<rect x="%.1f" y="%.1f" width="%.1f" height="30" rx="15" fill="%s" fill-opacity="%s" stroke="%s" stroke-opacity="%s"/>'
            % (px_, py_, pw, T["pill"], T["pillo"], T["pille"], T["pilleo"]))
        add('<circle cx="%.1f" cy="%.1f" r="3.6" fill="%s" style="animation:pulse 3s ease-in-out %.1fs infinite"/>' % (px_ + 16, py_ + 15, dot, i * 0.5))
        add('<text x="%.1f" y="%.1f" class="mono t" font-size="12.5" font-weight="600">%s</text>' % (px_ + 27, py_ + 19.5, name))
        fit(name, px_ + 27, 12.5, px_ + pw - 6, mono=True)
    # sheen across pills
    add('<clipPath id="pillclip">%s</clipPath>' % "".join(
        '<rect x="%.1f" y="%.1f" width="%.1f" height="30" rx="15"/>' % (x + 22 + (i % 3) * (pw + 10), y + 44 + (i // 3) * 40, pw)
        for i in range(6)))
    add('<g clip-path="url(#pillclip)"><rect x="%.1f" y="%.1f" width="70" height="80" fill="url(#sheen)" class="shine" transform="translate(0,0)"/></g>'
        % (x, y + 40))

    # ---------- global scanline + card edge
    add('<rect x="0" y="0" width="%d" height="140" fill="url(#scan)" class="scan"/>' % W)
    add("</g>")
    add('<rect x=".5" y=".5" width="%d" height="%d" rx="22" fill="none" stroke="%s" stroke-opacity="%s"/>'
        % (W - 1, H - 1, T["cardEdge"], T["cardEdgeo"]))
    add("</svg>")
    return "\n".join(o)


def main():
    out = HERE
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    s = load_stats()
    with open(LOGO, "rb") as f:
        logo = base64.b64encode(f.read()).decode()
    for mode in ("dark", "light"):
        svg = render(s, mode, logo)
        assert "—" not in svg, "em dash found"
        p = os.path.join(out, "hud-%s.svg" % mode)
        with open(p, "w") as f:
            f.write(svg)
        print("%s  %.1f KB" % (p, len(svg.encode()) / 1024), file=sys.stderr)
        for wmsg in WARN:
            print("  WARN " + wmsg, file=sys.stderr)
    print(json.dumps({k: v for k, v in s.items() if k not in ("daily",)}), file=sys.stderr)


if __name__ == "__main__":
    main()
