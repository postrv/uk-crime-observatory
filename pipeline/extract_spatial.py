"""Prepare public Police.uk spatial benchmark panels. No raw coordinates in output."""
from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path
from zipfile import ZipFile

from ingest_police_uk_history import CAT_TO_SLUG, STREET_FILE_RE, haversine_km, sha256_streaming

HIST = Path(__file__).resolve().parents[1] / 'data' / 'historical'
AREAS = [
    ('Brighton centre', 'sussex', 'city', 50.824, -0.140, 2),
    ('Hull centre', 'humberside', 'city', 53.744, -0.341, 2),
    ('Mickleover, Derby', 'derbyshire', 'suburban', 52.904, -1.550, 2.5),
    ('Allt-yr-yn, Newport', 'gwent', 'suburban', 51.594, -3.018, 2.5),
    ('Keswick and nearby villages', 'cumbria', 'rural', 54.601, -3.136, 14),
    ('Louth and nearby villages', 'lincolnshire', 'rural', 53.366, -0.002, 14),
]
CATEGORIES = ('burglary', 'vehicle-crime')


def neighbours(points):
    """Distance-ordered IDs in three disjoint annuli. Equal distances use first appearance."""
    graph = []
    for a, b in points:
        groups = [[], [], []]
        for (c, d), i in points.items():
            if (a == c and b == d) or abs(a-c) > .45/110:
                continue
            km = haversine_km(a, b, c, d)
            if km <= .45:
                groups[0 if km <= .15 else 1 if km <= .4 else 2].append((km, i))
        graph.append([[i for _, i in sorted(ring)] for ring in groups])
    return graph


def prepare(archive):
    ref = json.loads((HIST / 'historical_manifest.json').read_text())['police_uk_archives']['archive_2026_10']
    if archive.stat().st_size != ref['size_bytes'] or sha256_streaming(archive) != ref['sha256']:
        raise ValueError('Expected the pinned October 2026 archive')
    cover = json.loads((HIST / 'police_uk_monthly_coverage_2017_2026.json').read_text())
    months = json.loads((HIST / 'validation_street_backgrounds.json').read_text())['window_months']
    partial = {(w['force_id'], w['month']) for w in cover['partial_upload_warnings']}
    panels = []
    with ZipFile(archive) as z:
        members = {m.groups(): n for n in z.namelist() if (m := STREET_FILE_RE.match(n))}
        for label, force, setting, lat, lon, radius in AREAS:
            coords = {k: {} for k in CATEGORIES}
            rows = {k: [] for k in CATEGORIES}
            for month in months:
                if (force, month) in partial:
                    raise ValueError(f'Incomplete release for {force} in {month}')
                for cat in CATEGORIES:
                    rows[cat].append([])
                with z.open(members[month, force]) as source:
                    reader = csv.reader(io.TextIOWrapper(source, encoding='utf-8-sig', newline=''))
                    h = next(reader)
                    ct, x, y, date = (h.index(k) for k in ('Crime type','Longitude','Latitude','Month'))
                    n = 0
                    for r in reader:
                        n += 1
                        if r[date] != month:
                            raise ValueError(f'Month mismatch in {force} {month}')
                        cat = CAT_TO_SLUG[r[ct]]
                        if cat not in coords or not r[x] or not r[y]:
                            continue
                        a, b = float(r[y]), float(r[x])
                        if abs(a-lat) > radius/110 or haversine_km(a,b,lat,lon) > radius:
                            continue
                        points = coords[cat]
                        rows[cat][-1].append(points.setdefault((a,b), len(points)))
                    if n != cover['forces'][force]['monthly_totals'][month]:
                        raise ValueError(f'Provider count mismatch in {force} {month}')
            for cat in CATEGORIES:
                panels.append(dict(label=label, force=force, setting=setting, radius_km=radius,
                                   category=cat, rings=neighbours(coords[cat]), counts_by_month=rows[cat]))
                print(label, cat, len(coords[cat]), sum(map(len,rows[cat])),flush=True)
    return dict(schema='spatial-1', source=ref['url'], archive_sha256=ref['sha256'],
                licence='Open Government Licence v3.0', months=months,
                ring_limits_m=[150,400,450], panels=panels)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('archive', type=Path)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    path = HIST / 'validation_spatial.json'
    content = (json.dumps(prepare(args.archive), separators=(',', ':'))+'\n').encode()
    if args.check:
        if content != path.read_bytes():
            raise SystemExit('Spatial archive replay differed')
    else:
        path.write_bytes(content)
