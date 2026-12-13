import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('update', ROOT / 'scripts' / 'update.py')
update = importlib.util.module_from_spec(spec)
spec.loader.exec_module(update)


def repo(name, private=False, fork=False, archived=False, owner='gsutay', **extra):
    return {'name': name, 'private': private, 'visibility': 'private' if private else 'public',
            'fork': fork, 'archived': archived, 'owner': {'login': owner}, **extra}


def traffic(kind, days, total=None, uniques=None):
    rows = [{'timestamp': f'{d}T00:00:00Z', 'count': c, 'uniques': u} for d, c, u in days]
    return {'count': total if total is not None else sum(r['count'] for r in rows),
            'uniques': uniques if uniques is not None else sum(r['uniques'] for r in rows), kind: rows}


def fetched(clones=(), views=(), stars=1, downloads=0):
    return {'clones': traffic('clones', clones), 'views': traffic('views', views),
            'referrers': [{'referrer': 'github.com', 'count': 3, 'uniques': 2}],
            'snapshot': {'stars': stars, 'forks': 0, 'watchers': 1, 'open_issues': 0, 'release_downloads': downloads}}


class SelectionTests(unittest.TestCase):
    def test_only_public_non_fork_active_repositories_of_owner(self):
        repos = [repo('b-public'), repo('A-public'), repo('secret', private=True), repo('fork', fork=True),
                 repo('old', archived=True), repo('theirs', owner='someone'), repo('bad name')]
        self.assertEqual([r['name'] for r in update.tracked_repositories(repos, 'GSUTAY')], ['A-public', 'b-public'])

    def test_private_repository_history_is_scheduled_for_removal(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(update, 'DATA', Path(tmp)):
            for name in ('went-private', 'still-public', 'uninstalled'):
                (Path(tmp) / f'{name}.json').write_text('{}', encoding='utf-8')
            installed = [repo('went-private', private=True), repo('still-public')]
            tracked = update.tracked_repositories(installed, 'gsutay')
            self.assertEqual(update.no_longer_public(installed, tracked), ['went-private'])


class MergeTests(unittest.TestCase):
    def test_history_survives_the_14_day_window_and_today_is_overwritten(self):
        h = update.merge({}, fetched(clones=[('2026-12-01', 5, 2), ('2026-12-02', 1, 1)]), '2026-12-02')
        # Next run: 12-01 has dropped out of GitHub's window, 12-02 grew, 12-03 is new.
        h = update.merge(h, fetched(clones=[('2026-12-02', 4, 3), ('2026-12-03', 2, 2)]), '2026-12-03')
        self.assertEqual(h['clones'], {'2026-12-01': {'count': 5, 'uniques': 2},
                                       '2026-12-02': {'count': 4, 'uniques': 3},
                                       '2026-12-03': {'count': 2, 'uniques': 2}})
        self.assertEqual(update.totals(h)['clones_total'], 11)
        self.assertEqual(update.totals(h)['clones_14d'], 6)
        self.assertEqual(update.totals(h)['since'], '2026-12-01')
        self.assertEqual(list(h['snapshots']), ['2026-12-02', '2026-12-03'])

    def test_latest_snapshot_wins(self):
        h = update.merge({}, fetched(stars=1, downloads=10), '2026-12-01')
        h = update.merge(h, fetched(stars=7, downloads=42), '2026-12-02')
        t = update.totals(h)
        self.assertEqual((t['stars'], t['release_downloads']), (7, 42))

    def test_empty_history_totals(self):
        t = update.totals(update.merge({}, fetched(), '2026-12-01'))
        self.assertEqual((t['clones_total'], t['views_total'], t['since']), (0, 0, '2026-12-01'))


class RenderTests(unittest.TestCase):
    def test_table_chart_and_markers(self):
        histories = {'tool': update.merge({}, fetched(clones=[('2026-12-10', 3, 1)], views=[('2026-12-11', 9, 4)],
                                                      stars=5), '2026-12-12')}
        page = update.render('gsutay', histories, '2026-12-12')
        self.assertTrue(page.startswith(update.START) and page.endswith(update.END))
        self.assertIn('[tool](https://github.com/gsutay/tool) | 5 |', page)
        self.assertIn('| **All** | **5** |', page)
        self.assertIn('xychart-beta', page)
        self.assertIn('"12-11"', page)

    def test_replace_section_keeps_surrounding_text(self):
        text = f'intro\n{update.START}\nold\n{update.END}\noutro\n'
        self.assertEqual(update.replace_section(text, f'{update.START}new{update.END}'),
                         f'intro\n{update.START}new{update.END}\noutro\n')
        self.assertIn('new', update.replace_section('no markers', f'{update.START}new{update.END}'))

    def test_badges(self):
        self.assertEqual(update.badge('clones', 1234)['message'], '1.2k')
        self.assertEqual(update.badge('views', 2000)['message'], '2k')
        self.assertEqual(update.badge('views', 7)['message'], '7')


class MainTests(unittest.TestCase):
    def test_end_to_end_with_fake_api(self):
        responses = {
            '/installation/repositories?per_page=100&page=1': {'repositories': [
                repo('tool', stargazers_count=3, forks_count=1, subscribers_count=2),
                repo('private-thing', private=True)]},
            '/repos/gsutay/tool/releases?per_page=100&page=1': [
                {'assets': [{'download_count': 4}, {'download_count': 6}]}],
            '/repos/gsutay/tool/traffic/clones': traffic('clones', [('2026-12-11', 2, 1)]),
            '/repos/gsutay/tool/traffic/views': traffic('views', [('2026-12-11', 8, 3)]),
            '/repos/gsutay/tool/traffic/popular/referrers': [],
        }
        requested = []

        def fake_get(self, path):
            requested.append(path)
            return responses[path]

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / 'README.md').write_text(f'# Stats\n\n{update.START}\n{update.END}\n', encoding='utf-8')
            with patch.object(update, 'DATA', tmp / 'data'), patch.object(update, 'BADGES', tmp / 'badges'), \
                    patch.object(update, 'README', tmp / 'README.md'), patch.object(update.GitHub, 'get', fake_get), \
                    patch.dict(os.environ, {'GH_TOKEN': 'x', 'OWNER': 'gsutay'}), patch('builtins.print'):
                self.assertEqual(update.main(), 0)
            data = json.loads((tmp / 'data' / 'tool.json').read_text(encoding='utf-8'))
            self.assertEqual(list(data['snapshots'].values())[0]['release_downloads'], 10)
            badge = json.loads((tmp / 'badges' / 'tool-views.json').read_text(encoding='utf-8'))
            self.assertEqual(badge['message'], '8')
            readme = (tmp / 'README.md').read_text(encoding='utf-8')
            self.assertIn('[tool]', readme)
            self.assertFalse(any('private-thing' in p for p in requested))
            self.assertNotIn('private-thing', readme)
            self.assertFalse((tmp / 'data' / 'private-thing.json').exists())


if __name__ == '__main__':
    unittest.main()
