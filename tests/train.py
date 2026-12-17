"""Fit a small hem-height surrogate on simulator data, split by body size."""
import sys,json,numpy as np
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from estimate import features

rows=[json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
assert len({tuple(r[:3]) for r in rows})==90
X=np.array([features(b,f,l) for b,f,l,*_ in rows])
y=np.array([r[3] for r in rows])
train=np.array([r[0] in (0,68,76,84,90) for r in rows])
test=~train
assert train.sum()==60
for name,x in [('linear',X[:,:4]),('quadratic',X)]:
    weights=np.linalg.lstsq(x[train],y[train],rcond=None)[0]
    err=abs(x[test]@weights-y[test])
    print(name,'MAE, max mm',err.mean(),err.max())
    if name=='linear':baseline=err.mean()
print('rigid',np.mean(np.abs([1050-r[2]*10-r[3] for r,t in zip(rows,test) if t])))
assert err.mean()<baseline
Path(sys.argv[2]).write_text(json.dumps(dict(coefficients=weights.tolist(),training=60,heldOut=30,mae_mm=err.mean()),indent=2)+'\n')
