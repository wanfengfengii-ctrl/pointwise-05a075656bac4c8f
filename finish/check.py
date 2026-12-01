from dataclasses import dataclass

from press.impressions import Impression
from press.surface import replay_surface


@dataclass(frozen=True)
class Inspection:
    status: str
    remaining: tuple[int, ...] = ()


def check_sheet(sheet_id, issue_id, target: tuple[int, ...], facts: tuple[Impression, ...]):
    for position, impression in enumerate(facts, start=1):
        if (impression.sheet_id != sheet_id or impression.issue_id != issue_id
                or type(impression.sequence) is not int or impression.sequence != position
                or not impression.regions or any(type(region) is not int for region in impression.regions)):
            return Inspection('invalid_impressions')
    target_regions = set(target)
    if not target_regions or any(type(region) is not int for region in target):
        return Inspection('invalid_impressions')
    surface = replay_surface(target, facts)
    for region, count in surface.counts:
        if region not in target_regions or count != 1:
            return Inspection('invalid_impressions')
    if surface.remaining:
        return Inspection('unfinished', surface.remaining)
    return Inspection('complete')
