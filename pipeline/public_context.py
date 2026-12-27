"""Build force-wide, browser-searchable property crime groups from a dated public archive."""
import argparse
from collections import defaultdict, Counter
import csv
import gzip
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import zipfile
import vintage_capture as archive
from ingest_police_uk_history import extract_district

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site/data/context"
CATEGORIES = {"Burglary":"burglary", "Vehicle crime":"vehicle-crime", "Bicycle theft":"bicycle-theft",
              "Shoplifting":"shoplifting", "Theft from the person":"theft-from-the-person",
              "Other theft":"other-theft", "Criminal damage and arson":"criminal-damage-arson"}
PROVIDERS = json.loads((ROOT / "data/historical/police_uk_monthly_coverage_2017_2026.json").read_bytes())["forces"]

def encode(d):
    return json.dumps(d, separators=(",",":"), ensure_ascii=False).encode()

def process(z, month, slug):
    key = archive.member_name(month,slug)
    if key not in z.namelist():
        return None, []
    groups=defaultdict(list)
    total=excluded=0
    with z.open(key) as src:
        for j,row in enumerate(csv.DictReader(io.TextIOWrapper(src,encoding="utf-8-sig",newline="")),1):
            assert row["Month"]==month
            total+=1
            cat=CATEGORIES.get(row["Crime type"])
            if not cat:
                continue
            if not row["Latitude"] or not row["Longitude"] or not row["Location"]:
                excluded+=1
                continue
            dist=extract_district(row["LSOA name"])
            district=dist[1] if dist else "Area unspecified"
            if district=="The Vale of Glamorgan":
                district="Vale of Glamorgan"
            groups[district,cat,row["Location"]].append(j)
    rows=[[month,*k,v] for k,v in sorted(groups.items())]
    expected=PROVIDERS[slug]["monthly_totals"].get(month)
    if expected and expected!=total:
        raise ValueError(f"{key} changed since the reviewed extract")
    return dict(total=total, mapped=sum(len(x[-1]) for x in rows), omitted=excluded), rows

def build(last):
    with TemporaryDirectory() as temp:
        path=Path(temp)/"street.zip"
        with patch.object(archive,"inputs",return_value=PROVIDERS):
            meta=archive.download(last,path,n=6)
        if last=="2026-10":
            assert meta["etag"]=="7920de7bae748097cf4acfd5bca9c630-207"
        bundle=dict(archive=meta,licence="Contains public sector information licensed under the Open Government Licence v3.0",
                    categories=CATEGORIES,providers={})
        with zipfile.ZipFile(path) as z:
            for slug,provider in PROVIDERS.items():
                rows=[]
                coverage={}
                for month in archive.months(last,6):
                    coverage[month],chunk=process(z,month,slug)
                    rows.extend(chunk)
                entry=dict(name=provider["force_name"],coverage=coverage)
                if rows:
                    blob=gzip.compress(encode(rows),compresslevel=6,mtime=0)
                    (Path(temp)/(slug+".bin")).write_bytes(blob)
                    entry.update(size=len(blob),sha256=archive.sha(blob))
                bundle["providers"][slug]=entry
        OUT.mkdir(exist_ok=True)
        for slug in PROVIDERS:
            target=OUT/(slug+".bin")
            new=Path(temp)/target.name
            if new.exists():
                target.write_bytes(new.read_bytes())
            else:
                target.unlink(missing_ok=True)
        (OUT/"index.json").write_bytes(encode(bundle))

def verify():
    manifest=json.loads((OUT/"index.json").read_bytes())
    total=0
    assert set(manifest["providers"])==set(PROVIDERS)
    expected=set()
    for slug,entry in manifest["providers"].items():
        cov=entry["coverage"]
        assert list(cov)==archive.months(manifest["archive"]["month"],6)
        if "size" not in entry:
            assert not any(c and c["mapped"] for c in cov.values())
            continue
        expected.add(slug+".bin")
        blob=(OUT/(slug+".bin")).read_bytes()
        assert len(blob)==entry["size"] and archive.sha(blob)==entry["sha256"]
        used=defaultdict(set)
        for m,d,c,l,lines in json.loads(gzip.decompress(blob)):
            assert d and l and c in CATEGORIES.values() and lines and cov[m]
            assert min(lines)>0 and max(lines)<=cov[m]["total"] and not used[m].intersection(lines)
            used[m].update(lines)
            total+=len(lines)
        assert all(len(used[m])==(x or {}).get("mapped",0) for m,x in cov.items())
    assert expected=={f.name for f in OUT.glob("*.bin")}
    print("Verified",len(expected),"provider files and",total,"public rows")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh",metavar="YYYY-MM")
    args=parser.parse_args()
    if args.refresh:
        build(args.refresh)
    verify()
