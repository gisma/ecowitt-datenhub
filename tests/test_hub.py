"""Ausschließlich synthetische Ecowitt-Antworten; keine echten Schlüssel/Messungen."""
import io
import json
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from ecowitt_hub.api import Client, HubError, Response
from ecowitt_hub.storage import archive, digest, observations, package, restore, timestamp, validate_stations, windows
from ecowitt_hub.__main__ import collect, device_identity, main

APP = 'SYNTHETIC_APPLICATION_98b67b81'
KEY = 'SYNTHETIC_API_862cbe1a'
UTC = timezone.utc
START = timestamp('2026-12-01T00:00:00Z')
END = START + timedelta(days=1)


def answer(value=0):
    data = {'code': 0, 'msg': 'success', 'data': {'outdoor': {'temperature': {
        'unitid': 1, 'list': {str(int(START.timestamp())): value,
                            str(int((START + timedelta(minutes=5)).timestamp())): None,
                            str(int(END.timestamp())): 999}}}}}
    return Response(data, json.dumps(data).encode())


class FakeOpener:
    def __init__(self, values):
        self.values = list(values)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append(request)
        value = self.values.pop(0)
        if isinstance(value, Exception):
            raise value
        return io.BytesIO(json.dumps(value).encode())


class ApiTests(unittest.TestCase):
    def test_device_pagination_and_credentials_only_in_api_call(self):
        opener = FakeOpener([{'code': 0, 'data': {'totalPage': 2, 'list': [{'name': 'SYNTHETIC ONE'}]}},
                             {'code': 0, 'data': {'totalPage': 2, 'list': [{'name': 'SYNTHETIC TWO'}]}}])
        sleep = []
        client = Client(APP, KEY, opener=opener, clock=lambda: 0, sleeper=sleep.append)
        self.assertEqual(len(client.devices()), 2)
        self.assertEqual(sleep, [1.1])
        query = parse_qs(urlparse(opener.requests[0].full_url).query)
        self.assertEqual(query['application_key'], [APP])
        self.assertEqual(query['page'], ['1'])

    def test_provider_error_message_never_echoes_secrets(self):
        opener = FakeOpener([{'code': 40010, 'msg': f'invalid {APP} {KEY}'}])
        with self.assertRaises(HubError) as caught:
            Client(APP, KEY, opener=opener).get('device/list')
        self.assertIn('40010', str(caught.exception))
        self.assertNotIn(APP, str(caught.exception))
        self.assertNotIn(KEY, str(caught.exception))

    def test_network_error_does_not_expose_request_url(self):
        opener = FakeOpener([URLError(f'https://example/?api_key={KEY}')])
        with self.assertRaises(HubError) as caught:
            Client(APP, KEY, opener=opener).get('device/list')
        self.assertNotIn(KEY, str(caught.exception))

    def test_only_read_endpoints(self):
        with self.assertRaises(HubError):
            Client(APP, KEY).get('device/control')

    def test_successful_key_echo_is_not_archived(self):
        opener = FakeOpener([{'code': 0, 'data': {'echo': KEY}}])
        with self.assertRaisesRegex(HubError, 'Zugangsdaten'):
            Client(APP, KEY, opener=opener).get('device/list')


class DataTests(unittest.TestCase):
    def setUp(self):
        clock = patch('ecowitt_hub.database.now', return_value=START)
        clock.start(); self.addCleanup(clock.stop)

    def test_zero_missing_and_half_open_end(self):
        rows = observations(answer().payload['data'], START, END, 'synthetic-hash')
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['value'], '0')
        self.assertEqual(rows[0]['qc'], 'received')
        self.assertEqual(rows[1]['qc'], 'missing')
        self.assertEqual(rows[1]['value'], '')
        self.assertEqual(rows[0]['field'], 'outdoor.temperature')
        self.assertEqual(rows[0]['unit_id'], 1)

    def test_timezone_and_daily_query_boundaries(self):
        begin = timestamp('2026-12-01T23:00:00+01:00')
        split = list(windows(begin, timestamp('2026-12-03T01:00:00Z')))
        self.assertEqual(len(split), 3)
        self.assertEqual(split[0][1], split[1][0])
        self.assertTrue(all(b - a <= timedelta(days=1) for a, b in split))
        with self.assertRaises(HubError):
            timestamp('2026-12-01T12:00:00')

    def test_station_paths_windows_names_and_unique_ids(self):
        for slug in ('../escape', 'WALD', 'wald/x', 'nul', 'com1'):
            with self.assertRaises(HubError):
                validate_stations({'schema_version': 1, 'stations': [{'id': slug, 'name': 'synthetisch'}]})
        with self.assertRaises(HubError):
            validate_stations({'schema_version': 1, 'stations': [{'id': 'wiese', 'name': 'x', 'mac': 'private'}]})
        self.assertEqual(validate_stations({'schema_version': 1, 'stations': []}), [])

    def test_station_archives_remain_separate_and_raw_exact(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for i, slug in enumerate(('wald', 'wiese')):
                response = answer(i)
                archive(root, {'id': slug, 'name': slug}, response, START, END, '5min', fetched=START)
                raw = next(p for p in (root / 'stations' / slug / 'raw').rglob('*.json') if not p.name.endswith('.request.json'))
                self.assertEqual(raw.read_bytes(), response.raw)
            self.assertIn(',0,', (root / 'stations/wald/tables/2026-12-01.csv').read_text())
            self.assertIn(',1,', (root / 'stations/wiese/tables/2026-12-01.csv').read_text())

    def test_updated_value_keeps_original_and_different_resolution(self):
        import csv
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for i, (value, cycle) in enumerate(((1, '5min'), (2, '5min'), (9, '4hour'))):
                archive(root, {'id': 'wald', 'name': 'Wald'}, answer(value), START, END, cycle,
                        fetched=START + timedelta(seconds=i))
            files = list((root / 'stations/wald/raw').rglob('*.json'))
            self.assertEqual(len(files), 6)  # Drei Originale plus drei Request-Manifeste.
            with (root / 'stations/wald/tables/2026-12-01.csv').open() as f:
                rows = list(csv.DictReader(f))
            values = {r['cycle']: r['value'] for r in rows if r['timestamp_utc'].endswith('00:00:00Z')}
            self.assertEqual(values, {'5min': '2', '4hour': '9'})

    def test_package_restore_and_disabled_station_retention(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            archive(root / 'data', {'id': 'wald', 'name': 'Wald'}, answer(), START, END, '5min', fetched=START)
            index = package(root / 'data', [], root / 'exports')
            self.assertEqual(index['packages'][0]['file'], 'wald-2026.zip')
            restore(root / 'exports', root / 'restored')
            expected = root / 'data/stations/wald/tables/2026-12-01.csv'
            actual = root / 'restored/stations/wald/tables/2026-12-01.csv'
            self.assertEqual(actual.read_bytes(), expected.read_bytes())
            restore(root / 'exports', root / 'restored')  # Wiederholung verändert nichts.

    def test_tampered_file_and_path_traversal_are_rejected(self):
        for member, raw, expected in [('stations/wald/tables/2026.csv', b'changed', digest(b'original')),
                                      ('stations/wald/raw/../../../escape', b'data', digest(b'data'))]:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                with zipfile.ZipFile(root / 'invalid.zip', 'w') as z:
                    z.writestr(member, raw)
                    z.writestr('manifest.json', json.dumps({'station': {'id': 'wald'}, 'files': {member: expected}}))
                with self.assertRaises(HubError):
                    restore(root, root / 'target')

    def test_device_identity_needs_exactly_one_identifier(self):
        for value in ({}, {'mac': 'x', 'imei': 'y'}, 'x'):
            with self.assertRaises(HubError):
                device_identity(value)
        self.assertEqual(device_identity({'mac': 'x'}), {'mac': 'x'})

    def test_fetch_cli_uses_explicit_cycle_and_reports_errors(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            config = root / 'stations.json'
            config.write_text(json.dumps({'schema_version': 1, 'stations': [{'id': 'wald', 'name': 'SYNTHETISCH', 'fields': 'outdoor'}]}))
            local = root / 'zugang.json'
            local.write_text(json.dumps({'application_key': APP, 'api_key': KEY, 'devices': {'wald': {'mac': 'synthetic-mac'}}}))
            with patch('ecowitt_hub.__main__.Client') as factory, patch('ecowitt_hub.__main__.now', return_value=END + timedelta(days=1)):
                factory.return_value.get.return_value = answer()
                code = main(['abrufen', '--config', str(config), '--settings', str(local), '--data-root', str(root / 'data'),
                             '--von', '2026-12-01T00:00:00Z', '--bis', '2026-12-02T00:00:00Z'])
                self.assertEqual(code, 0)
                params = factory.return_value.get.call_args.kwargs
                self.assertEqual(params['cycle_type'], '5min')
                self.assertEqual(params['end_date'], '2026-12-01T23:59:59Z')
                self.assertEqual(params['temp_unitid'], 1)
            meta = next((root / 'data/stations/wald/raw').rglob('*.request.json')).read_text()
            self.assertNotIn(APP, meta)
            self.assertNotIn(KEY, meta)
            self.assertNotIn('synthetic-mac', meta)


if __name__ == '__main__':
    unittest.main()
