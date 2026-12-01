from dataclasses import dataclass

from proof.coverage import legal_next_plates
from proof.layout import IssuedLayout
from workshop_http import Problem


@dataclass(frozen=True)
class SheetProgress:
    sheet_id: str
    issue_id: int
    covered: tuple[int, ...]
    mounted: bool
    next_plates: tuple[str, ...] | None = None

    @classmethod
    def from_snapshot(cls, snapshot):
        return cls(
            snapshot['sheet_id'], snapshot['issue_id'],
            tuple(snapshot['surface']['covered']), snapshot['status'] == 'mounted',
            tuple(snapshot['next_plates']) if 'next_plates' in snapshot else None,
        )


@dataclass(frozen=True)
class Advice:
    issue_id: int
    sheet_id: str | None
    covered: tuple[int, ...]
    next_plates: tuple[str, ...]

    def document(self):
        return {
            'issue_id': self.issue_id,
            'sheet_id': self.sheet_id,
            'covered': list(self.covered),
            'next_plates': list(self.next_plates),
        }


def get_advice(layout: IssuedLayout, progress: SheetProgress | None = None):
    if progress is not None:
        if progress.issue_id != layout.issue_id:
            raise Problem(409, 'sheet_issue_mismatch', sheet_issue_id=progress.issue_id)
        if not progress.mounted:
            raise Problem(409, 'sheet_not_mounted', sheet_id=progress.sheet_id)
    covered = () if progress is None else progress.covered
    remaining = set(layout.definition.target).difference(covered)
    if progress is not None and progress.next_plates is not None:
        # A paired sheet's station advice is authoritative; ordinary sheets keep
        # the full-issue scan here and on the press side.
        options = progress.next_plates
    else:
        options = legal_next_plates(remaining, layout.definition.plates)
    return Advice(layout.issue_id, None if progress is None else progress.sheet_id, covered, options)
