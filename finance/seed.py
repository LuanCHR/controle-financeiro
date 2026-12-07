"""Gerador de dados de exemplo (determinístico) para demonstrar o app.

Uso:
    python -m finance.seed             # popula o banco padrão (se estiver vazio)
    python -m finance.seed --reset     # apaga tudo e recria os dados de exemplo
    python -m finance.seed --db meu.db --months 6
"""

from __future__ import annotations

import argparse
import calendar
import random
import sqlite3
from datetime import date

from finance import db

INCOME_CATEGORIES = ["Salário", "Freelance", "Investimentos"]
EXPENSE_CATEGORIES = [
    "Moradia",
    "Alimentação",
    "Transporte",
    "Lazer",
    "Saúde",
    "Educação",
    "Assinaturas",
    "Compras",
]

# Limite mensal por categoria (alguns são apertados de propósito, para que o
# dashboard mostre orçamentos em "atenção" e "estourados").
BUDGETS = {
    "Moradia": 2200,
    "Alimentação": 1200,
    "Transporte": 500,
    "Lazer": 400,
    "Saúde": 450,
    "Educação": 200,
    "Assinaturas": 80,
    "Compras": 400,
}


def _shift_month(first_day: date, offset: int) -> date:
    index = first_day.year * 12 + (first_day.month - 1) + offset
    return date(index // 12, index % 12 + 1, 1)


def generate_transactions(today: date, months: int, rng: random.Random) -> list[dict]:
    """Gera as transações dos últimos ``months`` meses (até ``today``).

    Cada item tem ``date, description, amount, category`` (nome da categoria).
    """
    rows: list[dict] = []

    for back in range(months - 1, -1, -1):
        first = _shift_month(today.replace(day=1), -back)
        last_day = calendar.monthrange(first.year, first.month)[1]
        raise_factor = 1.0 if (months - 1 - back) < months // 2 else 1.06  # reajuste no meio

        def add(day: int, description: str, amount: float, category: str) -> None:
            day = min(max(day, 1), last_day)
            rows.append(
                {
                    "date": first.replace(day=day),
                    "description": description,
                    "amount": round(amount, 2),
                    "category": category,
                }
            )

        def day() -> int:
            return rng.randint(1, last_day)

        # Receitas
        add(5, "Salário", 5800 * raise_factor, "Salário")
        if rng.random() < 0.55:
            add(rng.randint(10, 25), "Projeto freelance", rng.randrange(40, 150) * 10, "Freelance")
        add(28, "Rendimentos", rng.uniform(70, 170), "Investimentos")

        # Moradia
        add(10, "Aluguel", 1500, "Moradia")
        add(12, "Condomínio", 380, "Moradia")
        add(15, "Conta de luz", rng.uniform(110, 190), "Moradia")
        add(18, "Internet", 99.90, "Moradia")

        # Alimentação
        for _ in range(rng.randint(3, 4)):
            add(day(), "Supermercado", rng.uniform(150, 350), "Alimentação")
        for _ in range(rng.randint(5, 8)):
            add(day(), rng.choice(["iFood", "Restaurante", "Padaria"]), rng.uniform(30, 80), "Alimentação")

        # Transporte
        for _ in range(2):
            add(day(), "Combustível", rng.uniform(150, 220), "Transporte")
        for _ in range(rng.randint(3, 6)):
            add(day(), "Uber", rng.uniform(15, 45), "Transporte")

        # Lazer
        for _ in range(rng.randint(2, 4)):
            add(day(), rng.choice(["Cinema", "Show", "Bar com amigos", "Parque"]), rng.uniform(40, 220), "Lazer")

        # Saúde
        add(8, "Plano de saúde", 289.90, "Saúde")
        for _ in range(rng.randint(1, 2)):
            add(day(), "Farmácia", rng.uniform(30, 120), "Saúde")

        # Educação
        add(20, "Curso online", 99.90, "Educação")
        if rng.random() < 0.3:
            add(day(), "Livro técnico", rng.uniform(60, 120), "Educação")

        # Assinaturas
        add(3, "Streaming de vídeo", 39.90, "Assinaturas")
        add(4, "Streaming de música", 21.90, "Assinaturas")

        # Compras
        for _ in range(rng.randint(0, 3)):
            add(
                day(),
                rng.choice(["Roupas", "Eletrônicos", "Casa e decoração"]),
                rng.uniform(50, 400),
                "Compras",
            )

    return [row for row in rows if row["date"] <= today]


def seed_database(
    conn: sqlite3.Connection,
    today: date | None = None,
    months: int = 12,
    rng_seed: int = 42,
    reset: bool = False,
) -> int:
    """Popula o banco com categorias, orçamentos e transações de exemplo.

    Devolve a quantidade de transações criadas. Se já houver transações e
    ``reset`` for falso, levanta ``ValueError`` para não misturar com dados reais.
    """
    if months < 1:
        raise ValueError("months deve ser pelo menos 1.")
    if db.count_transactions(conn) and not reset:
        raise ValueError("O banco já possui transações. Use reset=True para recriar.")
    if reset:
        db.clear_all(conn)

    today = today or date.today()
    category_ids = {name: db.add_category(conn, name, "receita") for name in INCOME_CATEGORIES}
    category_ids |= {name: db.add_category(conn, name, "despesa") for name in EXPENSE_CATEGORIES}

    for name, limit in BUDGETS.items():
        db.set_budget(conn, category_ids[name], limit)

    rows = generate_transactions(today, months, random.Random(rng_seed))
    for row in rows:
        row["category_id"] = category_ids[row.pop("category")]
    return db.add_transactions(conn, rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Popula o banco com dados de exemplo.")
    parser.add_argument("--db", help="caminho do arquivo SQLite (padrão: data/financas.db)")
    parser.add_argument("--months", type=int, default=12, help="quantidade de meses (padrão: 12)")
    parser.add_argument("--reset", action="store_true", help="apaga os dados existentes antes")
    args = parser.parse_args()

    conn = db.connect(args.db)
    try:
        total = seed_database(conn, months=args.months, reset=args.reset)
    except ValueError as error:
        raise SystemExit(f"Erro: {error}") from None
    print(f"{total} transações de exemplo criadas em {args.db or db.default_db_path()}.")


if __name__ == "__main__":
    main()
