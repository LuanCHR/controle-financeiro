from datetime import date

import pandas as pd
import pytest

from finance import analytics as an


def make_df(rows):
    """rows: (data, tipo, categoria, valor)"""
    return an.transactions_to_df(
        [
            {"id": i, "date": d, "description": f"tx{i}", "amount": v, "category": c, "kind": k}
            for i, (d, k, c, v) in enumerate(rows, start=1)
        ]
    )


@pytest.fixture
def df():
    return make_df(
        [
            ("2026-01-05", "receita", "Salário", 5000),
            ("2026-01-10", "despesa", "Moradia", 1500),
            ("2026-01-20", "despesa", "Mercado", 500),
            # fevereiro sem movimentação
            ("2026-03-05", "receita", "Salário", 5000),
            ("2026-03-08", "despesa", "Moradia", 1500),
            ("2026-03-15", "despesa", "Mercado", 700),
            ("2026-03-15", "despesa", "Lazer", 300),
        ]
    )


def test_summary(df):
    s = an.summary(df)
    assert s["receitas"] == 10000
    assert s["despesas"] == 4500
    assert s["saldo"] == 5500
    assert s["taxa_poupanca"] == pytest.approx(0.55)


def test_summary_without_income_has_no_savings_rate():
    s = an.summary(make_df([("2026-01-01", "despesa", "Mercado", 100)]))
    assert s["saldo"] == -100
    assert s["taxa_poupanca"] is None


def test_summary_of_empty_dataframe():
    s = an.summary(an.transactions_to_df([]))
    assert (s["receitas"], s["despesas"], s["saldo"], s["taxa_poupanca"]) == (0, 0, 0, None)


def test_monthly_summary_fills_months_without_activity(df):
    m = an.monthly_summary(df)
    assert m["mes"].tolist() == ["2026-01", "2026-02", "2026-03"]
    assert m["receita"].tolist() == [5000, 0, 5000]
    assert m["despesa"].tolist() == [2000, 0, 2500]
    assert m["saldo"].tolist() == [3000, 0, 2500]
    assert m["saldo_acumulado"].tolist() == [3000, 3000, 5500]


def test_monthly_summary_with_only_expenses_still_has_income_column():
    m = an.monthly_summary(make_df([("2026-01-01", "despesa", "Mercado", 100)]))
    assert m["receita"].tolist() == [0]
    assert m["saldo_acumulado"].tolist() == [-100]


def test_monthly_summary_empty():
    assert an.monthly_summary(an.transactions_to_df([])).empty


def test_monthly_averages_include_empty_months(df):
    avg = an.monthly_averages(an.monthly_summary(df))
    assert avg["receita_media"] == pytest.approx(10000 / 3)
    assert avg["despesa_media"] == pytest.approx(4500 / 3)
    assert avg["saldo_medio"] == pytest.approx(5500 / 3)


def test_expenses_by_category_sorted_with_percentages(df):
    by_cat = an.expenses_by_category(df)
    assert by_cat["category"].tolist() == ["Moradia", "Mercado", "Lazer"]
    assert by_cat["total"].tolist() == [3000, 1200, 300]
    assert by_cat["pct"].sum() == pytest.approx(100)
    assert by_cat["pct"].iloc[0] == pytest.approx(3000 / 4500 * 100)


def test_top_expenses(df):
    top = an.top_expenses(df, 2)
    assert top["amount"].tolist() == [1500, 1500]
    assert top["date"].tolist() == [pd.Timestamp("2026-03-08"), pd.Timestamp("2026-01-10")]


def test_available_months_most_recent_first(df):
    assert an.available_months(df) == ["2026-03", "2026-01"]


def test_month_over_month(df):
    mom = an.month_over_month(df, "2026-03")
    assert mom["despesa"]["atual"] == 2500
    assert mom["despesa"]["anterior"] == 0  # fevereiro vazio
    assert mom["despesa"]["variacao_pct"] is None  # variação indefinida, não "infinito"
    assert mom["receita"]["variacao"] == 5000


def test_month_over_month_percentage(df):
    mom = an.month_over_month(df.assign(), "2026-01")  # sem mês anterior
    assert mom["despesa"]["variacao_pct"] is None

    more = make_df(
        [("2026-01-01", "despesa", "X", 200), ("2026-02-01", "despesa", "X", 250)]
    )
    assert an.month_over_month(more, "2026-02")["despesa"]["variacao_pct"] == pytest.approx(25)


# ------------------------------- orçamentos -------------------------------- #
def budgets(**limits):
    return an.budgets_to_df([{"category": k, "monthly_limit": v} for k, v in limits.items()])


def test_budget_status_labels_and_boundaries():
    data = make_df(
        [
            ("2026-05-01", "despesa", "Ok", 79.99),  # < 80%  -> ok
            ("2026-05-01", "despesa", "Atencao", 80),  # = 80%  -> atenção
            ("2026-05-01", "despesa", "Limite", 100),  # = 100% -> ainda atenção (não passou)
            ("2026-05-01", "despesa", "Estourou", 100.01),  # > 100% -> estourado
            ("2026-04-30", "despesa", "Ok", 5000),  # outro mês: não conta
        ]
    )
    status = an.budget_status(
        data, budgets(Ok=100, Atencao=100, Limite=100, Estourou=100, SemGasto=100), "2026-05"
    ).set_index("category")
    assert status.loc["Ok", "status"] == "ok"
    assert status.loc["Atencao", "status"] == "atenção"
    assert status.loc["Limite", "status"] == "atenção"
    assert status.loc["Estourou", "status"] == "estourado"
    assert status.loc["SemGasto", "spent"] == 0
    assert status.loc["Estourou", "remaining"] == pytest.approx(-0.01)


def test_budget_status_is_sorted_by_usage_and_handles_no_budgets(df):
    status = an.budget_status(df, budgets(Moradia=3000, Mercado=500, Lazer=1000), "2026-03")
    assert status["category"].tolist() == ["Mercado", "Moradia", "Lazer"]  # 140%, 50%, 30%
    assert an.budget_status(df, budgets(), "2026-03").empty


# ------------------------------- projeção -------------------------------- #
@pytest.fixture
def history():
    # três meses completos de R$ 3.000 e gasto de R$ 600 nos 10 primeiros dias de junho
    return make_df(
        [
            ("2026-03-10", "despesa", "X", 3000),
            ("2026-04-10", "despesa", "X", 3000),
            ("2026-05-10", "despesa", "X", 3000),
            ("2026-06-05", "despesa", "X", 600),
        ]
    )


def test_projection_uses_history_for_current_month(history):
    p = an.month_projection(history, "2026-06", date(2026, 6, 10))
    assert p["method"] == "historico"
    assert p["is_projection"] is True
    assert (p["days_elapsed"], p["days_in_month"]) == (10, 30)
    assert p["projected"] == pytest.approx(600 + 3000 * 20 / 30)


def test_projection_falls_back_to_linear_without_history():
    only = make_df([("2026-06-05", "despesa", "X", 600)])
    p = an.month_projection(only, "2026-06", date(2026, 6, 10))
    assert p["method"] == "linear"
    assert p["projected"] == pytest.approx(600 / 10 * 30)


def test_projection_of_closed_month_is_the_actual_spend(history):
    p = an.month_projection(history, "2026-05", date(2026, 6, 10))
    assert p["is_projection"] is False
    assert p["method"] == "encerrado"
    assert p["projected"] == p["spent"] == 3000
    assert p["days_elapsed"] == 31


def test_projection_on_last_day_equals_spend(history):
    p = an.month_projection(history, "2026-06", date(2026, 6, 30))
    assert p["is_projection"] is False
    assert p["projected"] == p["spent"]


def test_projection_for_future_month_is_zero_elapsed(history):
    p = an.month_projection(history, "2026-07", date(2026, 6, 10))
    assert p["days_elapsed"] == 0
    assert p["projected"] == 0


def test_daily_cumulative_expenses():
    data = make_df(
        [
            ("2026-06-02", "despesa", "X", 10),
            ("2026-06-02", "despesa", "X", 5),
            ("2026-06-04", "despesa", "X", 20),
            ("2026-06-04", "receita", "Y", 999),  # receita não entra
            ("2026-05-31", "despesa", "X", 1000),  # outro mês
        ]
    )
    daily = an.daily_cumulative_expenses(data, "2026-06", 5)
    assert daily["day"].tolist() == [1, 2, 3, 4, 5]
    assert daily["cumulative"].tolist() == [0, 15, 15, 35, 35]
    assert an.daily_cumulative_expenses(data, "2026-06", 0).empty
