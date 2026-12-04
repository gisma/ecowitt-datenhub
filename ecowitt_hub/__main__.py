"""Command-line interface and interactive menu for the Ecowitt Data Hub (Linux & Windows)."""
from __future__ import annotations

import argparse
import getpass
import json
import locale
import os
import re
import sys
import uuid
import zipfile
from datetime import timedelta
from pathlib import Path

from .api import Client, HubError, UNITS
from .storage import ID, archive, archive_groups, iso, now, package, restore, stations, timestamp, windows, write_json
from .sync import CYCLES, coverage, plan

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'config/stations.json'
COMMAND_ALIASES = {
    'menu': 'menu', 'menue': 'menu',
    'setup': 'setup', 'einrichten': 'setup',
    'add-station': 'add-station', 'station-hinzufuegen': 'add-station',
    'devices': 'devices', 'geraete': 'devices',
    'check-access': 'check-access', 'zugang-pruefen': 'check-access',
    'collect': 'collect', 'abrufen': 'collect',
    'status': 'status',
    'package': 'package', 'pakete': 'package',
    'restore': 'restore', 'wiederherstellen': 'restore',
    'download': 'download', 'laden': 'download',
    'sync-field': 'sync-field', 'feld-sichern': 'sync-field',
}
MENU_I18N = {
    'de': {
        'header': '\nEcowitt-Datenhub',
        'items': (
            '1 Zugang einrichten',
            '2 Station hinzufügen',
            '3 Geräteliste abrufen',
            '4 Verfügbare Historie inkrementell ergänzen',
            '5 Stand anzeigen',
            '6 Sprache wechseln (DE -> EN)',
            '0 Beenden',
        ),
        'prompt': 'Auswahl: ',
        'invalid': 'Bitte eine Zahl aus dem Menü wählen.',
        'abort': 'Abbruch: {msg}',
        'io_error': 'Datei konnte nicht gelesen oder geschrieben werden. Pfad und Dateizugriff prüfen.',
        'setup_intro_1': 'Ecowitt.net im Browser öffnen: Kontosymbol -> User Profile -> Application Key und API Key erstellen.',
        'setup_intro_2': 'Hier die beiden Schlüssel einfügen. Sie werden bei der Eingabe nicht angezeigt.',
        'data_dir_prompt': 'Datenordner [{default}]: ',
        'setup_done': 'Zugang geprüft: {count} Geräte im Konto. Schlüssel lokal gespeichert: {path}',
        'setup_next': 'Nächster Schritt im Menü: Station hinzufügen. Es wurden noch keine Messreihen abgerufen.',
        'devices_empty': 'Zugang funktioniert, aber die Geräteliste ist leer. Eigentümerkonto und Stationsregistrierung prüfen.',
        'unnamed': 'Ohne Namen',
        'no_id': 'keine Gerätekennung',
        'pick_device': 'Welche Gerätenummer soll angebunden werden? ',
        'slug_prompt': 'Verzeichnisname, z. B. siefen-waldrand: ',
        'name_prompt': 'Lesbarer Stationsname: ',
        'fields_prompt': 'Messgruppen [all; bei getrennten Sensorstandorten gezielt auswählen]: ',
        'station_added': 'Station eingerichtet: {slug}. Daten landen später in stations/{slug}/.',
        'station_note': 'Die Datei config/stations.json enthält keine Schlüssel. Für GitHub muss zusätzlich die Gerätezuordnung als Secret hinterlegt werden.',
        'status_config': 'Stationskonfiguration: {path}',
        'status_data': 'Datenordner: {path}',
        'status_keys': 'API-Schlüssel vorhanden: {state}',
        'keys_yes': 'ja (noch kein Verbindungstest)',
        'keys_no': 'nein',
        'binding_yes': 'vorhanden',
        'binding_no': 'fehlt',
        'status_row': '{id}: {name} | Gerätezuordnung: {binding} | {tables} Tagestabellen',
    },
    'en': {
        'header': '\nEcowitt Data Hub',
        'items': (
            '1 Configure API credentials',
            '2 Add station',
            '3 List account devices',
            '4 Collect available history incrementally',
            '5 Show status',
            '6 Switch language (EN -> DE)',
            '0 Exit',
        ),
        'prompt': 'Selection: ',
        'invalid': 'Please choose a number from the menu.',
        'abort': 'Aborted: {msg}',
        'io_error': 'Could not read or write file. Check path and permissions.',
        'setup_intro_1': 'Open Ecowitt.net in your browser: Account icon -> User Profile -> create Application Key and API Key.',
        'setup_intro_2': 'Paste both keys below. Input is hidden while typing.',
        'data_dir_prompt': 'Data directory [{default}]: ',
        'setup_done': 'Access verified: {count} devices in account. Credentials saved locally: {path}',
        'setup_next': 'Next step in menu: Add station. No measurements have been fetched yet.',
        'devices_empty': 'Access works, but the device list is empty. Check account ownership and station registration.',
        'unnamed': 'Unnamed',
        'no_id': 'no device identifier',
        'pick_device': 'Which device number should be linked? ',
        'slug_prompt': 'Directory slug, e.g. forest-edge: ',
        'name_prompt': 'Readable station name: ',
        'fields_prompt': 'Measurement groups [all; select explicitly for separate sensor sites]: ',
        'station_added': 'Station configured: {slug}. Measurements will be archived under stations/{slug}/.',
        'station_note': 'config/stations.json contains no keys. For GitHub Actions, also store device bindings as a secret.',
        'status_config': 'Station configuration: {path}',
        'status_data': 'Data directory: {path}',
        'status_keys': 'API keys present: {state}',
        'keys_yes': 'yes (not yet tested online)',
        'keys_no': 'no',
        'binding_yes': 'present',
        'binding_no': 'missing',
        'status_row': '{id}: {name} | Device binding: {binding} | {tables} daily tables',
    },
}


def detect_lang(explicit=None):
    if explicit in MENU_I18N:
        return explicit
    env = (os.environ.get('ECOWITT_LANG') or os.environ.get('LC_ALL') or os.environ.get('LANG') or '').lower()
    if env.startswith('en'):
        return 'en'
    if env.startswith('de'):
        return 'de'
    loc = (locale.getlocale()[0] or '').lower()
    if loc.startswith('en'):
        return 'en'
    return 'de'


def settings_path():
    if os.name == 'nt':
        base = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local')))
    else:
        base = Path.home() / '.config'
    return base / 'ecowitt-datenhub' / 'zugang.json'


def settings(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
    except (ValueError, OSError):
        raise HubError('Local credentials file is unreadable. Never publish its contents in error reports.') from None


def secrets(config):
    app = os.environ.get('ECOWITT_APPLICATION_KEY', '')
    api = os.environ.get('ECOWITT_API_KEY', '')
    if app or api:
        if not app or not api:
            raise HubError('Incomplete API key pair in environment or GitHub Secrets. Set both keys together.')
        return app, api
    return config.get('application_key', ''), config.get('api_key', '')


def bindings(config):
    try:
        result = json.loads(os.environ['ECOWITT_DEVICES_JSON']) if os.environ.get('ECOWITT_DEVICES_JSON') else config.get('devices', {})
    except ValueError:
        raise HubError('ECOWITT_DEVICES_JSON must be a JSON object mapping station IDs to mac or imei.') from None
    if not isinstance(result, dict):
        raise HubError('Device bindings must be a JSON object.')
    return result


def data_root(args, config):
    path = Path(args.data_root or config.get('data_root') or str(Path.home() / 'ecowitt-daten')).expanduser().resolve()
    if path == ROOT or path.is_relative_to(ROOT):
        raise HubError('Store measurement data outside the code repository. Choose a separate data directory.')
    return path


def device_identity(binding):
    if not isinstance(binding, dict):
        raise HubError('Device binding requires mac or imei.')
    result = {k: v for k, v in binding.items() if k in ('mac', 'imei') and isinstance(v, str) and v.strip()}
    if len(result) != 1:
        raise HubError('Specify exactly one mac or imei per station ID.')
    return result


def save_settings(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def setup(args, config, *, lang='de'):
    t = MENU_I18N[lang]
    if not sys.stdin.isatty():
        raise HubError('Interactive setup requires a local terminal with hidden key input.')
    print(t['setup_intro_1'])
    print(t['setup_intro_2'])
    app = getpass.getpass('Application Key: ').strip()
    api = getpass.getpass('API Key: ').strip()
    if not app or not api:
        raise HubError('Setup cancelled without both keys. Existing settings remain unchanged.')
    devices = Client(app, api).devices()
    path = input(t['data_dir_prompt'].format(default=data_root(args, config))).strip()
    if path:
        args.data_root = path
    root = data_root(args, config)
    config.update(application_key=app, api_key=api, data_root=str(root))
    args.settings.parent.mkdir(parents=True, exist_ok=True)
    save_settings(args.settings, config)
    print(t['setup_done'].format(count=len(devices), path=args.settings))
    print(t['setup_next'])


def show_devices(config, *, lang='de'):
    t = MENU_I18N[lang]
    devices = Client(*secrets(config)).devices()
    for number, device in enumerate(devices, 1):
        print(f'{number}. {device.get("name", t["unnamed"])} | {device.get("mac") or device.get("imei") or t["no_id"]}')
    if not devices:
        print(t['devices_empty'])
    return devices


def add_station(args, config, *, lang='de'):
    t = MENU_I18N[lang]
    if not sys.stdin.isatty():
        raise HubError('Add stations via the local interactive menu or edit config/stations.json and device bindings.')
    devices = show_devices(config, lang=lang)
    try:
        number = int(input(t['pick_device']))
        if not 1 <= number <= len(devices):
            raise ValueError()
        device = devices[number - 1]
    except ValueError:
        raise HubError('Invalid device number selected.') from None
    slug = input(t['slug_prompt']).strip()
    name = input(t['name_prompt']).strip()
    fields = input(t['fields_prompt']).strip() or 'all'
    value = json.loads(args.config.read_text(encoding='utf-8'))
    value['stations'].append({'id': slug, 'name': name, 'enabled': True, 'fields': fields})
    # Validate the full station configuration before writing anything.
    from .storage import validate_stations
    validate_stations(value)
    identity = {'mac': device['mac']} if device.get('mac') else {'imei': device.get('imei')}
    device_identity(identity)
    config.setdefault('devices', {})[slug] = identity
    save_settings(args.settings, config)
    write_json(args.config, value)
    print(t['station_added'].format(slug=slug))
    print(t['station_note'])


def collect(args, config):
    active = stations(args.config)
    if args.station:
        active = [s for s in active if s['id'] == args.station]
    if not active:
        raise HubError('No active station found. Check config/stations.json and the selected station ID.')
    current = now().replace(microsecond=0)
    explicit = bool(args.from_utc or args.until_utc or args.days is not None)
    cycle = args.cycle or '5min'
    if args.max_requests is not None and args.max_requests < 1:
        raise HubError('--max-requests must be a positive integer.')
    if args.from_utc or args.until_utc:
        if not args.from_utc or not args.until_utc or args.days is not None:
            raise HubError('Specify --from and --until together, each with Z or a UTC offset.')
        start, end = timestamp(args.from_utc), timestamp(args.until_utc)
    elif args.days is not None:
        if not 1 <= args.days <= CYCLES[cycle][0]:
            raise HubError('--days exceeds the retention period of the selected resolution.')
        end = current.replace(hour=0, minute=0, second=0, microsecond=0)
        start = end - timedelta(days=args.days)
    if explicit:
        if start < current - timedelta(days=CYCLES[cycle][0]) or end > current:
            raise HubError(f'Requested range does not fit documented retention for {cycle}. Refusing automatic coarsening.')
        intervals = list(windows(start, end, max_days=CYCLES[cycle][1]))
    configured = bindings(config)
    # Validate all device bindings before issuing any API request.
    for station in active:
        if station['id'] not in configured:
            raise HubError(f'{station["id"]}: device binding is missing.')
        device_identity(configured[station['id']])
    client = Client(*secrets(config))
    root = data_root(args, config)
    summaries, errors, pending, unavailable = [], [], [], []
    requests = 0
    for station in active:
        try:
            if station.get('fields', 'all') == 'all':
                response = client.get('device/callbacks', **device_identity(configured[station['id']]))
                archive_groups(root, station, response)
                groups = response.payload.get('data')
                if (not isinstance(groups, dict) or not groups
                        or any(not re.fullmatch(r'[A-Za-z0-9_-]+', name)
                               or not isinstance(fields, list) or not all(isinstance(field, str) for field in fields)
                               for name, fields in groups.items())):
                    raise HubError('Available historical measurement groups have an unexpected format.')
                # Camera media use separate retention and are not measurement time series.
                selected_groups = sorted(name for name in groups if name != 'camera')
                if not selected_groups:
                    raise HubError('No historical measurement groups reported for this device.')
                station = {**station, 'fields': ','.join(selected_groups)}
            covered = coverage(root, station) if not explicit else {}
        except (HubError, OSError, ValueError, KeyError) as exc:
            message = str(exc) if isinstance(exc, HubError) else 'Failed to archive callback groups or read coverage provenance.'
            errors.append({'station_id': station['id'], 'error': message})
            print(f'{station["id"]}: {message}', file=sys.stderr)
            continue
        for selected_cycle in ([cycle] if explicit else ([args.cycle] if args.cycle else CYCLES)):
            if explicit:
                selected = intervals
            else:
                # Retention cutoffs move forward even during long initial backfills.
                cycle_now = max(current, now().replace(microsecond=0))
                selected = plan(cycle_now, selected_cycle, covered[selected_cycle])
                cutoff = cycle_now - timedelta(days=CYCLES[selected_cycle][0])
                latest = max((right for _, right in covered[selected_cycle]), default=None)
                if latest is not None and latest < cutoff:
                    gap = {'station_id': station['id'], 'cycle': selected_cycle,
                           'start_utc': iso(latest), 'end_utc': iso(cutoff)}
                    unavailable.append(gap)
                    print(f'{station["id"]}/{selected_cycle}: gap before {iso(cutoff)} is outside cloud retention.', file=sys.stderr)
            try:
                for begin, edge in selected:
                    if args.max_requests is not None and requests >= args.max_requests:
                        pending.append({'station_id': station['id'], 'cycle': selected_cycle,
                                        'next_start_utc': iso(begin)})
                        break
                    params = {**device_identity(configured[station['id']]), **UNITS,
                              'start_date': iso(begin), 'end_date': iso(edge - timedelta(seconds=1)),
                              'cycle_type': selected_cycle, 'call_back': station.get('fields', 'all')}
                    requests += 1
                    response = client.get('device/history', **params)
                    summary = archive(root, station, response, begin, edge, selected_cycle)
                    summaries.append(summary)
                    print(f'{station["id"]}/{selected_cycle}: {iso(begin)} to {iso(edge)} | {summary["rows_received"]} values received')
            except (HubError, OSError, ValueError, KeyError) as exc:
                message = str(exc) if isinstance(exc, HubError) else 'Archiving incomplete. Check file permissions and response format.'
                errors.append({'station_id': station['id'], 'cycle': selected_cycle, 'error': message,
                               'start_utc': iso(begin), 'end_utc': iso(edge)})
                print(f'{station["id"]}/{selected_cycle}: {iso(begin)} to {iso(edge)} | {message}', file=sys.stderr)
    path = root / 'reports' / f'{current.strftime("%Y%m%dT%H%M%S%fZ")}.json'
    from .storage import digest
    write_json(path, {'fetched_utc': iso(current), 'config_sha256': digest(args.config.read_bytes()),
                      'source_commit': os.environ.get('GITHUB_SHA'), 'mode': 'explicit' if explicit else 'incremental',
                      'results': summaries, 'errors': errors, 'pending': pending, 'unavailable': unavailable})
    print(f'Collection report: {path}')
    if pending:
        print('Request budget reached. Saved partial progress will resume on the next run.')
    if errors:
        raise HubError('At least one collection request failed. Save partial progress and review the report.')


def status(args, config, *, lang='de'):
    t = MENU_I18N[lang]
    print(t['status_config'].format(path=args.config))
    print(t['status_data'].format(path=data_root(args, config)))
    app, api = secrets(config)
    print(t['status_keys'].format(state=t['keys_yes'] if app and api else t['keys_no']))
    mapping = bindings(config)
    for station in stations(args.config):
        root = data_root(args, config) / 'stations' / station['id']
        print(t['status_row'].format(
            id=station['id'], name=station['name'],
            binding=t['binding_yes'] if station['id'] in mapping else t['binding_no'],
            tables=len(list((root / 'tables').glob('*.csv'))),
        ))


def menu(args, config, *, lang=None):
    current_lang = detect_lang(lang or getattr(args, 'lang', None))
    while True:
        t = MENU_I18N[current_lang]
        print(t['header'] + '\n' + '\n'.join(t['items']))
        choice = input(t['prompt']).strip()
        if choice == '0':
            return
        if choice == '6':
            current_lang = 'en' if current_lang == 'de' else 'de'
            continue
        command = {
            '1': lambda a, c: setup(a, c, lang=current_lang),
            '2': lambda a, c: add_station(a, c, lang=current_lang),
            '3': lambda a, c: show_devices(c, lang=current_lang),
            '4': collect,
            '5': lambda a, c: status(a, c, lang=current_lang),
        }.get(choice)
        if not command:
            print(t['invalid'])
            continue
        try:
            command(args, config)
        except HubError as exc:
            print(t['abort'].format(msg=exc))
        except (OSError, ValueError):
            print(t['io_error'])
        config = settings(args.settings)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=list(COMMAND_ALIASES))
    parser.add_argument('--repository')
    parser.add_argument('--release', default='latest')
    parser.add_argument('--year', '--jahr', dest='year', action='append', default=[])
    parser.add_argument('--update', '--aktualisieren', dest='update', action='store_true')
    parser.add_argument('--config', type=Path, default=CONFIG)
    parser.add_argument('--settings', type=Path, default=settings_path())
    parser.add_argument('--data-root')
    parser.add_argument('--station')
    parser.add_argument('--days', '--tage', dest='days', type=int, help='Explicit lookback days instead of incremental sync')
    parser.add_argument('--from', '--von', dest='from_utc')
    parser.add_argument('--until', '--bis', dest='until_utc')
    parser.add_argument('--cycle', choices=list(CYCLES), help='Collect only this resolution (explicit ranges default to 5min)')
    parser.add_argument('--max-requests', type=int, help='Stop and save partial progress after this many history requests')
    parser.add_argument('--ephemeral', '--fluechtig', dest='fluechtig', action='store_true', help='Deprecated no-op flag retained for backward compatibility')
    parser.add_argument('--package-dir', '--paketordner', dest='package_dir', type=Path)
    parser.add_argument('--installation', type=Path, help='Local field installation JSON or GeoPackage for sync-field')
    parser.add_argument('--rclone-remote', default='gdrive:ecowitt-datenhub-backup', help='rclone remote target for field media backup')
    parser.add_argument('--lang', '--language', dest='lang', choices=['de', 'en'], help='UI language for interactive menu (de or en)')
    args = parser.parse_args(argv)
    command = COMMAND_ALIASES[args.command]
    lang = detect_lang(args.lang)
    try:
        if command == 'download':
            from .download import load_project
            if not args.repository or not args.station or not args.data_root:
                raise HubError('download requires --repository, --station, and --data-root.')
            result = load_project(args.repository, [args.station], args.year, args.data_root,
                                  release=args.release, update=args.update)
            print(f'Snapshot {result["release"]}: {result["snapshot_dir"]}')
            return 0
        config = settings(args.settings)
        if command == 'menu':
            menu(args, config, lang=lang)
        elif command == 'setup':
            setup(args, config, lang=lang)
        elif command == 'add-station':
            add_station(args, config, lang=lang)
        elif command == 'devices':
            show_devices(config, lang=lang)
        elif command == 'check-access':
            devices = Client(*secrets(config)).devices()
            print(f'Access valid: {len(devices)} device(s) in account. No measurement data fetched.')
        elif command == 'collect':
            collect(args, config)
        elif command == 'status':
            status(args, config, lang=lang)
        elif command == 'sync-field':
            from .database import sync_field
            if not args.installation:
                raise HubError('--installation is required for sync-field.')
            outcome = sync_field(args.installation, data_root(args, config), rclone_remote=args.rclone_remote)
            if outcome['media_synced']:
                print(f'Field metadata updated ({outcome["installation_json"]}) and raw recording + {outcome["photos_count"]} photo(s) synced to {outcome["remote_target"]}.')
            else:
                print(f'Notice: local photo-free metadata updated ({outcome["installation_json"]}); media backup skipped ({outcome["reason"]}).')
        else:
            if not args.package_dir:
                raise HubError('--package-dir is required.')
            root = data_root(args, config)
            if command == 'package':
                index = package(root, stations(args.config), args.package_dir)
                print(f'Created {len(index["packages"])} station/year packages in {args.package_dir}.')
            else:
                restore(args.package_dir, root)
                print(f'Station archives verified and restored into {root}.')
    except HubError as exc:
        print(f'Aborted: {exc}', file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        print('Aborted: file or API data format is invalid. Check paths, write access, and configuration.', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
