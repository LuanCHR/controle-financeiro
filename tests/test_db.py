import sqlite3
from datetime import date, datetime

import pytest

from finance import db


@pytest.fixture
def cats(conn):
    return {
        "salario": db.add_category(conn, "Salário", "receita"),
        "mercado": db.add_category(conn, "Mercado", "despesa"),
        "lazer": db.add_category(conn, "Lazer", "despesa"),
    }


# ----------------------------- valores em centavos ----------------------------- #
@pytest.mark.parametrize(
    "value, cents",
    [(10, 1000), (10.5, 1050), ("19.99", 1999), (0.1 + 0.2, 30), (2.675, 268), (0.01, 1)],
)
def test_to_cents_rounds_to_nearest_cent(value, cents):
    assert db.to_cents(value) == cents


@pytest.mark.parametrize("value", [0, -5, "abc", None, float("nan"), float("inf"), 0.004])
def test_to_cents_rejects_invalid(value):
    with pytest.raises(ValueError):
        db.to_cents(value)


def test_amounts_survive_a_round_trip_without_float_error(conn, cats):
    for _ in range(10):
        db.add_transaction(conn, "2026-01-01", "x", 0.1, cats["mercado"])
    total = sum(t["amount"] for t in db.list_transactions(conn))
    cents = conn.execute("SELECT SUM(amount_cents) FROM transactions").fetchone()[0]
    assert cents == 100  # exatamente R$ 1,00
    assert total == pytest.approx(1.0)


# --------------------------------- categorias --------------------------------- #
def test_add_and_list_categories(conn, cats):
    listed = db.list_categories(conn)
    assert [c["name"] for c in listed] == ["Salário", "Lazer", "Mercado"]  # receitas primeiro
    assert all(c["n_transactions"] == 0 for c in listed)


def test_category_names_are_unique_ignoring_case(conn, cats):
    with pytest.raises(ValueError, match="Já existe"):
        db.add_category(conn, "mercado", "despesa")


@pytest.mark.parametrize("name, kind", [("", "despesa"), ("   ", "despesa"), ("X", "outro")])
def test_add_category_validates_input(conn, name, kind):
    with pytest.raises(ValueError):
        db.add_category(conn, name, kind)


def test_update_category_renames(conn, cats):
    db.update_category(conn, cats["lazer"], "Diversão", "despesa")
    assert db.get_category(conn, cats["lazer"])["name"] == "Diversão"


def test_cannot_change_kind_of_category_with_transactions(conn, cats):
    db.add_transaction(conn, "2026-01-01", "x", 10, cats["mercado"])
    with pytest.raises(ValueError, match="mudar o tipo"):
        db.update_category(conn, cats["mercado"], "Mercado", "receita")


def test_changing_kind_to_receita_drops_budget(conn, cats):
    db.set_budget(conn, cats["lazer"], 300)
    db.update_category(conn, cats["lazer"], "Lazer", "receita")
    assert db.list_budgets(conn) == []


def test_cannot_delete_category_in_use(conn, cats):
    db.add_transaction(conn, "2026-01-01", "x", 10, cats["mercado"])
    with pytest.raises(ValueError, match="possui 1 transação"):
        db.delete_category(conn, cats["mercado"])


def test_delete_unused_category_also_removes_its_budget(conn, cats):
    db.set_budget(conn, cats["lazer"], 300)
    db.delete_category(conn, cats["lazer"])
    assert db.get_category(conn, cats["lazer"]) is None
    assert db.list_budgets(conn) == []


# --------------------------------- transações --------------------------------- #
def test_transaction_crud(conn, cats):
    tx_id = db.add_transaction(conn, date(2026, 3, 10), "  Feira  ", "45.90", cats["mercado"])
    tx = db.get_transaction(conn, tx_id)
    assert tx["description"] == "Feira"
    assert tx["amount"] == pytest.approx(45.90)
    assert (tx["category"], tx["kind"], tx["date"]) == ("Mercado", "despesa", "2026-03-10")

    db.update_transaction(conn, tx_id, "2026-03-11", "Feira livre", 50, cats["lazer"])
    tx = db.get_transaction(conn, tx_id)
    assert (tx["date"], tx["description"], tx["amount"], tx["category"]) == (
        "2026-03-11", "Feira livre", 50.0, "Lazer",
    )

    db.delete_transaction(conn, tx_id)
    assert db.get_transaction(conn, tx_id) is None


def test_add_transaction_accepts_datetime(conn, cats):
    tx_id = db.add_transaction(conn, datetime(2026, 5, 4, 18, 30), "x", 1, cats["mercado"])
    assert db.get_transaction(conn, tx_id)["date"] == "2026-05-04"


@pytest.mark.parametrize("bad_date", ["04/05/2026", "2026-13-01", "", None])
def test_invalid_dates_are_rejected(conn, cats, bad_date):
    with pytest.raises(ValueError, match="Data inválida"):
        db.add_transaction(conn, bad_date, "x", 10, cats["mercado"])


def test_unknown_category_is_rejected(conn):
    with pytest.raises(ValueError, match="Categoria não encontrada"):
        db.add_transaction(conn, "2026-01-01", "x", 10, 999)


def test_update_and_delete_unknown_transaction(conn, cats):
    with pytest.raises(ValueError, match="não encontrada"):
        db.update_transaction(conn, 999, "2026-01-01", "x", 10, cats["mercado"])
    with pytest.raises(ValueError, match="não encontrada"):
        db.delete_transaction(conn, 999)


def test_database_enforces_foreign_keys(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO transactions (date, description, amount_cents, category_id) "
            "VALUES ('2026-01-01', 'x', 100, 999)"
        )


def test_list_transactions_filters(conn, cats):
    db.add_transaction(conn, "2026-01-05", "a", 10, cats["salario"])
    db.add_transaction(conn, "2026-02-05", "b", 20, cats["mercado"])
    db.add_transaction(conn, "2026-03-05", "c", 30, cats["lazer"])

    assert [t["description"] for t in db.list_transactions(conn)] == ["c", "b", "a"]  # mais recente 1º
    assert [t["description"] for t in db.list_transactions(conn, start="2026-02-05")] == ["c", "b"]
    assert [t["description"] for t in db.list_transactions(conn, end="2026-02-05")] == ["b", "a"]
    assert [t["description"] for t in db.list_transactions(conn, kind="despesa")] == ["c", "b"]
    only_lazer = db.list_transactions(conn, category_ids=[cats["lazer"]])
    assert [t["description"] for t in only_lazer] == ["c"]
    assert db.list_transactions(conn, category_ids=[]) == []


def test_bulk_insert_is_all_or_nothing(conn, cats):
    rows = [
        {"date": "2026-01-01", "description": "ok", "amount": 10, "category_id": cats["mercado"]},
        {"date": "2026-01-02", "description": "ruim", "amount": -1, "category_id": cats["mercado"]},
    ]
    with pytest.raises(ValueError):
        db.add_transactions(conn, rows)
    assert db.count_transactions(conn) == 0


# --------------------------------- orçamentos --------------------------------- #
def test_set_budget_upserts(conn, cats):
    db.set_budget(conn, cats["mercado"], 800)
    db.set_budget(conn, cats["mercado"], 950.5)
    assert db.list_budgets(conn) == [
        {"category_id": cats["mercado"], "category": "Mercado", "monthly_limit": 950.5}
    ]


def test_budget_only_for_expense_categories(conn, cats):
    with pytest.raises(ValueError, match="despesa"):
        db.set_budget(conn, cats["salario"], 1000)


def test_delete_budget(conn, cats):
    db.set_budget(conn, cats["mercado"], 800)
    db.delete_budget(conn, cats["mercado"])
    assert db.list_budgets(conn) == []


def test_clear_all(seeded):
    db.clear_all(seeded)
    assert db.list_categories(seeded) == []
    assert db.count_transactions(seeded) == 0
    assert db.list_budgets(seeded) == []
