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
import threading
import http.server
import functools
import io
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_database import fixture, STATION, KEY
from ecowitt_hub.database import build
from ecowitt_hub.publication import publish
from ecowitt_hub.api import Response
from ecowitt_hub.storage import archive, timestamp


class RangeHandler(http.server.SimpleHTTPRequestHandler):
    transferred = 0
    requests = 0
    def log_message(self, *args): pass
    def send_head(self):
        if self.path.split('?')[0].endswith('.sqlite3'):
            path=Path(self.translate_path(self.path))
            size=path.stat().st_size
            value=self.headers.get('Range')
            if value:
                left,right=value.removeprefix('bytes=').split('-')
                start=int(left);end=min(int(right) if right else size-1,size-1)
                stream=path.open('rb');stream.seek(start);raw=stream.read(end-start+1);stream.close()
                type(self).transferred+=len(raw);type(self).requests+=1
                self.send_response(206);self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
                self.send_header('Content-Length',str(len(raw)));self.send_header('Accept-Ranges','bytes')
                self.send_header('Content-Type','application/octet-stream');self.end_headers();return io.BytesIO(raw)
            if self.command!='HEAD':type(self).transferred+=size
            self.send_response(200);self.send_header('Content-Length',str(size));self.send_header('Accept-Ranges','bytes')
            self.send_header('Content-Type','application/octet-stream');self.end_headers();return path.open('rb')
        return super().send_head()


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
        early=timestamp('2025-01-01T00:00:00Z')
        data['soil_ch1']['soilmoisture']['list'].update({str(int(early.timestamp())+i*300):str(i%100) for i in range(100000)})
        payload = {'code': 0, 'data': data}
        archive(work, STATION, Response(payload, json.dumps(payload).encode()), early, end, '5min', fetched=end)
        build(work, root / 'full.sqlite3', {'schema_version': 1, 'stations': [STATION]}, KEY)
        public = root / 'public'
        index = publish(root / 'full.sqlite3', public, {'schema_version': 1, 'stations': [{
            'station_id': 'synthetisch', 'public_id': 'synthetisch',
            'name': 'SYNTHETISCHE PRÜFDATEN · keine reale Station', 'series': 'outdoor_measurements'}]}, KEY)
        page = public / 'index.html'
        harness = (Path(__file__).parent / 'dashboard_browser.js').read_text()
        page.write_text(page.read_text().replace('</body>', '<script>' + harness + '</script></body>'))
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(RangeHandler,directory=str(public)))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        url=f'http://127.0.0.1:{server.server_port}/index.html'
        for label, dimensions in [('Desktop', '1440,1080'), ('Mobil', '430,932')]:
            RangeHandler.transferred=0;RangeHandler.requests=0
            profile=root/label
            browser=subprocess.Popen([chrome,'--headless','--no-sandbox','--disable-gpu','--disable-background-networking','--no-first-run',
                '--remote-debugging-port=0','--user-data-dir='+str(profile),'--window-size='+dimensions,url],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                port_file=profile/'DevToolsActivePort'
                for _ in range(200):
                    if port_file.exists():break
                    time.sleep(.05)
                port=port_file.read_text().splitlines()[0]
                result=subprocess.run(['node',str(Path(__file__).parent/'dashboard_cdp.mjs'),port,url],capture_output=True,timeout=45,text=True)
            finally:
                browser.terminate()
                try:browser.wait(timeout=10)
                except subprocess.TimeoutExpired:browser.kill();browser.wait()
            status = re.findall(r'<output id="browser-test-result">([^<]*)', result.stdout)
            if result.returncode or not status or not status[-1].startswith('OK:'):
                Path('/tmp/ecowitt-range-browser-failed.html').write_text(result.stdout)
                Path('/tmp/ecowitt-range-browser-failed.log').write_text(result.stderr)
                print(label + ': Browserprüfung fehlgeschlagen: ' + (status[-1] if status else 'kein Prüfergebnis'))
                print(re.findall(r'<div id="message"[^>]*>([^<]*)',result.stdout))
                return 1
            if not RangeHandler.requests or RangeHandler.transferred >= index['bytes']:
                print(label+': Datenbank wurde nicht in begrenzten Bereichen geladen.');return 1
            print(label + ': ' + status[-1]+f' {RangeHandler.requests} Range-Abfragen, {RangeHandler.transferred} von {index["bytes"]} Datenbankbytes übertragen.')
        server.shutdown();server.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
