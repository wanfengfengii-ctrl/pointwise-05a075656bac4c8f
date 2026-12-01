import json
import tempfile
import threading
from contextlib import ExitStack, contextmanager
from pathlib import Path

from finish.http import FinishHandler, FinishService
from press.http import PressHandler, PressService
from proof.http import ProofHandler, ProofService
from workshop_http import WorkshopServer, exchange


@contextmanager
def open_workshop(directory):
    proof = ProofService(directory / 'proof.sqlite3')
    press = PressService(directory / 'press.sqlite3')
    finish = FinishService(directory / 'finish.sqlite3')
    with ExitStack() as stack:
        servers = {
            'proof': stack.enter_context(WorkshopServer(ProofHandler, proof)),
            'press': stack.enter_context(WorkshopServer(PressHandler, press)),
            'finish': stack.enter_context(WorkshopServer(FinishHandler, finish)),
        }
        urls = {name: server.url for name, server in servers.items()}
        proof.press_url = urls['press']
        press.proof_url = urls['proof']
        finish.press_url = urls['press']
        for name, server in servers.items():
            worker = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05}, name=f'{name}-http')
            worker.start()
            stack.callback(stop_listener, server, worker)
        yield urls


def stop_listener(server, worker):
    server.shutdown()
    worker.join()


def read_sample():
    source = Path(__file__).with_name('samples') / 'workday.json'
    return json.loads(source.read_text(encoding='utf-8'))


def sample_revision(sample, name, artwork='river'):
    return {'artwork_id': artwork, 'target': sample['target'], 'plates': sample[name]}


def _request(urls, service, path, status, body=None, error=None):
    observed, result = exchange(urls[service], path, body)
    if observed != status or (error is not None and result.get('error') != error):
        raise RuntimeError(f'{service} {path}: expected {status} {error or ""}, got {observed} {result}')
    return result


def _expect(label, observed, expected):
    if observed != expected:
        raise RuntimeError(f'{label}: expected {expected!r}, got {observed!r}')


def main():
    sample = read_sample()
    with tempfile.TemporaryDirectory(prefix='woodblock-') as temporary:
        directory = Path(temporary)
        with open_workshop(directory) as urls:
            revision = _request(urls, 'proof', '/revisions', 201, sample_revision(sample, 'main'))
            layout = _request(urls, 'proof', '/layouts', 201, {'revision_id': revision['revision_id']})
            issue_id = layout['issue_id']
            _expect('proof witness', layout['witness'], ['A', 'B'])
            blocked = _request(urls, 'proof', '/revisions', 201, sample_revision(sample, 'unissuable', 'study'))
            no_proof = _request(urls, 'proof', '/layouts', 422, {'revision_id': blocked['revision_id']}, 'no_exact_cover')
            mount = {'station_id': 'bench-1', 'sheet_id': 'trial', 'issue_id': issue_id}
            _request(urls, 'press', '/mounts', 201, mount)
            advice_path = f'/layouts/{issue_id}/advice?sheet_id=trial'
            advice = _request(urls, 'proof', advice_path, 200)
            _expect('blank choices', advice['next_plates'], ['A', 'B', 'C', 'D'])
            late_a = {'sheet_id': 'trial', 'plate_id': advice['next_plates'][0]}
            old_d = {'sheet_id': 'trial', 'plate_id': advice['next_plates'][-1]}
            dead_end = _request(urls, 'press', '/impressions', 422, {'sheet_id': 'trial', 'plate_id': 'E'}, 'no_continuation')
            blank = _request(urls, 'press', '/sheets/trial', 200)
            _expect('blank after rejected E', blank['impressions'], [])
            first = _request(urls, 'press', '/impressions', 201, {'sheet_id': 'trial', 'plate_id': 'C'})
            overlap = _request(urls, 'press', '/impressions', 409, late_a, 'region_conflict')
            partial = _request(urls, 'press', '/sheets/trial', 200)
            _expect('partial surface', partial['surface']['covered'], [1, 3])
            _expect('partial impressions', partial['impressions'], [first])
            unfinished = _request(urls, 'finish', '/products', 409, {'sheet_id': 'trial'}, 'unfinished')
            revised = _request(urls, 'proof', '/revisions', 201, sample_revision(sample, 'revised'))
            new_layout = _request(urls, 'proof', '/layouts', 201, {'revision_id': revised['revision_id']})
            _expect('revised witness', new_layout['witness'], ['F', 'G'])
            second = _request(urls, 'press', '/impressions', 201, old_d)
            _expect('completion regions', second['regions'], [2, 4])
            _expect('second imprint issue', second['issue_id'], issue_id)
            complete_advice = _request(urls, 'proof', advice_path, 200)
            _expect('completed choices', complete_advice['next_plates'], [])
            product = _request(urls, 'finish', '/products', 201, {'sheet_id': 'trial'})
            _expect('actual sequence', [item['plate_id'] for item in product['impressions']], ['C', 'D'])
            _expect('product provenance', (product['issue_id'], product['impressions']), (issue_id, [first, second]))
            _request(urls, 'press', '/unloads', 200, {'station_id': 'bench-1', 'sheet_id': 'trial'})
        with open_workshop(directory) as urls:
            collected = _request(urls, 'finish', f"/products/{product['product_id']}", 200)
            _expect('archived product after reopening', collected, product)
        print(json.dumps({
            'witness': layout['witness'], 'blank_advice': advice['next_plates'],
            'rejected': [no_proof, dead_end, overlap, unfinished],
            'partial_surface': partial['surface'], 'new_issue_id': new_layout['issue_id'],
            'collected': collected,
        }, ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
