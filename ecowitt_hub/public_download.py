"""Projektzugriff auf freigegebene SQLite-Releases, mit festgehaltenem Datenstand."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile

from .api import HubError
from .database import outside_repo
from .storage import ID, digest, file_digest, iso, now, timestamp, write_json

COLUMNS = ['timestamp_utc', 'field', 'value', 'unit_id', 'unit', 'cycle', 'qc', 'public_version']


def load_public(source, release, assets, stations, years, root, selection, selection_id, lock_path, old):
    root = outside_repo(root)
    index = source.asset_json(assets['public-index.json'])
    try:
        if (index['schema_version'] != 1 or index['format'] != 'ecowitt-public-sqlite-v1'
                or index['database_file'] != 'public.sqlite3' or index['version'] != index['sha256']
                or 'public.sqlite3' not in assets or not stations
                or not all(isinstance(s, str) and ID.fullmatch(s) for s in stations)):
            raise ValueError()
        if years and not all(isinstance(y, (str, int)) and len(str(y)) == 4 and str(y).isdigit() for y in years):
            raise ValueError()
        if old is not None and old.get('database_sha256') != index['sha256']:
            raise HubError('Der festgehaltene SQLite-Datenstand wurde nachträglich verändert.')
        tag = release['tag_name']
        snapshot = root / 'snapshots' / tag
        with tempfile.TemporaryDirectory(prefix='.oeffentlicher-auszug-', dir=root) as td:
            stage = Path(td)
            raw_database = stage / 'public.sqlite3'
            source.asset_file(assets['public.sqlite3'], raw_database)
            if file_digest(raw_database) != index['sha256'] or raw_database.stat().st_size != index['bytes']:
                raise HubError('SQLite-Prüfsumme stimmt nicht mit dem freigegebenen Index überein.')
            db = sqlite3.connect(raw_database.as_uri() + '?mode=ro', uri=True)
            try:
                db.execute('PRAGMA trusted_schema=OFF')
                if db.execute('PRAGMA user_version').fetchone() != (1,) or db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                    raise ValueError()
                for station in stations:
                    if not db.execute('SELECT 1 FROM stations WHERE station_id=?', (station,)).fetchone():
                        raise HubError('Gewählte Station ist in diesem öffentlichen Datenstand nicht freigegeben.')
                    rows_by_day = {}
                    for row in db.execute('SELECT o.timestamp_utc,s.api_field,o.value,o.unit_id,o.unit,o.cycle,o.qc FROM observations o JOIN series s ON o.station_id=s.station_id AND o.series_id=s.series_id WHERE o.station_id=? ORDER BY o.timestamp_utc,o.series_id,o.cycle', (station,)):
                        from .measurement_catalog import measurement_label
                        if iso(timestamp(row[0])) != row[0] or not measurement_label(row[1]):
                            raise ValueError()
                        if years and row[0][:4] not in {str(y) for y in years}:
                            continue
                        rows_by_day.setdefault(row[0][:10], []).append([*row, index['version']])
                    if not rows_by_day:
                        raise HubError('Keine freigegebenen Messwerte für die gewählte Station und Jahresauswahl.')
                    for day, rows in rows_by_day.items():
                        folder = stage / 'stations' / station / 'tables'
                        folder.mkdir(parents=True, exist_ok=True)
                        # Tabellen sind abgeleitete Produkte; Quelle ist der öffentliche
                        # SQLite-Auszug. Keine erfundene Rohantwort-Prüfsumme eintragen.
                        with (folder / f'{day}.csv').open('w', encoding='utf-8', newline='') as stream:
                            writer = csv.writer(stream);writer.writerow(COLUMNS);writer.writerows(rows)
                    write_json(stage / 'stations' / station / 'messgroessen.json', [
                        dict(zip(('series_id', 'api_field', 'label', 'unit_label'), row)) for row in db.execute(
                            'SELECT series_id,api_field,label,unit_label FROM series WHERE station_id=?', (station,))])
            finally:
                db.close()
            original = snapshot / '_public' / selection_id
            original.mkdir(parents=True, exist_ok=True)
            target = original / 'public.sqlite3'
            if target.exists() and file_digest(target) != index['sha256']:
                raise HubError('Abweichender lokaler Auszug wird nicht überschrieben.')
            shutil.copyfile(raw_database, target)
            write_json(original / 'public-index.json', index)
            shutil.copytree(stage / 'stations', snapshot / 'stations', dirs_exist_ok=True)
            write_json(snapshot / f'quelle-{selection_id}.json', {
                'repository': selection['repository'], 'resolved_release': tag,
                'published_at': release.get('published_at'), 'public_version': index['version'],
                'loaded_utc': iso(now()), 'note': 'Tabellen aus dem freigegebenen SQLite-Auszug; kein direkter Ecowitt-Abruf. Interne Originalantworten nicht enthalten.'})
            write_json(lock_path, {'selection': selection, 'resolved_release': tag,
                       'database_sha256': index['sha256'], 'snapshot_dir': str(snapshot), 'loaded_utc': iso(now())})
        return {'release': tag, 'snapshot_dir': str(snapshot), 'stations': stations,
                'packages': ['public.sqlite3'], 'lock_file': str(lock_path), 'public_version': index['version']}
    except HubError:
        raise
    except Exception:
        raise HubError('Freigegebener SQLite-Datenstand ist unvollständig oder ungültig.') from None
