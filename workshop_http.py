import argparse
import http.client
import json
import logging
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, unquote, urlsplit
from urllib.request import ProxyHandler, Request, build_opener


MAX_BODY = 65536
MAX_SQLITE_ID = 2**63 - 1
TOKEN = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}')
OPENER = build_opener(ProxyHandler({}))


class Problem(Exception):
    def __init__(self, status, code, **details):
        super().__init__(code)
        self.status = status
        self.code = code
        self.details = details

    def payload(self):
        return {**self.details, 'error': self.code}


def identifier(value, field):
    if not isinstance(value, str) or TOKEN.fullmatch(value) is None:
        raise Problem(400, 'invalid_identifier', field=field)
    return value


def positive_id(value, field):
    if isinstance(value, str) and len(value) <= 19 and value.isascii() and value.isdecimal():
        value = int(value)
    if type(value) is not int or not 1 <= value <= MAX_SQLITE_ID:
        raise Problem(400, 'invalid_id', field=field)
    return value


class WorkshopHandler(BaseHTTPRequestHandler):
    timeout = 10

    def do_GET(self):
        self.dispatch('GET')

    def do_POST(self):
        self.dispatch('POST')

    def dispatch(self, method):
        try:
            parts, query = self.read_target()
            data = self.read_body() if method == 'POST' else {}
            status, result = self.route(method, parts, query, data)
        except Problem as error:
            status, result = error.status, error.payload()
        except Exception:
            logging.exception('Request failed: %s', self.path)
            status, result = 500, {'error': 'internal_error'}
        raw = json.dumps(result, ensure_ascii=False, allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def read_target(self):
        try:
            target = urlsplit(self.path)
            query = parse_qs(target.query, keep_blank_values=True, max_num_fields=8)
        except ValueError as error:
            raise Problem(400, 'invalid_request_target') from error
        parts = [unquote(part) for part in target.path.strip('/').split('/')]
        return parts, query

    def read_body(self):
        length = self.headers.get('Content-Length', '')
        if not length.isascii() or not length.isdecimal() or len(length) > 10:
            raise Problem(400, 'invalid_content_length')
        size = int(length)
        if size > MAX_BODY:
            raise Problem(413, 'body_too_large')
        try:
            body = json.loads(self.rfile.read(size).decode('utf-8'))
        except (ValueError, RecursionError) as error:
            raise Problem(400, 'invalid_json') from error
        if not isinstance(body, dict):
            raise Problem(400, 'invalid_json_object')
        return body

    def log_message(self, format, *args):
        logging.debug(format, *args)


class WorkshopServer(ThreadingHTTPServer):
    daemon_threads = False

    def __init__(self, handler, application, port=0):
        self.application = application
        super().__init__(('127.0.0.1', port), handler)

    @property
    def url(self):
        return f'http://127.0.0.1:{self.server_port}'


def exchange(base, path, body=None):
    payload = None if body is None else json.dumps(body, allow_nan=False).encode('utf-8')
    request = Request(base + path, data=payload, headers={'Content-Type': 'application/json'})
    try:
        response = OPENER.open(request, timeout=8)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


def read_peer(base, path):
    try:
        status, payload = exchange(base, path)
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise Problem(502, 'upstream_unavailable') from error
    if status >= 500 or not isinstance(payload, dict):
        raise Problem(502, 'upstream_unavailable')
    if status >= 400:
        code = payload.pop('error', None)
        if not isinstance(code, str):
            raise Problem(502, 'invalid_upstream_response')
        raise Problem(status, code, **payload)
    return payload


def loopback_url(value):
    try:
        parsed = urlsplit(value)
        if (parsed.scheme == 'http' and parsed.hostname == '127.0.0.1'
                and parsed.port and parsed.netloc == f'127.0.0.1:{parsed.port}'
                and parsed.path in ('', '/') and not parsed.query and not parsed.fragment):
            return value.rstrip('/')
    except ValueError:
        pass
    raise argparse.ArgumentTypeError('use http://127.0.0.1:PORT')


def service_arguments(description, upstream, argv):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument(f'--{upstream}', dest='upstream', type=loopback_url, required=True)
    return parser.parse_args(argv)


def run_server(handler, application, port):
    with WorkshopServer(handler, application, port) as server:
        print(server.url, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
