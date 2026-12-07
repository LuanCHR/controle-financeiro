import random
from datetime import date

import pytest

from conftest import TODAY
from finance import analytics, db, seed


def test_generation_is_deterministic():
    a = seed.generate_transactions(TODAY, 12, random.Random(1))
    b = seed.generate_transactions(TODAY, 12, random.Random(1))
    c = seed.generate_transactions(TODAY, 12, random.Random(2))
    assert a == b
    assert a != c


def test_no_transaction_is_in_the_future_or_outside_the_window():
    rows = seed.generate_transactions(TODAY, 12, random.Random(42))
    assert max(r["date"] for r in rows) <= TODAY
    assert min(r["date"] for r in rows) >= date(2026, 1, 1)


def test_seed_populates_everything(seeded):
    assert {c["name"] for c in db.list_categories(seeded)} == set(
        seed.INCOME_CATEGORIES + seed.EXPENSE_CATEGORIES
    )
    assert len(db.list_budgets(seeded)) == len(seed.BUDGETS)
    df = analytics.transactions_to_df(db.list_transactions(seeded))
    assert len(df) > 300
    assert df["date"].dt.to_period("M").nunique() == 12


def test_seed_data_is_financially_plausible(seeded):
    totals = analytics.summary(analytics.transactions_to_df(db.list_transactions(seeded)))
    assert 0 < totals["taxa_poupanca"] < 0.6  # nem prejuízo permanente, nem poupança irreal


def test_seed_refuses_to_overwrite_existing_data(seeded):
    with pytest.raises(ValueError, match="já possui"):
        seed.seed_database(seeded, today=TODAY)


def test_reset_recreates_the_same_data(seeded):
    before = db.count_transactions(seeded)
    assert seed.seed_database(seeded, today=TODAY, reset=True) == before


def test_months_must_be_positive(conn):
    with pytest.raises(ValueError):
        seed.seed_database(conn, today=TODAY, months=0)
