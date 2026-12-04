"""Read-only download of a confirmed file snapshot from a private QFieldCloud project.

Uses the official SDK. Synchronization and conflict resolution remain in QFieldCloud.
"""
from __future__ import annotations

import argparse
import hashlib
import logging
import os
import re
import sys
import tempfile
from pathlib import Path, PurePosixPath

from .felddaten import encoded, photo_paths, read_installation, sha
from .formular import FormularError, outside_repo


def inventory(client, project_id):
    result = {}
    for row in client.list_remote_files(project_id):
        name, digest = row.get('name'), row.get('md5sum')
        if not isinstance(name, str) or name in result or not isinstance(digest, str) or not re.fullmatch('[a-fA-F0-9]{32}', digest):
            raise FormularError('Cloud file listing does not contain unique verified file hashes.')
        result[name] = digest.lower()
    return result


def pull(client, project_id, destination, transfer_type, gpkg='feldaufnahme.gpkg'):
    """Download only the GeoPackage and referenced photos, never QGIS connection files."""
    destination = outside_repo(destination)
    remote = PurePosixPath(gpkg)
    if str(remote) != gpkg or remote.is_absolute() or '..' in remote.parts or ':' in gpkg or '\\' in gpkg or remote.suffix != '.gpkg':
        raise FormularError('Specify the GeoPackage as a relative project filename.')
    if destination.exists():
        raise FormularError('Choose a new private destination directory; existing records will not be overwritten.')
    if client.get_project(project_id).get('is_public') is not False:
        raise FormularError('Only verifiably private QFieldCloud projects may be downloaded.')
    before = inventory(client, project_id)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.qfield-pull-', dir=destination.parent) as td:
        staging = Path(td) / 'project'
        staging.mkdir(mode=0o700)
        downloaded = {}
        def download(name):
            if name not in before:
                raise FormularError('Required file is missing from the synchronized cloud project.')
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            client.download_file(project_id=project_id, download_type=transfer_type,
                                 local_filename=path, remote_filename=Path(name), show_progress=False)
            raw = path.read_bytes()
            if hashlib.md5(raw).hexdigest() != before[name]:
                raise FormularError('Cloud file version changed or was incomplete during download.')
            downloaded[name] = sha(raw)
            return path
        path = download(gpkg)
        _, value = read_installation(path)
        for photo in photo_paths(value):
            if PurePosixPath(photo).suffix.lower() not in {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif', '.tif', '.tiff'}:
                raise FormularError('Photo reference is not a supported image format.')
            download((remote.parent / photo).as_posix())
        if before != inventory(client, project_id) or client.get_project(project_id).get('is_public') is not False:
            raise FormularError('Cloud project changed during download. Finish syncing and retry.')
        (staging / 'cloud-herkunft.json').write_bytes(encoded({
            'schema_version': 1, 'visibility': 'private', 'project_id': project_id,
            'files': downloaded, 'note': 'Synchronized cloud snapshot; unsynced tablet edits are not included.'}))
        staging.rename(destination)
    return len(downloaded)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-id', '--projekt-id', dest='project_id', required=True)
    parser.add_argument('--output', '--ziel', dest='output', type=Path, required=True)
    parser.add_argument('--gpkg', default='feldaufnahme.gpkg')
    args = parser.parse_args(argv)
    try:
        from qfieldcloud_sdk.sdk import Client, FileTransferType
        token = os.environ.get('QFIELDCLOUD_TOKEN', '')
        if not token:
            raise FormularError('QFIELDCLOUD_TOKEN is missing in local environment or Actions Secrets.')
        # SDK diagnostics may include request details; report only outcome and counts.
        logging.getLogger('qfieldcloud_sdk').setLevel(logging.CRITICAL)
        client = Client(url='https://app.qfield.cloud/api/v1/', token=token)
        count = pull(client, args.project_id, args.output, FileTransferType.PROJECT, args.gpkg)
        print(f'Private cloud snapshot saved locally: {count} files. No publication performed.')
    except Exception:
        print('Aborted: verify private cloud project, permissions, sync status, SDK, and QGIS/GDAL locally. No credentials printed.', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
