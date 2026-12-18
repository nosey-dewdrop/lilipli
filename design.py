"""Portable, bounded editing inputs. Never deserialize executable code or cached meshes."""
import hashlib
import json
import math
import re

def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,allow_nan=False,
                                     separators=(',',':')).encode()).hexdigest()

def validate(recipe):
    if not isinstance(recipe,dict) or set(recipe)-{'flare'}!={'cm','body','fabric','print','lines'}:
        raise ValueError('Tasarım alanları geçersiz.')
    if type(recipe.get('flare',82))!=int or recipe.get('flare',82) not in (60,82,104):
        raise ValueError('Geçersiz etek açılımı.')
    cm,body=recipe['cm'],recipe['body']
    if type(cm) is not int or not 40<=cm<=75:
        raise ValueError('40 ile 75 arasında tam santimetre girin.')
    if type(body) is not int or (body!=0 and not 68<=body<=90):
        raise ValueError('Bel çevresi 68–90 cm olmalı.')
    if recipe['fabric'] not in ('soft','firm') or recipe['print'] not in ('plain','stripe','front'):
        raise ValueError('Kumaş veya desen tanınmıyor.')
    lines=recipe['lines']
    if type(lines)!=list or len(lines)>64:
        raise ValueError('En fazla 64 çizgi kaydedilebilir.')
    for line in lines:
        if not isinstance(line,dict) or set(line)-{'cut'}!={'panel','points'} or type(line.get('cut',False))!=bool or line['panel'] not in ('front','back'):
            raise ValueError('Çizginin parçası tanınmıyor.')
        pts=line['points']
        if type(pts)!=list or not 1<=len(pts)<=512:
            raise ValueError('Çizgi uzunluğu geçersiz.')
        for pt in pts:
            if type(pt)!=list or len(pt)!=3 or not all(type(v) in (float,int) and 0<=v<=1 and math.isfinite(v) for v in pt):
                raise ValueError('Geçersiz yüzey noktası.')
    return recipe

def inputs(doc):
    return validate(dict(cm=doc['cm'],body=doc['spec'].get('body_cm',0),
        fabric=doc['spec'].get('fabric','soft'),flare=round(doc['spec']['sector_rad']*100),print=doc.get('print','plain'),lines=doc.get('lines',[])))

def pack(doc,remix=False):
    if doc.get('schema')==2:return workshop_packet(doc,remix)
    data=dict(format='lilipli-skirt-1',source=doc['checksum'],version=doc['version'],
              origin=doc.get('origin'),remix=remix,recipe=inputs(doc))
    if doc.get('credit'):
        data['credit']=doc['credit']
    if 'template' in doc:
        data['geometry']=digest([doc['template'],doc['cloth']])
    return dict(data,digest=digest(data))

def unpack(packet):
    if type(packet)!=dict or set(packet)-{'credit','geometry'}!={'format','source','version','origin','remix','recipe','digest'}:
        raise ValueError('Geçersiz belge.')
    d=dict(packet)
    if d.pop('digest')!=digest(d) or d['format'] not in ('lilipli-skirt-1','lilipli-workshop-2'):
        raise ValueError('Belge özeti veya sürümü uyuşmuyor.')
    if type(d['version'])!=int or d['version']<1 or type(d['remix'])!=bool:
        raise ValueError('Sürüm veya izin geçersiz.')
    for key in (d['source'],d['source'] if d['origin'] is None else d['origin']):
        if not isinstance(key,str) or not re.fullmatch('[a-f0-9]{64}',key):
            raise ValueError('Kaynak kimliği geçersiz.')
    if 'geometry' in d and not re.fullmatch('[a-f0-9]{64}',str(d['geometry'])):
        raise ValueError('Geometri özeti geçersiz.')
    if 'credit' in d:
        c=d['credit']
        if (type(c)!=dict or set(c)!={'post','author','version','source'}
                or not isinstance(c['author'],str) or not re.fullmatch('[a-z][a-z0-9_-]{0,31}',c['author'])
                or type(c['version'])!=int or c['version']<1 or
                not all(isinstance(c[k],str) and re.fullmatch('[a-f0-9]{64}',c[k]) for k in ('post','source'))):
            raise ValueError('Atıf geçersiz.')
    if d['format']=='lilipli-workshop-2':
        from workshop import validate as check
        check(d['recipe'])
        return d['recipe']
    return validate(d['recipe'])

def workshop_packet(doc,remix=False):
    data=dict(format='lilipli-workshop-2',source=doc['checksum'],version=doc['version'],
              origin=doc.get('origin'),remix=remix,recipe=doc['design'])
    if doc.get('credit'):data['credit']=doc['credit']
    return dict(data,digest=digest(data))

def revision(recipe, parent=None):
    """Common ancestry for editor saves and offline replay of a local revision."""
    data=dict(schema=2,design=recipe)
    if parent:
        data.update(source=parent['checksum'],origin=parent.get('origin') or parent['checksum'])
        if parent.get('credit'):data['credit']=parent['credit']
    return data

def seal(data,version,parent):
    doc=dict(data,version=version,parent=parent)
    return dict(doc,checksum=digest(doc))
