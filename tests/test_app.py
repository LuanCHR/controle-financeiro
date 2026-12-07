"""Testes de fumaça da interface: cada tela precisa renderizar sem exceções."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from finance import db, seed

TIMEOUT = 60


@pytest.fixture
def db_file(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setenv("FINANCE_DB", str(path))
    return path


def _populate(path):
    conn = db.connect(path)
    seed.seed_database(conn)
    conn.close()


def _page(name):
    """Executa uma tela isolada (com conexão ao banco de teste)."""
    code = f"""
from finance import ui
from views import {name}
with ui.connection() as conn:
    {name}.render(conn)
"""
    return AppTest.from_string(code, default_timeout=TIMEOUT)


@pytest.mark.parametrize("name", ["dashboard", "transactions", "categories"])
def test_pages_render_with_data(db_file, name):
    _populate(db_file)
    at = _page(name).run()
    assert not at.exception, [e.value for e in at.exception]


@pytest.mark.parametrize("name", ["dashboard", "transactions", "categories"])
def test_pages_render_on_empty_database(db_file, name):
    at = _page(name).run()
    assert not at.exception, [e.value for e in at.exception]


def test_dashboard_shows_kpis(db_file):
    _populate(db_file)
    at = _page("dashboard").run()
    html = " ".join(m.value for m in at.markdown)
    for label in ("Receitas", "Despesas", "Saldo", "Taxa de poupança"):
        assert f"</span>{label}</div>" in html or f">{label}</div>" in html
    assert len(at.tabs) == 2


def test_empty_dashboard_can_load_example_data(db_file):
    at = _page("dashboard").run()
    at.button[0].click().run()
    assert not at.exception
    assert "cell-value" in " ".join(m.value for m in at.markdown)


def test_full_app_entrypoint_runs(db_file):
    _populate(db_file)
    app_path = Path(__file__).resolve().parent.parent / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=TIMEOUT).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.title[0].value.endswith("Dashboard")


def test_can_create_a_category_through_the_ui(db_file):
    at = _page("categories").run()
    at.text_input[0].set_value("Pets")
    at.button[0].click().run()
    assert not at.exception
    conn = db.connect(db_file)
    assert [c["name"] for c in db.list_categories(conn)] == ["Pets"]
    conn.close()


def test_duplicate_category_shows_an_error_not_a_crash(db_file):
    conn = db.connect(db_file)
    db.add_category(conn, "Pets", "despesa")
    conn.close()
    at = _page("categories").run()
    at.text_input[0].set_value("pets")
    at.button[0].click().run()
    assert not at.exception
    assert any("Já existe" in e.value for e in at.error)
