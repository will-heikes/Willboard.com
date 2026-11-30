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
All-Time Top Artists (Will 2026-11-30, after Billboard's Greatest of All Time Artists): an act's score is the
sum of its songs' all-time scores, as the yearly Top Artists add up songs. Every credited act gets the song's
whole score, except that on songs that debuted before 2015 a featured act gets half the points share (plays
in full), as on the year-end artist lists. Kept for every act, with person or group and sex from
artist_info.json, so the page can show the women, men or duos and groups on their own.
Pop 10 eras (Will 2026-11-30): a Pop song's score blends chart points and Spotify plays by the era it
debuted in: the YouTube Era (to Dec 16, 2013, no plays) is all points, the Spotify Era (Dec 17, 2013 to
Nov 3, 2016, free Spotify, so fewer plays) is 85% points and 15% plays, and the Premium Era (Nov 4, 2016 on)
is 70% points and 30% plays. Will tried 50/50 for Premium (as on the year-end charts) but it weighted new songs
too heavily (2026-11-30).
Each part is a share of the top song's total, as on the Hot 20. Plays are every Spotify play (30s+) in
spotify_weekly.json before the cut.
Chart points are shown on the All-Time chart's detail panel (Will 2026-11-30), so they're saved here.
The current year counts only once it's finished: chart weeks from it are left out, songs that debuted
in it are left out, and a song still charting in it keeps its totals through the last finished year
(plays as they stood then). Its peak isn't final, so it's flagged "ongoing" and left out of the facts that go
by peak (Will 2026-11-30: Pacing the Cage showed a #9 peak though it went on to #2 in 2026).
"""
import json
import re
from datetime import date

from add_week import points

TOP = 100
# Pop 10 eras: (first day, share of the score from chart points)
POP_ERAS = [('2011-10-27', 1.0), ('2013-12-17', 0.85), ('2016-11-04', 0.7)]


def pop_weight(debut):
    return [w for d, w in POP_ERAS if d <= debut][-1]


def credit_parts(credit, acts):
    """The acts on a credit, lead first, split the way the site's creditParts does."""
    out = []
    for part in [p.strip() for p in re.split(r', | feat\.? | ft\.? | featuring | with ', credit or '', flags=re.I) if p.strip()]:
        bits = [b.strip() for b in re.split(r' & | x ', part, flags=re.I)]
        out += bits if part not in acts and len(bits) > 1 and all(b in acts for b in bits) else [part]
    return list(dict.fromkeys(out))


def main():
    data = json.load(open('data.json'))
    runs = json.load(open('runs.json'))
    songs = {s['id']: s for s in data['songs']}
    acts = {a['name']: a['id'] for a in data['artists']}
    info = json.load(open('artist_info.json'))
    spw = json.load(open('spotify_weekly.json'))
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
            # Spotify plays before the cut. Each song's list is [k, plays in week k, week k+1, ...], where
            # week k feeds the chart on spw['start'] + 7k days
            start = date.fromisoformat(spw['start'])
            last_k = ((date.fromisoformat(cut) - start).days - 1) // 7  # last week whose chart is before the cut
            for sid, x in stats.items():
                v = spw['songs'].get(sid) or [0]
                x['plays'] = sum(v[1:][:max(0, last_k - v[0] + 1)])
                x['w'] = pop_weight(songs[sid]['debutDate'])
            tp = max(x['pts'] for x in stats.values()) or 1
            tl = max(x['plays'] for x in stats.values() if x['w'] < 1) or 1
            score = lambda x: x['w'] * x['pts'] / tp + (1 - x['w']) * x['plays'] / tl
            for x in stats.values():
                x['share'] = [round(x['pts'] / tp, 4), round(x['plays'] / tl, 4) if x['w'] < 1 else None, x['w']]
        full = sorted(stats.items(), key=lambda kv: -score(kv[1]))
        ranked = full[:TOP]
        out[name] = {'songs': [{'rank': i + 1, 'songId': sid, 'name': songs[sid]['name'], 'artistName': songs[sid]['artistName'],
                               'debut': songs[sid]['debutDate'], 'peak': x['peak'], 'wks1': x['wks1'], 'wc': x['wc'], 'points': x['pts'],
                               'plays': x['plays'], 'share': x['share']}
                              for i, (sid, x) in enumerate(ranked)],
                    # Every ranked song, for the facts under the chart: [songId, debut year, peak, points, plays, score, ongoing]
                    'pool': [[sid, int(songs[sid]['debutDate'][:4]), x['peak'], x['pts'], x.get('plays'), round(score(x), 4), 1 if x['later'] else 0] for sid, x in full]}
        # All-Time Top Artists: [name, artistId, score, songs, #1 songs, weeks at #1, top 10s, top song, kind]
        # kind: "f" or "m" for a woman or man, "g" for a duo or group, "" when unknown
        tally = {}
        for sid, x in full:
            whole = score(x)
            feat = (x['pts'] / tp / 2 + x['plays'] / tl) if key != 'pop' else score(x) - x['w'] * x['pts'] / tp / 2
            early = int(songs[sid]['debutDate'][:4]) < 2015
            for i, act in enumerate(credit_parts(songs[sid]['artistName'], acts)):
                t = tally.setdefault(act, {'score': 0, 'songs': 0, 'no1': 0, 'wks1': 0, 'top10': 0, 'best': sid})
                t['score'] += feat if i and early else whole
                t['songs'] += 1
                t['no1'] += x['peak'] == 1
                t['wks1'] += x['wks1']
                t['top10'] += x['peak'] <= 10
        def kind(a):
            i = info.get(a) or {}
            return 'g' if i.get('type') == 'group' else i.get('sex', '') if i.get('type') == 'person' else ''
        out[name]['artists'] = [[a, acts.get(a), round(t['score'], 4), t['songs'], t['no1'], t['wks1'], t['top10'], t['best'], kind(a)]
                                for a, t in sorted(tally.items(), key=lambda kv: -kv[1]['score'])]
    json.dump(out, open('alltime.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    for key in ('willboard', 'willboard_post', 'pop'):
        print(key, [r['name'] for r in out[key]['songs'][:5]])
        print('  artists', [a[0] for a in out[key]['artists'][:8]], len(out[key]['artists']))
        for k in 'fmg':
            print('  ', k, [a[0] for a in out[key]['artists'] if a[8] == k][:5])
        print('   unknown', [a[0] for a in out[key]['artists'][:150] if not a[8]])
    print('through', year)


if __name__ == '__main__':
    main()
