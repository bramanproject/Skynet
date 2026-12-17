"""Local progress journal and snapshot. No network. Python 3.9+."""
import hashlib,json,sqlite3,sys,tempfile,zipfile,uuid
from pathlib import Path
from datetime import datetime,timezone
R=Path(__file__).resolve().parent
DB=R/'progress.sqlite3'
manifest='RELEASE.json'
def utc(): return datetime.now(timezone.utc).isoformat()
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def names():return json.loads((R/manifest).read_text(encoding='utf8'))['files']
def check():
    bad=[k for k,h in names().items() if not (R/k).is_file() or digest(R/k)!=h]
    if bad:raise ValueError('Different from release: '+str(bad))
    print('OK:',len(names()))
def snapshot(db):
    dest=R/'snapshots';dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as d:
        path=Path(d);other=sqlite3.connect(path/DB.name)
        try:db.backup(other)
        finally:other.close()
        content={k:(R/k).read_bytes() for k in names() if k!=DB.name}
        content[DB.name]=(path/DB.name).read_bytes()
        meta={'created':utc(),'files':{k:hashlib.sha256(b).hexdigest() for k,b in content.items()}}
        with zipfile.ZipFile(path/'temp.zip','w',zipfile.ZIP_DEFLATED) as z:
            for k,b in content.items():z.writestr(k,b)
            z.writestr(manifest,json.dumps(meta,indent=2))
        with zipfile.ZipFile(path/'temp.zip') as z:
            if z.testzip() is not None:raise ValueError('snapshot damaged')
        name=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:8]+'.zip'
        (path/'temp.zip').replace(dest/name);print('Local snapshot:',name)
def main(args):
    if args==['verify']:return check()
    if args not in (['backup'],['status']) and not(len(args)==5 and args[0]=='record' and args[1] in ('model','market','decision','test') and all(s.strip() for s in args[2:])):raise SystemExit('See 00_README.md')
    db=sqlite3.connect(DB)
    try:
        db.execute('CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, utc TEXT, category TEXT, hypothesis TEXT, evidence TEXT, next_step TEXT)')
        if args==['status']:
            for row in db.execute('SELECT * FROM history ORDER BY id DESC LIMIT 20'): print(*row,sep=' | ')
            return
        if args[0]=='record':
            with db:db.execute('INSERT INTO history VALUES(NULL,?,?,?,?,?)',(utc(),*args[1:]))
        snapshot(db)
    finally:db.close()
if __name__=='__main__':main(sys.argv[1:])
