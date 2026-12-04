"""Stationsarchive, Originalantworten und austauschbare Datenpakete."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

from .api import HubError

UTC = timezone.utc
ID = re.compile(r'^[a-z0-9][a-z0-9-]{0,62}$')
COLUMNS = ['timestamp_utc', 'field', 'value', 'unit_id', 'cycle', 'qc', 'source_sha256']


def now():
    return datetime.now(UTC)


def iso(value):
    return value.astimezone(UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')


def timestamp(value):
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (ValueError, AttributeError):
        raise HubError('Zeitstempel muss ISO-Format haben, z. B. 2026-12-03T00:00:00Z.') from None
    if result.tzinfo is None:
        raise HubError('Am Zeitstempel fehlt Z oder ein UTC-Versatz.')
    return result.astimezone(UTC)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def file_digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def stations(path):
    try:
        config = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        raise HubError('Stationskonfiguration fehlt oder ist kein gültiges JSON.') from None
    return validate_stations(config)


def validate_stations(config):
    if not isinstance(config, dict) or config.get('schema_version') != 1 or not isinstance(config.get('stations'), list):
        raise HubError('Stationskonfiguration braucht schema_version 1 und eine Liste stations.')
    result, seen = [], set()
    for row in config['stations']:
        if not isinstance(row, dict) or set(row) - {'id', 'name', 'enabled', 'fields'}:
            raise HubError('In stations.json gehören nur id, name, enabled und fields; Gerätekennungen und Schlüssel getrennt ablegen.')
        slug = row.get('id', '')
        if not ID.fullmatch(slug) or slug in seen or slug in {'con','prn','aux','nul',*(f'com{i}' for i in range(1,10)),*(f'lpt{i}' for i in range(1,10))}:
            raise HubError('Stations-IDs müssen eindeutig sein und aus Kleinbuchstaben, Zahlen und Bindestrichen bestehen.')
        seen.add(slug)
        if not isinstance(row.get('name'), str) or not row['name'].strip():
            raise HubError(f'{slug}: Stationsname fehlt.')
        if type(row.get('enabled', True)) is not bool:
            raise HubError(f'{slug}: enabled muss true oder false sein.')
        if not isinstance(row.get('fields', 'all'), str) or not re.fullmatch(r'[A-Za-z0-9_.,-]+', row.get('fields', 'all')):
            raise HubError(f'{slug}: ungültige Auswahl der Messgruppen.')
        if row.get('enabled', True):
            result.append(row)
    return result


def windows(start, end, *, max_days=1):
    """Halboffene UTC-Zeiträume in begrenzte Anfragen ohne Jahreswechsel zerlegen."""
    if start.microsecond or end.microsecond or start >= end or max_days < 1:
        raise HubError('Abrufzeitraum muss auf ganze Sekunden begrenzt sein und ein positives Intervall bilden.')
    while start < end:
        edge = min(end, datetime.combine(start.date() + timedelta(days=max_days), datetime.min.time(), UTC),
                   datetime(start.year + 1, 1, 1, tzinfo=UTC))
        yield start, edge
        start = edge


def observations(data, start, end, source_hash, cycle='5min'):
    """Explizite Werte/Einheiten erhalten; keine Stations- oder Sensorbedeutung erfinden."""
    # Ein leeres JSON-Array enthält ebenso wie ein leeres Objekt keine Messreihen.
    # Es darf den weiteren historischen Abruf nicht vor dem Stationsbeginn stoppen.
    if isinstance(data, list) and not data:
        return []
    if not isinstance(data, dict):
        raise HubError('Historische Messgruppen haben ein unbekanntes Format; erwartet wird ein Objekt oder ein leeres Array.')
    rows = []

    def walk(node, prefix):
        if not isinstance(node, dict):
            return
        if 'list' in node:
            series = node['list']
            if isinstance(series, list) and not series:
                return
            if not isinstance(series, dict):
                raise HubError(f'{prefix}: unbekanntes Zeitreihenformat.')
            for epoch, value in series.items():
                try:
                    t = datetime.fromtimestamp(int(epoch), UTC)
                except (ValueError, TypeError, OverflowError, OSError):
                    raise HubError(f'{prefix}: Zeitstempel ist keine Unix-Zeit in Sekunden.') from None
                if not start <= t < end:
                    continue
                if value is None or value in ('', '-', '--'):
                    qc, shown = 'missing', '' if value is None else str(value)
                else:
                    shown = str(value)
                    try:
                        qc = 'received' if math.isfinite(float(value)) else 'nonfinite'
                    except (ValueError, TypeError):
                        qc = 'nonnumeric'
                rows.append(dict(zip(COLUMNS, [iso(t), prefix, shown,
                                               node.get('unitid', ''), cycle, qc, source_hash])))
            return
        for key, value in node.items():
            walk(value, f'{prefix}.{key}' if prefix else key)

    walk(data, '')
    return sorted(rows, key=lambda row: (row['timestamp_utc'], row['field']))


def archive(root, station, response, start, end, cycle, *, fetched=None):
    """Unveränderte Originalantwort und herkunftsbezogenen Datenauszug ablegen."""
    fetched = fetched or now()
    if not ID.fullmatch(station['id']):
        raise HubError('Ungültige Stations-ID.')
    sha = digest(response.raw)
    folder = Path(root) / 'stations' / station['id']
    request_time = fetched.strftime('%Y%m%dT%H%M%S%fZ')
    raw_dir = folder / 'raw' / start.strftime('%Y/%m/%d')
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_path = raw_dir / f'{request_time}-{sha[:12]}.json'
    with raw_path.open('xb') as f:
        f.write(response.raw)
    request_path = raw_path.with_suffix('.request.json')
    metadata = {
        'endpoint': 'https://api.ecowitt.net/api/v3/device/history',
        'station_id': station['id'], 'fetched_utc': iso(fetched),
        'start_utc_inclusive': iso(start), 'end_utc_exclusive': iso(end),
        'cycle': cycle, 'sha256': sha, 'raw_file': str(raw_path.relative_to(folder)).replace('\\', '/'),
        'field_selection': station.get('fields', 'all'),
        'archive_complete': False,
        'units_requested': {'temperature': 'degC', 'pressure': 'hPa', 'wind_speed': 'm/s', 'rainfall': 'mm'},
    }
    write_json(request_path, metadata)
    rows = observations(response.payload.get('data'), start, end, sha, cycle)
    # Pro Zeit/Größe der neueste empfangene Wert; ältere Antworten bleiben im Roharchiv.
    daily = {}
    for row in rows:
        daily.setdefault(row['timestamp_utc'][:10], []).append(row)
    for day, incoming in daily.items():
        path = folder / 'tables' / f'{day}.csv'
        path.parent.mkdir(parents=True, exist_ok=True)
        previous = []
        if path.exists():
            with path.open(encoding='utf-8', newline='') as f:
                previous = list(csv.DictReader(f))
        index = {(r['timestamp_utc'], r['field'], r['cycle']): r for r in previous}
        index.update({(r['timestamp_utc'], r['field'], r['cycle']): r for r in incoming})
        temporary = path.with_suffix('.csv.tmp')
        with temporary.open('w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(index[key] for key in sorted(index))
        temporary.replace(path)
    # Erst nach allen Tabellen gilt das Intervall als erfolgreich bearbeitet.
    write_json(request_path, {**metadata, 'archive_complete': True, 'rows_received': len(rows)})
    return {'station_id': station['id'], 'rows_received': len(rows), 'raw_sha256': sha,
            'fields': sorted({r['field'] for r in rows}), 'cycle': cycle,
            'first_observation_utc': rows[0]['timestamp_utc'] if rows else None,
            'last_observation_utc': rows[-1]['timestamp_utc'] if rows else None,
            'start_utc': iso(start), 'end_utc': iso(end)}


def archive_groups(root, station, response):
    """Auch die unveränderte Antwort zur Entdeckung der Messgruppen bewahren."""
    fetched = now()
    sha = digest(response.raw)
    folder = Path(root) / 'stations' / station['id']
    path = folder / 'raw' / fetched.strftime('%Y/%m/%d') / f'{fetched.strftime("%Y%m%dT%H%M%S%fZ")}-{sha[:12]}.callbacks.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(response.raw)
    write_json(path.with_suffix('.request.json'), {
        'endpoint': 'https://api.ecowitt.net/api/v3/device/callbacks',
        'station_id': station['id'], 'fetched_utc': iso(fetched),
        'sha256': sha, 'raw_file': path.relative_to(folder).as_posix(),
    })


def package(root, config, destination, *, source_archive=None):
    """Vollständige Stationsarchive je Kalenderjahr; kein Zugang und kein Quellrepo."""
    from .database import guard_plaintext
    guard_plaintext()
    root, destination = Path(root), Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    index = {'schema_version': 1, 'created_utc': iso(now()), 'stations': [], 'packages': [],
             'collection_status': 'unknown'}
    if source_archive is not None:
        index['source_archive'] = source_archive
    reports = sorted((root / 'reports').glob('*.json'))
    if reports:
        report = json.loads(reports[-1].read_text(encoding='utf-8'))
        index['collection_status'] = 'partial' if report.get('errors') or report.get('pending') else 'complete'
        index['report_file'] = 'abrufbericht.json'
        write_json(destination / 'abrufbericht.json', report)
    active = {s['id']: s for s in config}
    # Auch früher archivierte, inzwischen deaktivierte Stationen beim nächsten Lauf bewahren.
    station_dirs = sorted(p for p in (root / 'stations').glob('*') if p.is_dir())
    for directory in station_dirs:
        slug = directory.name
        if not ID.fullmatch(slug):
            raise HubError('Ungültiges Stationsverzeichnis im Archiv.')
        station = active.get(slug, {'id': slug, 'name': slug, 'enabled': False})
        index['stations'].append(station)
        years = sorted(p.name for p in (directory / 'raw').glob('[0-9][0-9][0-9][0-9]') if p.is_dir())
        for year in years:
            paths = [p for p in (directory / 'raw' / year).rglob('*') if p.is_file()]
            paths += list((directory / 'tables').glob(f'{year}-*.csv'))
            manifest = {}
            archive_path = destination / f'{slug}-{year}.zip'
            with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as z:
                for path in sorted(paths):
                    if path.is_symlink():
                        raise HubError('Symbolische Links sind im Stationsarchiv nicht vorgesehen.')
                    member = path.relative_to(root).as_posix()
                    z.write(path, member)
                    manifest[member] = digest(path.read_bytes())
                z.writestr('manifest.json', json.dumps({'station': station, 'year': year, 'files': manifest}, ensure_ascii=False, indent=2))
            if archive_path.stat().st_size >= 2 * 1024**3:
                raise HubError(f'{slug}/{year}: Paket überschreitet die GitHub-Assetgrenze; Veröffentlichung abgebrochen.')
            index['packages'].append({'file': archive_path.name, 'station_id': slug, 'year': year,
                                       'sha256': digest(archive_path.read_bytes()), 'bytes': archive_path.stat().st_size})
    if not index['packages']:
        raise HubError('Noch keine archivierten Messdaten; kein leeres Datenrelease erzeugt.')
    write_json(destination / 'hub-index.json', index)
    (destination / 'HINWEISE.txt').write_text(
        'Ecowitt-Datenhub\nZIP je Station und Jahr. raw: unveränderte API-Antworten. tables: abgeleitete UTC-Zeitreihen.\n'
        'received bedeutet empfangen, nicht fachlich validiert. unit_id ist die Ecowitt-Einheitenkennung.\n'
        'Geräte-/Kanalzuordnung, Messhöhe und Standortgeschichte werden zusätzlich benötigt.\n', encoding='utf-8')
    return index


def restore(packages, root):
    """Nur manifestgeprüfte Stationsdateien importieren; kein beliebiges ZIP entpacken."""
    root = Path(root).resolve()
    package_root = Path(packages)
    expected_packages = {}
    index_path = package_root / 'hub-index.json'
    if index_path.exists():
        try:
            expected_packages = {p['file']: p['sha256'] for p in json.loads(index_path.read_text(encoding='utf-8'))['packages']}
        except (ValueError, KeyError, TypeError):
            raise HubError('Ungültiger Paketindex.') from None
        if set(expected_packages) != {p.name for p in package_root.glob('*.zip')}:
            raise HubError('Download ist unvollständig oder enthält fremde Pakete.')
    for archive_path in sorted(package_root.glob('*.zip')):
        if expected_packages and digest(archive_path.read_bytes()) != expected_packages[archive_path.name]:
            raise HubError('ZIP-Prüfsumme stimmt nicht mit dem Paketindex überein.')
        with zipfile.ZipFile(archive_path) as z:
            members = z.namelist()
            if len(members) != len(set(members)):
                raise HubError('Doppelte Einträge im Archiv.')
            try:
                manifest = json.loads(z.read('manifest.json'))
                expected = manifest['files']
            except (KeyError, ValueError):
                raise HubError('Archiv ohne gültiges Dateimanifest.') from None
            slug = manifest.get('station', {}).get('id', '')
            if not ID.fullmatch(slug):
                raise HubError('Archiv ohne gültige Stations-ID.')
            for name in expected:
                p = PurePosixPath(name)
                if (p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name or len(p.parts) < 4
                        or p.parts[:2] != ('stations', slug) or p.parts[2] not in ('raw', 'tables')):
                    raise HubError('Unzulässiger Dateipfad im Stationsarchiv.')
                target = root.joinpath(*p.parts)
                if not target.resolve().is_relative_to(root):
                    raise HubError('Dateipfad verlässt das Datenverzeichnis.')
                raw = z.read(name)
                if digest(raw) != expected[name]:
                    raise HubError('Dateiprüfsumme im Stationsarchiv stimmt nicht.')
            # Erst nach vollständiger Prüfung des Pakets Dateien schreiben.
            for name in expected:
                target = root.joinpath(*PurePosixPath(name).parts)
                raw = z.read(name)
                if target.exists() and digest(target.read_bytes()) != expected[name]:
                    raise HubError('Abweichende lokale Datei wird nicht durch ein Release überschrieben.')
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.exists():
                    target.write_bytes(raw)
