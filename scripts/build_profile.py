"""Draw the 3D contribution cards and rebuild the starred-repo table.

Runs in GitHub Actions with GITHUB_TOKEN. `--placeholder` draws empty cards offline.
"""
import datetime as dt
import json
import math
import os
import re
import sys
import urllib.request
from pathlib import Path

USER = 'sjapanjots'
ROOT = Path(__file__).resolve().parent.parent

# First match wins, so keep the specific categories above the broad ones.
CATEGORIES = [
    ('ai-agents', '🤖 AI Agents & Coding', 'agent agents mcp claude codex copilot'),
    ('ai-ml', '🧠 AI & Machine Learning', 'ai llm gpt machine-learning deep-learning neural model rag'),
    ('security', '🔐 Security & Privacy', 'security privacy auth encryption pentest ctf'),
    ('data', '🗄 Data & Databases', 'database sql data analytics visualization'),
    ('devops', '🚀 Systems, Cloud & DevOps', 'docker kubernetes devops cloud linux infrastructure'),
    ('design', '🎨 UI & Design', 'ui ux design css tailwind icons fonts animation'),
    ('media', '🎬 Media, Games & 3D', 'video image audio music game games 3d graphics'),
    ('web', '🧱 Web & Mobile', 'web react nextjs vue svelte android ios flutter frontend backend api'),
    ('learning', '📚 Learning & Lists', 'awesome tutorial course learn learning roadmap book interview'),
    ('tools', '⌨️ Developer Tools', 'cli terminal editor git tool tools compiler library'),
    ('other', '🗂 Everything Else', ''),
]

THEMES = {
    'dark': ('#131822', '#f4f7fb', '#a8b3c5', '#2a323e',
             ['#222e36', '#215333', '#2d8240', '#39ac52', '#5bd969', '#92ef88']),
    'light': ('#ffffff', '#1f2328', '#59636e', '#dce2e8',
              ['#e8ecf1', '#a4e9b2', '#65d783', '#36b95e', '#209447', '#117339']),
}


def api(url, body=None):
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body else None,
        headers={'Authorization': f"Bearer {os.environ['GITHUB_TOKEN']}",
                 'Accept': 'application/vnd.github+json',
                 'User-Agent': 'profile-readme'},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def calendar():
    query = '''query($login: String!) { user(login: $login) { contributionsCollection {
      contributionCalendar { weeks { contributionDays { date contributionCount } } } } } }'''
    reply = api('https://api.github.com/graphql', {'query': query, 'variables': {'login': USER}})
    if reply.get('errors'):
        raise RuntimeError(reply['errors'])
    weeks = reply['data']['user']['contributionsCollection']['contributionCalendar']['weeks']
    return [(dt.date.fromisoformat(d['date']), d['contributionCount'])
            for week in weeks for d in week['contributionDays']]


def empty_calendar():
    today = dt.date.today()
    start = today - dt.timedelta(days=364)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)  # back to a Sunday
    return [(start + dt.timedelta(days=i), 0) for i in range((today - start).days + 1)]


def shade(colour, factor):
    return '#' + ''.join(f'{round(int(colour[i:i + 2], 16) * factor):02x}' for i in (1, 3, 5))


def card(days, theme):
    background, text_colour, muted, line, colours = THEMES[theme]
    total = sum(count for _, count in days)
    best_day, best = max(days, key=lambda day: day[1])
    active = sum(1 for _, count in days if count)
    streak = longest = 0
    for _, count in days:
        streak = streak + 1 if count else 0
        longest = max(longest, streak)

    def label(x, y, value, size=11, colour=muted, weight=400, anchor='start'):
        return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{colour}" '
                f'font-weight="{weight}" text-anchor="{anchor}">{value}</text>')

    title = f'{total:,} GitHub contributions by @{USER}'
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="680" height="456" viewBox="0 0 680 456" '
        f'role="img" aria-label="{title}">',
        f'<title>{title}</title>',
        f'<rect x=".5" y=".5" width="679" height="455" rx="12" fill="{background}" stroke="{line}"/>',
        '<g font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif">',
        label(24, 31, 'GitHub contributions', 16, text_colour, 600),
        label(656, 30, f'{days[0][0]:%b %d, %Y} – {days[-1][0]:%b %d, %Y}', anchor='end'),
    ]
    # Square-root heights keep quiet days visible next to busy ones.
    ratios = [math.sqrt(count / best) if best else 0 for _, count in days]
    # Tallest column that still clears the header.
    height = min([101] + [(31 + 5 * (i // 7 + i % 7)) / r for i, r in enumerate(ratios) if r])
    for i, ratio in enumerate(ratios):
        week, weekday = divmod(i, 7)
        x, y = 110 + 10 * (week - weekday), 88 + 5 * (week + weekday)
        h = 4 + round(height * ratio)
        colour = colours[math.ceil(5 * ratio)]
        out.append(
            f'<g transform="translate({x} {y - h})">'
            f'<path fill="{shade(colour, .76)}" d="M-10 0l10 5v{h}l-10 -5Z"/>'
            f'<path fill="{shade(colour, .59)}" d="M0 5l10 -5v{h}l-10 5Z"/>'
            f'<path fill="{colour}" d="M0 -5l10 5 -10 5 -10 -5Z"/></g>')
    out.append(f'<path stroke="{line}" d="M24 393h632"/>')
    stats = [(24, 'Contributions', f'{total:,}'),
             (198, 'Active days', active),
             (356, f'Best day · {best_day:%b %d}' if best else 'Best day', best),
             (514, 'Longest streak', f'{longest} days')]
    for x, name, value in stats:
        out.append(label(x, 415, name, weight=500))
        out.append(label(x, 438, value, 17, colours[5] if x == 24 else text_colour, 600))
    return '\n'.join(out) + '\n</g></svg>\n'


def write_cards(days):
    folder = ROOT / 'assets' / 'contributions'
    folder.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        (folder / f'{theme}.svg').write_text(card(days, theme), encoding='utf-8')


def starred():
    repos, page = [], 1
    while True:
        batch = api(f'https://api.github.com/users/{USER}/starred?per_page=100&page={page}')
        repos += [r for r in batch if not r['private']]
        if len(batch) < 100:
            return repos
        page += 1


def category(repo):
    words = set(repo.get('topics') or [])
    text = f"{repo['name']} {repo.get('description') or ''}".lower()
    words |= set(re.findall(r'[a-z0-9]+(?:-[a-z0-9]+)*', text))
    words |= {part for word in words for part in word.split('-')}
    for slug, _, keywords in CATEGORIES:
        if words & set(keywords.split()):
            return slug
    return 'other'


def clean(value):
    """Make a third-party description safe to place in Markdown."""
    value = ' '.join((value or '').split())
    value = value.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    return re.sub(r'([\\`*_\[\]|])', r'\\\1', value)


def write_stars(repos):
    folder = ROOT / 'docs' / 'stars'
    folder.mkdir(parents=True, exist_ok=True)
    groups = {slug: [] for slug, _, _ in CATEGORIES}
    for repo in repos:
        groups[category(repo)].append(repo)

    rows = []
    for slug, title, _ in CATEGORIES:
        page = folder / f'{slug}.md'
        members = sorted(groups[slug], key=lambda r: r['full_name'].lower())
        if not members:
            page.unlink(missing_ok=True)
            continue
        lines = [f"- [{r['full_name']}]({r['html_url']}) — {clean(r.get('description'))}" for r in members]
        page.write_text(f'# {title}\n\n' + '\n'.join(lines) + '\n', encoding='utf-8')
        focus = ', '.join(r['name'] for r in sorted(members, key=lambda r: -r['stargazers_count'])[:3])
        rows.append(f'| [{title}](docs/stars/{slug}.md) | {len(members)} | {clean(focus)} |')

    body = (f'{len(repos):,} public repositories · {len(rows)} categories · '
            f'[All stars](https://github.com/{USER}?tab=stars)')
    if rows:
        body += '\n\n| Category | Repos | Highlights |\n| --- | ---: | --- |\n' + '\n'.join(rows)
    readme = ROOT / 'README.md'
    text = readme.read_text(encoding='utf-8')
    block = f'<!-- starred-repos-start -->\n## ⭐ Starred Repos\n\n{body}\n<!-- starred-repos-end -->'
    text, found = re.subn(r'<!-- starred-repos-start -->.*?<!-- starred-repos-end -->',
                          lambda _: block, text, flags=re.S)
    if found != 1:
        raise RuntimeError('README.md must contain one starred-repos marker pair')
    readme.write_text(text, encoding='utf-8')


if __name__ == '__main__':
    if '--placeholder' in sys.argv:
        write_cards(empty_calendar())
    else:
        days, repos = calendar(), starred()  # fetch both before writing anything
        write_cards(days)
        write_stars(repos)
