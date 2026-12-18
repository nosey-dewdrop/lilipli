"""Local catalogue and permission simulation for a trusted caller. No network or payments."""
import argparse, json, sqlite3
from pathlib import Path
from design import unpack, pack, digest

class Shelf:
    def __init__(self,path):
        self.db=sqlite3.connect(path)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS items(id TEXT PRIMARY KEY, owner TEXT, title TEXT, packet TEXT);
        CREATE TABLE IF NOT EXISTS rights(item TEXT, actor TEXT, action TEXT, PRIMARY KEY(item,actor,action));
        CREATE TABLE IF NOT EXISTS lineage(child TEXT PRIMARY KEY, parent TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS collections(actor TEXT, name TEXT, item TEXT, PRIMARY KEY(actor,name,item));
        """)
    def put(self,owner,title,packet):
        unpack(packet)
        key=packet['digest']
        with self.db:
            self.db.execute('INSERT INTO items VALUES(?,?,?,?)',(key,owner,title,json.dumps(packet)))
        return key
    def grant(self,owner,key,actor,action='read'):
        if action not in ('read','remix'):raise ValueError('unknown action')
        if not self.db.execute('SELECT 1 FROM items WHERE owner=? AND id=?',(owner,key)).fetchone():
            raise PermissionError('owner only')
        if action=='remix' and not self.get(owner,key)['remix']:raise PermissionError('remix disabled')
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO rights VALUES(?,?,?)',(key,actor,action))
    def get(self,actor,key,action='read'):
        row=self.db.execute('SELECT owner,packet FROM items WHERE id=?',(key,)).fetchone()
        if not row or action not in ('read','remix'):raise PermissionError('access denied')
        allowed=self.db.execute('SELECT action FROM rights WHERE item=? AND actor=?',(key,actor)).fetchall()
        if actor!=row[0] and not ((action,) in allowed or (action=='read' and ('remix',) in allowed)):
            raise PermissionError('access denied')
        p=json.loads(row[1])
        unpack(p)
        if p['digest']!=key: raise ValueError('snapshot mismatch')
        return p
    def fork(self,actor,key,title,cm):
        # Trusted local caller. Rebuild the derivative before recording permission lineage.
        parent=self.get(actor,key,'remix')
        from app import compute
        recipe=dict(unpack(parent),cm=cm)
        doc=compute(**recipe)
        doc.update(version=1,parent=None,source=parent['source'],
                   origin=parent['origin'] or parent['source'],derivedFrom=key,creator=actor)
        doc['checksum']=digest(doc)
        packet=pack(doc,False)
        unpack(packet)
        child=packet['digest']
        with self.db:
            self.db.execute('INSERT INTO items VALUES(?,?,?,?)',(child,actor,title,json.dumps(packet)))
            self.db.execute('INSERT INTO lineage VALUES(?,?)',(child,key))
        return child
    def credit(self,actor,key):
        self.get(actor,key)
        row=self.db.execute('''SELECT parent,owner FROM lineage JOIN items ON parent=id
                               WHERE child=?''',(key,)).fetchone()
        return dict(parent=row[0],creator=row[1]) if row else None
    def collect(self,actor,name,key):
        self.get(actor,key)
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO collections VALUES(?,?,?)',(actor,name,key))
    def search(self,actor,term,collection=None):
        rows=self.db.execute("""SELECT id,title FROM items WHERE (owner=? OR id IN
        (SELECT item FROM rights WHERE actor=?)) AND instr(lower(title),lower(?))>0
        AND (? IS NULL OR id IN (SELECT item FROM collections WHERE actor=? AND name=?))
        ORDER BY title,id""",(actor,actor,term,collection,actor,collection))
        return list(rows)

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('database')
    args.add_argument('actor')
    args.add_argument('action',choices=['put','grant','read','remix','collect','search','fork','credit'])
    args.add_argument('values',nargs='*')
    a=args.parse_args()
    shelf=Shelf(a.database)
    v=a.values
    if a.action=='put':print(shelf.put(a.actor,v[0],json.loads(Path(v[1]).read_bytes())))
    elif a.action=='fork':print(shelf.fork(a.actor,v[0],v[1],int(v[2])))
    elif a.action=='credit':print(json.dumps(shelf.credit(a.actor,v[0])))
    elif a.action=='grant':shelf.grant(a.actor,*v)
    elif a.action=='collect':shelf.collect(a.actor,*v)
    elif a.action=='search':print(json.dumps(shelf.search(a.actor,*v)))
    else:print(json.dumps(shelf.get(a.actor,v[0],a.action)))
