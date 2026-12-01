import json
from dataclasses import replace

from catalog.plates import Plate
from catalog.revisions import Revision
from workshop_db import initialize_schema, pack_json, transaction


SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS revisions (
        revision_id INTEGER PRIMARY KEY,
        artwork_id TEXT NOT NULL,
        target TEXT NOT NULL,
        plates TEXT NOT NULL
    )''',
    '''CREATE TABLE IF NOT EXISTS current_artworks (
        artwork_id TEXT PRIMARY KEY,
        revision_id INTEGER NOT NULL REFERENCES revisions(revision_id)
    )''',
)


class RevisionRepository:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        initialize_schema(self.path, SCHEMA)

    def commit_revision(self, draft: Revision):
        with transaction(self.path, write=True) as connection:
            row = connection.execute(
                'INSERT INTO revisions (artwork_id, target, plates) VALUES (?, ?, ?)',
                (draft.artwork_id, pack_json(draft.target),
                 pack_json([plate.document() for plate in draft.plates])),
            )
            revision_id = row.lastrowid
            connection.execute(
                '''INSERT INTO current_artworks (artwork_id, revision_id) VALUES (?, ?)
                   ON CONFLICT(artwork_id) DO UPDATE SET revision_id = excluded.revision_id''',
                (draft.artwork_id, revision_id),
            )
        return replace(draft, revision_id=revision_id)

    def find_revision(self, revision_id):
        with transaction(self.path) as connection:
            row = connection.execute(
                'SELECT * FROM revisions WHERE revision_id = ?', (revision_id,),
            ).fetchone()
        return self._revision(row)

    def find_current(self, artwork_id):
        with transaction(self.path) as connection:
            row = connection.execute(
                '''SELECT revisions.* FROM current_artworks
                   JOIN revisions USING (revision_id)
                   WHERE current_artworks.artwork_id = ?''',
                (artwork_id,),
            ).fetchone()
        return self._revision(row)

    @staticmethod
    def _revision(row):
        if row is None:
            return None
        return Revision(
            row['revision_id'], row['artwork_id'], tuple(json.loads(row['target'])),
            tuple(Plate.from_document(value) for value in json.loads(row['plates'])),
        )
