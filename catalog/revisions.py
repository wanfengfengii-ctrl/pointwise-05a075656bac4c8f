from dataclasses import dataclass

from catalog.plates import Plate, parse_plates
from catalog.regions import RegionDomain, normalize_regions
from workshop_http import identifier


@dataclass(frozen=True)
class Revision:
    revision_id: int | None
    artwork_id: str
    target: tuple[int, ...]
    plates: tuple[Plate, ...]

    def document(self):
        return {
            'revision_id': self.revision_id,
            'artwork_id': self.artwork_id,
            'target': list(self.target),
            'plates': [plate.document() for plate in self.plates],
        }


def save_revision(repository, domain: RegionDomain, data):
    artwork_id = identifier(data.get('artwork_id'), 'artwork_id')
    target = normalize_regions(data.get('target'), domain, field='target')
    plates = parse_plates(data.get('plates'), domain)
    draft = Revision(None, artwork_id, target, plates)
    return repository.commit_revision(draft)
