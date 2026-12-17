"""Optional local reference measurement. Never infer cm from an unscaled image."""
import argparse,hashlib,json,math,os
from pathlib import Path
import numpy as np
from PIL import Image,ImageOps

MODEL_SHA='309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8'


def foreground(image,model):
    # U2NETP input/output convention used by rembg, session u2netp.
    if not model or hashlib.sha256(Path(model).read_bytes()).hexdigest()!=MODEL_SHA:
        raise ValueError('Beklenen U2NetP ağırlığı bulunamadı.')
    import onnxruntime as ort
    options=ort.SessionOptions()
    options.intra_op_num_threads=2
    session=ort.InferenceSession(str(model),options,providers=['CPUExecutionProvider'])
    rgb=np.asarray(image.resize((320,320),Image.Resampling.LANCZOS),dtype=np.float32)
    rgb/=max(float(rgb.max()),1)
    rgb-=np.array([.485,.456,.406],dtype=np.float32)
    rgb/=np.array([.229,.224,.225],dtype=np.float32)
    tensor=rgb.transpose(2,0,1)[None]
    p=session.run(None,{session.get_inputs()[0].name:tensor})[0][0,0]
    score=(p-p.min())/max(float(np.ptp(p)),1e-8)
    return np.asarray(Image.fromarray(score).resize(image.size))>.5


def contrast(image):
    rgb=np.asarray(image,dtype=np.float32)
    border=np.concatenate([rgb[0],rgb[-1],rgb[:,0],rgb[:,-1]])
    delta=np.linalg.norm(rgb-np.median(border,axis=0),axis=-1)
    # Otsu split of colour distance, independent of the model.
    bins=np.bincount(np.minimum(delta,441).astype(int).ravel(),minlength=442)
    prob=bins/bins.sum()
    weight=prob.cumsum()
    mean=(prob*np.arange(len(bins))).cumsum()
    between=(mean[-1]*weight-mean)**2/np.maximum(weight*(1-weight),1e-12)
    return delta>max(24,int(between.argmax())+.5)


def measure(size,kind,box,scale=None):
    if kind not in ('flat','worn','paper'):
        raise ValueError('Referans türü gerekli.')
    x,y,r,b=box
    if not (0<=x<r<=size[0] and 0<=y<b<=size[1]):
        raise ValueError('İşaretler görüntü sınırında olmalı.')
    result=dict(kind=kind,box=list(box),width_px=r-x,height_px=b-y,height_cm=None,width_cm=None)
    if scale is not None:
        pixels,cm=scale
        if not (0<pixels<=math.hypot(*size) and 0<cm<=1000):
            raise ValueError('Pozitif bir ölçek girin.')
        if kind!='worn':
            result.update(height_cm=(b-y)*cm/pixels,width_cm=(r-x)*cm/pixels)
    return result


def analyze(image,kind,method='contrast',box=None,scale=None,model=None):
    if method=='manual':
        if not box:raise ValueError('İki köşeyi işaretleyin.')
    else:
        if method not in ('contrast','model','hybrid'):raise ValueError('Bilinmeyen yöntem')
        if min(image.size)<8 or max(image.size)>4096:raise ValueError('Görüntü boyutu geçersiz.')
        if method=='contrast':mask=contrast(image)
        else:
            mask=foreground(image,model)
            if method=='hybrid':mask &= contrast(image)
        h,w=mask.shape
        ys=np.flatnonzero(mask.sum(axis=1)>=max(2,w*.025))
        xs=np.flatnonzero(mask.sum(axis=0)>=max(2,h*.025))
        if not len(xs) or not len(ys):raise ValueError('Sınır seçilemedi. Elle işaretleyin.')
        box=[int(xs[0]),int(ys[0]),int(xs[-1]+1),int(ys[-1]+1)]
    return dict(measure(image.size,kind,box,scale),method=method)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('image')
    p.add_argument('--kind',choices=['flat','worn','paper'],required=True)
    p.add_argument('--method',choices=['manual','contrast','model','hybrid'],default='contrast')
    p.add_argument('--box',type=float,nargs=4)
    p.add_argument('--scale',type=float,nargs=2,metavar=('PIXELS','CM'))
    a=p.parse_args()
    with Image.open(a.image) as raw:
        if max(raw.size)>4096:raise ValueError('En uzun kenar en fazla 4096 px olmalı.')
        im=ImageOps.exif_transpose(raw).convert('RGB')
    print(json.dumps(analyze(im,a.kind,a.method,a.box,a.scale,os.getenv('LILIPLI_U2NETP'))))
