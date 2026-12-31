"""
Vorabpauschale on fund shares held as private assets.

Legal basis: § 18 InvStG (calculation) and § 19 (1) InvStG (deduction from
the gain when the shares are sold).
"""

from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Mapping


# The Vorabpauschale exists since the investment tax reform of 2018.
FIRST_VORABPAUSCHALE_YEAR = 2018

# § 18 (1) InvStG: the Basisertrag uses 70 percent of the Basiszins.
BASISERTRAG_FACTOR = 0.7

# Official Basiszins in percent, published every January by the Federal
# Ministry of Finance (BMF). Add one line per year.
BASISZINS_PERCENT: Dict[int, float] = {
    2018: 0.87,
    2019: 0.52,
    2020: 0.07,
    2021: -0.45,
    2022: -0.05,
    2023: 2.55,
    2024: 2.29,
    2025: 2.53,
    2026: 3.20,
}

# § 32d (1) EStG: 25 percent. § 4 SolZG adds the Solidaritätszuschlag, which
# is 5.5 percent of that. Church tax is not included.
TAX_RATE = 0.25 * 1.055

# § 20 (9) EStG: tax-free investment income of one person per year.
SPARER_PAUSCHBETRAG = 1000.0


@dataclass(frozen=True)
class FundYear:
    """Figures of a fund for one calendar year, amounts in euros per share."""

    basiszins_percent: float
    first_price: float
    last_price: float
    distributions: float


def calculate_vorabpauschale_per_share(fund_year: FundYear) -> float:
    """
    Calculate the Vorabpauschale of a share held for the whole year.

    The Basisertrag is capped at the total return of the year, then the
    distributions are subtracted. The result is never negative.
    """

    basisertrag = (
        fund_year.first_price
        * BASISERTRAG_FACTOR
        * fund_year.basiszins_percent / 100
    )

    total_return = (
        fund_year.last_price
        - fund_year.first_price
        + fund_year.distributions
    )

    return max(
        0.0,
        min(basisertrag, total_return) - fund_year.distributions
    )


def get_holding_fraction(purchase_date: date, year: int) -> float:
    """
    Return the part of a year's Vorabpauschale that applies to a purchase.

    In the year of purchase, one twelfth is dropped for every full month
    before the month of purchase.
    """

    if purchase_date.year > year:
        return 0.0

    if purchase_date.year < year:
        return 1.0

    return (13 - purchase_date.month) / 12


def sum_vorabpauschalen(
    purchase_date: date,
    vorabpauschale_by_year: Mapping[int, float]
) -> float:
    """Add up the Vorabpauschalen of one share since its purchase."""

    return sum(
        vorabpauschale * get_holding_fraction(purchase_date, year)
        for year, vorabpauschale in vorabpauschale_by_year.items()
    )


def get_relevant_years(first_purchase_year: int, sale_year: int) -> List[int]:
    """
    Return the years whose Vorabpauschale is deductible in the sale year.

    A Vorabpauschale is only received on the first working day of the next
    year, so the sale year itself never counts. Years with a Basiszins of
    zero or less have no Vorabpauschale. Years without a stored Basiszins
    are kept, because the user has to enter it.
    """

    first_year = max(first_purchase_year, FIRST_VORABPAUSCHALE_YEAR)

    return [
        year
        for year in range(first_year, sale_year)
        if year not in BASISZINS_PERCENT or BASISZINS_PERCENT[year] > 0
    ]


def calculate_taxable_gain(
    gain: float,
    vorabpauschalen: float,
    teilfreistellung: float
) -> float:
    """
    Calculate the taxable part of a gain.

    § 19 (1) InvStG: the Vorabpauschalen are deducted in full, the
    Teilfreistellung applies to what is left.
    """

    return (gain - vorabpauschalen) * (1 - teilfreistellung)


def calculate_tax(taxable_amount: float) -> float:
    """Calculate the tax on an amount without a Freistellungsauftrag."""

    return taxable_amount * TAX_RATE


def get_next_settlement_year(today: date) -> int:
    """
    Return the year in whose January the next Vorabpauschale is charged.

    It is the Vorabpauschale for the year before. The broker needs some
    days for it, so all of January counts as not charged yet.
    """

    return today.year if today.month == 1 else today.year + 1
