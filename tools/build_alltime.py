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
Nov 3, 2016, free Spotify, so fewer plays) is 70% points and 30% plays, and the Premium Era (Nov 4, 2016 on)
is half and half, as on the year-end charts (Will 2026-11-30, after the plays were read correctly).
Each part is a share of the top song's total, as on the Hot 20. Plays are every Spotify play (30s+) in
spotify_weekly.json before the cut.
Chart points are shown on the All-Time chart's detail panel (Will 2026-11-30), so they're saved here.
The current year counts only once it's finished: chart weeks from it are left out, songs that debuted
in it are left out, and a song still charting in it keeps its totals through the last finished year
(plays as they stood then). Its peak isn't final, so it's flagged "ongoing" and left out of the facts that go
by peak (Will 2026-11-30: Pacing the Cage showed a #9 peak though it went on to #2 in 2026).
"""
import json
import os
from bisect import bisect_right
import re
from datetime import date

from add_week import points

TOP = 100
RUN_SHARE = 0.75  # replaced in main() by the share seen in songs with weekly totals
# Pop 10 eras: (first day, share of the score from chart points)
POP_ERAS = [('2011-10-27', 1.0), ('2013-12-17', 0.7), ('2016-11-04', 0.5)]
# Pop 10 post-chart plays (Will 2026-12-12): every Spotify play after a song's last chart week counts as a third part,
# the same for every era, so YouTube Era songs can keep growing too. It is this share of the score; the era blend of
# chart points and chart-run plays is the rest
POST_W = 0.25
# YouTube Era songs have no chart-run plays. Setting YT_W below 1 lets their post-chart plays stand in for them at
# that split of points to plays (e.g. 0.7, the Spotify Era's); Will chose 2026-12-12 to keep their chart run on
# points alone, so it stays 1
YT_W = 1.0


def pop_weight(debut):
    return [w for d, w in POP_ERAS if d <= debut][-1]


# One act under two names: the Dixie Chicks count as The Chicks (Will 2026-12-10)
ACT_ALIAS = {'Dixie Chicks': 'The Chicks'}


def credit_parts(credit, acts):
    """The acts on a credit, lead first, split the way the site's creditParts does."""
    out = []
    for part in [p.strip() for p in re.split(r', | feat\.? | ft\.? | featuring | with ', credit or '', flags=re.I) if p.strip()]:
        bits = [b.strip() for b in re.split(r' & | x ', part, flags=re.I)]
        out += bits if part not in acts and len(bits) > 1 and all(b in acts for b in bits) else [part]
    return list(dict.fromkeys(ACT_ALIAS.get(x, x) for x in out))


def race(name, key, runs, songs, stats_ids, wp, spw, cut, final_plays, hist=None, cred=None, arts=None, every=None):
    """The All-Time Top 10 as it stood at the end of every month (Will 2026-12-10: an animated all-time chart).
    Each frame scores every song the same way as the final list, with points and plays only up to that week,
    and shares of that week's leaders. Pop plays are the real weekly Spotify counts. Country plays come from
    the weekly running totals Will kept from 2015 on; before them, and between them and the final iTunes
    count, plays are estimated: a song's chart-run plays are spread over its chart weeks by chart points, and
    its later plays evenly from its last chart week to the end. Frames: [week, [[songId, score], ...22]] (a Top 20, Will 2026-12-10, plus two to slide in)."""
    c = runs[key]
    weeks = list(c['weeks'])  # the race runs to the latest chart (hybrid, Will 2026-12-10)
    ix = {w: i for i, w in enumerate(weeks)}
    n = len(weeks)
    cum_pts, cum_plays, last_on = {}, {}, {}
    for sid in stats_ids:
        r = c['runs'][sid]
        pts = [0.0] * n
        for j, p in enumerate(r[1:]):
            k = r[0] + j
            if p and k < n:
                pts[k] = points(p)
        acc, cp = 0, []
        for v in pts:
            acc += v
            cp.append(acc)
        cum_pts[sid] = cp
        on = [k for k in range(n) if pts[k]]
        last_on[sid] = on[-1] if on else 0
        if key == 'pop':
            # Spotify week j feeds the chart on spw['start'] + 7j days: a chart counts every week up to its own
            start = date.fromisoformat(spw['start'])
            v = spw['songs'].get(sid) or [0]
            pre = [0]
            for x in v[1:]:
                pre.append(pre[-1] + x)
            pl = []
            for w in weeks:
                j = (date.fromisoformat(w) - start).days // 7  # the last Spotify week this chart counts
                pl.append(pre[max(0, min(len(pre) - 1, j - v[0] + 1))] if j >= v[0] else 0)
            # iTunes plays of songs that left Spotify, spread evenly from the day the copy was added (Will 2026-12-12)
            it = ITUNES_POP.get(sid)
            if it and it[0]:
                a0 = next((i for i, w in enumerate(weeks) if w >= it[1]), len(weeks) - 1)
                span = max(1, len(weeks) - 1 - a0)
                pl = [v + (round(it[0] * min(1, (i - a0) / span)) if i >= a0 else 0) for i, v in enumerate(pl)]
            if pl:
                pl[-1] = final_plays[sid]  # the last frame is the list as published: every play to date
            cum_plays[sid] = pl
            continue
        # Country: known running totals, then the estimate around them
        known = {ix[w]: wp[w][sid][1] for w in wp if w in ix and sid in wp[w] and wp[w][sid][1] is not None}
        final = final_plays[sid]
        anchors = sorted(known.items())
        pl = [0.0] * n
        if not on:
            cum_plays[sid] = pl
            continue
        first, exit_ = on[0], on[-1]
        # Will's dated iTunes counts (itunes_history.json: his Dec 26, 2019 library snapshot and every sync
        # since) pin the line wherever no weekly total does
        for d, v in (hist or {}).get(sid, []):
            k = bisect_right(weeks, d) - 1
            if k >= first and v is not None and k not in known:
                known[k] = v
        anchors = sorted(known.items())
        for i in range(1, len(anchors)):  # counts only go up
            if anchors[i][1] < anchors[i - 1][1]:
                anchors[i] = (anchors[i][0], anchors[i - 1][1])
        if not anchors or anchors[0][0] > exit_:
            # Share of plays that came during the chart run, as seen in songs with weekly totals
            run = round(final * RUN_SHARE)
            anchors = [(exit_, min(run, anchors[0][1]) if anchors else run)] + anchors
        # Before the first anchor: spread its total over the chart weeks up to it by points
        a0, t0 = anchors[0]
        wts = [pts[k] for k in range(first, a0 + 1)]
        tot = sum(wts) or 1
        acc = 0
        for k in range(first, a0 + 1):
            acc += t0 * pts[k] / tot
            pl[k] = acc
        # Between anchors: by points if charting, else a straight line
        for (ka, ta), (kb, tb) in zip(anchors, anchors[1:]):
            wts = [pts[k] for k in range(ka + 1, kb + 1)]
            tot = sum(wts)
            acc = ta
            for k in range(ka + 1, kb + 1):
                acc += (tb - ta) * (pts[k] / tot if tot else 1 / (kb - ka))
                pl[k] = acc
        # After the last anchor: the rest of the final count, evenly to the end
        kl, tl = anchors[-1]
        rest = max(0, final - tl)
        for k in range(kl + 1, n):
            pl[k] = tl + rest * (k - kl) / (n - 1 - kl)
        if kl == n - 1:
            pl[kl] = max(tl, final)
        cum_plays[sid] = pl
    # The last chart week of every month, and the final week
    frames_at = [k for k in range(n) if k == n - 1 or weeks[k + 1][:7] != weeks[k][:7]]
    weight = {sid: (pop_weight(songs[sid]['debutDate']) if key == 'pop' else 0.5) for sid in stats_ids}
    frames, past = [], []
    for k in frames_at:
        live = [sid for sid in stats_ids if cum_pts[sid][k] > 0]
        if not live:
            continue
        tp = max(cum_pts[s][k] for s in live) or 1
        pool = [s for s in live if key != 'pop' or weight[s] < 1]
        if key == 'pop':
            # Chart-run plays run to the song's last chart week; everything after is post-chart
            run = {s: cum_plays[s][min(k, last_on[s])] for s in live}
            post = {s: cum_plays[s][k] - run[s] for s in live}
            tl = max([run[s] for s in pool] or [0]) or 1
            tq = max(post.values()) or 1
            sc = {s: (1 - POST_W) * ((YT_W * cum_pts[s][k] / tp + (1 - YT_W) * post[s] / tq) if weight[s] == 1 else
                                     (weight[s] * cum_pts[s][k] / tp + (1 - weight[s]) * run[s] / tl)) + POST_W * post[s] / tq for s in live}
        else:
            tl = max([cum_plays[s][k] for s in pool] or [0]) or 1
            sc = {s: cum_pts[s][k] / tp + cum_plays[s][k] / tl for s in live}
        top = sorted(live, key=lambda s: -sc[s])[:22]
        frames.append([weeks[k], [[s, round(sc[s], 4)] for s in top]])
        if every is not None:
            # Every song's score each month, for the artist pages' own Top 10 races (Will 2026-12-13)
            for s in live:
                row = every.setdefault(s, [len(frames) - 1])
                row.extend([0] * (len(frames) - row[0] - len(row)))
                row.append(round(sc[s] * 10000))
        if arts is not None:
            # All-Time Top Artists race (Will 2026-12-10): each act adds up its songs' scores as the final list
            # does (before 2015 a featured act gets half the points share), with its biggest song so far
            pw = {s: ((1 - POST_W) * min(weight[s], YT_W) if key == 'pop' else 1) * cum_pts[s][k] / tp for s in live}
            tally = {}
            # An act's hits of the moment (Will 2026-12-10: Carrie retaking the lead in 2016 should play
            # Heartbeat): its songs ranked by how much they gained over the last six months, then the rest
            back = past[max(0, len(past) - 6)] if past else {}
            for s in live:
                early = int(songs[s]['debutDate'][:4]) < 2015
                for i, act in enumerate(cred[s]):
                    v = sc[s] - pw[s] / 2 if i and early else sc[s]
                    t = tally.setdefault(act, [0, []])
                    t[0] += v
                    t[1].append((s, i > 0))
            past.append(dict(sc))
            topa = sorted(tally, key=lambda a: -tally[a][0])[:22]
            # An act's own songs come before its features (Will: The Weeknd arriving shouldn't play an Ariana song)
            hits = lambda a: [s for s, _ in sorted(tally[a][1], key=lambda x: (x[1], -round(sc[x[0]] - back.get(x[0], 0), 4), -sc[x[0]]))][:4]
            # Major hits of the moment (Will 2026-12-12: in quiet stretches play We Can't Be Friends, not Ed Sheeran or
            # an old album cut like Love Me Land): the act's own songs that earned at least HOT chart points in the last two
            # months, biggest first. Each act carries [hits, heat (points its biggest such song earned), how many hot]
            gain = lambda s: cum_pts[s][k] - cum_pts[s][max(0, k - 8)]

            def row(a):
                hot = sorted((s for s, ft in tally[a][1] if not ft and gain(s) >= HOT), key=lambda s: -gain(s))[:4]
                # No major hit right now (Rihanna for much of the race): the act's biggest song so far (Will 2026-12-12)
                rest = [s for s in hits(a) if s not in hot] if hot else [s for s, _ in sorted(tally[a][1], key=lambda x: (x[1], -sc[x[0]]))][:4]
                return [a, round(tally[a][0], 4), (hot + rest)[:max(4, len(hot))], gain(hot[0]) if hot else 0, len(hot)]
            arts.append([weeks[k], [row(a) for a in topa]])
    return frames


# Chart points in the last two months that make a song a major hit of the moment for the artist race's music:
# a few weeks in the top 5
HOT = 500
ITUNES_POP = {}


def main():
    data = json.load(open('data.json'))
    hist = {}
    if os.path.exists('itunes_history.json'):
        h = json.load(open('itunes_history.json'))
        hist = {sid: list(zip(h['dates'], v)) for sid, v in h['plays'].items()}
    runs = json.load(open('runs.json'))
    songs = {s['id']: s for s in data['songs']}
    acts = {a['name']: a['id'] for a in data['artists']}
    info = json.load(open('artist_info.json'))
    spw = json.load(open('spotify_weekly.json'))
    global ITUNES_POP
    ITUNES_POP = json.load(open('itunes_pop.json')) if os.path.exists('itunes_pop.json') else {}
    wp = json.load(open('week_plays.json'))
    last = runs['willboard']['weeks'][-1]
    # The last finished year: the current one only after its final chart week
    year = int(last[:4]) - (0 if last[5:] >= '12-25' else 1)
    cut = f'{year + 1}-01-01'
    out = {'through': year}
    per_song = {}  # alltime_songs.json: {chart: {weeks: [frame week...], songs: {songId: [first frame, score x 10000...]}}}
    # "willboard_post" is the Hot 20 without the transitional era (Will 2026-11-30): it starts with the
    # Pop 10's first week, and songs that debuted before then are left out
    era_end = runs['pop']['weeks'][0]
    for name, key, start in (('willboard', 'willboard', ''), ('willboard_post', 'willboard', era_end), ('pop', 'pop', '')):
        c = runs[key]
        first = c['weeks'][0]
        last_before = max(w for w in c['weeks'] if w < cut)
        stats, held = {}, []
        for sid, r in c['runs'].items():
            pos = [(c['weeks'][r[0] + j], p) for j, p in enumerate(r[1:]) if p]
            s = songs.get(sid)
            if not s or not pos or pos[0][0] >= cut or pos[0][0] < start:
                continue
            if pos[0][0] == first and min(p for _, p in pos) > 10:
                continue
            # Songs on the year's last chart below the top 10 (Hot 20) or top 5 (Pop 10) were still building,
            # like Choosin' Texas: they wait for the next year's update (Will 2026-12-10)
            turn = dict(pos).get(last_before)
            if turn and turn > (10 if key == 'willboard' else 5):
                held.append(sid)
                continue
            # Hybrid (Will 2026-12-10): songs that debuted by the last full year count every chart week to date;
            # songs that debut after it join once their year is over. "later" now marks a song still on the chart
            before = pos
            stats[sid] = {'pts': sum(points(p) for _, p in before), 'peak': min(p for _, p in before),
                          'wks1': sum(p == 1 for _, p in before), 'wc': len(before), 'later': pos[-1][0] == c['weeks'][-1], 'lastw': pos[-1][0]}
        print(name, 'held for next year:', [songs[x]['name'] for x in held])
        if key == 'willboard':
            # Plays are every play to date, also for songs still charting past the cut (Will 2026-12-10)
            for sid, x in stats.items():
                x.setdefault('plays', songs[sid].get('itunesPlays') or 0)
            tp = max(x['pts'] for x in stats.values()) or 1
            tl = max(x['plays'] for x in stats.values()) or 1
            score = lambda x: x['pts'] / tp + x['plays'] / tl
            for x in stats.values():
                x['share'] = [round(x['pts'] / tp, 4), round(x['plays'] / tl, 4)]
        else:
            # Every Spotify play to date (Will 2026-12-10: We Can't Be Friends should show its true 505, not the
            # 429 it had at the end of the last full year). Each song's list is [k, plays in week k, week k+1, ...]
            sp_start = date.fromisoformat(spw['start'])
            for sid, x in stats.items():
                v = spw['songs'].get(sid) or [0]
                x['plays'] = sum(v[1:])
                x['w'] = pop_weight(songs[sid]['debutDate'])
                # Chart-run plays: every Spotify week up to the song's last chart week (as the race counts them);
                # the rest are post-chart plays (Will 2026-12-12)
                j = (date.fromisoformat(x['lastw']) - sp_start).days // 7
                x['run'] = sum(v[1:max(1, j - v[0] + 2)]) if j >= v[0] and not x['later'] else (0 if j < v[0] else x['plays'])
                x['post'] = x['plays'] - x['run']
                it = ITUNES_POP.get(sid)
                if it and it[0]:
                    x['plays'] += it[0]
                    x['post'] += it[0]
                    x['itunes'] = it[0]
            tp = max(x['pts'] for x in stats.values()) or 1
            tl = max(x['run'] for x in stats.values() if x['w'] < 1) or 1
            tq = max(x['post'] for x in stats.values()) or 1
            yt = lambda x: x['w'] == 1
            score = lambda x: (1 - POST_W) * ((YT_W * x['pts'] / tp + (1 - YT_W) * x['post'] / tq) if yt(x) else
                                              (x['w'] * x['pts'] / tp + (1 - x['w']) * x['run'] / tl)) + POST_W * x['post'] / tq
            # share: [points, chart-run plays (YouTube Era: the post-chart stand-in), points' part of the chart run,
            #         post-chart plays, post-chart part of the score, 1 when plays are a stand-in, iTunes plays added]
            for x in stats.values():
                x['share'] = [round(x['pts'] / tp, 4), (round(x['post'] / tq, 4) if YT_W < 1 else None) if yt(x) else round(x['run'] / tl, 4),
                              YT_W if yt(x) else x['w'], round(x['post'] / tq, 4), POST_W, 1 if yt(x) and YT_W < 1 else 0, x.get('itunes', 0)]
        full = sorted(stats.items(), key=lambda kv: -score(kv[1]))
        ranked = full[:TOP]
        out[name] = {'songs': [{'rank': i + 1, 'songId': sid, 'name': songs[sid]['name'], 'artistName': songs[sid]['artistName'],
                               'debut': songs[sid]['debutDate'], 'peak': x['peak'], 'wks1': x['wks1'], 'wc': x['wc'], 'points': x['pts'],
                               'plays': x['plays'], 'share': x['share']}
                              for i, (sid, x) in enumerate(ranked)],
                    # Every ranked song, for the facts under the chart: [songId, debut year, peak, points, plays, score, ongoing]
                    'pool': [[sid, int(songs[sid]['debutDate'][:4]), x['peak'], x['pts'], x.get('plays'), round(score(x), 4), 1 if x['later'] else 0] for sid, x in full]}
        out[name]['held'] = held  # waiting for next year's update (shown as TBD)
        if name in ('willboard', 'pop'):
            if key == 'willboard':
                global RUN_SHARE
                wpw = wp['willboard']
                shares = []
                for sid, x in stats.items():
                    tots = [wpw[w][sid][1] for w in sorted(wpw) if w < cut and sid in wpw[w] and wpw[w][sid][1]]
                    if tots and not x['later'] and x['plays'] > 0 and songs[sid]['debutDate'] >= '2015-01-01':
                        shares.append(min(1, tots[-1] / x['plays']))
                if shares:
                    RUN_SHARE = sorted(shares)[len(shares) // 2]
                print('chart-run share of plays (median):', round(RUN_SHARE, 3), len(shares))
            arts = []
            cred = {sid: credit_parts(songs[sid]['artistName'], acts) for sid in stats}
            every = {}
            out[name]['race'] = race(name, key, runs, songs, list(stats), wp.get(key, {}), spw, cut, {s: x['plays'] for s, x in stats.items()}, hist, cred, arts, every)
            per_song[name] = {'weeks': [f[0] for f in out[name]['race']], 'songs': every}
            out[name]['artistRace'] = arts
        # All-Time Top Artists: [name, artistId, score, songs, #1 songs, weeks at #1, top 10s, top song, kind]
        # kind: "f" or "m" for a woman or man, "g" for a duo or group, "" when unknown
        tally = {}
        for sid, x in full:
            whole = score(x)
            feat = (x['pts'] / tp / 2 + x['plays'] / tl) if key != 'pop' else score(x) - (1 - POST_W) * min(x['w'], YT_W) * x['pts'] / tp / 2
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
    json.dump(per_song, open('alltime_songs.json', 'w'), separators=(',', ':'))
    for key in ('willboard', 'willboard_post', 'pop'):
        print(key, [r['name'] for r in out[key]['songs'][:5]])
        print('  artists', [a[0] for a in out[key]['artists'][:8]], len(out[key]['artists']))
        for k in 'fmg':
            print('  ', k, [a[0] for a in out[key]['artists'] if a[8] == k][:5])
        print('   unknown', [a[0] for a in out[key]['artists'][:150] if not a[8]])
    print('through', year)


if __name__ == '__main__':
    main()
