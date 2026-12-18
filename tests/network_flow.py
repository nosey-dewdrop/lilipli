"""Two independent editor processes, shared catalogue, no online accounts."""
import json,os,subprocess,sys,signal,tempfile,urllib.request,urllib.error
from pathlib import Path
from contextlib import contextmanager
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from network import Network

@contextmanager
def editor(name,folder):
    proc=subprocess.Popen([root/'launch','--actor',name,'--port','0'],cwd=folder,
        env=dict(os.environ,LILIPLI_HOME=str(folder)),stdout=subprocess.PIPE,text=True)
    try:
        base=proc.stdout.readline().strip().split()[-1]
        def post(route,denied=False,**body):
            req=urllib.request.Request(base+'/'+route,json.dumps(body).encode(),{'Content-Type':'application/json'})
            try:
                with urllib.request.urlopen(req,timeout=20) as res:
                    result=json.load(res)
                assert not denied and result['actor']==name
                return result['document']
            except urllib.error.HTTPError as e:
                assert denied and e.code==403,(route,e.code,e.read())
                return e.read()
        yield post
    finally:
        proc.send_signal(signal.SIGINT)
        assert proc.wait(timeout=10)==0

def edit(post,old,cm):
    v=old['version']
    preview=post('solve',cm=cm,parent=v)
    return post('save',parent=v,token=preview['token'],cm=cm)

def publish(post,doc,title,visibility='public',remix=False):
    return post('publish',version=doc['version'],checksum=doc['checksum'],title=title,
                visibility=visibility,remix=remix)['id']

def check(folder):
    with editor('ada',folder) as a,editor('deniz',folder) as b:
        first=a('open')
        sample=json.loads((root/'examples/stripe.json').read_bytes())
        v=a('import',packet=sample)
        if os.getenv('WITH_CUT'):
            recipe=sample['recipe']
            recipe['lines'][0]['cut']=True
            draft=a('solve',cm=55,parent=v['version'],recipe=recipe)
            v=a('save',cm=55,parent=v['version'],token=draft['token'])
        key=publish(a,v,'stripes',remix=True)
        secret=edit(a,v,67)
        hidden=publish(a,secret,'hidden',visibility='private',remix=True)
        plain=publish(a,first,'read only')
        assert b('discover',q='hidden',actor='ada')==[]
        assert len(b('discover'))==2
        for route in ['preview','collect','download','remix']:
            assert b(route,True,id=hidden,actor='ada')==b(route,True,id='absent')
        b('remix',True,id=plain)
        b('download',True,id=plain)
        assert b('preview',id=plain)['remix'] is False
        b('follow',author='ada')
        assert b('discover',q='strip',following=True)[0]['id']==key
        b('collect',id=key,name='summer')
        assert b('discover',collection='summer')[0]['id']==key
        assert not a('discover',collection='summer')
        b('open')
        copy=b('remix',id=key)
        for k in ('spec','template','cloth','print','lines'):
            assert copy[k]==v[k],k
        if os.getenv('WITH_CUT'):
            assert copy['cuts']==v['cuts']
        assert copy['sourceVersion']==v['version'] and copy['source']==v['checksum']
        assert copy['credit']==dict(author='ada',source=v['checksum'],post=key,version=v['version'])
        new=edit(b,copy,59)
        derived=publish(b,new,'my remix',remix=True)
        assert a('preview',id=derived)['credit']==copy['credit']
        assert a('open',version=v['version'])==v and a('open',version=secret['version'])==secret
        assert a('discover')[0]['author']=='deniz'
        assert b('discover')[0]['author']=='ada'
        order=Network(folder/'network.sqlite','deniz')
        order.test_receipt(plain)
        order.db.close()
        assert b('download',id=plain)['source']==first['checksum']
        b('remix',True,id=plain)
        another=publish(a,edit(a,v,72),'read only')
        b('download',True,id=another)
        assert b('download',id=plain)['version']==1
    with editor('deniz',folder) as b:
        assert b('open')==new
        assert b('discover',collection='summer')[0]['version']==v['version']
        assert b('download',id=derived)['credit']==copy['credit']
        assert b('open',version=copy['version'])==copy
        assert edit(b,new,62)['credit']==copy['credit']
        print('PASS two profiles, privacy, discovery, collection, receipt, derivative, restart')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as t:check(Path(t))
