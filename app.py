"""Loopback-only local editor. Each revision owns one complete solver response."""
import argparse, hashlib, json, os, re, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT/'target/release/lilipli'
DATA = Path(os.environ.get('LILIPLI_HOME', ROOT/'.lilipli')).resolve()
LOCK = threading.Lock()
STATIC = {'/': 'web/index.html', '/app.js':'web/app.js', '/style.css':'web/style.css','/view.js':'web/view.js'}

def fingerprint():
    digest = hashlib.sha256()
    for path in [ROOT/'Cargo.lock', *sorted((ROOT/'src').glob('*.rs'))]:
        digest.update(path.read_bytes())
    return digest.hexdigest()

def validate(cm):
    if type(cm) is not int or not 40 <= cm <= 75:
        raise ValueError('40 ile 75 arasında tam santimetre girin.')

def version(n):
    if type(n) is not int or n < 1:
        raise ValueError('Sürüm seçin.')
    return DATA/f'v{n}.json'

def checksum(doc):
    payload = json.dumps(doc,sort_keys=True,allow_nan=False,separators=(',',':')).encode()
    return hashlib.sha256(payload).hexdigest()

def read(n):
    data = json.loads(version(n).read_bytes())
    tag = data.pop('checksum',None)
    if tag != checksum(data):
        raise ValueError('Kayıt içeriği değişmiş. Sürüm doğrulanamadı.')
    data['checksum'] = tag
    if data['version'] != n or data['schema'] != 1 or data['spec']['length_cm'] != data['cm']:
        raise ValueError('Sürüm bilgisi tutarsız.')
    return data

def versions():
    return sorted(int(f.stem[1:]) for f in DATA.glob('v*.json')
                  if re.fullmatch(r'v[1-9][0-9]*', f.stem))

def save(data, parent):
    n = max(versions(), default=0)+1
    result = dict(data, version=n, parent=parent)
    result['checksum'] = checksum(result)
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
def compute(cm):
    validate(cm)
    key = fingerprint()
    cmd = [str(ENGINE),str(cm)]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,cwd=ROOT) as p:
        print('solve',p.pid,cmd,flush=True)
        try:
            raw,_ = p.communicate(timeout=180)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            raise
        print('exit',p.returncode,flush=True)
        if p.returncode:
            raise RuntimeError('Motor hesaplamayı tamamlayamadı.')
    obj = json.loads(raw)
    if obj['spec']['length_cm'] != cm or obj['simulation']['steps'] != 180:
        raise RuntimeError('Eksik hesaplama')
    return dict(obj,cm=cm,engine=key,unit='m',avatarId='lilipli-form-v1')

def request(route,body):
    with LOCK:
        if route=='/open':
            nums = versions()
            if not nums:
                return save(compute(65),None)
            return read(body.get('version') or nums[-1])
        parent = body['parent']
        original = read(parent)
        cm = body['cm']
        validate(cm)
        if route=='/solve':
            if original['engine'] != fingerprint():
                # Earlier snapshots have no alignment marks. Keep them immutable.
                rebuilt = compute(original['cm'])
                if any(original[k] != rebuilt[k] for k in ('spec','avatar','band','cloth')) or any(
                    original['template'][k] != rebuilt['template'][k] for k in ('panels','seams')
                ):
                    raise ValueError('Kayıt bu motorla aynı geometriyi üretmiyor.')
            data = compute(cm)
            if data['template']['seams'] != original['template']['seams'] or \
                data['template']['panels'][:2] != original['template']['panels'][:2]:
                raise RuntimeError('Beklenmeyen parça değişikliği')
            token = os.urandom(16).hex()
            if len(pending)>=8:
                pending.pop(next(iter(pending)))
            pending[token] = (parent,cm,data)
            return dict(data,token=token,parent=parent,version=None)
        if route=='/save':
            token = body['token']
            if token not in pending or pending[token][:2] != (parent,cm):
                raise ValueError('Önizleme güncel değil. Yeniden hesaplayın.')
            result = save(pending[token][2],parent)
            del pending[token]
            return result
        raise ValueError('Geçersiz istek')

class Handler(BaseHTTPRequestHandler):
    def send(self,status,data,mime='application/json'):
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path not in STATIC:
            return self.send_error(404)
        path = ROOT/STATIC[self.path]
        self.send(200,path.read_bytes(),{'.js':'text/javascript','.css':'text/css',
                                        '.html':'text/html'}[path.suffix])

    def do_POST(self):
        host = self.headers.get('Host','')
        port = self.server.server_port
        if host not in (f'localhost:{port}',f'127.0.0.1:{port}') or \
           self.headers.get('Origin') not in (None,'http://'+host) or \
           self.headers.get_content_type() != 'application/json':
            return self.send_error(403)
        try:
            size = int(self.headers['Content-Length'])
            if not 0 < size <= 1024:
                raise ValueError('İstek boyutu geçersiz.')
            obj = request(self.path,json.loads(self.rfile.read(size)))
            payload = json.dumps(dict(document=obj,versions=versions()),allow_nan=False).encode()
        except ValueError as e:
            return self.send(400,json.dumps(dict(error=str(e))).encode())
        except Exception as e:
            print(repr(e),file=sys.stderr,flush=True)
            return self.send(500,json.dumps(dict(error='Hesaplama veya kayıt başarısız. Son kayıt korundu.')).encode())
        self.send(200,payload)

if __name__=='__main__':
    args = argparse.ArgumentParser()
    args.add_argument('--port',type=int,default=8765)
    port = args.parse_args().port
    DATA.mkdir(parents=True,exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1',port),Handler)
    print(f'Lilipli · http://127.0.0.1:{server.server_port}',flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
