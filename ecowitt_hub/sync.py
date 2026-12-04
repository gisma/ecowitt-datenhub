"""Incremental collection planning based on confirmed archived time ranges."""
from datetime import timedelta
import json
from pathlib import Path

from .api import HubError
from .storage import timestamp, windows

# Retention windows and conservative chunk sizes per official Ecowitt API docs.
# 28 days fits even the shortest calendar month; year boundaries are split separately.
CYCLES = {'5min': (90, 1), '30min': (365, 7), '4hour': (730, 28), '1day': (1460, 365)}


def coverage(root, station):
    """Use only intervals confirmed after complete archiving.

    A confirmed fetch may contain zero observations; it proves the request was
    processed, not that cloud measurements existed. Legacy manifests without
    confirmation are fetched once more while retaining existing raw responses.
    """
    result = {cycle: [] for cycle in CYCLES}
    folder = Path(root) / 'stations' / station['id'] / 'raw'
    for path in folder.rglob('*.request.json'):
        try:
            value = json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(value, dict):
                raise ValueError()
            if value.get('archive_complete') is not True:
                continue
            cycle = value.get('cycle')
            if (value.get('station_id') != station['id'] or cycle not in result
                    or value.get('field_selection') != station.get('fields', 'all')):
                continue
            start = timestamp(value['start_utc_inclusive'])
            end = timestamp(value['end_utc_exclusive'])
            if start >= end or start.microsecond or end.microsecond:
                raise ValueError()
            raw = path.with_name(path.name.removesuffix('.request.json') + '.json')
            if not raw.is_file():
                raise ValueError()
            result[cycle].append((start, end))
        except (OSError, ValueError, KeyError, TypeError, HubError):
            raise HubError(f'{station["id"]}: fetch provenance is incomplete or invalid. Check the archive.') from None
    return result


def missing_ranges(start, end, covered, *, overlap=timedelta(days=1)):
    """Fill gaps and re-check the most recent day for delayed cloud observations."""
    covered = sorted(covered)
    latest = min(end, max((right for _, right in covered), default=start))
    stable_end = max(start, latest - overlap)
    cursor = start
    gaps = []
    for left, right in covered:
        if right <= cursor or left >= stable_end:
            continue
        if left > cursor:
            gaps.append((cursor, min(left, stable_end)))
        cursor = min(stable_end, max(cursor, right))
    if cursor < stable_end:
        gaps.append((cursor, stable_end))
    if stable_end < end:
        if gaps and gaps[-1][1] == stable_end:
            gaps[-1] = (gaps[-1][0], end)
        else:
            gaps.append((stable_end, end))
    return gaps


def plan(current, cycle, covered):
    retention, chunk_days = CYCLES[cycle]
    start = current - timedelta(days=retention)
    covered = list(covered)
    uncovered = missing_ranges(start, current, covered, overlap=timedelta(0))
    requests = []
    for left, right in missing_ranges(start, current, covered):
        requests.extend(windows(left, right, max_days=chunk_days))
    # Under small request budgets, prioritize uncovered intervals first so repeated
    # overlap windows cannot consume the entire budget and starve initial backfills.
    requests.sort(key=lambda interval: not any(
        max(interval[0], left) < min(interval[1], right) for left, right in uncovered))
    yield from requests
