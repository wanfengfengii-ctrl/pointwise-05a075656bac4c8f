from dataclasses import dataclass

from catalog.regions import RegionDomain, normalize_regions
from workshop_http import Problem, identifier


@dataclass(frozen=True)
class Plate:
    plate_id: str
    regions: tuple[int, ...]

    def document(self):
        return {'plate_id': self.plate_id, 'regions': list(self.regions)}

    @classmethod
    def from_document(cls, data):
        return cls(data['plate_id'], tuple(data['regions']))


def parse_plates(entries, domain: RegionDomain):
    if not isinstance(entries, list) or not entries:
        raise Problem(400, 'invalid_plates')
    plates = {}
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise Problem(400, 'invalid_plate', index=index)
        plate_id = identifier(entry.get('plate_id'), f'plates[{index}].plate_id')
        if plate_id in plates:
            raise Problem(400, 'duplicate_plate', plate_id=plate_id)
        regions = normalize_regions(entry.get('regions'), domain, field=f'plates[{index}].regions')
        plates[plate_id] = Plate(plate_id, regions)
    return tuple(plates[name] for name in sorted(plates))
