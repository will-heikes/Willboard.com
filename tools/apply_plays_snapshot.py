#!/usr/bin/env python3
"""Set Hot 20 running play totals from a snapshot of Will's "CS Era Points - Plays - Country" sheet.

    python3 tools/apply_plays_snapshot.py "CS Era Points - Plays - Country - <date> Snapshot.csv"
    python3 tools/fill_week_plays.py

Run from the repo folder. The sheet has a header row of chart dates (M/D/YYYY; 2025 dates appear
twice, the first column is the running total) and one row per song. Every chart week the snapshot
covers gets Will's totals: data.json entries[].plays for the weeks it holds, and [plays that week,
total] in week_plays.json for any week it doesn't already have from his records. Will found
(2026-12-01) that data.json's totals from Nov 27, 2025 to Jul 2, 2026 were the following week's,
and Oct 23, 2025 to Nov 20, 2025 and Sep 10 to Oct 8, 2026 had none.
"""
import csv
import json
import re
import sys
from datetime import date

from build_data import norm


def main(path):
    rows = list(csv.reader(open(path, encoding='utf-8-sig')))
    # The last header row: a short "this week" block with its own header sits above the song table
    head = [r for r in rows if sum(bool(re.fullmatch(r'\d+/\d+/\d{4}', c)) for c in r) > 10][-1]
    col = {}
    for j, c in enumerate(head):
        m = re.fullmatch(r'(\d+)/(\d+)/(\d{4})', c)
        if m:
            col.setdefault(date(int(m[3]), int(m[1]), int(m[2])).isoformat(), j)
    snap = {}
    for r in rows[len(rows) - rows[::-1].index(head):]:
        if r and r[0].strip():
            snap.setdefault(norm(r[0]), r)
    dates = sorted(col)

    def total(name, d):
        r = snap.get(norm(name))
        v = r[col[d]].strip().replace(',', '') if r and d in col and col[d] < len(r) else ''
        return int(v) if v.isdigit() else None

    data = json.load(open('data.json'))
    runs = json.load(open('runs.json'))
    wp = json.load(open('week_plays.json'))
    songs = {s['id']: s for s in data['songs']}
    # Clear last run's estimates; fill_week_plays.py makes them again around Will's numbers
    for key, weeks in wp.pop('filled', {}).items():
        for w, sids in weeks.items():
            for sid in sids:
                wp[key].get(w, {}).pop(sid, None)
            if w in wp[key] and not wp[key][w]:
                del wp[key][w]
    changed = 0
    for w in data['willboard']:
        for e in w['entries']:
            t = total(songs[e['songId']]['name'], w['week'])
            if t is not None and t != e.get('plays'):
                e['plays'] = t
                changed += 1
                s = songs[e['songId']]
                s['itunesPlays'] = max(s.get('itunesPlays') or 0, t)
    c = runs['willboard']
    added = 0
    for sid, r in c['runs'].items():
        name = songs[sid]['name'] if sid in songs else None
        for j, p in enumerate(r[1:]):
            w = c['weeks'][r[0] + j]
            if not p or not name or w not in col or sid in wp['willboard'].get(w, {}):
                continue
            t = total(name, w)
            if t is None:
                continue
            i = dates.index(w)
            prev = total(name, dates[i - 1]) if i else None
            wp['willboard'].setdefault(w, {})[sid] = [t - prev if prev is not None else t, t]
            added += 1
    print(changed, 'data.json totals changed,', added, 'week_plays entries added')
    json.dump(data, open('data.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    wp = {k: dict(sorted(v.items())) for k, v in wp.items()}
    json.dump(wp, open('week_plays.json', 'w'), ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main(sys.argv[1])
