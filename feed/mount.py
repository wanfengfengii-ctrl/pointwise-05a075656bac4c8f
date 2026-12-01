from feed.repository import FeedRepository
from feed.sheets import SheetBinding, SheetStatus, StationPairing
from feed.stations import require_free_station
from workshop_db import transaction
from workshop_http import Problem, read_peer


def fetch_ticket(proof_url, lot_id, station_id):
    """Return the station ticket, or None when the lot is unknown on this side."""
    try:
        return read_peer(proof_url, f'/paired-runs/{lot_id}/tickets/{station_id}')
    except Problem as error:
        if error.status == 404 and error.code == 'paired_run_not_found':
            return None
        if error.status == 404 and error.code == 'paired_ticket_not_found':
            raise Problem(409, 'station_mismatch', lot_id=lot_id,
                          station_id=station_id) from error
        raise


def parse_ticket(document, lot_id, station_id, issue_id, sheet_id):
    try:
        (ticket_lot, ticket_station, ticket_issue, ticket_sheet, policy) = (
            document['lot_id'], document['station_id'], document['issue_id'],
            document['sheet_id'], document['policy'],
        )
        plate_ids = document['plate_ids']
        pair_id = document['pair_id']
    except (KeyError, TypeError, ValueError) as error:
        raise Problem(502, 'invalid_paired_ticket', lot_id=lot_id) from error
    if policy != 'allocated' or type(pair_id) is not int or pair_id < 1:
        raise Problem(409, 'paired_ticket_mismatch', lot_id=lot_id, station_id=station_id)
    if (ticket_lot, ticket_station, ticket_issue, ticket_sheet) != (
            lot_id, station_id, issue_id, sheet_id):
        raise Problem(409, 'paired_ticket_mismatch', lot_id=lot_id, station_id=station_id,
                      sheet_id=sheet_id, issue_id=issue_id)
    if not isinstance(plate_ids, list) or not all(isinstance(value, str) for value in plate_ids):
        raise Problem(502, 'invalid_paired_ticket', lot_id=lot_id)
    return StationPairing(pair_id, lot_id, issue_id, station_id, sheet_id,
                          'allocated', tuple(plate_ids))


def mount_sheet(repository: FeedRepository, fetch_layout, station_id, sheet_id, issue_id,
                *, lot_id=None, proof_url=None, own_station=None):
    pairing = None
    if lot_id is not None:
        if own_station is not None and station_id != own_station:
            raise Problem(409, 'station_mismatch', station_id=station_id, paired_station=own_station)
        ticket = fetch_ticket(proof_url, lot_id, station_id)
        if ticket is None:
            raise Problem(404, 'paired_run_not_found', lot_id=lot_id, station_id=station_id)
        pairing = parse_ticket(ticket, lot_id, station_id, issue_id, sheet_id)
    layout = fetch_layout(issue_id)
    if layout.issue_id != issue_id:
        raise Problem(502, 'issue_delivery_mismatch', issue_id=issue_id)
    with transaction(repository.path, write=True) as connection:
        current = repository.get_current(connection, station_id)
        require_free_station(current, station_id)
        if repository.get_sheet(connection, sheet_id) is not None:
            raise Problem(409, 'sheet_already_used', sheet_id=sheet_id)
        binding = SheetBinding(sheet_id, station_id, layout, SheetStatus.MOUNTED, pairing)
        return repository.insert_mount(connection, binding)
