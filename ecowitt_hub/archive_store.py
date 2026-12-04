"""Dauerhafter Arbeitsbestand in einem separaten Git-Datenrepository.

Die Workflows verwenden ausschließlich diesen Speicher für die Wiederaufnahme.
Releases dienen dem einmaligen Import und der ausdrücklich gestarteten Freigabe.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import shutil
import zipfile
from pathlib import Path

from .api import HubError
from .download import GitHubSource, REPO, select_packages
from .storage import ID, iso, now, package, restore, timestamp, validate_stations, write_json

CODE_ROOT = Path(__file__).resolve().parents[1]
STATE = 'archivstand.json'
ATTRIBUTES = '* -text\n'


def archive_target(repository=None, branch=None, *, config_path=None):
    """Explizite Argumente vor Actions-Variablen vor sichtbarer Projektkonfiguration."""
    path = config_path or CODE_ROOT / 'config/archive.json'
    config = {}
    if path.exists():
        try:
            config = json.loads(path.read_text(encoding='utf-8-sig'))
        except (ValueError, OSError):
            raise HubError('Archivkonfiguration ist nicht lesbar; config/archive.json prüfen.') from None
        if (not isinstance(config, dict) or set(config) - {'repository', 'branch', 'encrypt_from_start'}
                or any(not isinstance(config.get(field, ''), str) for field in ('repository', 'branch'))
                or not isinstance(config.get('encrypt_from_start', False), bool)):
            raise HubError('Archivkonfiguration benötigt repository und branch als Text und optional encrypt_from_start als Wahrheitswert.')
    if repository is None:
        repository = os.environ.get('HUB_ARCHIVE_REPOSITORY', '').strip() or config.get('repository', '').strip()
    if branch is None:
        branch = os.environ.get('HUB_ARCHIVE_BRANCH', '').strip() or config.get('branch', '').strip() or 'main'
    if not repository:
        raise HubError('Kein Archivziel verfügbar. config/archive.json oder die Actions-Variable ECOWITT_ARCHIVE_REPOSITORY setzen.')
    return repository, branch


def git(checkout, *arguments):
    """Git-Ausgaben bei Fehlern nicht ungeprüft ins Workflow-Protokoll übernehmen."""
    result = subprocess.run(
        ['git', '-C', str(checkout), *arguments], capture_output=True,
        env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'},
    )
    if result.returncode:
        raise HubError('Git-Archivzugriff fehlgeschlagen. Zugang, Branch und Schreibkonflikte prüfen; '
                       'die Sicherung ist nicht bestätigt.')
    return result.stdout.decode('utf-8').strip()


def repository_name(value, *, code_repository=None):
    if not REPO.fullmatch(value) or '..' in value or value.lower().endswith('.git'):
        raise HubError('Datenrepository als OWNER/NAME ohne URL oder Zugangsdaten angeben.')
    if code_repository and value.casefold() == code_repository.casefold():
        raise HubError('Arbeitsbestand braucht ein separates Datenrepository außerhalb des Code-Repos.')
    return value


def checkout_path(value):
    path = Path(value).resolve()
    if path == CODE_ROOT or path.is_relative_to(CODE_ROOT):
        raise HubError('Das Datenrepository muss außerhalb des Code-Repos liegen.')
    return path


def clone(repository, branch, checkout, *, code_repository):
    repository_name(repository, code_repository=code_repository)
    checkout = checkout_path(checkout)
    if not branch or branch.startswith('-') or not re.fullmatch(r'[A-Za-z0-9_./-]+', branch):
        raise HubError('Ungültiger Archivbranch.')
    # Ein initialisiertes Repository ist erforderlich; Zugangsfehler sind kein Leerbestand.
    checkout.parent.mkdir(parents=True, exist_ok=True)
    git(checkout.parent, 'check-ref-format', '--branch', branch)
    git(checkout.parent, 'clone', '--config', 'core.autocrlf=false',
        '--depth', '1', '--single-branch', '--branch', branch,
        f'https://github.com/{repository}.git', str(checkout))
    return checkout


def archive_root(checkout):
    checkout = checkout_path(checkout)
    if Path(git(checkout, 'rev-parse', '--show-toplevel')).resolve() != checkout:
        raise HubError('Kein eigenständiges Datenrepository am gewählten Pfad.')
    root = checkout / 'data'
    if root.is_symlink():
        raise HubError('Das Archivverzeichnis darf kein symbolischer Link sein.')
    return root


def bootstrap(checkout, source):
    """Beim ersten Lauf den letzten veröffentlichten Altbestand vollständig übernehmen."""
    root = archive_root(checkout)
    if (root / STATE).exists():
        read_state(root)
        return
    if root.exists() and any(root.iterdir()):
        raise HubError('Vorhandener Datenbestand ohne Archivstand; nicht automatisch überschrieben.')
    release = source.release('latest', allow_missing=True)
    # Auch ein leerer Erstbestand wird ausdrücklich initialisiert. Ein Fehler bei
    # der GitHub-Abfrage darf niemals als "keine alten Daten" behandelt werden.
    with tempfile.TemporaryDirectory(dir=root.parent) as temporary:
        staged = Path(temporary) / 'data'
        staged.mkdir()
        if release:
            assets = {asset['name']: asset for asset in release.get('assets', [])}
            if 'hub-index.json' not in assets:
                raise HubError('Das bisherige Datenrelease enthält keinen Paketindex.')
            index = source.asset_json(assets['hub-index.json'])
            if not isinstance(index, dict) or not isinstance(index.get('packages'), list):
                raise HubError('Ungültiger Paketindex im bisherigen Datenrelease.')
            station_ids = sorted({item['station_id'] for item in index['packages']})
            chosen = select_packages(index, station_ids, [])
            packages = Path(temporary) / 'packages'
            packages.mkdir()
            write_json(packages / 'hub-index.json', index)
            for item in chosen:
                if item['file'] not in assets:
                    raise HubError('Das bisherige Datenrelease ist unvollständig; Import abgebrochen.')
                source.asset_file(assets[item['file']], packages / item['file'])
            restore(packages, staged)
            if index.get('report_file'):
                if index['report_file'] != 'abrufbericht.json' or 'abrufbericht.json' not in assets:
                    raise HubError('Abrufbericht des bisherigen Datenstands fehlt.')
                report_path = Path(temporary) / 'abrufbericht.json'
                source.asset_file(assets['abrufbericht.json'], report_path)
                report = json.loads(report_path.read_text(encoding='utf-8'))
                report_name = timestamp(report['fetched_utc']).strftime('%Y%m%dT%H%M%S%fZ') + '.json'
                (staged / 'reports').mkdir()
                (staged / 'reports' / report_name).write_bytes(report_path.read_bytes())
        write_json(staged / STATE, {
            'schema_version': 1,
            'imported_release': release['tag_name'] if release else None,
            'stations_config': {'schema_version': 1, 'stations': []},
        })
        # Auch ein späterer Windows-Checkout muss die API-Bytes exakt erhalten.
        (staged / '.gitattributes').write_bytes(ATTRIBUTES.encode())
        if root.exists():
            root.rmdir()  # Nur der oben geprüfte leere Ordner.
        staged.replace(root)


def read_state(root):
    try:
        state = json.loads((root / STATE).read_text(encoding='utf-8'))
        if state['schema_version'] != 1:
            raise ValueError()
        validate_stations(state['stations_config'])
        return state
    except (OSError, ValueError, KeyError, TypeError):
        raise HubError('Archivstand fehlt oder ist ungültig. Keinen neuen Leerbestand beginnen.') from None


def check_files(root):
    """Nur Archivprodukte zulassen; keine Zugangskonfiguration oder Git-Metadaten."""
    for path in root.rglob('*'):
        if path.is_symlink():
            raise HubError('Symbolische Links sind im Arbeitsbestand nicht zulässig.')
        if not path.is_file():
            continue
        parts = path.relative_to(root).parts
        allowed = parts in ((STATE,), ('.gitattributes',))
        if parts == ('.gitattributes',) and path.read_bytes() != ATTRIBUTES.encode():
            raise HubError('Die Byte-Erhaltung im Datenarchiv darf nicht verändert werden.')
        if len(parts) == 2 and parts[0] == 'reports':
            allowed = bool(re.fullmatch(r'[0-9]{8}T[0-9]{12}Z\.json', parts[1]))
        if len(parts) >= 4 and parts[0] == 'stations' and ID.fullmatch(parts[1]):
            if parts[2] == 'tables' and len(parts) == 4:
                allowed = bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}\.csv', parts[3]))
            elif parts[2] == 'raw' and len(parts) == 7:
                allowed = (bool(re.fullmatch(r'[0-9]{4}', parts[3]))
                           and all(re.fullmatch(r'[0-9]{2}', value) for value in parts[4:6])
                           and bool(re.fullmatch(r'[0-9]{8}T[0-9]{12}Z-[a-f0-9]{12}'
                                                 r'(?:\.callbacks)?(?:\.request)?\.json', parts[6])))
        if len(parts) >= 3 and parts[0] == 'field' and ID.fullmatch(parts[1]):
            allowed = (parts[2:] == ('installation.json',)
                       or (len(parts) >= 4 and parts[2] == 'original'))
        if not allowed:
            raise HubError('Fremde Datei im Arbeitsbestand; ausschließlich Archivprodukte sichern.')
        if path.stat().st_size >= 100 * 1024**2:
            raise HubError('Eine Archivdatei erreicht die GitHub-Grenze von 100 MiB. '
                           'Arbeitsbestand extern sichern und Speicherplanung anpassen.')


def save(checkout, config, *, source_repository, source_commit, work_root=None):
    from .database import passphrase, guard_plaintext, encryption_required
    from . import vault_store
    key = passphrase()
    has_field_data = any((Path(work_root or archive_root(checkout)) / 'field').glob('*/installation.json'))
    if encryption_required() or vault_store.exists(checkout) or has_field_data:
        return vault_store.save(checkout, work_root or archive_root(checkout), config, key,
                                source_repository=source_repository, source_commit=source_commit)
    guard_plaintext()
    root = archive_root(checkout)
    if work_root is not None:
        check_files(Path(work_root))
        shutil.copytree(work_root, root, dirs_exist_ok=True)
    state = read_state(root)
    check_files(root)
    # Unveränderte Originale und Herkunft bleiben erhalten. Keine Löschungen,
    # keine stillen Änderungen von bereits gesicherten Rohantworten zulassen.
    changes = git(checkout, 'diff', '--name-status', '--no-renames', 'HEAD', '--', 'data')
    for change in changes.splitlines():
        status, name = change.split('\t', 1)
        if status == 'D' or (status != 'A' and '/raw/' in name):
            raise HubError('Bereits gesicherte Originale dürfen nicht geändert und Archivdateien nicht gelöscht werden.')
    if git(checkout, 'diff', '--cached', '--name-only'):
        raise HubError('Unerwartet vorgemerkte Dateien im Datenrepository; Sicherung abgebrochen.')
    configured = json.loads(Path(config).read_text(encoding='utf-8-sig'))
    validate_stations(configured)
    # Nur die geprüften Stationsangaben übernehmen, nie die Zugangskonfiguration.
    safe_config = {'schema_version': 1, 'stations': configured['stations']}
    if (git(checkout, 'status', '--porcelain', '--untracked-files=all', '--', 'data')
            or state['stations_config'] != safe_config):
        write_json(root / STATE, {**state, 'stations_config': safe_config,
                                 'updated_utc': iso(now()), 'source_repository': source_repository,
                                 'source_commit': source_commit})
        guard_plaintext()
        git(checkout, 'add', '--all', '--', 'data')
        git(checkout, '-c', 'user.name=Ecowitt-Datenhub', '-c', 'user.email=ecowitt-hub@users.noreply.github.com',
            'commit', '-m', 'Archivbestand ergänzen')
    branch = git(checkout, 'symbolic-ref', '--short', 'HEAD')
    # Keine erzwungenen Pushes und keine automatische Konfliktauflösung.
    guard_plaintext()
    git(checkout, 'push', 'origin', f'HEAD:refs/heads/{branch}')
    return git(checkout, 'rev-parse', 'HEAD')


def export(checkout, destination, repository, *, allow_partial=False):
    from .vault_store import exists
    if exists(checkout):
        raise HubError('Der Vollbestand ist verschlüsselt. Öffentliche Auszüge über ecowitt_hub.publication erstellen.')
    root = archive_root(checkout)
    if git(checkout, 'status', '--porcelain', '--untracked-files=all'):
        raise HubError('Nur einen unveränderten, gesicherten Archivcommit als Datenstand freigeben.')
    state = read_state(root)
    check_files(root)
    reports = sorted((root / 'reports').glob('*.json'))
    if not reports:
        raise HubError('Kein Abrufbericht im Arbeitsbestand; keine Freigabe möglich.')
    report = json.loads(reports[-1].read_text(encoding='utf-8'))
    if (report.get('errors') or report.get('pending')) and not allow_partial:
        raise HubError('Der letzte Abruf ist ein Teilstand. Freigabe nur ausdrücklich mit --teilstand.')
    if git(checkout, 'rev-parse', 'HEAD') != git(checkout, 'rev-parse', '@{upstream}'):
        raise HubError('Der Archivcommit ist nicht als entfernter Arbeitsbestand gesichert.')
    destination = Path(destination).resolve()
    if destination == checkout_path(checkout) or destination.is_relative_to(checkout_path(checkout)):
        raise HubError('Exportordner außerhalb des Datenrepositorys wählen.')
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise HubError('Für jede Freigabe einen leeren Exportordner verwenden.')
    return package(root, validate_stations(state['stations_config']), destination,
                   source_archive={'repository': repository, 'commit': git(checkout, 'rev-parse', 'HEAD')})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['holen', 'initialisieren', 'sichern', 'exportieren'])
    parser.add_argument('--checkout', type=Path, required=True)
    parser.add_argument('--repository')
    parser.add_argument('--branch')
    parser.add_argument('--source-repository', default=os.environ.get('GITHUB_REPOSITORY', ''))
    parser.add_argument('--source-commit', default=os.environ.get('GITHUB_SHA'))
    parser.add_argument('--config', type=Path, default=CODE_ROOT / 'config/stations.json')
    parser.add_argument('--paketordner', type=Path)
    parser.add_argument('--teilstand', action='store_true')
    parser.add_argument('--arbeitsordner', type=Path, help='Flüchtiger Arbeitsbestand außerhalb des Datenrepositorys')
    args = parser.parse_args(argv)
    try:
        args.repository, args.branch = archive_target(args.repository, args.branch)
        repository_name(args.repository, code_repository=args.source_repository)
        if args.command == 'holen':
            clone(args.repository, args.branch, args.checkout, code_repository=args.source_repository)
        elif args.command == 'initialisieren':
            source = GitHubSource(args.source_repository, token=os.environ.get('GH_TOKEN'))
            if args.arbeitsordner:
                from .vault_store import prepare
                from .database import passphrase
                prepare(args.checkout, source, args.arbeitsordner, passphrase())
            else:
                from .database import guard_plaintext
                from .vault_store import exists
                if exists(args.checkout):
                    raise HubError('Für verschlüsselte Archive --arbeitsordner verwenden.')
                guard_plaintext()
                bootstrap(args.checkout, source)
        elif args.command == 'sichern':
            revision = save(args.checkout, args.config, source_repository=args.source_repository,
                            source_commit=args.source_commit, work_root=args.arbeitsordner)
            print(f'Arbeitsbestand dauerhaft gesichert: {revision}')
        else:
            if not args.paketordner:
                raise HubError('--paketordner fehlt.')
            index = export(args.checkout, args.paketordner, args.repository, allow_partial=args.teilstand)
            print(f'{len(index["packages"])} Pakete aus Archivcommit {index["source_archive"]["commit"]} erstellt.')
    except HubError as exc:
        print(f'Abbruch: {exc}', file=sys.stderr)
        return 2
    except Exception:
        print('Abbruch: Archivzugriff oder Archivformat ungültig. Kein Leerbestand als Ersatz angelegt.', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
