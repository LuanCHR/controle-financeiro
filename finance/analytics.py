"""Cálculos e análises sobre as transações (pandas).

Todas as funções são **puras**: recebem DataFrames e devolvem DataFrames ou
dicionários, sem tocar no banco. Isso as torna fáceis de testar e de reutilizar.

Convenção do DataFrame de transações (ver ``transactions_to_df``):
``id, date (datetime64), description, amount (R$, float), category, kind``
onde ``kind`` é ``'receita'`` ou ``'despesa'``.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import Any

import pandas as pd

TX_COLUMNS = ["id", "date", "description", "amount", "category", "kind"]
BUDGET_COLUMNS = ["category", "monthly_limit"]

# Limiares do status de orçamento (percentual do limite já consumido)
WARNING_THRESHOLD = 80.0
EXCEEDED_THRESHOLD = 100.0


# --------------------------------------------------------------------------- #
# Conversão
# --------------------------------------------------------------------------- #
def transactions_to_df(rows: Iterable[dict]) -> pd.DataFrame:
    """Lista de dicts (db.list_transactions) -> DataFrame tipado."""
    df = pd.DataFrame(list(rows), columns=TX_COLUMNS)
    df["date"] = pd.to_datetime(df["date"])
    df["amount"] = df["amount"].astype(float)
    return df


def budgets_to_df(rows: Iterable[dict]) -> pd.DataFrame:
    """Lista de dicts (db.list_budgets) -> DataFrame com category e monthly_limit."""
    df = pd.DataFrame(list(rows), columns=["category", "monthly_limit"])
    df["monthly_limit"] = df["monthly_limit"].astype(float)
    return df


def _only(df: pd.DataFrame, kind: str) -> pd.DataFrame:
    return df[df["kind"] == kind]


def month_slice(df: pd.DataFrame, month: str) -> pd.DataFrame:
    """Transações de um mês no formato 'AAAA-MM'."""
    return df[df["date"].dt.to_period("M") == pd.Period(month, "M")]


def available_months(df: pd.DataFrame) -> list[str]:
    """Meses com movimentação ('AAAA-MM'), do mais recente para o mais antigo."""
    if df.empty:
        return []
    return sorted(df["date"].dt.strftime("%Y-%m").unique().tolist(), reverse=True)


# --------------------------------------------------------------------------- #
# Resumos
# --------------------------------------------------------------------------- #
def summary(df: pd.DataFrame) -> dict[str, float | None]:
    """Totais do período. ``taxa_poupanca`` é a fração da receita que sobrou
    (``None`` quando não há receita, pois a razão não está definida)."""
    receitas = float(_only(df, "receita")["amount"].sum())
    despesas = float(_only(df, "despesa")["amount"].sum())
    saldo = receitas - despesas
    return {
        "receitas": receitas,
        "despesas": despesas,
        "saldo": saldo,
        "taxa_poupanca": saldo / receitas if receitas > 0 else None,
    }


def monthly_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Receita, despesa, saldo e saldo acumulado por mês.

    Meses sem nenhuma movimentação entre o primeiro e o último mês também
    aparecem (zerados), para que os gráficos não "pulem" meses.
    """
    columns = ["mes", "receita", "despesa", "saldo", "saldo_acumulado"]
    if df.empty:
        return pd.DataFrame(columns=columns)

    grouped = (
        df.assign(mes=df["date"].dt.to_period("M"))
        .groupby(["mes", "kind"])["amount"]
        .sum()
        .unstack(fill_value=0.0)
        .reindex(columns=["receita", "despesa"], fill_value=0.0)
    )
    full_range = pd.period_range(grouped.index.min(), grouped.index.max(), freq="M")
    grouped = grouped.reindex(full_range, fill_value=0.0)

    out = grouped.copy()
    out["saldo"] = out["receita"] - out["despesa"]
    out["saldo_acumulado"] = out["saldo"].cumsum()
    out.index.name = "mes"
    out = out.reset_index()
    out["mes"] = out["mes"].astype(str)
    return out[columns]


def monthly_averages(monthly: pd.DataFrame) -> dict[str, float]:
    """Média mensal de receitas, despesas e saldo (a partir de ``monthly_summary``)."""
    if monthly.empty:
        return {"receita_media": 0.0, "despesa_media": 0.0, "saldo_medio": 0.0}
    return {
        "receita_media": float(monthly["receita"].mean()),
        "despesa_media": float(monthly["despesa"].mean()),
        "saldo_medio": float(monthly["saldo"].mean()),
    }


def expenses_by_category(df: pd.DataFrame) -> pd.DataFrame:
    """Total gasto por categoria (maior primeiro) e percentual do total de despesas."""
    expenses = _only(df, "despesa")
    if expenses.empty:
        return pd.DataFrame(columns=["category", "total", "pct"])
    out = (
        expenses.groupby("category", as_index=False)["amount"]
        .sum()
        .rename(columns={"amount": "total"})
        .sort_values("total", ascending=False, ignore_index=True)
    )
    out["pct"] = out["total"] / out["total"].sum() * 100
    return out


def top_expenses(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    """As ``n`` maiores despesas individuais."""
    expenses = _only(df, "despesa")
    return (
        expenses.sort_values(["amount", "date"], ascending=[False, False])
        .head(n)[["date", "description", "category", "amount"]]
        .reset_index(drop=True)
    )


# --------------------------------------------------------------------------- #
# Análises de um mês
# --------------------------------------------------------------------------- #
def month_over_month(df: pd.DataFrame, month: str) -> dict[str, dict[str, float | None]]:
    """Compara receitas e despesas do mês com o mês anterior.

    ``variacao_pct`` é ``None`` quando o mês anterior foi zero (variação indefinida).
    """
    current = pd.Period(month, "M")
    previous = current - 1
    periods = df["date"].dt.to_period("M")

    result: dict[str, dict[str, float | None]] = {}
    for kind in ("receita", "despesa"):
        of_kind = df["kind"] == kind
        atual = float(df.loc[of_kind & (periods == current), "amount"].sum())
        anterior = float(df.loc[of_kind & (periods == previous), "amount"].sum())
        variacao = atual - anterior
        result[kind] = {
            "atual": atual,
            "anterior": anterior,
            "variacao": variacao,
            "variacao_pct": variacao / anterior * 100 if anterior else None,
        }
    return result


def budget_status(df: pd.DataFrame, budgets: pd.DataFrame, month: str) -> pd.DataFrame:
    """Quanto de cada orçamento já foi consumido no mês.

    Status: ``ok`` (< 80%), ``atenção`` (80% a 100%) e ``estourado`` (> 100%).
    """
    columns = ["category", "monthly_limit", "spent", "remaining", "pct_used", "status"]
    if budgets.empty:
        return pd.DataFrame(columns=columns)

    spent = _only(month_slice(df, month), "despesa").groupby("category")["amount"].sum()
    out = budgets.copy()
    out["spent"] = out["category"].map(spent).fillna(0.0).astype(float)
    out["remaining"] = out["monthly_limit"] - out["spent"]
    out["pct_used"] = out["spent"] / out["monthly_limit"] * 100
    out["status"] = out["pct_used"].map(_budget_label)
    return out.sort_values("pct_used", ascending=False, ignore_index=True)[columns]


def _budget_label(pct_used: float) -> str:
    if pct_used > EXCEEDED_THRESHOLD:
        return "estourado"
    if pct_used >= WARNING_THRESHOLD:
        return "atenção"
    return "ok"


def month_projection(
    df: pd.DataFrame, month: str, today: date, history_months: int = 3
) -> dict[str, Any]:
    """Projeta as despesas até o fim do mês.

    Para o mês corrente:

    * **com histórico** (``method='historico'``):
      ``projetado = gasto até hoje + média dos últimos meses × fração restante do mês``.
      Evita o viés da projeção linear, já que contas fixas (aluguel, condomínio)
      não caem de forma uniforme ao longo do mês.
    * **sem histórico** (``method='linear'``):
      ``projetado = gasto até hoje / dias decorridos × dias do mês``.

    Para meses já encerrados, o projetado é o próprio gasto.
    """
    period = pd.Period(month, "M")
    today_period = pd.Period(today, "M")
    days_in_month = period.days_in_month

    if period < today_period:
        elapsed = days_in_month
    elif period == today_period:
        elapsed = min(today.day, days_in_month)
    else:
        elapsed = 0

    spent = float(_only(month_slice(df, month), "despesa")["amount"].sum())
    method = "encerrado"
    if elapsed == 0 or elapsed >= days_in_month:
        projected = spent
    else:
        past = _only(df, "despesa")
        past = past[past["date"].dt.to_period("M") < period]
        totals = past.groupby(past["date"].dt.to_period("M"))["amount"].sum().tail(history_months)
        if len(totals):
            method = "historico"
            projected = spent + float(totals.mean()) * (days_in_month - elapsed) / days_in_month
        else:
            method = "linear"
            projected = spent / elapsed * days_in_month

    return {
        "spent": spent,
        "days_elapsed": elapsed,
        "days_in_month": days_in_month,
        "projected": projected,
        "is_projection": period == today_period and elapsed < days_in_month,
        "method": method,
    }


def daily_cumulative_expenses(df: pd.DataFrame, month: str, upto_day: int) -> pd.DataFrame:
    """Despesa acumulada dia a dia (dias 1..upto_day) de um mês."""
    expenses = _only(month_slice(df, month), "despesa")
    per_day = expenses.groupby(expenses["date"].dt.day)["amount"].sum()
    days = list(range(1, upto_day + 1))
    cumulative = per_day.reindex(days, fill_value=0.0).cumsum()
    return pd.DataFrame({"day": days, "cumulative": cumulative.to_numpy(dtype=float)})
