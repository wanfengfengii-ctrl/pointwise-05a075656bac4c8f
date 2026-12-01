from proof.paired import (allocate_two_stations, build_tickets, canonical_request,
                          normalize_stock, parse_pair_request)
from workshop_db import transaction
from workshop_http import Problem


class PairedRunService:
    """Sign two fixed station tickets out of one frozen issue for one lot."""

    def __init__(self, issues, runs):
        self.issues = issues
        self.runs = runs

    def sign(self, data):
        lot_id, issue_id, sheets, raw_stock = parse_pair_request(data)
        layout = self.issues.get_issued_layout(issue_id)
        if layout is None:
            raise Problem(404, 'issue_not_found', issue_id=issue_id)
        stock = normalize_stock(layout, raw_stock)
        request = canonical_request(issue_id, sheets, stock)
        existing = self.runs.find_run(lot_id)
        if existing is not None:
            if existing['request'] != request:
                raise Problem(409, 'paired_run_conflict', lot_id=lot_id)
            return 200, document(existing)
        allocation = allocate_two_stations(layout, stock)
        if allocation is None:
            raise Problem(409, 'no_paired_solution', lot_id=lot_id, issue_id=issue_id)
        left, right = allocation
        # The winner of this write transaction is the one that signs; a
        # concurrent same-request caller finds the signed run and gets 200.
        with transaction(self.runs.path, write=True) as connection:
            again = self.runs.read_run(connection, lot_id)
            if again is not None:
                if again['request'] != request:
                    raise Problem(409, 'paired_run_conflict', lot_id=lot_id)
                return 200, document(again)
            run = self.runs.record_run(connection, lot_id, issue_id, request, left, right, sheets)
        return 201, document(run)

    def ticket(self, lot_id, station_id):
        run = self.runs.find_run(lot_id)
        if run is None:
            raise Problem(404, 'paired_run_not_found', lot_id=lot_id)
        ticket = next((value for value in run['tickets']
                       if value['station_id'] == station_id), None)
        if ticket is None:
            raise Problem(404, 'paired_ticket_not_found', lot_id=lot_id, station_id=station_id)
        return ticket


def document(run):
    return {
        'pair_id': run['pair_id'],
        'lot_id': run['lot_id'],
        'issue_id': run['issue_id'],
        'policy': run['policy'],
        'tickets': run['tickets'],
    }
