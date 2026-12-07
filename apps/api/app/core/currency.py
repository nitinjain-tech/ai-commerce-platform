from decimal import Decimal
from typing import Dict

CURRENCY_SYMBOLS: Dict[str, str] = {
    "USD": "$",
    "INR": "₹",
    "EUR": "€",
    "GBP": "£",
    "CAD": "CA$",
    "AUD": "A$",
    "SGD": "S$",
    "JPY": "¥",
    "AED": "AED ",
}

SUPPORTED_CURRENCIES = tuple(CURRENCY_SYMBOLS.keys())


def normalize_currency_code(code: str | None, default: str = "INR") -> str:
    clean = (code or default).strip().upper()
    if len(clean) == 3 and clean.isalpha():
        return clean
    return default


def get_currency_symbol(code: str | None) -> str:
    norm = normalize_currency_code(code)
    return CURRENCY_SYMBOLS.get(norm, f"{norm} ")


def format_currency(amount: Decimal | float | int, code: str | None) -> str:
    symbol = get_currency_symbol(code)
    return f"{symbol}{amount:,.2f}"
