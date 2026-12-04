"""Öffentlichen SQLite-Auszug und Dashboard ausschließlich nach Freigabeliste bauen."""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

from .api import HubError
from .database import CODE_ROOT, connect, encoded, outside_repo, passphrase, verify
from .storage import ID, digest, file_digest, iso, now, timestamp
from .measurement_catalog import measurement_label

METADATA = {'model', 'height_m', 'depth_m', 'start_utc', 'end_utc', 'longitude', 'latitude'}
CYCLES = {'5min', '30min', '4hour', '1day'}
MAX_SITE_BYTES = 950 * 1024**2
PUBLIC_SCHEMA = """
PRAGMA user_version=1;
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE stations(station_id TEXT PRIMARY KEY,name TEXT NOT NULL);
CREATE TABLE series(station_id TEXT NOT NULL,series_id TEXT NOT NULL,api_field TEXT NOT NULL,label TEXT NOT NULL,
    unit_label TEXT NOT NULL,PRIMARY KEY(station_id,series_id),
    FOREIGN KEY(station_id) REFERENCES stations);
CREATE TABLE observations(station_id TEXT NOT NULL,series_id TEXT NOT NULL,
    timestamp_utc TEXT NOT NULL,value TEXT NOT NULL,unit_id TEXT NOT NULL,unit TEXT NOT NULL,
    cycle TEXT NOT NULL,qc TEXT NOT NULL,
    PRIMARY KEY(station_id,series_id,timestamp_utc,cycle),
    FOREIGN KEY(station_id,series_id) REFERENCES series);
CREATE INDEX series_time ON observations(station_id,series_id,cycle,timestamp_utc);
CREATE TABLE periods(station_id TEXT NOT NULL,series_id TEXT NOT NULL,
    start_utc TEXT NOT NULL,end_utc TEXT,metadata_json TEXT NOT NULL,
    FOREIGN KEY(station_id,series_id) REFERENCES series);
"""


def read_policy(path):
    try:
        return validate_policy(json.loads(Path(path).read_bytes()))
    except HubError:
        raise
    except Exception:
        raise HubError('Freigabeliste ist nicht lesbar oder ungültig.') from None


def validate_policy(value):
    def fail():
        raise HubError('Freigabeliste ungültig: nur explizite Stationen, Messreihen, Auflösungen und erlaubte Metadaten verwenden.')
    def text(v):
        return isinstance(v, str) and bool(v.strip())
    def slug(v):
        return isinstance(v, str) and ID.fullmatch(v)
    if not isinstance(value, dict) or set(value) != {'schema_version', 'stations'} or value['schema_version'] != 1 or not isinstance(value['stations'], list):
        fail()
    seen, public_ids = set(), set()
    for station in value['stations']:
        if not isinstance(station, dict) or set(station) != {'station_id', 'public_id', 'name', 'series'}:
            fail()
        if not slug(station['station_id']) or not slug(station['public_id']) or not text(station['name']):
            fail()
        if (station['station_id'] in seen or station['public_id'] in public_ids
                or not (isinstance(station['series'], list) or station['series'] == 'outdoor_measurements')):
            fail()
        seen.add(station['station_id'])
        public_ids.add(station['public_id'])
        if station['series'] == 'outdoor_measurements':
            continue
        fields, aliases = set(), set()
        for series in station['series']:
            if not isinstance(series, dict) or set(series) != {'field', 'public_id', 'label', 'unit_label', 'cycles', 'metadata'}:
                fail()
            if (not text(series['field']) or '*' in series['field'] or not slug(series['public_id'])
                    or not text(series['label']) or not isinstance(series['unit_label'], str)):
                fail()
            if series['field'] in fields or series['public_id'] in aliases:
                fail()
            fields.add(series['field'])
            aliases.add(series['public_id'])
            if not measurement_label(series['field']):
                raise HubError('Nur dokumentierte Außenmessfelder freigeben; Indoor-, Batterie- und Zusatzdaten sind ausgeschlossen.')
            cycles, metadata = series['cycles'], series['metadata']
            if (not isinstance(cycles, list) or not cycles or not all(isinstance(c, str) for c in cycles)
                    or len(cycles) != len(set(cycles)) or set(cycles) - CYCLES):
                fail()
            if (not isinstance(metadata, list) or not all(isinstance(m, str) for m in metadata)
                    or len(metadata) != len(set(metadata)) or set(metadata) - METADATA):
                fail()
            if metadata and not {'start_utc', 'end_utc'} <= set(metadata):
                raise HubError('Freigegebene Einsatzmetadaten benötigen auch start_utc und end_utc zur zeitlichen Einordnung.')
            if bool('longitude' in metadata) != bool('latitude' in metadata):
                raise HubError('Koordinaten nur gemeinsam und ausdrücklich freigeben.')
    return value


def publish(database, destination, policy, key, *, allow_partial=False):
    """Frische öffentliche Datei; keine Kopie/VACUUM einer privaten Datenbank."""
    policy = validate_policy(policy)
    destination = outside_repo(destination)
    if destination.exists():
        raise HubError('Öffentliche Ausgabe braucht einen neuen Zielordner.')
    source = connect(outside_repo(database), key, readonly=True)
    try:
        verify(source)
        private_meta = {k: json.loads(v) for k, v in source.execute('SELECT key,value FROM metadata')}
        if private_meta.get('collection_status') != 'complete' and not allow_partial:
            raise HubError('Unvollständiger Datenstand. Nur mit --teilstand ausdrücklich freigeben.')
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.freigabe-', dir=destination.parent) as td:
            stage = Path(td) / 'public'
            stage.mkdir()
            public = sqlite3.connect(stage / 'public.sqlite3')
            try:
                public.executescript(PUBLIC_SCHEMA)
                public.execute('PRAGMA foreign_keys=ON')
                meta = {'schema_version': 1, 'created_utc': iso(now()),
                        'last_collection_utc': private_meta.get('last_collection_utc'),
                        'collection_status': private_meta['collection_status'],
                        'notice': 'received bedeutet empfangen, nicht fachlich validiert. Nur ausdrücklich freigegebene Inhalte.'}
                public.executemany('INSERT INTO metadata VALUES(?,?)', [(k, encoded(v)) for k, v in meta.items()])
                station_index = []
                (stage / 'series').mkdir()
                for station in policy['stations']:
                    internal, alias = station['station_id'], station['public_id']
                    if not source.execute('SELECT 1 FROM stations WHERE station_id=?', (internal,)).fetchone():
                        raise HubError('Freigegebene Station fehlt im Vollbestand. Veröffentlichung abgebrochen.')
                    public.execute('INSERT INTO stations VALUES(?,?)', (alias, station['name']))
                    series_index = []
                    selected_series = station['series']
                    if selected_series == 'outdoor_measurements':
                        # Explizite Stationsfreigabe für Messwerte, ohne Feldmetadaten.
                        selected_series = []
                        for (field,) in source.execute('SELECT DISTINCT field FROM observations WHERE station_id=? ORDER BY field', (internal,)):
                            label = measurement_label(field)
                            if label is None:
                                continue
                            available = {c for (c,) in source.execute('SELECT DISTINCT cycle FROM observations WHERE station_id=? AND field=?', (internal, field))}
                            cycles = [c for c in ('5min', '30min', '4hour', '1day') if c in available]
                            selected_series.append({'field': field, 'public_id': 'reihe-' + digest(field.encode())[:16],
                                                    'label': label, 'unit_label': '', 'cycles': cycles, 'metadata': []})
                    for series in selected_series:
                        sid = series['public_id']
                        public.execute('INSERT INTO series VALUES(?,?,?,?,?)', (alias, sid, series['field'], series['label'], series['unit_label']))
                        rows = []
                        for cycle in series['cycles']:
                            # Ausschließlich parametrisierte Auswahl exakter API-Felder.
                            selected = source.execute(
                                'SELECT timestamp_utc,value,unit_id,unit,cycle,qc FROM observations '
                                'WHERE station_id=? AND field=? AND cycle=? ORDER BY timestamp_utc',
                                (internal, series['field'], cycle))
                            for row in selected:
                                public.execute('INSERT INTO observations VALUES(?,?,?,?,?,?,?,?)', (alias, sid, *row))
                                rows.append(dict(zip(('timestamp_utc', 'value', 'unit_id', 'unit', 'cycle', 'qc'), row)))
                        if not rows:
                            raise HubError('Freigegebene Messreihe enthält keine Werte in der gewählten Auflösung. API-Feld und Freigabe prüfen.')
                        periods = []
                        if series['metadata']:
                            for start, end, record in source.execute(
                                'SELECT d.start_utc,d.end_utc,d.record_json FROM deployments d JOIN mappings m '
                                'ON d.station_id=m.station_id AND d.deployment_id=m.deployment_id '
                                'WHERE m.station_id=? AND m.api_field=? AND m.confirmed=1 AND d.confirmed=1 '
                                'ORDER BY d.start_utc', (internal, series['field'])):
                                values = json.loads(record)
                                values.update(start_utc=start, end_utc=end)
                                approved = {k: values[k] for k in series['metadata']}
                                public.execute('INSERT INTO periods VALUES(?,?,?,?,?)', (alias, sid, start, end, encoded(approved)))
                                periods.append(approved)
                        filename = f'series/{alias}--{sid}.json'
                        payload = {'station_id': alias, 'series_id': sid, 'observations': rows, 'periods': periods}
                        raw = (encoded(payload) + '\n').encode()
                        (stage / filename).write_bytes(raw)
                        priority = {'5min': 4, '30min': 3, '4hour': 2, '1day': 1}
                        latest = max(rows, key=lambda r: (r['timestamp_utc'], priority[r['cycle']]), default=None)
                        series_index.append({'id': sid, 'api_field': series['field'], 'label': series['label'], 'unit_label': series['unit_label'],
                                             'cycles': series['cycles'], 'rows': len(rows), 'file': filename, 'sha256': digest(raw),
                                             'latest': latest})
                    station_index.append({'id': alias, 'name': station['name'], 'series': series_index})
                public.commit()
                if public.execute('PRAGMA integrity_check').fetchall() != [('ok',)] or public.execute('PRAGMA foreign_key_check').fetchall():
                    raise HubError('Öffentlicher Auszug besteht die Prüfung nicht.')
            finally:
                public.close()
            database_sha = file_digest(stage / 'public.sqlite3')
            index = {**meta, 'format': 'ecowitt-public-sqlite-v1', 'database_file': 'public.sqlite3',
                     'sha256': database_sha, 'bytes': (stage / 'public.sqlite3').stat().st_size, 'version': database_sha,
                     'stations': station_index}
            (stage / 'public-index.json').write_text(encoded(index) + '\n', encoding='utf-8')
            # Die Browserdaten werden aus derselben Transaktion erzeugt, die SQLite-Datei
            # bleibt der verbindliche Auszug für Download und externe Analyse.
            template = Path(__file__).resolve().parent / 'dashboard'
            for path in template.iterdir():
                if path.is_file():
                    shutil.copyfile(path, stage / path.name)
            if sum(p.stat().st_size for p in stage.rglob('*') if p.is_file()) >= MAX_SITE_BYTES:
                raise HubError('Öffentliche Ausgabe überschreitet das Größenbudget für GitHub Pages. Freigabe verkleinern oder Ablage wechseln.')
            stage.replace(destination)
        return index
    finally:
        source.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--datenbank', type=Path)
    inputs.add_argument('--archivcheckout', type=Path)
    parser.add_argument('--ziel', type=Path, required=True)
    parser.add_argument('--freigabe', type=Path, default=CODE_ROOT / 'config/freigabe.json')
    parser.add_argument('--teilstand', action='store_true')
    args = parser.parse_args(argv)
    try:
        policy, key = read_policy(args.freigabe), passphrase()
        if args.archivcheckout:
            from .archive_store import archive_root, git, read_state, check_files
            from .database import build, guard_plaintext, require_passphrase
            from .vault_store import exists, snapshot
            require_passphrase(key)
            if git(args.archivcheckout, 'status', '--porcelain', '--untracked-files=all'):
                raise HubError('Nur einen unveränderten gesicherten Archivcommit freigeben.')
            if git(args.archivcheckout, 'rev-parse', 'HEAD') != git(args.archivcheckout, 'rev-parse', '@{upstream}'):
                raise HubError('Der Archivcommit ist nicht entfernt gesichert.')
            if exists(args.archivcheckout):
                with snapshot(args.archivcheckout) as db:
                    index = publish(db, args.ziel, policy, key, allow_partial=args.teilstand)
            else:
                # Vor dem Stichtag den bestehenden Vorlaufbestand einlesen.
                guard_plaintext()
                root = archive_root(args.archivcheckout)
                check_files(root)
                config = read_state(root)['stations_config']
                with tempfile.TemporaryDirectory(prefix='ecowitt-vorlauf-') as td:
                    db = Path(td) / 'vollbestand.sqlite3'
                    build(root, db, config, key)
                    index = publish(db, args.ziel, policy, key, allow_partial=args.teilstand)
        else:
            index = publish(args.datenbank, args.ziel, policy, key, allow_partial=args.teilstand)
        print(f'Öffentlicher Auszug erstellt: {len(index["stations"])} freigegebene Stationen; Version {index["version"][:12]}.')
    except HubError as exc:
        print(f'Abbruch: {exc}', file=sys.stderr)
        return 2
    except Exception:
        print('Abbruch: Vollbestand oder Freigabe ungültig. Letzte öffentliche Version beibehalten.', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
