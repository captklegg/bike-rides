# Ride dashboard

Stats, charts and a route map for rides exported from Strava. Everything runs in the browser from `data/rides.json` and `data/tracks.json`.

## Update the data
1. Strava, Settings, My Account, Download or Delete Your Account, Request Your Archive. Unzip it.
2. Run `python build_data.py path/to/unzipped_export` (add `pip install fitparse` first if you have .fit.gz rides).
3. Commit the changed `data/` folder.

## Commute analysis
The commute section needs your home and work places. Edit `HOME` and `WORK` near the middle of `build_data.py` (latitude, longitude), then re-run the script. Rides that start at one and end at the other are compared and grouped into routes.

## Put it on GitHub
1. Create a repository and upload `index.html`, `build_data.py`, `README.md` and `data/`.
2. Settings, Pages, deploy from branch `main`, folder `/ (root)`.
3. Your page appears at `https://<username>.github.io/<repository>/`.

## View locally
Open a terminal in this folder, run `python -m http.server`, then visit http://localhost:8000. Double-clicking `index.html` will not load the data.

## Privacy
Free GitHub Pages needs a public repository, so anyone can read `data/`. Ride routes show where you live and work. `build_data.py` already trims 200 m from the start and end of every track (`TRIM`), but commute lines still show your regular route. To keep it private, skip Pages and view it locally, or use a private repository on a plan that supports private Pages.
