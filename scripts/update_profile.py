"""Updates the profile with data from the GitHub API.

The script fetches your repositories and draws matching cards (SVG images)
in the images/ folder: an "About me" card from about.txt, a stats card and
one card per public repository. It then writes them into README.md,
between <!-- STATS:START --> and <!-- STATS:END -->.

Environment variables:
  GITHUB_USER    your username (required)
  GITHUB_TOKEN   token from GitHub Actions, for public data
  PROFILE_TOKEN  optional: your own read-only token. With it, your private
                 repositories are included in the totals. Their names are
                 never written to the README.
"""

import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from html import escape
from pathlib import Path

API = os.environ.get("GITHUB_API_URL", "https://api.github.com")
USER = os.environ["GITHUB_USER"]
ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
ABOUT = ROOT / "about.txt"
IMAGES = ROOT / "images"
MAX_REPOS_IN_LIST = 6

# Colours and fonts, shared by every card
WIDTH = 760
BACKGROUND = "#0d1117"
TILE = "#161b22"
BORDER = "#30363d"
TEXT = "#e6edf3"
LIGHT_GREY = "#c9d1d9"
MUTED = "#8b949e"
STAR = "#e3b341"
ISSUE = "#f78166"
FONT = "'Segoe UI', system-ui, -apple-system, sans-serif"

LANG_COLORS = {
    "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "Python": "#3572A5",
    "HTML": "#e34c26", "CSS": "#563d7c", "Java": "#b07219", "C#": "#178600",
    "C++": "#f34b7d", "PHP": "#4F5D95", "Go": "#00ADD8", "Rust": "#dea584",
    "Shell": "#89e051", "Vue": "#41b883", "Kotlin": "#A97BFF", "Swift": "#F05138",
}


# ---------------------------------------------------------------- GitHub API

def github(path, token):
    """Fetch every page of an API endpoint and return one list."""
    results = []
    url = f"{API}{path}"
    while url:
        request = urllib.request.Request(url, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "profile-stats-script",
            **({"Authorization": f"Bearer {token}"} if token else {}),
        })
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
            results.extend(data if isinstance(data, list) else [data])
            # GitHub puts the address of the next page in the Link header
            match = re.search(r'<([^>]+)>;\s*rel="next"', response.headers.get("Link", ""))
            url = match.group(1) if match else None
    return results


def load_repos():
    public_token = os.environ.get("GITHUB_TOKEN")
    private_token = os.environ.get("PROFILE_TOKEN")

    public = github(f"/users/{USER}/repos?per_page=100&type=owner", public_token)
    public = [repo for repo in public if not repo["private"] and not repo["fork"]]

    if private_token:
        everything = github("/user/repos?per_page=100&affiliation=owner", private_token)
        everything = [repo for repo in everything if not repo["fork"]]
    else:
        everything = public
    return public, everything


# ------------------------------------------------------------------- helpers

def time_ago(iso_date):
    pushed = datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
    seconds = (datetime.now(timezone.utc) - pushed).total_seconds()
    for size, unit in [(31536000, "year"), (2592000, "month"), (604800, "week"),
                       (86400, "day"), (3600, "hour")]:
        n = int(seconds // size)
        if n >= 1:
            return f"{n} {unit}{'' if n == 1 else 's'} ago"
    return "just now"


def wrap(text, max_chars, max_lines):
    """Split text into lines of at most max_chars, ending with … if too long."""
    lines, current = [], ""
    for word in text.split():
        if len(current) + len(word) + 1 > max_chars and current:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][: max_chars - 1].rstrip() + "…"
    return lines


def svg(width, height, body, rounded_background=True):
    """Wrap card contents in an SVG with the shared styles and fade-in animation."""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <style>
    text {{ font-family: {FONT}; }}
    .title {{ font-size: 22px; font-weight: 700; fill: url(#gradient); }}
    .num {{ font-size: 28px; font-weight: 700; fill: {TEXT}; }}
    .label {{ font-size: 14px; fill: {MUTED}; }}
    .body {{ font-size: 16px; fill: {LIGHT_GREY}; }}
    .name {{ font-size: 17px; font-weight: 700; fill: url(#gradient); }}
    .desc {{ font-size: 14px; fill: {LIGHT_GREY}; }}
    .meta {{ font-size: 13px; fill: {MUTED}; }}
    .fade {{ opacity: 0; animation: fadeIn 0.6s ease forwards; }}
    @keyframes fadeIn {{ from {{ opacity: 0; transform: translateY(10px); }} to {{ opacity: 1; transform: none; }} }}
  </style>
  <defs>
    <linearGradient id="gradient" x1="0" x2="1">
      <stop offset="0" stop-color="#a371f7"/><stop offset="1" stop-color="#3fb9a2"/>
    </linearGradient>
  </defs>
  <rect width="{width}" height="{height}" rx="{18 if rounded_background else 0}" fill="{BACKGROUND}"/>{body}
</svg>
"""


# --------------------------------------------------------------------- cards

def make_about_card():
    bullets = [line.strip() for line in ABOUT.read_text(encoding="utf-8").splitlines() if line.strip()]
    parts, y, i = [], 76, 0
    for bullet in bullets:
        for n, line in enumerate(wrap(bullet, 80, 3)):
            parts.append(f'\n  <text x="{20 if n == 0 else 44}" y="{y}" class="body fade" '
                         f'style="animation-delay:{i * 0.12:.2f}s">{escape(line)}</text>')
            y += 26
            i += 1
        y += 6
    body = '\n  <text x="20" y="38" class="title">👩‍💻 About me</text>' + "".join(parts)
    return svg(WIDTH, y - 6, body)


def make_stats_card(everything):
    tiles = [
        ("📦", len(everything), "repositories"),
        ("⭐", sum(repo["stargazers_count"] for repo in everything), "stars"),
        ("🐛", sum(repo["open_issues_count"] for repo in everything), "open issues & PRs"),
        ("🍴", sum(repo["forks_count"] for repo in everything), "forks"),
    ]
    tile_width, gap = 168, 16
    parts = ['\n  <text x="20" y="38" class="title">📊 My GitHub in numbers</text>']
    for i, (icon, number, label) in enumerate(tiles):
        x = 20 + i * (tile_width + gap)
        parts.append(f"""
  <g class="fade" style="animation-delay:{i * 0.15:.2f}s">
    <rect x="{x}" y="58" width="{tile_width}" height="92" rx="14" fill="{TILE}" stroke="{BORDER}"/>
    <text x="{x + 18}" y="102" class="num">{icon} {number}</text>
    <text x="{x + 18}" y="130" class="label">{escape(label)}</text>
  </g>""")
    return svg(WIDTH, 170, "".join(parts))


def make_heading(title):
    return svg(WIDTH, 56, f'\n  <text x="20" y="38" class="title">{escape(title)}</text>')


def text_width(text, size):
    """Rough width of text in pixels: capitals are wider than small letters."""
    return sum(size * (0.68 if char.isupper() else 0.55) for char in text)


def make_repo_card(repo, index):
    width, height, inset = 380, 162, 10   # inset lines the cards up with the stats tiles
    left = inset + 20
    lines = wrap(repo["description"] or "No description yet", 40, 2)
    description = "".join(f'\n    <text x="{left}" y="{68 + n * 20}" class="desc">{escape(line)}</text>'
                          for n, line in enumerate(lines))

    meta, x = [], left
    if repo["language"]:
        color = LANG_COLORS.get(repo["language"], MUTED)
        meta.append(f'<circle cx="{x + 5}" cy="123" r="5" fill="{color}"/>'
                    f'<text x="{x + 16}" y="128" class="meta">{escape(repo["language"])}</text>')
        x += 16 + text_width(repo["language"], 13) + 12
    meta.append(f'<text x="{x:.0f}" y="128" class="meta" style="fill:{STAR}">⭐ {repo["stargazers_count"]}</text>')
    x += 42
    meta.append(f'<text x="{x:.0f}" y="128" class="meta" style="fill:{ISSUE}">🐛 {repo["open_issues_count"]}</text>')
    x += 42
    meta.append(f'<text x="{x:.0f}" y="128" class="meta">Updated {time_ago(repo["pushed_at"])}</text>')

    body = f"""
  <g class="fade" style="animation-delay:{index * 0.12:.2f}s">
    <rect x="{inset}" y="1" width="{width - 2 * inset}" height="148" rx="16" fill="{TILE}" stroke="{BORDER}"/>
    <text x="{left}" y="38" class="name">{escape(repo["name"])}</text>{description}
    {"".join(meta)}
  </g>"""
    return svg(width, height, body, rounded_background=False)


# ---------------------------------------------------------------------- main

def write(name, content):
    (IMAGES / name).write_text(content, encoding="utf-8")
    return f"images/{name}"


def main():
    public, everything = load_repos()
    IMAGES.mkdir(exist_ok=True)
    for old_card in IMAGES.glob("repo-*.svg"):
        old_card.unlink()

    about = write("about.svg", make_about_card())
    stats = write("stats.svg", make_stats_card(everything))
    heading = write("heading-repos.svg", make_heading("🚀 What I've been working on"))

    newest = sorted(public, key=lambda repo: repo["pushed_at"], reverse=True)[:MAX_REPOS_IN_LIST]
    cards = []
    for index, repo in enumerate(newest):
        path = write(f"repo-{repo['name']}.svg", make_repo_card(repo, index))
        cards.append(f'<a href="{escape(repo["html_url"])}"><img src="{path}" alt="{escape(repo["name"])}" width="49%"></a>')
    repo_cards = "\n".join(cards) if cards else "<sub>No public repositories yet.</sub>"

    today = datetime.now(timezone.utc).strftime("%B %d, %Y")
    block = f"""<!-- STATS:START -->
<p align="center"><img src="{about}" alt="About me" width="100%"></p>

<p align="center"><img src="{stats}" alt="My GitHub in numbers" width="100%"></p>

<p align="center"><img src="{heading}" alt="What I've been working on" width="100%"></p>

<p align="center">
{repo_cards}
</p>

<p align="center"><sub>🤖 Automatically updated on {today} using the GitHub API</sub></p>
<!-- STATS:END -->"""

    readme = README.read_text(encoding="utf-8")
    updated = re.sub(r"<!-- STATS:START -->.*?<!-- STATS:END -->", lambda _: block, readme, flags=re.S)
    README.write_text(updated, encoding="utf-8")
    print(f"Done: counted {len(everything)} repositories, {len(public)} public ones, {len(cards)} cards.")


if __name__ == "__main__":
    main()
