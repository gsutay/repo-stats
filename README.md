# repo-stats

**Usage statistics for my public projects: stars, forks, release downloads, and clone and view
traffic kept beyond GitHub's 14-day window.**

[![Update stats](https://github.com/gsutay/repo-stats/actions/workflows/update.yml/badge.svg)](https://github.com/gsutay/repo-stats/actions/workflows/update.yml)
[![CI](https://github.com/gsutay/repo-stats/actions/workflows/ci.yml/badge.svg)](https://github.com/gsutay/repo-stats/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/github/license/gsutay/repo-stats)](LICENSE)

GitHub shows clone and view traffic only to repository admins, and only for the last 14 days. A
daily workflow here archives it, so the history below keeps growing. It authenticates as a
**read-only GitHub App with a one-hour token**, not a personal access token: the pattern from
[github-app-ci-auth](https://github.com/gsutay/github-app-ci-auth), applied to my own account.

## Stats

<!-- STATS:START -->

_Last updated 2027-01-02 (UTC). Updated daily by [a workflow](.github/workflows/update.yml)._

| Repository | ⭐ Stars | 🍴 Forks | ⬇️ Release downloads | Clones (14 days / all time) | Views (14 days / all time) | Unique visitors (14 days) | Tracked since |
|---|--:|--:|--:|--:|--:|--:|---|
| [detect-secrets-enterprise](https://github.com/gsutay/detect-secrets-enterprise) | 1 | 0 | 9 | 19 / 86 | 2 / 6 | 2 | 2026-11-30 |
| [gh-cli-oauth-setup](https://github.com/gsutay/gh-cli-oauth-setup) | 1 | 0 | 10 | 13 / 67 | 3 / 4 | 3 | 2026-11-30 |
| [github-app-ci-auth](https://github.com/gsutay/github-app-ci-auth) | 1 | 0 | 0 | 25 / 81 | 1 / 2 | 1 | 2026-11-30 |
| [repo-stats](https://github.com/gsutay/repo-stats) | 1 | 0 | 0 | 256 / 387 | 6 / 13 | 1 | 2026-11-30 |
| **All** | **4** | **0** | **19** | **313 / 621** | **12 / 25** | **7** | |

### Daily views and clones, last 30 days (all repositories)

```mermaid
xychart-beta
  x-axis ["12-04", "12-05", "12-06", "12-07", "12-08", "12-09", "12-10", "12-11", "12-12", "12-13", "12-14", "12-15", "12-16", "12-17", "12-18", "12-19", "12-20", "12-21", "12-22", "12-23", "12-24", "12-25", "12-26", "12-27", "12-28", "12-29", "12-30", "12-31", "01-01", "01-02"]
  y-axis "count" 0 --> 181
  bar [0, 0, 0, 0, 0, 0, 0, 0, 0, 7, 1, 0, 5, 0, 0, 0, 4, 1, 1, 0, 0, 0, 3, 1, 1, 0, 1, 0, 0, 0]
  line [0, 0, 0, 0, 0, 0, 0, 0, 0, 181, 15, 27, 32, 32, 21, 23, 16, 21, 19, 26, 16, 12, 18, 49, 26, 20, 14, 19, 34, 0]
```

Bars: views. Line: clones.

<!-- STATS:END -->

"All time" means since tracking started. Unique visitors and cloners are GitHub's 14-day figures;
GitHub doesn't provide all-time uniques.

## How it works

```mermaid
flowchart LR
  S[Daily schedule] --> T[GitHub App token<br/>Administration: read, 1 hour]
  T --> L[List public, non-fork repos<br/>the app is installed on]
  L --> F[Fetch traffic, stars, forks,<br/>release downloads]
  F --> M[Merge into data/&lt;repo&gt;.json<br/>keeping days older than 14]
  M --> R[Render this README,<br/>badges/&lt;repo&gt;-*.json]
  R --> C[Commit with GITHUB_TOKEN]
```

- [scripts/update.py](scripts/update.py): standard-library Python; fetch, merge, render.
- [tests/test_update.py](tests/test_update.py): merge, privacy filter, rendering, and a full run against a fake API.
- **Privacy:** only public, non-fork, non-archived repositories are ever recorded. If a repository
  becomes private, its history and badges are deleted on the next run, so its name never stays here.

## Badges for other READMEs

Each tracked repository gets [shields.io endpoint](https://shields.io/badges/endpoint-badge) badges:

```markdown
![clones](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/gsutay/repo-stats/main/badges/REPO-clones.json)
![views](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/gsutay/repo-stats/main/badges/REPO-views.json)
```

## Set it up for your own account (about 10 minutes)

1. **Fork or copy this repository** and clear `data/` and `badges/`.
2. **Create a GitHub App** on your account: <https://github.com/settings/apps/new>
   - Name: anything unique, for example `<you>-repo-stats`. Homepage URL: your copy of this repository.
   - **Webhook:** uncheck **Active**.
   - **Repository permissions:** **Administration: Read-only** (the traffic API requires it).
     Metadata: Read-only is added automatically. Nothing else.
   - **Where can this app be installed:** Only on this account. Click **Create GitHub App**.
3. **Store its credentials** in your copy (the key goes straight from the file into the secret):
   ```bash
   gh variable set STATS_APP_CLIENT_ID --repo <you>/repo-stats --body "<the app's Client ID>"
   # On the app's page: Private keys → Generate a private key (downloads a .pem file)
   gh secret set STATS_APP_PRIVATE_KEY --repo <you>/repo-stats < ~/Downloads/<app>.private-key.pem
   rm ~/Downloads/<app>.private-key.pem
   ```
4. **Install the app:** app page → **Install App** → your account → **Only select repositories** →
   pick the public repositories to track. (Private repositories are skipped even if selected, but
   selecting only what you track keeps the key's reach small.)
5. **Run it:** Actions → **Update stats** → **Run workflow**. It then runs daily at 06:17 UTC.

Don't put a branch ruleset on `main` that blocks the workflow's own commits, or give
`github-actions[bot]` a bypass.

## License

[MIT](LICENSE) © Gene Sutay
