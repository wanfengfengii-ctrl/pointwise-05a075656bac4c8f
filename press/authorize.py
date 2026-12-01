from feed.repository import FeedRepository
from feed.sheets import SheetStatus
from press.impressions import Impression, ImpressionRepository
from press.receipts import build_receipt
from press.surface import replay_surface
from proof.coverage import find_exact_cover, legal_next_plates
from proof.layout import IssuedLayout
from workshop_db import transaction
from workshop_http import Problem


def find_plate(layout: IssuedLayout, plate_id):
    return next((plate for plate in layout.definition.plates if plate.plate_id == plate_id), None)


def authorize_plate(layout: IssuedLayout, surface, plate_id, pairing=None, used=()):
    plate = find_plate(layout, plate_id)
    if plate is None:
        raise Problem(404, 'plate_not_found', plate_id=plate_id)
    remaining = frozenset(surface.remaining)
    used = frozenset(used)
    if pairing is not None:
        issued = frozenset(pairing.plate_ids)
        if plate_id not in issued:
            raise Problem(409, 'plate_not_allocated', plate_id=plate_id,
                          station_id=pairing.station_id)
        if plate_id in used:
            raise Problem(409, 'plate_repeated', plate_id=plate_id,
                          station_id=pairing.station_id)
    if not set(plate.regions) <= remaining:
        raise Problem(409, 'region_conflict', plate_id=plate_id,
                      regions=sorted(set(plate.regions) - remaining))
    remainder = remaining.difference(plate.regions)
    if pairing is None:
        if find_exact_cover(remainder, layout.definition.plates) is None:
            raise Problem(422, 'no_continuation', plate_id=plate_id, remaining=sorted(remainder))
        return plate
    spare = tuple(other for other in layout.definition.plates
                  if other.plate_id in pairing.plate_ids
                  and other.plate_id not in used and other.plate_id != plate_id)
    if find_exact_cover(remainder, spare) is None:
        raise Problem(409, 'unreachable_from_ticket', plate_id=plate_id,
                      station_id=pairing.station_id, remaining=sorted(remainder))
    return plate


def next_plates(layout: IssuedLayout, pairing, surface, used=()):
    """Every plate a station may press next and still finish along its rights."""
    if surface.remaining == ():
        return ()
    if pairing is None:
        return legal_next_plates(surface.remaining, layout.definition.plates)
    used = frozenset(used)
    spare = frozenset(pairing.plate_ids).difference(used)
    options = []
    for plate in layout.definition.plates:
        if plate.plate_id not in spare:
            continue
        if not set(plate.regions) <= set(surface.remaining):
            continue
        remainder = set(surface.remaining) - set(plate.regions)
        rest = tuple(other for other in layout.definition.plates
                     if other.plate_id in spare.difference({plate.plate_id}))
        if find_exact_cover(tuple(remainder), rest) is not None:
            options.append(plate.plate_id)
    return tuple(sorted(options))


def press_plate(feed: FeedRepository, impressions: ImpressionRepository, sheet_id, plate_id):
    with transaction(feed.path, write=True) as connection:
        binding = feed.get_sheet(connection, sheet_id)
        if binding is None:
            raise Problem(404, 'sheet_not_found', sheet_id=sheet_id)
        if binding.status != SheetStatus.MOUNTED:
            raise Problem(409, 'sheet_not_mounted', sheet_id=sheet_id)
        facts = impressions.read_for_sheet(connection, sheet_id)
        surface = replay_surface(binding.layout.definition.target, facts)
        approved = authorize_plate(binding.layout, surface, plate_id, binding.paired,
                                   [fact.plate_id for fact in facts])
        recorded = Impression(sheet_id, binding.layout.issue_id, approved.plate_id,
                              len(facts) + 1, approved.regions)
        impressions.append(connection, recorded)
    return build_receipt(recorded)
