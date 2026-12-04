"""Verschlüsselte SQLite-Snapshots im getrennten Git-Datenrepository.

Große Dateien werden erst nach der Verschlüsselung in 64-MiB-Stücke geteilt.
Der ursprüngliche SQLite-Vollbestand wird vor Benutzung prüfsummengeprüft vereint.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import re
import shutil
import tempfile

from .api import HubError
from .database import DATABASE, build, connect, outside_repo, require_passphrase, restore, verify
from .storage import digest, file_digest, iso, now, validate_stations, write_json

CHUNK_BYTES = 64 * 1024**2


def exists(checkout):
    folder = Path(checkout) / 'sealed'
    # Auch ein fehlendes Manifest ist ein defekter neuer Stand, kein Altbestand.
    return folder.exists() or folder.is_symlink()


@contextmanager
def snapshot(checkout):
    folder = Path(checkout) / 'sealed'
    try:
        if folder.is_symlink() or (folder / 'manifest.json').is_symlink():
            raise ValueError()
        manifest = json.loads((folder / 'manifest.json').read_bytes())
        if manifest['schema_version'] != 1 or manifest['format'] != 'sqlcipher-4' or not manifest['chunks']:
            raise ValueError()
        seen = set()
        with tempfile.TemporaryDirectory(prefix='ecowitt-versiegelt-') as td:
            database = Path(td) / DATABASE
            with database.open('xb') as output:
                for chunk in manifest['chunks']:
                    name = chunk['file']
                    if (not re.fullmatch(r'vollbestand-[0-9]{5}\.bin', name) or name in seen
                            or (folder / name).is_symlink()):
                        raise ValueError()
                    seen.add(name)
                    raw = (folder / name).read_bytes()
                    if len(raw) != chunk['bytes'] or digest(raw) != chunk['sha256']:
                        raise ValueError()
                    output.write(raw)
            if database.stat().st_size != manifest['bytes'] or file_digest(database) != manifest['sha256']:
                raise ValueError()
            yield database
    except HubError:
        raise
    except Exception:
        raise HubError('Verschlüsselter Archivstand fehlt oder ist beschädigt. Kein Rückgriff auf veraltete Klartextdaten.') from None


def prepare(checkout, source, work_root, key):
    """Separaten flüchtigen Arbeitsordner aus dem letzten gesicherten Stand bilden."""
    from .archive_store import bootstrap, archive_root, check_files
    from .database import encryption_required
    root = outside_repo(work_root)
    checkout = Path(checkout).resolve()
    if root.exists() or root.is_relative_to(checkout) or checkout.is_relative_to(root):
        raise HubError('Neuen Arbeitsordner außerhalb des Datenrepositorys wählen.')
    if encryption_required() or exists(checkout):
        require_passphrase(key)
    if exists(checkout):
        with snapshot(checkout) as database:
            restore(database, root, key)
    else:
        # Vorlaufbestand einmal vollständig übernehmen; Bootstrapfehler bleiben Fehler.
        bootstrap(checkout, source)
        origin = archive_root(checkout)
        check_files(origin)
        root.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(origin, root)
    return root


def check_continuity(database, root, key):
    """Keine Originale verlieren oder ändern, auch beim Wechsel des Sicherungsformats."""
    db = connect(database, key, readonly=True)
    try:
        verify(db)
        for name, sha in db.execute('SELECT path,sha256 FROM archive_files'):
            path = root / name
            if not path.is_file():
                raise HubError('Eine bisher gesicherte Archivdatei fehlt. Vollbestand nicht ersetzt.')
            if '/raw/' in name or name.startswith('reports/'):
                if digest(path.read_bytes()) != sha:
                    raise HubError('Gesicherte API-Originale oder Abrufberichte wurden geändert.')
    finally:
        db.close()


def save(checkout, root, config, key, *, source_repository, source_commit):
    from .archive_store import archive_root, git, read_state, ATTRIBUTES
    require_passphrase(key)
    checkout, root = Path(checkout).resolve(), outside_repo(root)
    archive_root(checkout)  # Eigenständiges Repository sicherstellen.
    if git(checkout, 'diff', '--cached', '--name-only'):
        raise HubError('Unerwartet vorgemerkte Dateien im Datenrepository.')
    if git(checkout, 'status', '--porcelain', '--untracked-files=all', '--', 'sealed'):
        raise HubError('Verschlüsselter Sicherungsordner ist verändert. Erst vorherige Sicherung prüfen.')
    configured = json.loads(Path(config).read_bytes())
    validate_stations(configured)
    state = read_state(root)
    if exists(checkout):
        with snapshot(checkout) as database:
            check_continuity(database, root, key)
    else:
        legacy = archive_root(checkout)
        if legacy.exists():
            for path in legacy.rglob('*'):
                if path.is_file():
                    target = root / path.relative_to(legacy)
                    if not target.is_file() or ('/raw/' in path.as_posix() and path.read_bytes() != target.read_bytes()):
                        raise HubError('Vorlaufbestand wurde nicht vollständig und bytegetreu übernommen.')
    write_json(root / 'archivstand.json', {**state, 'stations_config': configured,
               'updated_utc': iso(now()), 'source_repository': source_repository, 'source_commit': source_commit})
    with tempfile.TemporaryDirectory(prefix='ecowitt-sicherung-') as td:
        database = Path(td) / DATABASE
        manifest = build(root, database, configured, key,
                         source={'repository': source_repository, 'commit': source_commit})
        stage = Path(td) / 'sealed'
        stage.mkdir()
        chunks = []
        with database.open('rb') as stream:
            while raw := stream.read(CHUNK_BYTES):
                name = f'vollbestand-{len(chunks):05d}.bin'
                (stage / name).write_bytes(raw)
                chunks.append({'file': name, 'sha256': digest(raw), 'bytes': len(raw)})
        write_json(stage / 'manifest.json', {**manifest, 'chunks': chunks})
        (stage / '.gitattributes').write_text(ATTRIBUTES, encoding='utf-8')
        # Erst nach erfolgreichem Aufbau und Wiederöffnen den verschlüsselten Stand ersetzen.
        target = checkout / 'sealed'
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(stage, target)
    # Ausschließlich verschlüsselte Stücke, ihre Prüfsummen und Byte-Erhaltungsregel.
    git(checkout, 'add', '--all', '--', 'sealed')
    git(checkout, '-c', 'user.name=Ecowitt-Datenhub', '-c', 'user.email=ecowitt-hub@users.noreply.github.com',
        'commit', '-m', 'Verschlüsselten SQLite-Vollbestand sichern')
    branch = git(checkout, 'symbolic-ref', '--short', 'HEAD')
    git(checkout, 'push', 'origin', f'HEAD:refs/heads/{branch}')
    return git(checkout, 'rev-parse', 'HEAD')
