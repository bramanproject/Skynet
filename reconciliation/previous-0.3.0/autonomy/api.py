"""Minimal authenticated task API and health endpoint."""
from http.server import BaseHTTPRequestHandler,HTTPServer
import json, os
from .store import Store

DB=os.getenv('SKYNET_DB','/data/skynet.sqlite3'); TOKEN=os.getenv('CONTROL_API_TOKEN','')
class Handler(BaseHTTPRequestHandler):
 def _send(self,code,obj):
  raw=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(code); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)
 def do_GET(self):
  if self.path=='/health': return self._send(200,{"ok":True,"service":"skynet-control"})
  if not TOKEN or self.headers.get('Authorization')!='Bearer '+TOKEN: return self._send(401,{"error":"unauthorized"})
  if self.path=='/tasks': return self._send(200,{"tasks":Store(DB).list_tasks()})
  return self._send(404,{"error":"not_found"})
 def do_POST(self):
  if not TOKEN or self.headers.get('Authorization')!='Bearer '+TOKEN: return self._send(401,{"error":"unauthorized"})
  if self.path!='/tasks': return self._send(404,{"error":"not_found"})
  try:
   data=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
   title=str(data['title']); prompt=str(data['prompt'])
   if len(prompt)>12000: return self._send(413,{"error":"prompt_too_large"})
   task_id=Store(DB).enqueue(title,prompt); return self._send(201,{"task_id":task_id,"status":"queued"})
  except Exception as e: return self._send(400,{"error":str(e)})
 def log_message(self,*args): pass
if __name__=='__main__': HTTPServer(('0.0.0.0',int(os.getenv('PORT','8080'))),Handler).serve_forever()
