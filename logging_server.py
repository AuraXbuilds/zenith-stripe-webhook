import json, os, threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
LOG = Path(os.environ.get('LOG_FILE', 'received.jsonl'))
LOCK = threading.Lock()
FIELDS = {'event_id':str,'session_id':str,'amount_total':int,'currency':str,'payment_status':str,'created':int}
class Handler(BaseHTTPRequestHandler):
    def reply(self, status, obj):
        body=json.dumps(obj).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path == '/health': self.reply(200, {'status':'ok'})
        else: self.reply(404, {'error':'not found'})
    def do_POST(self):
        if self.path != '/internal/payments': return self.reply(404, {'error':'not found'})
        if os.environ.get('LOGGER_FAIL') == '1': return self.reply(503, {'error':'unavailable'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=65536: raise ValueError()
            if self.headers.get_content_type() != 'application/json': raise ValueError()
            obj=json.loads(self.rfile.read(n))
            if not isinstance(obj,dict) or set(obj)!=set(FIELDS) or any(type(obj[k]) is not t for k,t in FIELDS.items()): raise ValueError()
            if not obj['event_id'] or not obj['session_id'] or obj['amount_total']<0 or obj['created']<0 or obj['payment_status']!='paid' or len(obj['currency'])!=3 or not obj['currency'].isascii() or not obj['currency'].isalpha() or not obj['currency'].islower(): raise ValueError()
            with LOCK:
                with LOG.open('a',encoding='utf-8') as f: f.write(json.dumps(obj)+'\n')
        except (ValueError, TypeError, KeyError): return self.reply(400, {'error':'invalid payload'})
        self.reply(200, {'accepted':True,'event_id':obj['event_id']})
if __name__=='__main__':
    ThreadingHTTPServer(('127.0.0.1', int(os.environ.get('LOGGER_PORT','9001'))), Handler).serve_forever()
