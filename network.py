"""Local test accounts. The process sets the account, never the request payload."""
import json
import re
import sqlite3
from design import pack, unpack, digest


def account(name):
    if not isinstance(name,str) or not re.fullmatch('[a-z][a-z0-9_-]{0,31}',name):
        raise ValueError('invalid local profile.')
    return name


class Network:
    def __init__(self,path,actor):
        self.actor=account(actor)
        self.db=sqlite3.connect(path)
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS posts(
          id TEXT PRIMARY KEY, author TEXT NOT NULL, title TEXT NOT NULL, visibility TEXT NOT NULL,
          snapshot TEXT NOT NULL, revision TEXT NOT NULL, parent TEXT REFERENCES posts(id),
          UNIQUE(author, revision));
        CREATE TABLE IF NOT EXISTS silhouettes(post TEXT PRIMARY KEY, outline TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS follows(viewer TEXT,author TEXT,PRIMARY KEY(viewer,author));
        CREATE TABLE IF NOT EXISTS saved(viewer TEXT,post TEXT,name TEXT,PRIMARY KEY(viewer,post,name));
        CREATE TABLE IF NOT EXISTS receipts(viewer TEXT,post TEXT,revision TEXT,PRIMARY KEY(viewer,post));
        """)

    def publish(self,doc,title,visibility,remix):
        if not isinstance(title,str) or not 1<=len(title.strip())<=80:
            raise ValueError('title must be 1–80 characters.')
        if visibility not in ('public','private') or type(remix)!=bool:
            raise ValueError('invalid visibility or permission.')
        if digest({k:v for k,v in doc.items() if k!='checksum'})!=doc['checksum']:
            raise ValueError('saved record changed.')
        parent=None
        if doc.get('credit'):
            parent=doc['credit']['post']
            if self._visible(parent)['visibility']!='public':
                raise PermissionError('a private version cannot be a source.')
            if self.credit(parent)!=doc['credit']:
                raise ValueError('source mismatch.')
            self.download(parent,remix=True)
        packet=pack(doc,remix)
        unpack(packet)
        key=digest([self.actor,packet['digest']])
        if doc.get('schema')==2:
            from workshop import preview
            outline=preview(doc)
        else:
            cloth=doc['cloth']
            columns=cloth['columns']
            rings=[cloth['vertices'][i:i+columns] for i in range(0,len(cloth['vertices']),columns)]
            # Front projection in a fixed orthographic view, with the original hem.
            profile=[min(row) for row in rings]+rings[-1][:columns//2+1]+[max(row) for row in reversed(rings)]
            outline=[[round(50+100*x),round(110-100*y)] for x,y,z in profile]
        try:
            with self.db:
                self.db.execute('INSERT INTO posts VALUES(?,?,?,?,?,?,?)',
                    (key,self.actor,title.strip(),visibility,json.dumps(packet),doc['checksum'],parent))
                self.db.execute('INSERT INTO silhouettes VALUES(?,?)',(key,json.dumps(outline)))
        except sqlite3.IntegrityError as e:
            raise ValueError('version already saved. create a new version.') from e
        return self.preview(key)

    def _visible(self,key):
        row=self.db.execute("""SELECT * FROM posts WHERE id=?
            AND (visibility='public' OR author=?)""",(key,self.actor)).fetchone()
        if not row:
            raise PermissionError('post not found.')
        return row

    def _packet(self,row):
        p=json.loads(row['snapshot'])
        unpack(p)
        if p['source']!=row['revision'] or digest([row['author'],p['digest']])!=row['id']:
            raise ValueError('catalog version changed.')
        return p

    def credit(self,key):
        row=self._visible(key)
        p=self._packet(row)
        return dict(post=key,author=row['author'],version=p['version'],source=p['source'])

    def preview(self,key):
        row=self._visible(key)
        p=self._packet(row)
        shape=self.db.execute('SELECT outline FROM silhouettes WHERE post=?',(key,)).fetchone()
        return dict(id=key,outline=json.loads(shape[0]) if shape else [],author=row['author'],title=row['title'],visibility=row['visibility'],
                    version=p['version'],remix=p['remix'],cm=p['recipe'].get('cm'),print=p['recipe'].get('print'),format=p['format'],
                    credit=p.get('credit'))

    def discover(self,q='',collection=None,following=False):
        if not isinstance(q,str) or len(q)>100:
            raise ValueError('invalid search.')
        rows=self.db.execute("""SELECT p.id,p.title,p.author FROM posts p
          LEFT JOIN follows f ON f.viewer=? AND f.author=p.author
          WHERE (p.visibility='public' OR p.author=?) AND (?=0 OR f.viewer IS NOT NULL)
            AND (? IS NULL OR EXISTS (SELECT 1 FROM saved WHERE viewer=? AND name=? AND post=p.id))
          ORDER BY (f.viewer IS NOT NULL) DESC,p.rowid DESC""",
          (self.actor,self.actor,int(following),collection,self.actor,collection))
        return [self.preview(r['id']) for r in rows
                if q.casefold() in (r['title']+' '+r['author']).casefold()][:100]

    def follow(self,author):
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO follows VALUES(?,?)',(self.actor,account(author)))

    def collect(self,key,name='wardrobe'):
        self._visible(key)
        if not isinstance(name,str) or not 1<=len(name)<=60:
            raise ValueError('invalid collection name.')
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO saved VALUES(?,?,?)',(self.actor,key,name))

    def test_receipt(self,key):
        # Local test fixture only, deliberately unavailable over HTTP.
        row=self._visible(key)
        if row['visibility']!='public':
            raise PermissionError('unavailable for sale.')
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO receipts VALUES(?,?,?)',(self.actor,key,row['revision']))

    def download(self,key,remix=False):
        row=self._visible(key)
        p=self._packet(row)
        if row['author']==self.actor or p['remix']:
            return p
        if not remix and self.db.execute('SELECT 1 FROM receipts WHERE viewer=? AND post=? AND revision=?',
                                         (self.actor,key,row['revision'])).fetchone():
            return p
        raise PermissionError('permission denied.')
