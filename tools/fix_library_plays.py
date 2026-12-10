#!/usr/bin/env python3
"""Let Will's iTunes library count win over title-only play sources when it can be trusted.

    python3 tools/fix_library_plays.py

Run from the repo folder (build_data.py runs it too). Title-only sources (the CS Era Points plays export,
plays_history.tsv) can pick up another act's song of the same name: Ashley Cooke's "I Almost Do" took
plays from Taylor Swift's (Will, 2026-12-01). A Hot 20 song's library count (itunes_plays.tsv, matched by
title AND artist) replaces its itunesPlays when it is at least the highest running total on record for the
song (data.json and week_plays.json). A library count below that is left alone: Will's library lost some
counts (Champagne Night), so there the higher number is right.
"""
import csv
import json
import os

# Will confirmed the library count is right: the title-only number caught another act's song
# (Free: Haley Reinhart's, which never charted; Will 2026-12-10)
CONFIRMED = {('Free', 'Zac Brown Band')}


def fix(data):
    lib = {(r['song'], r['artist']): int(r['plays'])
           for r in csv.DictReader(open('itunes_plays.tsv', encoding='utf-8'), delimiter='\t')}
    known = {}
    for w in data['willboard']:
        for e in w['entries']:
            if e.get('plays') is not None:
                known[e['songId']] = max(known.get(e['songId'], 0), e['plays'])
    if os.path.exists('week_plays.json'):
        for v in json.load(open('week_plays.json'))['willboard'].values():
            for sid, x in v.items():
                if len(x) > 1 and x[1] is not None:
                    known[sid] = max(known.get(sid, 0), x[1])
    out = []
    for s in data['songs']:
        t = lib.get((s['name'], s['artistName']))
        trusted = (s['name'], s['artistName']) in CONFIRMED or (s['id'] in known and t and t >= known[s['id']])
        if s['chart'] == 'willboard' and t and s.get('itunesPlays') and s['itunesPlays'] > t and trusted:
            out.append(f"{s['name']} - {s['artistName']}: {s['itunesPlays']} -> {t}")
            s['itunesPlays'] = t
    return out


if __name__ == '__main__':
    data = json.load(open('data.json'))
    for line in fix(data):
        print(line)
    json.dump(data, open('data.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
