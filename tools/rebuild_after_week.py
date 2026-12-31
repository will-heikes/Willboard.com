#!/usr/bin/env python3
"""Rebuild everything that follows from the chart data, after a week load or an iTunes sync.

    python3 tools/rebuild_after_week.py

Run from the repo folder. GitHub Actions runs it by itself (.github/workflows/rebuild.yml) whenever
data.json, runs.json, the iTunes files or spotify_weekly.json change on main, so "run both" no longer
has to (Will 2026-12-15). Plain Python, nothing paid. In order:
  1. tools/fill_week_plays.py: blank weekly plays filled (Hot 20 from running totals, Pop 10 from Spotify).
  2. year_tops.json for the current chart year only, until Will's year-end lists for it are in. Older years were built from Will's Top Songs
     workbooks, which aren't in the repo, so they're kept exactly as they are.
  3. tools/build_alltime.py: alltime.json and alltime_songs.json.
Each step runs even if the data hasn't changed; on unchanged data the files come out the same.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile


def run(*args):
    print('$', ' '.join(args), flush=True)
    subprocess.run([sys.executable, *args], check=True)


def current_year_tops():
    data = json.load(open('data.json', encoding='utf-8'))
    year = max(w[-1]['week'] for w in (data['willboard'], data['pop']) if w)[:4]
    # Once Will's own year-end lists are in (his Top Songs workbook), that year's tops were built from
    # the workbook and must not be rebuilt without it (2026, Will 2026-12-31)
    ye = json.load(open('yearend.json', encoding='utf-8'))
    if all(ye.get(c, {}).get(year, {}).get('source') == 'will' for c in ('willboard', 'pop')):
        print(f'year_tops: {year} comes from Will\'s workbook; left as is')
        return
    old = json.load(open('year_tops.json', encoding='utf-8'))
    backup = tempfile.mktemp(suffix='.json')
    shutil.copy('year_tops.json', backup)
    empty = tempfile.mkdtemp()  # no workbooks: the current year is never in one
    try:
        run('tools/build_year_tops.py', empty)
        new = json.load(open('year_tops.json', encoding='utf-8'))
    finally:
        shutil.copy(backup, 'year_tops.json')
        os.unlink(backup)
        os.rmdir(empty)
    if year not in new:
        print(f'year_tops: nothing built for {year}; left as is')
        return
    if old.get(year) == new[year]:
        print(f'year_tops: {year} unchanged')
        return
    old[year] = new[year]
    out = {y: old[y] for y in sorted(old)}
    json.dump(out, open('year_tops.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(f'year_tops: {year} updated')


def main():
    run('tools/fill_week_plays.py')
    current_year_tops()
    run('tools/build_alltime.py')


if __name__ == '__main__':
    main()
