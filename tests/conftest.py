from datetime import date

import pytest

from finance import db, seed

TODAY = date(2026, 12, 15)


@pytest.fixture
def conn():
    connection = db.connect(":memory:")
    yield connection
    connection.close()


@pytest.fixture
def seeded(conn):
    seed.seed_database(conn, today=TODAY, months=12)
    return conn
