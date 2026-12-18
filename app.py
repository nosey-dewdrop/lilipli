"""Loopback-only local editor. Each revision owns one complete solver response."""
import argparse, hashlib, json, os, re, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from design import revision, seal, pack, unpack, inputs, validate as validate_recipe, digest
def estimate_available():
    return (ROOT/'hem-model.json').is_file() and (ROOT/'estimate.py').is_file()

from shelf import Shelf
from network import Network, account
PROFILE = None
CATALOG = None

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT/'target/release/lilipli'
DATA = Path(os.environ.get('LILIPLI_HOME', ROOT/'.lilipli')).resolve()
LOCK = threading.Lock()
STATIC = {'/wasm.mjs':'sdk/wasm.mjs','/frame-worker.js':'web/frame-worker.js','/':'web/studio.html','/skirt':'web/index.html',**{
    '/'+name:'web/'+name for name in ['studio.js','studio.css','space.js','vendor/three.core.min.js','vendor/three.module.min.js']},
    '/reference.js':'web/reference.js','/app.js':'web/app.js', '/style.css':'web/style.css','/view.js':'web/view.js','/surface.js':'web/surface.js'}

def fingerprint():
    digest = hashlib.sha256()
    for path in [ROOT/'Cargo.lock', *sorted((ROOT/'src').glob('*.rs'))]:
        digest.update(path.read_bytes())
    return digest.hexdigest()

def version(n):
    if type(n) is not int or n < 1:
        raise ValueError('select a version.')
    return DATA/f'v{n}.json'

def checksum(doc):
    payload = json.dumps(doc,sort_keys=True,allow_nan=False,separators=(',',':')).encode()
    return hashlib.sha256(payload).hexdigest()

def read(n):
    data = json.loads(version(n).read_bytes())
    tag = data.pop('checksum',None)
    if tag != checksum(data):
        raise ValueError('saved data changed. cannot verify version.')
    data['checksum'] = tag
    if data['version'] != n or data['schema'] not in (1,2) or (data['schema']==1 and data['spec']['length_cm'] != data['cm']):
        raise ValueError('inconsistent version data.')
    return data

def versions():
    return sorted(int(f.stem[1:]) for f in DATA.glob('v*.json')
                  if re.fullmatch(r'v[1-9][0-9]*', f.stem))

def save(data, parent):
    n = max(versions(), default=0)+1
    result = seal(data,n,parent)
    with tempfile.NamedTemporaryFile(dir=DATA,delete=False) as tmp:
        path = Path(tmp.name)
        tmp.write(json.dumps(result,separators=(',',':'),allow_nan=False).encode())
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        os.link(path, version(n))  # never replace an existing revision
    finally:
        path.unlink()
    return result

# Keep a bounded set of previews, addressed by an unguessable token.
pending = {}
def compute(cm,body=0,fabric='soft',flare=82,**opts):
    recipe=validate_recipe({'cm':cm,'body':body,'fabric':fabric,'flare':flare,'print':opts.get('print','plain'),
                            'lines':opts.get('lines',[])})
    key = fingerprint()
    cmd = [str(ENGINE),str(cm),str(body),fabric,str(flare)]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,cwd=ROOT) as p:
        print('solve',p.pid,cmd,flush=True,file=sys.stderr)
        try:
            raw,_ = p.communicate(timeout=180)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            raise
        print('exit',p.returncode,flush=True,file=sys.stderr)
        if p.returncode:
            raise RuntimeError('engine failed to finish.')
    obj = json.loads(raw)
    if obj['spec']['length_cm'] != cm or obj['simulation']['steps'] != 180:
        raise RuntimeError('incomplete calculation')
    if obj['spec']['sector_rad']!=flare/100 or obj['spec']['body_cm']!=body or obj['spec']['fabric']!=fabric:
        raise RuntimeError('model parameter mismatch')
    obj.update({'print':recipe['print'],'lines':recipe['lines']})
    if any(l.get('cut') for l in recipe['lines']):
        try:
            from panels import cuts
        except ImportError:
            raise ValueError('run ./setup-export to cut along a line.')
        obj['cuts']=cuts(obj)
    return dict(obj,cm=cm,engine=key,unit='m',avatarId='lilipli-form-v1')

def restore(packet,credit=None):
    if packet.get('format')=='lilipli-workshop-2':
        from workshop import mesh
        data=dict(design=unpack(packet),schema=2,source=packet['source'],sourceVersion=packet['version'],origin=packet['origin'] or packet['source'])
        mesh(data['design'])
        if credit or packet.get('credit'):data['credit']=credit or packet['credit']
        return save(data,None)
    data=compute(**unpack(packet))
    if 'geometry' in packet and packet['geometry']!=digest([data['template'],data['cloth']]):
        raise ValueError('the engine could not reproduce this geometry. version not opened.')
    data.update(origin=packet['origin'] or packet['source'],source=packet['source'],
                sourceVersion=packet['version'])
    if credit or packet.get('credit'):
        data['credit']=credit or packet['credit']
    return save(data,None)


def social(route,body):
    if not PROFILE:
        raise ValueError('start with --actor for local sharing.')
    n=Network(CATALOG,PROFILE)
    try:
        if route=='/publish':
            doc=read(body['version'])
            if doc['checksum']!=body['checksum']:
                raise ValueError('version mismatch.')
            return n.publish(doc,body['title'],body['visibility'],body['remix'])
        if route=='/discover':
            return n.discover(body.get('q',''),body.get('collection'),body.get('following',False))
        if route=='/follow':
            return n.follow(body['author'])
        key=body['id']
        if route=='/collect':
            return n.collect(key,body.get('name','wardrobe'))
        if route=='/preview':
            return n.preview(key)
        if route=='/remix':
            return restore(n.download(key,remix=True),n.credit(key))
        if route=='/download':
            return n.download(key)
        raise ValueError('unknown operation')
    finally:
        n.db.close()


def request(route,body):
    with LOCK:
        if route in ('/studio','/build','/commit','/convert'):
            import workshop as w
            if route=='/build':return w.operate(body['design'],body.get('op'))
            if route=='/studio':
                n=body.get('version')
                if not n:
                    n=next((k for k in reversed(versions()) if read(k)['schema']==2),None)
                if n is None:return dict(design=w.empty(),version=None)
                doc=read(n)
                if doc['schema']==2:return doc
                return dict(design=w.migrate(doc),legacy=n,checksum=doc['checksum'],version=None)
            if route=='/convert':
                packet=body['packet']
                if packet['format']=='lilipli-workshop-2':return restore(packet)
                return dict(design=w.migrate(compute(**unpack(packet))),version=None,source=packet['source'])
            parent=body.get('parent')
            old=None
            w.mesh(body['design'])
            if parent:
                old=read(parent)
                if old['checksum']!=body['checksum']:raise ValueError('source version changed.')
            return save(revision(body['design'],old),parent)
        if route=='/open':
            nums = [n for n in versions() if read(n)['schema']==1]
            if not nums:
                return save(compute(65),None)
            return read(body.get('version') or nums[-1])
        if route=='/new':
            return save(compute(**validate_recipe(body['recipe'])),None)
        if route=='/import':
            return restore(body['packet'])
        if route in ('/publish','/discover','/preview','/follow','/collect','/remix','/download'):
            return social(route,body)
        if route=='/shelf':
            shelf=Shelf(DATA/'shelf.sqlite')
            if 'version' in body:
                doc=read(body['version'])
                packet=pack(doc)
                if not shelf.db.execute('SELECT 1 FROM items WHERE id=?',(packet['digest'],)).fetchone():
                    shelf.put('local',f"v{doc['version']} · {doc['cm']} cm",packet)
                shelf.collect('local','favorites',packet['digest'])
            return [{'title':title,'version':shelf.get('local',key)['version']}
                    for key,title in shelf.search('local',str(body.get('q','')),'favorites')]
        parent=body['parent']
        original=read(parent)
        cm=body['cm']
        if route=='/solve':
            recipe=validate_recipe(body.get('recipe',dict(inputs(original),cm=cm)))
            if recipe['cm']!=cm:
                raise ValueError('measurement mismatch.')
            if original['engine'] != fingerprint():
                rebuilt=compute(**inputs(original))
                if any(original['template'][k] != rebuilt['template'][k] for k in ('panels','seams')):
                    raise ValueError('this engine cannot reproduce the saved pattern.')
            data=compute(**recipe)
            if data['template']['seams']!=original['template']['seams'] or (
                recipe['body']==inputs(original)['body'] and
                data['template']['panels'][:2]!=original['template']['panels'][:2]):
                raise RuntimeError('unexpected panel change')
            data.update(origin=original.get('origin') or original['checksum'],source=original['checksum'])
            for field in ('credit','sourceVersion'):
                if field in original:data[field]=original[field]
            token = os.urandom(16).hex()
            if len(pending)>=8:
                pending.pop(next(iter(pending)))
            pending[token] = (parent,cm,data)
            return dict(data,token=token,parent=parent,version=None)
        if route=='/save':
            token = body['token']
            if token not in pending or pending[token][:2] != (parent,cm):
                raise ValueError('preview out of date. recalculate.')
            result = save(pending[token][2],parent)
            del pending[token]
            return result
        raise ValueError('invalid request')

class Handler(BaseHTTPRequestHandler):
    def send(self,status,data,mime='application/json',gap=None):
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        if gap is not None:self.send_header("Lilipli-Gap-MM",str(gap))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path=='/step.wasm':
            from physics import WASM, wasm_available
            if not wasm_available():return self.send_error(404)
            return self.send(200,WASM.read_bytes(),'application/wasm')
        if self.path not in STATIC:
            return self.send_error(404)
        path = ROOT/STATIC[self.path]
        self.send(200,path.read_bytes(),{'.mjs':'text/javascript','.js':'text/javascript','.css':'text/css',
                                        '.html':'text/html'}[path.suffix])

    def do_POST(self):
        host = self.headers.get('Host','')
        port = self.server.server_port
        accepted = {f'localhost:{port}', f'127.0.0.1:{port}'}
        # ssh forwards the browser's original host and port, including the origin.
        if self.server.tunnel_port:
            accepted.add(f'127.0.0.1:{self.server.tunnel_port}')
        if host not in accepted or \
           self.headers.get('Origin') not in (None,'http://'+host) or \
           self.headers.get_content_type() != ('application/octet-stream' if self.path=='/measure' else 'application/json'):
            return self.send_error(403)
        try:
            size = int(self.headers['Content-Length'])
            if not 0 < size <= (16000000 if self.path=='/measure' else 6000000 if self.path in ('/step','/prepare','/strain') else 2097152):
                raise ValueError('invalid request size.')
            if self.path=='/measure':
                from production import measure
                doc=read(int(self.headers['Lilipli-Version']))
                if doc['schema']!=2:raise ValueError('select a studio version.')
                report=measure(self.rfile.read(size),doc)
                return self.send(200,json.dumps(report,allow_nan=False).encode())
            if self.path=='/strain':
                from physics import measure as measure_frame
                req=json.loads(self.rfile.read(size))
                result=measure_frame(req['parts'],req['xyz'])
                return self.send(200,json.dumps(dict(document=result),allow_nan=False).encode())
            if self.path in ('/step','/prepare'):
                from physics import step, gap_mm, encode, samples
                req=json.loads(self.rfile.read(size))
                if req['ticks']!=8:raise ValueError('a live step requires eight ticks.')
                if self.path=='/prepare':
                    import base64
                    compiled=encode(req['mesh'],req['ticks'],req['mode'])
                    refs=samples(req['mesh'],req['probe']) if req.get('probe') else []
                    return self.send(200,json.dumps(dict(document=dict(data=base64.b64encode(compiled).decode(),samples=refs)),allow_nan=False).encode())
                frame=step(req['mesh'],req['ticks'],req['mode'],req.get('solver','native'))
                gap=gap_mm(req['mesh'],frame,req['probe']) if req.get('probe') else None
                return self.send(200,frame.tobytes(),'application/octet-stream',gap)
            body=json.loads(self.rfile.read(size))
            if self.path=='/reference':
                import base64
                try:
                    from PIL import Image
                    from reference import analyze
                    w,h=body['width'],body['height']
                    if not all(type(v)==int and 8<=v<=640 for v in (w,h)):
                        raise ValueError('invalid image size.')
                    rgb=base64.b64decode(body['rgb'],validate=True)
                    if len(rgb)!=w*h*3:raise ValueError('pixel count mismatch.')
                    frame=Image.frombytes('RGB',(w,h),rgb)
                    result=analyze(frame,body['kind'],body['method'],model=os.getenv('LILIPLI_U2NETP'))
                except ImportError:
                    raise ValueError('run ./setup-export for color contrast. the model requires onnx runtime.')
                return self.send(200,json.dumps(result).encode())
            if self.path=='/estimate':
                r=validate_recipe(body)
                if not estimate_available() or r.get('flare',82)!=82:
                    return self.send(200,b'{"mm":null}')
                from estimate import predict
                y=predict(r['body'],r['fabric'],r['cm'])
                return self.send(200,json.dumps(dict(mm=y)).encode())
            if self.path in ('/export','/file','/scene'):
                d=read(body['version'])
                if d['checksum']!=body['checksum']:raise ValueError('version mismatch.')
                if self.path=='/file':
                    return self.send(200,json.dumps(pack(d,body.get('remix') is True)).encode())
                try:
                    if self.path=='/scene':
                        from scene import glb
                        return self.send(200,glb(d),'model/gltf-binary')
                    from production import package
                except ImportError:
                    raise ValueError('run ./setup-export and restart for production.')
                return self.send(200,package(d,centre=body.get('centre') is True),'application/zip')
            obj = request(self.path,body)
            if self.path == '/build':
                available = []
            elif self.path in ('/studio', '/commit', '/convert', '/remix'):
                available = versions()
            else:
                available = [n for n in versions() if read(n)['schema'] == 1]
            ready=nedo=False
            if self.path=='/studio':
                from physics import wasm_available
                from learned import ENGINE as nedo_engine
                nedo=nedo_engine.is_file()
                ready=wasm_available()
            payload = json.dumps(dict(document=obj, versions=available, actor=PROFILE, wasm=ready, nedo=nedo,
                                      estimate=estimate_available()), allow_nan=False).encode()
        except PermissionError as e:
            return self.send(403,json.dumps(dict(error=str(e))).encode())
        except ValueError as e:
            return self.send(400,json.dumps(dict(error=str(e))).encode())
        except Exception as e:
            print(repr(e),file=sys.stderr,flush=True)
            return self.send(500,json.dumps(dict(error='calculation or save failed. last save preserved.')).encode())
        self.send(200,payload)

if __name__=='__main__':
    args = argparse.ArgumentParser()
    args.add_argument('--port',type=int,default=8765)
    args.add_argument('--tunnel-port', type=int, help='local ssh port on 127.0.0.1')
    args.add_argument('--actor',help='local test profile, e.g. ada or deniz')
    config=args.parse_args()
    if config.tunnel_port is not None and not 1 <= config.tunnel_port <= 65535:
        args.error('choose a tunnel port between 1 and 65535')
    port=config.port
    if config.actor:
        PROFILE=account(config.actor)
        CATALOG=DATA/'network.sqlite'
        DATA=DATA/'profiles'/PROFILE
    DATA.mkdir(parents=True,exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.tunnel_port = config.tunnel_port
    print(f'lilipli · http://127.0.0.1:{server.server_port}',flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
