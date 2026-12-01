import json
from dataclasses import dataclass

from press.impressions import Impression
from workshop_db import initialize_schema, pack_json


SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS products (
        product_id INTEGER PRIMARY KEY,
        sheet_id TEXT NOT NULL UNIQUE,
        issue_id INTEGER NOT NULL
    )''',
    '''CREATE TABLE IF NOT EXISTS product_impressions (
        product_id INTEGER NOT NULL REFERENCES products(product_id),
        sequence INTEGER NOT NULL CHECK (sequence > 0),
        plate_id TEXT NOT NULL,
        regions TEXT NOT NULL,
        PRIMARY KEY (product_id, sequence)
    )''',
)


@dataclass(frozen=True)
class Product:
    product_id: int
    sheet_id: str
    issue_id: int
    impressions: tuple[Impression, ...]

    def document(self):
        return {
            'product_id': self.product_id,
            'sheet_id': self.sheet_id,
            'issue_id': self.issue_id,
            'impressions': [impression.document() for impression in self.impressions],
        }


class ProductRepository:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        initialize_schema(self.path, SCHEMA)

    def archive(self, connection, sheet_id, issue_id, facts):
        result = connection.execute(
            'INSERT INTO products (sheet_id, issue_id) VALUES (?, ?)', (sheet_id, issue_id),
        )
        product_id = result.lastrowid
        connection.executemany(
            '''INSERT INTO product_impressions (product_id, sequence, plate_id, regions)
               VALUES (?, ?, ?, ?)''',
            [(product_id, fact.sequence, fact.plate_id, pack_json(fact.regions)) for fact in facts],
        )
        return Product(product_id, sheet_id, issue_id, facts)

    def read_product(self, connection, product_id):
        row = connection.execute('SELECT * FROM products WHERE product_id = ?', (product_id,)).fetchone()
        return self._product(connection, row)

    def read_for_sheet(self, connection, sheet_id):
        row = connection.execute('SELECT * FROM products WHERE sheet_id = ?', (sheet_id,)).fetchone()
        return self._product(connection, row)

    @staticmethod
    def _product(connection, row):
        if row is None:
            return None
        rows = connection.execute(
            '''SELECT sequence, plate_id, regions FROM product_impressions
               WHERE product_id = ? ORDER BY sequence''',
            (row['product_id'],),
        )
        facts = tuple(
            Impression(row['sheet_id'], row['issue_id'], detail['plate_id'], detail['sequence'],
                       tuple(json.loads(detail['regions'])))
            for detail in rows
        )
        return Product(row['product_id'], row['sheet_id'], row['issue_id'], facts)
