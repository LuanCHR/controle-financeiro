"""Camada de acesso a dados do app (SQLite).

Decisões de projeto
-------------------
* Valores monetários são guardados em **centavos (INTEGER)**, o que evita erros
  de ponto flutuante (0.1 + 0.2 != 0.3). A API pública sempre recebe e devolve
  valores em reais.
* O *tipo* (receita ou despesa) pertence à **categoria**, não à transação. Assim
  não existe transação inconsistente com a própria categoria.
* A integridade é garantida pelo próprio banco (FOREIGN KEY, CHECK, UNIQUE) e
  reforçada por validações que devolvem mensagens claras (``ValueError``).
* Todas as funções recebem a conexão como parâmetro, o que facilita os testes
  (banco em memória) e deixa o módulo sem estado global.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterable, Sequence
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

KINDS = ("receita", "despesa")

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name  TEXT NOT NULL UNIQUE COLLATE NOCASE,
    kind  TEXT NOT NULL CHECK (kind IN ('receita', 'despesa'))
);

CREATE TABLE IF NOT EXISTS transactions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    date          TEXT    NOT NULL,                      -- ISO 8601: AAAA-MM-DD
    description   TEXT    NOT NULL DEFAULT '',
    amount_cents  INTEGER NOT NULL CHECK (amount_cents > 0),
    category_id   INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS budgets (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id          INTEGER NOT NULL UNIQUE REFERENCES categories(id) ON DELETE CASCADE,
    monthly_limit_cents  INTEGER NOT NULL CHECK (monthly_limit_cents > 0)
);

CREATE INDEX IF NOT EXISTS idx_transactions_date     ON transactions(date);
CREATE INDEX IF NOT EXISTS idx_transactions_category ON transactions(category_id);
"""

_TX_SELECT = """
SELECT t.id, t.date, t.description, t.amount_cents, t.category_id,
       c.name AS category, c.kind
FROM transactions t
JOIN categories c ON c.id = t.category_id
"""


# --------------------------------------------------------------------------- #
# Conexão
# --------------------------------------------------------------------------- #
def default_db_path() -> str:
    """Caminho do banco. Pode ser trocado com a variável de ambiente FINANCE_DB."""
    env = os.environ.get("FINANCE_DB")
    if env:
        return env
    return str(Path(__file__).resolve().parent.parent / "data" / "financas.db")


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Abre (e cria, se preciso) o banco, com chaves estrangeiras ativadas."""
    target = str(db_path) if db_path is not None else default_db_path()
    if target != ":memory:":
        Path(target).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Cria as tabelas caso ainda não existam (idempotente)."""
    with conn:
        conn.executescript(SCHEMA)


def clear_all(conn: sqlite3.Connection) -> None:
    """Apaga todos os dados (usado ao recarregar os dados de exemplo)."""
    with conn:
        conn.execute("DELETE FROM budgets")
        conn.execute("DELETE FROM transactions")
        conn.execute("DELETE FROM categories")
        conn.execute(
            "DELETE FROM sqlite_sequence WHERE name IN ('budgets', 'transactions', 'categories')"
        )


# --------------------------------------------------------------------------- #
# Validações
# --------------------------------------------------------------------------- #
def to_cents(value: Any) -> int:
    """Converte reais em centavos, arredondando para o centavo mais próximo."""
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise ValueError("Valor inválido.") from None
    cents = int(amount * 100)
    if cents <= 0:
        raise ValueError("O valor deve ser maior que zero.")
    return cents


def _iso_date(value: Any) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise ValueError("Data inválida (use o formato AAAA-MM-DD).") from None


def _clean_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        raise ValueError("O nome da categoria não pode ficar vazio.")
    if len(name) > 60:
        raise ValueError("O nome da categoria pode ter no máximo 60 caracteres.")
    return name


def _check_kind(kind: str) -> str:
    if kind not in KINDS:
        raise ValueError("O tipo deve ser 'receita' ou 'despesa'.")
    return kind


# --------------------------------------------------------------------------- #
# Categorias
# --------------------------------------------------------------------------- #
def add_category(conn: sqlite3.Connection, name: str, kind: str) -> int:
    name = _clean_name(name)
    _check_kind(kind)
    try:
        with conn:
            cur = conn.execute("INSERT INTO categories (name, kind) VALUES (?, ?)", (name, kind))
    except sqlite3.IntegrityError:
        raise ValueError(f"Já existe uma categoria chamada '{name}'.") from None
    return int(cur.lastrowid)


def get_category(conn: sqlite3.Connection, category_id: int) -> dict | None:
    row = conn.execute(
        "SELECT id, name, kind FROM categories WHERE id = ?", (category_id,)
    ).fetchone()
    return dict(row) if row else None


def _require_category(conn: sqlite3.Connection, category_id: int) -> dict:
    category = get_category(conn, category_id)
    if category is None:
        raise ValueError("Categoria não encontrada.")
    return category


def list_categories(conn: sqlite3.Connection, kind: str | None = None) -> list[dict]:
    """Lista categorias (receitas primeiro) com a quantidade de transações de cada uma."""
    sql = """
        SELECT c.id, c.name, c.kind, COUNT(t.id) AS n_transactions
        FROM categories c
        LEFT JOIN transactions t ON t.category_id = c.id
    """
    params: tuple = ()
    if kind is not None:
        _check_kind(kind)
        sql += " WHERE c.kind = ?"
        params = (kind,)
    sql += " GROUP BY c.id ORDER BY c.kind DESC, c.name COLLATE NOCASE"
    return [dict(row) for row in conn.execute(sql, params)]


def update_category(conn: sqlite3.Connection, category_id: int, name: str, kind: str) -> None:
    current = _require_category(conn, category_id)
    name = _clean_name(name)
    _check_kind(kind)
    if kind != current["kind"]:
        used = conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE category_id = ?", (category_id,)
        ).fetchone()[0]
        if used:
            raise ValueError(
                "Não é possível mudar o tipo de uma categoria que já possui transações."
            )
    try:
        with conn:
            conn.execute(
                "UPDATE categories SET name = ?, kind = ? WHERE id = ?", (name, kind, category_id)
            )
            if kind == "receita":  # orçamento só faz sentido para despesas
                conn.execute("DELETE FROM budgets WHERE category_id = ?", (category_id,))
    except sqlite3.IntegrityError:
        raise ValueError(f"Já existe uma categoria chamada '{name}'.") from None


def delete_category(conn: sqlite3.Connection, category_id: int) -> None:
    _require_category(conn, category_id)
    used = conn.execute(
        "SELECT COUNT(*) FROM transactions WHERE category_id = ?", (category_id,)
    ).fetchone()[0]
    if used:
        raise ValueError(
            f"Esta categoria possui {used} transação(ões). Exclua ou mude essas transações antes."
        )
    with conn:
        conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))


# --------------------------------------------------------------------------- #
# Transações
# --------------------------------------------------------------------------- #
def _prepare_transaction(
    conn: sqlite3.Connection, tx_date: Any, description: str, amount: Any, category_id: int
) -> tuple[str, str, int, int]:
    _require_category(conn, category_id)
    return _iso_date(tx_date), (description or "").strip(), to_cents(amount), category_id


def add_transaction(
    conn: sqlite3.Connection, tx_date: Any, description: str, amount: Any, category_id: int
) -> int:
    values = _prepare_transaction(conn, tx_date, description, amount, category_id)
    with conn:
        cur = conn.execute(
            "INSERT INTO transactions (date, description, amount_cents, category_id) "
            "VALUES (?, ?, ?, ?)",
            values,
        )
    return int(cur.lastrowid)


def add_transactions(conn: sqlite3.Connection, rows: Iterable[dict]) -> int:
    """Insere várias transações de uma vez (tudo ou nada). Usado pelo seed."""
    known = {c["id"] for c in list_categories(conn)}
    prepared = []
    for row in rows:
        if row["category_id"] not in known:
            raise ValueError("Categoria não encontrada.")
        prepared.append(
            (
                _iso_date(row["date"]),
                (row.get("description") or "").strip(),
                to_cents(row["amount"]),
                row["category_id"],
            )
        )
    with conn:
        conn.executemany(
            "INSERT INTO transactions (date, description, amount_cents, category_id) "
            "VALUES (?, ?, ?, ?)",
            prepared,
        )
    return len(prepared)


def _row_to_transaction(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["amount"] = data.pop("amount_cents") / 100
    return data


def get_transaction(conn: sqlite3.Connection, tx_id: int) -> dict | None:
    row = conn.execute(_TX_SELECT + " WHERE t.id = ?", (tx_id,)).fetchone()
    return _row_to_transaction(row) if row else None


def list_transactions(
    conn: sqlite3.Connection,
    start: Any = None,
    end: Any = None,
    category_ids: Sequence[int] | None = None,
    kind: str | None = None,
) -> list[dict]:
    """Lista transações (mais recentes primeiro), com filtros opcionais.

    ``start`` e ``end`` são inclusivos. ``category_ids=None`` significa "todas";
    uma lista vazia significa "nenhuma" e devolve uma lista vazia.
    """
    clauses: list[str] = []
    params: list[Any] = []
    if start is not None:
        clauses.append("t.date >= ?")
        params.append(_iso_date(start))
    if end is not None:
        clauses.append("t.date <= ?")
        params.append(_iso_date(end))
    if category_ids is not None:
        if len(category_ids) == 0:
            return []
        clauses.append(f"t.category_id IN ({','.join('?' * len(category_ids))})")
        params.extend(category_ids)
    if kind is not None:
        _check_kind(kind)
        clauses.append("c.kind = ?")
        params.append(kind)

    sql = _TX_SELECT
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY t.date DESC, t.id DESC"
    return [_row_to_transaction(row) for row in conn.execute(sql, params)]


def count_transactions(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0])


def update_transaction(
    conn: sqlite3.Connection,
    tx_id: int,
    tx_date: Any,
    description: str,
    amount: Any,
    category_id: int,
) -> None:
    values = _prepare_transaction(conn, tx_date, description, amount, category_id)
    with conn:
        cur = conn.execute(
            "UPDATE transactions SET date = ?, description = ?, amount_cents = ?, "
            "category_id = ? WHERE id = ?",
            (*values, tx_id),
        )
    if cur.rowcount == 0:
        raise ValueError("Transação não encontrada.")


def delete_transaction(conn: sqlite3.Connection, tx_id: int) -> None:
    with conn:
        cur = conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
    if cur.rowcount == 0:
        raise ValueError("Transação não encontrada.")


# --------------------------------------------------------------------------- #
# Orçamentos mensais (um limite por categoria de despesa)
# --------------------------------------------------------------------------- #
def set_budget(conn: sqlite3.Connection, category_id: int, monthly_limit: Any) -> None:
    """Cria ou atualiza o limite mensal de uma categoria de despesa."""
    category = _require_category(conn, category_id)
    if category["kind"] != "despesa":
        raise ValueError("Orçamentos só podem ser definidos para categorias de despesa.")
    cents = to_cents(monthly_limit)
    with conn:
        conn.execute(
            "INSERT INTO budgets (category_id, monthly_limit_cents) VALUES (?, ?) "
            "ON CONFLICT(category_id) DO UPDATE SET monthly_limit_cents = excluded.monthly_limit_cents",
            (category_id, cents),
        )


def list_budgets(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT b.category_id, c.name AS category, b.monthly_limit_cents
        FROM budgets b
        JOIN categories c ON c.id = b.category_id
        ORDER BY c.name COLLATE NOCASE
        """
    )
    result = []
    for row in rows:
        data = dict(row)
        data["monthly_limit"] = data.pop("monthly_limit_cents") / 100
        result.append(data)
    return result


def delete_budget(conn: sqlite3.Connection, category_id: int) -> None:
    with conn:
        conn.execute("DELETE FROM budgets WHERE category_id = ?", (category_id,))
