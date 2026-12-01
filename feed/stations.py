from feed.sheets import SheetBinding
from workshop_http import Problem


def require_free_station(current: SheetBinding | None, station_id: str):
    if current is not None:
        raise Problem(409, 'station_occupied', station_id=station_id, current_sheet=current.sheet_id)


def require_current_sheet(current: SheetBinding | None, station_id: str, sheet_id: str):
    if current is None:
        raise Problem(409, 'station_empty', station_id=station_id)
    if current.sheet_id != sheet_id:
        raise Problem(409, 'wrong_current_sheet', station_id=station_id, current_sheet=current.sheet_id)
    return current
