from dataclasses import dataclass
from enum import StrEnum

from proof.layout import IssuedLayout
from workshop_http import Problem


class SheetStatus(StrEnum):
    MOUNTED = 'mounted'
    UNLOADED = 'unloaded'


@dataclass(frozen=True)
class StationPairing:
    """The station's own fixed paired-run ticket, kept beside the binding."""

    pair_id: int
    lot_id: str
    issue_id: int
    station_id: str
    sheet_id: str
    policy: str
    plate_ids: tuple[str, ...]

    def document(self):
        return {
            'pair_id': self.pair_id,
            'lot_id': self.lot_id,
            'issue_id': self.issue_id,
            'station_id': self.station_id,
            'sheet_id': self.sheet_id,
            'policy': self.policy,
            'plate_ids': list(self.plate_ids),
        }

    @classmethod
    def from_document(cls, data):
        if data['policy'] != 'allocated':
            raise Problem(502, 'invalid_stored_pairing', policy=data['policy'])
        return cls(
            data['pair_id'], data['lot_id'], data['issue_id'], data['station_id'],
            data['sheet_id'], data['policy'], tuple(data['plate_ids']),
        )


@dataclass(frozen=True)
class SheetBinding:
    sheet_id: str
    station_id: str
    layout: IssuedLayout
    status: SheetStatus
    paired: StationPairing | None = None

    def document(self):
        return {
            'sheet_id': self.sheet_id,
            'station_id': self.station_id,
            'issue_id': self.layout.issue_id,
            'status': self.status.value,
        }
