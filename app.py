"""Ponto de entrada do app. Execute com:  streamlit run app.py"""

import streamlit as st

from finance import ui
from views import categories, dashboard, transactions

st.set_page_config(
    page_title="Controle Financeiro",
    page_icon=":material/account_balance_wallet:",
    layout="wide",
)


def dashboard_page() -> None:
    with ui.connection() as conn:
        dashboard.render(conn)


def transactions_page() -> None:
    with ui.connection() as conn:
        transactions.render(conn)


def categories_page() -> None:
    with ui.connection() as conn:
        categories.render(conn)


ui.inject_css()

navigation = st.navigation(
    [
        st.Page(dashboard_page, title="Dashboard", default=True),
        st.Page(transactions_page, title="Transações", url_path="transacoes"),
        st.Page(categories_page, title="Categorias e orçamentos", url_path="categorias"),
    ],
    position="top",
)
navigation.run()
