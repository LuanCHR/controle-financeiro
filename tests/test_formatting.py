import pytest

from finance import formatting as fmt


@pytest.mark.parametrize(
    "value, text",
    [
        (0, "R$ 0,00"),
        (1234.5, "R$ 1.234,50"),
        (1234567.891, "R$ 1.234.567,89"),
        (-89.9, "-R$ 89,90"),
        (-0.001, "R$ 0,00"),
    ],
)
def test_brl(value, text):
    assert fmt.brl(value) == text


def test_pct():
    assert fmt.pct(12.345) == "12,3%"
    assert fmt.pct(12.345, signed=True) == "+12,3%"
    assert fmt.pct(-5, signed=True, decimals=0) == "-5%"


def test_month_label():
    assert fmt.month_label("2026-11") == "nov/2026"
    assert fmt.month_label("2026-01") == "jan/2026"


def test_short_month_label():
    assert fmt.short_month_label("2026-11") == "nov/26"
    assert fmt.short_month_label("2027-01") == "jan/27"
