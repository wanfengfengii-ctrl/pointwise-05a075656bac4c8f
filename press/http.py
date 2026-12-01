import argparse
from pathlib import Path

from feed.mount import mount_sheet
from feed.repository import FeedRepository
from feed.unload import unload_sheet
from press.authorize import next_plates, press_plate
from press.impressions import ImpressionRepository
from feed.sheets import SheetStatus
from press.surface import replay_surface
from proof.delivery import decode_issued_layout
from workshop_db import transaction
from workshop_http import (Problem, WorkshopHandler, identifier, loopback_url, positive_id,
                           read_peer, run_server)


class PressService:
    def __init__(self, database, proof_url=None, station_id=None):
        self.proof_url = proof_url
        self.station_id = station_id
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
        surface = replay_surface(target, facts)
        document = {
            **binding.document(),
            'target': list(target),
            'surface': surface.document(),
            'impressions': [fact.document() for fact in facts],
        }
        if binding.paired is not None:
            used = [fact.plate_id for fact in facts]
            choices = ()
            if binding.status == SheetStatus.MOUNTED:
                choices = next_plates(binding.layout, binding.paired, surface, used)
            document['pair_id'] = binding.paired.pair_id
            document['next_plates'] = list(choices)
        return document


class PressHandler(WorkshopHandler):
    def route(self, method, parts, query, data):
        service = self.server.application
        match method, parts:
            case 'POST', ['mounts']:
                station = identifier(data.get('station_id'), 'station_id')
                sheet = identifier(data.get('sheet_id'), 'sheet_id')
                issue_id = positive_id(data.get('issue_id'), 'issue_id')
                lot_id = data.get('lot_id')
                if lot_id is not None:
                    lot_id = identifier(lot_id, 'lot_id')
                binding = mount_sheet(service.feed, service.fetch_layout, station, sheet, issue_id,
                                      lot_id=lot_id, proof_url=service.proof_url,
                                      own_station=service.station_id)
                return 201, binding.document()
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
    parser = argparse.ArgumentParser(description='Woodblock press service')
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--proof', dest='upstream', type=loopback_url, required=True)
    parser.add_argument('--station-id', dest='station_id', default=None)
    args = parser.parse_args(argv)
    station_id = None
    if args.station_id is not None:
        station_id = identifier(args.station_id, 'station_id')
    run_server(PressHandler, PressService(args.db, args.upstream, station_id), args.port)


if __name__ == '__main__':
    main()
