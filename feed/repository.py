import json
from dataclasses import replace

from feed.sheets import SheetBinding, SheetStatus
from proof.delivery import decode_issued_layout, encode_issued_layout
from workshop_db import initialize_schema, pack_json


SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS sheets (
        sheet_id TEXT PRIMARY KEY,
        station_id TEXT NOT NULL,
        layout TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('mounted', 'unloaded'))
    )''',
    '''CREATE UNIQUE INDEX IF NOT EXISTS one_active_sheet_per_station
       ON sheets(station_id) WHERE status = 'mounted' ''',
)


class FeedRepository:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        initialize_schema(self.path, SCHEMA)

    def get_sheet(self, connection, sheet_id):
        row = connection.execute('SELECT * FROM sheets WHERE sheet_id = ?', (sheet_id,)).fetchone()
        return self._binding(row)

    def get_current(self, connection, station_id):
        row = connection.execute(
            "SELECT * FROM sheets WHERE station_id = ? AND status = 'mounted'", (station_id,),
        ).fetchone()
        return self._binding(row)

    def insert_mount(self, connection, binding: SheetBinding):
        connection.execute(
            'INSERT INTO sheets (sheet_id, station_id, layout, status) VALUES (?, ?, ?, ?)',
            (binding.sheet_id, binding.station_id,
             pack_json(encode_issued_layout(binding.layout)), binding.status.value),
        )
        return binding

    def record_unload(self, connection, binding: SheetBinding):
        cursor = connection.execute(
            "UPDATE sheets SET status = 'unloaded' WHERE sheet_id = ? AND status = 'mounted'",
            (binding.sheet_id,),
        )
        if cursor.rowcount != 1:
            raise RuntimeError('expected one mounted sheet to unload')
        return replace(binding, status=SheetStatus.UNLOADED)

    @staticmethod
    def _binding(row):
        if row is None:
            return None
        return SheetBinding(
            row['sheet_id'], row['station_id'], decode_issued_layout(json.loads(row['layout'])),
            SheetStatus(row['status']),
        )
