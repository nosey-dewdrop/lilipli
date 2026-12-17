"""Fresh stores, revision transfer, catalog permissions and tamper checks."""
from pathlib import Path
import tempfile,sys,json,subprocess,copy,os
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import app,design,shelf

def rejected(call):
    try:call()
    except (ValueError,PermissionError):return
    raise AssertionError('Expected rejection')

def exercise(folder):
    app.DATA=folder
    first=app.request('/open',{})
    original=app.version(1).read_bytes()
    r=dict(design.inputs(first),cm=52,body=76,fabric='firm',print='stripe',
        lines=[dict(panel='front',points=[[.5,.4,.7],[.51,.5,.75]])])
    p=app.request('/solve',dict(parent=1,cm=52,recipe=r))
    rejected(lambda:app.request('/save',dict(parent=1,cm=53,token=p['token'])))
    second=app.request('/save',dict(parent=1,cm=52,token=p['token']))
    assert second['source']==first['checksum'] and app.version(1).read_bytes()==original
    assert len(app.request('/shelf',dict(version=2,q='52')))==1
    assert not app.request('/shelf',dict(q='999'))
    packet=design.pack(second,True)
    broken=copy.deepcopy(packet)
    broken['recipe']['cm']=51
    rejected(lambda:design.unpack(broken))
    invalid_origin=dict(packet,origin=[])
    invalid_origin.pop('digest')
    invalid_origin['digest']=design.digest(invalid_origin)
    rejected(lambda:design.unpack(invalid_origin))
    invalid=dict(r,lines=[dict(panel='phantom',points=[[0,0,0]])])
    rejected(lambda:design.validate(invalid))
    db=shelf.Shelf(folder/'rights.sqlite')
    key=db.put('designer','Spring',packet)
    rejected(lambda:db.get('guest',key))
    rejected(lambda:db.grant('guest',key,'guest','remix'))
    db.grant('designer',key,'reader')
    rejected(lambda:db.get('reader',key,'remix'))
    db.collect('reader','garden',key)
    assert db.search('reader','Spring','garden')==[(key,'Spring')]
    other=db.put('designer','New edition',design.pack(first))
    rejected(lambda:db.grant('designer',other,'reader','remix'))
    rejected(lambda:db.get('reader',other))
    assert db.get('reader',key)['version']==2
    db.grant('designer',key,'maker','remix')
    doc=db.get('maker',key,'remix')
    rejected(lambda:db.fork('reader',key,'New',51))
    rejected(lambda:db.fork('maker',key,'New',39))
    assert db.search('maker','New')==[]
    cli=[sys.executable,str(root/'shelf.py'),str(folder/'rights.sqlite'),'maker']
    child=subprocess.check_output(cli+['fork',key,'New','59'],cwd=folder,text=True).splitlines()[-1]
    credit=json.loads(subprocess.check_output(cli+['credit',child],cwd=folder))
    assert credit==dict(parent=key,creator='designer')
    assert db.get('maker',child)['recipe']==dict(r,cm=59)
    assert db.get('maker',child)['origin']==first['checksum']
    assert db.get('designer',key)==packet
    rejected(lambda:db.get('designer',child))
    rejected(lambda:db.grant('maker',child,'reader','remix'))
    rejected(lambda:db.credit('reader',child))
    assert db.search('maker','New')==[(child,'New')]
    new=folder/'portable'
    new.mkdir()
    proc=subprocess.run([sys.executable,'-c',
        'import sys,json;sys.path.insert(0,sys.argv[1]);import app;app.request("/import",dict(packet=json.load(sys.stdin)))',
        str(root)],input=json.dumps(doc),text=True,cwd=new,env=dict(os.environ,LILIPLI_HOME=str(new)),check=True)
    obj=json.loads((new/'v1.json').read_bytes())
    for k in ('spec','template','cloth','lines','print','avatar'):
        assert obj[k]==second[k],k
    assert obj['source']==second['checksum'] and obj['origin']==first['checksum']
    print('PASS: permissions, integrity, exact revision, process and directory transfer')
with tempfile.TemporaryDirectory() as t:exercise(Path(t))
