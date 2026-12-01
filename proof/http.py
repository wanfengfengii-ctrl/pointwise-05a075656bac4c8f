from catalog.regions import RegionDomain
from catalog.repository import RevisionRepository
from catalog.revisions import save_revision
from proof.advice import SheetProgress, get_advice
from proof.delivery import encode_issued_layout
from proof.issue import issue_proof
from proof.paired_repository import PairedRunRepository
from proof.paired_service import PairedRunService
from proof.repository import IssuedLayoutRepository
from workshop_http import (Problem, WorkshopHandler, identifier, positive_id, read_peer,
                           run_server, service_arguments)


class ProofService:
    def __init__(self, database, press_url=None):
        self.revisions = RevisionRepository(database)
        self.issues = IssuedLayoutRepository(database)
        self.runs = PairedRunRepository(database)
        self.paired = PairedRunService(self.issues, self.runs)
        self.domain = RegionDomain()
        self.press_url = press_url
        self.revisions.initialize()
        self.issues.initialize()
        self.runs.initialize()

    def require_layout(self, issue_id):
        layout = self.issues.get_issued_layout(issue_id)
        if layout is None:
            raise Problem(404, 'issue_not_found', issue_id=issue_id)
        return layout

    def advice(self, issue_id, query):
        layout = self.require_layout(issue_id)
        if not query:
            return get_advice(layout)
        if set(query) != {'sheet_id'} or len(query['sheet_id']) != 1:
            raise Problem(400, 'invalid_advice_query')
        sheet_id = identifier(query['sheet_id'][0], 'sheet_id')
        snapshot = read_peer(self.press_url, f'/sheets/{sheet_id}')
        return get_advice(layout, SheetProgress.from_snapshot(snapshot))


class ProofHandler(WorkshopHandler):
    def route(self, method, parts, query, data):
        service = self.server.application
        match method, parts:
            case 'POST', ['revisions']:
                revision = save_revision(service.revisions, service.domain, data)
                return 201, revision.document()
            case 'GET', ['artworks', raw_artwork, 'current']:
                artwork = identifier(raw_artwork, 'artwork_id')
                revision = service.revisions.find_current(artwork)
                if revision is None:
                    raise Problem(404, 'artwork_not_found', artwork_id=artwork)
                return 200, {'artwork_id': artwork, 'revision_id': revision.revision_id}
            case 'POST', ['layouts']:
                revision_id = positive_id(data.get('revision_id'), 'revision_id')
                result = issue_proof(service.revisions, service.issues, revision_id)
                if result.status == 'revision_not_found':
                    raise Problem(404, result.status, revision_id=revision_id)
                if result.status == 'no_exact_cover':
                    raise Problem(422, result.status, revision_id=revision_id)
                return 201, encode_issued_layout(result.layout)
            case 'GET', ['layouts', raw_issue]:
                issue_id = positive_id(raw_issue, 'issue_id')
                return 200, encode_issued_layout(service.require_layout(issue_id))
            case 'GET', ['layouts', raw_issue, 'advice']:
                issue_id = positive_id(raw_issue, 'issue_id')
                return 200, service.advice(issue_id, query).document()
            case 'POST', ['paired-runs']:
                return service.paired.sign(data)
            case 'GET', ['paired-runs', raw_lot, 'tickets', raw_station]:
                lot_id = identifier(raw_lot, 'lot_id')
                station_id = identifier(raw_station, 'station_id')
                return 200, service.paired.ticket(lot_id, station_id)
            case _:
                raise Problem(404, 'route_not_found')


def main(argv=None):
    args = service_arguments('Woodblock proof service', 'press', argv)
    run_server(ProofHandler, ProofService(args.db, args.upstream), args.port)


if __name__ == '__main__':
    main()
