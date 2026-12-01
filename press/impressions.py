import json
from dataclasses import dataclass

from workshop_db import initialize_schema, pack_json


SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS impressions (
        sheet_id TEXT NOT NULL REFERENCES sheets(sheet_id),
        issue_id INTEGER NOT NULL,
        plate_id TEXT NOT NULL,
        sequence INTEGER NOT NULL CHECK (sequence > 0),
        regions TEXT NOT NULL,
        PRIMARY KEY (sheet_id, sequence)
    )''',
)


@dataclass(frozen=True)
class Impression:
    sheet_id: str
    issue_id: int
    plate_id: str
    sequence: int
    regions: tuple[int, ...]

    def document(self):
        return {
            'sheet_id': self.sheet_id,
            'issue_id': self.issue_id,
            'plate_id': self.plate_id,
            'sequence': self.sequence,
            'regions': list(self.regions),
        }

    @classmethod
    def from_document(cls, data):
        return cls(data['sheet_id'], data['issue_id'], data['plate_id'], data['sequence'], tuple(data['regions']))


class ImpressionRepository:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        initialize_schema(self.path, SCHEMA)

    def append(self, connection, impression: Impression):
        connection.execute(
            '''INSERT INTO impressions (sheet_id, issue_id, plate_id, sequence, regions)
               VALUES (?, ?, ?, ?, ?)''',
            (impression.sheet_id, impression.issue_id, impression.plate_id,
             impression.sequence, pack_json(impression.regions)),
        )

    def read_for_sheet(self, connection, sheet_id):
        rows = connection.execute(
            'SELECT * FROM impressions WHERE sheet_id = ? ORDER BY sequence', (sheet_id,),
        )
        return tuple(
            Impression(row['sheet_id'], row['issue_id'], row['plate_id'], row['sequence'],
                       tuple(json.loads(row['regions'])))
            for row in rows
        )
