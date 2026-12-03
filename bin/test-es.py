#!/usr/bin/env python3
"""Smoke test for bin/es against a local fake Danube API."""
import json
import os
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'es')


class Handler(BaseHTTPRequestHandler):
    retry_count = 0

    def log_message(self, *args):
        pass

    def _send(self, status, payload, headers=None):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split('?', 1)[0]

        if path == '/api/vm/':
            if self.headers.get('Authorization') != 'Token test-token':
                self._send(401, {'detail': 'not authenticated'})
                return
            self._send(200, {'result': [{'hostname': 'test-vm', 'status': 'running'}]})
        elif path == '/api/retry/':
            Handler.retry_count += 1
            if Handler.retry_count == 1:
                self._send(429, {'detail': 'retry later'}, {'Retry-After': '1'})
            else:
                self._send(200, {'result': {'ok': True}})
        elif path == '/api/accounts/logout/':
            self._send(200, {'result': 'logged out'})
        elif path == '/api/stream/':
            body = (' 200\n' + json.dumps({'result': {'done': True}})).encode()
            self.send_response(201)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('es_stream', 'True')
            self.send_header('es_task_id', 'task-1')
            self.end_headers()
            self.wfile.write(body)
        else:
            self._send(404, {'detail': 'not found'})

    def do_POST(self):
        length = int(self.headers.get('Content-Length', '0'))
        if length:
            self.rfile.read(length)
        path = self.path.split('?', 1)[0]

        if path == '/api/accounts/login/':
            self._send(200, {'token': 'test-token'})
        elif path.endswith('/status/start/'):
            self._send(200, {'result': {'status': 'running'}})
        elif path == '/api/retry/':
            self._send(200, {'result': {'ok': True}})
        else:
            self._send(404, {'detail': 'not found'})


def run(es, base, token_store, *args):
    cmd = [sys.executable, es, '--api-url', base, '--token-store', token_store] + list(args)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def main():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = __import__('threading').Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = 'http://127.0.0.1:%d' % server.server_address[1]

    with tempfile.TemporaryDirectory() as tmp:
        token_store = os.path.join(tmp, 'session')

        proc = run(ES, base, token_store, 'login', '-username', 'admin', '-password', 'secret', '--output', 'json')
        check(proc.returncode == 0, 'login failed: %s' % proc.stderr)
        check(os.path.exists(token_store), 'token store was not created')
        check(open(token_store).read() == 'test-token', 'unexpected token')

        proc = run(ES, base, token_store, 'get', '/vm/', '--output', 'raw')
        check(proc.returncode == 0, 'get failed: %s' % proc.stderr)
        check('test-vm' in proc.stdout, 'raw output missing VM')

        proc = run(ES, base, token_store, 'get', '/vm/', '--output', 'csv')
        check(proc.returncode == 0, 'csv get failed: %s' % proc.stderr)
        check('hostname' in proc.stdout and 'test-vm' in proc.stdout, 'csv output incomplete')

        proc = run(ES, base, token_store, 'get', '/stream/', '--output', 'json')
        check(proc.returncode == 0, 'stream get failed: %s' % proc.stderr)
        payload = json.loads(proc.stdout)
        check(payload['status'] == 200, 'stream status not parsed: %r' % payload)
        check(payload['text']['result']['done'] is True, 'stream result missing')

        Handler.retry_count = 0
        proc = run(ES, base, token_store, '--retry', '1', 'get', '/retry/', '--output', 'json')
        check(proc.returncode == 0, 'retry failed: %s' % proc.stderr)
        check(Handler.retry_count == 2, 'retry count is %d' % Handler.retry_count)

        proc = run(ES, base, token_store, 'resources', '--output', 'json')
        check(proc.returncode == 0, 'resources failed: %s' % proc.stderr)
        check('/vm/' in proc.stdout, 'resource catalog incomplete')

        proc = run(ES, base, token_store, '--completion')
        check(proc.returncode == 0 and 'complete -F _es_complete' in proc.stdout, 'completion missing')

        proc = run(ES, base, token_store, 'logout', '--output', 'json')
        check(proc.returncode == 0, 'logout failed: %s' % proc.stderr)
        check(not os.path.exists(token_store), 'token store was not removed')

    server.shutdown()
    print('es smoke test: PASS')


if __name__ == '__main__':
    main()
