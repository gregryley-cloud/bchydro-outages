from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.request import Request, urlopen
import json, time, threading, os
from pathlib import Path
FEED='https://www.bchydro.com/power-outages/app/outages-map-data.json'
lock=threading.Lock(); cache=None; fetched=0
class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        global cache, fetched
        if self.path.split('?')[0] != '/api/outages':
            return super().do_GET()
        try:
            with lock:
                if cache is None or time.monotonic()-fetched>=60:
                    with urlopen(Request(FEED,headers={'User-Agent':'OutageDashboard/1.0','Accept':'application/json'}),timeout=12) as r:
                        raw=r.read(20_000_001)
                    if len(raw)>20_000_000: raise ValueError('Feed too large')
                    data=json.loads(raw)
                    if not isinstance(data,list) or any(not isinstance(o,dict) or 'numCustomersOut' not in o for o in data): raise ValueError('Invalid feed')
                    cache=raw; fetched=time.monotonic()
                payload=cache
            self.send_response(200)
        except Exception:
            payload=b'{"error":"BC Hydro feed unavailable"}'; self.send_response(502)
        self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(payload)
if __name__=='__main__':
    os.chdir(Path(__file__).resolve().parent)
    port=int(os.environ.get('PORT','8000'))
    print(f'Open http://localhost:{port}')
    ThreadingHTTPServer(('0.0.0.0',port),Handler).serve_forever()
