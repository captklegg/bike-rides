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

# --- Commute analysis: edit HOME and WORK to your own places (latitude, longitude) ---
HOME, WORK = (-43.4835, 172.6125), (-43.540, 172.6425)
NEAR_HOME, NEAR_WORK = 700, 1300   # metres: how close a ride must start/end to count
import time, calendar

def timed(p):
    with opener(p)(p, 'rt', errors='ignore') as f: t = f.read()
    out = []
    for a, b, body in re.findall(r'<trkpt lat="([-\d.]+)" lon="([-\d.]+)"[^>]*>(.*?)</trkpt>', t, re.S):
        m = re.search(r'<time>([^<]+)</time>', body)
        if m and (float(a), float(b)) != (0.0, 0.0):
            out.append((float(a), float(b), calendar.timegm(time.strptime(m.group(1)[:19], '%Y-%m-%dT%H:%M:%S'))))
    return out

def analyse(p):
    km = stopped = breaks = 0; stops = []; run = None
    for a, b in list(zip(p, p[1:])) + [(p[-1], p[-1])]:     # last pair closes any open stop
        dt_ = b[2] - a[2]
        if dt_ > 0: km += hav(a, b)
        if dt_ > 0 and hav(a, b) / dt_ < 1.1:                 # under about 4 km/h counts as stopped
            run = run or [a[0], a[1], 0]; run[2] += dt_
        elif run:
            if run[2] > 120: breaks += run[2]                 # a long pause (a shop, a chat) is not a traffic stop
            else:
                stopped += run[2]
                if run[2] >= 5: stops.append(run)
            run = None
    stops = [[round(s[0], 5), round(s[1], 5), s[2]] for s in stops
             if hav(s, p[0]) >= TRIM and hav(s, p[-1]) >= TRIM]
    k = [p[0]]
    for q in p[1:]:
        if hav(k[-1], q) >= 40: k.append(q)
    if k[-1] != p[-1]: k.append(p[-1])
    sp = [0] + [hav(a, b) / max(b[2] - a[2], 1) * 3.6 for a, b in zip(k, k[1:])]
    sp[0] = sp[1] if len(sp) > 1 else 0
    cum = [0.0]
    for a, b in zip(k, k[1:]): cum.append(cum[-1] + hav(a, b))
    pts = [[round(a[0], 5), round(a[1], 5), round(v, 1)] for a, v, c in zip(k, sp, cum)
           if c >= TRIM and cum[-1] - c >= TRIM]
    total = p[-1][2] - p[0][2] - breaks
    return dict(km=round(km/1000, 2), total=total, stopped=stopped, breaks=breaks, stops=stops, pts=pts,
                avg=round(km/total*3.6, 1) if total else 0)

commute = []
for r in rows[1:]:
    if r[ix('Activity Type')] not in ('Ride', 'E-Bike Ride') or not r[ix('Filename')]: continue
    fn = os.path.join(root, r[ix('Filename')])
    if not (os.path.exists(fn) and re.search(r'\.gpx(\.gz)?$', fn)): continue
    p = timed(fn)
    if len(p) < 10: continue
    a, b = p[0], p[-1]
    if hav(a, HOME) < NEAR_HOME and hav(b, WORK) < NEAR_WORK: d = 'to'
    elif hav(a, WORK) < NEAR_WORK and hav(b, HOME) < NEAR_HOME: d = 'from'
    else: continue
    date = dt.datetime.strptime(r[ix('Activity Date')], '%b %d, %Y, %I:%M:%S %p').strftime('%Y-%m-%dT%H:%M:%SZ')
    res = analyse(p)
    if res['avg'] > 32:                                       # faster than an e-bike can legally go: probably not recorded on the bike
        print('Skipping commute ride (average over 32 km/h):', r[ix('Activity Name')]); continue
    commute.append(dict(id=r[ix('Activity ID')], name=r[ix('Activity Name')], date=date, dir=d, **res))
commute.sort(key=lambda c: c['date'])

# --- Group rides that followed the same streets into routes (A is the one you rode most) ---
def dense(pts, step=25):
    out = [tuple(pts[0][:2])]
    for a, b in zip(pts, pts[1:]):
        d = hav(a, b); n = int(d // step) if d <= 1000 else 0       # a gap over 1 km is not filled in
        out += [(a[0] + (b[0]-a[0])*i/(n+1), a[1] + (b[1]-a[1])*i/(n+1)) for i in range(1, n + 1)]
        out.append(tuple(b[:2]))
    return out

def off_route(A, B):                                                 # share of A more than 60 m from B
    return sum(min(hav(a, b) for b in B) > 60 for a in A) / len(A)

for d in ('to', 'from'):
    cs = [c for c in commute if c['dir'] == d]
    dn = [dense(c['pts']) for c in cs]
    grp = list(range(len(cs)))
    for i in range(len(cs)):
        for j in range(i):
            if max(off_route(dn[i], dn[j]), off_route(dn[j], dn[i])) <= 0.35:
                old, new = grp[i], grp[j]
                grp = [new if g == old else g for g in grp]
    order = sorted(set(grp), key=lambda g: -grp.count(g))
    for c, g in zip(cs, grp): c['route'] = chr(65 + order.index(g))
with open(os.path.join(here, 'data', 'commute.json'), 'w') as f: json.dump(commute, f, separators=(',', ':'))
print(f'{len(rides)} rides, {len(tracks)} with GPS tracks, {len(commute)} commute rides -> data/')
