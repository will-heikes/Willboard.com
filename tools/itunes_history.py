#!/usr/bin/env python3
"""A dated log of every Hot 20 song's iTunes play count (Will 2026-12-10), so plays after a song leaves the
chart are real numbers instead of estimates from here on. 2019-12-26 is Will's library snapshot (Country Plays tab of
the 2010s Decade workbook), which matches the Dec 26, 2019 chart totals exactly.

    itunes_history.json = {"dates": ["2026-11-11", ...], "plays": {songId: [count on each date or null]}}

tools/import_itunes.py calls record() on every sync, so each "run both" adds a column on its own (a second
sync the same day replaces that day's column). Run this file once with --backfill to rebuild the log from
the syncs already in git history (itunes_plays.tsv, matched to song ids through data.json at that commit).
"""
import csv
import io
import json
import subprocess
import sys

OUT = 'itunes_history.json'


def load():
    try:
        return json.load(open(OUT, encoding='utf-8'))
    except FileNotFoundError:
        return {'dates': [], 'plays': {}}


def save(h):
    json.dump(h, open(OUT, 'w', encoding='utf-8'), separators=(',', ':'))


def record(day, counts, h=None):
    """Add (or replace) the column for day: counts = {songId: plays}."""
    keep = h is None
    h = h or load()
    if day in h['dates']:
        i = h['dates'].index(day)
    else:
        h['dates'].append(day)
        h['dates'].sort()
        i = h['dates'].index(day)
        for v in h['plays'].values():
            v.insert(i, None)
    n = len(h['dates'])
    for sid, p in counts.items():
        h['plays'].setdefault(sid, [None] * n)[i] = p
    if keep:
        save(h)
    return h


def backfill():
    git = lambda *a: subprocess.run(['git', *a], capture_output=True, text=True, check=True).stdout
    h = {'dates': [], 'plays': {}}
    for line in reversed(git('log', '--format=%h %ad', '--date=short', '--', 'itunes_plays.tsv').split('\n')):
        if not line.strip():
            continue
        sha, day = line.split()
        data = json.loads(git('show', f'{sha}:data.json'))
        ids = {(s['name'], s['artistName']): s['id'] for s in data['songs'] if s['chart'] == 'willboard'}
        rows = csv.DictReader(io.StringIO(git('show', f'{sha}:itunes_plays.tsv')), delimiter='\t')
        counts = {ids[(r['song'], r['artist'])]: int(r['plays']) for r in rows if (r['song'], r['artist']) in ids}
        record(day, counts, h)
        print(day, sha, len(counts), 'songs')
    save(h)


if __name__ == '__main__':
    if '--backfill' in sys.argv:
        backfill()
    else:
        print(__doc__)
