"""Read GLB accessors without using the writer's loader."""
import io,json,struct,sys,subprocess
from pathlib import Path
import numpy as np
from PIL import Image
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from scene import glb

def verify(raw,doc):
    magic,version,size,length,kind=struct.unpack_from('<4sIII4s',raw)
    assert (magic,version,size,kind)==(b'glTF',2,len(raw),b'JSON')
    tree=json.loads(raw[20:20+length])
    assert tree['extras']['spec']==doc['spec']
    assert tree['extras']['seams']==doc['template']['seams']
    assert tree['extras']['checksum']==doc.get('checksum')
    assert tree['extras']['version']==doc.get('version')
    def data(i):
        view=tree['bufferViews'][i]
        start=28+length+view.get('byteOffset',0)
        return raw[start:start+view['byteLength']]
    def floats(i,n):
        a=tree['accessors'][i]
        assert a['componentType']==5126
        return np.frombuffer(data(a['bufferView']),dtype='<f4').reshape(a['count'],n)
    meshes={m['name']:m['primitives'][0] for m in tree['meshes']}
    assert set(meshes)=={'front','back','band-front','band-back','avatar','stand','cap'}
    for panel,(a,b) in doc['cloth']['panels'].items():
        prim=meshes[panel]
        uv=floats(prim['attributes']['TEXCOORD_0'],2)
        xyz=floats(prim['attributes']['POSITION'],3)
        m=doc['cloth']
        indices=np.arange(a,b+1)%m['columns']
        expected=np.asarray(m['vertices']).reshape(-1,m['columns'],3)[:,indices].reshape(-1,3)
        assert np.max(abs(xyz-expected))<1e-7
        v=uv[:,1].reshape(-1,b-a+1)
        assert np.max(abs(v-np.linspace(0,doc['cm']/5,len(v))[:,None]))<1e-6
        mat=tree['materials'][prim['material']]['pbrMetallicRoughness']
        assert ('baseColorTexture' in mat)==(doc['print']=='stripe' or (doc['print']=='front' and panel=='front'))
    if doc['print']!='plain':
        png=Image.open(io.BytesIO(data(tree['images'][0]['bufferView'])))
        assert [png.getpixel((1,i)) for i in [0,23,24,99]]==[(244,215,146)]*2+[(43,146,132)]*2
    print('GLB',doc['cm'],doc['print'],len(raw))

if __name__=='__main__':
    for cm,mode in [(47,'plain'),(58,'front'),(71,'stripe')]:
        d=json.loads(subprocess.check_output([root/'target/release/lilipli',str(cm),'80','firm']))
        d['print']=mode
        verify(glb(d),d)
    d['cloth']['local_m'][-1][1]+=.02
    try:glb(d)
    except ValueError:pass
    else:raise AssertionError('inconsistent UV accepted')
