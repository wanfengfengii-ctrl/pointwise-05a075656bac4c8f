from dataclasses import dataclass

from catalog.plates import Plate
from catalog.revisions import Revision


@dataclass(frozen=True)
class LayoutDefinition:
    revision_id: int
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

    @classmethod
    def from_document(cls, data):
        return cls(
            data['revision_id'], data['artwork_id'], tuple(data['target']),
            tuple(Plate.from_document(value) for value in data['plates']),
        )


@dataclass(frozen=True)
class IssuedLayout:
    issue_id: int
    definition: LayoutDefinition
    witness: tuple[str, ...]


def freeze_layout(revision: Revision):
    if revision.revision_id is None:
        raise ValueError('a saved revision is required')
    return LayoutDefinition(revision.revision_id, revision.artwork_id, revision.target, revision.plates)
