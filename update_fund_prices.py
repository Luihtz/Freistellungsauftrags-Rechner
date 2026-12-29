"""
Fetch the first and last price of every year for the Vorabpauschale.

The GitHub workflow "Update fund prices" runs this script regularly and
saves the result in fund_prices.json for the app, see fund_prices.py.

§ 18 (1) InvStG uses the redemption price (NAV) in euros. Vanguard
publishes it in the currency of the fund, so it is converted with the
reference rate of the ECB for the same day. WM Datenservice, which
supplies German banks with tax data, does the same:
https://www.wmdatenservice.com/de/faq/
"""

import csv
import json
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import groupby
from typing import Dict, List, Mapping
from urllib.request import Request, urlopen

from fund_prices import (
    PRICE_FILE,
    SavedPrice,
    SavedYears,
    is_final_year,
    read_price_file
)
from vorabpauschale import FIRST_VORABPAUSCHALE_YEAR


# Funds by ISIN with the number that Vanguard gave them. It is part of the
# address of the product page, for example
# https://www.vanguard.co.uk/professional/product/etf/equity/E161/
VANGUARD_FUNDS: Dict[str, str] = {
    "IE000VAHT5T0": "E161"  # FTSE Global All-Cap, accumulating
}

FIRST_DAY = date(FIRST_VORABPAUSCHALE_YEAR, 1, 1)

# The websites of Vanguard use this service for their price tables.
# A limit of zero returns all prices.
VANGUARD_URL = "https://www.vanguard.co.uk/gpx/graphql"

VANGUARD_QUERY = """
query Prices($portIds: [String!]!, $startDate: String!, $endDate: String!) {
  funds(portIds: $portIds) {
    profile {
      identifiers(altIds: ["ISIN"]) { altIdValue }
    }
    pricingDetails {
      navPrices(startDate: $startDate, endDate: $endDate, limit: 0) {
        items { asOfDate price currencyCode }
      }
    }
  }
}
"""

# Documented at https://data.ecb.europa.eu/help/api/data
ECB_URL = "https://data-api.ecb.europa.eu/service/data/EXR"


@dataclass(frozen=True)
class Nav:
    """Redemption price of a fund share on one day."""

    day: date
    amount: float
    currency: str


def download(request: Request, source: str) -> str:
    """Return the answer to a request, or raise a ValueError."""

    try:
        with urlopen(request, timeout=60) as response:
            return response.read().decode("utf-8")

    except OSError as error:
        raise ValueError(f"{source} antwortet nicht: {error}") from error


def fetch_navs(isin: str, port_id: str) -> List[Nav]:
    """Fetch all redemption prices of a fund, oldest first."""

    variables = {
        "portIds": [port_id],
        "startDate": FIRST_DAY.isoformat(),
        "endDate": date.today().isoformat()
    }

    answer = download(
        Request(
            VANGUARD_URL,
            data=json.dumps({
                "query": VANGUARD_QUERY,
                "variables": variables
            }).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                # Any name will do, but Vanguard insists on one.
                "x-consumer-id": "fund-prices"
            }
        ),
        "Vanguard"
    )

    try:

        fund = json.loads(answer)["data"]["funds"][0]

        fund_isin = fund["profile"]["identifiers"][0]["altIdValue"]

        navs = [
            Nav(
                date.fromisoformat(item["asOfDate"]),
                float(item["price"]),
                item["currencyCode"]
            )
            for item in fund["pricingDetails"]["navPrices"]["items"]
        ]

    except (IndexError, KeyError, TypeError, ValueError) as error:
        raise ValueError(
            f"Vanguard antwortet für {isin} anders als erwartet: "
            f"{answer[:500]}"
        ) from error

    if fund_isin != isin:
        raise ValueError(
            f"Die Nummer {port_id} gehört bei Vanguard zu {fund_isin} "
            f"und nicht zu {isin}."
        )

    if not navs:
        raise ValueError(f"Vanguard nennt keine Kurse für {isin}.")

    return sorted(navs, key=lambda nav: nav.day)


def fetch_ecb_rates(currency: str) -> Dict[date, float]:
    """Fetch how much of a currency one euro was worth on every day."""

    # The earlier start covers a price on New Year's Day.
    start = FIRST_DAY - timedelta(days=14)

    answer = download(
        Request(
            f"{ECB_URL}/D.{currency}.EUR.SP00.A"
            f"?startPeriod={start}&format=csvdata"
        ),
        "Die EZB"
    )

    try:
        rates = {
            date.fromisoformat(row["TIME_PERIOD"]): float(row["OBS_VALUE"])
            for row in csv.DictReader(answer.splitlines())
        }

    except (KeyError, ValueError) as error:
        raise ValueError(
            f"Die EZB antwortet anders als erwartet: {answer[:500]}"
        ) from error

    if not rates:
        raise ValueError(f"Die EZB nennt keine Kurse für {currency}.")

    return rates


def convert_to_euro(nav: Nav, rates: Mapping[date, float]) -> SavedPrice:
    """Convert a price with the rate of its day, or the last one before."""

    rate = rates[max(day for day in rates if day <= nav.day)]

    return {
        "date": nav.day.isoformat(),
        "nav": nav.amount,
        "currency": nav.currency,
        "ecb_rate": rate,
        "euro": round(nav.amount / rate, 6)
    }


def fetch_years(isin: str, port_id: str) -> SavedYears:
    """Fetch the first and last price of every year for one fund."""

    navs = fetch_navs(isin, port_id)
    currency = navs[0].currency

    rates = (
        {nav.day: 1.0 for nav in navs}
        if currency == "EUR"
        else fetch_ecb_rates(currency)
    )

    # Later prices have to wait until the ECB has set a rate for them.
    convertible_navs = [nav for nav in navs if nav.day <= max(rates)]

    navs_by_year = {
        str(year): list(year_navs)
        for year, year_navs in groupby(
            convertible_navs,
            key=lambda nav: nav.day.year
        )
    }

    return {
        year: {
            "first": convert_to_euro(year_navs[0], rates),
            "last": convert_to_euro(year_navs[-1], rates)
        }
        for year, year_navs in navs_by_year.items()
    }


def get_final_prices(years: SavedYears) -> List[SavedPrice]:
    """Return all prices that can no longer change, oldest first."""

    return [
        price
        for year, prices in years.items()
        for price in (
            [prices["first"], prices["last"]]
            if is_final_year(year, years)
            else [prices["first"]]
        )
    ]


def check_final_prices(
    isin: str,
    saved_years: SavedYears,
    new_years: SavedYears
) -> None:
    """
    Raise a ValueError if the new prices contradict the saved ones.

    Otherwise an incomplete answer would silently replace correct prices.
    """

    saved_prices = get_final_prices(saved_years)

    if get_final_prices(new_years)[:len(saved_prices)] != saved_prices:
        raise ValueError(
            f"Die neuen Kurse von {isin} widersprechen den gespeicherten. "
            f"{PRICE_FILE.name} bleibt deshalb unverändert. Falls die neuen "
            f"Kurse stimmen, ersetze den Inhalt der Datei durch {{}} und "
            f"starte den Abruf noch einmal."
        )


def update_prices() -> None:
    """
    Write the current prices of all funds.

    Raises a ValueError that names the problem, the file stays as it is then.
    """

    saved_prices = read_price_file() if PRICE_FILE.exists() else {}

    new_prices = {
        isin: fetch_years(isin, port_id)
        for isin, port_id in VANGUARD_FUNDS.items()
    }

    for isin, new_years in new_prices.items():
        check_final_prices(isin, saved_prices.get(isin, {}), new_years)

    with open(PRICE_FILE, "w", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(new_prices, indent=2) + "\n")


if __name__ == "__main__":

    try:
        update_prices()

    except ValueError as error:
        # GitHub shows such a line on the page of the failed run.
        print(f"::error::{error}")
        sys.exit(1)
