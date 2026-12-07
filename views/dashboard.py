"""Tela do dashboard: visão geral do período e análise de um mês em foco."""

from __future__ import annotations

import sqlite3
from datetime import date

import pandas as pd
import streamlit as st

from finance import analytics, charts, db, ui
from finance import formatting as fmt

STATUS_LABELS = {"ok": "Dentro do limite", "atenção": "Atenção", "estourado": "Estourado"}
NEUTRAL = "#9AA3AF"  # marcador dos totais que não são receita nem despesa


def render(conn: sqlite3.Connection) -> None:
    ui.show_flash()

    df = analytics.transactions_to_df(db.list_transactions(conn))
    if df.empty:
        ui.page_header("Dashboard")
        ui.empty_state(conn)
        return

    first = fmt.month_label(df["date"].min().strftime("%Y-%m"))
    last = fmt.month_label(df["date"].max().strftime("%Y-%m"))
    ui.page_header("Dashboard", f"Receitas, despesas e orçamentos de {first} a {last}.")

    overview_tab, month_tab = st.tabs(["Visão geral", "Mês em foco"])
    with overview_tab:
        _overview(df)
    with month_tab:
        _month_focus(conn, df)


# --------------------------------------------------------------------------- #
# Visão geral (período + categorias filtráveis)
# --------------------------------------------------------------------------- #
def _overview(df: pd.DataFrame) -> None:
    first, last = df["date"].min().date(), df["date"].max().date()
    col_period, col_categories = st.columns([2, 3])
    period = col_period.date_input(
        "Período", value=(first, last), min_value=first, max_value=last, format="DD/MM/YYYY"
    )
    categories = col_categories.multiselect(
        "Categorias", sorted(df["category"].unique()), placeholder="Todas as categorias"
    )

    if not (isinstance(period, tuple) and len(period) == 2):
        st.info("Selecione a data inicial e a data final do período.")
        return
    start, end = period
    view = df[
        (df["date"] >= pd.Timestamp(start)) & (df["date"] < pd.Timestamp(end) + pd.Timedelta(days=1))
    ]
    if categories:
        view = view[view["category"].isin(categories)]
    if view.empty:
        st.info("Nenhuma transação com esses filtros.")
        return

    totals = analytics.summary(view)
    monthly = analytics.monthly_summary(view)
    averages = analytics.monthly_averages(monthly)
    rate = totals["taxa_poupanca"]

    ui.kpi_strip(
        [
            {
                "label": "Receitas",
                "value": fmt.brl(totals["receitas"]),
                "note": f"média de {fmt.brl(averages['receita_media'])} por mês",
                "swatch": charts.COLORS["receita"],
            },
            {
                "label": "Despesas",
                "value": fmt.brl(totals["despesas"]),
                "note": f"média de {fmt.brl(averages['despesa_media'])} por mês",
                "swatch": charts.COLORS["despesa"],
            },
            {
                "label": "Saldo",
                "value": fmt.brl(totals["saldo"]),
                "note": f"média de {fmt.brl(averages['saldo_medio'])} por mês",
                "swatch": NEUTRAL,
            },
            {
                "label": "Taxa de poupança",
                "value": fmt.pct(rate * 100) if rate is not None else "—",
                "note": "parcela da receita que sobrou",
                "swatch": NEUTRAL,
                "help": "Saldo dividido pelas receitas do período.",
            },
        ]
    )

    left, right = st.columns([3, 2])
    with left, st.container(key="panel_monthly"):
        ui.panel_title("Receitas e despesas por mês")
        st.plotly_chart(charts.monthly_bars(monthly), width="stretch", config=charts.CONFIG)
    with right, st.container(key="panel_category"):
        ui.panel_title("Despesas por categoria", "Quanto cada categoria pesou no período.")
        by_category = analytics.expenses_by_category(view)
        if by_category.empty:
            st.info("Sem despesas no período.")
        else:
            st.plotly_chart(
                charts.category_bars(by_category), width="stretch", config=charts.CONFIG
            )

    left, right = st.columns([3, 2])
    with left, st.container(key="panel_balance"):
        ui.panel_title("Saldo acumulado", "Soma de tudo que entrou menos tudo que saiu, mês a mês.")
        st.plotly_chart(charts.balance_line(monthly), width="stretch", config=charts.CONFIG)
    with right, st.container(key="panel_top"):
        ui.panel_title("Cinco maiores gastos")
        top = analytics.top_expenses(view, 5)
        if top.empty:
            st.info("Sem despesas no período.")
        else:
            st.dataframe(
                top,
                hide_index=True,
                width="stretch",
                column_config={
                    "date": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
                    "description": "Descrição",
                    "category": "Categoria",
                    "amount": st.column_config.NumberColumn("Valor", format="R$ %.2f"),
                },
            )


# --------------------------------------------------------------------------- #
# Mês em foco (comparação, orçamento e projeção)
# --------------------------------------------------------------------------- #
def _delta_cell(item: dict, previous_label: str, higher_is_better: bool) -> dict[str, str]:
    """Nota de comparação com o mês anterior (vazia quando a variação é indefinida)."""
    change = item["variacao_pct"]
    if change is None:
        return {}
    note = f"{fmt.pct(change, signed=True)} sobre {previous_label}"
    if round(change, 1) == 0:
        return {"note": note}
    return {"note": note, "tone": "good" if (change > 0) == higher_is_better else "bad"}


def _month_focus(conn: sqlite3.Connection, df: pd.DataFrame) -> None:
    months = analytics.available_months(df)
    # Abre no último mês já encerrado: o mês corrente ainda está incompleto.
    current = date.today().strftime("%Y-%m")
    default = next((i for i, m in enumerate(months) if m < current), 0)
    month = st.selectbox("Mês", months, index=default, format_func=fmt.month_label)

    mom = analytics.month_over_month(df, month)
    projection = analytics.month_projection(df, month, date.today())
    income, expense = mom["receita"], mom["despesa"]
    balance = income["atual"] - expense["atual"]
    previous = fmt.month_label(str(pd.Period(month, "M") - 1))

    # Comparar um mês em andamento com o mês anterior inteiro seria enganoso.
    in_progress = projection["is_projection"]
    income_note = {"note": "mês em andamento"} if in_progress else _delta_cell(income, previous, True)
    expense_note = {"note": "mês em andamento"} if in_progress else _delta_cell(expense, previous, False)

    if in_progress:
        how = (
            "Gasto até hoje mais a média das despesas dos últimos meses para os dias que faltam."
            if projection["method"] == "historico"
            else "Gasto até hoje dividido pelos dias decorridos, vezes os dias do mês."
        )
        last_cell = {
            "label": "Despesas projetadas",
            "value": fmt.brl(projection["projected"]),
            "note": "estimativa para o fim do mês",
            "swatch": charts.COLORS["despesa"],
            "help": how,
        }
    else:
        last_cell = {
            "label": "Gasto médio por dia",
            "value": fmt.brl(projection["spent"] / projection["days_in_month"]),
            "note": f"em {projection['days_in_month']} dias",
            "swatch": NEUTRAL,
        }

    saldo_note = (
        f"taxa de poupança de {fmt.pct(balance / income['atual'] * 100)}"
        if income["atual"] > 0
        else "sem receitas no mês"
    )
    ui.kpi_strip(
        [
            {
                "label": "Receitas",
                "value": fmt.brl(income["atual"]),
                "swatch": charts.COLORS["receita"],
                **income_note,
            },
            {
                "label": "Despesas",
                "value": fmt.brl(expense["atual"]),
                "swatch": charts.COLORS["despesa"],
                **expense_note,
            },
            {"label": "Saldo do mês", "value": fmt.brl(balance), "note": saldo_note, "swatch": NEUTRAL},
            last_cell,
        ]
    )

    with st.container(key="panel_budget"):
        ui.panel_title(
            "Orçamento do mês",
            "O trilho cinza é o limite de cada categoria; a barra que passa dele estourou.",
        )
        budgets = analytics.budgets_to_df(db.list_budgets(conn))
        status = analytics.budget_status(df, budgets, month)
        if status.empty:
            st.info("Nenhum orçamento definido. Crie limites em **Categorias e orçamentos**.")
        else:
            left, right = st.columns([5, 4])
            with left:
                st.plotly_chart(
                    charts.budget_bars(status), width="stretch", config=charts.CONFIG
                )
            with right:
                table = status.assign(status=status["status"].map(STATUS_LABELS))
                st.dataframe(
                    table[["category", "spent", "monthly_limit", "remaining", "status"]],
                    hide_index=True,
                    width="stretch",
                    column_config={
                        "category": "Categoria",
                        "spent": st.column_config.NumberColumn("Gasto", format="R$ %.2f"),
                        "monthly_limit": st.column_config.NumberColumn("Limite", format="R$ %.2f"),
                        "remaining": st.column_config.NumberColumn("Restante", format="R$ %.2f"),
                        "status": "Situação",
                    },
                )
            exceeded = status.loc[status["status"] == "estourado", "category"].tolist()
            if exceeded:
                st.warning("Orçamento estourado em: " + ", ".join(exceeded) + ".")

    with st.container(key="panel_daily"):
        ui.panel_title(
            "Gasto acumulado no mês",
            "Quanto já foi gasto a cada dia"
            + (", com a projeção até o fim do mês." if in_progress else "."),
        )
        last_day = projection["days_elapsed"] if in_progress else projection["days_in_month"]
        daily = analytics.daily_cumulative_expenses(df, month, last_day)
        st.plotly_chart(
            charts.daily_cumulative(daily, projection), width="stretch", config=charts.CONFIG
        )
