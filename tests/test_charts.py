from datetime import date

from finance import analytics as an
from finance import charts, db


def _data(conn):
    df = an.transactions_to_df(db.list_transactions(conn))
    return df, an.monthly_summary(df)


def test_all_charts_build_from_seed_data(seeded):
    df, monthly = _data(seeded)
    month = an.available_months(df)[0]

    status = an.budget_status(df, an.budgets_to_df(db.list_budgets(seeded)), month)
    projection = an.month_projection(df, month, date(2026, 12, 15))
    daily = an.daily_cumulative_expenses(df, month, projection["days_elapsed"])

    figures = [
        charts.monthly_bars(monthly),
        charts.category_bars(an.expenses_by_category(df)),
        charts.balance_line(monthly),
        charts.budget_bars(status),
        charts.daily_cumulative(daily, projection),
    ]
    for fig in figures:
        assert len(fig.data) >= 1
        fig.to_dict()  # valida a especificação completa da figura


def test_bar_chart_values_match_monthly_summary(seeded):
    _, monthly = _data(seeded)
    fig = charts.monthly_bars(monthly)
    assert list(fig.data[0].y) == monthly["receita"].tolist()
    assert list(fig.data[1].y) == monthly["despesa"].tolist()


def test_projection_line_only_for_current_month(seeded):
    df, _ = _data(seeded)
    current = an.month_projection(df, "2026-12", date(2026, 12, 15))
    closed = an.month_projection(df, "2026-11", date(2026, 12, 15))
    daily = an.daily_cumulative_expenses(df, "2026-12", 15)
    assert len(charts.daily_cumulative(daily, current).data) == 2
    assert len(charts.daily_cumulative(daily, closed).data) == 1
