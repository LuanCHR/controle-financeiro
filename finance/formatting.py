"""Formatação de números e datas no padrão brasileiro."""

from __future__ import annotations

MONTHS_PT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def brl(value: float) -> str:
    """1234.5 -> 'R$ 1.234,50' (negativos: '-R$ 1.234,50')."""
    value = round(float(value), 2)
    sign = "-" if value < 0 else ""
    text = f"{abs(value):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{sign}R$ {text}"


def pct(value: float, decimals: int = 1, signed: bool = False) -> str:
    """12.345 -> '12,3%' (com signed=True: '+12,3%')."""
    text = f"{value:+.{decimals}f}" if signed else f"{value:.{decimals}f}"
    return text.replace(".", ",") + "%"


def short_month_label(month: str) -> str:
    """'2026-11' -> 'nov/26' (para eixos de gráfico)."""
    year, number = month.split("-")
    return f"{MONTHS_PT[int(number) - 1]}/{year[2:]}"


def month_label(month: str) -> str:
    """'2026-11' -> 'nov/2026'."""
    year, number = month.split("-")
    return f"{MONTHS_PT[int(number) - 1]}/{year}"
