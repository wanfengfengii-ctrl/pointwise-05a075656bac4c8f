import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from workshop import open_workshop, read_sample, sample_revision
from workshop_http import exchange


def impression_order(document):
    return [item['plate_id'] for item in document['impressions']]


def evidence(case_id, inputs, expected, actual, downstream_expected, downstream_actual, code_paths, oracle):
    print('POINTWISE_SCENARIO ' + json.dumps({
        'case_id': case_id,
        'input': inputs,
        'expected': expected,
        'actual': actual,
        'downstream_expected': downstream_expected,
        'downstream_actual': downstream_actual,
        'code_paths': code_paths,
        'oracle': oracle,
    }, ensure_ascii=False, sort_keys=True))


@contextmanager
def hold_request(send):
    waiting = threading.Event()
    release = threading.Event()

    def deliver():
        waiting.set()
        if not release.wait(10):
            raise TimeoutError('held HTTP request was not released')
        return send()

    with ThreadPoolExecutor(max_workers=1) as executor:
        response = executor.submit(deliver)
        try:
            if not waiting.wait(5):
                raise TimeoutError('HTTP request did not reach its hold point')
            yield release, response
        finally:
            release.set()


class WorkshopTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='woodblock-test-')
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.sample = read_sample()
        self.session = None
        self.addCleanup(self.stop)
        self.start()

    def start(self):
        session = open_workshop(self.directory)
        self.urls = session.__enter__()
        self.session = session

    def stop(self):
        if self.session is not None:
            session, self.session = self.session, None
            session.__exit__(None, None, None)

    def reopen(self):
        self.stop()
        self.start()

    def request(self, service, path, status, body=None, error=None):
        observed, document = exchange(self.urls[service], path, body)
        self.assertEqual(status, observed, (service, path, document))
        if error is not None:
            self.assertEqual(error, document.get('error'), (service, path, document))
        return document

    def draft(self, name='main', artwork='river'):
        return sample_revision(self.sample, name, artwork)

    def save(self, name='main', artwork='river'):
        return self.request('proof', '/revisions', 201, self.draft(name, artwork))

    def issue(self, revision):
        return self.request('proof', '/layouts', 201, {'revision_id': revision['revision_id']})

    def mount(self, layout, sheet='P1', station='S1'):
        return self.request('press', '/mounts', 201, {
            'station_id': station, 'sheet_id': sheet, 'issue_id': layout['issue_id'],
        })

    def read_sheet(self, sheet='P1'):
        return self.request('press', f'/sheets/{sheet}', 200)

    def advice(self, layout, sheet=None):
        path = f"/layouts/{layout['issue_id']}/advice"
        if sheet is not None:
            path += f'?sheet_id={sheet}'
        return self.request('proof', path, 200)

    def press(self, plate, sheet='P1', status=201, error=None):
        return self.request('press', '/impressions', status, {'sheet_id': sheet, 'plate_id': plate}, error)

    def unload(self, sheet='P1', station='S1', status=200, error=None):
        return self.request('press', '/unloads', status, {'station_id': station, 'sheet_id': sheet}, error)

    def finish(self, sheet='P1', status=201, error=None):
        return self.request('finish', '/products', status, {'sheet_id': sheet}, error)

    def product(self, product_id):
        return self.request('finish', f'/products/{product_id}', 200)
