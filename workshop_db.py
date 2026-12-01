import json
import sqlite3
from contextlib import contextmanager


@contextmanager
def transaction(path, *, write=False):
    connection = sqlite3.connect(path, timeout=5, isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute('PRAGMA foreign_keys = ON')
        with connection:
            connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield connection
    finally:
        connection.close()


def initialize_schema(path, statements):
    with transaction(path, write=True) as connection:
        for statement in statements:
            connection.execute(statement)


def pack_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
