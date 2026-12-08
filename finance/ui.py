"""Utilitários de interface (Streamlit) compartilhados entre as telas."""

from __future__ import annotations

import html
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

import streamlit as st

from finance import db, seed


_STYLE = Path(__file__).resolve().parent.parent / "assets" / "style.css"


def inject_css() -> None:
    """Aplica a identidade visual do app (assets/style.css)."""
    st.html(f"<style>{_STYLE.read_text(encoding='utf-8')}</style>")


def page_header(title: str, subtitle: str | None = None) -> None:
    """Título da página (serifado) com uma linha de contexto logo abaixo."""
    st.title(title)
    if subtitle:
        st.markdown(f'<p class="page-sub">{html.escape(subtitle)}</p>', unsafe_allow_html=True)


def panel_title(title: str, note: str | None = None) -> None:
    """Título de um painel, com uma nota curta opcional explicando o que ele mostra."""
    text = f'<p class="panel-title">{html.escape(title)}</p>'
    if note:
        text += f'<p class="panel-note">{html.escape(note)}</p>'
    st.markdown(text, unsafe_allow_html=True)


def kpi_strip(cells: Sequence[dict]) -> None:
    """Faixa única com os totais do período.

    Cada célula aceita: ``label``, ``value``, ``note`` (linha de apoio), ``tone``
    ('good' ou 'bad', cor da nota), ``swatch`` (cor do marcador, a mesma do
    gráfico) e ``help`` (dica ao passar o mouse).
    """
    parts = []
    for cell in cells:
        swatch = (
            f'<span class="swatch" style="background:{cell["swatch"]}"></span>'
            if cell.get("swatch")
            else ""
        )
        note = ""
        if cell.get("note"):
            tone = cell.get("tone") if cell.get("tone") in ("good", "bad") else ""
            note = f'<div class="cell-note {tone}">{html.escape(cell["note"])}</div>'
        title = f' title="{html.escape(cell["help"], quote=True)}"' if cell.get("help") else ""
        parts.append(
            f'<div class="cell"{title}>'
            f'<div class="cell-label">{swatch}{html.escape(cell["label"])}</div>'
            f'<div class="cell-value">{html.escape(cell["value"])}</div>'
            f"{note}</div>"
        )
    st.markdown(f'<div class="strip">{"".join(parts)}</div>', unsafe_allow_html=True)


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    """Abre uma conexão por execução da tela e garante o fechamento.

    SQLite é leve, então uma conexão por rerun é mais simples e segura do que
    compartilhar uma única conexão entre as threads do Streamlit.
    """
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def flash(kind: str, message: str) -> None:
    """Guarda uma mensagem para ser exibida depois do próximo ``st.rerun()``."""
    st.session_state["_flash"] = (kind, message)


def show_flash() -> None:
    item = st.session_state.pop("_flash", None)
    if item:
        kind, message = item
        getattr(st, kind)(message)


def empty_state(conn: sqlite3.Connection) -> None:
    """Tela inicial quando ainda não há transações."""
    st.info(
        "Ainda não há transações. Cadastre categorias e transações pelo menu no topo, "
        "ou carregue um conjunto de dados de exemplo para explorar o app."
    )
    st.caption("Carregar os dados de exemplo substitui categorias e orçamentos atuais.")
    if st.button("Carregar dados de exemplo", type="primary"):
        total = seed.seed_database(conn, reset=True)
        flash("success", f"{total} transações de exemplo carregadas.")
        st.rerun()


def sample_data_section(conn: sqlite3.Connection) -> None:
    """Seção para recarregar os dados de exemplo (fica na tela de categorias)."""
    with st.expander("Dados de exemplo"):
        st.caption("Apaga **todos** os dados atuais e gera 12 meses de exemplo.")
        confirmed = st.checkbox("Entendi, pode apagar", key="confirm_reseed")
        if st.button("Recarregar exemplo", disabled=not confirmed):
            total = seed.seed_database(conn, reset=True)
            flash("success", f"{total} transações de exemplo carregadas.")
            st.session_state["confirm_reseed"] = False
            st.rerun()
