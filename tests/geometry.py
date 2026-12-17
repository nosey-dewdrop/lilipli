"""Run from any directory after cargo build --release."""
import json, math, subprocess
from pathlib import Path
cli = Path(__file__).resolve().parents[1]/'target/release/lilipli'
for cm in ('39','76','0','nan','70.1',''):
    p=subprocess.run([cli,cm],capture_output=True)
    assert p.returncode==2 and not p.stdout
last=None
for cm in range(40,76):
    d=json.loads(subprocess.check_output([cli,str(cm)]))
    mesh=d['cloth']
    cols=mesh['columns']
    y=sum(p[1] for p in mesh['vertices'][-cols:])/cols
    assert last is None or y<last,(cm,y,last)
    last=y
    assert all(math.isfinite(x) for v in mesh['vertices'] for x in v)
    assert all(abs(a-b)<.0001 for a,b in d['template']['lengths_m'])
    assert abs(d['template']['lengths_m'][0][0]*100-cm)<1e-6
    print(cm,y,d['simulation']['maxStrain'],flush=True)
