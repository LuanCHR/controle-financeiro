"""Tela de categorias e orçamentos mensais (CRUD)."""

from __future__ import annotations

import sqlite3

import streamlit as st

from finance import db, ui
from finance import formatting as fmt


def render(conn: sqlite3.Connection) -> None:
    ui.page_header(
        "Categorias e orçamentos",
        "Organize as categorias e defina quanto pode gastar em cada uma por mês.",
    )
    ui.show_flash()

    left, right = st.columns(2, gap="large")
    with left, st.container(key="panel_categories"):
        _categories_section(conn)
    with right, st.container(key="panel_budgets"):
        _budgets_section(conn)
    ui.sample_data_section(conn)


# --------------------------------------------------------------------------- #
# Categorias
# --------------------------------------------------------------------------- #
def _categories_section(conn: sqlite3.Connection) -> None:
    ui.panel_title("Categorias", "Cada categoria é de receita ou de despesa.")
    categories = db.list_categories(conn)

    if categories:
        st.dataframe(
            categories,
            hide_index=True,
            width="stretch",
            column_order=["name", "kind", "n_transactions"],
            column_config={"name": "Nome", "kind": "Tipo", "n_transactions": "Transações"},
        )
    else:
        st.info("Nenhuma categoria ainda.")

    with st.expander("Nova categoria", expanded=not categories):
        with st.form("new_category", clear_on_submit=True):
            name = st.text_input("Nome", placeholder="ex.: Mercado")
            kind = st.radio("Tipo", db.KINDS, horizontal=True, format_func=str.capitalize)
            if st.form_submit_button("Adicionar", type="primary"):
                try:
                    db.add_category(conn, name, kind)
                except ValueError as error:
                    st.error(str(error))
                else:
                    ui.flash("success", "Categoria adicionada.")
                    st.rerun()

    if not categories:
        return
    with st.expander("Editar ou excluir categoria"):
        category = st.selectbox(
            "Categoria",
            categories,
            format_func=lambda c: f"{c['name']} ({c['kind']})",
            key="edit_category_pick",
        )
        key = category["id"]
        with st.form(f"edit_category_{key}"):
            new_name = st.text_input("Nome", value=category["name"], key=f"cat_name_{key}")
            new_kind = st.radio(
                "Tipo",
                db.KINDS,
                index=db.KINDS.index(category["kind"]),
                horizontal=True,
                format_func=str.capitalize,
                key=f"cat_kind_{key}",
                disabled=category["n_transactions"] > 0,
                help="O tipo não pode mudar enquanto a categoria tiver transações.",
            )
            save_col, delete_col, _ = st.columns([1, 1, 2])
            save = save_col.form_submit_button("Salvar", type="primary")
            delete = delete_col.form_submit_button("Excluir")
        if save:
            try:
                db.update_category(conn, key, new_name, new_kind)
            except ValueError as error:
                st.error(str(error))
            else:
                ui.flash("success", "Categoria atualizada.")
                st.rerun()
        elif delete:
            try:
                db.delete_category(conn, key)
            except ValueError as error:
                st.error(str(error))
            else:
                ui.flash("success", "Categoria excluída.")
                st.rerun()


# --------------------------------------------------------------------------- #
# Orçamentos
# --------------------------------------------------------------------------- #
def _budgets_section(conn: sqlite3.Connection) -> None:
    ui.panel_title("Orçamentos mensais", "Um limite de gasto por mês para cada categoria de despesa.")

    budgets = db.list_budgets(conn)
    if budgets:
        st.dataframe(
            budgets,
            hide_index=True,
            width="stretch",
            column_order=["category", "monthly_limit"],
            column_config={
                "category": "Categoria",
                "monthly_limit": st.column_config.NumberColumn("Limite mensal", format="R$ %.2f"),
            },
        )
    else:
        st.info("Nenhum orçamento definido.")

    expense_categories = db.list_categories(conn, kind="despesa")
    if not expense_categories:
        st.info("Cadastre uma categoria de despesa para definir um orçamento.")
        return

    with st.expander("Definir ou alterar orçamento", expanded=not budgets):
        with st.form("set_budget"):
            category = st.selectbox(
                "Categoria", expense_categories, format_func=lambda c: c["name"], key="budget_category"
            )
            limit = st.number_input(
                "Limite mensal (R$)", min_value=0.01, value=None, step=50.0, format="%.2f",
                placeholder="0,00",
            )
            if st.form_submit_button("Salvar orçamento", type="primary"):
                if limit is None:
                    st.error("Informe o limite mensal.")
                else:
                    try:
                        db.set_budget(conn, category["id"], limit)
                    except ValueError as error:
                        st.error(str(error))
                    else:
                        ui.flash("success", f"Orçamento de {category['name']}: {fmt.brl(limit)}.")
                        st.rerun()

    if budgets:
        with st.expander("Remover orçamento"):
            with st.form("remove_budget"):
                chosen = st.selectbox(
                    "Orçamento", budgets, format_func=lambda b: b["category"], key="budget_remove"
                )
                if st.form_submit_button("Remover"):
                    db.delete_budget(conn, chosen["category_id"])
                    ui.flash("success", f"Orçamento de {chosen['category']} removido.")
                    st.rerun()
