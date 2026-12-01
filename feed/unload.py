from feed.repository import FeedRepository
from feed.stations import require_current_sheet
from workshop_db import transaction


def unload_sheet(repository: FeedRepository, station_id, sheet_id):
    with transaction(repository.path, write=True) as connection:
        current = repository.get_current(connection, station_id)
        binding = require_current_sheet(current, station_id, sheet_id)
        return repository.record_unload(connection, binding)
