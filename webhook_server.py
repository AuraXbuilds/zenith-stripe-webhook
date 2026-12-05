"""Loopback HTTP adapter. Production needs a managed server and HTTPS ingress."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from webhook_handler import MAX_BODY, handle_event, load_config


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def do_GET(self):
        self.reply(200 if self.path == '/health' else 404)

    def do_POST(self):
        if self.path != '/webhook':
            return self.reply(404)
        # Reject ambiguous framing; the fixture sender uses Content-Length.
        lengths = self.headers.get_all('Content-Length', [])
        signatures = self.headers.get_all('Stripe-Signature', [])
        if len(lengths) != 1 or len(signatures) > 1 or self.headers.get('Transfer-Encoding'):
            return self.reply(400)
        if self.headers.get_content_type() != 'application/json':
            return self.reply(415)
        try:
            length = int(lengths[0])
            if not 0 < length <= MAX_BODY:
                return self.reply(400)
            raw = self.rfile.read(length)
            if len(raw) != length:
                return self.reply(400)
        except (ValueError, OSError):
            return self.reply(400)
        self.reply(handle_event(raw, signatures[0] if signatures else ''))

    def reply(self, status):
        body = json.dumps({'received': status == 200} if status == 200 else {'error': {
            400: 'invalid request', 404: 'not found', 415: 'application/json required',
            500: 'configuration error', 502: 'logging service unavailable',
        }.get(status, 'request failed')}).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True


if __name__ == '__main__':
    load_config()  # Fail early rather than accept traffic with absent secrets.
    ThreadingHTTPServer(('127.0.0.1', int(os.environ.get('WEBHOOK_PORT', '9000'))), Handler).serve_forever()
