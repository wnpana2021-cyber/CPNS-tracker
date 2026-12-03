import os, sqlite3, json, hashlib, csv, sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from datetime import datetime, timezone
from urllib.parse import urlparse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
ROOT=Path(__file__).resolve().parent
DB=Path(os.getenv('DB_PATH',str(ROOT/'data'/'tracker.db')))
DB.parent.mkdir(parents=True,exist_ok=True)
def connect():
 c=sqlite3.connect(DB,timeout=20); c.row_factory=sqlite3.Row; return c
def now(): return datetime.now(timezone.utc).isoformat()
with connect() as c: c.executescript((ROOT/'schema.sql').read_text())
SOURCES=json.loads((ROOT/'sources.json').read_text())
import collector
with connect() as connection:
 collector.migrate(connection)
def official(url):
 p=urlparse(url); return p.scheme=='https' and bool(p.hostname) and p.hostname.endswith('.go.id') and not p.username and not p.password
def import_csv(path):
 with open(path,encoding='utf-8-sig',newline='') as f, connect() as c:
  for r in csv.DictReader(f):
   if not official(r['source_url']): raise ValueError('URL sumber harus HTTPS .go.id')
   for k in ['agency','job','education','major','location','document_page']:
    if not r[k].strip(): raise ValueError('Kolom wajib: '+k)
   vals=[r[k] for k in ['agency','job','education','major','location']]; ident=hashlib.sha256(json.dumps(vals+[r['source_url'],r['document_page']]).encode()).hexdigest()
   c.execute('INSERT OR REPLACE INTO formations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(ident,*vals,int(r['quota']) if r['quota'] else None,r['deadline'] or None,r['source_url'],r['document_page'],now(),int(r['min_age']) if r['min_age'] else None,int(r['max_age']) if r['max_age'] else None))
def public_data():
    with connect() as connection:
        connection.execute('BEGIN')
        formations = connection.execute('SELECT * FROM formations ORDER BY id')
        announcements = connection.execute('SELECT * FROM announcements ORDER BY fetched_at DESC, id')
        logs = connection.execute('SELECT source, status, checked_at, last_success_at, reason FROM sync_log ORDER BY source')
        documents = connection.execute('SELECT * FROM documents ORDER BY fetched_at DESC')
        attachments = connection.execute('SELECT * FROM announcement_documents')
        return {
            'formations': [dict(row) for row in formations],
            'announcements': [dict(row) for row in announcements],
            'sync_log': [dict(row) for row in logs],
            'sources': SOURCES,
            'exported_at': now(),
            'documents': [dict(row) for row in documents],
            'attachments': [dict(row) for row in attachments],
        }

def export_snapshot():
    destination = ROOT / 'public' / 'data.json'
    data = public_data()
    with NamedTemporaryFile('w', encoding='utf-8', dir=destination.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            json.dump(data, output, ensure_ascii=False, indent=2)
            output.write('\n')
            output.close()
            temporary.chmod(0o644)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)

class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*a,**kw): super().__init__(*a,directory=str(ROOT/'public'),**kw)
 def do_GET(self):
  path=urlparse(self.path).path
  if path=='/api/data':
   b=json.dumps(public_data(),ensure_ascii=False).encode(); self.send_response(200); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(b)
  else: super().do_GET()
if __name__=='__main__':
 if len(sys.argv)>1 and sys.argv[1]=='import': import_csv(sys.argv[2])
 elif len(sys.argv)>1 and sys.argv[1]=='sync': collector.run(SOURCES, connect, DB.parent, export_snapshot, sys.argv[2:])
 elif sys.argv[1:] == ['export']: export_snapshot()
 else:
  ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','8080'))),Handler).serve_forever()
