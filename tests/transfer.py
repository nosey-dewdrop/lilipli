"""A saved, portable reference must recreate the exact printable layout."""
from pathlib import Path
import copy,json,sys,tempfile
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import app,design
from production import layout,svg

with tempfile.TemporaryDirectory() as t:
    app.DATA=Path(t)
    packet=json.loads((root/'examples/cut.json').read_bytes())
    original=app.restore(packet)
    assert original['source']==packet['source'] and original['sourceVersion']==8
    plan=layout(original)
    assert len(plan['pieces'])==5 and len(plan['cut_chains'])==7
    assert svg(plan)==(root/'examples/cut.svg').read_text()
    changed=copy.deepcopy(packet)
    changed['recipe']['cm']=62
    changed.pop('digest')
    changed['digest']=design.digest(changed)
    try:app.restore(changed)
    except ValueError as e:assert 'geometri' in str(e)
    else:raise AssertionError('stale geometry accepted')
    assert app.versions()==[1]
    preview=app.request('/solve',dict(parent=1,cm=62))
    saved=app.request('/save',dict(parent=1,cm=62,token=preview['token']))
    assert saved['cuts']['front']['join']['length_m']>plan['joins'][0]['length_m']
    assert saved['lines']==original['lines'] and app.read(1)==original
    print('PASS portable cut, full SVG match, stale geometry refused, new revision')
