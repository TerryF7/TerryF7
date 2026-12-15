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
      totalRepositoriesWithContributedCommits
    }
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


def fetch(year):
    # Match the calendar-year filter on the GitHub profile.
    result = subprocess.check_output([
        "gh", "api", "graphql", "-f", f"query={QUERY}",
        "-f", f"from={year}-01-01T00:00:00Z", "-f", f"to={year}-12-31T23:59:59Z",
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


def render(activity, shares, dark):
    ink, muted, line, accent = (
        ("#f0f6fc", "#abb9c9", "#303b48", "#79c0ff") if dark else
        ("#1f2937", "#526072", "#d8e0e8", "#0969da")
    )
    colors = ("#408bef", "#22b8a5", "#a885ef", "#8996a7")
    metrics = [
        (activity["contributionCalendar"]["totalContributions"], "Contributions"),
        (activity["totalCommitContributions"], "Commits"),
        (activity["totalRepositoriesWithContributedCommits"], "Repositories"),
    ]
    description = ", ".join(f"{n:,} {label.lower()}" for n, label in metrics)
    height = 259 if shares else 142
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 {height}" width="600" height="{height}" role="img" aria-labelledby="title desc">',
        '<title id="title">This year on GitHub</title>',
        f'<desc id="desc">{description}. Repositories count those with commits.</desc>',
        f'<g font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif" fill="{ink}">',
        f'<path d="M173 24h7l5-12 7 23 5-11h7" stroke="{accent}" stroke-width="2.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
        '<text x="215" y="31" font-size="24" font-weight="650">This year on GitHub</text>',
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
            f'<text x="14" y="166" font-size="20" font-weight="600">Languages</text>',
            '<clipPath id="bar"><rect x="14" y="180" width="572" height="10" rx="5"/></clipPath>',
        ])
        x = 14
        for index, (name, fraction) in enumerate(shares):
            width = 572 * fraction
            color = colors[index]
            position = round(300 + (index - (len(shares) - 1) / 2) * 148)
            svg.extend([
                f'<rect x="{x:.2f}" y="180" width="{width:.2f}" height="10" fill="{color}" clip-path="url(#bar)"/>',
                f'<g transform="translate({position} 220)" font-size="20" text-anchor="middle">',
                f'<text font-weight="550">{escape(name)}</text>',
                f'<circle cx="-35" cy="21" r="5" fill="{color}"/>',
                f'<text x="9" y="28" fill="{muted}">{fraction:.1%}</text></g>',
            ])
            x += width
    return "\n".join(svg + ["</g>", "</svg>", ""])


if __name__ == "__main__":
    year = datetime.now(timezone.utc).year
    user = fetch(year)
    shares = language_shares(user["repositories"])
    assets = Path(__file__).resolve().parents[1] / "assets"
    for theme in ("light", "dark"):
        graphic = render(user["contributionsCollection"], shares, theme == "dark")
        (assets / f"activity-{theme}.svg").write_text(graphic, encoding="utf-8")
