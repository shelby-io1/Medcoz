import re
from dataclasses import dataclass

from medcoz.core.exceptions import ValidationError

_MONEY_RE = re.compile(r"^-?\d+(\.\d{1,2})?$")


@dataclass(frozen=True, order=True)
class Money:
    """Exact monetary amount stored in integer minor units (e.g. 100 paisas = 1.00 PKR)."""

    minor_units: int

    @classmethod
    def zero(cls) -> "Money":
        return cls(0)

    @classmethod
    def parse(cls, raw: str | int | float) -> "Money":
        text = str(raw).strip().replace(",", "")
        if not text:
            raise ValidationError("Amount cannot be empty.")
        if not _MONEY_RE.match(text):
            raise ValidationError(f"Invalid monetary amount: {raw}")
        negative = text.startswith("-")
        unsigned = text[1:] if negative else text
        parts = unsigned.split(".")
        whole = int(parts[0])
        frac = int(parts[1].ljust(2, "0")) if len(parts) == 2 else 0
        total = whole * 100 + frac
        return cls(-total if negative else total)

    def format(self, currency: str = "PKR", include_currency: bool = True) -> str:
        sign = "-" if self.minor_units < 0 else ""
        abs_val = abs(self.minor_units) / 100.0
        formatted = f"{abs_val:,.2f}"
        if include_currency:
            return f"{sign}{currency} {formatted}"
        return f"{sign}{formatted}"

    def __add__(self, other: "Money") -> "Money":
        return Money(self.minor_units + other.minor_units)

    def __sub__(self, other: "Money") -> "Money":
        return Money(self.minor_units - other.minor_units)
