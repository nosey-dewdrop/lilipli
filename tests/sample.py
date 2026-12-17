"""Generate reproducible geometric labels. No human measurements are collected."""
from pathlib import Path
import json, math, sys, subprocess, time, resource
engine=Path(__file__).resolve().parents[1]/'target/release/lilipli'
with open(sys.argv[1],'x') as out:
    for body in [0,68,76,84,90,72,80,88]:
        for fabric in ['soft','firm']:
            for length in ([40,47,54,61,68,75] if body in (0,68,76,84,90) else [43,51,58,66,73]):
                start=time.monotonic()
                d=json.loads(subprocess.check_output([engine,str(length),str(body),fabric]))
                elapsed=time.monotonic()-start
                ring=[v for v in d['avatar']['vertices'] if v[1]==1.05]
                waist=100*sum(math.dist(a,b) for a,b in zip(ring,ring[1:]+ring[:1]))
                if body:assert abs(waist-body)<1e-6 and abs(d['spec']['waist_m']*100-body-4)<1e-6
                row=[body,fabric,length,d['simulation']['meanHemY']*1000,d['simulation']['maxStrain'],elapsed,resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss]
                print(json.dumps(row),file=out,flush=True)
