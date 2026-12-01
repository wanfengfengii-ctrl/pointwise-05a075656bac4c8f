from feed.repository import FeedRepository
from feed.sheets import SheetBinding, SheetStatus
from feed.stations import require_free_station
from workshop_db import transaction
from workshop_http import Problem


def mount_sheet(repository: FeedRepository, fetch_layout, station_id, sheet_id, issue_id):
    layout = fetch_layout(issue_id)
    if layout.issue_id != issue_id:
        raise Problem(502, 'issue_delivery_mismatch', issue_id=issue_id)
    with transaction(repository.path, write=True) as connection:
        current = repository.get_current(connection, station_id)
        require_free_station(current, station_id)
        if repository.get_sheet(connection, sheet_id) is not None:
            raise Problem(409, 'sheet_already_used', sheet_id=sheet_id)
        binding = SheetBinding(sheet_id, station_id, layout, SheetStatus.MOUNTED)
        return repository.insert_mount(connection, binding)
