"""Build data/rides.json and data/tracks.json from an unzipped Strava export.
Usage:  python build_data.py path/to/strava_export
Reads GPX, TCX and (if `pip install fitparse`) FIT files; .gz is fine."""
import csv, gzip, json, math, os, re, sys, datetime as dt

TRIM = 200   # metres removed from the start and end of every track (hides home/work). Set 0 to keep all.
STEP = 15    # keep a point only every ~15 m so the file stays small

root = sys.argv[1] if len(sys.argv) > 1 else '.'
here = os.path.dirname(os.path.abspath(__file__))

def hav(a, b):
    p = math.pi / 180
    x = math.sin((b[0]-a[0])*p/2)**2 + math.cos(a[0]*p)*math.cos(b[0]*p)*math.sin((b[1]-a[1])*p/2)**2
    return 12742000 * math.asin(math.sqrt(x))

def opener(p): return gzip.open if p.endswith('.gz') else open

def read_points(p):
    if re.search(r'\.fit(\.gz)?$', p):
        try: from fitparse import FitFile
        except ImportError: print('Skipping FIT file (pip install fitparse):', p); return []
        with opener(p)(p, 'rb') as f: ff = FitFile(f.read())
        k = 180 / 2**31
        return [(r['position_lat']*k, r['position_long']*k) for r in (m.get_values() for m in ff.get_messages('record'))
                if r.get('position_lat') is not None and r.get('position_long') is not None]
    with opener(p)(p, 'rt', errors='ignore') as f: t = f.read()
    pat = (r'<LatitudeDegrees>([-\d.]+)</LatitudeDegrees>\s*<LongitudeDegrees>([-\d.]+)</LongitudeDegrees>'
           if 'TrainingCenterDatabase' in t[:600] else r'<trkpt lat="([-\d.]+)" lon="([-\d.]+)"')
    return [(float(a), float(b)) for a, b in re.findall(pat, t)]

def clean(pts):
    pts = [p for p in pts if p != (0.0, 0.0)]          # some phones log 0,0 before the first GPS fix
    if not pts: return []
    keep = [pts[0]]
    for q in pts[1:]:
        if hav(keep[-1], q) >= STEP: keep.append(q)
    if keep[-1] != pts[-1]: keep.append(pts[-1])
    cum = [0.0]
    for a, b in zip(keep, keep[1:]): cum.append(cum[-1] + hav(a, b))
    keep = [p for p, c in zip(keep, cum) if c >= TRIM and cum[-1] - c >= TRIM]
    return [[round(a, 5), round(b, 5)] for a, b in keep] if len(keep) > 1 else []

def place(t):
    if not t: return 'No GPS track'
    la, lo = t[0]
    if 24 < la < 46 and 122 < lo < 146: return 'Japan'
    if -48 < la < -34 and 166 < lo < 179: return 'New Zealand'
    return 'Other'

with open(os.path.join(root, 'activities.csv'), newline='', encoding='utf-8') as f:
    rows = list(csv.reader(f))
h = rows[0]; ix = h.index                              # first match, because some column names repeat
rides, tracks = [], {}
for r in rows[1:]:
    if r[ix('Activity Type')] not in ('Ride', 'E-Bike Ride'): continue
    date = dt.datetime.strptime(r[ix('Activity Date')], '%b %d, %Y, %I:%M:%S %p').strftime('%Y-%m-%dT%H:%M:%SZ')
    num = lambda c: float(r[ix(c)] or 0)
    aid, fn = r[ix('Activity ID')], os.path.join(root, r[ix('Filename')]) if r[ix('Filename')] else ''
    t = clean(read_points(fn)) if fn and os.path.exists(fn) else []
    if t: tracks[aid] = t
    rides.append([date, r[ix('Activity Name')], round(num('Distance'), 2), int(num('Moving Time')),
                  round(num('Average Speed')*3.6, 1), round(num('Max Speed')*3.6, 1), round(num('Elevation Gain')),
                  r[ix('Activity Gear')] or 'Unknown', 1 if r[ix('Commute')] == 'true' else 0, aid, place(t)])
rides.sort()
os.makedirs(os.path.join(here, 'data'), exist_ok=True)
for name, obj in (('rides', rides), ('tracks', tracks)):
    with open(os.path.join(here, 'data', name + '.json'), 'w') as f: json.dump(obj, f, separators=(',', ':'))
print(f'{len(rides)} rides, {len(tracks)} with GPS tracks -> data/')
