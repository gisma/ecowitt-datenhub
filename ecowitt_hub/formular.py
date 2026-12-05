"""Offline web form and QField project tools for Ecowitt hub installations and sensor sites."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class FormularError(ValueError):
    """Validation or project error without dependency on credentials or API clients."""


RESOURCES = Path(__file__).resolve().parent
REPO = RESOURCES.parent
TIME_PATTERN = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})$')
NUMBER_PATTERN = re.compile(r'^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$')
LEGACY_DEFAULTS = {'sensor_code': '', 'code_photo': '', 'assignment_status': 'offen',
                   'assignment_method': '', 'assignment_note': ''}
SCAN_FIELDS = set(LEGACY_DEFAULTS)
HEX64_PATTERN = re.compile(r'^[0-9a-f]{64}$')
ACCESS_CODE_PATTERN = re.compile(r'(^\s*WIFI:|application_key|api_key|(?:^|[?;&\s])(?:access_token|token|password|passwd|secret|authorization)\s*[:=])', re.IGNORECASE)


def schema():
    return json.loads((RESOURCES / 'formular_schema.json').read_text(encoding='utf-8'))


def empty():
    return {'schema_version': 3, 'hubs': [], 'deployments': {g['id']: [] for g in schema()['groups']}, 'mappings': []}


def group_capacity(group, hub):
    model = hub.get('model', '').strip().upper()
    return schema().get('model_limits', {}).get(model, {}).get(group['id'], group['capacity'])


def _berlin_midnight_tz(day):
    # EU DST since 1996: switches at 01:00 UTC on last Sunday of March/October,
    # so midnight local time is CEST (+02:00) strictly after March's last Sunday
    # through October's last Sunday inclusive.
    mar_end = date(day.year, 3, 31)
    oct_end = date(day.year, 10, 31)
    mar_sun = mar_end - timedelta(days=(mar_end.weekday() + 1) % 7)
    oct_sun = oct_end - timedelta(days=(oct_end.weekday() + 1) % 7)
    return timezone(timedelta(hours=2 if mar_sun < day <= oct_sun else 1))


def timestamp(value):
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        parsed = datetime.fromisoformat(value)
        zone_name = schema().get('date_timezone', 'Europe/Berlin')
        try:
            tz = ZoneInfo(zone_name)
        except ZoneInfoNotFoundError:
            if zone_name != 'Europe/Berlin':
                raise
            tz = _berlin_midnight_tz(parsed.date())
        return parsed.replace(tzinfo=tz)
    if not TIME_PATTERN.fullmatch(value):
        raise ValueError()
    if not value.endswith('Z') and (int(value[-5:-3]) > 23 or int(value[-2:]) > 59):
        raise ValueError()
    return datetime.fromisoformat(value.replace('Z', '+00:00'))


def clean_row(row, fields):
    if not isinstance(row, dict) or set(row) != {f['name'] for f in fields}:
        raise FormularError('Record fields do not match the shared form schema.')
    result = {}
    for field in fields:
        name, value = field['name'], row[field['name']]
        if isinstance(value, bool) or (value is not None and not isinstance(value, (str, int, float))):
            raise FormularError(f'{name}: invalid value type.')
        value = '' if value is None else str(value)
        if field['type'] != 'scan':
            value = value.strip()
        # QGIS ISO date widgets may serialize a day as a midnight without timezone.
        if field.get('input') == 'date' and re.fullmatch(r'\d{4}-\d{2}-\d{2}T00:00:00', value):
            value = value[:10]
        if field.get('required') and not value:
            raise FormularError(f'{name}: required field is missing.')
        if value:
            try:
                if field['type'] in ('number', 'integer'):
                    number = float(value)
                    if not NUMBER_PATTERN.fullmatch(value) or not math.isfinite(number) or not field.get('min', -math.inf) <= number <= field.get('max', math.inf):
                        raise ValueError()
                    if field['type'] == 'integer' and not number.is_integer():
                        raise ValueError()
                if field['type'] == 'timestamp':
                    timestamp(value)
                if field['type'] == 'select' and value not in field['options']:
                    raise ValueError()
                if field['type'] == 'scan' and ACCESS_CODE_PATTERN.search(value):
                    raise FormularError('Scanned code contains credentials. Only scan the device/sensor label.')
                if field['type'] == 'photo' and (value.startswith(('/', '\\')) or ':' in value or '..' in value.replace('\\', '/').split('/')):
                    raise ValueError()
            except FormularError:
                raise
            except (ValueError, OverflowError):
                raise FormularError(f'{name}: invalid value.') from None
        result[name] = value
    return result


def clean_provenance(provenance):
    if not isinstance(provenance, dict) or set(provenance) != {'source_file', 'source_sha256', 'photos'}:
        raise FormularError('Invalid field provenance metadata.')
    source_file, source_sha, photos = provenance['source_file'], provenance['source_sha256'], provenance['photos']
    if (not isinstance(source_file, str) or not source_file.strip() or '/' in source_file or '\\' in source_file
            or not isinstance(source_sha, str) or not HEX64_PATTERN.fullmatch(source_sha)
            or not isinstance(photos, dict)):
        raise FormularError('Invalid field provenance metadata.')
    cleaned_photos = {}
    for path, sha in sorted(photos.items()):
        if (not isinstance(path, str) or not path or path.startswith(('/', '\\')) or ':' in path
                or '\\' in path or '..' in path.split('/')
                or not isinstance(sha, str) or not HEX64_PATTERN.fullmatch(sha)):
            raise FormularError('Invalid photo provenance entry.')
        cleaned_photos[path] = sha
    return {'source_file': source_file.strip(), 'source_sha256': source_sha, 'photos': cleaned_photos}


def validate(value):
    definition = schema()
    required_keys = {'schema_version', 'hubs', 'deployments', 'mappings'}
    if (not isinstance(value, dict) or not required_keys <= set(value)
            or set(value) - (required_keys | {'provenance'})
            or value.get('schema_version') not in (2, 3)):
        raise FormularError('Installation file requires form schema version 2 or 3.')
    if not isinstance(value['deployments'], dict) or set(value['deployments']) != {g['id'] for g in definition['groups']}:
        raise FormularError('Sensor groups do not match the form schema.')
    if not all(isinstance(rows, list) for rows in [value['hubs'], value['mappings'], *value['deployments'].values()]):
        raise FormularError('Record tables must be JSON arrays.')
    result = empty()
    def rows(records, fields, key):
        cleaned, seen = [], set()
        for record in records:
            row = clean_row(record, fields)
            if row[key] in seen:
                raise FormularError('Duplicate record ID.')
            seen.add(row[key])
            cleaned.append(row)
        return cleaned
    result['hubs'] = rows(value['hubs'], definition['hub_fields'], 'hub_id')
    if len(result['hubs']) > 1:
        raise FormularError('Keep exactly one hub installation per project; use separate project folders for additional hubs.')
    hubs = {h['hub_id']: h for h in result['hubs']}
    deployments, occupied = {}, {}
    for group in definition['groups']:
        incoming = value['deployments'][group['id']]
        if value['schema_version'] == 2:
            incoming = [{**LEGACY_DEFAULTS, **row} if isinstance(row, dict) else row for row in incoming]
        group_rows = rows(incoming, definition['deployment_fields'], 'deployment_id')
        for row in group_rows:
            if row['hub_id'] not in hubs:
                raise FormularError('Sensor deployment references a missing hub installation.')
            if row['deployment_id'] in deployments:
                raise FormularError('Deployment ID must be unique across all sensor groups.')
            start = timestamp(row['start_utc'])
            end = timestamp(row['end_utc']) if row['end_utc'] else None
            hub = hubs[row['hub_id']]
            historical = end is not None and end <= timestamp(hub['installed_utc'])
            maximum = group['capacity'] if historical else group_capacity(group, hub)
            channel = int(float(row['channel']))
            if channel > maximum:
                raise FormularError(f'{group["id"]}: channel exceeds documented group capacity.')
            if row['height_m'] and row['depth_m']:
                raise FormularError('Height and depth must not be filled simultaneously.')
            if row['assignment_status'] == 'bestaetigt' and not all(row[name] for name in ('radio_id', 'assignment_method', 'assignment_note')):
                raise FormularError('Confirmed device/channel assignment requires radio_id, assignment_method, and assignment_note.')
            if end and end <= start:
                raise FormularError('Deployment end_utc must be after start_utc.')
            key = (row['hub_id'], group['id'], channel)
            for a, b in occupied.get(key, []) if row['use_status'] == 'aktiv' else []:
                if (end is None or a < end) and (b is None or start < b):
                    raise FormularError('A group channel is assigned to overlapping active deployments.')
            if row['use_status'] == 'aktiv':
                occupied.setdefault(key, []).append((start, end))
            deployments[row['deployment_id']] = row
        result['deployments'][group['id']] = group_rows
    result['mappings'] = rows(value['mappings'], definition['mapping_fields'], 'mapping_id')
    cloud_fields = {}
    for row in result['mappings']:
        if row['deployment_id'] not in deployments:
            raise FormularError('Measurement mapping references a missing deployment.')
        if row['verification'] == 'bestaetigt':
            if not row['api_field'] or not row['evidence']:
                raise FormularError('Confirmed cloud mapping requires full api_field and evidence.')
            deployment = deployments[row['deployment_id']]
            if deployment['use_status'] != 'aktiv':
                raise FormularError('A confirmed cloud mapping requires an active group deployment.')
            key = deployment['hub_id'], row['api_field']
            start = timestamp(deployment['start_utc'])
            end = timestamp(deployment['end_utc']) if deployment['end_utc'] else None
            for a, b in cloud_fields.get(key, []):
                if (end is None or a < end) and (b is None or start < b):
                    raise FormularError('A confirmed cloud field is assigned multiple times during overlapping periods.')
            cloud_fields.setdefault(key, []).append((start, end))
    if 'provenance' in value:
        result['provenance'] = clean_provenance(value['provenance'])
    return result


def load(path):
    return validate(json.loads(Path(path).read_text(encoding='utf-8-sig')))


def web_html(*, station_config=REPO / 'config' / 'stations.json', dashboard=True):
    definition = schema()
    definition['stations'] = []
    if station_config is not None and station_config.is_file():
        public = json.loads(station_config.read_text(encoding='utf-8-sig'))
        definition['stations'] = [
            {'id': row['id'], 'name': row['name']}
            for row in public['stations'] if row.get('enabled', True)
        ]
    embedded = json.dumps(definition, ensure_ascii=False).replace('<', '\\u003c')
    template = (RESOURCES / 'formular.html').read_text(encoding='utf-8')
    dashboard_link = (
        '<a class="dashboard-link" id="dashboard-link" href="./dashboard/" '
        'target="_blank" rel="noopener">Zum Wetterdashboard</a>'
    )
    return (template.replace('__DASHBOARD_LINK__', dashboard_link if dashboard else '')
            .replace('__FORMULAR_SCHEMA__', embedded))


def outside_repo(path):
    path = Path(path).expanduser().resolve()
    if path == REPO or path.is_relative_to(REPO):
        raise FormularError('Store field projects and records outside the code repository.')
    return path


def create(destination, web_only=False, *, lang='de'):
    destination = outside_repo(destination)
    if destination.exists():
        raise FormularError('Destination already exists. Choose a new project directory to avoid overwriting records.')
    if not web_only:
        from .formular_qgis import modules
        modules()
    destination.mkdir(parents=True)
    (destination / 'webformular.html').write_text(web_html(dashboard=False), encoding='utf-8')
    (destination / 'formular-schema.json').write_text(json.dumps(schema(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (destination / 'installation-leer.json').write_text(json.dumps(empty(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (destination / 'fotos').mkdir()
    if not web_only:
        from .formular_qgis import create_project
        create_project(destination, lang=lang)
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    build = sub.add_parser('create', aliases=['erstellen'], help='Create an empty field form project')
    build.add_argument('--output', '--ziel', dest='output', type=Path, required=True)
    build.add_argument('--web-only', '--nur-web', dest='web_only', action='store_true')
    build.add_argument('--lang', choices=['de', 'en'], default='de', help='Label language for the QField project')
    imp = sub.add_parser('import', aliases=['importieren'], help='Import installation JSON into the QField GeoPackage')
    imp.add_argument('--project', '--projekt', dest='project', type=Path, required=True)
    imp.add_argument('--json', type=Path, required=True)
    exp = sub.add_parser('export', aliases=['exportieren'], help='Export installation JSON from the QField GeoPackage')
    exp.add_argument('--project', '--projekt', dest='project', type=Path, required=True)
    exp.add_argument('--json', type=Path, required=True)
    check = sub.add_parser('validate', aliases=['pruefen'], help='Validate installation JSON, references, capacities, and time ranges')
    check.add_argument('--json', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command in ('create', 'erstellen'):
            print(f'Empty field form project created: {create(args.output, args.web_only, lang=args.lang)}')
        elif args.command in ('validate', 'pruefen'):
            value = load(args.json)
            print(f'Validated {len(value["hubs"])} installation(s). Formal check only; no physical device or site proof.')
        else:
            from .formular_qgis import exchange
            importing = args.command in ('import', 'importieren')
            operation = 'import' if importing else 'export'
            project, path = outside_repo(args.project), outside_repo(args.json)
            count = exchange(project, path, importing)
            provenance = {'schema_version': 3, 'operation': operation,
                          'json_file': path.name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                          'records': count, 'created_utc': datetime.now(timezone.utc).isoformat()}
            (project / f'austausch-{uuid4().hex}.json').write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            print(f'{count} records processed ({operation}); exchange provenance saved in project directory.')
    except (FormularError, OSError, ValueError, KeyError) as exc:
        message = str(exc) if isinstance(exc, FormularError) else 'File access or form format is invalid. Check paths and contents locally.'
        print(f'Aborted: {message}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
