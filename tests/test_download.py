"""Projektzugriff nur auf Stationspakete; vollständig lokale, synthetische Beispiele."""
import json
import shutil
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from urllib.request import Request

from ecowitt_hub.api import HubError, Response
from ecowitt_hub.download import AssetRedirect, GitHubSource, load_project, select_packages
from unittest.mock import patch
from ecowitt_hub.storage import archive, package, timestamp


class FakeSource:
    def __init__(self, path):
        self.path = path
        self.release_calls = []
        self.downloads = []
        self.tag = 'data-synthetisch-20261202'

    def release(self, tag):
        self.release_calls.append(tag)
        return {'tag_name': self.tag if tag == 'latest' else tag, 'published_at': '2026-12-02T03:17:00Z',
                'assets': [{'name': p.name, 'url': p.name} for p in self.path.iterdir() if p.is_file()]}

    def asset_json(self, asset):
        return json.loads((self.path / asset['name']).read_bytes())

    def asset_file(self, asset, target):
        self.downloads.append(asset['name'])
        shutil.copyfile(self.path / asset['name'], target)


class DownloadTests(unittest.TestCase):
    def setUp(self):
        # Altformat ausdrücklich vor dem verbindlichen Verschlüsselungsstichtag prüfen.
        clock = patch('ecowitt_hub.database.now', return_value=timestamp('2026-12-03T00:00:00Z'))
        clock.start(); self.addCleanup(clock.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        start = timestamp('2026-12-01T00:00:00Z')
        self.stations = [{'id': 'wald', 'name': 'SYNTHETISCH Wald'}, {'id': 'wiese', 'name': 'SYNTHETISCH Wiese'}]
        for station in self.stations:
            data = {'code': 0, 'data': {'outdoor': {'temperature': {'unitid': 1, 'list': {str(int(start.timestamp())): 0}}}}}
            archive(self.root / 'archive', station, Response(data, json.dumps(data).encode()), start, start + timedelta(days=1), '5min')
        self.index = package(self.root / 'archive', self.stations, self.root / 'export')
        self.source = FakeSource(self.root / 'export')

    def tearDown(self):
        self.temp.cleanup()

    def test_only_requested_station_downloaded_without_ecowitt_access(self):
        result = load_project('gisma/synthetic-hub', ['wald'], ['2026'], self.root / 'consumer', source=self.source)
        self.assertEqual(self.source.downloads, ['wald-2026.zip'])
        self.assertTrue((Path(result['snapshot_dir']) / 'stations/wald/tables/2026-12-01.csv').exists())
        self.assertFalse((Path(result['snapshot_dir']) / 'stations/wiese').exists())

    def test_latest_is_pinned_until_explicit_update(self):
        for update in (False, False, True):
            load_project('gisma/synthetic-hub', ['wald'], ['2026'], self.root / 'consumer', update=update, source=self.source)
        self.assertEqual(self.source.release_calls, ['latest', self.source.tag, 'latest'])
        self.assertEqual(self.source.downloads, ['wald-2026.zip'])

    def test_other_station_has_independent_selection(self):
        first = load_project('gisma/synthetic-hub', ['wald'], [], self.root / 'consumer', source=self.source)
        second = load_project('gisma/synthetic-hub', ['wiese'], [], self.root / 'consumer', source=self.source)
        self.assertNotEqual(first['lock_file'], second['lock_file'])
        self.assertEqual(self.source.downloads, ['wald-2026.zip', 'wiese-2026.zip'])

    def test_unknown_station_or_year_is_not_replaced_by_all_data(self):
        for selection, years in [([], []), (['unknown'], []), (['wald'], ['2025'])]:
            with self.assertRaises(HubError):
                select_packages(self.index, selection, years)

    def test_modified_pinned_index_rejected(self):
        load_project('gisma/synthetic-hub', ['wald'], [], self.root / 'consumer', source=self.source)
        path = self.root / 'export/hub-index.json'
        changed = json.loads(path.read_text())
        changed['packages'][0]['sha256'] = '0' * 64
        path.write_text(json.dumps(changed))
        with self.assertRaisesRegex(HubError, 'modified after pinning'):
            load_project('gisma/synthetic-hub', ['wald'], [], self.root / 'consumer', source=self.source)

    def test_modified_zip_rejected_before_extracting(self):
        (self.root / 'export/wald-2026.zip').write_bytes(b'broken')
        with self.assertRaisesRegex(HubError, 'Package checksum'):
            load_project('gisma/synthetic-hub', ['wald'], [], self.root / 'consumer', source=self.source)
        self.assertFalse(list((self.root / 'consumer').rglob('*.csv')))

    def test_auth_header_not_forwarded_to_asset_host(self):
        request = Request('https://api.github.com/repos/a/b/releases/assets/1', headers={'Authorization': 'Bearer synthetic-token'})
        redirect = AssetRedirect().redirect_request(request, None, 302, 'Found', {}, 'https://release-assets.githubusercontent.com/file.zip')
        self.assertIsNone(redirect.get_header('Authorization'))
        with self.assertRaises(HubError):
            AssetRedirect().redirect_request(request, None, 302, 'Found', {}, 'https://unrelated.example/file.zip')

    def test_optional_initial_release_does_not_hide_access_errors(self):
        source = GitHubSource('synthetisch/code')
        with patch.object(source, 'json', return_value=[]):
            self.assertIsNone(source.release('latest', allow_missing=True))
            with self.assertRaises(HubError):
                source.release('latest')
        with patch.object(source, 'json', side_effect=HubError('Synthetischer Zugriffsfehler')):
            with self.assertRaisesRegex(HubError, 'Zugriffsfehler'):
                source.release('latest', allow_missing=True)


if __name__ == '__main__':
    unittest.main()
