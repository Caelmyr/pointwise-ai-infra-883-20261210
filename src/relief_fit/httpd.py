"""A bounded JSON adapter for the fabrication station."""

from http.server import HTTPServer, BaseHTTPRequestHandler
import json
from urllib.parse import urlsplit

from .application import station


class Handler(BaseHTTPRequestHandler):
    def send_document(self,status,data):
        encoded = json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def dispatch(self,payload):
        path = urlsplit(self.path).path
        try:
            result = self.server.call(path,payload)
        except LookupError as exc:
            self.send_document(404,dict(error=str(exc)))
        except ValueError as exc:
            self.send_document(400,dict(error=str(exc)))
        else:
            self.send_document(200,result)

    def do_GET(self):
        if urlsplit(self.path).path in ('/healthz','/routes'):
            self.dispatch(None)
        else:
            self.send_document(405,dict(error='use POST for fabrication operations'))

    def do_POST(self):
        try:
            size = int(self.headers.get('Content-Length','0'))
            if not 0<size<=2097152:
                raise ValueError('request body must be 1 byte to 2 MiB')
            payload = json.loads(self.rfile.read(size))
        except (ValueError,RecursionError) as exc:
            self.send_document(400,dict(error=str(exc)))
        else:
            self.dispatch(payload)


def serve(path,host,port):
    with station(path) as call, HTTPServer((host,port),Handler) as server:
        server.call = call
        server.serve_forever()
