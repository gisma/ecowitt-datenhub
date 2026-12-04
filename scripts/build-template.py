"""Export a clean GitHub template from a committed source revision."""

import argparse
import io
import json
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
# Export only product files. A template starts with a new Git history.
PRODUCT_FILES = (
    '.github/workflows', 'LICENSE', 'Start.cmd', 'pyproject.toml',
    'docs/setup-en.md', 'ecowitt_hub', 'templates/qfield', 'tests', 'web',
    'scripts/.gitignore', 'scripts/build-sqlite-browser.mjs',
    'scripts/package.json', 'scripts/package-lock.json', 'scripts/sqlite-browser-entry.js',
)
LOCAL_FILE_IGNORES = '''__pycache__/
*.pyc
.venv/
.env
*.local.json
zugang.json
data/
exports/
*.zip
*.egg-info/
.pytest_cache/
build/
dist/
'''


def export_template(revision, destination):
    destination = destination.resolve()
    if destination.exists() or destination.is_relative_to(ROOT):
        raise ValueError('Choose a new output directory outside the source checkout.')
    commit = subprocess.check_output(
        ['git', 'rev-parse', '--verify', '--end-of-options', revision + '^{commit}'],
        cwd=ROOT, text=True,
    ).strip()
    archive = subprocess.check_output(
        ['git', 'archive', '--format=zip', commit, '--', *PRODUCT_FILES], cwd=ROOT,
    )

    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp) / 'template'
        with ZipFile(io.BytesIO(archive)) as files:
            files.extractall(stage)
        guide = stage / 'docs/setup-en.md'
        (stage / 'README.md').write_text(
            guide.read_text(encoding='utf-8').replace('(../LICENSE)', '(LICENSE)'), encoding='utf-8',
        )
        guide.unlink()
        guide.parent.rmdir()
        (stage / '.gitignore').write_text(LOCAL_FILE_IGNORES, encoding='utf-8')

        config = stage / 'config'
        config.mkdir()
        neutral_configs = {
            'archive.json': {'repository': '', 'branch': 'main'},
            'stations.json': {'schema_version': 1, 'stations': []},
            'freigabe.json': {'schema_version': 1, 'stations': []},
            'publication.json': {'automatic': False},
        }
        for filename, value in neutral_configs.items():
            (config / filename).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
        qfield_schema = json.loads((stage / 'templates/qfield/formular-schema.json').read_text(encoding='utf-8'))
        qfield_empty = json.loads((stage / 'templates/qfield/installation-leer.json').read_text(encoding='utf-8'))
        hub_schema = json.loads((stage / 'ecowitt_hub/formular_schema.json').read_text(encoding='utf-8'))
        if qfield_schema != hub_schema or qfield_schema.get('schema_version') != 3 or qfield_empty.get('schema_version') != 3:
            raise ValueError('templates/qfield is out of sync with ecowitt_hub/formular_schema.json (expected schema_version 3).')
        stage.rename(destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ref', default='HEAD', help='Committed source revision')
    parser.add_argument('destination', type=Path, help='New directory outside the source checkout')
    args = parser.parse_args()
    try:
        export_template(args.ref, args.destination)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(2, f'Template export failed: {error}\n')
