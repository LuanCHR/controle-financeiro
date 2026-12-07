"""Tela de transações: cadastro, filtros, edição, exclusão e exportação (CRUD)."""

from __future__ import annotations

import sqlite3
from datetime import date

import pandas as pd
import streamlit as st

from finance import analytics, db, ui
from finance import formatting as fmt


def render(conn: sqlite3.Connection) -> None:
    ui.page_header("Transações", "Cadastre, filtre, edite e exporte suas receitas e despesas.")
    ui.show_flash()

    categories = db.list_categories(conn)
    if not categories:
        ui.empty_state(conn)
        return
    names = {c["id"]: f"{c['name']}" for c in categories}

    _new_transaction_form(conn, categories)

    with st.container(key="panel_list"):
        _listing(conn, categories, names)


def _listing(conn: sqlite3.Connection, categories: list[dict], names: dict[int, str]) -> None:
    """Filtros, tabela e painel de edição."""
    all_rows = db.list_transactions(conn)
    if not all_rows:
        st.info("Nenhuma transação cadastrada ainda. Use o formulário acima para adicionar a primeira.")
        return

    all_df = analytics.transactions_to_df(all_rows)
    first, last = all_df["date"].min().date(), max(all_df["date"].max().date(), date.today())

    c1, c2, c3, c4 = st.columns([2.6, 3, 1.5, 2])
    period = c1.date_input(
        "Período", value=(first, last), min_value=first, max_value=last, format="DD/MM/YYYY"
    )
    selected = c2.multiselect(
        "Categorias", list(names), format_func=names.get, placeholder="Todas as categorias"
    )
    kind_label = c3.selectbox("Tipo", ["Todos", "Receitas", "Despesas"])
    search = c4.text_input("Buscar na descrição", placeholder="ex.: mercado")

    if not (isinstance(period, tuple) and len(period) == 2):
        st.info("Selecione a data inicial e a data final do período.")
        return
    kind = {"Receitas": "receita", "Despesas": "despesa"}.get(kind_label)
    rows = db.list_transactions(
        conn, start=period[0], end=period[1], category_ids=selected or None, kind=kind
    )
    view = analytics.transactions_to_df(rows)
    if search.strip():
        view = view[view["description"].str.contains(search.strip(), case=False, regex=False)]
    view = view.reset_index(drop=True)

    totals = analytics.summary(view)
    st.caption(
        f"{len(view)} transações. Receitas de {fmt.brl(totals['receitas'])}, "
        f"despesas de {fmt.brl(totals['despesas'])} e saldo de {fmt.brl(totals['saldo'])}."
    )
    if view.empty:
        st.info("Nenhuma transação com esses filtros.")
        return

    st.download_button(
        "Exportar CSV",
        data=_to_csv(view),
        file_name="transacoes.csv",
        mime="text/csv",
        help="Separador ';' e vírgula decimal: abre direto no Excel em português.",
    )

    st.caption("Clique em uma linha para editar ou excluir a transação.")
    version = st.session_state.get("tx_table_version", 0)
    event = st.dataframe(
        view[["date", "description", "category", "kind", "amount"]],
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        key=f"tx_table_{version}",
        column_config={
            "date": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
            "description": "Descrição",
            "category": "Categoria",
            "kind": "Tipo",
            "amount": st.column_config.NumberColumn("Valor", format="R$ %.2f"),
        },
    )
    selected_rows = event.selection.rows
    if selected_rows:
        _edit_panel(conn, categories, view.iloc[selected_rows[0]])


def _to_csv(view: pd.DataFrame) -> bytes:
    export = view.assign(date=view["date"].dt.strftime("%Y-%m-%d"))[
        ["date", "description", "category", "kind", "amount"]
    ]
    return export.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")


def _new_transaction_form(conn: sqlite3.Connection, categories: list[dict]) -> None:
    with st.expander("Nova transação", expanded=False):
        # O tipo fica fora do form para que a lista de categorias reaja à escolha.
        kind = st.radio(
            "Tipo", ["despesa", "receita"], horizontal=True, format_func=str.capitalize, key="new_kind"
        )
        options = [c for c in categories if c["kind"] == kind]
        if not options:
            st.info(f"Cadastre uma categoria de {kind} em **Categorias e orçamentos**.")
            return
        with st.form("new_transaction", clear_on_submit=True):
            col_date, col_amount = st.columns(2)
            tx_date = col_date.date_input("Data", value=date.today(), format="DD/MM/YYYY")
            amount = col_amount.number_input(
                "Valor (R$)", min_value=0.01, value=None, step=1.0, format="%.2f", placeholder="0,00"
            )
            category = st.selectbox(
                "Categoria", options, format_func=lambda c: c["name"], key="new_category"
            )
            description = st.text_input("Descrição", placeholder="ex.: Supermercado")
            if st.form_submit_button("Adicionar", type="primary"):
                if amount is None:
                    st.error("Informe o valor.")
                else:
                    try:
                        db.add_transaction(conn, tx_date, description, amount, category["id"])
                    except ValueError as error:
                        st.error(str(error))
                    else:
                        ui.flash("success", "Transação adicionada.")
                        st.rerun()


def _edit_panel(conn: sqlite3.Connection, categories: list[dict], tx: pd.Series) -> None:
    tx_id = int(tx["id"])
    st.subheader(f"Editar transação #{tx_id}")
    ids = [c["id"] for c in categories]
    by_id = {c["id"]: c for c in categories}
    current = next(c["id"] for c in categories if c["name"] == tx["category"])

    with st.form(f"edit_transaction_{tx_id}"):
        col_date, col_amount, col_category = st.columns([1, 1, 2])
        new_date = col_date.date_input(
            "Data", value=tx["date"].date(), format="DD/MM/YYYY", key=f"edit_date_{tx_id}"
        )
        new_amount = col_amount.number_input(
            "Valor (R$)", min_value=0.01, value=float(tx["amount"]), step=1.0, format="%.2f",
            key=f"edit_amount_{tx_id}",
        )
        new_category = col_category.selectbox(
            "Categoria",
            ids,
            index=ids.index(current),
            format_func=lambda i: f"{by_id[i]['name']} ({by_id[i]['kind']})",
            key=f"edit_category_{tx_id}",
        )
        new_description = st.text_input(
            "Descrição", value=tx["description"], key=f"edit_description_{tx_id}"
        )
        confirm = st.checkbox("Confirmo a exclusão desta transação", key=f"edit_confirm_{tx_id}")
        save_col, delete_col, _ = st.columns([1, 1, 4])
        save = save_col.form_submit_button("Salvar alterações", type="primary")
        delete = delete_col.form_submit_button("Excluir")

    if save:
        try:
            db.update_transaction(conn, tx_id, new_date, new_description, new_amount, new_category)
        except ValueError as error:
            st.error(str(error))
        else:
            _after_change("Transação atualizada.")
    elif delete:
        if not confirm:
            st.warning("Marque a confirmação para excluir.")
        else:
            db.delete_transaction(conn, tx_id)
            _after_change("Transação excluída.")


def _after_change(message: str) -> None:
    st.session_state["tx_table_version"] = st.session_state.get("tx_table_version", 0) + 1
    ui.flash("success", message)
    st.rerun()
