from feed.mount import mount_sheet
from feed.repository import FeedRepository
from feed.unload import unload_sheet
from press.authorize import press_plate
from press.impressions import ImpressionRepository
from press.surface import replay_surface
from proof.delivery import decode_issued_layout
from workshop_db import transaction
from workshop_http import Problem, WorkshopHandler, identifier, positive_id, read_peer, run_server, service_arguments


class PressService:
    def __init__(self, database, proof_url=None):
        self.proof_url = proof_url
        self.feed = FeedRepository(database)
        self.impressions = ImpressionRepository(database)
        self.feed.initialize()
        self.impressions.initialize()

    def fetch_layout(self, issue_id):
        document = read_peer(self.proof_url, f'/layouts/{issue_id}')
        try:
            return decode_issued_layout(document)
        except (KeyError, TypeError, ValueError) as error:
            raise Problem(502, 'invalid_issue_delivery', issue_id=issue_id) from error

    def read_sheet(self, sheet_id):
        with transaction(self.feed.path) as connection:
            binding = self.feed.get_sheet(connection, sheet_id)
            if binding is None:
                raise Problem(404, 'sheet_not_found', sheet_id=sheet_id)
            facts = self.impressions.read_for_sheet(connection, sheet_id)
        target = binding.layout.definition.target
        return {
            **binding.document(),
            'target': list(target),
            'surface': replay_surface(target, facts).document(),
            'impressions': [fact.document() for fact in facts],
        }


class PressHandler(WorkshopHandler):
    def route(self, method, parts, query, data):
        service = self.server.application
        match method, parts:
            case 'POST', ['mounts']:
                station = identifier(data.get('station_id'), 'station_id')
                sheet = identifier(data.get('sheet_id'), 'sheet_id')
                issue_id = positive_id(data.get('issue_id'), 'issue_id')
                return 201, mount_sheet(service.feed, service.fetch_layout, station, sheet, issue_id).document()
            case 'POST', ['unloads']:
                station = identifier(data.get('station_id'), 'station_id')
                sheet = identifier(data.get('sheet_id'), 'sheet_id')
                return 200, unload_sheet(service.feed, station, sheet).document()
            case 'POST', ['impressions']:
                sheet = identifier(data.get('sheet_id'), 'sheet_id')
                plate = identifier(data.get('plate_id'), 'plate_id')
                receipt = press_plate(service.feed, service.impressions, sheet, plate)
                return 201, receipt.document()
            case 'GET', ['sheets', raw_sheet]:
                sheet = identifier(raw_sheet, 'sheet_id')
                return 200, service.read_sheet(sheet)
            case _:
                raise Problem(404, 'route_not_found')


def main(argv=None):
    args = service_arguments('Woodblock press service', 'proof', argv)
    run_server(PressHandler, PressService(args.db, args.upstream), args.port)


if __name__ == '__main__':
    main()
