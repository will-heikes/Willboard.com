#!/usr/bin/env python3
"""Safety checks for the site, run by GitHub Actions on every pull request and every push to main.

    python3 tools/check_site.py

Run from the repo folder. Free and offline: plain Python (and Node, if it's installed, to check the
page's JavaScript). Nothing here calls any paid service (Will 2026-12-15).
Errors (the check fails, so a pull request shows a red X before anything goes live):
  - a .json file that doesn't parse
  - a syntax error in the JavaScript inside index.html
  - data.json out of step with itself: a repeated id, a song whose artist is missing, a chart entry
    for a song that isn't there, two songs at one position, chart weeks out of order
  - a link in the data or articles ("#/artist/art_12", "#/song/song_5", "#/hot20/2016-10-27") to a page,
    act, song or week that doesn't exist
  - an article or recap without its id, date or headline, two articles with one id, or a recap for a
    week that isn't on the chart
  - "No. 1" in an article or recap: the style is always "#1" (Will 2026-11-06)
Warnings (shown, but don't fail):
  - [[Name]] in an article or recap that isn't a charted act, so it shows as plain text, not a link
  - charted acts with no photo in images/artists/
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date

errors, warnings = [], []

# Pages the site's router knows (route() in index.html)
PAGES = {'', 'hot20', 'pop10', 'year-end', 'summer', 'songs-of-summer', 'awards', 'artists', 'artist', 'albums',
         'album', 'songs', 'song', 'story', 'beat', 'recap', 'ask', 'about', 'news', 'number-ones', 'records',
         'videos', 'swizzle', 'taylor-swift-rankings'}
LINK = re.compile(r'#/([a-z0-9-]*)(?:/([^"\'<>\s)\\?#/]*))?(?:/([^"\'<>\s)\\?#/]*))?')


def slugify(n):
    """The site's slugify(), for photo file names."""
    return re.sub(r'^-|-$', '', re.sub(r'[^a-z0-9]+', '-', re.sub(r"['’]", '', n.lower())))


def load_all_json():
    out = {}
    paths = sorted(glob.glob('*.json') + glob.glob('images/**/*.json', recursive=True))
    for p in paths:
        try:
            out[p] = json.load(open(p, encoding='utf-8'))
        except Exception as e:  # noqa: BLE001 - any parse failure is the error we report
            errors.append(f'{p}: not valid JSON ({e})')
    return out


def check_scripts():
    node = shutil.which('node')
    if not node:
        warnings.append('Node not installed here, so the JavaScript in index.html was not checked')
        return
    html = open('index.html', encoding='utf-8').read()
    for i, m in enumerate(re.finditer(r'<script(?![^>]*\bsrc=)([^>]*)>(.*?)</script>', html, re.S)):
        attrs, code = m.group(1), m.group(2)
        if 'json' in attrs or not code.strip():
            continue
        line = html.count('\n', 0, m.start(2)) + 1
        with tempfile.NamedTemporaryFile('w', suffix='.mjs' if 'module' in attrs else '.js', delete=False,
                                         encoding='utf-8') as f:
            f.write(code)
        r = subprocess.run([node, '--check', f.name], capture_output=True, text=True)
        os.unlink(f.name)
        if r.returncode:
            msg = (r.stderr.strip().splitlines() or ['syntax error'])
            where = next((x for x in msg if re.search(r':\d+$', x)), '')
            n = re.search(r':(\d+)$', where)
            at = f' near line {line + int(n.group(1)) - 1}' if n else ''
            errors.append(f'index.html: JavaScript error in script block {i + 1}{at}: '
                          f'{next((x for x in msg if "Error" in x), msg[-1])}')


def check_data(data, runs):
    songs, artists = data.get('songs', []), data.get('artists', [])
    for kind, rows in (('song', songs), ('artist', artists)):
        seen = set()
        for r in rows:
            if r.get('id') in seen:
                errors.append(f'data.json: {kind} id {r.get("id")} is used twice')
            seen.add(r.get('id'))
    song_ids = {s['id'] for s in songs}
    artist_ids = {a['id'] for a in artists}
    for s in songs:
        if s.get('artistId') and s['artistId'] not in artist_ids:
            errors.append(f'data.json: {s["id"]} ({s.get("name")}) has artist {s["artistId"]}, which is missing')
    weeks = {}
    for key in ('willboard', 'pop'):
        prev = ''
        weeks[key] = set()
        for w in data.get(key, []):
            wk = w.get('week', '')
            if wk <= prev:
                errors.append(f'data.json: {key} week {wk} comes after {prev}; weeks must be in order')
            prev = wk
            weeks[key].add(wk)
            pos = {}
            for e in w.get('entries', []):
                if e.get('songId') not in song_ids:
                    errors.append(f'data.json: {key} {wk} lists {e.get("songId")}, which is not a song')
                if e.get('position') in pos:
                    errors.append(f'data.json: {key} {wk} has two songs at #{e.get("position")}')
                pos[e.get('position')] = e.get('songId')
    meta = data.get('meta', {})
    for key, mk in (('willboard', 'wbLastWeek'), ('pop', 'popLastWeek')):
        last = data[key][-1]['week'] if data.get(key) else None
        if mk in meta and meta[mk] != last:
            errors.append(f'data.json: meta.{mk} is {meta[mk]} but the last {key} week is {last}')
    if runs:
        for key in ('willboard', 'pop'):
            rw = runs.get(key, {}).get('weeks', [])
            if rw and data.get(key) and rw[-1] != data[key][-1]['week']:
                errors.append(f'runs.json: last {key} week is {rw[-1]} but data.json has {data[key][-1]["week"]}'
                              ' (was add_week.py run?)')
    return song_ids, artist_ids, weeks


def check_links(files, song_ids, artist_ids):
    """Every "#/page/arg" written in the data files points somewhere real."""
    bad = {}
    for path, obj in files.items():
        if path.startswith('images/'):
            continue
        text = json.dumps(obj, ensure_ascii=False)
        for m in LINK.finditer(text):
            page, arg = m.group(1), m.group(2) or ''
            problem = None
            if page not in PAGES:
                problem = f'unknown page "#/{page}"'
            elif page == 'artist' and arg and arg not in artist_ids:
                problem = f'no act {arg}'
            elif page == 'song' and arg and arg not in song_ids:
                problem = f'no song {arg}'
            elif page in ('hot20', 'pop10') and arg:
                try:
                    date.fromisoformat(arg)
                except ValueError:
                    problem = f'"{arg}" is not a date'
            if problem:
                bad.setdefault((path, problem), m.group(0))
    for (path, problem), link in sorted(bad.items()):
        errors.append(f'{path}: link {link}: {problem}')


def check_writing(files, artists, weeks):
    names = {a['name'] for a in artists} | {'Dixie Chicks'}  # ACT_ALIAS in index.html
    arts = files.get('articles.json') or []
    seen = set()
    for a in arts:
        aid = a.get('id')
        for k in ('id', 'date', 'headline'):
            if not a.get(k):
                errors.append(f'articles.json: article {aid or a.get("headline", "?")!r} has no {k}')
        if aid in seen:
            errors.append(f'articles.json: id {aid} is used twice')
        seen.add(aid)
        if a.get('date'):
            try:
                date.fromisoformat(a['date'])
            except ValueError:
                errors.append(f'articles.json: {aid} date {a["date"]!r} is not YYYY-MM-DD')
    all_weeks = weeks['willboard'] | weeks['pop']
    for r in files.get('recaps.json') or []:
        if not r.get('headline') or not r.get('body'):
            errors.append(f'recaps.json: recap {r.get("week")} has no headline or body')
        if r.get('week') not in all_weeks:
            errors.append(f'recaps.json: recap week {r.get("week")} is not a chart week')
    for path in ('articles.json', 'recaps.json'):
        text = json.dumps(files.get(path) or [], ensure_ascii=False)
        for m in re.finditer(r'.{0,30}\bNo\. ?1\b.{0,30}', text):
            errors.append(f'{path}: "No. 1" should be "#1": …{m.group(0)}…')
        missing = sorted({n for n in re.findall(r'\[\[([^\]]+)\]\]', text) if n not in names})
        if missing:
            warnings.append(f'{path}: not charted acts, so shown without a link: {", ".join(missing)}')


def check_photos(data):
    have = {os.path.splitext(f)[0] for f in os.listdir('images/artists')} if os.path.isdir('images/artists') else set()
    credited = {s.get('artistId') for s in data.get('songs', [])}
    acts = {n.strip() for a in data.get('artists', []) if a['id'] in credited for n in a['name'].split(', ')}
    missing = sorted(n for n in acts if n and slugify(n) not in have)
    if missing:
        warnings.append(f'{len(missing)} charted acts have no photo: {", ".join(missing[:25])}'
                        + (' …' if len(missing) > 25 else ''))


def main():
    files = load_all_json()
    check_scripts()
    data = files.get('data.json')
    if data:
        song_ids, artist_ids, weeks = check_data(data, files.get('runs.json'))
        check_links(files, song_ids, artist_ids)
        check_writing(files, data.get('artists', []), weeks)
        check_photos(data)
    elif 'data.json' not in files:
        errors.append('data.json is missing')
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    lines = [f'### Site check: {"❌ " + str(len(errors)) + " problem(s)" if errors else "✅ all good"}', '']
    lines += [f'- ❌ {e}' for e in errors] + [f'- ⚠️ {w}' for w in warnings]
    if summary:
        open(summary, 'a', encoding='utf-8').write('\n'.join(lines) + '\n')
    gh = os.environ.get('GITHUB_ACTIONS')
    for e in errors:
        print(f'::error::{e}' if gh else f'ERROR: {e}')
    for w in warnings:
        print(f'::warning::{w}' if gh else f'warning: {w}')
    print(f'{len(files)} JSON files checked: {len(errors)} error(s), {len(warnings)} warning(s)')
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
