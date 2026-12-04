"""Lokale Git-Integration mit ausschließlich synthetischen API-Antworten.

Alle entfernten Repositories sind temporäre lokale Bare-Repositories; keine
GitHub-Schlüssel, Ecowitt-Zugriffe oder realen Messdaten werden verwendet.
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from ecowitt_hub.__main__ import main as hub_main
from ecowitt_hub.api import HubError, Response
from ecowitt_hub.archive_store import archive_target, bootstrap, clone, export, git, repository_name, save
from ecowitt_hub.storage import archive, package, timestamp, windows, write_json
from ecowitt_hub.sync import coverage

CURRENT = timestamp('2026-12-03T12:00:00Z')
STATION = {'id': 'synthetisch', 'name': 'Synthetische Prüfstation', 'fields': 'outdoor'}
DATA_REPO = 'synthetisch/pruefarchiv'


class ReleaseSource:
    def __init__(self, folder=None, *, failure=False):
        self.folder = folder
        self.failure = failure
        self.calls = 0

    def release(self, tag, *, allow_missing=False):
        self.calls += 1
        if self.failure:
            raise HubError('Synthetischer GitHub-Ausfall')
        if self.folder is None:
            return None
        return {'tag_name': 'data-synthetisch',
                'assets': [{'name': p.name} for p in self.folder.iterdir()]}

    def asset_json(self, asset):
        return json.loads((self.folder / asset['name']).read_text(encoding='utf-8'))

    def asset_file(self, asset, target):
        shutil.copyfile(self.folder / asset['name'], target)


class ArchiveStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        self.remote = self.folder / 'remote.git'
        self.config = self.folder / 'stations.json'
        write_json(self.config, {'schema_version': 1, 'stations': [STATION]})
        self.run_git('init', '--bare', '--initial-branch=main', str(self.remote))
        self.checkout = self.clone('first')
        (self.checkout / 'README.md').write_text('Ausschließlich synthetisches Prüfarchiv.\n', encoding='utf-8')
        git(self.checkout, 'add', 'README.md')
        git(self.checkout, '-c', 'user.name=Prüfung', '-c', 'user.email=synthetisch@example.invalid',
            'commit', '-m', 'Synthetisches Repository initialisieren')
        git(self.checkout, 'push', 'origin', 'main')
        self.root = self.checkout / 'data'

    def run_git(self, *args):
        return subprocess.run(['git', *args], check=True, capture_output=True)

    def clone(self, name):
        target = self.folder / name
        self.run_git('clone', str(self.remote), str(target))
        return target

    def save(self, checkout=None):
        return save(checkout or self.checkout, self.config,
                    source_repository='synthetisch/code', source_commit='a' * 40)

    def add_response(self, root=None, *, fetched=CURRENT, value=0, pending=False, error=False):
        root = root or self.root
        payload = {'code': 0, 'data': {'outdoor': {'temperature': {'unitid': 1, 'list': {
            str(int((CURRENT - timedelta(days=1)).timestamp())): value}}}}}
        response = Response(payload, json.dumps(payload).encode())
        archive(root, STATION, response, CURRENT - timedelta(days=1), CURRENT, '5min', fetched=fetched)
        write_json(root / 'reports' / (fetched.strftime('%Y%m%dT%H%M%S%fZ') + '.json'), {
            'fetched_utc': fetched.isoformat(), 'results': [],
            'errors': [{'error': 'Synthetischer API-Ausfall'}] if error else [],
            'pending': [{'station_id': STATION['id']}] if pending else [],
        })
        return response

    def initialise(self):
        bootstrap(self.checkout, ReleaseSource())
        response = self.add_response()
        revision = self.save()
        return response, revision

    def test_next_runner_resumes_without_any_release(self):
        response, _ = self.initialise()
        original_path = next(p.relative_to(self.root) for p in self.root.rglob('*.json')
                             if '/raw/' in p.as_posix() and not p.name.endswith('.request.json'))
        # Synthetische leere Antworten für die bereits bearbeiteten älteren Tage.
        for begin, end in windows(CURRENT - timedelta(days=90), CURRENT - timedelta(days=1)):
            archive(self.root, STATION, Response({'code': 0, 'data': []}, b'{"code":0,"data":[]}'),
                    begin, end, '5min', fetched=CURRENT)
        revision = self.save()
        expected_coverage = coverage(self.root, STATION)['5min']
        next_checkout = self.clone('next')
        next_root = next_checkout / 'data'
        source = ReleaseSource(failure=True)
        bootstrap(next_checkout, source)
        self.assertEqual(source.calls, 0)  # Kein Rückgriff auf Releases im Regelbetrieb.
        self.assertEqual(git(next_checkout, 'rev-parse', 'HEAD'), revision)
        raw_path = next_root / original_path
        self.assertEqual(raw_path.read_bytes(), response.raw)
        self.assertEqual(sorted(coverage(next_root, STATION)['5min']), sorted(expected_coverage))
        calls = []

        def reply(endpoint, **params):
            calls.append(params)
            return Response({'code': 0, 'data': []}, b'{"code":0,"data":[]}')

        with patch.dict(os.environ, {'ECOWITT_APPLICATION_KEY': 'SYNTHETIC_APP',
                                    'ECOWITT_API_KEY': 'SYNTHETIC_KEY',
                                    'ECOWITT_DEVICES_JSON': '{"synthetisch":{"mac":"SYNTHETIC_MAC"}}'}), \
                patch('ecowitt_hub.__main__.Client') as client, \
                patch('ecowitt_hub.__main__.now', return_value=CURRENT + timedelta(hours=2)), \
                contextlib.redirect_stdout(io.StringIO()):
            client.return_value.get.side_effect = reply
            self.assertEqual(hub_main(['abrufen', '--config', str(self.config),
                                       '--settings', str(self.folder / 'absent.json'),
                                       '--data-root', str(next_root), '--cycle', '5min', '--max-requests', '2']), 0)
        # Wiederaufnahme am Anschluss statt vollständigem Erstabruf ab 90 Tagen.
        self.assertEqual(min(timestamp(p['start_date']) for p in calls), CURRENT - timedelta(days=1))
        self.assertTrue(list((next_root / 'reports').glob('*.json')))
        self.assertFalse(list(next_checkout.rglob('*.zip')))

    def test_following_commit_preserves_old_originals_and_disabled_stations(self):
        _, before = self.initialise()
        originals = {p: p.read_bytes() for p in self.root.rglob('*.json') if '/raw/' in p.as_posix()}
        self.add_response(fetched=CURRENT + timedelta(hours=1), value=2)
        write_json(self.config, {'schema_version': 1, 'stations': [{**STATION, 'enabled': False}]})
        after = self.save()
        changed = git(self.checkout, 'diff', '--name-only', before, after).splitlines()
        for path, content in originals.items():
            self.assertEqual(path.read_bytes(), content)
            self.assertNotIn(path.relative_to(self.checkout).as_posix(), changed)
        self.assertEqual(len(list((self.root / 'reports').glob('*.json'))), 2)
        index = export(self.checkout, self.folder / 'exports', DATA_REPO)
        self.assertFalse(index['stations'][0]['enabled'])
        self.assertEqual(index['source_archive'], {'repository': DATA_REPO, 'commit': after})
        # Kein weiterer Sicherungscommit für unveränderten Inhalt.
        self.assertEqual(self.save(), after)

    def test_old_release_import_includes_report_and_checksums(self):
        old_root = self.folder / 'old-data'
        response = self.add_response(old_root)
        old_packages = self.folder / 'old-release'
        package(old_root, [STATION], old_packages)
        bootstrap(self.checkout, ReleaseSource(old_packages))
        self.assertEqual(len(list((self.root / 'reports').glob('*.json'))), 1)
        raw = next(p for p in self.root.rglob('*.json') if '/raw/' in p.as_posix()
                   and not p.name.endswith('.request.json'))
        self.assertEqual(raw.read_bytes(), response.raw)
        self.save()
        index = export(self.checkout, self.folder / 'exports', DATA_REPO)
        self.assertEqual(index['collection_status'], 'complete')
        state = json.loads((self.root / 'archivstand.json').read_text(encoding='utf-8'))
        self.assertEqual(state['imported_release'], 'data-synthetisch')

    def test_failed_release_query_never_initialises_empty_archive(self):
        with self.assertRaises(HubError):
            bootstrap(self.checkout, ReleaseSource(failure=True))
        self.assertFalse(self.root.exists())
        self.assertEqual(git(self.checkout, 'status', '--porcelain'), '')

    def test_incomplete_or_corrupt_migration_leaves_no_partial_archive(self):
        old_root = self.folder / 'old-data'
        self.add_response(old_root)
        for kind in ('missing', 'corrupt'):
            with self.subTest(kind=kind):
                folder = self.folder / kind
                package(old_root, [STATION], folder)
                path = next(folder.glob('*.zip'))
                if kind == 'missing':
                    path.unlink()
                else:
                    path.write_bytes(b'SYNTHETIC_BROKEN_ZIP')
                with self.assertRaises(HubError):
                    bootstrap(self.checkout, ReleaseSource(folder))
                self.assertFalse(self.root.exists())

    def test_existing_unmarked_data_is_not_overwritten(self):
        self.root.mkdir()
        existing = self.root / 'unexpected.txt'
        existing.write_text('Synthetischer Altbestand', encoding='utf-8')
        with self.assertRaises(HubError):
            bootstrap(self.checkout, ReleaseSource())
        self.assertEqual(existing.read_text(encoding='utf-8'), 'Synthetischer Altbestand')

    def test_partial_progress_is_saved_and_release_requires_explicit_choice(self):
        for number, cause in enumerate(('pending', 'error')):
            with self.subTest(cause=cause):
                checkout = self.clone(cause)
                bootstrap(checkout, ReleaseSource())
                fetched = CURRENT + timedelta(hours=number)
                self.add_response(checkout / 'data', fetched=fetched,
                                  pending=cause == 'pending', error=cause == 'error')
                revision = self.save(checkout)
                with self.assertRaisesRegex(HubError, 'partial'):
                    export(checkout, self.folder / f'blocked-{cause}', DATA_REPO)
                index = export(checkout, self.folder / f'allowed-{cause}', DATA_REPO, allow_partial=True)
                self.assertEqual(index['collection_status'], 'partial')
                self.assertEqual(index['source_archive']['commit'], revision)
                self.assertTrue(coverage(checkout / 'data', STATION)['5min'])
                self.add_response(checkout / 'data', fetched=fetched + timedelta(seconds=1))
                self.save(checkout)

    def test_original_changes_and_deletions_are_not_pushed(self):
        _, revision = self.initialise()
        path = next(p for p in self.root.rglob('*.json') if '/raw/' in p.as_posix()
                    and not p.name.endswith('.request.json'))
        original = path.read_bytes()
        path.write_bytes(b'SYNTHETIC_CHANGED')
        with self.assertRaisesRegex(HubError, 'raw originals'):
            self.save()
        path.write_bytes(original)
        path.unlink()
        with self.assertRaisesRegex(HubError, 'raw originals'):
            self.save()
        self.assertEqual(git(self.remote, 'rev-parse', 'main'), revision)

    def test_unexpected_settings_file_and_symlinks_are_not_pushed(self):
        _, revision = self.initialise()
        settings = self.root / 'zugang.json'
        settings.write_text('{"api_key":"SYNTHETIC_PRIVATE_KEY"}', encoding='utf-8')
        with self.assertRaisesRegex(HubError, 'Unexpected file'):
            self.save()
        settings.unlink()
        if os.name != 'nt':
            settings.symlink_to(self.config)
            with self.assertRaisesRegex(HubError, 'Symbolic links'):
                self.save()
        self.assertEqual(git(self.remote, 'rev-parse', 'main'), revision)

    def test_conflicting_runner_cannot_overwrite_saved_remote_progress(self):
        self.initialise()
        first = self.clone('writer-one')
        second = self.clone('writer-two')
        self.add_response(first / 'data', fetched=CURRENT + timedelta(hours=1), value=1)
        accepted = self.save(first)
        self.add_response(second / 'data', fetched=CURRENT + timedelta(hours=2), value=2)
        with self.assertRaisesRegex(HubError, 'write conflicts'):
            self.save(second)
        self.assertEqual(git(self.remote, 'rev-parse', 'main'), accepted)
        self.assertEqual(len(list((second / 'data/reports').glob('*.json'))), 2)
        # Retrying without new local edits must still fail.
        with self.assertRaisesRegex(HubError, 'write conflicts'):
            self.save(second)
        with self.assertRaisesRegex(HubError, 'not pushed'):
            export(second, self.folder / 'unpushed', DATA_REPO)

    def test_temporary_push_failure_can_be_retried_without_new_files(self):
        self.initialise()
        self.add_response(fetched=CURRENT + timedelta(hours=1))

        def disconnected(checkout, *arguments):
            if arguments[0] == 'push':
                raise HubError('Synthetischer Speicherausfall')
            return git(checkout, *arguments)

        with patch('ecowitt_hub.archive_store.git', side_effect=disconnected), self.assertRaises(HubError):
            self.save()
        local_revision = git(self.checkout, 'rev-parse', 'HEAD')
        self.assertNotEqual(git(self.remote, 'rev-parse', 'main'), local_revision)
        self.assertEqual(self.save(), local_revision)
        self.assertEqual(git(self.remote, 'rev-parse', 'main'), local_revision)

    def test_production_clone_preserves_raw_bytes_with_line_endings(self):
        self.initialise()
        payload = {'code': 0, 'data': []}
        raw = b'{\r\n  "code": 0,\r\n  "data": []\r\n}\n'
        archive(self.root, STATION, Response(payload, raw), CURRENT - timedelta(days=2),
                CURRENT - timedelta(days=1), '5min', fetched=CURRENT + timedelta(hours=1))
        self.save()
        # GitHub-URL ausschließlich für diesen lokalen Test auf das Bare-Repo
        # umleiten; auch mit globaler Textkonvertierung bleiben API-Bytes gleich.
        git_environment = {
            'GIT_CONFIG_COUNT': '2',
            'GIT_CONFIG_KEY_0': f'url.{self.remote.as_uri()}.insteadOf',
            'GIT_CONFIG_VALUE_0': f'https://github.com/{DATA_REPO}.git',
            'GIT_CONFIG_KEY_1': 'core.autocrlf', 'GIT_CONFIG_VALUE_1': 'true',
        }
        target = self.folder / 'production-clone'
        with patch.dict(os.environ, git_environment):
            clone(DATA_REPO, 'main', target, code_repository='synthetisch/code')
            self.assertEqual(git(target, 'status', '--porcelain'), '')
        self.assertTrue(any(p.read_bytes() == raw for p in (target / 'data').rglob('*.json')))

    def test_dirty_or_reportless_archive_cannot_be_released(self):
        self.initialise()
        table = next(self.root.rglob('*.csv'))
        table.write_text('SYNTHETIC_DIRTY', encoding='utf-8')
        with self.assertRaisesRegex(HubError, 'unmodified'):
            export(self.checkout, self.folder / 'exports', DATA_REPO)
        # Ein eigener initialisierter Leerbestand ohne Bericht.
        self.run_git('init', '--initial-branch=main', str(self.folder / 'clean-empty'))
        clean = self.folder / 'clean-empty'
        (clean / 'README.md').write_text('Synthetisch', encoding='utf-8')
        git(clean, 'add', 'README.md')
        git(clean, '-c', 'user.name=Prüfung', '-c', 'user.email=synthetisch@example.invalid',
            'commit', '-m', 'Synthetisch')
        bootstrap(clean, ReleaseSource())
        git(clean, 'add', 'data')
        git(clean, '-c', 'user.name=Prüfung', '-c', 'user.email=synthetisch@example.invalid',
            'commit', '-m', 'Synthetischer Leerbestand')
        with self.assertRaisesRegex(HubError, 'No collection report'):
            export(clean, self.folder / 'exports', DATA_REPO)

    def test_data_repository_must_be_separate_and_without_credentials(self):
        for value in ('owner/code', 'https://github.com/owner/data', 'key@github.com/data', 'owner/data.git', ''):
            with self.subTest(value=value), self.assertRaises(HubError):
                repository_name(value, code_repository='OWNER/CODE')
        self.assertEqual(repository_name(DATA_REPO, code_repository='synthetisch/code'), DATA_REPO)

    def test_field_records_are_saved_directly_in_plaintext_archive_without_binary_images(self):
        from ecowitt_hub import database
        from ecowitt_hub.archive_store import check_files
        from test_formular import synthetic_installation
        self.initialise()
        value = synthetic_installation()
        value['hubs'][0]['hub_station_id'] = STATION['id']
        value['hubs'][0]['photo'] = 'fotos/SYNTHETISCH.jpg'
        original = self.folder / 'installation.json'
        photo = self.folder / 'fotos/SYNTHETISCH.jpg'
        photo.parent.mkdir()
        photo.write_bytes(b'SYNTHETIC-JPEG-BYTES-NOT-A-REAL-PHOTO')
        write_json(original, value)
        database.import_field(original, self.root)
        revision = self.save()
        tracked = git(self.checkout, 'ls-tree', '-r', '--name-only', revision).splitlines()
        self.assertIn(f'data/field/{STATION["id"]}/installation.json', tracked)
        self.assertFalse(any(p.endswith(('.jpg', '.png', '.gpkg')) or '/original/' in p for p in tracked))
        # Binary image extensions inside data/ are explicitly rejected by check_files.
        for ext in ('.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif', '.tif', '.tiff'):
            stray = self.root / 'field' / STATION['id'] / f'stray{ext}'
            stray.write_bytes(b'SYNTHETIC-BINARY-IMAGE')
            try:
                with self.assertRaisesRegex(HubError, 'Binary image files'):
                    check_files(self.root)
            finally:
                stray.unlink()


class ArchiveTargetTests(unittest.TestCase):
    def test_empty_action_variable_uses_visible_config_and_overrides_are_explicit(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, {'HUB_ARCHIVE_REPOSITORY': '', 'HUB_ARCHIVE_BRANCH': ''}):
            path = Path(td) / 'archive.json'
            path.write_text(json.dumps({'repository': 'synthetisch/archiv', 'branch': 'archiv'}))
            self.assertEqual(archive_target(config_path=path), ('synthetisch/archiv', 'archiv'))
            with patch.dict(os.environ, {'HUB_ARCHIVE_REPOSITORY': 'synthetisch/anderes', 'HUB_ARCHIVE_BRANCH': 'main'}):
                self.assertEqual(archive_target(config_path=path), ('synthetisch/anderes', 'main'))
                self.assertEqual(archive_target('synthetisch/explizit', 'explicit', config_path=path), ('synthetisch/explizit', 'explicit'))

    def test_missing_target_and_extra_config_keys_fail_without_network_or_secret_echo(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, {'HUB_ARCHIVE_REPOSITORY': '', 'HUB_ARCHIVE_BRANCH': ''}):
            path = Path(td) / 'archive.json'
            with self.assertRaisesRegex(HubError, 'No archive target'):
                archive_target(config_path=path)
            path.write_text(json.dumps({'repository': 'synthetisch/archiv', 'token': 'SYNTHETISCH-NICHT-AUSGEBEN'}))
            with self.assertRaises(HubError) as caught:
                archive_target(config_path=path)
            self.assertNotIn('SYNTHETISCH-NICHT-AUSGEBEN', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
