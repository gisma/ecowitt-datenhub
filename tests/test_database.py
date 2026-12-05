"""Ausschließlich synthetische Archive; keine Cloud-, Geräte- oder Live-Prüfung."""
import contextlib
import copy
import io
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ecowitt_hub.api import HubError, Response
from ecowitt_hub import database, publication
from ecowitt_hub.storage import archive, archive_groups, digest, timestamp, write_json
from test_formular import synthetic_installation

CURRENT = timestamp('2026-12-03T12:00:00Z')
STATION = {'id': 'synthetisch', 'name': 'Synthetische Prüfstation', 'fields': 'all'}


def fixture(root):
    write_json(root / 'archivstand.json', {'schema_version': 1, 'stations_config': {'schema_version': 1, 'stations': [STATION]}})
    payload = {'code': 0, 'data': {'outdoor': {'temperature': {'unitid': 1, 'unit': 'SYNTHETISCH-°C', 'list': {
        '1796299200': '0', '1796299500': '-2', '1796299800': None}},
        'humidity': {'unitid': 2, 'list': {'1796299200': '50'}}}}}
    # Auch Leerzeichen und Zeilenenden des Originals bleiben erhalten.
    raw = (json.dumps(payload, indent=1) + '\r\n').encode()
    archive(root, STATION, Response(payload, raw), timestamp('2026-12-03T00:00:00Z'), timestamp('2026-12-04T00:00:00Z'), '5min', fetched=CURRENT)
    archive_groups(root, STATION, Response({'code': 0, 'data': []}, b'{"code":0,"data":[]}'))
    write_json(root / 'reports' / '20261203T120000000000Z.json', {'fetched_utc': '2026-12-03T12:00:00Z', 'results': [], 'errors': [], 'pending': []})
    return raw


def policy(metadata=None):
    return {'schema_version': 1, 'stations': [{'station_id': STATION['id'], 'public_id': 'oeffentlich',
        'name': 'Synthetisch öffentlich', 'series': [{'field': 'outdoor.temperature', 'public_id': 'temperatur',
        'label': 'Synthetische Temperatur', 'unit_label': 'SYNTHETISCH', 'cycles': ['5min'], 'metadata': metadata or []}]}]}


class BoundaryTests(unittest.TestCase):
    def test_policy_rejects_unknown_fields_wildcards_credentials_and_private_metadata(self):
        for field in ('sensor_id','site_id','observer','photo','sensor_code','api_key'):
            with self.subTest(field=field), self.assertRaises(HubError):
                publication.validate_policy(policy([field, 'start_utc', 'end_utc']))
        p=policy();p['stations'][0]['series'][0]['field']='*'
        with self.assertRaises(HubError):publication.validate_policy(p)
        p=policy();p['stations'][0]['password']='SYNTHETISCH'
        with self.assertRaises(HubError):publication.validate_policy(p)
        with self.assertRaises(HubError):publication.validate_policy(policy(['longitude','start_utc','end_utc']))
        with self.assertRaises(HubError):publication.validate_policy(policy(['model']))
        publication.validate_policy({'schema_version':1,'stations':[]})
        # exclude_fields only allowed with outdoor_measurements and valid patterns
        valid_opt_out = {'schema_version': 1, 'stations': [{
            **policy()['stations'][0], 'series': 'outdoor_measurements',
            'exclude_fields': ['temp_and_humidity_ch1.temperature', 'soil_ch3.*'],
        }]}
        publication.validate_policy(valid_opt_out)
        for bad in (['*'], ['soil_ch3'], ['soil_ch3.*.extra'], [''], ['a.b', 'a.b'], 'soil_ch3.*'):
            with self.subTest(bad=bad), self.assertRaises(HubError):
                publication.validate_policy({'schema_version': 1, 'stations': [{
                    **policy()['stations'][0], 'series': 'outdoor_measurements', 'exclude_fields': bad,
                }]})
        with self.assertRaises(HubError):
            publication.validate_policy({'schema_version': 1, 'stations': [{
                **policy()['stations'][0], 'exclude_fields': ['outdoor.humidity'],
            }]})


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name);self.root=self.folder/'archive';self.root.mkdir()
        self.raw=fixture(self.root);self.config={'schema_version':1,'stations':[STATION]}
        self.db=self.folder/'full.sqlite3'
        self.addCleanup(patch.stopall)
        patch('ecowitt_hub.database.now',return_value=CURRENT).start()

    def build(self):
        return database.build(self.root,self.db,self.config)

    def test_sqlite_build_verify_and_full_byte_restore(self):
        manifest=self.build()
        self.assertEqual(manifest['format'],'sqlite3')
        self.assertEqual(self.db.read_bytes()[:16],b'SQLite format 3\x00')
        self.assertEqual(digest(self.db.read_bytes()),manifest['sha256'])
        db=database.connect(self.db,readonly=True)
        try:database.verify(db)
        finally:db.close()
        destination=self.folder/'restored';database.restore(self.db,destination)
        original={p.relative_to(self.root).as_posix():p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        restored={p.relative_to(destination).as_posix():p.read_bytes() for p in destination.rglob('*') if p.is_file()}
        self.assertEqual(original,restored)
        from ecowitt_hub.sync import coverage
        self.assertEqual(coverage(self.root,STATION),coverage(destination,STATION))
        with self.assertRaises(HubError):database.restore(self.db,destination)

    def test_rebuild_is_idempotent_and_requires_complete_provenance(self):
        self.build();self.build()
        db=database.connect(self.db,readonly=True)
        try:
            self.assertEqual(db.execute('SELECT count(*) FROM observations').fetchone()[0],4)
            self.assertEqual(db.execute("SELECT value FROM observations WHERE field='outdoor.temperature' ORDER BY timestamp_utc").fetchall(),[('0',),('-2',),('',)])
        finally:db.close()
        old=self.db.read_bytes()
        for path in (self.root/'stations').rglob('*.json'):
            if not path.name.endswith('.request.json'):path.unlink()
        with self.assertRaises(HubError):self.build()
        self.assertEqual(old,self.db.read_bytes())

    def add_installation(self):
        value=synthetic_installation();value['hubs'][0]['hub_station_id']='synthetisch'
        dep=value['deployments']['soil'][-1]
        dep.update(assignment_status='bestaetigt',radio_id='SYNTHETISCH-FUNK-ID',assignment_method='einzeltest',assignment_note='Synthetischer Nachweis')
        mapping=value['mappings'][0];mapping.update(api_field='outdoor.temperature',verification='bestaetigt',evidence='Synthetischer Nachweis')
        # Explizite synthetische Zuordnung, keine angenommene reale Sensorbedeutung.
        original=self.folder/'installation.json';write_json(original,value)
        database.import_field(original,self.root)
        return value

    def test_field_import_keeps_photo_hashes_in_json_and_strips_binary_images_from_data(self):
        value=synthetic_installation();value['hubs'][0]['hub_station_id']='synthetisch'
        value['hubs'][0]['photo']='fotos/SYNTHETISCH.jpg'
        value['deployments']['soil'][0]['code_photo']='fotos/AUFKLEBER.png'
        original=self.folder/'installation.json';write_json(original,value)
        photo1=self.folder/'fotos/SYNTHETISCH.jpg';photo1.parent.mkdir();photo1.write_bytes(b'SYNTHETISCHE-FOTO-BYTES-1')
        photo2=self.folder/'fotos/AUFKLEBER.png';photo2.write_bytes(b'SYNTHETISCHE-FOTO-BYTES-2')
        database.import_field(original,self.root);self.build()
        field_files=[p.relative_to(self.root).as_posix() for p in (self.root/'field').rglob('*') if p.is_file()]
        self.assertEqual(field_files,['field/synthetisch/installation.json'])
        restored=self.folder/'with-photo';database.restore(self.db,restored)
        private=restored/'field/synthetisch/installation.json'
        normalized=json.loads(private.read_bytes())
        self.assertEqual(normalized['hubs'][0]['photo'],'fotos/SYNTHETISCH.jpg')
        self.assertEqual(normalized['deployments']['soil'][0]['code_photo'],'fotos/AUFKLEBER.png')
        self.assertEqual(normalized['provenance'],{
            'source_file':'installation.json',
            'source_sha256':digest(original.read_bytes()),
            'photos':{
                'fotos/AUFKLEBER.png':digest(photo2.read_bytes()),
                'fotos/SYNTHETISCH.jpg':digest(photo1.read_bytes()),
            },
        })
        self.assertFalse(any(p.suffix.lower() in ('.jpg','.png') for p in restored.rglob('*')))

    def test_failed_field_replacement_preserves_existing_record(self):
        value = self.add_installation()
        target = self.root.resolve() / 'field/synthetisch/installation.json'
        before = target.read_bytes()
        original = self.folder / 'installation.json'
        value['hubs'][0]['notes'] = 'Synthetische Änderung'
        write_json(original, value)

        path_type = type(target)
        replace = path_type.replace

        def fail_installing_record(path, destination):
            if destination in (target, target.parent):
                raise OSError('Simulated archive write failure')
            return replace(path, destination)

        with patch.object(path_type, 'replace', fail_installing_record), self.assertRaises(OSError):
            database.sync_field(original, self.root)

        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(list(target.parent.parent.iterdir()), [target.parent])

    def test_field_replacement_keeps_legacy_attachments_for_manual_migration(self):
        self.add_installation()
        target = self.root / 'field/synthetisch/installation.json'
        before = target.read_bytes()
        attachment = target.parent / 'original' / 'SYNTHETISCH.jpg'
        attachment.parent.mkdir()
        attachment.write_bytes(b'SYNTHETIC-LEGACY-PHOTO')

        with self.assertRaisesRegex(HubError, 'existing files outside the archive'):
            database.sync_field(self.folder / 'installation.json', self.root)

        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(attachment.read_bytes(), b'SYNTHETIC-LEGACY-PHOTO')

    def test_sync_field_works_with_and_without_rclone(self):
        from ecowitt_hub.__main__ import main as hub_main
        value=synthetic_installation();value['hubs'][0]['hub_station_id']='synthetisch'
        value['hubs'][0]['photo']='fotos/SYNTHETISCH.jpg'
        original=self.folder/'installation.json';write_json(original,value)
        photo=self.folder/'fotos/SYNTHETISCH.jpg';photo.parent.mkdir();photo.write_bytes(b'SYNTHETIC-DRIVE-PHOTO')
        # 1) Without rclone installed: updates local installation.json cleanly and skips media sync.
        out=io.StringIO()
        with patch('ecowitt_hub.database.shutil.which',return_value=None), contextlib.redirect_stdout(out):
            rc=database.main(['sync-field','--installation',str(original),'--data-root',str(self.root)])
        self.assertEqual(rc,0)
        self.assertIn('media backup skipped (rclone_not_installed)',out.getvalue())
        saved=json.loads((self.root/'field/synthetisch/installation.json').read_bytes())
        self.assertEqual(saved['provenance']['photos']['fotos/SYNTHETISCH.jpg'],digest(photo.read_bytes()))
        # 2) rclone installed, but remote not configured: updates metadata cleanly and skips media sync.
        value['hubs'][0]['notes']='Aktualisierte synthetische Notiz.'
        write_json(original,value)
        def unconfigured_run(cmd,**kwargs):
            class Res: returncode=0; stdout='other:\n'
            return Res()
        out2=io.StringIO()
        with patch('ecowitt_hub.database.shutil.which',return_value='/usr/bin/rclone'), \
             patch('ecowitt_hub.database.subprocess.run',side_effect=unconfigured_run), \
             patch.dict(os.environ,{},clear=False), contextlib.redirect_stdout(out2):
            os.environ.pop('RCLONE_CONFIG_GDRIVE_TOKEN',None)
            os.environ.pop('RCLONE_CONFIG_GDRIVE_TYPE',None)
            rc2=hub_main(['feld-sichern','--installation',str(original),'--data-root',str(self.root),
                          '--settings',str(self.folder/'absent.json')])
        self.assertEqual(rc2,0)
        self.assertIn('media backup skipped (remote_not_configured)',out2.getvalue())
        self.assertEqual(json.loads((self.root/'field/synthetisch/installation.json').read_bytes())['hubs'][0]['notes'],
                         'Aktualisierte synthetische Notiz.')
        # 3) rclone configured: stages raw installation + photo and syncs to <remote>/field/synthetisch.
        staged_snapshot={}
        calls=[]
        def configured_run(cmd,**kwargs):
            calls.append((cmd,kwargs.get('env',{})))
            if cmd[1]=='listremotes':
                class Res: returncode=0; stdout='gdrive:\n'
                return Res()
            if cmd[1]=='sync':
                stage_dir=Path(cmd[2])
                for p in stage_dir.rglob('*'):
                    if p.is_file():
                        staged_snapshot[p.relative_to(stage_dir).as_posix()]=p.read_bytes()
                class Res: returncode=0; stdout=''
                return Res()
            raise AssertionError(cmd)
        out3=io.StringIO()
        with patch('ecowitt_hub.database.shutil.which',return_value='/usr/bin/rclone'), \
             patch('ecowitt_hub.database.subprocess.run',side_effect=configured_run), \
             contextlib.redirect_stdout(out3):
            rc3=database.main(['sync-field','--installation',str(original),'--data',str(self.root),
                               '--rclone-remote','gdrive:synthetisch-backup'])
        self.assertEqual(rc3,0)
        self.assertEqual(calls[-1][0][3],'gdrive:synthetisch-backup/field/synthetisch')
        self.assertEqual(staged_snapshot['original/installation.json'],original.read_bytes())
        self.assertEqual(staged_snapshot['fotos/SYNTHETISCH.jpg'],photo.read_bytes())
        self.assertIn('installation.json',staged_snapshot)
        self.assertFalse((self.root/'field/synthetisch/fotos').exists())

    def test_metadata_join_and_public_allowlist_remove_private_content_in_file(self):
        self.add_installation();self.build()
        db=database.connect(self.db,readonly=True)
        try:self.assertEqual(db.execute('SELECT count(*) FROM assigned_observations').fetchone()[0],3)
        finally:db.close()
        target=self.folder/'public';index=publication.publish(self.db,target,policy())
        raw=(target/index['database_file']).read_bytes()
        for private in (b'SYNTHETISCH-GERAET',b'SYNTHETISCH-HUB',b'SYNTHETISCH-MESSORT',b'50.001',b'outdoor.humidity',self.raw):
            self.assertNotIn(private,raw)
        db=sqlite3.connect(target/index['database_file'])
        try:
            self.assertEqual(db.execute('SELECT count(*) FROM observations').fetchone()[0],3)
            self.assertEqual(db.execute('SELECT count(*) FROM periods').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT DISTINCT station_id FROM observations').fetchall(),[('oeffentlich',)])
            public_rows=db.execute('SELECT timestamp_utc,value,unit_id,cycle,qc FROM observations ORDER BY timestamp_utc').fetchall()
        finally:db.close()
        entry=index['stations'][0]['series'][0]
        self.assertIsInstance(entry['series_key'], int)
        self.assertFalse((target/'series').exists())
        self.assertTrue(index['version'].startswith('data-'));self.assertNotIn('sha256',index)
        self.assertTrue((target/'index.html').is_file())
        allowed=self.folder/'metadata-public';publication.publish(self.db,allowed,policy(['start_utc','end_utc','height_m']))
        db=sqlite3.connect(next(allowed.glob('*.sqlite3')))
        try:
            records=[json.loads(r[0]) for r in db.execute('SELECT metadata_json FROM periods')]
            self.assertEqual(set(records[0]),{'start_utc','end_utc','height_m'})
        finally:db.close()

    def test_no_grants_empty_and_all_measurements_explicitly_granted(self):
        self.build()
        empty=publication.publish(self.db,self.folder/'empty',{'schema_version':1,'stations':[]})
        self.assertEqual(empty['stations'],[])
        full_policy={'schema_version':1,'stations':[{**policy()['stations'][0],'series':'outdoor_measurements'}]}
        full=publication.publish(self.db,self.folder/'all',full_policy)
        self.assertEqual(len(full['stations'][0]['series']),2)
        self.assertEqual(sum(s['rows'] for s in full['stations'][0]['series']),4)

    def test_relocated_sensor_uses_half_open_utc_periods_and_confirmed_identity(self):
        value=self.add_installation()
        original=self.root/'field/synthetisch/installation.json'
        old=value['deployments']['soil'][-1]
        old['end_utc']='2026-12-03T12:05:00Z'
        moved=copy.deepcopy(old)
        moved.update(deployment_id='SYNTHETISCH-VERSETZT',start_utc='2026-12-03T13:05:00+01:00',end_utc='',site_id='SYNTHETISCH-NEUER-ORT',longitude='8.002')
        value['deployments']['soil'].append(moved)
        mapping=copy.deepcopy(value['mappings'][0]);mapping.update(mapping_id='SYNTHETISCH-NEUE-ZUORDNUNG',deployment_id=moved['deployment_id'])
        value['mappings'].append(mapping)
        write_json(original,value);self.build()
        db=database.connect(self.db,readonly=True)
        try:
            pairs=db.execute('SELECT timestamp_utc,site_id FROM assigned_observations ORDER BY timestamp_utc').fetchall()
            self.assertEqual(pairs,[("2026-12-03T12:00:00Z","SYNTHETISCH-MESSORT"),("2026-12-03T12:05:00Z","SYNTHETISCH-NEUER-ORT"),("2026-12-03T12:10:00Z","SYNTHETISCH-NEUER-ORT")])
        finally:db.close()
        moved['assignment_status']='offen';write_json(original,value);self.build()
        db=database.connect(self.db,readonly=True)
        try:self.assertEqual(db.execute('SELECT count(*) FROM assigned_observations').fetchone()[0],1)
        finally:db.close()

    def test_public_measurement_catalog_excludes_indoor_battery_diagnostics_and_unknowns(self):
        start=timestamp('2026-12-03T00:00:00Z');end=timestamp('2026-12-04T00:00:00Z')
        groups={
            'indoor':{'temperature':{'unit':'SYNTHETISCH','list':{'1796299200':'PRIVATE-INDOOR'}}},
            'indoor_co2':{'co2':{'unit':'SYNTHETISCH','list':{'1796299200':'PRIVATE-CO2'}}},
            'battery':{'soilmoisture_sensor_ch1':{'list':{'1796299200':'PRIVATE-BATTERY'}}},
            'soil_ch1':{'soilmoisture':{'unit':'SYNTHETISCH-%','list':{'1796299200':'54'}},'ad':{'list':{'1796299200':'PRIVATE-AD'}}},
            'unknown_group':{'new_sensor':{'list':{'1796299200':'PRIVATE-UNKNOWN'}}},
            'temp_and_humidity_ch1':{'temperature':{'unit':'SYNTHETISCH-°C','list':{'1796299200':'6'}}}}
        payload={'code':0,'data':groups};raw=json.dumps(payload).encode()
        archive(self.root,STATION,Response(payload,raw),start,end,'5min',fetched=timestamp('2026-12-03T13:00:00Z'))
        self.build()
        chosen={'schema_version':1,'stations':[{**policy()['stations'][0],'series':'outdoor_measurements'}]}
        public=self.folder/'filtered';index=publication.publish(self.db,public,chosen)
        self.assertEqual(len(index['stations'][0]['series']),4)
        for path in public.rglob('*'):
            if path.is_file():
                raw=path.read_bytes()
                for private in (b'PRIVATE-INDOOR',b'PRIVATE-CO2',b'PRIVATE-BATTERY',b'PRIVATE-AD',b'PRIVATE-UNKNOWN'):
                    self.assertNotIn(private,raw)

    def test_exclude_fields_blocks_exact_and_wildcard_channels_while_keeping_rest(self):
        start=timestamp('2026-12-03T00:00:00Z');end=timestamp('2026-12-04T00:00:00Z')
        groups={
            'temp_and_humidity_ch1':{
                'temperature':{'unit':'SYNTHETISCH-°C','list':{'1796299200':'BLOCKED-EXACT-TEMP'}},
                'humidity':{'unit':'SYNTHETISCH-%','list':{'1796299200':'61'}},
            },
            'soil_ch3':{'soilmoisture':{'unit':'SYNTHETISCH-%','list':{'1796299200':'BLOCKED-SOIL-CH3'}}},
            'soil_ch1':{'soilmoisture':{'unit':'SYNTHETISCH-%','list':{'1796299200':'44'}}},
            'soil_ch10':{'soilmoisture':{'unit':'SYNTHETISCH-%','list':{'1796299200':'48'}}},
        }
        payload={'code':0,'data':groups};raw=json.dumps(payload).encode()
        archive(self.root,STATION,Response(payload,raw),start,end,'5min',fetched=timestamp('2026-12-03T13:30:00Z'))
        self.build()
        chosen={'schema_version':1,'stations':[{
            **policy()['stations'][0],
            'series':'outdoor_measurements',
            'exclude_fields':['temp_and_humidity_ch1.temperature','soil_ch3.*'],
        }]}
        public=self.folder/'optout';index=publication.publish(self.db,public,chosen)
        fields={s['api_field'] for s in index['stations'][0]['series']}
        self.assertIn('outdoor.temperature',fields)
        self.assertIn('temp_and_humidity_ch1.humidity',fields)
        self.assertIn('soil_ch1.soilmoisture',fields)
        self.assertIn('soil_ch10.soilmoisture',fields)
        self.assertNotIn('temp_and_humidity_ch1.temperature',fields)
        self.assertNotIn('soil_ch3.soilmoisture',fields)
        for path in public.rglob('*'):
            if path.is_file():
                content=path.read_bytes()
                for blocked in (b'BLOCKED-EXACT-TEMP',b'BLOCKED-SOIL-CH3',b'temp_and_humidity_ch1.temperature',b'soil_ch3.soilmoisture'):
                    self.assertNotIn(blocked,content)
        # Private archive and full database retain the excluded observations intact.
        db=database.connect(self.db,readonly=True)
        try:
            private_fields={r[0] for r in db.execute('SELECT DISTINCT field FROM observations')}
            self.assertIn('temp_and_humidity_ch1.temperature',private_fields)
            self.assertIn('soil_ch3.soilmoisture',private_fields)
        finally:db.close()

    def test_public_download_preserves_version_units_and_selected_stations(self):
        from ecowitt_hub.download import load_project
        from test_download import FakeSource
        self.build();public=self.folder/'release';index=publication.publish(self.db,public,policy())
        source=FakeSource(public)
        project=self.folder/'project'
        loaded=load_project('synthetisch/hub',['oeffentlich'],['2026'],project,source=source)
        self.assertEqual(loaded['public_version'],index['version'])
        import csv
        table=next((Path(loaded['snapshot_dir'])/'stations/oeffentlich/tables').glob('*.csv'))
        with table.open(encoding='utf-8', newline='') as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows),3);self.assertEqual(rows[0]['field'],'outdoor.temperature')
        self.assertEqual(rows[0]['unit'],'SYNTHETISCH-°C');self.assertEqual(rows[0]['public_version'],index['version'])
        self.assertNotIn('source_sha256',rows[0])
        source.tag='data-synthetisch-neuer'
        pinned=load_project('synthetisch/hub',['oeffentlich'],['2026'],project,source=source)
        self.assertEqual(pinned['release'],loaded['release'])
        updated=load_project('synthetisch/hub',['oeffentlich'],['2026'],project,source=source,update=True)
        self.assertNotEqual(updated['release'],loaded['release'])
        for station,year in [('fehlt','2026'),('oeffentlich','2025')]:
            with self.assertRaises(HubError):load_project('synthetisch/hub',[station],[year],project,source=source)
        # Falsche Datei wird vor dem Schreiben von Stationstabellen abgewiesen.
        (public/index['database_file']).write_bytes(b'SYNTHETISCH-beschaedigt')
        with self.assertRaises(HubError):load_project('synthetisch/hub',['oeffentlich'],[],self.folder/'corrupt-project',source=source)

    def test_failure_retains_previous_public_output_and_partial_requires_opt_in(self):
        report=self.root/'reports'/'20261203T120000000000Z.json'
        value=json.loads(report.read_bytes());value['pending']=[{'synthetisch':True}];write_json(report,value)
        self.build()
        with self.assertRaises(HubError):publication.publish(self.db,self.folder/'bad',policy())
        self.assertFalse((self.folder/'bad').exists())
        index=publication.publish(self.db,self.folder/'partial',policy(),allow_partial=True)
        self.assertEqual(index['collection_status'],'partial')
        missing=policy();missing['stations'][0]['series'][0]['field']='nicht.vorhanden'
        with self.assertRaises(HubError):publication.publish(self.db,self.folder/'missing',missing,allow_partial=True)
        self.assertFalse((self.folder/'missing').exists())
        old=next((self.folder/'partial').glob('*.sqlite3')).read_bytes()
        with self.assertRaises(HubError):publication.publish(self.db,self.folder/'partial',policy(),allow_partial=True)
        self.assertEqual(old,next((self.folder/'partial').glob('*.sqlite3')).read_bytes())

    def test_corruption_and_path_traversal_leave_no_restored_directory(self):
        self.build()
        db=database.connect(self.db)
        db.execute("INSERT INTO archive_files VALUES(?,?,?)",('../escape',digest(b'SYNTHETISCH'),b'SYNTHETISCH'));db.commit();db.close()
        with self.assertRaises(HubError):database.restore(self.db,self.folder/'escape-target')
        self.assertFalse((self.folder/'escape-target').exists())
        self.assertFalse((self.folder/'escape').exists())

if __name__=='__main__':unittest.main()
