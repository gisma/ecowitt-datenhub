"""Bedienung des Ecowitt-Datenhubs unter Windows und Linux."""
from __future__ import annotations

import argparse
import getpass
import json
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
        raise HubError('Lokale Zugangseinstellungen sind nicht lesbar. Keine Inhalte im Fehlerbericht veröffentlichen.') from None


def secrets(config):
    app = os.environ.get('ECOWITT_APPLICATION_KEY', '')
    api = os.environ.get('ECOWITT_API_KEY', '')
    if app or api:
        if not app or not api:
            raise HubError('In GitHub bzw. der Umgebung fehlen Teile des Schlüsselpaars. Beide Secrets gemeinsam setzen.')
        return app, api
    return config.get('application_key', ''), config.get('api_key', '')


def bindings(config):
    try:
        result = json.loads(os.environ['ECOWITT_DEVICES_JSON']) if os.environ.get('ECOWITT_DEVICES_JSON') else config.get('devices', {})
    except ValueError:
        raise HubError('ECOWITT_DEVICES_JSON muss eine JSON-Zuordnung von Stations-ID zu mac oder imei sein.') from None
    if not isinstance(result, dict):
        raise HubError('Gerätezuordnung muss ein JSON-Objekt sein.')
    return result


def data_root(args, config):
    path = Path(args.data_root or config.get('data_root') or str(Path.home() / 'ecowitt-daten')).expanduser().resolve()
    if path == ROOT or path.is_relative_to(ROOT):
        raise HubError('Messdaten außerhalb des Code-Repos speichern. Wähle einen benachbarten Datenordner.')
    return path


def device_identity(binding):
    if not isinstance(binding, dict):
        raise HubError('Gerätezuordnung benötigt mac oder imei.')
    result = {k: v for k, v in binding.items() if k in ('mac', 'imei') and isinstance(v, str) and v.strip()}
    if len(result) != 1:
        raise HubError('Pro Stations-ID genau eine mac oder imei hinterlegen.')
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


def setup(args, config):
    if not sys.stdin.isatty():
        raise HubError('Die Einrichtung braucht ein lokales Terminal mit verdeckter Schlüsseleingabe.')
    print('Ecowitt.net im Browser öffnen: Kontosymbol -> User Profile -> Application Key und API Key erstellen.')
    print('Hier die beiden Schlüssel einfügen. Sie werden bei der Eingabe nicht angezeigt.')
    app = getpass.getpass('Application Key: ').strip()
    api = getpass.getpass('API Key: ').strip()
    if not app or not api:
        raise HubError('Einrichtung ohne beide Schlüssel abgebrochen. Bisherige Einstellungen bleiben erhalten.')
    devices = Client(app, api).devices()
    path = input(f'Datenordner [{data_root(args, config)}]: ').strip()
    if path:
        args.data_root = path
    root = data_root(args, config)
    config.update(application_key=app, api_key=api, data_root=str(root))
    args.settings.parent.mkdir(parents=True, exist_ok=True)
    save_settings(args.settings, config)
    print(f'Zugang geprüft: {len(devices)} Geräte im Konto. Schlüssel lokal gespeichert: {args.settings}')
    print('Nächster Schritt im Menü: Station hinzufügen. Es wurden noch keine Messreihen abgerufen.')


def show_devices(config):
    devices = Client(*secrets(config)).devices()
    for number, device in enumerate(devices, 1):
        print(f'{number}. {device.get("name", "Ohne Namen")} | {device.get("mac") or device.get("imei") or "keine Gerätekennung"}')
    if not devices:
        print('Zugang funktioniert, aber die Geräteliste ist leer. Eigentümerkonto und Stationsregistrierung prüfen.')
    return devices


def add_station(args, config):
    if not sys.stdin.isatty():
        raise HubError('Stationen über das lokale Menü hinzufügen oder config/stations.json und die Gerätezuordnung bearbeiten.')
    devices = show_devices(config)
    try:
        number = int(input('Welche Gerätenummer soll angebunden werden? '))
        if not 1 <= number <= len(devices):
            raise ValueError()
        device = devices[number - 1]
    except ValueError:
        raise HubError('Keine gültige Gerätenummer gewählt.') from None
    slug = input('Verzeichnisname, z. B. siefen-waldrand: ').strip()
    name = input('Lesbarer Stationsname: ').strip()
    fields = input('Messgruppen [all; bei getrennten Sensorstandorten gezielt auswählen]: ').strip() or 'all'
    value = json.loads(args.config.read_text(encoding='utf-8'))
    value['stations'].append({'id': slug, 'name': name, 'enabled': True, 'fields': fields})
    # Vor Schreiben dieselbe Konfiguration mit allen Regeln prüfen.
    from .storage import validate_stations
    validate_stations(value)
    identity = {'mac': device['mac']} if device.get('mac') else {'imei': device.get('imei')}
    device_identity(identity)
    config.setdefault('devices', {})[slug] = identity
    save_settings(args.settings, config)
    write_json(args.config, value)
    print(f'Station eingerichtet: {slug}. Daten landen später in stations/{slug}/.')
    print('Die Datei config/stations.json enthält keine Schlüssel. Für GitHub muss zusätzlich die Gerätezuordnung als Secret hinterlegt werden.')


def collect(args, config):
    from .database import encryption_required
    if encryption_required() and not getattr(args, 'fluechtig', False):
        raise HubError('Seit dem Stichtag den verschlüsselten Archivworkflow verwenden. --fluechtig ist nur für temporäre Arbeitskopien vorgesehen.')
    active = stations(args.config)
    if args.station:
        active = [s for s in active if s['id'] == args.station]
    if not active:
        raise HubError('Keine aktive Station. config/stations.json und die gewählte Stations-ID prüfen.')
    current = now().replace(microsecond=0)
    explicit = bool(args.von or args.bis or args.tage is not None)
    cycle = args.cycle or '5min'
    if args.max_requests is not None and args.max_requests < 1:
        raise HubError('--max-requests muss eine positive Zahl sein.')
    if args.von or args.bis:
        if not args.von or not args.bis or args.tage is not None:
            raise HubError('--von und --bis gemeinsam angeben, jeweils mit Z oder UTC-Versatz.')
        start, end = timestamp(args.von), timestamp(args.bis)
    elif args.tage is not None:
        if not 1 <= args.tage <= CYCLES[cycle][0]:
            raise HubError('--tage liegt außerhalb der Aufbewahrung der gewählten Auflösung.')
        end = current.replace(hour=0, minute=0, second=0, microsecond=0)
        start = end - timedelta(days=args.tage)
    if explicit:
        if start < current - timedelta(days=CYCLES[cycle][0]) or end > current:
            raise HubError(f'Der Zeitraum passt nicht zur dokumentierten Aufbewahrung für {cycle}. Keine automatische Vergröberung.')
        intervals = list(windows(start, end, max_days=CYCLES[cycle][1]))
    configured = bindings(config)
    # Alle Zuordnungen vor dem ersten Abruf prüfen.
    for station in active:
        if station['id'] not in configured:
            raise HubError(f'{station["id"]}: Gerätezuordnung fehlt.')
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
                    raise HubError('Die verfügbaren historischen Messgruppen haben ein unbekanntes Format.')
                # Kameramedien haben eigene Aufbewahrung und sind keine Messreihen.
                selected_groups = sorted(name for name in groups if name != 'camera')
                if not selected_groups:
                    raise HubError('Für dieses Gerät wurden keine historischen Messgruppen gemeldet.')
                station = {**station, 'fields': ','.join(selected_groups)}
            covered = coverage(root, station) if not explicit else {}
        except (HubError, OSError, ValueError, KeyError) as exc:
            message = str(exc) if isinstance(exc, HubError) else 'Messgruppen oder Abrufherkunft konnten nicht archiviert werden.'
            errors.append({'station_id': station['id'], 'error': message})
            print(f'{station["id"]}: {message}', file=sys.stderr)
            continue
        for selected_cycle in ([cycle] if explicit else ([args.cycle] if args.cycle else CYCLES)):
            if explicit:
                selected = intervals
            else:
                # Die Aufbewahrungsgrenze wandert auch während eines langen Erstabrufs.
                cycle_now = max(current, now().replace(microsecond=0))
                selected = plan(cycle_now, selected_cycle, covered[selected_cycle])
                cutoff = cycle_now - timedelta(days=CYCLES[selected_cycle][0])
                latest = max((right for _, right in covered[selected_cycle]), default=None)
                if latest is not None and latest < cutoff:
                    gap = {'station_id': station['id'], 'cycle': selected_cycle,
                           'start_utc': iso(latest), 'end_utc': iso(cutoff)}
                    unavailable.append(gap)
                    print(f'{station["id"]}/{selected_cycle}: Lücke vor {iso(cutoff)} liegt außerhalb der Cloud-Aufbewahrung.', file=sys.stderr)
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
                    print(f'{station["id"]}/{selected_cycle}: {iso(begin)} bis {iso(edge)} | {summary["rows_received"]} Werte empfangen')
            except (HubError, OSError, ValueError, KeyError) as exc:
                message = str(exc) if isinstance(exc, HubError) else 'Archivierung unvollständig. Dateizugriff und Datenformat prüfen.'
                errors.append({'station_id': station['id'], 'cycle': selected_cycle, 'error': message,
                               'start_utc': iso(begin), 'end_utc': iso(edge)})
                print(f'{station["id"]}/{selected_cycle}: {iso(begin)} bis {iso(edge)} | {message}', file=sys.stderr)
    path = root / 'reports' / f'{current.strftime("%Y%m%dT%H%M%S%fZ")}.json'
    from .storage import digest
    write_json(path, {'fetched_utc': iso(current), 'config_sha256': digest(args.config.read_bytes()),
                      'source_commit': os.environ.get('GITHUB_SHA'), 'mode': 'explicit' if explicit else 'incremental',
                      'results': summaries, 'errors': errors, 'pending': pending, 'unavailable': unavailable})
    print(f'Abrufbericht: {path}')
    if pending:
        print('Anfragelimit erreicht. Gesicherte Teilstände werden beim nächsten Lauf fortgesetzt.')
    if errors:
        raise HubError('Mindestens ein Abruf ist fehlgeschlagen. Fortschritt als Teilstand sichern und Abrufbericht prüfen.')


def status(args, config):
    print(f'Stationskonfiguration: {args.config}')
    print(f'Datenordner: {data_root(args, config)}')
    app, api = secrets(config)
    print('API-Schlüssel vorhanden:', 'ja (noch kein Verbindungstest)' if app and api else 'nein')
    mapping = bindings(config)
    for station in stations(args.config):
        root = data_root(args, config) / 'stations' / station['id']
        print(f'{station["id"]}: {station["name"]} | Gerätezuordnung: {"vorhanden" if station["id"] in mapping else "fehlt"} | {len(list((root / "tables").glob("*.csv")))} Tagestabellen')


def menu(args, config):
    while True:
        print('\nEcowitt-Datenhub\n1 Zugang einrichten\n2 Station hinzufügen\n3 Geräteliste abrufen\n4 Verfügbare Historie inkrementell ergänzen\n5 Stand anzeigen\n0 Beenden')
        choice = input('Auswahl: ').strip()
        if choice == '0':
            return
        command = {'1': setup, '2': add_station, '3': lambda a, c: show_devices(c), '4': collect, '5': status}.get(choice)
        if not command:
            print('Bitte eine Zahl aus dem Menü wählen.')
            continue
        try:
            command(args, config)
        except HubError as exc:
            print(f'Abbruch: {exc}')
        except (OSError, ValueError):
            print('Datei konnte nicht gelesen oder geschrieben werden. Pfad und Dateizugriff prüfen.')
        config = settings(args.settings)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['menue', 'einrichten', 'station-hinzufuegen', 'geraete', 'zugang-pruefen', 'abrufen', 'status', 'pakete', 'wiederherstellen', 'laden'])
    parser.add_argument('--repository')
    parser.add_argument('--release', default='latest')
    parser.add_argument('--jahr', action='append', default=[])
    parser.add_argument('--aktualisieren', action='store_true')
    parser.add_argument('--config', type=Path, default=CONFIG)
    parser.add_argument('--settings', type=Path, default=settings_path())
    parser.add_argument('--data-root')
    parser.add_argument('--station')
    parser.add_argument('--tage', type=int, help='Expliziter Rückblick statt inkrementeller Ergänzung')
    parser.add_argument('--von')
    parser.add_argument('--bis')
    parser.add_argument('--cycle', choices=list(CYCLES), help='Nur diese Auflösung; bei explizitem Zeitraum standardmäßig 5min')
    parser.add_argument('--max-requests', type=int, help='Teilstand nach dieser Anzahl Historienanfragen sichern')
    parser.add_argument('--fluechtig', action='store_true', help='Temporärer Arbeitsbestand für anschließende verschlüsselte Sicherung')
    parser.add_argument('--paketordner', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'laden':
            from .download import load_project
            if not args.repository or not args.station or not args.data_root:
                raise HubError('Für laden werden --repository, --station und --data-root benötigt.')
            result = load_project(args.repository, [args.station], args.jahr, args.data_root,
                                  release=args.release, update=args.aktualisieren)
            print(f'Datenstand {result["release"]}: {result["snapshot_dir"]}')
            return 0
        config = settings(args.settings)
        if args.command == 'menue':
            menu(args, config)
        elif args.command == 'einrichten':
            setup(args, config)
        elif args.command == 'station-hinzufuegen':
            add_station(args, config)
        elif args.command == 'geraete':
            show_devices(config)
        elif args.command == 'zugang-pruefen':
            devices = Client(*secrets(config)).devices()
            print(f'Zugang gültig: {len(devices)} Geräte im Konto. Keine Messdaten abgerufen.')
        elif args.command == 'abrufen':
            collect(args, config)
        elif args.command == 'status':
            status(args, config)
        else:
            if not args.paketordner:
                raise HubError('--paketordner fehlt. Export- bzw. Downloadordner angeben.')
            root = data_root(args, config)
            if args.command == 'pakete':
                index = package(root, stations(args.config), args.paketordner)
                print(f'{len(index["packages"])} Stations-/Jahrespakete erzeugt: {args.paketordner}')
            else:
                restore(args.paketordner, root)
                print(f'Stationsarchive geprüft und übernommen: {root}')
    except HubError as exc:
        print(f'Abbruch: {exc}', file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        print('Abbruch: Datei oder API-Datenformat ungültig. Pfade, Schreibzugriff und Konfiguration prüfen.', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
