"""Full local SQLite database with byte-exact archive restoration and field record import."""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path, PurePosixPath

from .api import HubError
from .storage import COLUMNS, ID, digest, file_digest, iso, now, timestamp, validate_stations

CODE_ROOT = Path(__file__).resolve().parents[1]
DATABASE = 'vollbestand.sqlite3'
COMMAND_ALIASES = {
    'build': 'build', 'sichern': 'build',
    'restore': 'restore', 'wiederherstellen': 'restore',
    'verify': 'verify', 'pruefen': 'verify',
    'import-field': 'import-field', 'feldaufnahme': 'import-field',
}
SCHEMA = """
PRAGMA user_version=1;
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE stations(station_id TEXT PRIMARY KEY, config_json TEXT NOT NULL);
CREATE TABLE archive_files(
    path TEXT PRIMARY KEY, sha256 TEXT NOT NULL, content BLOB NOT NULL);
CREATE TABLE observations(
    station_id TEXT NOT NULL REFERENCES stations,
    timestamp_utc TEXT NOT NULL, field TEXT NOT NULL, value TEXT NOT NULL,
    unit_id TEXT NOT NULL, unit TEXT NOT NULL, cycle TEXT NOT NULL, qc TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    PRIMARY KEY(station_id,timestamp_utc,field,cycle));
CREATE INDEX series ON observations(station_id,field,cycle,timestamp_utc);
CREATE TABLE hubs(
    station_id TEXT NOT NULL REFERENCES stations, hub_id TEXT NOT NULL,
    record_json TEXT NOT NULL, metadata_sha256 TEXT NOT NULL,
    PRIMARY KEY(station_id,hub_id));
CREATE TABLE deployments(
    station_id TEXT NOT NULL, deployment_id TEXT NOT NULL, hub_id TEXT NOT NULL,
    sensor_id TEXT NOT NULL, group_id TEXT NOT NULL, channel TEXT NOT NULL,
    site_id TEXT NOT NULL, longitude TEXT NOT NULL, latitude TEXT NOT NULL,
    height_m TEXT NOT NULL, depth_m TEXT NOT NULL,
    start_utc TEXT NOT NULL, end_utc TEXT, confirmed INTEGER NOT NULL,
    record_json TEXT NOT NULL, metadata_sha256 TEXT NOT NULL,
    PRIMARY KEY(station_id,deployment_id),
    FOREIGN KEY(station_id,hub_id) REFERENCES hubs);
CREATE TABLE mappings(
    station_id TEXT NOT NULL, mapping_id TEXT NOT NULL,
    deployment_id TEXT NOT NULL, api_field TEXT NOT NULL,
    variable TEXT NOT NULL, time_support TEXT NOT NULL, confirmed INTEGER NOT NULL,
    record_json TEXT NOT NULL,
    PRIMARY KEY(station_id,mapping_id),
    FOREIGN KEY(station_id,deployment_id) REFERENCES deployments);
CREATE VIEW assigned_observations AS
SELECT o.*, d.deployment_id, d.sensor_id, d.site_id, d.longitude,d.latitude,
       d.height_m,d.depth_m,d.start_utc,d.end_utc,m.variable,m.time_support,
       d.metadata_sha256
FROM observations o JOIN mappings m ON m.station_id=o.station_id AND m.api_field=o.field
JOIN deployments d ON d.station_id=m.station_id AND d.deployment_id=m.deployment_id
WHERE m.confirmed=1 AND d.confirmed=1 AND o.timestamp_utc>=d.start_utc
      AND (d.end_utc IS NULL OR o.timestamp_utc<d.end_utc);
"""


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def outside_repo(path):
    path = Path(path).expanduser().resolve()
    if path == CODE_ROOT or path.is_relative_to(CODE_ROOT):
        raise HubError('Store data files outside the code repository.')
    return path


def connect(path, *, readonly=False):
    db = None
    try:
        name = Path(path).resolve().as_uri() + '?mode=ro' if readonly else str(path)
        db = sqlite3.connect(name, uri=readonly)
        db.execute('PRAGMA temp_store=MEMORY')
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('SELECT count(*) FROM sqlite_master').fetchone()
        return db
    except Exception:
        if db is not None:
            db.close()
        raise HubError('Cannot open SQLite database. Check path and file integrity.') from None


def verify(db):
    if db.execute('PRAGMA user_version').fetchone() != (1,):
        raise HubError('Unknown full-database schema version.')
    if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)] or db.execute('PRAGMA foreign_key_check').fetchall():
        raise HubError('Database structure or provenance foreign keys are corrupted.')


def safe_relative(name):
    p = PurePosixPath(name)
    if (p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name
            or not p.parts or str(p) != name):
        raise HubError('Invalid archive file path inside database.')
    return p


def response_units(data):
    """Extract only explicitly reported units from API responses; never guess conversions."""
    result = {}
    def walk(node, prefix):
        if not isinstance(node, dict):
            return
        if 'list' in node:
            unit = node.get('unit', '')
            if isinstance(unit, str):
                result[prefix] = unit
            return
        for key, value in node.items():
            walk(value, f'{prefix}.{key}' if prefix else key)
    walk(data, '')
    return result


def add_field_data(db, root):
    from .formular import validate
    for path in sorted((root / 'field').glob('*/installation.json')):
        value = validate(json.loads(path.read_bytes()))
        station = path.parent.name
        if len(value['hubs']) != 1 or value['hubs'][0]['hub_station_id'] != station:
            raise HubError('Field record requires exactly one hub installation with matching station ID.')
        sha = digest(path.read_bytes())
        for hub in value['hubs']:
            db.execute('INSERT INTO hubs VALUES(?,?,?,?)', (station, hub['hub_id'], encoded(hub), sha))
        for group, rows in value['deployments'].items():
            for row in rows:
                db.execute('INSERT INTO deployments VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (
                    station, row['deployment_id'], row['hub_id'], row['sensor_id'], group, row['channel'],
                    row['site_id'], row['longitude'], row['latitude'], row['height_m'], row['depth_m'],
                    iso(timestamp(row['start_utc'])), iso(timestamp(row['end_utc'])) if row['end_utc'] else None,
                    int(row['use_status'] == 'aktiv' and row['assignment_status'] == 'bestaetigt'), encoded(row), sha))
        for row in value['mappings']:
            db.execute('INSERT INTO mappings VALUES(?,?,?,?,?,?,?,?)', (
                station, row['mapping_id'], row['deployment_id'], row['api_field'], row['variable'],
                row['time_support'], int(row['verification'] == 'bestaetigt'), encoded(row)))


def build(root, destination, config, *, source=None):
    """Atomically build a local SQLite full database from the per-station archive."""
    root, destination = outside_repo(root), outside_repo(destination)
    if destination.is_relative_to(root) or root.is_relative_to(destination):
        raise HubError('Choose a database output path outside the working archive directory.')
    from .archive_store import check_files, read_state
    check_files(root)
    read_state(root)
    validate_stations(config)
    config = {'schema_version': 1, 'stations': config['stations']}
    known = {s['id']: s for s in config['stations']}
    for directory in (root / 'stations').glob('*'):
        if directory.is_dir():
            known.setdefault(directory.name, {'id': directory.name, 'name': directory.name, 'enabled': False})
    for directory in (root / 'field').glob('*'):
        if directory.is_dir() and directory.name not in known:
            raise HubError('Field record references an unknown station.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.full-db-', dir=destination.parent) as td:
        target = Path(td) / DATABASE
        fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        db = connect(target)
        try:
            db.executescript(SCHEMA)
            metadata = {'schema_version': 1, 'created_utc': iso(now()), 'stations_config': config,
                        'source': source or {}, 'assignment_note': 'Assigned at observation timestamp; review time support of aggregated values separately.'}
            reports = sorted((root / 'reports').glob('*.json'))
            if reports:
                report = json.loads(reports[-1].read_bytes())
                metadata['last_collection_utc'] = iso(timestamp(report['fetched_utc']))
                metadata['collection_status'] = 'partial' if report.get('errors') or report.get('pending') else 'complete'
            else:
                metadata['collection_status'] = 'unknown'
            db.executemany('INSERT INTO metadata VALUES(?,?)', [(k, encoded(v)) for k, v in metadata.items()])
            db.executemany('INSERT INTO stations VALUES(?,?)', [(s, encoded(v)) for s, v in sorted(known.items())])
            raw_hashes, units = {}, {}
            for path in sorted(root.rglob('*')):
                if not path.is_file():
                    continue
                raw = path.read_bytes()
                relative = path.relative_to(root).as_posix()
                db.execute('INSERT INTO archive_files VALUES(?,?,?)', (relative, digest(raw), raw))
                if relative.startswith('stations/') and '/raw/' in relative and not relative.endswith('.request.json'):
                    station = relative.split('/')[1]
                    sha = digest(raw)
                    raw_hashes.setdefault(station, set()).add(sha)
                    units[(station, sha)] = response_units(json.loads(raw).get('data'))
            for station in sorted(known):
                for path in sorted((root / 'stations' / station / 'tables').glob('*.csv')):
                    reader = csv.DictReader(io.StringIO(path.read_text(encoding='utf-8-sig')))
                    if reader.fieldnames != COLUMNS:
                        raise HubError('Archive contains an unrecognized measurement table format.')
                    for row in reader:
                        if None in row or any(v is None for v in row.values()):
                            raise HubError('Incomplete measurement table row.')
                        if row['source_sha256'] not in raw_hashes.get(station, set()):
                            raise HubError('Observation lacks unmodified original API response; build aborted.')
                        stamp = iso(timestamp(row['timestamp_utc']))
                        unit = units.get((station, row['source_sha256']), {}).get(row['field'], '')
                        db.execute('INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?)', (
                            station, stamp, row['field'], row['value'], row['unit_id'], unit, row['cycle'], row['qc'], row['source_sha256']))
            add_field_data(db, root)
            db.commit()
            verify(db)
        except HubError:
            raise
        except Exception:
            raise HubError('Failed to build full database. Check archive and field records.') from None
        finally:
            db.close()
        check = connect(target, readonly=True)
        try:
            verify(check)
        finally:
            check.close()
        target.replace(destination)
    return {'schema_version': 1, 'format': 'sqlite3', 'sha256': file_digest(destination),
            'bytes': destination.stat().st_size, 'created_utc': metadata['created_utc']}


def restore(database, destination):
    """Restore the full archive byte-for-byte into a new private working directory."""
    database, destination = outside_repo(database), outside_repo(destination)
    if destination.exists():
        raise HubError('Restoration requires a new, non-existing destination directory.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    db = connect(database, readonly=True)
    try:
        verify(db)
        with tempfile.TemporaryDirectory(prefix='.restore-', dir=destination.parent) as td:
            staged = Path(td) / 'data'
            staged.mkdir(mode=0o700)
            for name, sha, raw in db.execute('SELECT path,sha256,content FROM archive_files ORDER BY path'):
                relative = safe_relative(name)
                if digest(raw) != sha:
                    raise HubError('Archive file failed SHA-256 provenance verification.')
                target = staged.joinpath(*relative.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
            from .archive_store import check_files, read_state
            check_files(staged)
            read_state(staged)
            staged.replace(destination)
    except HubError:
        raise
    except Exception:
        raise HubError('Restoration failed. No empty archive was created.') from None
    finally:
        db.close()


def import_field(installation, root):
    """Import a validated field record and its relative photos into the private archive."""
    from .felddaten import read_installation, photo_paths, safe_file
    installation, root = outside_repo(installation), outside_repo(root)
    original, value = read_installation(installation)
    if len(value['hubs']) != 1 or not ID.fullmatch(value['hubs'][0]['hub_station_id']):
        raise HubError('Exactly one hub installation with a valid station ID is required.')
    station = value['hubs'][0]['hub_station_id']
    target = root / 'field' / station
    # A record holds the full deployment history; update explicitly via a fresh working
    # copy so previous deployments are never silently dropped.
    if target.exists():
        raise HubError('Field record already exists for this station. Merge deployment history before replacing.')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.field-import-', dir=target.parent) as td:
        staged = Path(td) / station
        staged.mkdir(mode=0o700)
        original_dir = staged / 'original'
        original_dir.mkdir()
        original_name = 'installation' + installation.suffix.lower()
        (original_dir / original_name).write_bytes(original)
        for relative in photo_paths(value):
            source = safe_file(installation.parent, relative)
            if safe_relative(relative).parts[0] == original_name:
                raise HubError('Photo path collides with original installation file.')
            photo = original_dir / safe_relative(relative)
            photo.parent.mkdir(parents=True, exist_ok=True)
            photo.write_bytes(source.read_bytes())
        # Original file and relative attachments form an immutable unit;
        # normalized working JSON points explicitly into original/.
        for row in [*value['hubs'], *(r for rows in value['deployments'].values() for r in rows)]:
            for name in ('photo', 'code_photo'):
                if row.get(name):
                    row[name] = 'original/' + row[name].replace('\\', '/')
        (staged / 'installation.json').write_text(encoded(value) + '\n', encoding='utf-8')
        staged.replace(target)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=list(COMMAND_ALIASES))
    parser.add_argument('--data', '--daten', dest='data', type=Path)
    parser.add_argument('--database', '--datenbank', dest='database', type=Path)
    parser.add_argument('--config', type=Path, default=CODE_ROOT / 'config/stations.json')
    parser.add_argument('--installation', type=Path)
    args = parser.parse_args(argv)
    command = COMMAND_ALIASES[args.command]
    try:
        if command == 'import-field':
            if not args.installation or not args.data:
                raise HubError('--installation and --data are required.')
            import_field(args.installation, args.data)
        else:
            if not args.database:
                raise HubError('--database is required.')
            if command == 'build':
                if not args.data:
                    raise HubError('--data is required.')
                build(args.data, args.database, json.loads(args.config.read_bytes()))
            elif command == 'restore':
                if not args.data:
                    raise HubError('--data is required.')
                restore(args.database, args.data)
            else:
                db = connect(outside_repo(args.database), readonly=True)
                try:
                    verify(db)
                finally:
                    db.close()
        print('Local operation succeeded. No public release or live API fetch performed.')
    except HubError as exc:
        print(f'Aborted: {exc}', file=sys.stderr)
        return 2
    except Exception:
        print('Aborted: archive, database, or field record is invalid.', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
