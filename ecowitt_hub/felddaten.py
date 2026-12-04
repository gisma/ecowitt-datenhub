"""Combine private field records and station measurements into a reproducible analysis bundle.

No public release and no modification of the measurement archive or QFieldCloud project.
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
    """Collect only explicitly referenced attachments, never project or credential files."""
    rows = [*value['hubs'], *(r for group in value['deployments'].values() for r in group)]
    return sorted({row[key].replace('\\', '/') for row in rows for key in ('photo', 'code_photo') if row.get(key)})


def safe_file(root, relative):
    relative = PurePosixPath(relative)
    if relative.is_absolute() or '..' in relative.parts or ':' in str(relative) or '\\' in str(relative):
        raise FormularError('File reference escapes the private project directory.')
    path = root / relative
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink() or not path.is_file():
        raise FormularError('Referenced file is missing or outside the private project directory.')
    return path


def read_installation(path):
    raw = path.read_bytes()
    if path.suffix.lower() == '.json':
        value = validate(json.loads(raw.decode('utf-8-sig')))
    elif path.suffix.lower() == '.gpkg':
        from .formular_qgis import _ogr, _records
        dataset = _ogr().Open(str(path), 0)
        if dataset is None:
            raise FormularError('Cannot open field GeoPackage.')
        try:
            value = _records(dataset)
        finally:
            dataset = None
        if path.read_bytes() != raw:
            raise FormularError('Field record changed while reading. Wait for synchronization to finish.')
    else:
        raise FormularError('Provide field record as an installation JSON file or GeoPackage (.gpkg).')
    return raw, value


def bundle(installation, data_root, destination):
    """Create a new private analysis bundle while preserving originals and provenance byte-for-byte."""
    installation, data_root = Path(installation).resolve(), Path(data_root).resolve()
    destination = outside_repo(destination)
    if destination.exists() or destination.is_relative_to(data_root) or data_root.is_relative_to(destination) or installation.is_relative_to(destination):
        raise FormularError('Choose a new private output directory outside the input paths.')
    original, value = read_installation(installation)
    if len(value['hubs']) != 1 or not ID.fullmatch(value['hubs'][0]['hub_station_id']):
        raise FormularError('Exactly one hub installation with a valid data hub station ID is required.')
    station_id = value['hubs'][0]['hub_station_id']
    station = data_root / 'stations' / station_id
    if not station.resolve().is_relative_to(data_root):
        raise FormularError('Station directory lies outside the data archive.')
    tables = sorted((station / 'tables').glob('*.csv'))
    if not tables:
        raise FormularError('No measurement tables found for the recorded hub station ID.')
    metadata_hash = sha(original)
    index = {}
    for mapping in value['mappings']:
        deployment = next(r for group in value['deployments'].values() for r in group if r['deployment_id'] == mapping['deployment_id'])
        if mapping['api_field']:
            index.setdefault(mapping['api_field'], []).append((deployment, mapping))
    destination.parent.mkdir(parents=True, exist_ok=True)
    counts, files, raw_needed = Counter(), {}, set()
    with tempfile.TemporaryDirectory(prefix='.field-bundle-', dir=destination.parent) as td:
        staging = Path(td) / 'bundle'
        staging.mkdir(mode=0o700)
        def put(name, raw):
            if name in files:
                raise FormularError('Photo reference collides with a bundle file path.')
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
                raise FormularError('Measurement table does not match the data hub column format.')
            output = io.StringIO(newline='')
            writer = csv.DictWriter(output, fieldnames=[*COLUMNS, *EXTRA])
            writer.writeheader()
            for row in reader:
                if None in row or any(v is None for v in row.values()) or not re.fullmatch('[a-f0-9]{64}', row['source_sha256']):
                    raise FormularError('Measurement table contains incomplete provenance or malformed rows.')
                stamp = timestamp(row['timestamp_utc'])
                raw_needed.add(row['source_sha256'])
                possible = [(d, m) for d, m in index.get(row['field'], [])
                            if timestamp(d['start_utc']) <= stamp and (not d['end_utc'] or stamp < timestamp(d['end_utc']))]
                confirmed = [(d, m) for d, m in possible if d['use_status'] == 'aktiv'
                             and d['assignment_status'] == 'bestaetigt' and m['verification'] == 'bestaetigt']
                if len(confirmed) > 1:
                    raise FormularError('Observation matches multiple confirmed deployment assignments.')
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
        # Include only original raw responses actually referenced by the measurement tables.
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
            raise FormularError('Referenced raw API responses are missing from the archive; bundle aborted.')
        manifest = {'schema_version': 1, 'visibility': 'private', 'created_utc': datetime.now(timezone.utc).isoformat(),
                    'metadata_sha256': metadata_hash, 'station_id': station_id, 'rows': dict(counts),
                    'join': 'station_id + exact api_field + [start_utc, end_utc); device/channel and cloud mapping confirmed.',
                    'time_note': 'Assigned at table timestamp; verify time support of aggregated observations separately.',
                    'adapter_sha256': sha(Path(__file__).read_bytes()), 'files': files}
        (staging / 'manifest.json').write_bytes(encoded(manifest))
        staging.rename(destination)
    return dict(counts)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--installation', type=Path, required=True)
    parser.add_argument('--data', '--daten', dest='data', type=Path, required=True, help='Local measurement archive directory containing stations/')
    parser.add_argument('--output', '--ziel', dest='output', type=Path, required=True, help='New private output directory outside the code repository')
    args = parser.parse_args(argv)
    try:
        counts = bundle(args.installation, args.data, args.output)
        print(f'Private analysis bundle created locally: {sum(counts.values())} rows; {counts.get("bestaetigt", 0)} confirmed assignments. No publication performed.')
    except (FormularError, OSError, ValueError, KeyError, TypeError):
        print('Aborted: check field record, station ID, archive, photos, and output path locally. No publication performed.', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
