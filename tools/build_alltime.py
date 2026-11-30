#!/usr/bin/env python3
"""Build alltime.json: the All-Time Top 100 Country and Pop songs, through the last finished year.

    python3 tools/build_alltime.py

Run from the repo folder after build_data.py (Will 2026-11-30). Same logic as Greatest songs of all time
on the records page:
  - Pop 10: total chart points.
  - Hot 20: Will's year-end formula over all time instead of year by year: all-time iTunes plays as a
    share of the top song's, plus chart points as a share of the top song's.
  - Songs on the very first chart (Jan 28, 2010) that never reached the top 10 are left out: they only
    charted on the tail of their run (Already Gone).
Chart points are shown on the All-Time chart's detail panel (Will 2026-11-30), so they're saved here.
The current year counts only once it's finished: chart weeks from it are left out, songs that debuted
in it are left out, and so are songs still charting in it: they join once the year is finished.
"""
import json
from datetime import date

from add_week import points

TOP = 100


def main():
    data = json.load(open('data.json'))
    runs = json.load(open('runs.json'))
    songs = {s['id']: s for s in data['songs']}
    last = runs['willboard']['weeks'][-1]
    # The last finished year: the current one only after its final chart week
    year = int(last[:4]) - (0 if last[5:] >= '12-25' else 1)
    cut = f'{year + 1}-01-01'
    out = {'through': year}
    # "willboard_post" is the Hot 20 without the transitional era (Will 2026-11-30): it starts with the
    # Pop 10's first week, and songs that debuted before then are left out
    era_end = runs['pop']['weeks'][0]
    for name, key, start in (('willboard', 'willboard', ''), ('willboard_post', 'willboard', era_end), ('pop', 'pop', '')):
        c = runs[key]
        first = c['weeks'][0]
        stats = {}
        for sid, r in c['runs'].items():
            pos = [(c['weeks'][r[0] + j], p) for j, p in enumerate(r[1:]) if p]
            s = songs.get(sid)
            if not s or not pos or pos[0][0] >= cut or pos[0][0] < start:
                continue
            if pos[0][0] == first and min(p for _, p in pos) > 10:
                continue
            before = [(w, p) for w, p in pos if w < cut]
            # A run that carries on into the unfinished year waits for it to end, so its peak and totals are
            # whole (Will 2026-11-30: Pacing the Cage showed a #9 peak though it went on to #2 in 2026)
            if len(before) < len(pos):
                continue
            stats[sid] = {'pts': sum(points(p) for _, p in before), 'peak': min(p for _, p in before),
                          'wks1': sum(p == 1 for _, p in before), 'wc': len(before), 'later': len(before) < len(pos)}
        if key == 'willboard':
            # Plays before the cut for songs still charting after it: the running total the week before
            # their first chart week past the cut (data.json carries running totals)
            prev, seen = {}, set()
            for w in data[key]:
                for e in w['entries']:
                    sid = e['songId']
                    if w['week'] >= cut and sid in stats and stats[sid]['later'] and sid not in seen and e.get('plays') is not None:
                        seen.add(sid)
                        stats[sid]['plays'] = prev.get(sid, e['plays'])
                prev.update({e['songId']: e['plays'] for e in w['entries'] if e.get('plays') is not None})
            for sid, x in stats.items():
                x.setdefault('plays', songs[sid].get('itunesPlays') or 0)
            tp = max(x['pts'] for x in stats.values()) or 1
            tl = max(x['plays'] for x in stats.values()) or 1
            score = lambda x: x['pts'] / tp + x['plays'] / tl
            for x in stats.values():
                x['share'] = [round(x['pts'] / tp, 4), round(x['plays'] / tl, 4)]
        else:
            score = lambda x: x['pts']
        full = sorted(stats.items(), key=lambda kv: -score(kv[1]))
        ranked = full[:TOP]
        out[name] = {'songs': [{'rank': i + 1, 'songId': sid, 'name': songs[sid]['name'], 'artistName': songs[sid]['artistName'],
                               'debut': songs[sid]['debutDate'], 'peak': x['peak'], 'wks1': x['wks1'], 'wc': x['wc'], 'points': x['pts'],
                               **({'plays': x['plays'], 'share': x['share']} if key == 'willboard' else {})}
                              for i, (sid, x) in enumerate(ranked)],
                    # Every ranked song, for the facts under the chart: [songId, debut year, peak, points, plays, score]
                    'pool': [[sid, int(songs[sid]['debutDate'][:4]), x['peak'], x['pts'], x.get('plays'), round(score(x), 4)] for sid, x in full]}
    json.dump(out, open('alltime.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    for key in ('willboard', 'willboard_post', 'pop'):
        print(key, [r['name'] for r in out[key]['songs'][:5]])
    print('through', year)


if __name__ == '__main__':
    main()
