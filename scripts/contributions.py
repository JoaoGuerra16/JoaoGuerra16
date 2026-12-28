"""Saves the last year of GitHub contributions, day by day, to contributions.json.

The portfolio reads that file to draw an interactive graph. The numbers come
from GitHub's GraphQL API. If that fails, the public contributions page is
read instead. Only the standard library is used, so nothing has to be installed.

File format: {"login", "total", "days": [[date, count, level], ...]}
where level goes from 0 (none) to 4 (most).
"""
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
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
  }
}
"""


def parse_graphql(data):
    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = [
        [d["date"], int(d["contributionCount"]), LEVELS[d["contributionLevel"]]]
        for w in cal["weeks"]
        for d in w["contributionDays"]
    ]
    return days, int(cal["totalContributions"])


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
    counts = {}
    for target, text in re.findall(r'<tool-tip[^>]*\bfor="([^"]+)"[^>]*>\s*([^<]*?)\s*</tool-tip>', html):
        m = re.match(r"(No|\d[\d,]*) contribution", text)
        if m:
            counts[target] = 0 if m[1] == "No" else int(m[1].replace(",", ""))
    days = []
    for tag in re.findall(r"<td\b[^>]*>", html):
        date = re.search(r'data-date="([\d-]+)"', tag)
        level = re.search(r'data-level="(\d)"', tag)
        ident = re.search(r'\bid="([^"]+)"', tag)
        if date and level and ident and ident[1] in counts:
            days.append([date[1], counts[ident[1]], int(level[1])])
    if not days:
        raise RuntimeError("could not read the contributions page")
    return days, sum(d[1] for d in days)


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


def main():
    days, total = load()
    days.sort()
    out = {"login": LOGIN, "total": total, "days": days}
    with open("contributions.json", "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
        f.write("\n")
    print(f"{total} contributions, {len(days)} days")


if __name__ == "__main__":
    main()
