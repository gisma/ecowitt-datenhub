"""Freigegebene Vorlauf-Messtabellen direkt lesen, ohne privaten SQLite-Neuaufbau."""
from contextlib import contextmanager
import csv
from functools import lru_cache
import json
from pathlib import Path
import sqlite3
import tempfile

from .api import HubError
from .database import SCHEMA, add_field_data, encoded, outside_repo, response_units
from .measurement_catalog import measurement_label
from .publication import is_field_excluded
from .storage import COLUMNS, iso, timestamp


@contextmanager
def archive_source(root, policy):
    """Nur abgeleitete Messreihen zwischenspeichern; keine API-Originale kopieren."""
    root = outside_repo(root)
    from .archive_store import read_state
    state = read_state(root)
    known = {s['id']: s for s in state['stations_config']['stations']}
    for folder in (root / 'stations').iterdir():
        if folder.is_dir():
            known.setdefault(folder.name, {'id': folder.name, 'name': folder.name})
    reports = sorted((root / 'reports').glob('*.json'))
    report = json.loads(reports[-1].read_bytes()) if reports else {}
    meta = {'collection_status': 'partial' if report.get('errors') or report.get('pending') else 'complete',
            'last_collection_utc': iso(timestamp(report['fetched_utc'])) if report else None}
    if not reports:
        meta['collection_status'] = 'unknown'
    with tempfile.TemporaryDirectory(prefix='ecowitt-messreihen-') as td:
        source = sqlite3.connect(Path(td) / 'messreihen.sqlite3')
        try:
            # Wegwerf-Arbeitsdatei: keine Verschlüsselung, Rohdatenkopie oder Vollprüfung.
            source.execute('PRAGMA journal_mode=OFF')
            source.execute('PRAGMA synchronous=OFF')
            source.executescript(SCHEMA)
            source.executemany('INSERT INTO metadata VALUES(?,?)', [(k, encoded(v)) for k, v in meta.items()])
            source.executemany('INSERT INTO stations VALUES(?,?)', [(k, encoded(v)) for k, v in known.items()])
            for station in policy['stations']:
                internal = station['station_id']
                if internal not in known:
                    raise HubError('Freigegebene Station fehlt im gesicherten Archiv.')
                folder = root / 'stations' / internal
                explicit = station['series'] if isinstance(station['series'], list) else None
                selected = {s['field']: set(s['cycles']) for s in explicit} if explicit is not None else None
                excluded = station.get('exclude_fields', [])
                originals = {}
                # Die archivierten Namen enthalten bereits den Herkunftsverweis.
                # Für Einheiten nur referenzierte Antworten lesen, keine Datei hashen.
                for path in (folder / 'raw').rglob('*.json'):
                    if path.name.endswith(('.request.json', '.callbacks.json')):
                        continue
                    short = path.stem.rsplit('-', 1)[-1]
                    originals.setdefault(short, []).append(path)

                @lru_cache(maxsize=256)
                def units(sha):
                    for raw in originals.get(sha[:12], []):
                        request = raw.with_suffix('.request.json')
                        if request.is_file() and json.loads(request.read_bytes()).get('sha256') == sha:
                            return response_units(json.loads(raw.read_bytes()).get('data'))
                    raise HubError('Referenzierte Originalantwort für eine freigegebene Messreihe fehlt.')

                count = 0
                def rows():
                    nonlocal count
                    for table in sorted((folder / 'tables').glob('*.csv')):
                        with table.open(encoding='utf-8-sig', newline='') as stream:
                            reader = csv.DictReader(stream)
                            if reader.fieldnames != COLUMNS:
                                raise HubError('Unbekanntes Format einer Stations-Messtabelle.')
                            for row in reader:
                                field = row['field']
                                allowed = ((field in selected and row['cycle'] in selected[field])
                                           if selected is not None
                                           else (bool(measurement_label(field)) and not is_field_excluded(field, excluded)))
                                if not allowed:
                                    continue
                                unit = units(row['source_sha256']).get(field, '')
                                count += 1
                                yield (internal, row['timestamp_utc'], field, row['value'], row['unit_id'], unit,
                                       row['cycle'], row['qc'], '')
                source.executemany('INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?)', rows())
                print(f'{station["public_id"]}: {count} freigegebene Messwerte eingelesen.', flush=True)
            if any(s.get('metadata') for station in policy['stations'] if isinstance(station['series'], list) for s in station['series']):
                add_field_data(source, root)
            source.commit()
            yield source
        finally:
            source.close()
