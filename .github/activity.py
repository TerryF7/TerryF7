"""Build the profile graphic with Python 3 and an authenticated GitHub CLI."""

from collections import Counter
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import subprocess


QUERY = """
query($from: DateTime!, $to: DateTime!) {
  user(login: "TerryF7") {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { totalContributions }
      totalCommitContributions
    }
    # Match the GitHub profile UI's contribution types, including owned repos.
    repositoriesContributedTo(
      first: 1
      includeUserRepositories: true
      contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]
    ) { totalCount }
    repositories(first: 100, privacy: PUBLIC, isFork: false, ownerAffiliations: [OWNER]) {
      pageInfo { hasNextPage }
      nodes {
        languages(first: 100, orderBy: {field: SIZE, direction: DESC}) {
          totalSize
          edges { size node { name } }
        }
      }
    }
  }
}
"""


def fetch(now):
    # A rolling calendar year ends at the instant this snapshot is generated.
    start = now.replace(year=now.year - 1, day=28 if (now.month, now.day) == (2, 29) else now.day)
    result = subprocess.check_output([
        "gh", "api", "graphql", "-f", f"query={QUERY}",
        "-f", f"from={start:%Y-%m-%dT%H:%M:%SZ}", "-f", f"to={now:%Y-%m-%dT%H:%M:%SZ}",
    ])
    return json.loads(result)["data"]["user"]


def language_shares(repos):
    if repos["pageInfo"]["hasNextPage"]:
        raise ValueError("Paginate repositories before publishing language shares")
    sizes = Counter()
    total = 0
    for repo in repos["nodes"]:
        languages = repo["languages"]
        total += languages["totalSize"]
        for edge in languages["edges"]:
            sizes[edge["node"]["name"]] += edge["size"]
    top = sizes.most_common(3)
    remaining = total - sum(size for _, size in top)
    if remaining:
        top.append(("Other", remaining))
    return [(name, size / total) for name, size in top if size]


# Monochrome brand paths from https://github.com/simple-icons/simple-icons (CC0).
ICONS = json.loads(Path(__file__).with_name("language-icons.json").read_text())


def render(user, shares, dark):
    ink, muted, line, accent = (
        ("#f0f6fc", "#abb9c9", "#303b48", "#79c0ff") if dark else
        ("#1f2937", "#526072", "#d8e0e8", "#0969da")
    )
    colors = ("#408bef", "#22b8a5", "#a885ef", "#8996a7")
    activity = user["contributionsCollection"]
    metrics = [
        (activity["contributionCalendar"]["totalContributions"], "Contributions"),
        (activity["totalCommitContributions"], "Commits"),
        (user["repositoriesContributedTo"]["totalCount"], "Repositories"),
    ]
    description = ", ".join(f"{n:,} {label.lower()}" for n, label in metrics)
    height = 282 if shares else 142
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 {height}" width="600" height="{height}" role="img" aria-labelledby="title desc">',
        '<title id="title">The past year on GitHub</title>',
        f'<desc id="desc">{description}. Repository count follows GitHub Activity overview for the account generating this graphic.</desc>',
        f'<g font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif" fill="{ink}">',
        f'<path d="M144 24h7l5-12 7 23 5-11h7" stroke="{accent}" stroke-width="2.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
        '<text x="186" y="31" font-size="24" font-weight="650">The past year on GitHub</text>',
    ]
    for x in (200, 400):
        svg.append(f'<path d="M{x} 61v58" stroke="{line}"/>')
    for x, (value, label) in zip((100, 300, 500), metrics):
        svg.extend([
            f'<text x="{x}" y="94" fill="{accent}" font-size="46" font-weight="700" text-anchor="middle">{value:,}</text>',
            f'<text x="{x}" y="123" fill="{muted}" font-size="21" text-anchor="middle">{label}</text>',
        ])
    if shares:
        svg.extend([
            '<text x="14" y="169" font-size="20" font-weight="600">Languages</text>',
            '<clipPath id="bar"><rect x="14" y="183" width="572" height="10" rx="5"/></clipPath>',
        ])
        x = 14
        for index, (name, fraction) in enumerate(shares):
            width = 572 * fraction
            color = colors[index]
            position = round(300 + (index - (len(shares) - 1) / 2) * 148)
            icon = ICONS.get(name)
            logo = (f'<path d="{icon}" fill="{color}"/>' if icon else
                    f'<path d="M8 5 1 12l7 7m8-14 7 7-7 7M14 3l-4 18" stroke="{color}" stroke-width="2.5" fill="none"/>')
            svg.extend([
                f'<rect x="{x:.2f}" y="183" width="{width:.2f}" height="10" fill="{color}" clip-path="url(#bar)"/>',
                f'<g transform="translate({position} 226)" font-size="20" text-anchor="middle">',
                f'<g transform="translate(-11 -22) scale(.92)">{logo}</g>',
                f'<text y="22" font-size="18" font-weight="550">{escape(name)}</text>',
                f'<text y="44" font-size="18" fill="{muted}">{fraction:.1%}</text></g>',
            ])
            x += width
    return "\n".join(svg + ["</g>", "</svg>", ""])


if __name__ == "__main__":
    user = fetch(datetime.now(timezone.utc))
    shares = language_shares(user["repositories"])
    assets = Path(__file__).resolve().parents[1] / "assets"
    for theme in ("light", "dark"):
        graphic = render(user, shares, theme == "dark")
        (assets / f"activity-{theme}.svg").write_text(graphic, encoding="utf-8")
