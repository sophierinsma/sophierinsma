"""Updates the profile with data from the GitHub API.

The script fetches your repositories, counts stars and open issues, draws
a card from that (stats.svg) and puts a list of your latest repositories
in README.md, between <!-- STATS:START --> and <!-- STATS:END -->.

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
CARD = ROOT / "stats.svg"
MAX_REPOS_IN_LIST = 6

LANG_COLORS = {
    "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "Python": "#3572A5",
    "HTML": "#e34c26", "CSS": "#563d7c", "Java": "#b07219", "C#": "#178600",
    "C++": "#f34b7d", "PHP": "#4F5D95", "Go": "#00ADD8", "Rust": "#dea584",
    "Shell": "#89e051", "Vue": "#41b883", "Kotlin": "#A97BFF", "Swift": "#F05138",
}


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


def time_ago(iso_date):
    pushed = datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
    seconds = (datetime.now(timezone.utc) - pushed).total_seconds()
    for size, unit in [(31536000, "year"), (2592000, "month"), (604800, "week"),
                       (86400, "day"), (3600, "hour")]:
        n = int(seconds // size)
        if n >= 1:
            return f"{n} {unit}{'' if n == 1 else 's'} ago"
    return "just now"


def make_card(everything):
    tiles = [
        ("📦", len(everything), "repositories"),
        ("⭐", sum(repo["stargazers_count"] for repo in everything), "stars"),
        ("🐛", sum(repo["open_issues_count"] for repo in everything), "open issues & PRs"),
        ("🍴", sum(repo["forks_count"] for repo in everything), "forks"),
    ]
    width, tile_width, gap = 760, 168, 16
    parts = []
    for i, (icon, number, label) in enumerate(tiles):
        x = 20 + i * (tile_width + gap)
        parts.append(f"""
    <g class="tile" style="animation-delay:{i * 0.15:.2f}s">
      <rect x="{x}" y="58" width="{tile_width}" height="92" rx="14" fill="#161b22" stroke="#30363d"/>
      <text x="{x + 18}" y="102" class="num">{icon} {number}</text>
      <text x="{x + 18}" y="130" class="label">{escape(label)}</text>
    </g>""")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="170" viewBox="0 0 {width} 170">
  <style>
    .title {{ font: 700 20px 'Segoe UI', system-ui, sans-serif; fill: url(#gradient); }}
    .num {{ font: 700 28px 'Segoe UI', system-ui, sans-serif; fill: #e6edf3; }}
    .label {{ font: 400 14px 'Segoe UI', system-ui, sans-serif; fill: #8b949e; }}
    .tile {{ opacity: 0; animation: fadeIn 0.6s ease forwards; }}
    @keyframes fadeIn {{ from {{ opacity: 0; transform: translateY(10px); }} to {{ opacity: 1; transform: none; }} }}
  </style>
  <defs>
    <linearGradient id="gradient" x1="0" x2="1">
      <stop offset="0" stop-color="#a371f7"/><stop offset="1" stop-color="#3fb9a2"/>
    </linearGradient>
  </defs>
  <rect width="{width}" height="170" rx="18" fill="#0d1117"/>
  <text x="20" y="38" class="title">My GitHub in numbers</text>{"".join(parts)}
</svg>
"""


def make_repo_list(public):
    newest = sorted(public, key=lambda repo: repo["pushed_at"], reverse=True)[:MAX_REPOS_IN_LIST]
    if not newest:
        return "_No public repositories yet._"

    rows = ["| Repository | Language | ⭐ | 🐛 | Updated |", "|---|---|:-:|:-:|---|"]
    for repo in newest:
        description = (repo["description"] or "").replace("|", "\\|")
        name = f"[**{repo['name']}**]({repo['html_url']})"
        if description:
            name += f"<br><sub>{escape(description)}</sub>"
        language = repo["language"]
        if language:
            color = LANG_COLORS.get(language, "#8b949e").lstrip("#")
            label = language.replace("-", "--")
            language_cell = f'<img src="https://img.shields.io/badge/-{label}-{color}?style=flat-square" alt="{escape(language)}">'
        else:
            language_cell = "–"
        rows.append(f"| {name} | {language_cell} | {repo['stargazers_count']} | "
                    f"{repo['open_issues_count']} | {time_ago(repo['pushed_at'])} |")
    return "\n".join(rows)


def main():
    public, everything = load_repos()
    CARD.write_text(make_card(everything), encoding="utf-8")

    today = datetime.now(timezone.utc).strftime("%B %d, %Y")
    block = f"""<!-- STATS:START -->
<p align="center"><img src="stats.svg" alt="My GitHub in numbers" width="100%"></p>

### 🚀 What I've been working on

{make_repo_list(public)}

<sub>🤖 Automatically updated on {today} using the GitHub API</sub>
<!-- STATS:END -->"""

    readme = README.read_text(encoding="utf-8")
    updated = re.sub(r"<!-- STATS:START -->.*?<!-- STATS:END -->", lambda _: block, readme, flags=re.S)
    README.write_text(updated, encoding="utf-8")
    print(f"Done: counted {len(everything)} repositories, {len(public)} public ones in the list.")


if __name__ == "__main__":
    main()
