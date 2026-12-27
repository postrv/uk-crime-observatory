"""Reproduce the public experimental suite offline, including its design locks."""
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def check(*args):
    subprocess.run([sys.executable,'-B',*args],check=True,cwd=ROOT)


if __name__ == "__main__":
    for path in ("", "/ties", "/dispersion", "/workload"):
        check('-m','unittest','discover','-s','stats/replay'+path)
    check('stats/replay/monthly_replay.py','--input','data/historical/validation_fresh.json',
          '--output','stats/replay/monthly_results.json','--check')
    for path in ('stats/replay/ties/ties.py','stats/replay/dispersion/dispersion.py',
                 'stats/replay/workload/workload.py','stats/replay/capacity.py',
                 'stats/spatial_benchmark.py','stats/temporal_benchmark.py','pipeline/vintages.py'):
        check(path,'--check')
    print('All eight public experiments reproduced.')
