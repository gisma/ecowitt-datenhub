"""Lokale Browserprüfung ausschließlich mit ausdrücklich synthetischen Messreihen.

Aufruf in einer Umgebung mit SQLCipher und installiertem Chrome:
python tests/pruefe_dashboard_browser.py
Es werden keine echten Stationen, Zugangsdaten oder Netzabfragen verwendet.
"""
from pathlib import Path
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_database import fixture, STATION, KEY
from ecowitt_hub.database import build
from ecowitt_hub.publication import publish
from ecowitt_hub.api import Response
from ecowitt_hub.storage import archive, timestamp


def main():
    chrome = shutil.which('google-chrome') or shutil.which('chromium')
    if not chrome:
        print('Browserprüfung nicht ausgeführt: Chrome/Chromium fehlt.')
        return 77
    with tempfile.TemporaryDirectory(prefix='ecowitt-dashboard-synthetisch-') as td:
        root = Path(td)
        work = root / 'archive'; work.mkdir(); fixture(work)
        start = timestamp('2026-12-03T00:00:00Z'); end = timestamp('2026-12-04T00:00:00Z')
        data = {}
        for n in range(1, 6):
            data[f'temp_and_humidity_ch{n}'] = {
                k: {'unit': u, 'list': {str(int(start.timestamp()) + i * 300): str(round(base + math.sin(i / 8 + n) * 2, 2)) for i in range(144)}}
                for k, u, base in [('temperature', '°C', 10), ('humidity', '%', 70)]}
        for n in range(1, 4):
            data[f'soil_ch{n}'] = {'soilmoisture': {'unit': '%', 'list': {str(int(start.timestamp()) + i * 300): str(30 + n) for i in range(144)}}}
        payload = {'code': 0, 'data': data}
        archive(work, STATION, Response(payload, json.dumps(payload).encode()), start, end, '5min', fetched=end)
        build(work, root / 'full.sqlite3', {'schema_version': 1, 'stations': [STATION]}, KEY)
        public = root / 'public'
        publish(root / 'full.sqlite3', public, {'schema_version': 1, 'stations': [{
            'station_id': 'synthetisch', 'public_id': 'synthetisch',
            'name': 'SYNTHETISCHE PRÜFDATEN · keine reale Station', 'series': 'outdoor_measurements'}]}, KEY)
        page = public / 'index.html'
        harness = (Path(__file__).parent / 'dashboard_browser.js').read_text()
        page.write_text(page.read_text().replace('</body>', '<script>' + harness + '</script></body>'))
        for label, dimensions in [('Desktop', '1440,1080'), ('Mobil', '430,932')]:
            result = subprocess.run([chrome, '--headless', '--no-sandbox', '--disable-gpu', '--disable-background-networking', '--no-first-run',
                '--allow-file-access-from-files', '--user-data-dir=' + str(root / label),
                '--window-size=' + dimensions, '--virtual-time-budget=15000', '--dump-dom', page.as_uri()],
                capture_output=True, timeout=60, text=True)
            status = re.findall(r'<output id="browser-test-result">([^<]*)', result.stdout)
            if result.returncode or not status or not status[-1].startswith('OK:'):
                print(label + ': Browserprüfung fehlgeschlagen: ' + (status[-1] if status else 'kein Prüfergebnis'))
                return 1
            print(label + ': ' + status[-1])
    return 0


if __name__ == '__main__':
    sys.exit(main())
