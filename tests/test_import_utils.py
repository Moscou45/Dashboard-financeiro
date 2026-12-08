from __future__ import annotations

import pytest

from app_pages.import_utils import parse_amount


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (1234.56, 1234.56),
        ("R$ 1.234,56", 1234.56),
        ("1,234.56", 1234.56),
        ("1.234.567", 1234567.0),
        ("1,234,567", 1234567.0),
        ("(R$ 125,50)", -125.50),
        ("-1.234,56", -1234.56),
        ("", 0.0),
    ],
)
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == pytest.approx(expected)


def test_parse_amount_rejects_ambiguous_three_digit_comma():
    with pytest.raises(ValueError, match="ambíguo"):
        parse_amount("1,234")


@pytest.mark.parametrize("raw", ["R$ abc", "1.2.3", "NaN", "12,34,5"])
def test_parse_amount_rejects_invalid_values(raw):
    with pytest.raises(ValueError):
        parse_amount(raw)
