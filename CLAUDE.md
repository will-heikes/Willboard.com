# Willboard.com

This is the public Willboard site, a static GitHub Pages site built from `index.html` plus JSON data files.

- **Writing:** before writing or editing any recap (recaps.json), Chart Beat article (articles.json), awards piece or Pop Week piece, read and follow [docs/style-guide.md](docs/style-guide.md).
- Never show chart points outside the About page.
- **GitHub Actions do the rebuilds:** after a week load or iTunes sync lands on main, `.github/workflows/rebuild.yml` runs `tools/rebuild_after_week.py` (fill weekly plays, current-year year_tops.json, All-Time) and commits the result. Don't run those by hand in "run both". It also pulls the daily Pop 10 Spotify plays (spotify_weekly.json) from the willboardSpotify repo each morning. `site-check.yml` runs `tools/check_site.py` on every PR; run it locally before opening one. Nothing in Actions may call a paid API.
