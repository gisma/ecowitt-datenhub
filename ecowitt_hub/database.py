"""Vollbestand als SQLCipher-Datenbank, mit bytegetreuer Archivwiederherstellung.

Passphrase nur aus lokaler Zugangskonfiguration oder ECOWITT_DATABASE_PASSPHRASE.
Keine Schlüsselargumente, keine unverschlüsselte Ersatzdatenbank.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path, PurePosixPath

from .api import HubError
from .storage import COLUMNS, ID, digest, file_digest, iso, now, timestamp, validate_stations

CUTOVER = timestamp('2026-12-14T23:00:00Z')
CODE_ROOT = Path(__file__).resolve().parents[1]
DATABASE = 'vollbestand.sqlite3'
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
        raise HubError('Daten außerhalb des Code-Repos speichern.')
    return path


def encryption_required(at=None):
    return os.environ.get('ECOWITT_REQUIRE_ENCRYPTION') == 'true' or (at or now()) >= CUTOVER


def guard_plaintext(at=None):
    if encryption_required(at):
        raise HubError('Für dieses Archiv sind unverschlüsselte Vollbestand-Ausgaben gesperrt.')


def passphrase(settings=None):
    value = os.environ.get('ECOWITT_DATABASE_PASSPHRASE') or None
    if value is None and settings is not None:
        value = settings.get('database_passphrase')
    if value is None:
        # Dieselbe lokale Zugangskonfiguration wie beim bestehenden Abruf.
        from .__main__ import settings_path, settings as read_settings
        path = outside_repo(settings_path())
        value = read_settings(path).get('database_passphrase')
    if value is not None and (not isinstance(value, str) or not value.strip() or '\x00' in value):
        raise HubError('Datenbank-Passphrase ist leer oder ungültig.')
    return value


def require_passphrase(value):
    if not isinstance(value, str) or not value.strip() or '\x00' in value:
        raise HubError('ECOWITT_DATABASE_PASSPHRASE bzw. lokale database_passphrase fehlt. Keine unverschlüsselte Ersatzsicherung.')


def connect(path, key, *, readonly=False):
    require_passphrase(key)
    try:
        from sqlcipher3 import dbapi2 as sqlcipher
    except ImportError:
        raise HubError('SQLCipher fehlt. Die optionale Abhängigkeit verschluesselung installieren.') from None
    db = None
    try:
        name = Path(path).resolve().as_uri() + '?mode=ro' if readonly else str(path)
        db = sqlcipher.connect(name, uri=readonly)
        # Schlüssel nie protokollieren; SQLCipher-interne Fehlerausgabe abschalten.
        db.execute('PRAGMA cipher_log_level=NONE')
        version = db.execute('PRAGMA cipher_version').fetchone()
        if not version or str(version[0]).split('.')[0] != '4':
            raise HubError('Treiber unterstützt keine nachgewiesene SQLCipher-Verschlüsselung.')
        db.execute("PRAGMA key='" + key.replace("'", "''") + "'")
        db.execute('PRAGMA cipher_compatibility=4')
        db.execute('PRAGMA temp_store=MEMORY')
        db.execute('PRAGMA cipher_memory_security=ON')
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('SELECT count(*) FROM sqlite_master').fetchone()
        return db
    except Exception:
        if db is not None:
            db.close()
        raise HubError('Verschlüsselte Datenbank kann nicht geöffnet werden. Passphrase, Treiber und Datei prüfen.') from None


def verify(db):
    if db.execute('PRAGMA user_version').fetchone() != (1,):
        raise HubError('Unbekannte Vollbestand-Version.')
    if db.execute('PRAGMA cipher_integrity_check').fetchall():
        raise HubError('Verschlüsselte Datenbank besteht die Integritätsprüfung nicht.')
    if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)] or db.execute('PRAGMA foreign_key_check').fetchall():
        raise HubError('Datenbankstruktur oder Herkunftsverweise sind beschädigt.')


def safe_relative(name):
    p = PurePosixPath(name)
    if (p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name
            or not p.parts or str(p) != name):
        raise HubError('Ungültiger Archivpfad in der Datenbank.')
    return p


def response_units(data):
    """Nur tatsächlich gelieferte Einheiten übernehmen, keine Umrechnung raten."""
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
            raise HubError('Feldaufnahme braucht genau eine Installation mit passender Stations-ID.')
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


def build(root, destination, config, key, *, source=None):
    """Neuen verschlüsselten Vollbestand atomar aus dem stationsweisen Archiv bauen."""
    require_passphrase(key)
    root, destination = outside_repo(root), outside_repo(destination)
    if destination.is_relative_to(root) or root.is_relative_to(destination):
        raise HubError('Datenbankziel außerhalb des Arbeitsarchivs wählen.')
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
            raise HubError('Feldaufnahme verweist auf eine unbekannte Station.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.vollbestand-', dir=destination.parent) as td:
        target = Path(td) / DATABASE
        fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        db = connect(target, key)
        try:
            db.executescript(SCHEMA)
            metadata = {'schema_version': 1, 'created_utc': iso(now()), 'stations_config': config,
                        'source': source or {}, 'assignment_note': 'Zuordnung am Messzeitstempel; zeitliche Unterstützung gesondert beachten.'}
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
                        raise HubError('Archiv enthält eine unbekannte Messtabelle.')
                    for row in reader:
                        if None in row or any(v is None for v in row.values()):
                            raise HubError('Unvollständige Messtabellenzeile.')
                        if row['source_sha256'] not in raw_hashes.get(station, set()):
                            raise HubError('Messwert ohne unveränderte Originalantwort; Sicherung abgebrochen.')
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
            raise HubError('Vollbestand konnte nicht vollständig aufgebaut werden. Archiv und Feldaufnahme prüfen.') from None
        finally:
            db.close()
        # Erneutes Öffnen prüft auch den tatsächlich geschriebenen Schlüssel/Header.
        check = connect(target, key, readonly=True)
        try:
            verify(check)
        finally:
            check.close()
        with target.open('rb') as stream:
            if stream.read(16) == b'SQLite format 3\x00':
                raise HubError('Unerwartet unverschlüsselte Datenbank. Keine Sicherung veröffentlicht.')
        target.replace(destination)
    return {'schema_version': 1, 'format': 'sqlcipher-4', 'sha256': file_digest(destination),
            'bytes': destination.stat().st_size, 'created_utc': metadata['created_utc']}


def restore(database, destination, key):
    """Vollständiges Archiv in einen neuen privaten Arbeitsordner wiederherstellen."""
    database, destination = outside_repo(database), outside_repo(destination)
    if destination.exists():
        raise HubError('Wiederherstellung benötigt einen neuen Arbeitsordner.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    db = connect(database, key, readonly=True)
    try:
        verify(db)
        with tempfile.TemporaryDirectory(prefix='.wiederherstellung-', dir=destination.parent) as td:
            staged = Path(td) / 'data'
            staged.mkdir(mode=0o700)
            for name, sha, raw in db.execute('SELECT path,sha256,content FROM archive_files ORDER BY path'):
                relative = safe_relative(name)
                if digest(raw) != sha:
                    raise HubError('Archivdatei besteht die Herkunftsprüfung nicht.')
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
        raise HubError('Wiederherstellung fehlgeschlagen. Kein neuer Leerbestand angelegt.') from None
    finally:
        db.close()


def import_field(installation, root):
    """Geprüfte Feldaufnahme samt Anhängen lokal in den Vollbestand übernehmen."""
    from .felddaten import read_installation, photo_paths, safe_file
    installation, root = outside_repo(installation), outside_repo(root)
    original, value = read_installation(installation)
    if len(value['hubs']) != 1 or not ID.fullmatch(value['hubs'][0]['hub_station_id']):
        raise HubError('Genau eine Installation mit gültiger Hub-Stations-ID benötigt.')
    station = value['hubs'][0]['hub_station_id']
    target = root / 'field' / station
    # Eine Aufnahme hält die gesamte Einsatzgeschichte; Aktualisierung explizit
    # durch eine neue Arbeitskopie vornehmen, damit kein alter Einsatz verschwindet.
    if target.exists():
        raise HubError('Feldaufnahme für diese Station bereits vorhanden. Einsatzgeschichte vor dem Ersetzen zusammenführen.')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.feldaufnahme-', dir=target.parent) as td:
        staged = Path(td) / station
        staged.mkdir(mode=0o700)
        original_dir = staged / 'original'
        original_dir.mkdir()
        original_name = 'installation' + installation.suffix.lower()
        (original_dir / original_name).write_bytes(original)
        for relative in photo_paths(value):
            source = safe_file(installation.parent, relative)
            if safe_relative(relative).parts[0] == original_name:
                raise HubError('Fotoverweis kollidiert mit der Originalaufnahme.')
            photo = original_dir / safe_relative(relative)
            photo.parent.mkdir(parents=True, exist_ok=True)
            photo.write_bytes(source.read_bytes())
        # Original und seine relativen Anhänge bilden eine unveränderte Einheit.
        # Die normalisierte Arbeitsdatei verweist ausdrücklich in diesen Ordner.
        for row in [*value['hubs'], *(r for rows in value['deployments'].values() for r in rows)]:
            for name in ('photo', 'code_photo'):
                if row.get(name):
                    row[name] = 'original/' + row[name].replace('\\', '/')
        (staged / 'installation.json').write_text(encoded(value) + '\n', encoding='utf-8')
        staged.replace(target)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['sichern', 'wiederherstellen', 'pruefen', 'feldaufnahme', 'zusammensetzen'])
    parser.add_argument('--daten', type=Path)
    parser.add_argument('--datenbank', type=Path)
    parser.add_argument('--config', type=Path, default=CODE_ROOT / 'config/stations.json')
    parser.add_argument('--installation', type=Path)
    parser.add_argument('--archivcheckout', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'feldaufnahme':
            if not args.installation or not args.daten:
                raise HubError('--installation und --daten fehlen.')
            import_field(args.installation, args.daten)
        elif args.command == 'zusammensetzen':
            if not args.archivcheckout or not args.datenbank:
                raise HubError('--archivcheckout und --datenbank fehlen.')
            from .vault_store import snapshot
            target = outside_repo(args.datenbank)
            if target.exists():
                raise HubError('Neue Zieldatei für die zusammengesetzte Datenbank verwenden.')
            target.parent.mkdir(parents=True, exist_ok=True)
            with snapshot(args.archivcheckout) as db:
                # Die Datei bleibt verschlüsselt; hierfür wird keine Passphrase benötigt.
                with target.open('xb') as stream, db.open('rb') as source:
                    shutil.copyfileobj(source, stream)
        else:
            if not args.datenbank:
                raise HubError('--datenbank fehlt.')
            key = passphrase()
            require_passphrase(key)
            if args.command == 'sichern':
                if not args.daten:
                    raise HubError('--daten fehlt.')
                build(args.daten, args.datenbank, json.loads(args.config.read_bytes()), key)
            elif args.command == 'wiederherstellen':
                if not args.daten:
                    raise HubError('--daten fehlt.')
                restore(args.datenbank, args.daten, key)
            else:
                db = connect(outside_repo(args.datenbank), key, readonly=True)
                try:
                    verify(db)
                finally:
                    db.close()
        print('Lokaler Vorgang erfolgreich. Keine Veröffentlichung und kein Live-Abruf.')
    except HubError as exc:
        print(f'Abbruch: {exc}', file=sys.stderr)
        return 2
    except Exception:
        print('Abbruch: Archiv, Datenbank oder Feldaufnahme ungültig. Keine Ersatzsicherung.', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
