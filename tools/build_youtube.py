#!/usr/bin/env python3
"""Build youtube_views.json: how many times Will watched each charted song on YouTube.

    python3 tools/build_youtube.py "<Takeout>/YouTube and YouTube Music/history/watch-history.html"

Run from the repo folder. The input is Will's Google Takeout watch history (HTML; a JSON export
works too). It goes to his Google Drive every month as takeout-*.zip in the root "Takeout" folder.

Will 2026-12-13: YouTube views are a stat of their own, shown on song pages and in Ask Willboard,
and kept out of every score, cert and chart. His history only starts in July 2016 and has a hole
from August 2017 to October 2019, and a "view" has no listen length, so the 30-second rule used for
Spotify can't apply.

Matching: a video title like "Artist - Song (Official Video)" is split on the dash, and the song
side must equal a charted song's title while the artist side (or the channel name, for
"Song" titles on an artist's own channel) holds one of the song's credited acts. Only the
per-song counts are kept: no titles, times or links from the history go into the repo.
"""
import difflib
import html
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime

# Acts that charted under one name and post under another
ALIAS = {'lady a': ['lady antebellum'], 'lady antebellum': ['lady a'], 'the chicks': ['dixie chicks'],
         'dixie chicks': ['the chicks'], 'one republic': ['onerepublic'], 'pnk': ['pink']}


def norm(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower().replace('&', 'and')
    s = re.sub(r"[’'`.!$]", '', s)
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


def clean(s):
    s = re.sub(r'\([^)]*\)|\[[^\]]*\]', '', s)
    s = re.sub(r'\b(official|music|lyrics?|video|audio|visualizer|hd|4k)\b', '', s, flags=re.I)
    return re.split(r' (?:feat|ft|featuring|with) ', norm(s))[0].strip()


def read_history(path):
    """Yield (iso time, title, channel) for every 'Watched' entry still on YouTube."""
    text = open(path, encoding='utf-8').read()
    if path.endswith('.json'):
        for o in json.loads(text):
            if o.get('title', '').startswith('Watched ') and o.get('titleUrl'):
                ch = (o.get('subtitles') or [{}])[0].get('name', '')
                yield o['time'][:19], o['title'][8:], ch
        return
    for cell in text.split('<div class="outer-cell')[1:]:
        m = re.search(r'content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1">(.*?)</div>', cell, re.S)
        if not m or not m.group(1).lstrip().startswith('Watched'):
            continue
        links = re.findall(r'<a href="[^"]*">(.*?)</a>', m.group(1))
        when = re.search(r'([A-Z][a-z]{2} \d{1,2}, \d{4}, \d{1,2}:\d{2}:\d{2}\s?[AP]M)', html.unescape(m.group(1)).replace(' ', ' '))
        if links and when:  # no link = a removed video
            ts = datetime.strptime(when.group(1), '%b %d, %Y, %I:%M:%S %p').isoformat()
            yield ts, html.unescape(links[0]), html.unescape(links[1]) if len(links) > 1 else ''


def main(path):
    songs = json.load(open('data.json'))['songs']
    by_title = {}
    for s in songs:
        k = norm(re.sub(r'\(.*?\)', '', s['name']))
        if len(k) >= 2:
            by_title.setdefault(k, []).append(s)
    acts = {}
    for s in songs:
        names = [norm(a) for a in re.split(r',| feat\.? | featuring | ft\.? | x | & | and | with ', s['artistName'], flags=re.I) if norm(a)]
        acts[s['id']] = names + [x for a in names for x in ALIAS.get(a, [])]

    def credited(sid, text):
        flat = text.replace(' ', '')
        for a in acts[sid]:
            if a.replace(' ', '') in flat:
                return True
            # small spelling slips in the chart data (Hobart/Hobert, Aguliera/Aguilera)
            words = text.split()
            n = len(a.split())
            if any(difflib.SequenceMatcher(None, a, ' '.join(words[i:i + n])).ratio() >= 0.88 for i in range(len(words) - n + 1)):
                return True
        return False

    views, first, last = Counter(), None, None
    for ts, title, chan in read_history(path):
        first, last = min(first or ts, ts), max(last or ts, ts)
        ch = norm(chan)
        parts = re.split(r'\s[-–—|]\s', title, maxsplit=1)
        hit = None
        if len(parts) == 2:
            # "Artist - Song" first; "Song - Artist" only when the artist is named in the title,
            # so "Sugarland - Stuck Like Glue" on Sugarland's channel isn't the song "Sugarland"
            for i, (who, what) in enumerate((parts, parts[::-1])):
                for s in by_title.get(clean(what), []):
                    if credited(s['id'], norm(who)) or (i == 0 and credited(s['id'], ch)):
                        hit = s
                        break
                if hit:
                    break
        else:
            for s in by_title.get(clean(title), []):
                if credited(s['id'], ch):
                    hit = s
                    break
        if hit:
            views[hit['id']] += 1
    out = {'start': first[:10], 'through': last[:10], 'gaps': [['2017-08', '2019-10']],
           'songs': dict(sorted(views.items(), key=lambda kv: -kv[1]))}
    json.dump(out, open('youtube_views.json', 'w'), separators=(',', ':'))
    print(f'{sum(views.values())} views of {len(views)} songs, {out["start"]} to {out["through"]}')


if __name__ == '__main__':
    main(sys.argv[1])
