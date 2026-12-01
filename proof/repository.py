import json

from proof.layout import IssuedLayout, LayoutDefinition
from workshop_db import initialize_schema, pack_json, transaction


SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS issued_layouts (
        issue_id INTEGER PRIMARY KEY,
        revision_id INTEGER NOT NULL REFERENCES revisions(revision_id),
        definition TEXT NOT NULL,
        witness TEXT NOT NULL
    )''',
)


class IssuedLayoutRepository:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        initialize_schema(self.path, SCHEMA)

    def record_issue(self, definition: LayoutDefinition, witness: tuple[str, ...]):
        with transaction(self.path, write=True) as connection:
            inserted = connection.execute(
                'INSERT INTO issued_layouts (revision_id, definition, witness) VALUES (?, ?, ?)',
                (definition.revision_id, pack_json(definition.document()), pack_json(witness)),
            )
            issue_id = inserted.lastrowid
        return IssuedLayout(issue_id, definition, witness)

    def get_issued_layout(self, issue_id):
        with transaction(self.path) as connection:
            row = connection.execute(
                'SELECT definition, witness FROM issued_layouts WHERE issue_id = ?',
                (issue_id,),
            ).fetchone()
        if row is None:
            return None
        definition = LayoutDefinition.from_document(json.loads(row['definition']))
        return IssuedLayout(issue_id, definition, tuple(json.loads(row['witness'])))
