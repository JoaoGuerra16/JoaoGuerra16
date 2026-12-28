"""Draws the GitHub contribution graph as two SVG files (light and dark).

It asks GitHub's GraphQL API for the last year of contributions. If that
fails, it reads the public contributions page instead. Only the standard
library is used, so the workflow needs nothing to be installed.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request

LOGIN = os.environ.get("LOGIN", "JoaoGuerra16")
TOKEN = os.environ.get("GITHUB_TOKEN", "")

LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionLevel } }
      }
    }
  }
}
"""


def parse_graphql(data):
    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    cells = [(d["date"], LEVELS[d["contributionLevel"]]) for w in cal["weeks"] for d in w["contributionDays"]]
    return cells, int(cal["totalContributions"])


def from_graphql():
    body = json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json", "User-Agent": "contributions-graph"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise RuntimeError(data["errors"])
    return parse_graphql(data)


def parse_page(html):
    cells = [(d, int(l)) for d, l in re.findall(r'<td[^>]*data-date="([\d-]+)"[^>]*data-level="(\d)"[^>]*>', html)]
    total = re.search(r"([\d,]+)\s*contributions", html)
    if not cells or not total:
        raise RuntimeError("could not read the contributions page")
    return cells, int(total[1].replace(",", ""))


def from_page():
    req = urllib.request.Request(
        f"https://github.com/users/{LOGIN}/contributions",
        headers={"Accept": "text/html", "User-Agent": "contributions-graph"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return parse_page(r.read().decode())


def load():
    if TOKEN:
        try:
            return from_graphql()
        except Exception as e:  # fall back to the public page
            print("GraphQL failed, using the public page:", e, file=sys.stderr)
    return from_page()


CELL, GAP, LEFT, TOP = 13, 4, 38, 52
FONT = "'Avenir Next', Avenir, 'Segoe UI', Roboto, 'Noto Sans', Helvetica, Arial, sans-serif"
PALETTES = {
    "light": ["#e6ece8", "#b4d6c3", "#7dbb9a", "#3f9370", "#1f6b4a", "#18221d", "#59685f"],
    "dark": ["#1a201e", "#1f4435", "#2f6b50", "#479a73", "#63c096", "#eff3f0", "#9aa8a1"],
}


def draw(cells, total, p):
    cells = sorted(cells)
    first_day = dt.date.fromisoformat(cells[0][0])
    first = first_day - dt.timedelta(days=(first_day.weekday() + 1) % 7)  # the Sunday that starts the first column
    weeks = (dt.date.fromisoformat(cells[-1][0]) - first).days // 7 + 1
    width = LEFT + weeks * (CELL + GAP) + 6
    height = TOP + 7 * (CELL + GAP) + 46
    css = "".join(f".l{i}{{fill:{p[i]}}}" for i in range(5))
    css += f"text{{fill:{p[6]};font-family:{FONT};font-size:12px}} .t{{fill:{p[5]};font-size:15px;font-weight:600}}"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{total} contributions on GitHub in the last year"><style>{css}</style>',
        f'<text class="t" x="{LEFT - 30}" y="18">{total} contributions in the last year</text>',
    ]
    month = -1
    for d, level in cells:
        date = dt.date.fromisoformat(d)
        col = (date - first).days // 7
        row = (date.weekday() + 1) % 7
        x = LEFT + col * (CELL + GAP)
        y = TOP + row * (CELL + GAP)
        out.append(f'<rect class="l{level}" x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="3"/>')
        if row == 0 and date.day <= 7 and date.month != month:
            out.append(f'<text x="{x}" y="{TOP - 8}">{date.strftime("%b")}</text>')
            month = date.month
    for r, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        out.append(f'<text x="{LEFT - 30}" y="{TOP + r * (CELL + GAP) + CELL - 2}">{name}</text>')
    ly = TOP + 7 * (CELL + GAP) + 16
    lx = width - 6 - 5 * (CELL + GAP) - 70
    out.append(f'<text x="{lx}" y="{ly + CELL - 2}">Less</text>')
    for i in range(5):
        out.append(f'<rect class="l{i}" x="{lx + 34 + i * (CELL + GAP)}" y="{ly}" width="{CELL}" height="{CELL}" rx="3"/>')
    out.append(f'<text x="{lx + 34 + 5 * (CELL + GAP) + 2}" y="{ly + CELL - 2}">More</text></svg>')
    return "\n".join(out) + "\n"


def main():
    cells, total = load()
    for name, palette in PALETTES.items():
        with open(f"contributions-{name}.svg", "w", encoding="utf-8") as f:
            f.write(draw(cells, total, palette))
    print(f"{total} contributions, {len(cells)} days")


if __name__ == "__main__":
    main()
