"""Schlanker öffentlicher Export mit ausschließlich synthetischen lokalen Daten."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from ecowitt_hub import publication
from ecowitt_hub.api import HubError, Response
from ecowitt_hub.database import CUTOVER
from ecowitt_hub.public_archive import archive_source
from ecowitt_hub.storage import archive, timestamp
from test_database import CURRENT, STATION, fixture, policy


class PublicArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name); self.root = self.folder / 'archive'; self.root.mkdir()
        fixture(self.root)
        clock = patch('ecowitt_hub.database.now', return_value=CURRENT)
        clock.start(); self.addCleanup(clock.stop)

    def test_direct_export_needs_no_passphrase_or_private_blob_copy(self):
        with patch('ecowitt_hub.publication.connect', side_effect=AssertionError('Kein SQLCipher im öffentlichen Vorlaufexport')):
            with archive_source(self.root, policy()) as source:
                self.assertEqual(source.execute('SELECT count(*) FROM archive_files').fetchone()[0], 0)
                index = publication.publish(None, self.folder / 'public', policy(), source_connection=source)
        self.assertNotIn('sha256', index)
        entry = index['stations'][0]['series'][0]
        self.assertIsInstance(entry['series_key'], int)
        self.assertFalse((self.folder / 'public/series').exists())
        db = sqlite3.connect(self.folder / 'public' / index['database_file'])
        try:
            self.assertEqual(db.execute('SELECT count(*) FROM observations').fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT value,unit FROM observations ORDER BY timestamp_utc LIMIT 1").fetchone(), ('0','SYNTHETISCH-°C'))
            plan=db.execute('EXPLAIN QUERY PLAN SELECT value FROM measurements WHERE series_key=? AND cycle_key=? AND time_utc>=? AND time_utc<?',(entry['series_key'],1,0,9999999999)).fetchall()
            self.assertIn('SEARCH measurements USING PRIMARY KEY', str(plan))
        finally: db.close()

    def test_direct_export_keeps_private_groups_and_raw_ad_out(self):
        groups = {
            'indoor': {'temperature': {'list': {'1796299200': 'PRIVATE-INDOOR'}}},
            'battery': {'console': {'list': {'1796299200': 'PRIVATE-BATTERY'}}},
            'soil_ch1': {'ad': {'list': {'1796299200': 'PRIVATE-AD'}},
                         'soilmoisture': {'unit': 'SYNTHETISCH-%', 'list': {'1796299200': '54'}}}}
        data = {'code': 0, 'data': groups}
        archive(self.root, STATION, Response(data, json.dumps(data).encode()),
                timestamp('2026-12-03T00:00:00Z'), timestamp('2026-12-04T00:00:00Z'),
                '5min', fetched=timestamp('2026-12-03T14:00:00Z'))
        selected = {'schema_version': 1, 'stations': [{**policy()['stations'][0], 'series': 'outdoor_measurements'}]}
        with archive_source(self.root, selected) as source:
            index = publication.publish(None, self.folder / 'public', selected, source_connection=source)
        self.assertEqual(len(index['stations'][0]['series']), 3)
        for path in (self.folder / 'public').rglob('*'):
            if path.is_file():
                for private in (b'PRIVATE-INDOOR', b'PRIVATE-BATTERY', b'PRIVATE-AD'):
                    self.assertNotIn(private, path.read_bytes())

    def test_old_archive_path_is_unavailable_after_cutover(self):
        with patch('ecowitt_hub.database.now', return_value=CUTOVER):
            with self.assertRaises(HubError):
                with archive_source(self.root, policy()): pass

    def test_missing_original_is_an_error_not_an_invented_unit(self):
        for path in (self.root / 'stations').rglob('*.json'):
            if not path.name.endswith('.request.json'): path.unlink()
        with self.assertRaises(HubError):
            with archive_source(self.root, policy()): pass


if __name__ == '__main__': unittest.main()
