"""Ausschließlich synthetische Installationen, keine echten Geräte oder Messdaten."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from ecowitt_hub.formular import FormularError, create, empty, schema, timestamp, validate, web_html


def synthetic_installation():
    value = empty()
    hub = dict.fromkeys((f['name'] for f in schema()['hub_fields']), '')
    hub.update(hub_id='SYNTHETISCH-HUB', name='Synthetische Prüfinstallation', model='SYNTHETISCH', firmware='SYNTHETISCH',
               capacity_checked='offen', longitude='8', latitude='50', location='Synthetische Prüflage ohne realen Messort',
               installed_utc='2026-01-01T00:00:00Z', notes='Ausschließlich synthetische Prüfdaten.')
    value['hubs'].append(hub)
    for group in schema()['groups']:
        for channel in range(1, group['capacity'] + 1):
            row = dict.fromkeys((f['name'] for f in schema()['deployment_fields']), '')
            row.update(deployment_id=f'SYNTHETISCH-{group["id"]}-{channel}', hub_id=hub['hub_id'],
                       sensor_id=f'SYNTHETISCH-GERAET-{group["id"]}-{channel}', model='SYNTHETISCH', channel=str(channel),
                       assignment_status='offen', use_status='aktiv', longitude='8.001', latitude='50.001', site_id='SYNTHETISCH-MESSORT',
                       site_status='provisorisch', position_method='Synthetischer Prüfpunkt', observer='SYNTHETISCH',
                       start_utc='2026-01-01T00:00:00Z', notes='Keine reale Sensorbelegung.')
            value['deployments'][group['id']].append(row)
    mapping = dict.fromkeys((f['name'] for f in schema()['mapping_fields']), '')
    mapping.update(mapping_id='SYNTHETISCH-MAPPING', deployment_id='SYNTHETISCH-soil-16', variable='synthetic_quantity',
                   unit='synthetic_unit', verification='offen', time_support='unbekannt')
    value['mappings'].append(mapping)
    return value


class FormularTests(unittest.TestCase):
    def test_calendar_days_preserve_precision_and_use_german_day_boundaries(self):
        value = synthetic_installation()
        value['hubs'][0]['installed_utc'] = '2026-01-01'
        for rows in value['deployments'].values():
            for row in rows:
                row['start_utc'] = '2026-01-01'
        old = value['deployments']['soil'][0]
        old['end_utc'] = '2026-07-01'
        moved = copy.deepcopy(old)
        moved.update(deployment_id='SYNTHETISCH-TAGGENAU', start_utc='2026-07-01', end_utc='')
        value['deployments']['soil'].append(moved)
        self.assertEqual(validate(value)['deployments']['soil'][-1]['start_utc'], '2026-07-01')
        self.assertEqual(timestamp('2026-01-01'), timestamp('2026-01-01T00:00:00+01:00'))
        self.assertEqual(timestamp('2026-07-01'), timestamp('2026-07-01T00:00:00+02:00'))
        self.assertEqual((timestamp('2026-03-30').timestamp() - timestamp('2026-03-29').timestamp()) / 3600, 23)
        self.assertEqual((timestamp('2026-10-26').timestamp() - timestamp('2026-10-25').timestamp()) / 3600, 25)
        moved['start_utc'] = '2026-02-30'
        with self.assertRaises(FormularError):
            validate(value)

    def test_qgis_calendar_midnight_serialization_is_kept_as_a_day(self):
        value = synthetic_installation()
        value['hubs'][0]['installed_utc'] = '2026-01-01T00:00:00'
        result = validate(value)
        self.assertEqual(result['hubs'][0]['installed_utc'], '2026-01-01')
        # Existing exact timestamps must not be rounded during import.
        self.assertEqual(result['deployments']['soil'][0]['start_utc'], '2026-01-01T00:00:00Z')

    def test_froggit_labels_stay_distinct_and_cable_and_soil_probes_are_listed(self):
        groups = {g['id']: g for g in schema()['groups']}
        self.assertIn('DP50', groups['thermo_hygro']['model_choices'])
        self.assertIn('DP30', groups['thermo_hygro']['model_choices'])
        self.assertIn('DP100', groups['soil']['model_choices'])
        self.assertTrue({'DP35', 'DP150'} <= set(groups['temperature']['model_choices']))
        value = synthetic_installation()
        value['deployments']['soil'][0]['model'] = 'DP100'
        self.assertEqual(validate(value)['deployments']['soil'][0]['model'], 'DP100')

    def test_all_documented_groups_at_full_capacity_and_independent_positions(self):
        value = validate(synthetic_installation())
        self.assertEqual(len(value['deployments']), 18)
        self.assertEqual(len(value['deployments']['soil']), 16)
        self.assertEqual(len(value['deployments']['thermo_hygro']), 8)
        self.assertNotEqual(value['hubs'][0]['longitude'], value['deployments']['soil'][0]['longitude'])
        self.assertEqual(value['mappings'][0]['api_field'], '')

    def test_combined_sensor_same_physical_id_across_groups_and_inactive_inventory(self):
        value = synthetic_installation()
        for group in ('outdoor', 'wind', 'piezo'):
            value['deployments'][group][0]['sensor_id'] = 'SYNTHETISCH-KOMBISENSOR'
        alternative = copy.deepcopy(value['deployments']['wind'][0])
        alternative.update(deployment_id='SYNTHETISCH-ALTERNATIVE', use_status='empfangen')
        value['deployments']['wind'].append(alternative)
        self.assertEqual(len(validate(value)['deployments']['wind']), 2)

    def test_channel_capacity_and_simultaneous_assignments_are_checked(self):
        for change in ('capacity', 'overlap'):
            value = synthetic_installation()
            if change == 'capacity':
                value['deployments']['soil'][-1]['channel'] = '17'
            else:
                value['deployments']['soil'][-1]['channel'] = '1'
            with self.assertRaises(FormularError):
                validate(value)

    def test_relocation_preserves_old_position_and_half_open_time_boundary(self):
        value = synthetic_installation()
        previous = value['deployments']['soil'][0]
        previous['end_utc'] = '2026-03-01T12:00:00Z'
        moved = copy.deepcopy(previous)
        moved.update(deployment_id='SYNTHETISCH-VERSETZT', start_utc='2026-03-01T13:00:00+01:00',
                     end_utc='', longitude='8.002', site_id='SYNTHETISCH-NEUER-ORT')
        value['deployments']['soil'].append(moved)
        self.assertEqual(len(validate(value)['deployments']['soil']), 17)
        moved['start_utc'] = '2026-03-01T12:59:59+01:00'
        with self.assertRaises(FormularError):
            validate(value)

    def test_cloud_mapping_requires_evidence_and_unambiguous_active_source(self):
        value = synthetic_installation()
        mapping = value['mappings'][0]
        mapping['verification'] = 'bestaetigt'
        with self.assertRaises(FormularError):
            validate(value)
        mapping.update(api_field='synthetic.field', evidence='Synthetischer Nachweis')
        validate(value)
        duplicate = copy.deepcopy(mapping)
        duplicate.update(mapping_id='SYNTHETISCH-DOPPELT', deployment_id='SYNTHETISCH-soil-15')
        value['mappings'].append(duplicate)
        with self.assertRaises(FormularError):
            validate(value)

    def test_invalid_calendar_position_extra_credentials_and_unknown_references(self):
        for table, field, content in [('hubs', 'installed_utc', '2026-02-30T00:00:00Z'),
                                      ('hubs', 'latitude', '91'), ('hubs', 'photo', '../fremd.jpg'),
                                      ('hubs', 'application_key', 'SYNTHETISCH'),
                                      ('mappings', 'deployment_id', 'FEHLT')]:
            with self.subTest(field=field):
                value = synthetic_installation()
                value[table][0][field] = content
                with self.assertRaises(FormularError):
                    validate(value)

    def test_empty_web_project_no_credentials_needed_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'neues-projekt'
            create(path, web_only=True)
            self.assertEqual((path / 'webformular.html').read_text(encoding='utf-8'), web_html(dashboard=False))
            self.assertEqual(json.loads((path / 'installation-leer.json').read_text(encoding='utf-8')), empty())
            with self.assertRaises(FormularError):
                create(path, web_only=True)

    def test_published_form_uses_local_dashboard_and_one_configured_station(self):
        with tempfile.TemporaryDirectory() as td:
            config = Path(td) / 'stations.json'
            config.write_text(json.dumps({'stations': [
                {'id': 'synthetisch', 'name': 'Synthetische Prüfstation'},
                {'id': 'inaktiv', 'name': 'Synthetisch und inaktiv', 'enabled': False},
            ]}), encoding='utf-8')
            page = web_html(station_config=config)
            self.assertIn('id="dashboard-link" href="./dashboard/"', page)
            self.assertIn('"stations": [{"id": "synthetisch", "name": "Synthetische Prüfstation"}]', page)
            self.assertNotIn('"id": "inaktiv"', page)

    def test_qfield_template_and_web_form_stay_synchronized_at_schema_v3(self):
        import sqlite3
        repo = Path(__file__).resolve().parents[1]
        qfield = repo / 'templates' / 'qfield'
        current_schema = schema()
        self.assertEqual(current_schema['schema_version'], 3)
        self.assertEqual(json.loads((qfield / 'formular-schema.json').read_text(encoding='utf-8')), current_schema)
        self.assertEqual(json.loads((qfield / 'installation-leer.json').read_text(encoding='utf-8')), empty())
        self.assertEqual((qfield / 'webformular.html').read_text(encoding='utf-8'), web_html(station_config=None, dashboard=False))
        self.assertEqual((repo / 'web' / 'index.html').read_text(encoding='utf-8'), web_html(station_config=None, dashboard=True))
        expected_deployment_columns = {f['name'] for f in current_schema['deployment_fields']}
        self.assertTrue({'sensor_code', 'code_photo', 'assignment_status', 'assignment_method', 'assignment_note'} <= expected_deployment_columns)
        db = sqlite3.connect(qfield / 'feldaufnahme.gpkg')
        try:
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertIn('hubs', tables)
            self.assertIn('mappings', tables)
            for group in current_schema['groups']:
                self.assertIn(group['id'], tables)
                cols = {row[1] for row in db.execute(f'PRAGMA table_info("{group["id"]}")')}
                self.assertTrue(expected_deployment_columns <= cols, (group['id'], expected_deployment_columns - cols))
        finally:
            db.close()
