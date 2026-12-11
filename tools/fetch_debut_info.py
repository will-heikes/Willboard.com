#!/usr/bin/env python3
"""When each act's career started, for Chart Records' "Biggest debut singles" (Will 2026-12-11).

Run from the "Fetch artist photos" Action with "debuts" ticked (Wikidata and Deezer aren't reachable elsewhere):
    python3 tools/fetch_debut_info.py

For every act whose first song as lead artist came after its chart's first week, it records:
  - start: Wikidata's "work period (start)" (P2031) or, for groups, "inception" (P571), as YYYY or YYYY-MM-DD
  - first: the earliest release date Deezer lists for the act (any album, EP or single)
  - singles: the act's earliest Deezer singles, [title, date], oldest first
Writes debut_info.json. The site leaves out acts that had released music before the chart existed, and the
earlier singles help spot acts whose real debut single never charted (marked by hand in index.html REAL_DEBUT).
"""
import json
import re
import time
import urllib.parse
import urllib.request

UA = {'User-Agent': 'willboard-debut-info/1.0 (https://will-heikes.github.io/Willboard.com/)'}
SEARCH_AS = {'Shkodra Elektonike': 'Shkodra Elektronike', 'One Republic': 'OneRepublic', 'Kaitlyn Butts': 'Kaitlin Butts',
             'Ariana Grade': 'Ariana Grande', 'Justin Biever': 'Justin Bieber', 'Christina Aguliera': 'Christina Aguilera',
             'Love & Theft': 'Love and Theft', 'Nate Reuss': 'Nate Ruess', 'Illienum': 'Illenium'}


def get(url):
    for tries in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return json.load(r)
        except Exception:
            time.sleep(2 ** tries)
    return {}


def squash(s):
    return re.sub(r'[^a-z0-9]', '', (s or '').lower())


def wikidata(qid):
    e = get('https://www.wikidata.org/w/api.php?' + urllib.parse.urlencode(
        {'action': 'wbgetentities', 'ids': qid, 'props': 'claims', 'format': 'json'})).get('entities', {}).get(qid, {})
    out = []
    for prop in ('P2031', 'P571'):
        for c in e.get('claims', {}).get(prop, []):
            v = c['mainsnak'].get('datavalue', {}).get('value', {})
            if v.get('time') and v.get('precision', 0) >= 9:
                out.append(v['time'][1:5] if v['precision'] < 11 else v['time'][1:11])
    return min(out) if out else None


def deezer(name):
    q = SEARCH_AS.get(name, name)
    found = get('https://api.deezer.com/search/artist?' + urllib.parse.urlencode({'q': q, 'limit': 10})).get('data', [])
    same = [a for a in found if squash(a['name']) == squash(q)]
    if not same:
        return None
    art = max(same, key=lambda a: a.get('nb_fan', 0))
    rel, url = [], f"https://api.deezer.com/artist/{art['id']}/albums?limit=100"
    while url and len(rel) < 600:
        page = get(url)
        rel += [(a.get('title', ''), a.get('record_type', ''), a.get('release_date', '')) for a in page.get('data', [])]
        url = page.get('next')
        time.sleep(0.15)
    rel = [r for r in rel if r[2] and r[2] > '1900']
    if not rel:
        return None
    singles = sorted((r[2], r[0]) for r in rel if r[1] == 'single')[:6]
    return {'deezer': art['id'], 'first': min(r[2] for r in rel), 'singles': [[t, d] for d, t in singles]}


def main():
    data = json.load(open('data.json', encoding='utf-8'))
    info = json.load(open('artist_info.json', encoding='utf-8'))
    runs = json.load(open('runs.json', encoding='utf-8'))
    names = {a['name'] for a in data['artists']}

    def lead(credit):
        for part in re.split(r', | feat\.? | ft\.? | featuring | with ', credit or '', flags=re.I):
            part = part.strip()
            if part in names:
                return part
            bits = [b.strip() for b in re.split(r' & | x ', part, flags=re.I)]
            return bits[0] if len(bits) > 1 and all(b in names for b in bits) else part
        return None

    acts = set()
    for chart, key in (('willboard', 'willboard'), ('pop', 'pop')):
        first_week = runs.get(key, {}).get('weeks', [None])[0]
        seen = set()
        for s in sorted((s for s in data['songs'] if (s['chart'] == 'pop') == (chart == 'pop')), key=lambda s: s['debutDate']):
            a = lead(s['artistName'])
            if a and a not in seen:
                seen.add(a)
                if s['debutDate'] != first_week:
                    acts.add(a)
    out = {}
    for name in sorted(acts):
        row = {}
        wd = info.get(name, {}).get('wd')
        if wd:
            start = wikidata(wd)
            if start:
                row['start'] = start
        dz = deezer(name)
        if dz:
            row.update(dz)
        out[name] = row
        time.sleep(0.2)
    json.dump(out, open('debut_info.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(f'{len(out)} acts, {sum(1 for v in out.values() if v.get("start"))} with a Wikidata start, '
          f'{sum(1 for v in out.values() if v.get("first"))} on Deezer')


if __name__ == '__main__':
    main()
