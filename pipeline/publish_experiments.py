"""Package the allowlisted aggregate v0.5 experiments. Never traverse working folders."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT/'site/downloads'
INPUTS = {
    'monthly':'stats/replay/monthly_results.json',
    'ties':'stats/replay/ties/aggregate.json',
    'dispersion':'stats/replay/dispersion/aggregate.json',
    'workload':'stats/replay/workload/aggregate.json',
    'capacity':'stats/replay/capacity.json',
    'spatial':'results/spatial_benchmark.json',
    'temporal':'results/temporal_benchmark.json',
    'vintages':'results/vintages.json',
}
FORBIDDEN = {'incidents','streets','longitude','latitude','lat','lng','packet_id','series_id',
             'contact','email','postcode','address','reviewer','crosswalk','raw_rows'}


def metrics(x, path=()):
    """Write aggregate statistics in long format. Array indices are zero based."""
    if isinstance(x, dict):
        for key, value in sorted(x.items()):
            if key.lower() in FORBIDDEN:
                raise ValueError(f'Unexpected record field {key}')
            yield from metrics(value, (*path,key))
    elif isinstance(x,list):
        for i, value in enumerate(x):
            yield from metrics(value, (*path,str(i)))
    elif isinstance(x,(int,float)) and not isinstance(x,bool):
        yield path[0], '/'.join(path[1:]), x


def bundle():
    data = {key:json.loads((ROOT/name).read_bytes()) for key,name in INPUTS.items()}
    assert data['monthly']['planted']['series']==data['ties']['overall']['series']==1920
    assert data['monthly']['input_sha256']==data['dispersion']['input_sha256']==data['capacity']['source_sha256']
    assert data['monthly']['scorer_sha256']==data['ties']['monthly_engine']
    assert data['spatial']['overall']['series']==1440
    assert data['temporal']['overall']['evaluated']>0
    assert data['vintages']['releases_available']>0
    return data


def publish():
    data=bundle()
    obj={'schema_version':'0.5.0','experiments':data,'sources':INPUTS}
    payload=(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    records=list(metrics(data))
    (ROOT/'site/data/experiments.json').write_bytes(payload)
    source=DEST/'experiments.json'
    source.write_bytes(payload)
    sheet=DEST/'experiment_metrics.csv'
    with sheet.open('w',encoding='utf-8',newline='') as handle:
        w=csv.writer(handle)
        w.writerow(['experiment','path','value'])
        w.writerows(records)
    return [dict(url='/downloads/'+p.name,rows=n,source='site/data/experiments.json',
                 bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
            for p,n in [(source,len(INPUTS)),(sheet,len(records))]]


if __name__=='__main__':
    print(publish())
