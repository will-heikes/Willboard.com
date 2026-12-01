#!/usr/bin/env python3
"""Fill the weeks in week_plays.json where a song was on the chart but has no plays, between weeks that do.

    python3 tools/fill_week_plays.py

Run from the repo folder after build_week_plays.py (which rebuilds week_plays.json without these), and
after each week load. Will asked for this 2026-12-01: some weeks had no plays between weeks that did.
  - Hot 20: running totals. A gap's plays are the song's total after the gap minus its total before,
    split evenly over the gap weeks (the first weeks take any remainder). A song with no total before the
    gap (it debuted inside it) is left blank.
  - Pop 10: Will's Spotify history (spotify_weekly.json) has every week, so any blank week since his pop counts
    began (Jan 2018) takes the song's Spotify plays for that chart week: gaps and the latest weeks before the
    archive catches up. Nothing in the history that week stays blank.
A song's debut week stays blank on both charts: Will wants no plays shown for a first week (2026-12-01).
Hot 20 debut weeks and weeks after a song's last known total aren't filled: there's nothing on both sides.
Filled entries are listed under "filled" ({chart: {week: [songId, ...]}}) so they can be told apart.
"""
import json
from collections import defaultdict
from datetime import date


def chart_weeks(runs, key):
    c, out = runs[key], defaultdict(list)
    for sid, r in c['runs'].items():
        for j, p in enumerate(r[1:]):
            if p:
                out[c['weeks'][r[0] + j]].append(sid)
    return c['weeks'], out


def main():
    data = json.load(open('data.json'))
    runs = json.load(open('runs.json'))
    wp = json.load(open('week_plays.json'))
    spw = json.load(open('spotify_weekly.json'))
    sp_start = date.fromisoformat(spw['start'])
    # Start over so a rerun doesn't treat last run's estimates as Will's numbers
    for key, weeks in wp.pop('filled', {}).items():
        for w, sids in weeks.items():
            for sid in sids:
                wp[key].get(w, {}).pop(sid, None)
            if w in wp[key] and not wp[key][w]:
                del wp[key][w]
    filled = {}
    first_pop = min(wp['pop'])
    for key in ('willboard', 'pop'):
        weeks, on = chart_weeks(runs, key)
        totals = {(w['week'], e['songId']): e.get('plays') for w in data[key] for e in w['entries']}
        # Each song's weekly plays and running total, as the site reads them
        wk, tot, prev = {}, {}, {}
        for w in weeks:
            got, now = wp[key].get(w, {}), {}
            for sid in on[w]:
                v, t = got.get(sid), totals.get((w, sid))
                if key == 'willboard':
                    if t is None and v and len(v) > 1:
                        t = v[1]
                    k = v[0] if v else None
                else:
                    k = v
                if k is None and t is not None and prev.get(sid) is not None:
                    k = t - prev[sid]
                wk[w, sid], tot[w, sid], now[sid] = k, t, t
            prev = now
        song_weeks = defaultdict(list)
        for w in weeks:
            for sid in on[w]:
                song_weeks[sid].append(w)
        out = filled[key] = defaultdict(list)
        for sid, ws in song_weeks.items():
            i = 0
            while i < len(ws):
                if wk[ws[i], sid] is not None:
                    i += 1
                    continue
                j = i
                while j < len(ws) and wk[ws[j], sid] is None:
                    j += 1
                gap = ws[i:j]
                # The Hot 20 needs a running total before the gap and after it (which can be inside the gap: a week
                # with a total but no weekly count). Pop takes any blank week since Will's pop counts began, debut
                # weeks and the latest weeks too, since the Spotify history counts every week
                if key == 'willboard' and i > 0 or key == 'pop' and ws[i] >= first_pop:
                    if key == 'willboard':
                        # The total before the gap and the first total after it (the week after may carry a
                        # total but no weekly count, because the week before it had none)
                        before = tot[ws[i - 1], sid]
                        k = next((n for n in range(i, len(ws)) if tot[ws[n], sid] is not None), None)
                        if before is not None and k is not None:
                            span = ws[i:k + 1] if wk[ws[k], sid] is None else ws[i:k]
                            after = tot[ws[k], sid] if wk[ws[k], sid] is None else tot[ws[k], sid] - wk[ws[k], sid]
                            n, left = divmod(max(0, after - before), len(span))
                            run = before
                            for m, w in enumerate(span):
                                v = n + (m < left)
                                run += v
                                wp[key].setdefault(w, {})[sid] = [v, run]
                                out[w].append(sid)
                    else:
                        v = spw['songs'].get(sid)
                        for w in gap:
                            if w == ws[0]:  # a debut week has no plays (Will, 2026-12-01)
                                continue
                            k = (date.fromisoformat(w) - sp_start).days // 7
                            if v and v[0] <= k < v[0] + len(v) - 1:
                                wp[key].setdefault(w, {})[sid] = v[1 + k - v[0]]
                                out[w].append(sid)
                i = j
        filled[key] = dict(sorted((w, sorted(s)) for w, s in out.items()))
        print(key, sum(len(s) for s in filled[key].values()), 'entries filled in', len(filled[key]), 'weeks')
    wp = {k: dict(sorted(v.items())) for k, v in wp.items()}
    wp['filled'] = filled
    json.dump(wp, open('week_plays.json', 'w'), ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main()
