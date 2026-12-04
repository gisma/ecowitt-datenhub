"""Inkrementelle Archivierung mit ausschließlich synthetischen Konten und Messwerten."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from ecowitt_hub.__main__ import main
from ecowitt_hub.api import HubError, Response
from ecowitt_hub.storage import archive, observations, package, restore, timestamp, windows
from ecowitt_hub.sync import CYCLES, coverage, missing_ranges, plan

CURRENT = timestamp('2026-12-03T12:00:00Z')
STATION = {'id': 'synthetisch', 'name': 'Synthetische Prüfstation', 'fields': 'outdoor'}


class SyncTests(unittest.TestCase):
    def setUp(self):
        # Altformat ausdrücklich vor dem verbindlichen Verschlüsselungsstichtag prüfen.
        clock = patch('ecowitt_hub.database.now', return_value=CURRENT)
        clock.start(); self.addCleanup(clock.stop)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        self.root = self.folder / 'data'
        self.config = self.folder / 'stations.json'
        self.settings = self.folder / 'zugang.json'
        self.config.write_text(json.dumps({'schema_version': 1, 'stations': [STATION]}), encoding='utf-8')
        self.settings.write_text(json.dumps({
            'application_key': 'SYNTHETIC_APPLICATION', 'api_key': 'SYNTHETIC_KEY',
            'devices': {STATION['id']: {'mac': 'SYNTHETIC_MAC'}},
        }), encoding='utf-8')
        self.calls = []

    def reply(self, endpoint, **params):
        self.calls.append((endpoint, params))
        if endpoint == 'device/callbacks':
            payload = {'code': 0, 'data': {'outdoor': ['temperature'], 'indoor': ['humidity']}}
        else:
            start = timestamp(params['start_date'])
            payload = {'code': 0, 'synthetic_request': len(self.calls), 'data': {
                'outdoor': {'temperature': {'unitid': 1, 'list': {str(int(start.timestamp())): 0}}}}}
        return Response(payload, json.dumps(payload).encode())

    def run_collect(self, *extra, current=CURRENT, root=None, responder=None):
        with patch.dict(os.environ, {'ECOWITT_APPLICATION_KEY': '', 'ECOWITT_API_KEY': '', 'ECOWITT_DEVICES_JSON': ''}), \
                patch('ecowitt_hub.__main__.Client') as client, \
                patch('ecowitt_hub.__main__.now', return_value=current), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            client.return_value.get.side_effect = responder or self.reply
            return main(['abrufen', '--config', str(self.config), '--settings', str(self.settings),
                         '--data-root', str(root or self.root), *extra])

    def test_first_run_requests_full_retention_for_all_four_resolutions(self):
        self.assertEqual(self.run_collect(), 0)
        for cycle, (days, chunk_days) in CYCLES.items():
            requests = [params for _, params in self.calls if params['cycle_type'] == cycle]
            self.assertTrue(requests)
            self.assertEqual(timestamp(requests[0]['start_date']), CURRENT - timedelta(days=days))
            self.assertEqual(timestamp(requests[-1]['end_date']) + timedelta(seconds=1), CURRENT)
            for params in requests:
                begin, last = timestamp(params['start_date']), timestamp(params['end_date'])
                self.assertLessEqual(last + timedelta(seconds=1) - begin, timedelta(days=chunk_days))
                self.assertEqual(begin.year, last.year)

    def test_next_runner_resumes_from_release_after_multi_day_outage(self):
        self.assertEqual(self.run_collect(), 0)
        package(self.root, [STATION], self.folder / 'export')
        restored = self.folder / 'new-runner'
        restore(self.folder / 'export', restored)
        self.calls.clear()
        later = CURRENT + timedelta(days=6, hours=2)
        self.assertEqual(self.run_collect(current=later, root=restored), 0)
        for cycle in CYCLES:
            requests = [params for _, params in self.calls if params['cycle_type'] == cycle]
            self.assertEqual(min(timestamp(p['start_date']) for p in requests), CURRENT - timedelta(days=1))
            self.assertEqual(max(timestamp(p['end_date']) + timedelta(seconds=1) for p in requests), later)

    def test_holes_are_filled_even_with_newer_successful_intervals(self):
        start = CURRENT - timedelta(days=10)
        covered = [(start, start + timedelta(days=2)), (start + timedelta(days=4), CURRENT)]
        self.assertEqual(missing_ranges(start, CURRENT, covered), [
            (start + timedelta(days=2), start + timedelta(days=4)),
            (CURRENT - timedelta(days=1), CURRENT),
        ])

    def test_request_budget_keeps_partial_progress_for_next_runner(self):
        self.assertEqual(self.run_collect('--cycle', '5min', '--max-requests', '2'), 0)
        first_end = timestamp(self.calls[-1][1]['end_date']) + timedelta(seconds=1)
        index = package(self.root, [STATION], self.folder / 'export')
        self.assertEqual(index['collection_status'], 'partial')
        report = json.loads((self.folder / 'export/abrufbericht.json').read_text())
        self.assertTrue(report['pending'])
        restored = self.folder / 'new-runner'
        restore(self.folder / 'export', restored)
        self.calls.clear()
        self.assertEqual(self.run_collect('--cycle', '5min', root=restored), 0)
        self.assertGreaterEqual(timestamp(self.calls[0][1]['end_date']) + timedelta(seconds=1), first_end)
        self.assertGreater(len(coverage(restored, STATION)['5min']), 2)

    def test_single_request_budget_also_advances_bootstrap(self):
        self.assertEqual(self.run_collect('--cycle', '5min', '--max-requests', '1'), 0)
        previous_end = max(right for _, right in coverage(self.root, STATION)['5min'])
        self.assertEqual(self.run_collect('--cycle', '5min', '--max-requests', '1'), 0)
        new_end = max(right for _, right in coverage(self.root, STATION)['5min'])
        self.assertGreater(new_end, previous_end)

    def test_api_failure_is_reported_and_failed_interval_is_retried(self):
        failures = []

        def responder(endpoint, **params):
            if params['cycle_type'] == '5min' and len(self.calls) == 2:
                failures.append(params['start_date'])
                self.calls.append((endpoint, params))
                raise HubError('Synthetischer Netzausfall')
            return self.reply(endpoint, **params)

        self.assertEqual(self.run_collect(responder=responder), 2)
        self.assertTrue(failures)
        self.assertTrue(coverage(self.root, STATION)['1day'])  # Andere Auflösungen liefen weiter.
        index = package(self.root, [STATION], self.folder / 'export')
        self.assertEqual(index['collection_status'], 'partial')
        restored = self.folder / 'new-runner'
        restore(self.folder / 'export', restored)
        self.calls.clear()
        self.assertEqual(self.run_collect(root=restored), 0)
        requested = [(timestamp(p['start_date']), timestamp(p['end_date'])) for _, p in self.calls if p['cycle_type'] == '5min']
        self.assertTrue(any(begin <= timestamp(failures[0]) <= end for begin, end in requested))

    def test_failed_table_conversion_does_not_confirm_coverage(self):
        response = Response({'code': 0, 'data': ['SYNTHETISCH_UNBEKANNT']}, b'{"code":0,"data":["SYNTHETISCH_UNBEKANNT"]}')
        with self.assertRaises(HubError):
            archive(self.root, STATION, response, CURRENT - timedelta(days=1), CURRENT, '5min')
        self.assertEqual(coverage(self.root, STATION)['5min'], [])
        raw = next(p for p in self.root.rglob('*.json') if not p.name.endswith('.request.json'))
        self.assertEqual(raw.read_bytes(), response.raw)

    def test_legacy_manifests_are_refetched_without_losing_originals(self):
        response = self.reply('device/history', start_date='2026-12-01T00:00:00Z')
        archive(self.root, STATION, response, CURRENT - timedelta(days=2), CURRENT, '5min')
        path = next(self.root.rglob('*.request.json'))
        value = json.loads(path.read_text())
        value.pop('archive_complete')
        path.write_text(json.dumps(value))
        self.assertEqual(coverage(self.root, STATION)['5min'], [])
        self.assertTrue(path.with_name(path.name.replace('.request.json', '.json')).exists())

    def test_changed_field_selection_does_not_reuse_previous_coverage(self):
        self.assertEqual(self.run_collect('--cycle', '5min', '--max-requests', '1'), 0)
        changed = {**STATION, 'fields': 'soil_ch1'}
        self.assertEqual(coverage(self.root, changed)['5min'], [])

    def test_all_fields_are_discovered_using_official_read_endpoint(self):
        self.config.write_text(json.dumps({'schema_version': 1, 'stations': [{**STATION, 'fields': 'all'}]}))
        self.assertEqual(self.run_collect('--cycle', '5min', '--max-requests', '1'), 0)
        self.assertEqual(self.calls[0][0], 'device/callbacks')
        self.assertEqual(self.calls[1][1]['call_back'], 'indoor,outdoor')
        raw = next(self.root.rglob('*.callbacks.json'))
        self.assertEqual(json.loads(raw.read_text())['data']['outdoor'], ['temperature'])

    def test_expired_fine_data_is_reported_without_requesting_outside_retention(self):
        response = self.reply('device/history', start_date='2026-01-01T00:00:00Z')
        archive(self.root, STATION, response, CURRENT - timedelta(days=120), CURRENT - timedelta(days=119), '5min')
        self.calls.clear()
        self.assertEqual(self.run_collect('--cycle', '5min', '--max-requests', '1'), 0)
        self.assertEqual(timestamp(self.calls[0][1]['start_date']), CURRENT - timedelta(days=90))
        report = json.loads(next((self.root / 'reports').glob('*.json')).read_text())
        self.assertEqual(report['unavailable'][0]['cycle'], '5min')

    def test_empty_successful_response_is_a_processed_request(self):
        response = Response({'code': 0, 'data': {}}, b'{"code":0,"data":{}}')
        archive(self.root, STATION, response, CURRENT - timedelta(days=1), CURRENT, '5min')
        self.assertEqual(coverage(self.root, STATION)['5min'], [(CURRENT - timedelta(days=1), CURRENT)])

    def test_empty_arrays_before_synthetic_june_start_do_not_abort_coarse_history(self):
        # Ausschließlich synthetischer Stationsbeginn zur Nachbildung des Fehlers.
        station_begin = timestamp('2026-06-01T00:00:00Z')

        def responder(endpoint, **params):
            self.calls.append((endpoint, params))
            begin = timestamp(params['start_date'])
            end = timestamp(params['end_date']) + timedelta(seconds=1)
            data = [] if end <= station_begin else {
                'outdoor': {'temperature': {'unitid': 1, 'list': {
                    str(int(max(begin, station_begin).timestamp())): 0}}}}
            payload = {'code': 0, 'data': data}
            return Response(payload, json.dumps(payload).encode())

        for cycle in ('30min', '4hour', '1day'):
            with self.subTest(cycle=cycle):
                self.calls.clear()
                root = self.folder / cycle
                self.assertEqual(self.run_collect('--cycle', cycle, root=root, responder=responder), 0)
                report = json.loads(next((root / 'reports').glob('*.json')).read_text())
                self.assertFalse(report['errors'])
                self.assertTrue(any(result['rows_received'] == 0 for result in report['results']))
                first = min(result['first_observation_utc'] for result in report['results']
                            if result['first_observation_utc'] is not None)
                self.assertEqual(timestamp(first), station_begin)
                self.assertEqual(max(timestamp(p['end_date']) for _, p in self.calls) + timedelta(seconds=1), CURRENT)
                raw_empty = next(p for p in root.rglob('*.json') if not p.name.endswith('.request.json')
                                 and json.loads(p.read_text()).get('data') == [])
                self.assertEqual(raw_empty.read_bytes(), b'{"code": 0, "data": []}')
                for path in root.rglob('*.request.json'):
                    self.assertTrue(json.loads(path.read_text())['archive_complete'])

    def test_empty_series_array_is_accepted_but_unknown_data_stays_an_error(self):
        self.assertEqual(observations({'outdoor': {'temperature': {'list': []}}},
                                      CURRENT - timedelta(days=1), CURRENT, 'synthetisch'), [])
        for data in (None, '', [1], {'outdoor': {'temperature': {'list': [1]}}}):
            with self.subTest(data=data), self.assertRaises(HubError):
                observations(data, CURRENT - timedelta(days=1), CURRENT, 'synthetisch')

    def test_missing_data_field_stays_unconfirmed_and_error_names_queried_interval(self):
        def responder(endpoint, **params):
            self.calls.append((endpoint, params))
            return Response({'code': 0}, b'{"code":0}')

        self.assertEqual(self.run_collect('--cycle', '30min', responder=responder), 2)
        report = json.loads(next((self.root / 'reports').glob('*.json')).read_text())
        self.assertEqual(report['errors'][0]['start_utc'], self.calls[0][1]['start_date'])
        self.assertIn('end_utc', report['errors'][0])
        self.assertEqual(coverage(self.root, STATION)['30min'], [])

    def test_year_boundaries_keep_all_table_years_in_station_packages(self):
        begin, end = timestamp('2025-12-31T12:00:00Z'), timestamp('2026-01-02T00:00:00Z')
        for left, right in windows(begin, end, max_days=28):
            response = self.reply('device/history', start_date=left.isoformat())
            archive(self.root, STATION, response, left, right, '4hour')
        index = package(self.root, [STATION], self.folder / 'export')
        self.assertEqual({p['year'] for p in index['packages']}, {'2025', '2026'})
        restore(self.folder / 'export', self.folder / 'restored')
        for year in ('2025', '2026'):
            self.assertTrue(list((self.folder / 'restored/stations/synthetisch/tables').glob(f'{year}-*.csv')))

    def test_explicit_backfill_is_not_expanded_and_defaults_to_five_minutes(self):
        self.assertEqual(self.run_collect('--von', '2026-12-01T00:00:00Z', '--bis', '2026-12-02T00:00:00Z'), 0)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0][1]['cycle_type'], '5min')
        self.assertEqual(self.calls[0][1]['end_date'], '2026-12-01T23:59:59Z')

    def test_invalid_manual_window_or_budget_never_calls_api(self):
        for extra in [('--von', '2026-01-01T00:00:00Z'), ('--max-requests', '0'),
                      ('--von', '2025-01-01T00:00:00Z', '--bis', '2025-01-02T00:00:00Z')]:
            self.assertEqual(self.run_collect(*extra), 2)
        self.assertEqual(self.calls, [])

    def test_access_check_only_lists_device_count_without_archiving(self):
        output = io.StringIO()
        with patch.dict(os.environ, {'ECOWITT_APPLICATION_KEY': 'SYNTHETIC_APP', 'ECOWITT_API_KEY': 'SYNTHETIC_KEY'}), \
                patch('ecowitt_hub.__main__.Client') as client, contextlib.redirect_stdout(output):
            client.return_value.devices.return_value = [{'mac': 'SYNTHETIC_PRIVATE_ID'}]
            self.assertEqual(main(['zugang-pruefen', '--settings', str(self.folder / 'absent.json')]), 0)
            self.assertEqual(main(['check-access', '--settings', str(self.folder / 'absent.json')]), 0)
        client.return_value.get.assert_not_called()
        self.assertIn('1 device(s)', output.getvalue())
        for private in ('SYNTHETIC_APP', 'SYNTHETIC_KEY', 'SYNTHETIC_PRIVATE_ID'):
            self.assertNotIn(private, output.getvalue())
        self.assertFalse(self.root.exists())

    def test_interactive_menu_supports_de_en_toggle_and_english_aliases(self):
        output = io.StringIO()
        with patch('builtins.input', side_effect=['6', '0']), contextlib.redirect_stdout(output):
            self.assertEqual(main(['menu', '--lang', 'de', '--settings', str(self.folder / 'absent.json')]), 0)
        rendered = output.getvalue()
        self.assertIn('1 Zugang einrichten', rendered)
        self.assertIn('1 Configure API credentials', rendered)
        # Deprecated --fluechtig and --ephemeral remain harmless no-ops.
        self.assertEqual(self.run_collect('--ephemeral', '--cycle', '5min', '--max-requests', '1'), 0)
        self.assertEqual(self.run_collect('--fluechtig', '--cycle', '5min', '--max-requests', '1'), 0)


if __name__ == '__main__':
    unittest.main()
