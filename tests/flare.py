"""A wider hem changes the drape, while the top edge and pinned ring stay fixed."""
from pathlib import Path
import json,subprocess,sys,tempfile
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import app,design

with tempfile.TemporaryDirectory() as t:
    app.DATA=Path(t)
    old=json.loads((root/'examples/stripe.json').read_bytes())
    ref=app.restore(old)
    for n in (60,104):
        recipe=dict(design.inputs(ref),flare=n)
        d=app.request('/new',dict(recipe=recipe))
        assert d['spec']['sector_rad']==n/100
        assert d['template']['seams']==ref['template']['seams']
        assert d['template']['panels'][:2]==ref['template']['panels'][:2]
        assert d['cloth']['vertices'][:96]==ref['cloth']['vertices'][:96]
        assert d['cloth']['vertices'][-96:]!=ref['cloth']['vertices'][-96:]
        assert abs(d['template']['hem_m']-(.84+1.1*n/100))<.0001
        reopened=app.restore(design.pack(d))
        assert reopened['cloth']==d['cloth'] and reopened['lines']==ref['lines']
        assert reopened['sourceVersion']==d['version']
        print(n,d['template']['hem_m'])
    result=subprocess.run([app.ENGINE,'55','80','firm','250'],capture_output=True)
    assert result.returncode==2 and not result.stdout
