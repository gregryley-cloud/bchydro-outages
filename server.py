from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlsplit, parse_qs
import json, time, threading, os
from pathlib import Path
from collect_history import fetch_feed
from archive import view
from research import read_range

lock = threading.Lock()
cache = None
fetched = 0

def fetch_live():
    global cache, fetched
    with lock:
        if cache is None or time.monotonic() - fetched >= 60:
            cache = fetch_feed()
            fetched = time.monotonic()
        return cache

class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        path = url.path
        if path not in ('/api/outages','/api/history','/api/research'):
            if path not in ('/','/index.html','/research.html','/research-data.json'):
                self.send_error(404)
                return
            return super().do_GET()
        try:
            if path == '/api/outages':
                payload = fetch_live()
            elif path == '/api/research':
                q = parse_qs(url.query)
                result = read_range(int(q.get('days',['7'])[0]), q.get('end',[None])[0])
                payload = json.dumps(result,separators=(',',':')).encode()
            else:
                q = parse_qs(url.query)
                arg = lambda k,d: q.get(k,[d])[0]
                result = view(int(arg('hours','24')), arg('level','province'), arg('place','')[:200], int(arg('metric','0')))
                payload = json.dumps(result, separators=(',', ':')).encode()
            status = 200
        except Exception as e:
            print('API request failed:', path, e, flush=True)
            payload = b'{"error":"Data unavailable"}'
            status = 502
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

if __name__ == '__main__':
    os.chdir(Path(__file__).resolve().parent)
    port = int(os.environ.get('PORT','8000'))
    print(f'Open http://localhost:{port}', flush=True)
    ThreadingHTTPServer(('0.0.0.0',port),Handler).serve_forever()
