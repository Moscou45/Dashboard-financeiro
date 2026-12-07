from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation


def parse_amount(value: object) -> float:
    """Parse numeric values and common Brazilian/US currency strings safely.

    A single separator followed by three digits is rejected because "1,234"
    can mean either 1.234 or 1,234 depending on locale.
    """
    if value is None:
        return 0.0
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float, Decimal)):
        numeric = float(value)
        if not math.isfinite(numeric):
            raise ValueError("valor numérico inválido")
        return numeric

    raw = str(value).strip().replace("\u00a0", " ").replace("−", "-")
    if not raw:
        return 0.0

    negative = raw.startswith("(") and raw.endswith(")")
    if negative:
        raw = raw[1:-1].strip()
    raw = raw.replace("R$", "").replace("r$", "").replace(" ", "")
    if raw.startswith(("-", "+")):
        if raw[0] == "-":
            negative = True
        raw = raw[1:]

    if not raw or not re.fullmatch(r"\d+(?:[.,]\d+)*", raw):
        raise ValueError(f"valor inválido: {value}")

    if "," in raw and "." in raw:
        decimal_separator = "," if raw.rfind(",") > raw.rfind(".") else "."
        grouping_separator = "." if decimal_separator == "," else ","
        integer, fraction = raw.rsplit(decimal_separator, 1)
        integer = integer.replace(grouping_separator, "")
        normalized = f"{integer}.{fraction}"
    elif "," in raw:
        if raw.count(",") > 1:
            pieces = raw.split(",")
            if not all(len(piece) == 3 for piece in pieces[1:]):
                raise ValueError(f"valor inválido: {value}")
            normalized = "".join(pieces)
        else:
            integer, fraction = raw.split(",", 1)
            if len(fraction) == 3:
                raise ValueError(f"formato ambíguo; informe separador decimal e de milhar: {value}")
            normalized = f"{integer}.{fraction}"
    elif "." in raw:
        if raw.count(".") > 1:
            pieces = raw.split(".")
            if not all(len(piece) == 3 for piece in pieces[1:]):
                raise ValueError(f"valor inválido: {value}")
            normalized = "".join(pieces)
        else:
            integer, fraction = raw.split(".", 1)
            if len(fraction) == 3:
                normalized = integer + fraction
            else:
                normalized = f"{integer}.{fraction}"
    else:
        normalized = raw

    try:
        amount = Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError(f"valor inválido: {value}") from exc
    if negative:
        amount = -amount
    return float(amount)
