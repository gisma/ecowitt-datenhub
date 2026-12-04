"""Private Feldaufnahmen und Messdaten als nachvollziehbares Analysepaket verbinden.

Keine Veröffentlichung, keine Änderung an Messarchiv oder QFieldCloud-Projekt.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from .formular import FormularError, outside_repo, timestamp, validate
from .storage import COLUMNS, ID


EXTRA = ['assignment', 'deployment_id', 'sensor_id', 'site_id', 'longitude', 'latitude',
         'height_m', 'depth_m', 'start_utc', 'end_utc', 'mapping_id', 'variable',
         'time_support', 'metadata_sha256']


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def photo_paths(value):
    """Nur ausdrücklich referenzierte Anhänge, keine Projekt-/Zugangsdateien."""
    rows = [*value['hubs'], *(r for group in value['deployments'].values() for r in group)]
    return sorted({row[key].replace('\\', '/') for row in rows for key in ('photo', 'code_photo') if row.get(key)})


def safe_file(root, relative):
    relative = PurePosixPath(relative)
    if relative.is_absolute() or '..' in relative.parts or ':' in str(relative) or '\\' in str(relative):
        raise FormularError('Dateiverweis verlässt den privaten Projektordner.')
    path = root / relative
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink() or not path.is_file():
        raise FormularError('Referenzierte Datei fehlt oder liegt außerhalb des privaten Projektordners.')
    return path


def read_installation(path):
    raw = path.read_bytes()
    if path.suffix.lower() == '.json':
        value = validate(json.loads(raw.decode('utf-8-sig')))
    elif path.suffix.lower() == '.gpkg':
        from .formular_qgis import _ogr, _records
        dataset = _ogr().Open(str(path), 0)
        if dataset is None:
            raise FormularError('Feld-GeoPackage kann nicht gelesen werden.')
        try:
            value = _records(dataset)
        finally:
            dataset = None
        if path.read_bytes() != raw:
            raise FormularError('Feldaufnahme wurde während des Lesens geändert. Synchronisation abwarten.')
    else:
        raise FormularError('Feldaufnahme als Installations-JSON oder GeoPackage angeben.')
    return raw, value


def bundle(installation, data_root, destination):
    """Neue private Ausgabe; Originale und Herkunft bleiben bytegenau erhalten."""
    installation, data_root = Path(installation).resolve(), Path(data_root).resolve()
    destination = outside_repo(destination)
    if destination.exists() or destination.is_relative_to(data_root) or data_root.is_relative_to(destination) or installation.is_relative_to(destination):
        raise FormularError('Neuen privaten Zielordner außerhalb der Eingaben wählen.')
    original, value = read_installation(installation)
    if len(value['hubs']) != 1 or not ID.fullmatch(value['hubs'][0]['hub_station_id']):
        raise FormularError('Genau eine Installation mit gültiger Stations-ID des Datenhubs benötigt.')
    station_id = value['hubs'][0]['hub_station_id']
    station = data_root / 'stations' / station_id
    if not station.resolve().is_relative_to(data_root):
        raise FormularError('Stationsverzeichnis liegt außerhalb des Datenarchivs.')
    tables = sorted((station / 'tables').glob('*.csv'))
    if not tables:
        raise FormularError('Keine Messtabellen für die eingetragene Hub-Stations-ID gefunden.')
    metadata_hash = sha(original)
    index = {}
    for mapping in value['mappings']:
        deployment = next(r for group in value['deployments'].values() for r in group if r['deployment_id'] == mapping['deployment_id'])
        if mapping['api_field']:
            index.setdefault(mapping['api_field'], []).append((deployment, mapping))
    destination.parent.mkdir(parents=True, exist_ok=True)
    counts, files, raw_needed = Counter(), {}, set()
    with tempfile.TemporaryDirectory(prefix='.feldpaket-', dir=destination.parent) as td:
        staging = Path(td) / 'paket'
        staging.mkdir(mode=0o700)
        def put(name, raw):
            if name in files:
                raise FormularError('Fotoverweis kollidiert mit einer Paketdatei.')
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            files[name] = sha(raw)
        put('feld/original' + installation.suffix.lower(), original)
        put('feld/installation.json', encoded(value))
        for photo in photo_paths(value):
            put('feld/' + photo, safe_file(installation.parent, photo).read_bytes())
        for table in tables:
            raw = safe_file(station, 'tables/' + table.name).read_bytes()
            put(f'stations/{station_id}/original-tabellen/{table.name}', raw)
            reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
            if reader.fieldnames != COLUMNS:
                raise FormularError('Messtabelle entspricht nicht dem Datenhub-Format.')
            output = io.StringIO(newline='')
            writer = csv.DictWriter(output, fieldnames=[*COLUMNS, *EXTRA])
            writer.writeheader()
            for row in reader:
                if None in row or any(v is None for v in row.values()) or not re.fullmatch('[a-f0-9]{64}', row['source_sha256']):
                    raise FormularError('Messtabelle enthält unvollständige Herkunft oder Zeilen.')
                stamp = timestamp(row['timestamp_utc'])
                raw_needed.add(row['source_sha256'])
                possible = [(d, m) for d, m in index.get(row['field'], [])
                            if timestamp(d['start_utc']) <= stamp and (not d['end_utc'] or stamp < timestamp(d['end_utc']))]
                confirmed = [(d, m) for d, m in possible if d['use_status'] == 'aktiv'
                             and d['assignment_status'] == 'bestaetigt' and m['verification'] == 'bestaetigt']
                if len(confirmed) > 1:
                    raise FormularError('Messwert hat mehrere bestätigte Einsatzzuordnungen.')
                extra = dict.fromkeys(EXTRA, '')
                extra.update(assignment='ungeklaert' if possible else 'ohne_zeitliche_zuordnung', metadata_sha256=metadata_hash)
                if confirmed:
                    deployment, mapping = confirmed[0]
                    extra.update({key: deployment[key] for key in ('deployment_id', 'sensor_id', 'site_id', 'longitude', 'latitude', 'height_m', 'depth_m', 'start_utc', 'end_utc')})
                    extra.update({key: mapping[key] for key in ('mapping_id', 'variable', 'time_support')})
                    extra['assignment'] = 'bestaetigt'
                counts[extra['assignment']] += 1
                writer.writerow({**row, **extra})
            put(f'stations/{station_id}/analyse/{table.name}', output.getvalue().encode('utf-8'))
        # Nur die von den Tabellen tatsächlich referenzierten Originalantworten.
        for path in sorted((station / 'raw').rglob('*.json')):
            if path.name.endswith('.request.json'):
                continue
            relative = path.relative_to(station).as_posix()
            raw = safe_file(station, relative).read_bytes()
            digest = sha(raw)
            if digest in raw_needed:
                put(f'stations/{station_id}/{relative}', raw)
                raw_needed.remove(digest)
        if raw_needed:
            raise FormularError('Referenzierte Originalantworten fehlen im Messarchiv. Kein vollständiges Analysepaket erzeugt.')
        manifest = {'schema_version': 1, 'visibility': 'private', 'created_utc': datetime.now(timezone.utc).isoformat(),
                    'metadata_sha256': metadata_hash, 'station_id': station_id, 'rows': dict(counts),
                    'join': 'Stations-ID + vollständiges API-Feld + [Beginn, Ende); Geräte-/Kanal- und Cloud-Zuordnung bestätigt.',
                    'time_note': 'Zuordnung am Tabellenzeitstempel. Zeitliche Unterstützung aggregierter Messwerte gesondert prüfen.',
                    'adapter_sha256': sha(Path(__file__).read_bytes()), 'files': files}
        (staging / 'manifest.json').write_bytes(encoded(manifest))
        staging.rename(destination)
    return dict(counts)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--installation', type=Path, required=True)
    parser.add_argument('--daten', type=Path, required=True, help='Lokaler Messarchivordner mit stations/')
    parser.add_argument('--ziel', type=Path, required=True, help='Neuer privater Ordner außerhalb des Code-Repos')
    args = parser.parse_args(argv)
    try:
        counts = bundle(args.installation, args.daten, args.ziel)
        print(f'Privates Analysepaket lokal erstellt: {sum(counts.values())} Zeilen; {counts.get("bestaetigt", 0)} bestätigt zugeordnet. Keine Veröffentlichung.')
    except (FormularError, OSError, ValueError, KeyError, TypeError):
        print('Abbruch: Feldaufnahme, Stations-ID, Messarchiv, Fotos und Ziel lokal prüfen. Keine Veröffentlichung.', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
