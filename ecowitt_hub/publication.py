"""Build public SQLite extracts and dashboard bundles strictly according to the release policy."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

from .api import HubError
from .database import CODE_ROOT, connect, encoded, outside_repo
from .storage import ID, iso, now
from .measurement_catalog import measurement_label

METADATA = {'model', 'height_m', 'depth_m', 'start_utc', 'end_utc', 'longitude', 'latitude'}
CYCLES = {'5min', '30min', '4hour', '1day'}
MAX_SITE_BYTES = 950 * 1024**2
EXCLUDE_PATTERN = re.compile(r'^[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*(?:\.\*|\.[A-Za-z0-9_]+)$')
PUBLIC_SCHEMA = """
PRAGMA user_version=1;
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE stations(station_id TEXT PRIMARY KEY,name TEXT NOT NULL);
CREATE TABLE series(series_key INTEGER PRIMARY KEY,station_id TEXT NOT NULL REFERENCES stations,
    series_id TEXT NOT NULL,api_field TEXT NOT NULL,label TEXT NOT NULL,unit_label TEXT NOT NULL,
    UNIQUE(station_id,series_id));
CREATE TABLE units(unit_key INTEGER PRIMARY KEY,unit_id TEXT NOT NULL,unit TEXT NOT NULL);
CREATE TABLE cycles(cycle_key INTEGER PRIMARY KEY,cycle TEXT NOT NULL UNIQUE);
CREATE TABLE quality(qc_key INTEGER PRIMARY KEY,qc TEXT NOT NULL UNIQUE);
CREATE TABLE measurements(
    series_key INTEGER NOT NULL REFERENCES series,cycle_key INTEGER NOT NULL REFERENCES cycles,
    time_utc INTEGER NOT NULL,value TEXT NOT NULL,unit_key INTEGER NOT NULL REFERENCES units,
    qc_key INTEGER NOT NULL REFERENCES quality,
    PRIMARY KEY(series_key,cycle_key,time_utc)) WITHOUT ROWID;
CREATE VIEW observations AS
SELECT s.station_id,s.series_id,strftime('%Y-%m-%dT%H:%M:%SZ',m.time_utc,'unixepoch') AS timestamp_utc,
       m.value,u.unit_id,u.unit,c.cycle,q.qc
FROM measurements m JOIN series s USING(series_key) JOIN units u USING(unit_key)
JOIN cycles c USING(cycle_key) JOIN quality q USING(qc_key);
CREATE TABLE periods(station_id TEXT NOT NULL,series_id TEXT NOT NULL,
    start_utc TEXT NOT NULL,end_utc TEXT,metadata_json TEXT NOT NULL,
    FOREIGN KEY(station_id,series_id) REFERENCES series(station_id,series_id));
"""


def is_field_excluded(field, exclude_fields):
    for pattern in exclude_fields or ():
        if pattern.endswith('.*'):
            if field.startswith(pattern[:-1]):
                return True
        elif field == pattern:
            return True
    return False


def read_policy(path):
    try:
        return validate_policy(json.loads(Path(path).read_bytes()))
    except HubError:
        raise
    except Exception:
        raise HubError('Publication policy file is unreadable or invalid.') from None


def validate_policy(value):
    def fail():
        raise HubError('Invalid publication policy: specify only approved stations, series, cycles, and permitted metadata.')
    def text(v):
        return isinstance(v, str) and bool(v.strip())
    def slug(v):
        return isinstance(v, str) and ID.fullmatch(v)
    if not isinstance(value, dict) or set(value) != {'schema_version', 'stations'} or value['schema_version'] != 1 or not isinstance(value['stations'], list):
        fail()
    seen, public_ids = set(), set()
    for station in value['stations']:
        if not isinstance(station, dict) or not {'station_id', 'public_id', 'name', 'series'} <= set(station) or set(station) - {'station_id', 'public_id', 'name', 'series', 'exclude_fields'}:
            fail()
        if not slug(station['station_id']) or not slug(station['public_id']) or not text(station['name']):
            fail()
        if (station['station_id'] in seen or station['public_id'] in public_ids
                or not (isinstance(station['series'], list) or station['series'] == 'outdoor_measurements')):
            fail()
        if 'exclude_fields' in station:
            if station['series'] != 'outdoor_measurements':
                fail()
            excluded = station['exclude_fields']
            if (not isinstance(excluded, list) or not all(isinstance(p, str) and EXCLUDE_PATTERN.fullmatch(p) for p in excluded)
                    or len(excluded) != len(set(excluded))):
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
                raise HubError('Only documented outdoor measurement fields may be published; indoor, battery, and diagnostic fields are excluded.')
            cycles, metadata = series['cycles'], series['metadata']
            if (not isinstance(cycles, list) or not cycles or not all(isinstance(c, str) for c in cycles)
                    or len(cycles) != len(set(cycles)) or set(cycles) - CYCLES):
                fail()
            if (not isinstance(metadata, list) or not all(isinstance(m, str) for m in metadata)
                    or len(metadata) != len(set(metadata)) or set(metadata) - METADATA):
                fail()
            if metadata and not {'start_utc', 'end_utc'} <= set(metadata):
                raise HubError('Published deployment metadata must include both start_utc and end_utc for temporal context.')
            if bool('longitude' in metadata) != bool('latitude' in metadata):
                raise HubError('Coordinates must only be published together and explicitly.')
    return value


def publish(database, destination, policy, *, allow_partial=False, source_connection=None):
    """Create a fresh public SQLite file; never copy or VACUUM a private database."""
    policy = validate_policy(policy)
    destination = outside_repo(destination)
    if destination.exists():
        raise HubError('Public export requires a new, non-existing output directory.')
    source = source_connection if source_connection is not None else connect(outside_repo(database), readonly=True)
    try:
        if source.execute('PRAGMA user_version').fetchone() != (1,):
            raise HubError('Unsupported source database format.')
        private_meta = {k: json.loads(v) for k, v in source.execute('SELECT key,value FROM metadata')}
        if private_meta.get('collection_status') != 'complete' and not allow_partial:
            raise HubError('Incomplete collection snapshot. Use --allow-partial to publish explicitly.')
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.public-release-', dir=destination.parent) as td:
            stage = Path(td) / 'public'
            stage.mkdir()
            public = sqlite3.connect(stage / 'public.sqlite3')
            try:
                public.execute('PRAGMA page_size=4096')
                public.executescript(PUBLIC_SCHEMA)
                public.execute('PRAGMA foreign_keys=ON')
                created = now()
                version = created.strftime('data-%Y%m%dT%H%M%S%fZ')
                meta = {'schema_version': 1, 'created_utc': iso(created), 'version': version,
                        'last_collection_utc': private_meta.get('last_collection_utc'),
                        'collection_status': private_meta['collection_status'],
                        'notice': 'received means received from API, not scientifically validated. Only explicitly approved fields are published.'}
                public.executemany('INSERT INTO metadata VALUES(?,?)', [(k, encoded(v)) for k, v in meta.items()])
                station_index = []
                unit_keys, qc_keys = {}, {}
                cycle_keys = {c: i + 1 for i, c in enumerate(('5min', '30min', '4hour', '1day'))}
                public.executemany('INSERT INTO cycles VALUES(?,?)', [(v, k) for k, v in cycle_keys.items()])
                for station in policy['stations']:
                    internal, alias = station['station_id'], station['public_id']
                    if not source.execute('SELECT 1 FROM stations WHERE station_id=?', (internal,)).fetchone():
                        raise HubError('Approved station is missing from the archive. Publication aborted.')
                    public.execute('INSERT INTO stations VALUES(?,?)', (alias, station['name']))
                    series_index = []
                    selected_series = station['series']
                    if selected_series == 'outdoor_measurements':
                        # Explicit station-level outdoor measurement release without field metadata.
                        excluded = station.get('exclude_fields', [])
                        selected_series = []
                        for (field,) in source.execute('SELECT DISTINCT field FROM observations WHERE station_id=? ORDER BY field', (internal,)):
                            label = measurement_label(field)
                            if label is None or is_field_excluded(field, excluded):
                                continue
                            available = {c for (c,) in source.execute('SELECT DISTINCT cycle FROM observations WHERE station_id=? AND field=?', (internal, field))}
                            cycles = [c for c in ('5min', '30min', '4hour', '1day') if c in available]
                            selected_series.append({'field': field, 'public_id': field.replace('_', '-').replace('.', '-'),
                                                    'label': label, 'label_en': measurement_label(field, 'en') or label,
                                                    'unit_label': '', 'cycles': cycles, 'metadata': []})
                    for series in selected_series:
                        sid = series['public_id']
                        series_key = public.execute('INSERT INTO series(station_id,series_id,api_field,label,unit_label) VALUES(?,?,?,?,?)', (alias, sid, series['field'], series['label'], series['unit_label'])).lastrowid
                        count, ranges, latest = 0, {}, None
                        for cycle in series['cycles']:
                            # Parameterized exact API field selection only.
                            selected = source.execute(
                                'SELECT timestamp_utc,value,unit_id,unit,cycle,qc FROM observations '
                                'WHERE station_id=? AND field=? AND cycle=? ORDER BY timestamp_utc',
                                (internal, series['field'], cycle))
                            def incoming():
                                nonlocal count, latest
                                for row in selected:
                                    stamp, value, unit_id, unit, current_cycle, qc = row
                                    pair = (unit_id, unit)
                                    if pair not in unit_keys:
                                        unit_keys[pair] = public.execute('INSERT INTO units(unit_id,unit) VALUES(?,?)', pair).lastrowid
                                    if qc not in qc_keys:
                                        qc_keys[qc] = public.execute('INSERT INTO quality(qc) VALUES(?)', (qc,)).lastrowid
                                    count += 1
                                    bounds = ranges.setdefault(current_cycle, {'from': stamp, 'until': stamp, 'rows': 0})
                                    bounds['until'] = stamp; bounds['rows'] += 1
                                    if latest is None or stamp > latest['timestamp_utc']:
                                        latest = dict(zip(('timestamp_utc', 'value', 'unit_id', 'unit', 'cycle', 'qc'), row))
                                    yield (series_key, cycle_keys[current_cycle], stamp, value, unit_keys[pair], qc_keys[qc])
                            public.executemany("INSERT INTO measurements VALUES(?,?,CAST(strftime('%s',?) AS INTEGER),?,?,?)", incoming())
                        if not count:
                            raise HubError('Approved measurement series has no observations in the selected resolution.')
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
                        label_en = series.get('label_en') or measurement_label(series['field'], 'en') or series['label']
                        series_index.append({'id': sid, 'series_key': series_key, 'api_field': series['field'],
                                             'label': series['label'], 'label_en': label_en, 'unit_label': series['unit_label'],
                                             'cycles': series['cycles'], 'rows': count, 'ranges': ranges,
                                             'latest': latest, 'periods': periods})
                    station_index.append({'id': alias, 'name': station['name'], 'series': series_index})
                public.commit()
            finally:
                public.close()
            database_file = 'public-' + version + '.sqlite3'
            (stage / 'public.sqlite3').rename(stage / database_file)
            index = {**meta, 'format': 'ecowitt-public-sqlite-v1', 'database_file': database_file,
                     'bytes': (stage / database_file).stat().st_size, 'version': version, 'page_size': 4096,
                     'stations': station_index}
            (stage / 'public-index.json').write_text(encoded(index) + '\n', encoding='utf-8')
            # Single data store: SQLite. The index holds only selection and summary metadata.
            template = Path(__file__).resolve().parent / 'dashboard'
            shutil.copytree(template, stage, dirs_exist_ok=True)
            if sum(p.stat().st_size for p in stage.rglob('*') if p.is_file()) >= MAX_SITE_BYTES:
                raise HubError('Public bundle exceeds the GitHub Pages size budget. Reduce selection or change hosting.')
            stage.replace(destination)
        return index
    finally:
        if source_connection is None:
            source.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--database', '--datenbank', dest='database', type=Path)
    inputs.add_argument('--archive-checkout', '--archivcheckout', dest='archive_checkout', type=Path)
    parser.add_argument('--output', '--ziel', dest='output', type=Path, required=True)
    parser.add_argument('--policy', '--freigabe', dest='policy', type=Path, default=CODE_ROOT / 'config/freigabe.json')
    parser.add_argument('--allow-partial', '--teilstand', dest='allow_partial', action='store_true')
    args = parser.parse_args(argv)
    try:
        policy = read_policy(args.policy)
        if args.archive_checkout:
            from .archive_store import archive_root, git
            from .public_archive import archive_source
            if git(args.archive_checkout, 'status', '--porcelain', '--untracked-files=all'):
                raise HubError('Only an unmodified, committed archive state may be published.')
            if git(args.archive_checkout, 'rev-parse', 'HEAD') != git(args.archive_checkout, 'rev-parse', '@{upstream}'):
                raise HubError('Archive commit is not pushed to the remote archive repository.')
            root = archive_root(args.archive_checkout)
            with archive_source(root, policy) as source:
                index = publish(None, args.output, policy, allow_partial=args.allow_partial, source_connection=source)
        else:
            index = publish(args.database, args.output, policy, allow_partial=args.allow_partial)
        print(f'Public extract created: {len(index["stations"])} approved stations; generated {index["created_utc"]}.')
    except HubError as exc:
        print(f'Aborted: {exc}', file=sys.stderr)
        return 2
    except Exception:
        print('Aborted: source archive or policy is invalid. Previous public release remains unchanged.', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
