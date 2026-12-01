from feed.repository import FeedRepository
from feed.sheets import SheetStatus
from press.impressions import Impression, ImpressionRepository
from press.receipts import build_receipt
from press.surface import Surface, replay_surface
from proof.coverage import find_exact_cover
from proof.layout import IssuedLayout
from workshop_db import transaction
from workshop_http import Problem


def authorize_plate(layout: IssuedLayout, surface: Surface, plate_id: str):
    plate = next((plate for plate in layout.definition.plates if plate.plate_id == plate_id), None)
    if plate is None:
        raise Problem(404, 'plate_not_found', plate_id=plate_id)
    remaining = frozenset(surface.remaining)
    if not set(plate.regions) <= remaining:
        raise Problem(409, 'region_conflict', plate_id=plate_id,
                      regions=sorted(set(plate.regions) - remaining))
    remainder = remaining.difference(plate.regions)
    if find_exact_cover(remainder, layout.definition.plates) is None:
        raise Problem(422, 'no_continuation', plate_id=plate_id, remaining=sorted(remainder))
    return plate


def press_plate(feed: FeedRepository, impressions: ImpressionRepository, sheet_id, plate_id):
    with transaction(feed.path, write=True) as connection:
        binding = feed.get_sheet(connection, sheet_id)
        if binding is None:
            raise Problem(404, 'sheet_not_found', sheet_id=sheet_id)
        if binding.status != SheetStatus.MOUNTED:
            raise Problem(409, 'sheet_not_mounted', sheet_id=sheet_id)
        facts = impressions.read_for_sheet(connection, sheet_id)
        surface = replay_surface(binding.layout.definition.target, facts)
        approved = authorize_plate(binding.layout, surface, plate_id)
        recorded = Impression(sheet_id, binding.layout.issue_id, approved.plate_id, len(facts) + 1, approved.regions)
        impressions.append(connection, recorded)
    return build_receipt(recorded)
