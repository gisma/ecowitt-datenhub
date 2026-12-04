"""Read-only client for the official Ecowitt API v3 (standard library only)."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE_URL = 'https://api.ecowitt.net/api/v3/'
UNITS = {'temp_unitid': 1, 'pressure_unitid': 3, 'wind_speed_unitid': 6,
         'rainfall_unitid': 12, 'solar_irradiance_unitid': 16, 'capacity_unitid': 24}
ENDPOINTS = {'device/list', 'device/real_time', 'device/history', 'device/callbacks'}


class HubError(Exception):
    """Error message without credentials or full request URLs."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HubError('Unexpected API redirect. Credentials were not forwarded.')


@dataclass(frozen=True)
class Response:
    payload: dict
    raw: bytes


class Client:
    def __init__(self, application_key, api_key, *, opener=None, clock=time.monotonic,
                 sleeper=time.sleep, interval=1.1):
        if not application_key or not api_key:
            raise HubError('Missing Application Key or API Key. Configure credentials first.')
        self._keys = {'application_key': application_key, 'api_key': api_key}
        self.opener = opener or build_opener(NoRedirect())
        self.clock, self.sleeper, self.interval = clock, sleeper, interval
        self.last_request = None

    def get(self, endpoint, **params):
        if endpoint not in ENDPOINTS:
            raise HubError('This API endpoint is not enabled in the data hub.')
        if set(params) & set(self._keys):
            raise HubError('Credentials must not be passed as domain request parameters.')
        if self.last_request is not None:
            delay = self.interval - (self.clock() - self.last_request)
            if delay > 0:
                self.sleeper(delay)
        self.last_request = self.clock()
        request = Request(BASE_URL + endpoint + '?' + urlencode({**params, **self._keys}),
                          headers={'User-Agent': 'ecowitt-datenhub/0.3', 'Accept': 'application/json'})
        try:
            with self.opener.open(request, timeout=60) as stream:
                raw = stream.read()
        except HTTPError as exc:
            raise HubError(f'Ecowitt responded with HTTP {exc.code}. Check credentials and API availability.') from None
        except (URLError, OSError):
            raise HubError('Ecowitt is unreachable. Check network connectivity and DNS.') from None
        try:
            payload = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            raise HubError('API response is not valid JSON.') from None
        if not isinstance(payload, dict) or type(payload.get('code')) is not int:
            raise HubError('Unexpected API response structure.')
        if payload['code'] != 0:
            code = payload['code']
            raise HubError(f'Ecowitt API error {code}. No data was saved as a successful fetch.')
        # Archive unmodified original responses, but never store credential echoes.
        if any(value.encode('utf-8') in raw for value in self._keys.values()):
            raise HubError('API response contains credentials and will not be stored.')
        return Response(payload, raw)

    def devices(self):
        devices = []
        for page in range(1, 1001):
            response = self.get('device/list', page=page, limit=100)
            data = response.payload.get('data')
            if not isinstance(data, dict) or not isinstance(data.get('list'), list):
                raise HubError('Device list has an unexpected structure.')
            devices.extend(data['list'])
            if page >= int(data.get('totalPage', 1)):
                return devices
        raise HubError('Device list contains unexpectedly many pages.')
