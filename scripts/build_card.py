#!/usr/bin/env python3
"""Builds the terminal-style profile card (assets/card-dark.svg, assets/card-light.svg).

Runs daily from .github/workflows/card.yml. With GITHUB_TOKEN set it pulls the live
contribution numbers from the GitHub GraphQL API; without it, it keeps the last values
stored in assets/stats.json. Standard library only.
"""
import datetime as dt
import html
import json
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
USER = os.environ.get("CARD_USER", "TheDevDapper")
FOUNDED = dt.date(2026, 1, 18)

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


def fetch_stats(token: str) -> dict:
    body = json.dumps({"query": QUERY, "variables": {"login": USER}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "profile-card"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])
    # current streak: consecutive days with activity, ending today or yesterday
    streak = 0
    for i, d in enumerate(reversed(days)):
        if d["contributionCount"] > 0:
            streak += 1
        elif i == 0:
            continue  # today may simply not have started yet
        else:
            break
    best_day = max(days, key=lambda d: d["contributionCount"])
    active = sum(1 for d in days if d["contributionCount"] > 0)
    return {
        "total": cal["totalContributions"],
        "streak": streak,
        "best_day": best_day["contributionCount"],
        "active_days": active,
        "updated": dt.date.today().isoformat(),
    }


def load_stats() -> dict:
    path = ASSETS / "stats.json"
    stored = json.loads(path.read_text()) if path.exists() else {}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        try:
            stored = fetch_stats(token)
            path.write_text(json.dumps(stored, indent=2) + "\n")
        except Exception as e:  # keep the last good numbers on any API hiccup
            print("stats fetch failed, keeping stored values:", e)
    return stored


THEMES = {
    "dark": {
        "bg": "#0b1020", "border": "#1e2a4a", "text": "#c9d4ee", "muted": "#5d6b8f",
        "key": "#38bdf8", "value": "#e6edff", "title": "#7dd3fc", "g1": "#1d4ed8", "g2": "#22d3ee",
    },
    "light": {
        "bg": "#f8fafc", "border": "#dbe3f0", "text": "#334155", "muted": "#94a3b8",
        "key": "#1d4ed8", "value": "#0f172a", "title": "#1e40af", "g1": "#1e3a8a", "g2": "#0891b2",
    },
}


def fmt(n) -> str:
    return f"{n:,}" if isinstance(n, int) else str(n)


def build(theme: str, stats: dict) -> str:
    t = THEMES[theme]
    ascii_rows = (ASSETS / "logo-ascii.txt").read_text().splitlines()
    age_days = (dt.date.today() - FOUNDED).days

    info = [
        ("title", "elisha@zikui.ai"),
        ("rule", ""),
        ("Role", "Founder, Zikui AI"),
        ("Mission", "Beat bureaucracy with AI"),
        ("Product", "AI appeals for traffic & parking fines"),
        ("Coverage", "~250 authorities, Israel Police, transit"),
        ("Flow", "Snap the fine > AI drafts > filed in your name"),
        ("Stack", "TypeScript, Next.js, PostgreSQL, Playwright"),
        ("Infra", "Docker, self-hosted, Cloudflare edge"),
        ("Based in", "Israel"),
        ("blank", ""),
        ("title", "- GitHub stats -"),
        ("rule", ""),
        ("Contributions", f"{fmt(stats.get('total', '9,000+'))} in the last year"),
        ("Active days", f"{fmt(stats.get('active_days', '-'))} of the last 365"),
        ("Current streak", f"{fmt(stats.get('streak', '-'))} days"),
        ("Busiest day", f"{fmt(stats.get('best_day', '-'))} contributions"),
        ("Building since", f"Jan 2026 ({age_days} days)"),
    ]

    line_h = 20
    ascii_x, info_x, top = 28, 400, 44
    width = 1020
    height = max(top + 10 + len(ascii_rows) * line_h * 0.82 + 30, top + len(info) * line_h + 70)
    height = int(height)

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, \'Liberation Mono\', monospace" font-size="15" xml:space="preserve">',
        "<defs>",
        f'<linearGradient id="logo" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{t["g2"]}"/>'
        f'<stop offset="1" stop-color="{t["g1"]}"/></linearGradient>',
        "<style>",
        ".r{opacity:0;animation:in .5s ease forwards}",
        "@keyframes in{to{opacity:1}}",
        ".cur{animation:blink 1.1s steps(1) infinite}",
        "@keyframes blink{50%{opacity:0}}",
        "</style>",
        "</defs>",
        f'<rect x="1" y="1" width="{width-2}" height="{height-2}" rx="14" fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="2"/>',
        # window dots
        f'<circle cx="24" cy="20" r="6" fill="#ff5f57"/><circle cx="44" cy="20" r="6" fill="#febc2e"/><circle cx="64" cy="20" r="6" fill="#28c840"/>',
    ]

    # ASCII logo, each row fading in top to bottom
    out.append(f'<g fill="url(#logo)" font-weight="700">')
    for i, row in enumerate(ascii_rows):
        y = top + 10 + i * line_h * 0.82
        out.append(
            f'<text class="r" style="animation-delay:{i*0.04:.2f}s" x="{ascii_x}" y="{y:.1f}">{html.escape(row).replace(" ", "&#160;")}</text>'
        )
    out.append("</g>")

    # info column, typed in one line at a time
    for i, (k, v) in enumerate(info):
        y = top + i * line_h
        delay = f"animation-delay:{1.0 + i*0.08:.2f}s"
        if k == "title":
            out.append(f'<text class="r" style="{delay}" x="{info_x}" y="{y}" fill="{t["title"]}" font-weight="700">{html.escape(v)}</text>')
        elif k == "rule":
            out.append(f'<text class="r" style="{delay}" x="{info_x}" y="{y}" fill="{t["muted"]}">{"-" * 62}</text>')
        elif k == "blank":
            continue
        else:
            dots = "." * max(2, 17 - len(k))
            out.append(
                f'<text class="r" style="{delay}" x="{info_x}" y="{y}">'
                f'<tspan fill="{t["key"]}">{html.escape(k)}</tspan>'
                f'<tspan fill="{t["muted"]}"> {dots} </tspan>'
                f'<tspan fill="{t["value"]}">{html.escape(v)}</tspan></text>'
            )

    # colour palette + prompt
    y = top + len(info) * line_h + 6
    swatches = ["#0f172a", "#1d4ed8", "#2563eb", "#0ea5e9", "#22d3ee", "#a5f3fc", "#e0f2fe", "#ffffff"]
    for j, c in enumerate(swatches):
        out.append(f'<rect class="r" style="animation-delay:2.6s" x="{info_x + j*30}" y="{y}" width="26" height="14" rx="3" fill="{c}"/>')
    out.append(
        f'<text x="{info_x}" y="{y + 36}" fill="{t["muted"]}">$ updated {html.escape(str(stats.get("updated", "")))}'
        f'<tspan class="cur" fill="{t["key"]}"> _</tspan></text>'
    )
    out.append("</svg>")
    return "\n".join(out)


def main():
    stats = load_stats()
    for theme in THEMES:
        (ASSETS / f"card-{theme}.svg").write_text(build(theme, stats))
    print("cards built", stats)


if __name__ == "__main__":
    main()
