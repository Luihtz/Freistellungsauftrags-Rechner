"""
First and last price of every year for the Vorabpauschale.

The prices lie in fund_prices.json. GitHub updates that file regularly,
see update_fund_prices.py. For funds that are missing there, the user
enters the prices by hand.
"""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Dict, TypedDict


PRICE_FILE = Path(__file__).with_name("fund_prices.json")


class SavedPrice(TypedDict):
    """Redemption price (NAV) of a fund share on one day."""

    date: str
    nav: float
    currency: str
    ecb_rate: float
    euro: float


class SavedYear(TypedDict):
    """The two prices of a year that the Vorabpauschale depends on."""

    first: SavedPrice
    last: SavedPrice


# By year, for example "2026". JSON allows only text as a key.
SavedYears = Dict[str, SavedYear]


@dataclass(frozen=True)
class FundPrice:
    """Price of a fund share in euros on one day."""

    euro: float
    day: date


@dataclass(frozen=True)
class YearPrices:
    """First and last price of a fund in one year."""

    first: FundPrice
    last: FundPrice
    is_final: bool


def is_final_year(year: str, years: SavedYears) -> bool:
    """
    Tell whether the last price of a year can no longer change.

    That is certain as soon as there is a price of the next year.
    """

    return str(int(year) + 1) in years


def read_price_file() -> Dict[str, SavedYears]:
    """
    Read the prices of all funds by ISIN.

    Raises a ValueError that names the problem if the file is unusable.
    """

    try:
        return json.loads(PRICE_FILE.read_text(encoding="utf-8"))

    except OSError as error:
        raise ValueError(f"Die Datei {PRICE_FILE.name} fehlt.") from error

    except ValueError as error:
        raise ValueError(
            f"Die Datei {PRICE_FILE.name} ist beschädigt."
        ) from error


def create_fund_price(saved_price: SavedPrice) -> FundPrice:
    """Reduce a saved price to what the app needs."""

    return FundPrice(
        saved_price["euro"],
        date.fromisoformat(saved_price["date"])
    )


def load_year_prices(isin: str) -> Dict[int, YearPrices]:
    """
    Return the prices of a fund by year. Unknown funds have none.

    Raises a ValueError that names the problem if the file is unusable.
    """

    prices_by_isin = read_price_file()

    try:

        years = prices_by_isin.get(isin, {})

        return {
            int(year): YearPrices(
                create_fund_price(prices["first"]),
                create_fund_price(prices["last"]),
                is_final_year(year, years)
            )
            for year, prices in years.items()
        }

    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise ValueError(
            f"Die Datei {PRICE_FILE.name} ist unvollständig."
        ) from error
