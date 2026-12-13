#!/usr/bin/env python3
"""Archive GitHub traffic for public repositories and render a stats page and badges.

GitHub keeps clone and view traffic for only 14 days, and only repository admins can see it. This
script runs daily in GitHub Actions with a GitHub App token (Administration: read, which the
traffic API requires), merges each day's counts into data/<repo>.json so history is kept forever,
records stars, forks and release downloads, then regenerates:

  - README.md, between the STATS markers
  - badges/<repo>-clones.json and badges/<repo>-views.json (shields.io endpoint badges)

Only public, non-fork repositories are ever written, so a private repository's name never
appears here even if the app can see it.

Environment: GH_TOKEN (required), OWNER (default: gsutay), GITHUB_API_URL (default: api.github.com).
Standard library only.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
BADGES = ROOT / 'badges'
README = ROOT / 'README.md'
START, END = '<!-- STATS:START -->', '<!-- STATS:END -->'
REPO_NAME = re.compile(r'[A-Za-z0-9_.-]{1,100}')
CHART_DAYS = 30


# ---------------------------------------------------------------- GitHub API

class GitHub:
    def __init__(self, token, api='https://api.github.com'):
        if not api.startswith('https://'):
            raise SystemExit('GITHUB_API_URL must use HTTPS')
        self.token, self.api = token, api.rstrip('/')

    def get(self, path):
        request = urllib.request.Request(self.api + path, headers={
            'Authorization': 'Bearer ' + self.token,
            'Accept': 'application/vnd.github+json',
            'X-GitHub-Api-Version': '2022-11-28',
            'User-Agent': 'repo-stats'})
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)

    def paginate(self, path, key=None):
        items, page = [], 1
        while True:
            sep = '&' if '?' in path else '?'
            data = self.get(f'{path}{sep}per_page=100&page={page}')
            rows = data[key] if key else data
            items += rows
            if len(rows) < 100 or page >= 50:
                return items
            page += 1


def tracked_repositories(installation_repos, owner):
    """Public, non-fork, non-archived repositories of owner, sorted by name."""
    keep = [r for r in installation_repos
            if r.get('owner', {}).get('login', '').lower() == owner.lower()
            and not r.get('private', True) and r.get('visibility', 'public') == 'public'
            and not r.get('fork') and not r.get('archived')
            and REPO_NAME.fullmatch(r.get('name', ''))]
    return sorted(keep, key=lambda r: r['name'].lower())


def no_longer_public(installation_repos, tracked):
    """Names with stored history that should be removed: installed but no longer tracked."""
    keep = {r['name'] for r in tracked}
    stored = {p.stem for p in DATA.glob('*.json')}
    return sorted(stored & ({r.get('name', '') for r in installation_repos} - keep))


def fetch(gh, owner, repo):
    """Everything recorded for one repository on one run."""
    base = f'/repos/{owner}/{repo["name"]}'
    releases = gh.paginate(f'{base}/releases')
    return {
        'clones': gh.get(f'{base}/traffic/clones'),
        'views': gh.get(f'{base}/traffic/views'),
        'referrers': gh.get(f'{base}/traffic/popular/referrers'),
        'snapshot': {
            'stars': repo.get('stargazers_count', 0),
            'forks': repo.get('forks_count', 0),
            'watchers': repo.get('subscribers_count', repo.get('watchers_count', 0)),
            'open_issues': repo.get('open_issues_count', 0),
            'release_downloads': sum(a.get('download_count', 0) for r in releases for a in r.get('assets', [])),
        },
    }


# ---------------------------------------------------------------- history

def day(timestamp):
    return timestamp[:10]


def merge(history, fetched, today):
    """Merge one run into a repository's history. Days inside the 14-day window are overwritten
    with GitHub's latest numbers (today's count grows during the day); older days are kept."""
    history = {'clones': {}, 'views': {}, 'snapshots': {}, 'referrers': [], **history}
    for kind in ('clones', 'views'):
        response = fetched[kind]
        for row in response.get(kind, []):
            history[kind][day(row['timestamp'])] = {'count': row['count'], 'uniques': row['uniques']}
        history[f'{kind}_14d'] = {'count': response.get('count', 0), 'uniques': response.get('uniques', 0)}
    history['snapshots'][today] = fetched['snapshot']
    history['referrers'] = [{'referrer': r['referrer'], 'count': r['count'], 'uniques': r['uniques']}
                            for r in fetched.get('referrers', [])][:10]
    for kind in ('clones', 'views', 'snapshots'):
        history[kind] = dict(sorted(history[kind].items()))
    return history


def totals(history):
    latest = list(history['snapshots'].values())[-1] if history['snapshots'] else {}
    first = next(iter(sorted({*history['clones'], *history['views'], *history['snapshots']})), None)
    return {
        'clones_total': sum(v['count'] for v in history['clones'].values()),
        'views_total': sum(v['count'] for v in history['views'].values()),
        'clones_14d': history.get('clones_14d', {}).get('count', 0),
        'cloners_14d': history.get('clones_14d', {}).get('uniques', 0),
        'views_14d': history.get('views_14d', {}).get('count', 0),
        'visitors_14d': history.get('views_14d', {}).get('uniques', 0),
        'since': first,
        **{k: latest.get(k, 0) for k in ('stars', 'forks', 'watchers', 'release_downloads')},
    }


# ---------------------------------------------------------------- rendering

def compact(n):
    return f'{n / 1000:.1f}k'.replace('.0k', 'k') if n >= 1000 else str(n)


def badge(label, value, color='blue'):
    return {'schemaVersion': 1, 'label': label, 'message': compact(value), 'color': color}


def daily_series(histories, kind, end, days=CHART_DAYS):
    dates = [(end - dt.timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]
    return dates, [sum(h[kind].get(d, {}).get('count', 0) for h in histories.values()) for d in dates]


def render(owner, histories, today):
    rows = {name: totals(h) for name, h in histories.items()}
    updated = f'_Last updated {today} (UTC). Updated daily by [a workflow](.github/workflows/update.yml)._'
    lines = [START, '', updated, '']
    if not rows:
        lines += ['No public repositories tracked yet.', '', END]
        return '\n'.join(lines)
    lines += [
        '| Repository | ⭐ Stars | 🍴 Forks | ⬇️ Release downloads | Clones (14 days / all time) '
        '| Views (14 days / all time) | Unique visitors (14 days) | Tracked since |',
        '|---|--:|--:|--:|--:|--:|--:|---|',
    ]
    for name, t in rows.items():
        lines.append(f'| [{name}](https://github.com/{owner}/{name}) | {t["stars"]} | {t["forks"]} | '
                     f'{t["release_downloads"]} | {t["clones_14d"]} / {t["clones_total"]} | '
                     f'{t["views_14d"]} / {t["views_total"]} | {t["visitors_14d"]} | {t["since"] or "-"} |')
    s = {k: sum(t[k] for t in rows.values()) for k in
         ('stars', 'forks', 'release_downloads', 'clones_14d', 'clones_total',
          'views_14d', 'views_total', 'visitors_14d')}
    lines.append(f'| **All** | **{s["stars"]}** | **{s["forks"]}** | **{s["release_downloads"]}** | '
                 f'**{s["clones_14d"]} / {s["clones_total"]}** | **{s["views_14d"]} / {s["views_total"]}** | '
                 f'**{s["visitors_14d"]}** | |')
    end = dt.date.fromisoformat(today)
    dates, views = daily_series(histories, 'views', end)
    _, clones = daily_series(histories, 'clones', end)
    top = max(views + clones + [1])
    lines += ['', f'### Daily views and clones, last {CHART_DAYS} days (all repositories)', '',
              '```mermaid', 'xychart-beta',
              f'  x-axis [{", ".join(chr(34) + d[5:] + chr(34) for d in dates)}]',
              f'  y-axis "count" 0 --> {top}',
              f'  bar [{", ".join(map(str, views))}]',
              f'  line [{", ".join(map(str, clones))}]',
              '```', '', 'Bars: views. Line: clones.', '', END]
    return '\n'.join(lines)


def replace_section(text, section):
    if START in text and END in text:
        return text[:text.index(START)] + section + text[text.index(END) + len(END):]
    return text.rstrip('\n') + '\n\n' + section + '\n'


# ---------------------------------------------------------------- main

def write_json(path, data):
    path.write_bytes((json.dumps(data, indent=2, sort_keys=True) + '\n').encode('utf-8'))


def main():
    token = os.environ.get('GH_TOKEN')
    if not token:
        print('::error::GH_TOKEN is not set', file=sys.stderr)
        return 1
    owner = os.environ.get('OWNER', 'gsutay')
    gh = GitHub(token, os.environ.get('GITHUB_API_URL', 'https://api.github.com'))
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    DATA.mkdir(exist_ok=True)
    BADGES.mkdir(exist_ok=True)
    try:
        installed = gh.paginate('/installation/repositories', 'repositories')
    except urllib.error.HTTPError as exc:
        print(f'::error::Could not list the app installation\'s repositories (HTTP {exc.code})', file=sys.stderr)
        return 1
    repos = tracked_repositories(installed, owner)
    for name in no_longer_public(installed, repos):
        # A repository that turned private (or was archived) must not keep its name here.
        for path in (DATA / f'{name}.json', BADGES / f'{name}-clones.json', BADGES / f'{name}-views.json'):
            path.unlink(missing_ok=True)
    failed = []
    for repo in repos:
        path = DATA / f'{repo["name"]}.json'
        history = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        try:
            history = merge(history, fetch(gh, owner, repo), today)
        except urllib.error.HTTPError as exc:
            # 403 means the app lacks Administration: read on this repository.
            print(f'::warning::{repo["name"]}: HTTP {exc.code}; keeping existing history', file=sys.stderr)
            failed.append(repo['name'])
            continue
        write_json(path, history)
        t = totals(history)
        write_json(BADGES / f'{repo["name"]}-clones.json', badge('clones', t['clones_total']))
        write_json(BADGES / f'{repo["name"]}-views.json', badge('views', t['views_total']))
        print(f'{repo["name"]}: {t["clones_total"]} clones, {t["views_total"]} views recorded')
    tracked = {p.stem for p in DATA.glob('*.json')}
    public = {r['name'] for r in repos}
    histories = {name: json.loads((DATA / f'{name}.json').read_text(encoding='utf-8'))
                 for name in sorted(tracked & public, key=str.lower)}
    page = replace_section(README.read_text(encoding='utf-8'), render(owner, histories, today))
    README.write_bytes(page.encode('utf-8'))
    return 1 if failed and len(failed) == len(repos) else 0


if __name__ == '__main__':
    sys.exit(main())
