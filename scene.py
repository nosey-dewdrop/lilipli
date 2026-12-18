"""Export the solved mesh with seam-local UVs. No external files or artist assets."""
import json
from pathlib import Path
import numpy as np
from PIL import Image
import trimesh
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals
from cutting import check_template


def material(rgb, striped=False):
    options = dict(doubleSided=True, metallicFactor=0, roughnessFactor=.85)
    if striped:
        tile = Image.new('RGB', (8, 100), rgb)
        tile.paste((244,215,146), (0,0,8,24))
        return PBRMaterial(baseColorTexture=tile, **options)
    return PBRMaterial(baseColorFactor=[*rgb,255], **options)


def glb(doc):
    check_template(doc)
    scene = trimesh.Scene()
    def add(name, xyz, faces, mat, uv=None):
        mesh = trimesh.Trimesh(xyz, faces, process=False,
            visual=TextureVisuals(uv=uv, material=mat))
        if not np.isfinite(mesh.vertices).all() or mesh.faces.min()<0 or mesh.faces.max()>=len(xyz):
            raise ValueError('invalid mesh')
        # Area-weighted normals, matching the editor and avoiding optional SciPy.
        a,b,c = mesh.triangles.transpose(1,0,2)
        normal = np.cross(b-a,c-a)
        result = np.zeros_like(mesh.vertices)
        for corner in mesh.faces.T:
            np.add.at(result,corner,normal)
        norm = np.linalg.norm(result,axis=1)
        if (norm==0).any():
            raise ValueError('zero surface normal')
        mesh.vertex_normals = result/norm[:,None]
        scene.add_geometry(mesh, node_name=name, geom_name=name)

    for name,color in [('avatar',(231,209,183)),('stand',(89,76,61)),('cap',(138,98,61))]:
        part = doc[name]
        add(name,part['vertices'],part['faces'],material(color))
    cloth = doc['cloth']
    cols, rows = cloth['columns'], cloth['rows']
    mode = doc.get('print','plain')
    for panel,(start,end) in cloth['panels'].items():
        # Duplicate the common seam vertices so each panel has its own UV domain.
        width = end-start
        for key,height in [('cloth',rows),('band',1)]:
            part = doc[key]
            vertices = np.asarray(part['vertices']).reshape(height+1,cols,3)
            xyz = vertices[:,np.arange(start,end+1)%cols,:].reshape(-1,3)
            faces = np.asarray(part['faces']).reshape(height,cols,2,3)[:,start:end].reshape(-1,3)
            local = (faces%cols-start)%cols
            if (local>width).any():
                raise ValueError('triangle outside panel boundary')
            faces = faces//cols*(width+1)+local
            if key=='band':
                add('band-'+panel,xyz,faces,material((30,92,85)))
                continue
            points = np.asarray(cloth['local_m']).reshape(rows+1,width+1,2)
            drop = np.linalg.norm(points-points[:1],axis=2)
            if not np.allclose(drop[-1],doc['cm']/100,atol=1e-8):
                raise ValueError('uv length does not match pattern.')
            # Trimesh flips V on export. glTF repeats every 50 mm from the waist.
            uv = np.stack((np.broadcast_to(np.linspace(0,1,width+1),drop.shape),
                           1-drop/.05),axis=-1).reshape(-1,2)
            stripe = mode=='stripe' or (mode=='front' and panel=='front')
            add(panel,xyz,faces,material((43,146,132),stripe),uv)

    def metadata(tree):
        for mesh in tree['meshes']:
            for prim in mesh['primitives']:
                for index in [*prim['attributes'].values(),prim['indices']]:
                    view = tree['accessors'][index]['bufferView']
                    tree['bufferViews'][view]['target'] = 34963 if index==prim['indices'] else 34962
        tree['extras'] = dict(unit='m',version=doc.get('version'),checksum=doc.get('checksum'),
                              spec=doc['spec'],seams=doc['template']['seams'],print=mode)
    return trimesh.exchange.gltf.export_glb(scene,include_normals=True,tree_postprocessor=metadata)


if __name__=='__main__':
    import sys
    from design import digest
    doc=json.loads(Path(sys.argv[1]).read_bytes())
    if 'checksum' in doc and doc['checksum'] != digest({k:v for k,v in doc.items() if k!='checksum'}):
        raise ValueError('revision checksum mismatch')
    blob=glb(doc)
    with Path(sys.argv[2]).open('xb') as f:
        f.write(blob)
