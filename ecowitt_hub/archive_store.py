"""Persistent working archive stored in a separate private Git data repository.

Workflows resume collection exclusively from this archive. Releases are used for
one-time bootstrap imports and explicitly triggered public publications.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from .api import HubError
from .download import GitHubSource, REPO, select_packages
from .storage import ID, iso, now, package, restore, timestamp, validate_stations, write_json

CODE_ROOT = Path(__file__).resolve().parents[1]
STATE = 'archivstand.json'
ATTRIBUTES = '* -text\n'
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif', '.tif', '.tiff'}
COMMAND_ALIASES = {
    'clone': 'clone', 'holen': 'clone',
    'init': 'init', 'initialisieren': 'init',
    'save': 'save', 'sichern': 'save',
    'export': 'export', 'exportieren': 'export',
}


def archive_target(repository=None, branch=None, *, config_path=None):
    """Resolve archive target: explicit args > Actions env vars > project config."""
    path = config_path or CODE_ROOT / 'config/archive.json'
    config = {}
    if path.exists():
        try:
            config = json.loads(path.read_text(encoding='utf-8-sig'))
        except (ValueError, OSError):
            raise HubError('Archive configuration is unreadable; check config/archive.json.') from None
        if (not isinstance(config, dict) or set(config) - {'repository', 'branch'}
                or any(not isinstance(config.get(field, ''), str) for field in ('repository', 'branch'))):
            raise HubError('Archive configuration requires repository and branch as strings.')
    if repository is None:
        repository = os.environ.get('HUB_ARCHIVE_REPOSITORY', '').strip() or config.get('repository', '').strip()
    if branch is None:
        branch = os.environ.get('HUB_ARCHIVE_BRANCH', '').strip() or config.get('branch', '').strip() or 'main'
    if not repository:
        raise HubError('No archive target configured. Set config/archive.json or ECOWITT_ARCHIVE_REPOSITORY.')
    return repository, branch


def git(checkout, *arguments):
    """Run git without leaking raw git output directly into workflow logs."""
    result = subprocess.run(
        ['git', '-C', str(checkout), *arguments], capture_output=True,
        env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'},
    )
    if result.returncode:
        raise HubError('Git archive operation failed. Check credentials, branch, and write conflicts; '
                       'backup is not confirmed.')
    return result.stdout.decode('utf-8').strip()


def repository_name(value, *, code_repository=None):
    if not REPO.fullmatch(value) or '..' in value or value.lower().endswith('.git'):
        raise HubError('Specify data repository as OWNER/NAME without URL or credentials.')
    if code_repository and value.casefold() == code_repository.casefold():
        raise HubError('Working archive requires a separate data repository outside the code repository.')
    return value


def checkout_path(value):
    path = Path(value).resolve()
    if path == CODE_ROOT or path.is_relative_to(CODE_ROOT):
        raise HubError('Data repository checkout must be located outside the code repository.')
    return path


def clone(repository, branch, checkout, *, code_repository):
    repository_name(repository, code_repository=code_repository)
    checkout = checkout_path(checkout)
    if not branch or branch.startswith('-') or not re.fullmatch(r'[A-Za-z0-9_./-]+', branch):
        raise HubError('Invalid archive branch name.')
    # An initialized repository is required; access errors must never look like an empty archive.
    checkout.parent.mkdir(parents=True, exist_ok=True)
    git(checkout.parent, 'check-ref-format', '--branch', branch)
    git(checkout.parent, 'clone', '--config', 'core.autocrlf=false',
        '--depth', '1', '--single-branch', '--branch', branch,
        f'https://github.com/{repository}.git', str(checkout))
    return checkout


def archive_root(checkout):
    checkout = checkout_path(checkout)
    if Path(git(checkout, 'rev-parse', '--show-toplevel')).resolve() != checkout:
        raise HubError('No standalone Git data repository at the selected path.')
    root = checkout / 'data'
    if root.is_symlink():
        raise HubError('Archive directory must not be a symbolic link.')
    return root


def bootstrap(checkout, source):
    """Initialize the archive on first run, importing the latest published legacy release if present."""
    root = archive_root(checkout)
    if (root / STATE).exists():
        read_state(root)
        return
    if root.exists() and any(root.iterdir()):
        raise HubError('Existing data directory without archive state file; refusing to overwrite automatically.')
    release = source.release('latest', allow_missing=True)
    # Even an empty initial archive is initialized explicitly; GitHub query errors
    # must never be treated as "no existing data".
    with tempfile.TemporaryDirectory(dir=root.parent) as temporary:
        staged = Path(temporary) / 'data'
        staged.mkdir()
        if release:
            assets = {asset['name']: asset for asset in release.get('assets', [])}
            if 'hub-index.json' not in assets:
                raise HubError('Previous data release does not contain a package index.')
            index = source.asset_json(assets['hub-index.json'])
            if not isinstance(index, dict) or not isinstance(index.get('packages'), list):
                raise HubError('Invalid package index in previous data release.')
            station_ids = sorted({item['station_id'] for item in index['packages']})
            chosen = select_packages(index, station_ids, [])
            packages = Path(temporary) / 'packages'
            packages.mkdir()
            write_json(packages / 'hub-index.json', index)
            for item in chosen:
                if item['file'] not in assets:
                    raise HubError('Previous data release is incomplete; import aborted.')
                source.asset_file(assets[item['file']], packages / item['file'])
            restore(packages, staged)
            if index.get('report_file'):
                if index['report_file'] != 'abrufbericht.json' or 'abrufbericht.json' not in assets:
                    raise HubError('Collection report is missing from the previous data release.')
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
        # Preserve raw API response bytes verbatim across platforms including Windows.
        (staged / '.gitattributes').write_bytes(ATTRIBUTES.encode())
        if root.exists():
            root.rmdir()  # Only the empty directory verified above.
        staged.replace(root)


def read_state(root):
    try:
        state = json.loads((root / STATE).read_text(encoding='utf-8'))
        if state['schema_version'] != 1:
            raise ValueError()
        validate_stations(state['stations_config'])
        return state
    except (OSError, ValueError, KeyError, TypeError):
        raise HubError('Archive state is missing or invalid. Refusing to start a new empty archive.') from None


def check_files(root):
    """Allow archive products only; forbid credentials, symlinks, or unrelated files."""
    for path in root.rglob('*'):
        if path.is_symlink():
            raise HubError('Symbolic links are not permitted in the working archive.')
        if not path.is_file():
            continue
        if path.suffix.lower() in IMAGE_EXTENSIONS:
            raise HubError('Binary image files are not permitted in the Git data archive; back up photos via rclone.')
        parts = path.relative_to(root).parts
        allowed = parts in ((STATE,), ('.gitattributes',))
        if parts == ('.gitattributes',) and path.read_bytes() != ATTRIBUTES.encode():
            raise HubError('Byte-preservation .gitattributes in the data archive must not be modified.')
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
            allowed = parts[2:] == ('installation.json',)
        if not allowed:
            raise HubError('Unexpected file in working archive; only archive products may be saved.')
        if path.stat().st_size >= 100 * 1024**2:
            raise HubError('An archive file reached the 100 MiB GitHub file size limit. '
                           'Back up externally and review storage partitioning.')


def save(checkout, config, *, source_repository, source_commit):
    root = archive_root(checkout)
    state = read_state(root)
    check_files(root)
    # Preserve unmodified raw originals and provenance: forbid deletions and edits under /raw/.
    changes = git(checkout, 'diff', '--name-status', '--no-renames', 'HEAD', '--', 'data')
    for change in changes.splitlines():
        status, name = change.split('\t', 1)
        if status == 'D' or (status != 'A' and '/raw/' in name):
            raise HubError('Existing raw originals must not be modified and archive files must not be deleted.')
    if git(checkout, 'diff', '--cached', '--name-only'):
        raise HubError('Unexpected staged files in data repository; save aborted.')
    configured = json.loads(Path(config).read_text(encoding='utf-8-sig'))
    validate_stations(configured)
    # Persist only validated station metadata, never credentials.
    safe_config = {'schema_version': 1, 'stations': configured['stations']}
    if (git(checkout, 'status', '--porcelain', '--untracked-files=all', '--', 'data')
            or state['stations_config'] != safe_config):
        write_json(root / STATE, {**state, 'stations_config': safe_config,
                                 'updated_utc': iso(now()), 'source_repository': source_repository,
                                 'source_commit': source_commit})
        git(checkout, 'add', '--all', '--', 'data')
        git(checkout, '-c', 'user.name=Ecowitt-Datenhub', '-c', 'user.email=ecowitt-hub@users.noreply.github.com',
            'commit', '-m', 'Update weather data archive')
    branch = git(checkout, 'symbolic-ref', '--short', 'HEAD')
    # Never force-push or auto-resolve conflicts.
    git(checkout, 'push', 'origin', f'HEAD:refs/heads/{branch}')
    return git(checkout, 'rev-parse', 'HEAD')


def export(checkout, destination, repository, *, allow_partial=False):
    root = archive_root(checkout)
    if git(checkout, 'status', '--porcelain', '--untracked-files=all'):
        raise HubError('Only an unmodified, committed archive state may be exported.')
    state = read_state(root)
    check_files(root)
    reports = sorted((root / 'reports').glob('*.json'))
    if not reports:
        raise HubError('No collection report in working archive; export aborted.')
    report = json.loads(reports[-1].read_text(encoding='utf-8'))
    if (report.get('errors') or report.get('pending')) and not allow_partial:
        raise HubError('Latest collection is partial. Use --allow-partial to export explicitly.')
    if git(checkout, 'rev-parse', 'HEAD') != git(checkout, 'rev-parse', '@{upstream}'):
        raise HubError('Archive commit is not pushed to the remote archive repository.')
    destination = Path(destination).resolve()
    if destination == checkout_path(checkout) or destination.is_relative_to(checkout_path(checkout)):
        raise HubError('Choose an export directory outside the data repository.')
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise HubError('Use an empty export directory for each release.')
    return package(root, validate_stations(state['stations_config']), destination,
                   source_archive={'repository': repository, 'commit': git(checkout, 'rev-parse', 'HEAD')})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=list(COMMAND_ALIASES))
    parser.add_argument('--checkout', type=Path, required=True)
    parser.add_argument('--repository')
    parser.add_argument('--branch')
    parser.add_argument('--source-repository', default=os.environ.get('GITHUB_REPOSITORY', ''))
    parser.add_argument('--source-commit', default=os.environ.get('GITHUB_SHA'))
    parser.add_argument('--config', type=Path, default=CODE_ROOT / 'config/stations.json')
    parser.add_argument('--package-dir', '--paketordner', dest='package_dir', type=Path)
    parser.add_argument('--allow-partial', '--teilstand', dest='allow_partial', action='store_true')
    args = parser.parse_args(argv)
    command = COMMAND_ALIASES[args.command]
    try:
        args.repository, args.branch = archive_target(args.repository, args.branch)
        repository_name(args.repository, code_repository=args.source_repository)
        if command == 'clone':
            clone(args.repository, args.branch, args.checkout, code_repository=args.source_repository)
        elif command == 'init':
            source = GitHubSource(args.source_repository, token=os.environ.get('GH_TOKEN'))
            bootstrap(args.checkout, source)
        elif command == 'save':
            revision = save(args.checkout, args.config, source_repository=args.source_repository,
                            source_commit=args.source_commit)
            print(f'Working archive saved permanently: {revision}')
        else:
            if not args.package_dir:
                raise HubError('--package-dir is required.')
            index = export(args.checkout, args.package_dir, args.repository, allow_partial=args.allow_partial)
            print(f'{len(index["packages"])} packages exported from archive commit {index["source_archive"]["commit"]}.')
    except HubError as exc:
        print(f'Aborted: {exc}', file=sys.stderr)
        return 2
    except Exception:
        print('Aborted: archive access or format is invalid. No empty archive was created as fallback.', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
