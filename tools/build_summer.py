#!/usr/bin/env python3
"""Build summer.json: Will's Top 10 Country and Pop Songs of Summer for every summer since 2010.

    python3 tools/build_summer.py

Run from the repo folder. Inputs:
  - summer_lists.tsv: Will's own Songs of Summer lists, 2010 to 2019 (year, chart, rank, song,
    artist, peak, wks1, wc, points, plays). Used as written. 2010 and 2011 are single lists,
    because Country and Pop charted together on the Hot 20 until the Pop 10 began.
    His summers followed his vacation dates until 2018, so those windows aren't fixed.
  - summer_notes.json: his write-ups for the summers that had one.
  - runs.json, week_plays.json, data.json: for the summers since 2020, which are ranked his
    year-end way: each song's share of the summer's top chart points plus its share of the
    summer's top play count.

Summers since 2020 run from Memorial Day to Labor Day (Will, 2018 on): the first Thursday chart
on or after Memorial Day through the last chart before Labor Day. A song's summer plays are
only its weekly plays from weeks it was on the chart (Will 2026-11-29).
"""
import csv
import difflib
import json
import re
from datetime import date, timedelta

from add_week import norm, points

KEYS = {'country': 'willboard', 'pop': 'pop'}
SIZE = {'willboard': 20, 'pop': 10}
FIRST_CALC = 2020


def memorial_day(y):
    d = date(y, 5, 31)
    return d - timedelta(days=d.weekday())


def labor_day(y):
    d = date(y, 9, 1)
    return d + timedelta(days=(7 - d.weekday()) % 7)


def window(y):
    md, ld = memorial_day(y), labor_day(y)
    return (md + timedelta(days=(3 - md.weekday()) % 7)).isoformat(), (ld - timedelta(days=1)).isoformat()


def chart_weeks(runs, key):
    c, out = runs[key], {}
    for sid, r in c['runs'].items():
        for j, p in enumerate(r[1:]):
            if p and p <= SIZE[key]:
                out.setdefault(c['weeks'][r[0] + j], {})[sid] = p
    return out


def weekly_plays(wp, data, key):
    """{week: {songId: plays that week}}: week_plays.json, then data.json's running totals."""
    # Country weeks carry [weekly, running total]. Where Will's two numbers disagree, or a week
    # is missing, the running total wins (Will 2026-11-29): plays = this total minus the last one
    out, last, prev_w = {}, {}, None
    for w in sorted(wp.get(key, {})):
        # only from the week before, so plays from weeks off the chart never count
        last = {sid: v[1] for sid, v in wp[key].get(prev_w, {}).items() if isinstance(v, list) and len(v) > 1} if out else {}
        prev_w = w
        out[w] = {}
        for sid, v in wp[key][w].items():
            if isinstance(v, list):
                wk, total = v[0], v[1] if len(v) > 1 else None
                if total is not None and sid in last:
                    wk = total - last[sid]
                out[w][sid] = wk
            else:
                out[w][sid] = v
    prev = None
    for w in data[key]:
        cur = {e['songId']: e.get('plays') for e in w['entries'] if e.get('plays') is not None}
        if prev is not None and w['week'] not in out:
            out[w['week']] = {sid: t - prev[sid] for sid, t in cur.items() if sid in prev}
        prev = {**(prev or {}), **cur}
    return out


def calc(cw, wp, key, frm, to):
    weeks = sorted(w for w in cw if frm <= w <= to)
    tot = {}
    for w in weeks:
        for sid, p in cw[w].items():
            t = tot.setdefault(sid, {'songId': sid, 'pts': 0, 'plays': 0, 'wc': 0, 'peak': 99, 'wks1': 0})
            t['pts'] += points(p)
            t['wc'] += 1
            t['peak'] = min(t['peak'], p)
            t['wks1'] += p == 1
            t['plays'] += max(0, wp.get(w, {}).get(sid) or 0)
    rows = list(tot.values())
    tp = max(r['pts'] for r in rows) or 1
    tl = max(r['plays'] for r in rows) or 1
    rows.sort(key=lambda r: -(r['pts'] / tp + r['plays'] / tl))
    return weeks, rows[:10]


def summer_songs(cw, frm, to):
    """Songs on the chart around a summer, for matching Will's titles."""
    return {sid for w, m in cw.items() if frm <= w <= to for sid in m}


def match(songs, cands, title):
    k = norm(re.sub(r'\s*\((feat|with)\.?[^)]*\)?$', '', title, flags=re.I))
    named = [(sid, norm(songs[sid]['name'])) for sid in cands]
    for sid, n in named:
        if n == k:
            return sid
    # Will's 2010 and 2011 sheets cut long titles short: "Country Girl (Shake..Me)", "Stayings Worse…"
    parts = [norm(p) for p in re.split(r'\.\.+|…', title) if norm(p)]
    for sid, n in named:
        if parts and n.startswith(parts[0]) and (len(parts) < 2 or n.endswith(parts[-1])):
            return sid
    best = difflib.get_close_matches(k, [n for _, n in named], 1, 0.75)
    return next((sid for sid, n in named if best and n == best[0]), None)


def main():
    data = json.load(open('data.json'))
    runs = json.load(open('runs.json'))
    wp = json.load(open('week_plays.json'))
    notes = json.load(open('summer_notes.json'))
    songs = {s['id']: s for s in data['songs']}
    cw = {k: chart_weeks(runs, k) for k in SIZE}
    out = {}
    for r in csv.DictReader(open('summer_lists.tsv', encoding='utf-8'), delimiter='\t'):
        y, key = r['year'], KEYS[r['chart']]
        sid = match(songs, [s for s in summer_songs(cw[key], f'{y}-04-15', f'{y}-09-30') if songs.get(s, {}).get('chart') == key], r['song'])
        if not sid:
            print('no match:', y, key, r['song'])
        num = lambda v: int(v) if v.strip().isdigit() else None
        row = {'rank': int(r['rank']), 'songId': sid, 'name': songs[sid]['name'] if sid else r['song'],
               'artistName': songs[sid]['artistName'] if sid else r['artist'],
               'peak': num(r['peak']), 'wks1': num(r['wks1']) or 0, 'wc': num(r['wc']), 'plays': num(r['plays'])}
        out.setdefault(y, {'source': 'will'}).setdefault(key, {'songs': []})['songs'].append(row)
    last = max(runs['willboard']['weeks'])
    y = FIRST_CALC
    while window(y)[1] <= last:
        frm, to = window(y)
        yr = out.setdefault(str(y), {'source': 'formula'})
        for key in SIZE:
            weeks, rows = calc(cw[key], weekly_plays(wp, data, key), key, frm, to)
            yr.update({'from': weeks[0], 'to': weeks[-1], 'weeks': len(weeks)})
            yr[key] = {'songs': [{'rank': i + 1, 'songId': x['songId'], 'name': songs[x['songId']]['name'],
                                  'artistName': songs[x['songId']]['artistName'], 'peak': x['peak'],
                                  'wks1': x['wks1'], 'wc': x['wc'], 'plays': x['plays']} for i, x in enumerate(rows)]}
        y += 1
    for y, m in notes.items():
        for key, n in m.items():
            if y in out and key in out[y]:
                out[y][key]['note'] = n
    # A score for every listed song, so summers can be compared (Will 2026-12-01, for Ask's strongest and weakest):
    # his year-end formula over the summer, across every summer of the chart. Points are the song's chart points
    # from Memorial Day to Labor Day, plays its summer plays as listed. Where a list has no plays (Pop before
    # 2018, the 2016 playlists), plays are taken to match points, as on the year-end artist lists
    # Will's own summers (through 2019) followed his vacation dates, so each one's window is the stretch of chart
    # weeks that best fits the weeks on the chart his lists give
    wins = {}
    for y, m in out.items():
        listed = [(key, r['songId'], r['wc']) for key in SIZE for r in m.get(key, {}).get('songs', []) if r.get('songId') and r.get('wc')]
        # 2016's lists have no stats to fit, so it takes Memorial Day to Labor Day
        if m.get('source') != 'will' or not listed:
            wins[y] = window(int(y))
            continue
        weeks = sorted(w for w in cw['willboard'] if f'{y}-04-20' <= w <= f'{y}-10-10')
        best = (None, window(int(y)))
        for i, a in enumerate(weeks):
            for b in weeks[i + 8:i + 20]:
                err = sum(abs(n - sum(1 for w, mm in cw[key].items() if a <= w <= b and sid in mm)) for key, sid, n in listed)
                if best[0] is None or err < best[0]:
                    best = (err, (a, b))
        wins[y] = best[1]
        print('summer', y, 'window', *wins[y], 'off by', best[0], 'weeks')
    for key in SIZE:
        rows = [(y, r) for y, m in out.items() for r in m.get(key, {}).get('songs', []) if r.get('songId')]
        for y, r in rows:
            frm, to = wins[y]
            r['_pts'] = sum(points(p) for w, m in cw[key].items() if frm <= w <= to for sid, p in m.items() if sid == r['songId'])
        tp = max([r['_pts'] for _, r in rows] or [1]) or 1
        tl = max([r['plays'] for _, r in rows if r.get('plays')] or [1]) or 1
        for _, r in rows:
            pts = r.pop('_pts') / tp
            r['score'] = round(pts + (r['plays'] / tl if r.get('plays') is not None else pts), 4)
    out = dict(sorted(out.items()))
    json.dump(out, open('summer.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print('summers:', ', '.join(out))


if __name__ == '__main__':
    main()
