"""Lesender Zugriff auf ausgewählte Hub-Datenpakete; kein Ecowitt-Kontozugang."""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .api import HubError
from .storage import ID, digest, iso, now, restore, write_json

REPO = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$')
TAG = re.compile(r'^data-[A-Za-z0-9_.-]+$')


class AssetRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlparse(newurl)
        if target.scheme != 'https' or target.hostname not in (
                'api.github.com', 'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'):
            raise HubError('Unerwartetes Downloadziel für ein GitHub-Datenpaket.')
        result = super().redirect_request(req, fp, code, msg, headers, newurl)
        if result is not None and target.hostname != 'api.github.com':
            result.remove_header('Authorization')
        return result


class GitHubSource:
    def __init__(self, repository, *, token=None, opener=None):
        if not REPO.fullmatch(repository) or '..' in repository:
            raise HubError('Repository muss OWNER/NAME sein.')
        self.repository = repository
        self.base = f'https://api.github.com/repos/{repository}/releases'
        self.token = token
        self.opener = opener or build_opener(AssetRedirect())

    def _open(self, url, *, asset=False):
        if not url.startswith(self.base + '/') and not url.startswith(self.base + '?'):
            raise HubError('Downloadadresse gehört nicht zum gewählten Hub-Repository.')
        headers = {'User-Agent': 'ecowitt-datenhub-download/0.1',
                   'Accept': 'application/octet-stream' if asset else 'application/vnd.github+json'}
        if self.token:
            headers['Authorization'] = f'Bearer {self.token}'
        try:
            return self.opener.open(Request(url, headers=headers), timeout=120)
        except HTTPError as exc:
            raise HubError(f'GitHub-Download scheitert mit HTTP {exc.code}. Repo, Datenrelease und Leserechte prüfen.') from None
        except (URLError, OSError):
            raise HubError('GitHub ist nicht erreichbar. Kein Datenstand als vollständig gespeichert.') from None

    def json(self, url, *, asset=False):
        with self._open(url, asset=asset) as response:
            raw = response.read(10 * 1024 * 1024 + 1)
        if len(raw) > 10 * 1024 * 1024:
            raise HubError('Release-Metadaten sind unerwartet groß.')
        try:
            return json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            raise HubError('Release-Metadaten sind kein lesbares JSON.') from None

    def release(self, tag, *, allow_missing=False):
        if tag != 'latest':
            if not TAG.fullmatch(tag) or '..' in tag:
                raise HubError('Für Messdaten einen veröffentlichten data-Release-Namen angeben.')
            result = self.json(self.base + '/tags/' + quote(tag, safe=''))
        else:
            # Code-Releases überspringen; nur veröffentlichte Datenstände verwenden.
            result = None
            page = 1
            while True:
                values = self.json(self.base + f'?per_page=100&page={page}')
                if not isinstance(values, list):
                    raise HubError('Unerwartete GitHub-Releaseliste.')
                result = next((r for r in values if not r.get('draft') and not r.get('prerelease')
                               and TAG.fullmatch(r.get('tag_name', ''))), None)
                if result or len(values) < 100:
                    break
                page += 1
            if result is None:
                if allow_missing:
                    return None
                raise HubError('Noch kein veröffentlichtes Datenrelease gefunden.')
        if (not isinstance(result, dict) or result.get('draft') or result.get('prerelease')
                or not TAG.fullmatch(result.get('tag_name', '')) or '..' in result['tag_name']):
            raise HubError('Gewählter Stand ist kein veröffentlichtes Datenrelease.')
        return result

    def asset_json(self, asset):
        return self.json(asset['url'], asset=True)

    def asset_file(self, asset, target):
        temporary = target.with_suffix(target.suffix + '.part')
        expected = asset.get('size')
        count = 0
        try:
            with self._open(asset['url'], asset=True) as response, temporary.open('wb') as stream:
                while block := response.read(1024 * 1024):
                    count += len(block)
                    if count >= 2 * 1024**3:
                        raise HubError('Stationspaket überschreitet die vorgesehene Assetgröße.')
                    stream.write(block)
            if isinstance(expected, int) and count != expected:
                raise HubError('Stationspaket wurde nicht vollständig heruntergeladen.')
            temporary.replace(target)
        finally:
            if temporary.exists():
                temporary.unlink()


def select_packages(index, station_ids, years):
    if not station_ids or len(station_ids) != len(set(station_ids)):
        raise HubError('Mindestens eine eindeutige Stations-ID angeben; es werden nicht automatisch alle Stationen geladen.')
    if any(not isinstance(s, str) or not ID.fullmatch(s) for s in station_ids):
        raise HubError('Ungültige Stations-ID für den Download.')
    if not isinstance(index, dict) or index.get('schema_version') != 1 or not isinstance(index.get('packages'), list):
        raise HubError('Datenrelease enthält keinen unterstützten Paketindex.')
    years = [str(y) for y in years]
    if any(not re.fullmatch(r'20[0-9]{2}', y) for y in years):
        raise HubError('Jahre als vierstellige Jahreszahl angeben.')
    selected = []
    names = set()
    for item in index['packages']:
        station, year = item.get('station_id'), str(item.get('year', ''))
        if station not in station_ids or (years and year not in years):
            continue
        expected_name = f'{station}-{year}.zip'
        if (item.get('file') != expected_name or not re.fullmatch(r'20[0-9]{2}', year)
                or not re.fullmatch(r'[0-9a-f]{64}', item.get('sha256', '')) or expected_name in names):
            raise HubError('Ungültiges oder doppeltes Stationspaket im Index.')
        names.add(expected_name)
        selected.append(item)
    for station in station_ids:
        for year in years or [None]:
            if not any(p['station_id'] == station and (year is None or str(p['year']) == year) for p in selected):
                raise HubError(f'Keine Daten für {station}' + (f' im Jahr {year}.' if year else '.'))
    return selected


def load_project(repository, station_ids, years, root, *, release='latest', update=False, source=None):
    """Stationspakete aus einem festgehaltenen Release in einen eigenen Datenstand laden."""
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    selection = {'repository': repository, 'station_ids': sorted(station_ids),
                 'years': sorted(str(y) for y in years), 'requested_release': release}
    selection_id = digest(json.dumps(selection, sort_keys=True).encode())[:16]
    lock_path = root / 'selections' / f'{selection_id}.json'
    old = json.loads(lock_path.read_text(encoding='utf-8')) if lock_path.exists() else None
    if old and not update:
        if old.get('selection') != selection:
            raise HubError('Gespeicherte Datenzuordnung passt nicht zur Anfrage.')
        pinned = old['resolved_release']
    else:
        pinned = release
    source = source or GitHubSource(repository, token=os.environ.get('HUB_GITHUB_TOKEN'))
    metadata = source.release(pinned)
    tag = metadata['tag_name']
    if not TAG.fullmatch(tag) or '..' in tag:
        raise HubError('Ungültiger Name des Datenstands.')
    assets = {asset['name']: asset for asset in metadata.get('assets', [])}
    if 'public-index.json' in assets:
        from .public_download import load_public
        return load_public(source, metadata, assets, station_ids, years, root, selection,
                           selection_id, lock_path, old if not update else None)
    if 'hub-index.json' not in assets:
        raise HubError('Datenrelease enthält keinen hub-index.json.')
    index = source.asset_json(assets['hub-index.json'])
    chosen = select_packages(index, station_ids, years)
    if any(p['file'] not in assets for p in chosen):
        raise HubError('Mindestens ein benötigtes Stationspaket fehlt im Release.')
    snapshot = root / 'snapshots' / tag
    package_folder = snapshot / '_packages' / selection_id
    previous_index = package_folder / 'hub-index.json'
    if old and not update:
        if old.get('package_hashes') != {p['file']: p['sha256'] for p in chosen}:
            raise HubError('Der festgehaltene Datenstand wurde nachträglich verändert. Nicht stillschweigend übernommen.')
    package_folder.mkdir(parents=True, exist_ok=True)
    for item in chosen:
        target = package_folder / item['file']
        if not target.exists():
            source.asset_file(assets[item['file']], target)
        if digest(target.read_bytes()) != item['sha256']:
            raise HubError('Paketprüfsumme stimmt nicht mit dem Hub-Index überein.')
    narrowed_index = {**index, 'packages': chosen,
                      'stations': [s for s in index.get('stations', []) if s.get('id') in station_ids]}
    write_json(previous_index, narrowed_index)
    # Archivmanifest darf keine andere Station oder ein anderes Jahr unterschieben.
    import zipfile
    for item in chosen:
        with zipfile.ZipFile(package_folder / item['file']) as z:
            manifest = json.loads(z.read('manifest.json'))
            if manifest.get('station', {}).get('id') != item['station_id'] or str(manifest.get('year')) != str(item['year']):
                raise HubError('Stations-ID/Jahr des Archivs stimmt nicht mit der Auswahl überein.')
    restore(package_folder, snapshot)
    write_json(snapshot / f'quelle-{selection_id}.json', {
        'repository': repository, 'resolved_release': tag,
        'published_at': metadata.get('published_at'), 'packages': chosen,
        'loaded_utc': iso(now()), 'note': 'Stationspakete vom Datenhub; kein direkter Ecowitt-Abruf.'})
    write_json(lock_path, {'selection': selection, 'resolved_release': tag,
                          'package_hashes': {p['file']: p['sha256'] for p in chosen},
                          'snapshot_dir': str(snapshot), 'loaded_utc': iso(now())})
    return {'release': tag, 'snapshot_dir': str(snapshot), 'stations': station_ids,
            'packages': [p['file'] for p in chosen], 'lock_file': str(lock_path)}
