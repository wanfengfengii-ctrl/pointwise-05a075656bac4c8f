import json

from proof.paired import build_tickets, ticket_for
from workshop_db import initialize_schema, pack_json, transaction


SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS paired_runs (
        pair_id INTEGER PRIMARY KEY,
        lot_id TEXT NOT NULL UNIQUE,
        issue_id INTEGER NOT NULL,
        request TEXT NOT NULL,
        policy TEXT NOT NULL,
        tickets TEXT NOT NULL
    )''',
)


class PairedRunRepository:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        initialize_schema(self.path, SCHEMA)

    def read_run(self, connection, lot_id):
        row = connection.execute(
            'SELECT * FROM paired_runs WHERE lot_id = ?', (lot_id,),
        ).fetchone()
        if row is None:
            return None
        return {
            'pair_id': row['pair_id'],
            'lot_id': row['lot_id'],
            'issue_id': row['issue_id'],
            'request': json.loads(row['request']),
            'policy': row['policy'],
            'tickets': json.loads(row['tickets']),
        }

    def find_run(self, lot_id):
        with transaction(self.path) as connection:
            return self.read_run(connection, lot_id)

    def record_run(self, connection, lot_id, issue_id, request, left, right, sheets):
        draft = build_tickets(0, lot_id, issue_id, sheets, left, right)
        inserted = connection.execute(
            '''INSERT INTO paired_runs (lot_id, issue_id, request, policy, tickets)
               VALUES (?, ?, ?, ?, ?)''',
            (lot_id, issue_id, pack_json(request), 'allocated', pack_json(draft)),
        )
        pair_id = inserted.lastrowid
        tickets = build_tickets(pair_id, lot_id, issue_id, sheets, left, right)
        connection.execute(
            'UPDATE paired_runs SET tickets = ? WHERE pair_id = ?',
            (pack_json(tickets), pair_id),
        )
        return {
            'pair_id': pair_id, 'lot_id': lot_id, 'issue_id': issue_id,
            'request': request, 'policy': 'allocated', 'tickets': tickets,
        }
