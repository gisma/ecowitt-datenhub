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
from ecowitt_hub import database, publication, vault_store
from ecowitt_hub.archive_store import bootstrap, save, git
from ecowitt_hub.storage import archive, archive_groups, digest, package, timestamp, write_json
from test_archive_store import ReleaseSource
from test_formular import synthetic_installation

CURRENT = timestamp('2026-12-03T12:00:00Z')
STATION = {'id': 'synthetisch', 'name': 'Synthetische Prüfstation', 'fields': 'all'}
KEY = "SYNTHETISCHE-Prüfpassphrase-'keine-echten-Schluessel'"
try:
    import sqlcipher3
    HAS_CIPHER = True
except ImportError:
    HAS_CIPHER = False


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
    def test_exact_cutover_and_storage_time_not_observation_time(self):
        self.assertFalse(database.encryption_required(timestamp('2026-12-14T22:59:59Z')))
        self.assertTrue(database.encryption_required(timestamp('2026-12-14T23:00:00Z')))
        self.assertTrue(database.encryption_required(timestamp('2026-12-15T00:00:00+01:00')))
        with patch('ecowitt_hub.database.now', return_value=database.CUTOVER), tempfile.TemporaryDirectory() as td:
            with self.assertRaises(HubError):
                package(Path(td)/'old-archive', [STATION], Path(td)/'output')
            self.assertFalse((Path(td)/'output').exists())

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


@unittest.skipUnless(HAS_CIPHER, 'SQLCipher-Zusatzabhängigkeit nicht installiert; Linux-CI führt diese Prüfungen aus.')
class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name);self.root=self.folder/'archive';self.root.mkdir()
        self.raw=fixture(self.root);self.config={'schema_version':1,'stations':[STATION]}
        self.db=self.folder/'full.sqlite3'
        self.addCleanup(patch.stopall)
        patch('ecowitt_hub.database.now',return_value=CURRENT).start()

    def build(self):
        return database.build(self.root,self.db,self.config,KEY)

    def test_real_encryption_correct_wrong_missing_key_and_full_byte_restore(self):
        manifest=self.build()
        self.assertNotEqual(self.db.read_bytes()[:16],b'SQLite format 3\x00')
        self.assertNotIn(self.raw,self.db.read_bytes())
        self.assertEqual(digest(self.db.read_bytes()),manifest['sha256'])
        with self.assertRaises(sqlite3.DatabaseError):
            db=sqlite3.connect(self.db)
            try:db.execute('SELECT * FROM sqlite_master').fetchall()
            finally:db.close()
        for key in ('','SYNTHETISCH-FALSCH',None):
            with self.assertRaises(HubError):database.connect(self.db,key,readonly=True)
        destination=self.folder/'restored';database.restore(self.db,destination,KEY)
        original={p.relative_to(self.root).as_posix():p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        restored={p.relative_to(destination).as_posix():p.read_bytes() for p in destination.rglob('*') if p.is_file()}
        self.assertEqual(original,restored)
        from ecowitt_hub.sync import coverage
        self.assertEqual(coverage(self.root,STATION),coverage(destination,STATION))
        with self.assertRaises(HubError):database.restore(self.db,destination,KEY)

    def test_rebuild_is_idempotent_and_requires_complete_provenance(self):
        self.build();self.build()
        db=database.connect(self.db,KEY,readonly=True)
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

    def test_field_original_and_relative_photo_remain_a_byte_exact_unit(self):
        value=synthetic_installation();value['hubs'][0]['hub_station_id']='synthetisch'
        value['hubs'][0]['photo']='fotos/SYNTHETISCH.txt'
        original=self.folder/'installation.json';write_json(original,value)
        photo=self.folder/'fotos/SYNTHETISCH.txt';photo.parent.mkdir();photo.write_bytes(b'SYNTHETISCHE-ANHANGBYTES-KEIN-ECHTES-FOTO')
        database.import_field(original,self.root);self.build()
        restored=self.folder/'with-photo';database.restore(self.db,restored,KEY)
        private=restored/'field/synthetisch'
        self.assertEqual((private/'original/installation.json').read_bytes(),original.read_bytes())
        original_value=json.loads((private/'original/installation.json').read_bytes())
        self.assertEqual((private/'original'/original_value['hubs'][0]['photo']).read_bytes(),photo.read_bytes())
        normalized=json.loads((private/'installation.json').read_bytes())
        self.assertEqual((private/normalized['hubs'][0]['photo']).read_bytes(),photo.read_bytes())

    def test_metadata_join_and_public_allowlist_remove_private_content_in_file(self):
        self.add_installation();self.build()
        db=database.connect(self.db,KEY,readonly=True)
        try:self.assertEqual(db.execute('SELECT count(*) FROM assigned_observations').fetchone()[0],3)
        finally:db.close()
        target=self.folder/'public';index=publication.publish(self.db,target,policy(),KEY)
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
        allowed=self.folder/'metadata-public';publication.publish(self.db,allowed,policy(['start_utc','end_utc','height_m']),KEY)
        db=sqlite3.connect(next(allowed.glob('*.sqlite3')))
        try:
            records=[json.loads(r[0]) for r in db.execute('SELECT metadata_json FROM periods')]
            self.assertEqual(set(records[0]),{'start_utc','end_utc','height_m'})
        finally:db.close()

    def test_no_grants_empty_and_all_measurements_explicitly_granted(self):
        self.build()
        empty=publication.publish(self.db,self.folder/'empty',{'schema_version':1,'stations':[]},KEY)
        self.assertEqual(empty['stations'],[])
        full_policy={'schema_version':1,'stations':[{**policy()['stations'][0],'series':'outdoor_measurements'}]}
        full=publication.publish(self.db,self.folder/'all',full_policy,KEY)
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
        db=database.connect(self.db,KEY,readonly=True)
        try:
            pairs=db.execute('SELECT timestamp_utc,site_id FROM assigned_observations ORDER BY timestamp_utc').fetchall()
            self.assertEqual(pairs,[("2026-12-03T12:00:00Z","SYNTHETISCH-MESSORT"),("2026-12-03T12:05:00Z","SYNTHETISCH-NEUER-ORT"),("2026-12-03T12:10:00Z","SYNTHETISCH-NEUER-ORT")])
        finally:db.close()
        moved['assignment_status']='offen';write_json(original,value);self.build()
        db=database.connect(self.db,KEY,readonly=True)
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
        public=self.folder/'filtered';index=publication.publish(self.db,public,chosen,KEY)
        self.assertEqual(len(index['stations'][0]['series']),4)
        for path in public.rglob('*'):
            if path.is_file():
                raw=path.read_bytes()
                for private in (b'PRIVATE-INDOOR',b'PRIVATE-CO2',b'PRIVATE-BATTERY',b'PRIVATE-AD',b'PRIVATE-UNKNOWN'):
                    self.assertNotIn(private,raw)

    def test_public_download_preserves_version_units_and_selected_stations(self):
        from ecowitt_hub.download import load_project
        from test_download import FakeSource
        self.build();public=self.folder/'release';index=publication.publish(self.db,public,policy(),KEY)
        source=FakeSource(public)
        project=self.folder/'project'
        loaded=load_project('synthetisch/hub',['oeffentlich'],['2026'],project,source=source)
        self.assertEqual(loaded['public_version'],index['version'])
        import csv
        table=next((Path(loaded['snapshot_dir'])/'stations/oeffentlich/tables').glob('*.csv'))
        with table.open() as stream:rows=list(csv.DictReader(stream))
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
        with self.assertRaises(HubError):publication.publish(self.db,self.folder/'bad',policy(),KEY)
        self.assertFalse((self.folder/'bad').exists())
        index=publication.publish(self.db,self.folder/'partial',policy(),KEY,allow_partial=True)
        self.assertEqual(index['collection_status'],'partial')
        missing=policy();missing['stations'][0]['series'][0]['field']='nicht.vorhanden'
        with self.assertRaises(HubError):publication.publish(self.db,self.folder/'missing',missing,KEY,allow_partial=True)
        self.assertFalse((self.folder/'missing').exists())
        old=next((self.folder/'partial').glob('*.sqlite3')).read_bytes()
        with self.assertRaises(HubError):publication.publish(self.db,self.folder/'partial',policy(),KEY,allow_partial=True)
        self.assertEqual(old,next((self.folder/'partial').glob('*.sqlite3')).read_bytes())

    def test_corruption_and_path_traversal_leave_no_restored_directory(self):
        self.build()
        db=database.connect(self.db,KEY)
        db.execute("INSERT INTO archive_files VALUES(?,?,?)",('../escape',digest(b'SYNTHETISCH'),b'SYNTHETISCH'));db.commit();db.close()
        with self.assertRaises(HubError):database.restore(self.db,self.folder/'escape-target',KEY)
        self.assertFalse((self.folder/'escape-target').exists())
        self.assertFalse((self.folder/'escape').exists())


@unittest.skipUnless(HAS_CIPHER, 'SQLCipher-Zusatzabhängigkeit nicht installiert.')
class VaultTests(unittest.TestCase):
    def setUp(self):
        import subprocess
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name);self.remote=self.folder/'remote.git';self.checkout=self.folder/'checkout'
        self.run=lambda *args: subprocess.run(['git',*map(str,args)],capture_output=True,check=True)
        self.run('init','--bare','--initial-branch=main',self.remote)
        self.run('clone',self.remote,self.checkout)
        (self.checkout/'README.md').write_text('Ausschließlich synthetischer Sicherungstest.\n')
        git(self.checkout,'add','README.md')
        git(self.checkout,'-c','user.name=Synthetisch','-c','user.email=synthetisch@example.invalid','commit','-m','Prüfbestand')
        git(self.checkout,'push','origin','main')
        self.config=self.folder/'stations.json';write_json(self.config,{'schema_version':1,'stations':[STATION]})
        self.addCleanup(patch.stopall)
        patch('ecowitt_hub.database.now',return_value=database.CUTOVER).start()
        patch.dict(os.environ,{'ECOWITT_DATABASE_PASSPHRASE':KEY}).start()
        self.work=self.folder/'work'
        vault_store.prepare(self.checkout,ReleaseSource(),self.work,KEY)
        fixture(self.work)

    def save(self):
        return save(self.checkout,self.config,source_repository='synthetisch/code',source_commit='a'*40,work_root=self.work)

    def test_new_single_station_installation_can_encrypt_before_cutover(self):
        with patch.dict(os.environ, {'ECOWITT_REQUIRE_ENCRYPTION': 'true'}), \
                patch('ecowitt_hub.database.now', return_value=CURRENT):
            self.save()
        tracked = git(self.checkout, 'ls-tree', '-r', '--name-only', 'HEAD').splitlines()
        self.assertIn('sealed/manifest.json', tracked)
        self.assertFalse(any(path.startswith('data/') for path in tracked))
        output = self.folder / 'published'
        with vault_store.snapshot(self.checkout) as encrypted:
            public = publication.publish(encrypted, output, policy(), KEY)
        self.assertEqual(len(public['stations']), 1)

    def test_secure_runner_resume_preserves_originals_and_stages_only_ciphertext(self):
        before=git(self.checkout,'rev-parse','HEAD');self.save()
        changes=git(self.checkout,'diff','--name-only',before,'HEAD').splitlines()
        self.assertTrue(changes);self.assertTrue(all(name.startswith('sealed/') for name in changes))
        tracked=git(self.checkout,'ls-tree','-r','--name-only','HEAD')
        self.assertNotIn('data/',tracked);self.assertNotIn('field/',tracked)
        next_checkout=self.folder/'next';self.run('clone',self.remote,next_checkout)
        source=ReleaseSource(failure=True);work=self.folder/'next-work'
        vault_store.prepare(next_checkout,source,work,KEY)
        self.assertEqual(source.calls,0)
        self.assertEqual({p.relative_to(self.work):p.read_bytes() for p in self.work.rglob('*') if p.is_file()},
                         {p.relative_to(work):p.read_bytes() for p in work.rglob('*') if p.is_file()})
        # Veröffentlichung nutzt denselben gesicherten Stand ohne Klartext-Rohdateien.
        with vault_store.snapshot(next_checkout) as database:
            index=publication.publish(database,self.folder/'published',policy(),KEY)
        self.assertEqual(index['stations'][0]['id'],'oeffentlich')

    def test_prior_plaintext_is_retained_but_new_full_contents_are_never_staged(self):
        # Zulässigen synthetischen Vorlaufbestand vor dem Stichtag erzeugen.
        from ecowitt_hub import archive_store
        with patch('ecowitt_hub.database.passphrase',return_value=None), patch('ecowitt_hub.database.now',return_value=CURRENT):
            archive_store.save(self.checkout,self.config,source_repository='synthetisch/code',source_commit='a'*40,work_root=self.work)
        legacy_commit=git(self.checkout,'rev-parse','HEAD')
        self.save()
        self.assertEqual(git(self.checkout,'diff','--name-only',legacy_commit,'HEAD','--','data'),'')
        self.assertIn('data/stations/synthetisch/raw',git(self.checkout,'ls-tree','-r','--name-only','HEAD'))

    def test_chunking_and_tampering_never_fall_back_to_old_plaintext(self):
        with patch('ecowitt_hub.vault_store.CHUNK_BYTES',4096):self.save()
        manifest=json.loads((self.checkout/'sealed/manifest.json').read_bytes())
        self.assertGreater(len(manifest['chunks']),1)
        with vault_store.snapshot(self.checkout) as database:
            self.assertEqual(database.stat().st_size,manifest['bytes'])
        first=self.checkout/'sealed'/manifest['chunks'][0]['file'];first.write_bytes(b'SYNTHETISCH-beschaedigt')
        with self.assertRaises(HubError):vault_store.prepare(self.checkout,ReleaseSource(),self.folder/'broken',KEY)
        self.assertFalse((self.folder/'broken').exists())
        (self.checkout/'sealed/manifest.json').unlink()
        with self.assertRaises(HubError):vault_store.prepare(self.checkout,ReleaseSource(),self.folder/'missing-manifest',KEY)
        self.assertFalse((self.folder/'missing-manifest').exists())

    def test_cutover_missing_key_driver_or_wrong_key_prevents_new_snapshot(self):
        with patch('ecowitt_hub.database.now',return_value=database.CUTOVER),patch('ecowitt_hub.database.passphrase',return_value=None):
            before=git(self.checkout,'rev-parse','HEAD')
            with self.assertRaises(HubError):self.save()
            self.assertEqual(before,git(self.checkout,'rev-parse','HEAD'))
            with self.assertRaises(HubError):vault_store.prepare(self.checkout,ReleaseSource(),self.folder/'absent',None)
        self.save()
        with self.assertRaises(HubError):vault_store.prepare(self.checkout,ReleaseSource(),self.folder/'wrong','SYNTHETISCH-FALSCH')
        self.assertFalse((self.folder/'wrong').exists())

    def test_changed_original_and_deleted_file_do_not_replace_saved_snapshot(self):
        self.save();before=git(self.checkout,'rev-parse','HEAD')
        path=next(p for p in self.work.rglob('*.json') if '/raw/' in p.as_posix() and not p.name.endswith('.request.json'))
        path.write_bytes(b'{"synthetisch":"veraendert"}')
        with self.assertRaises(HubError):self.save()
        self.assertEqual(before,git(self.checkout,'rev-parse','HEAD'))
        path.unlink()
        with self.assertRaises(HubError):self.save()
        self.assertEqual(before,git(self.checkout,'rev-parse','HEAD'))

if __name__=='__main__':unittest.main()
