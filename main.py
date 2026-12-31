import math
from dataclasses import dataclass
from datetime import date
from functools import partial
from inspect import signature
from pathlib import Path
from typing import (
    Dict,
    List,
    Literal,
    Mapping,
    Optional,
    Sequence,
    Tuple,
    TypedDict
)

import pandas as pd
import streamlit as st

from explanations import (
    FIFO,
    FREISTELLUNGSAUFTRAG,
    RESULT_HELP,
    STATEMENT_HELP,
    TEILFREISTELLUNG,
    TERMS,
    VORABPAUSCHALE,
    WHY_SELL
)
from saved_data import InputValue, SavedData, create_export, read_export
from vorabpauschale import (
    BASISZINS_PERCENT,
    SPARER_PAUSCHBETRAG,
    TAX_RATE,
    FundYear,
    calculate_tax,
    calculate_taxable_gain,
    calculate_vorabpauschale_per_share,
    get_holding_fraction,
    get_next_settlement_year,
    get_relevant_years,
    sum_vorabpauschalen
)


RELEVANT_COLUMNS = [
    "type",
    "symbol",
    "shares",
    "price"
]


def load_transactions(file):
    """
    Load the Trade Republic transaction CSV.

    Raises a ValueError that names the problem if the file is unusable.
    """

    try:
        df = pd.read_csv(
            file,
            skipinitialspace=True,
        )

    except ValueError as error:
        raise ValueError(
            f"Die Datei ist keine lesbare CSV ({error})."
        ) from error

    df.columns = df.columns.str.strip()

    missing_columns = [
        column
        for column in RELEVANT_COLUMNS
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Es fehlen die Spalten {', '.join(missing_columns)}."
        )

    dates = parse_dates(df)
    names = read_names(df)

    df = df[RELEVANT_COLUMNS].copy()

    df["type"] = df["type"].astype(str).str.upper()
    df["date"] = dates
    df["name"] = names

    try:
        return df.astype({"shares": float, "price": float})

    except ValueError as error:
        raise ValueError(
            "In den Spalten shares und price dürfen nur Zahlen "
            "mit Dezimalpunkt stehen."
        ) from error


def parse_dates(df: pd.DataFrame) -> pd.Series:
    """
    Read the optional date column (YYYY-MM-DD).

    Missing or unreadable dates become NaT.
    """

    if "date" not in df.columns:
        return pd.Series(pd.NaT, index=df.index)

    return pd.to_datetime(
        df["date"].astype(str).str[:10],
        format="%Y-%m-%d",
        errors="coerce"
    )


def read_names(df: pd.DataFrame) -> pd.Series:
    """Read the optional column with the names of the funds."""

    if "name" not in df.columns:
        return pd.Series(None, index=df.index, dtype=object)

    return df["name"]


def filter_asset(df, assets):
    """
    Keep transactions belonging to the selected ETF position.

    Multiple symbols/ISINs can belong to the same position.
    """

    if isinstance(assets, str):
        assets = [assets]

    mask = (
        df["symbol"]
        .fillna("")
        .str.lower()
        .isin([asset.lower() for asset in assets])
    )

    return df.loc[mask].copy()


def filter_buys_and_sells(df):
    """Keep only BUY, MERGER and SELL transactions."""

    mask = df["type"].str.upper().isin(["BUY", "MERGER", "SELL"])
    df = df.loc[mask].copy()

    df = df[
        ~(
            (df["type"].str.upper() == "MERGER")
            & (df["shares"].isna())
        )
    ].copy()

    return df.loc[mask].copy()


def sort_by_date(trades: pd.DataFrame) -> pd.DataFrame:
    """
    Sort the transactions, oldest first.

    Without complete dates, they have to be in FIFO order already.
    """

    if trades["date"].isna().any():
        return trades

    return trades.sort_values(
        "date",
        kind="stable",
        ignore_index=True
    )


def load_trades(file) -> pd.DataFrame:
    """
    Load the purchases, mergers and sales of all funds from the CSV.

    Raises a ValueError if there are none.
    """

    trades = filter_buys_and_sells(load_transactions(file))

    # This is also true for an empty table.
    if trades["symbol"].isna().all():
        raise ValueError(
            "In der Datei stehen keine Käufe oder Verkäufe mit ISIN."
        )

    return sort_by_date(trades)


def is_purchase(df: pd.DataFrame) -> pd.Series:
    """
    Mark the transactions that add shares to the position.

    If a fund is merged into another one, the MERGER of the old fund
    has negative shares and ends the position like a sale.
    """

    return df["type"].isin(["BUY", "MERGER"]) & (df["shares"] > 0)


def needs_price_input(df: pd.DataFrame) -> pd.Series:
    """
    Mark the purchases whose price has to be entered by hand.

    The CSV contains no price for a MERGER.
    """

    return is_purchase(df) & (
        (df["type"] == "MERGER") | df["price"].isna()
    )


def describe_lot(lot: pd.Series) -> str:
    """Name a purchase for the user."""

    if pd.isna(lot["date"]):
        return f"{lot['type']} ohne Datum"

    return f"{lot['type']} vom {lot['date']:%d.%m.%Y}"


def check_prices(lots: pd.DataFrame) -> None:
    """
    Raise a ValueError if the price of a purchase is missing.

    Otherwise the missing price would silently lead to a wrong result.
    """

    lots_without_price = lots[lots["price"].isna()]

    if lots_without_price.empty:
        return

    names = ", ".join(
        describe_lot(lot)
        for _, lot in lots_without_price.iterrows()
    )

    raise ValueError(
        f"Es fehlt der Preis für {names}. "
        f"Trag ihn bei den Fondsdaten ein."
    )


def find_first_remaining_buy(df):
    """
    Find the first BUY transaction that still contains shares
    after accounting for all SELL transactions.
    """

    purchases = is_purchase(df)

    total_sold = df.loc[~purchases, "shares"].abs().sum()

    for index, row in df[purchases].iterrows():

        if total_sold >= row["shares"]:
            total_sold -= row["shares"]

        else:
            remaining_shares = row["shares"] - total_sold

            fraction_remaining = (
                remaining_shares / row["shares"]
            )

            fraction_sold = (
                total_sold / row["shares"]
            )

            return (
                index,
                remaining_shares,
                fraction_remaining,
                fraction_sold
            )

    return None, 0.0, 0.0, 0.0


def get_remaining_buys(df):
    """
    Return all BUY transactions that correspond
    to shares currently remaining in the position.
    """

    (
        first_index,
        remaining_shares,
        fraction_remaining,
        fraction_sold
    ) = find_first_remaining_buy(df)

    if first_index is None:
        return pd.DataFrame(
            columns=["date", "type", "shares", "price"]
        )

    remaining_buys = df.loc[
        (df.index >= first_index)
        & is_purchase(df)
    ].copy()

    remaining_buys.loc[
        first_index,
        "shares"
    ] = remaining_shares

    return remaining_buys[["date", "type", "shares", "price"]]


def add_vorabpauschalen(
    remaining_buys: pd.DataFrame,
    vorabpauschale_by_year: Mapping[int, float]
) -> pd.DataFrame:
    """
    Add the Vorabpauschalen that one share of each lot
    has accumulated since its purchase.
    """

    return remaining_buys.assign(
        vorabpauschalen=[
            sum_vorabpauschalen(purchase_date, vorabpauschale_by_year)
            for purchase_date in remaining_buys["date"]
        ]
    )


def calculate_yearly_totals(
    transactions: pd.DataFrame,
    vorabpauschale_by_year: Mapping[int, float]
) -> Dict[int, float]:
    """
    Calculate the total Vorabpauschale of each year
    for the shares held at the end of that year.
    """

    totals: Dict[int, float] = {}

    for year, vorabpauschale in vorabpauschale_by_year.items():

        lots = get_remaining_buys(
            transactions[transactions["date"].dt.year <= year]
        )

        totals[year] = sum(
            shares * vorabpauschale * get_holding_fraction(purchase_date, year)
            for purchase_date, shares in zip(lots["date"], lots["shares"])
        )

    return totals


def calculate_lot_gains(
    lots: pd.DataFrame,
    current_price: float
) -> pd.Series:
    """Return the gain of each lot after deducting its Vorabpauschalen."""

    return lots["shares"] * (
        current_price - lots["price"] - lots["vorabpauschalen"]
    )


def get_most_profitable_lots(
    remaining_buys: pd.DataFrame,
    current_price: float,
    shares_sold_anyway: float = 0.0,
    sale_fee: float = 0.0
) -> pd.DataFrame:
    """
    Return the oldest lots that together lead to the highest gain.

    The newer lots are at a loss in total and would lower it. Lots of
    shares that are sold anyway are always included. The result is empty
    if the gain does not even cover the fee.
    """

    total_gains = calculate_lot_gains(
        remaining_buys,
        current_price
    ).cumsum()

    total_gains = total_gains[
        remaining_buys["shares"].cumsum() >= shares_sold_anyway
    ]

    if not total_gains.max() > sale_fee:
        return remaining_buys.iloc[:0]

    return remaining_buys.loc[:total_gains.idxmax()]


def get_sellable_lots(
    remaining_buys: pd.DataFrame,
    current_price: float,
    sale_fee: float = 0.0
) -> pd.DataFrame:
    """
    Return the lots to sell until the Freistellungsauftrag is used up.

    These are all lots, even if the newest ones are at a loss. Only if
    selling everything leads to no gain at all, the sale ends
    at the highest gain.
    """

    if calculate_lot_gains(remaining_buys, current_price).sum() > sale_fee:
        return remaining_buys

    return get_most_profitable_lots(
        remaining_buys,
        current_price,
        sale_fee=sale_fee
    )


def calculate_position_cost(remaining_buys):
    """Calculate total shares and acquisition cost."""

    check_prices(remaining_buys)

    total_shares = remaining_buys["shares"].sum()

    total_cost = (
        remaining_buys["shares"] *
        remaining_buys["price"]
    ).sum()

    if total_shares == 0:
        return 0.0, 0.0, 0.0

    average_price = total_cost / total_shares

    return total_shares, total_cost, average_price


def get_sold_lots(
    remaining_buys: pd.DataFrame,
    shares_to_sell: float
) -> pd.DataFrame:
    """Return the part of each lot that a sale takes, using FIFO."""

    shares = remaining_buys["shares"]

    shares_in_earlier_lots = shares.cumsum() - shares

    sold_shares = (
        (shares_to_sell - shares_in_earlier_lots)
        .clip(lower=0.0)
        .clip(upper=shares)
    )

    sold_lots = remaining_buys.assign(shares=sold_shares)

    return sold_lots[sold_shares > 0]


def calculate_sale_gain(
    remaining_buys: pd.DataFrame,
    shares_to_sell: float,
    current_price: float,
    sale_fee: float = 0.0
) -> Tuple[float, float, float, float]:
    """
    Calculate the sale value, acquisition cost, deductible Vorabpauschalen
    and gain for selling a given number of shares using FIFO.

    § 20 (4) EStG: the fee of the sale lowers the gain. The Vorabpauschalen
    are not yet deducted from it.
    """

    check_prices(remaining_buys)

    if shares_to_sell <= 0:
        return 0.0, 0.0, 0.0, 0.0

    if shares_to_sell > remaining_buys["shares"].sum() + 1e-9:
        raise ValueError(
            "Laut CSV waren weniger Anteile im Depot, "
            "als verkauft werden sollen."
        )

    sold_lots = get_sold_lots(remaining_buys, shares_to_sell)

    acquisition_cost = (
        sold_lots["shares"] * sold_lots["price"]
    ).sum()

    vorabpauschalen = (
        sold_lots["shares"] * sold_lots["vorabpauschalen"]
    ).sum()

    sale_value = shares_to_sell * current_price

    gain = sale_value - acquisition_cost - sale_fee

    return sale_value, acquisition_cost, vorabpauschalen, gain


def calculate_shares_to_sell_for_freistellungsauftrag(
    remaining_buys: pd.DataFrame,
    current_price: float,
    freistellungsauftrag: float,
    teilfreistellung: float,
    sale_fee: float = 0.0
) -> Tuple[float, float, float, float]:
    """
    Calculate how many shares need to be sold to use
    the given Freistellungsauftrag without exceeding it.
    If all shares are not enough for that, all of them are sold.

    FIFO is used for the acquisition costs. The Vorabpauschalen of
    each lot reduce its gain, the fee reduces the gain of the whole sale.

    Returns the shares, the realized gain after the fee, the deducted
    Vorabpauschalen and the taxable gain.
    """

    check_prices(remaining_buys)

    if freistellungsauftrag <= 0:
        return 0.0, 0.0, 0.0, 0.0

    # Gain needed before the Teilfreistellung and the fee
    required_gain = (
        freistellungsauftrag
        / (1 - teilfreistellung)
        + sale_fee
    )

    remaining_gain = required_gain
    shares_to_sell = 0.0
    acquisition_cost = 0.0
    vorabpauschalen = 0.0

    sellable_lots = get_sellable_lots(
        remaining_buys,
        current_price,
        sale_fee
    )

    if sellable_lots.empty:
        return 0.0, 0.0, 0.0, 0.0

    for _, row in sellable_lots.iterrows():

        # The allowance is used up. The tolerance covers rounding errors,
        # otherwise losing lots that follow would be sold as well.
        if remaining_gain <= 1e-6:
            break

        lot_shares = row["shares"]
        lot_price = row["price"]
        lot_vorabpauschalen = row["vorabpauschalen"]

        gain_per_share = (
            current_price - lot_price - lot_vorabpauschalen
        )

        # Dieses Lot erzeugt keinen positiven Gewinn
        if gain_per_share <= 0:

            shares_to_sell += lot_shares

            acquisition_cost += (
                lot_shares * lot_price
            )

            vorabpauschalen += (
                lot_shares * lot_vorabpauschalen
            )

            remaining_gain -= (
                lot_shares * gain_per_share
            )

            continue

        # Wie viele Anteile aus diesem Lot werden benötigt?
        shares_from_lot = min(
            lot_shares,
            remaining_gain / gain_per_share
        )

        shares_to_sell += shares_from_lot

        acquisition_cost += (
            shares_from_lot * lot_price
        )

        vorabpauschalen += (
            shares_from_lot * lot_vorabpauschalen
        )

        gain_from_lot = (
            shares_from_lot * gain_per_share
        )

        remaining_gain -= gain_from_lot

    sale_value = shares_to_sell * current_price

    realized_gain = (
        sale_value - acquisition_cost - sale_fee
    )

    taxable_gain = calculate_taxable_gain(
        realized_gain,
        vorabpauschalen,
        teilfreistellung
    )

    return (
        shares_to_sell,
        realized_gain,
        vorabpauschalen,
        taxable_gain
    )


def add_taxable_gain(
    sold_lots: pd.DataFrame,
    current_price: float,
    teilfreistellung: float
) -> pd.DataFrame:
    """Add the taxable gain of each sold lot."""

    return sold_lots.assign(
        taxable_gain=[
            calculate_taxable_gain(
                lot["shares"] * (current_price - lot["price"]),
                lot["shares"] * lot["vorabpauschalen"],
                teilfreistellung
            )
            for _, lot in sold_lots.iterrows()
        ]
    )


def calculate_portfolio_rebalancing(
    etf_daten,
    transactions_by_isin: Mapping[str, pd.DataFrame],
    freistellungsauftrag,
    teilfreistellung,
    vorabpauschale_by_isin: Mapping[str, Mapping[int, float]],
    sale_fee: float = 0.0
):
    """
    tax optimized portfolio-rebalancing.

    1. necessary sells.
    2. additional sells to use the FSA.
    3. buy-orders for rebalancing.

    The transactions and the Vorabpauschalen per share and year
    are looked up by ISIN. The fee applies once to every fund sold.
    """

    positionen = []
    verwendete_isins = set()

    # calculate current position

    for etf in etf_daten:

        isin = str(etf["ISIN"]).strip()
        kurs = float(etf["Kurs"])
        zielgewicht = float(etf["Zielgewicht"])

        if not isin:
            continue

        if isin in verwendete_isins:
            raise ValueError(
                f"Die ISIN {isin} wurde mehrfach eingegeben."
            )

        verwendete_isins.add(isin)

        if kurs <= 0:
            raise ValueError(f"Ungültiger Kurs für {isin}")

        remaining_buys = add_vorabpauschalen(
            get_remaining_buys(transactions_by_isin[isin.upper()]),
            vorabpauschale_by_isin.get(isin.upper(), {})
        )

        try:

            (
                anzahl_anteile,
                _,
                _
            ) = calculate_position_cost(
                remaining_buys
            )

        except ValueError as error:
            raise ValueError(f"{isin}: {error}") from error

        aktueller_wert = anzahl_anteile * kurs

        positionen.append({
            "ISIN": isin,
            "Kurs": kurs,
            "Anteile": anzahl_anteile,
            "Aktueller Wert": aktueller_wert,
            "Zielgewicht": zielgewicht,
            "Remaining Buys": remaining_buys
        })

    if not positionen:
        raise ValueError("Keine gültigen ETFs vorhanden.")

    portfolio = pd.DataFrame(positionen)

    # portofolio and target value

    portfolio_wert = portfolio["Aktueller Wert"].sum()

    zielgewicht_summe = portfolio["Zielgewicht"].sum()

    if zielgewicht_summe <= 0:
        raise ValueError("Ungültige Zielgewichtung.")

    if not 0 <= teilfreistellung <= 1:
        raise ValueError("Ungültige Teilfreistellung.")

    portfolio["Zielgewicht normiert"] = (
        portfolio["Zielgewicht"] / zielgewicht_summe
    )

    portfolio["Aktuelles Gewicht"] = (
        portfolio["Aktueller Wert"] / portfolio_wert * 100
        if portfolio_wert > 0
        else 0.0
    )

    portfolio["Zielwert"] = (
        portfolio["Zielgewicht normiert"] * portfolio_wert
    )

    portfolio["Differenz"] = (
        portfolio["Zielwert"] - portfolio["Aktueller Wert"]
    )

    portfolio["Zielanteile"] = (
        portfolio["Zielwert"] / portfolio["Kurs"]
    )

    # sell order

    anzahl = len(portfolio)

    verkaufte_anteile = [0.0] * anzahl
    fsa_nutzung = [0.0] * anzahl

    fsa_rest = max(0.0, float(freistellungsauftrag))

    def berechne_verkauf(index, anteile):

        if anteile <= 0:
            return 0.0, 0.0, 0.0, 0.0

        row = portfolio.iloc[index]

        return calculate_sale_gain(
            row["Remaining Buys"],
            anteile,
            row["Kurs"],
            sale_fee
        )

    def steuerlicher_gewinn(index, anteile):

        if anteile <= 0:
            return 0.0

        _, _, vorabpauschalen, gewinn = berechne_verkauf(
            index,
            anteile
        )

        return max(
            0.0,
            calculate_taxable_gain(
                gewinn,
                vorabpauschalen,
                teilfreistellung
            )
        )

    # necessary sells

    for i, row in portfolio.iterrows():

        aktuelle_anteile = row["Anteile"]
        ziel_anteile = row["Zielanteile"]

        # sell overweighted etfs
        notwendiger_verkauf = max(
            0.0,
            aktuelle_anteile - ziel_anteile
        )

        if notwendiger_verkauf <= 0:
            continue

        verkaufte_anteile[i] = notwendiger_verkauf

        taxable = steuerlicher_gewinn(
            i,
            notwendiger_verkauf
        )

        genutzt = min(
            fsa_rest,
            taxable
        )

        fsa_nutzung[i] += genutzt
        fsa_rest -= genutzt

    # additional sells for FSA

    # Übergewichtete ETFs zuerst berücksichtigen.
    # Danach weitere ETFs mit positiven Gewinnen.

    verkaufsreihenfolge = sorted(
        range(anzahl),
        key=lambda i: (
            portfolio.iloc[i]["Differenz"] >= 0,
            -(
                steuerlicher_gewinn(
                    i,
                    portfolio.iloc[i]["Anteile"]
                ) /
                max(
                    portfolio.iloc[i]["Aktueller Wert"],
                    0.01
                )
            )
        )
    )

    for i in verkaufsreihenfolge:

        if fsa_rest <= 0.01:
            break

        row = portfolio.iloc[i]

        verkaufbare_anteile = get_most_profitable_lots(
            row["Remaining Buys"],
            row["Kurs"],
            verkaufte_anteile[i],
            sale_fee
        )["shares"].sum()

        noch_verfuegbar = (
            verkaufbare_anteile - verkaufte_anteile[i]
        )

        if noch_verfuegbar <= 0:
            continue

        bereits_steuerlich = steuerlicher_gewinn(
            i,
            verkaufte_anteile[i]
        )

        voll_steuerlich = steuerlicher_gewinn(
            i,
            verkaufbare_anteile
        )

        zusaetzlicher_gewinn = max(
            0.0,
            voll_steuerlich - bereits_steuerlich
        )

        if zusaetzlicher_gewinn <= 0.01:
            continue

        # rest-sell possible?
        if zusaetzlicher_gewinn <= fsa_rest:

            extra_verkauf = noch_verfuegbar

            # The FSA is not used up. So sell all shares, even if the
            # newest lots are at a loss, as long as that adds a gain.
            if (
                steuerlicher_gewinn(i, row["Anteile"])
                > bereits_steuerlich
            ):
                extra_verkauf = row["Anteile"] - verkaufte_anteile[i]

        else:

            # binary search for max sell for FSA

            low = 0.0
            high = noch_verfuegbar

            for _ in range(60):

                mitte = (low + high) / 2

                gesamter_verkauf = (
                    verkaufte_anteile[i] + mitte
                )

                neuer_gewinn = steuerlicher_gewinn(
                    i,
                    gesamter_verkauf
                )

                differenz_gewinn = max(
                    0.0,
                    neuer_gewinn - bereits_steuerlich
                )

                if differenz_gewinn <= fsa_rest:
                    low = mitte
                else:
                    high = mitte

            extra_verkauf = low

        if extra_verkauf <= 0:
            continue

        verkaufte_anteile[i] += extra_verkauf

        neuer_steuerlicher_gewinn = steuerlicher_gewinn(
            i,
            verkaufte_anteile[i]
        )

        zusätzlicher_fsa_bedarf = max(
            0.0,
            neuer_steuerlicher_gewinn - bereits_steuerlich
        )

        genutzt = min(
            fsa_rest,
            zusätzlicher_fsa_bedarf
        )

        fsa_nutzung[i] += genutzt
        fsa_rest -= genutzt

    # calculate buys

    ergebnisse = []

    for i, row in portfolio.iterrows():

        kurs = row["Kurs"]

        aktuelle_anteile = row["Anteile"]

        ziel_anteile = row["Zielanteile"]

        shares_to_sell = verkaufte_anteile[i]

        verbleibende_anteile = (
            aktuelle_anteile - shares_to_sell
        )

        shares_to_buy = max(
            0.0,
            ziel_anteile - verbleibende_anteile
        )

        (
            sale_value,
            acquisition_cost,
            vorabpauschalen,
            realized_gain
        ) = berechne_verkauf(
            i,
            shares_to_sell
        )

        taxable_gain = calculate_taxable_gain(
            realized_gain,
            vorabpauschalen,
            teilfreistellung
        )

        if shares_to_sell > 0 and shares_to_buy > 0:
            handlung = "Verkaufen und Kaufen"

        elif shares_to_sell > 0:
            handlung = "Verkaufen"

        elif shares_to_buy > 0:
            handlung = "Kaufen"

        else:
            handlung = "Keine Änderung"

        ergebnisse.append({

            "ISIN": row["ISIN"],

            "Aktueller Wert": row["Aktueller Wert"],

            "Aktuelles Gewicht (%)": row["Aktuelles Gewicht"],

            "Zielgewicht (%)": (
                row["Zielgewicht normiert"] * 100
            ),

            "Zielwert": row["Zielwert"],

            "Handlung": handlung,

            "Anteile verkaufen": shares_to_sell,

            "Anteile kaufen": shares_to_buy,

            "Verkaufswert": sale_value,

            "Anschaffungskosten": acquisition_cost,

            "Realisierter Gewinn": realized_gain,

            "Vorabpauschalen": vorabpauschalen,

            "Steuerlicher Gewinn": taxable_gain,

            "Freistellungsauftrag genutzt": fsa_nutzung[i]

        })

    ergebnis_df = pd.DataFrame(ergebnisse)

    kaufvolumen = (
        ergebnis_df["Anteile kaufen"] *
        portfolio["Kurs"].reset_index(drop=True)
    ).sum()

    verkaufsvolumen = ergebnis_df["Verkaufswert"].sum()

    realisierter_gewinn = (
        ergebnis_df["Realisierter Gewinn"].sum()
    )

    steuerlicher_gewinn = (
        ergebnis_df["Steuerlicher Gewinn"]
        .clip(lower=0)
        .sum()
    )

    fsa_genutzt = (
        ergebnis_df["Freistellungsauftrag genutzt"].sum()
    )

    return (
        ergebnis_df,
        portfolio_wert,
        kaufvolumen,
        verkaufsvolumen,
        realisierter_gewinn,
        steuerlicher_gewinn,
        fsa_genutzt,
        fsa_rest
    )


# ============================================================
# STREAMLIT GUI
# ============================================================

# Smaller remaining positions only come from rounding errors.
MIN_SHARES = 1e-6

# Shows as many decimals as the user entered.
PRICE_FORMAT = "%.8g"

AMOUNT_FORMAT = "%.2f"

# Newer Streamlit versions fill the page with a table on their own
# and warn about the argument that older ones need for it.
TABLES_FILL_PAGE = (
    signature(st.dataframe).parameters["width"].default == "stretch"
)

# The keys are part of exported files, so they must not change.
TEILFREISTELLUNGEN: Dict[str, float] = {
    "Aktienfonds ≥ 51%": 0.3,
    "Mischfonds (Aktienquote ≥ 25%)": 0.15,
    "Sonstige (Aktienquote < 25%)": 0.0
}

TYPE_NAMES: Dict[str, str] = {
    "BUY": "Kauf",
    "SELL": "Verkauf"
}

SALE_PAGE = "Verkauf eines Fonds"
REBALANCING_PAGE = "Rebalancing"
JANUARY_PAGE = "Vorabpauschale im Januar"

# The pages with a short note on what they are for.
PAGES: Dict[str, str] = {
    SALE_PAGE: "Freistellungsauftrag ausnutzen",
    REBALANCING_PAGE: "Mehrere ETFs auf Zielgewichte bringen",
    JANUARY_PAGE: "Was bleibt vom neuen Freistellungsauftrag?"
}

# An export of this app with invented funds. Their prices end with 2026,
# so the example always takes place in December of that year.
EXAMPLE_FILE = Path(__file__).with_name("testdata.json")
EXAMPLE_DATE = date(2026, 12, 15)

# The app also works without this style, it only looks less tidy then.
STYLE = """
<style>
.block-container {
    max-width: 75rem;
    padding-top: 2.5rem;
}
/* Smaller numbers and wrapped labels, so that nothing is cut off. */
[data-testid="stMetricValue"] {
    font-size: 1.6rem;
}
[data-testid="stMetricLabel"] * {
    white-space: normal !important;
}
.main-number strong {
    display: block;
    font-size: 2.75rem;
    line-height: 1.3;
}
/* The steps of the calculation: full width, lines only between the rows. */
[data-testid="stMarkdownContainer"] table {
    border-style: hidden;
    font-size: 0.9rem;
    width: 100%;
}
[data-testid="stMarkdownContainer"] :is(th, td) {
    border-width: 1px 0;
    padding: 0.33rem 0;
}
</style>
"""


class EtfInput(TypedDict):
    """One row of the rebalancing inputs."""

    ISIN: str
    Kurs: float
    Zielgewicht: float


@dataclass(frozen=True)
class Settings:
    """Inputs that apply to the sale of every fund."""

    teilfreistellung: float
    sale_fee: float
    sale_year: int


@dataclass(frozen=True)
class Fund:
    """The transactions of a fund including all prices entered by hand."""

    isin: str
    transactions: pd.DataFrame
    vorabpauschale_by_year: Dict[int, float]
    missing_years: List[int]


# ------------------------------------------------------------
# NUMBERS AND TABLES
# ------------------------------------------------------------

def format_number(value: float, decimals: int = 2) -> str:
    """Write a number the German way, for example 1.234,56."""

    # Adding zero turns a rounded -0.0 into 0.0.
    text = f"{round(value, decimals) + 0.0:,.{decimals}f}"

    return text.translate(str.maketrans(",.", ".,"))


def format_nonzero(value: float, decimals: int = 2) -> str:
    """Like format_number, but with a dash instead of zero."""

    return "–" if value == 0 else format_number(value, decimals)


def format_shares(shares: float) -> str:
    """Write a number of shares with all decimals the broker uses."""

    return format_number(shares, 6)


def format_euro(amount: float, decimals: int = 2) -> str:
    """Write an amount in euros."""

    return f"{format_number(amount, decimals)}\u00a0€"


def format_percent(fraction: float, decimals: int = 0) -> str:
    """Write a fraction of one as a percentage."""

    return f"{format_number(fraction * 100, decimals)}\u00a0%"


def join_words(words: Sequence[str]) -> str:
    """Join words to a list, for example "2023, 2024 und 2025"."""

    if len(words) < 2:
        return "".join(words)

    return f"{', '.join(words[:-1])} und {words[-1]}"


def show_metrics(values: Mapping[str, str], columns: int) -> None:
    """
    Show labelled values in rows of the given length.

    Labels that need an explanation get an info field.
    """

    items = list(values.items())

    for start in range(0, len(items), columns):

        row = items[start:start + columns]

        for column, (label, value) in zip(st.columns(columns), row):
            column.metric(label, value, help=RESULT_HELP.get(label))


def show_main_number(label: str, value: str, note: str) -> None:
    """Show the most important number of the page."""

    st.markdown(
        f'<p class="main-number">{label}<strong>{value}</strong>{note}</p>',
        unsafe_allow_html=True
    )


def show_steps(steps: Mapping[str, float], totals: Sequence[str]) -> None:
    """Show a calculation step by step, with the totals in bold."""

    rows = [
        f"| **{label}** | **{format_euro(amount)}** |"
        if label in totals
        else f"| {label} | {format_euro(amount)} |"
        for label, amount in steps.items()
    ]

    st.markdown(
        "\n".join(["| Rechenweg | Betrag |", "|:---|---:|", *rows])
    )


def show_table(
    table: pd.DataFrame,
    decimals: Mapping[str, int],
    dash_columns: Sequence[str] = ()
) -> None:
    """
    Show a table with German dates and numbers.

    The decimal places are given by column name. In the dash columns,
    a dash replaces zeros and missing values, so that the others stand out.
    """

    table = table.fillna(dict.fromkeys(dash_columns, 0.0))

    styler = table.style.format(
        "{:%d.%m.%Y}",
        subset=table.select_dtypes("datetime").columns,
        na_rep=""
    )

    for column, places in decimals.items():

        format_value = (
            format_nonzero if column in dash_columns else format_number
        )

        styler = styler.format(
            partial(format_value, decimals=places),
            subset=[column],
            na_rep=""
        )

    if TABLES_FILL_PAGE:
        st.dataframe(styler, hide_index=True)
        return

    st.dataframe(styler, hide_index=True, use_container_width=True)


# ------------------------------------------------------------
# REMEMBERED INPUTS
# ------------------------------------------------------------

def get_remembered_inputs() -> Dict[str, InputValue]:
    """Return the last value of every input by key, also of hidden ones."""

    return st.session_state.setdefault("remembered_inputs", {})


def remember_inputs() -> None:
    """
    Keep the current values of all inputs.

    Streamlit forgets inputs that are not shown, for example the
    prices of a fund after switching to another one.
    """

    remembered = get_remembered_inputs()

    for key in remembered:

        if key in st.session_state:
            remembered[key] = st.session_state[key]


def replace_inputs(inputs: Dict[str, InputValue]) -> None:
    """Forget all current inputs and continue with the given ones."""

    for key in get_remembered_inputs():
        st.session_state.pop(key, None)

    # The page is no input, it follows from the new ones.
    st.session_state.pop("page", None)

    st.session_state["remembered_inputs"] = inputs


def prepare_input(key: str, default: InputValue) -> str:
    """
    Set the value of an input before it is shown and return its key.

    An empty input falls back to its default.
    """

    remembered = get_remembered_inputs()

    if st.session_state.get(key) is None:

        value = remembered.get(key)

        st.session_state[key] = default if value is None else value

    remembered[key] = st.session_state[key]

    return key


def prepare_choice(key: str, options: Sequence[InputValue]) -> str:
    """
    Like prepare_input, for an input with fixed options.

    The first option is the default. It also replaces a remembered value
    that is no longer offered, for example the sale year of an old export.
    """

    remembered = get_remembered_inputs()

    if remembered.get(key) not in options:
        remembered.pop(key, None)
        st.session_state.pop(key, None)

    return prepare_input(key, options[0])


def optional_number_input(
    label: str,
    key: str,
    default: Optional[float] = None,
    min_value: Optional[float] = None,
    number_format: str = PRICE_FORMAT,
    help_text: Optional[str] = None
) -> Optional[float]:
    """Number input that may be empty, which is returned as None."""

    return st.number_input(
        label,
        min_value=min_value,
        value=None,
        step=0.01,
        format=number_format,
        key=prepare_input(key, default),
        help=help_text
    )


# ------------------------------------------------------------
# DATA
# ------------------------------------------------------------

def load_file() -> None:
    """
    Load the uploaded file.

    A CSV replaces the transactions, an export of this app
    replaces the inputs as well.
    """

    upload_number = st.session_state["upload_number"]

    file = st.session_state[f"file_{upload_number}"]

    if file is None:
        return

    # A new key empties the upload, so that it is ready for the next file.
    st.session_state["upload_number"] = upload_number + 1

    try:

        if file.name.lower().endswith(".json"):
            import_saved_data(file.getvalue())
        else:
            import_trades(load_trades(file))

    except ValueError as error:
        st.session_state["load_error"] = (
            f"{file.name} lässt sich nicht laden. {error}"
        )
        return

    st.session_state["load_error"] = None
    st.session_state["example_loaded"] = False


def import_trades(trades: pd.DataFrame) -> None:
    """Replace the transactions and keep the inputs, except the example's."""

    if st.session_state.get("example_loaded"):
        replace_inputs({})

    st.session_state["trades"] = trades


def import_saved_data(content: bytes) -> None:
    """Replace all inputs and transactions with those of an export."""

    saved_data = read_export(content)

    replace_inputs(saved_data.inputs)

    trades = saved_data.trades

    # An export without transactions still contains the inputs.
    # The second condition is also true for an empty table.
    st.session_state["trades"] = (
        None
        if trades is None or trades["symbol"].isna().all()
        else sort_by_date(trades)
    )


def load_example() -> None:
    """Fill the app with the invented funds of the example."""

    try:
        import_saved_data(read_example())

    except ValueError as error:
        st.session_state["load_error"] = (
            f"Das Beispiel lässt sich nicht laden. {error}"
        )
        return

    st.session_state["load_error"] = None
    st.session_state["example_loaded"] = True


def read_example() -> bytes:
    """
    Read the file with the example.

    Raises a ValueError if it is missing.
    """

    try:
        return EXAMPLE_FILE.read_bytes()

    except OSError as error:
        raise ValueError(
            f"Die Datei {EXAMPLE_FILE.name} fehlt im Ordner der App."
        ) from error


def close_example() -> None:
    """Remove the example and start with an empty app again."""

    replace_inputs({})

    st.session_state["trades"] = None
    st.session_state["load_error"] = None
    st.session_state["example_loaded"] = False


def get_today() -> date:
    """Return the day on which the calculation takes place."""

    if st.session_state.get("example_loaded"):
        return EXAMPLE_DATE

    return date.today()


def read_trades() -> Optional[pd.DataFrame]:
    """
    Show the upload and what was loaded with it.

    Returns None while there are no transactions.
    """

    upload_number = st.session_state.setdefault("upload_number", 0)

    st.file_uploader(
        "CSV von Trade Republic oder exportierte Daten (JSON)",
        type=["csv", "json"],
        key=f"file_{upload_number}",
        on_change=load_file,
        help=(
            "Die CSV erstellst du in der Trade-Republic-App in deinem Profil "
            "unter „Kontoauszüge“ und „Transaktionsexport“. Nimm alle "
            "Transaktionen, damit kein Kauf fehlt.\n\n"
            "Eine CSV ersetzt nur die Transaktionen, deine Eingaben bleiben "
            "erhalten. Ein Export dieser App ersetzt beides."
        )
    )

    load_error = st.session_state.get("load_error")

    if load_error is not None:
        st.error(load_error)

    trades = st.session_state.get("trades")

    if trades is None:

        if get_remembered_inputs():
            st.info(
                "Deine Eingaben sind geladen, aber die Datei enthält keine "
                "Transaktionen. Lade dafür noch die CSV hoch."
            )

        return None

    st.success(describe_trades(trades))

    return trades


def describe_trades(trades: pd.DataFrame) -> str:
    """Tell how many transactions are loaded and how recent they are."""

    last_date = trades["date"].max()

    if pd.isna(last_date):
        return f"{len(trades)} Transaktionen geladen."

    return (
        f"{len(trades)} Transaktionen geladen, "
        f"die letzte vom {last_date:%d.%m.%Y}."
    )


def show_export(trades: pd.DataFrame) -> None:
    """Offer all inputs and transactions as one file."""

    st.download_button(
        "Alle Daten exportieren",
        data=create_export(
            SavedData(get_remembered_inputs(), trades)
        ),
        file_name=(
            f"freistellungsauftragsrechner_{date.today():%Y-%m-%d}.json"
        ),
        mime="application/json",
        help=(
            "Speichert alle Eingaben und Transaktionen in einer Datei, die "
            "du hier später wieder laden kannst. Kontodaten sind nicht "
            "enthalten."
        )
    )


# ------------------------------------------------------------
# INPUTS
# ------------------------------------------------------------

REMAINING_ALLOWANCE_HELP = (
    f"{FREISTELLUNGSAUFTRAG}\n\n"
    f"Trag hier ein, wie viel davon im Jahr des Verkaufs noch übrig ist. "
    f"Hast du in dem Jahr schon etwas verkauft, steht es auf der letzten "
    f"Abrechnung von Trade Republic unter „Verrechnungstöpfe“ in der Spalte "
    f"„Nachher“. Zinsen, Dividenden und eine Vorabpauschale, die später "
    f"dazukamen, gehen davon noch ab.\n\n"
    f"Hattest du in dem Jahr noch keine Erträge, ist es der volle Betrag, "
    f"den du bei deinem Broker eingetragen hast."
)

CURRENT_PRICE_HELP = (
    "So viel bekommst du beim Verkauf für einen Anteil. Dein Broker zeigt "
    "den Kurs beim Fonds an. Er ändert sich laufend, trag ihn deshalb kurz "
    "vor dem Verkauf ein."
)


def read_settings() -> Settings:
    """Ask for the inputs that rarely change."""

    fund_types = list(TEILFREISTELLUNGEN)

    fund_type = st.selectbox(
        "Teilfreistellung",
        options=fund_types,
        # The full name does not fit into the sidebar.
        format_func=lambda name: (
            f"{format_percent(TEILFREISTELLUNGEN[name])} · {name.split()[0]}"
        ),
        key=prepare_choice("teilfreistellung", fund_types),
        help=(
            f"{TEILFREISTELLUNG}\n\n"
            f"Aktienfonds legen mehr als 50\u00a0% in Aktien an, dazu gehören "
            f"fast alle ETFs auf Aktienindizes wie den MSCI World. Mischfonds "
            f"haben mindestens 25\u00a0% Aktien. Alles andere, zum Beispiel "
            f"ein Anleihen-ETF, zählt als „Sonstige“."
        )
    )

    sale_fee = st.number_input(
        "Gebühr je Verkauf (€)",
        min_value=0.0,
        step=0.01,
        key=prepare_input("sale_fee", 1.0),
        help=(
            "Zieht dein Broker beim Verkauf ab, bei Trade Republic als "
            "„Abwicklungspauschale“. Sie mindert den steuerlichen Gewinn."
        )
    )

    sale_years = [get_today().year, get_today().year + 1]

    sale_year = st.selectbox(
        "Jahr des Verkaufs",
        options=sale_years,
        key=prepare_choice("sale_year", sale_years),
        help=(
            "Das Jahr, in dem du verkaufen willst. Abgezogen werden die "
            "Vorabpauschalen bis zum Vorjahr des Verkaufs. Die für das "
            "Verkaufsjahr selbst fällt bei verkauften Anteilen nicht an."
        )
    )

    return Settings(TEILFREISTELLUNGEN[fund_type], sale_fee, sale_year)


def list_funds(trades: pd.DataFrame) -> pd.DataFrame:
    """
    List all funds by ISIN with their name and remaining shares.

    The most valuable position comes first, measured by the last price
    in the transactions.
    """

    shares = trades["shares"].abs()

    # Transactions without an ISIN belong to no group.
    funds = trades.assign(
        symbol=trades["symbol"].str.upper(),
        shares=shares.where(is_purchase(trades), -shares)
    ).groupby("symbol").agg(
        name=("name", "last"),
        shares=("shares", "sum"),
        price=("price", "last")
    )

    values = funds["shares"] * funds["price"]

    return funds.loc[values.sort_values(ascending=False).index]


def get_fund_name(isin: str, funds: pd.DataFrame) -> str:
    """Return the name of a fund with its ISIN, if the CSV contains one."""

    name = funds["name"].get(isin)

    return isin if pd.isna(name) else f"{name} · {isin}"


def read_isin(funds: pd.DataFrame) -> str:
    """Let the user choose one of the funds."""

    isins = funds.index.tolist()

    return st.selectbox(
        "Fonds",
        options=isins,
        format_func=partial(get_fund_name, funds=funds),
        key=prepare_choice("asset", isins),
        help=(
            "Alle Wertpapiere aus deiner Datei, die größte Position zuerst. "
            "Gedacht ist der Rechner für Fonds und ETFs, nicht für einzelne "
            "Aktien."
        )
    )


def read_freistellungsauftrag() -> Optional[float]:
    """Ask for the allowance that is still available."""

    return optional_number_input(
        "Verbleibender Freistellungsauftrag (€)",
        key="freistellungsauftrag",
        min_value=0.0,
        number_format=AMOUNT_FORMAT,
        help_text=REMAINING_ALLOWANCE_HELP
    )


# ------------------------------------------------------------
# PRICES OF A FUND
# ------------------------------------------------------------

LOT_PRICE_HELP = (
    "Kurs, zu dem dein Broker die Anteile eingebucht hat. Wurde die Fusion "
    "als Verkauf und Neukauf versteuert, ist das meist der Rücknahmepreis "
    "(NAV) vom Tag davor, nicht der Börsenkurs am Tag der Fusion."
)

PRICE_HELP = (
    "Rücknahmepreis (NAV) in Euro. Du findest ihn auf der Webseite des "
    "Fondsanbieters. Bei Fonds in Fremdwährung mit dem EZB-Kurs des Tages "
    "umrechnen."
)

FIRST_PRICE_HELP = (
    f"{PRICE_HELP} Wurde der Fonds erst in diesem Jahr aufgelegt, zum "
    f"Beispiel für eine Fusion, gilt der erste Kurs nach der Auflage."
)


def get_lots_without_price(
    transactions: pd.DataFrame,
    lots: pd.DataFrame
) -> pd.DataFrame:
    """Return those of the given lots that have no price in the CSV."""

    purchases = transactions[needs_price_input(transactions)]

    # The number tells several mergers on the same day apart.
    purchases = purchases.assign(
        number=purchases.groupby("date", dropna=False).cumcount()
    )

    return purchases[purchases.index.isin(lots.index)]


def get_lot_price_key(isin: str, lot: pd.Series) -> str:
    """Return the key of the input for the price of a lot."""

    return f"lot_price_{isin}_{str(lot['date'])[:10]}_{lot['number']}"


def read_lot_price(isin: str, lot: pd.Series) -> float:
    """Ask for the price of one purchase. Return NaN while it is empty."""

    price = optional_number_input(
        f"Preis je Anteil (€): {describe_lot(lot)}, "
        f"{format_shares(lot['shares'])} Anteile",
        key=get_lot_price_key(isin, lot),
        default=lot["price"] if lot["price"] > 0 else None,
        min_value=0.0001,
        help_text=LOT_PRICE_HELP
    )

    return math.nan if price is None else price


def read_lot_prices(
    isin: str,
    transactions: pd.DataFrame,
    lots_without_price: pd.DataFrame
) -> pd.DataFrame:
    """
    Ask for the prices of the given lots
    and return the transactions with the entered prices.
    """

    if lots_without_price.empty:
        return transactions

    st.write(
        "Bei einem MERGER wurde dein Fonds mit einem anderen zusammengelegt. "
        "Die CSV enthält dafür keinen Preis. Trag ihn hier ein, alle "
        "Berechnungen nutzen diesen Wert."
    )

    # As wide as two of the four inputs below.
    column, _ = st.columns(2)

    with column:
        entered_prices = {
            index: read_lot_price(isin, lot)
            for index, lot in lots_without_price.iterrows()
        }

    return transactions.assign(
        price=[
            entered_prices.get(index, price)
            for index, price in transactions["price"].items()
        ]
    )


def get_vorabpauschale_years(lots: pd.DataFrame, sale_year: int) -> List[int]:
    """
    Return the years whose Vorabpauschale applies to the given lots.

    It cannot be calculated if a purchase date is missing.
    """

    purchase_dates = lots["date"]

    if purchase_dates.empty or purchase_dates.isna().any():
        return []

    return get_relevant_years(purchase_dates.min().year, sale_year)


def read_fund_years(
    isin: str,
    years: Sequence[int]
) -> Dict[int, Optional[FundYear]]:
    """Ask for the figures of a fund in every given year."""

    if years:
        st.markdown(
            f"Für die Vorabpauschale braucht die App den ersten und letzten "
            f"Kurs jedes Jahres. Hat dein Fonds Geld an dich ausgeschüttet, "
            f"trag auch das ein. {describe_basiszins(years)}",
            help=VORABPAUSCHALE
        )

    return {
        year: read_fund_year(isin, year)
        for year in years
    }


def describe_basiszins(years: Sequence[int]) -> str:
    """Tell whether the user has to enter the Basiszins of a year."""

    unknown_years = [
        str(year) for year in years if year not in BASISZINS_PERCENT
    ]

    if not unknown_years:
        return "Der Basiszins ist schon ausgefüllt."

    return (
        f"Den Basiszins für {join_words(unknown_years)} kennt die App noch "
        f"nicht. Das Bundesfinanzministerium veröffentlicht ihn im Januar "
        f"desselben Jahres."
    )


def read_fund_year(isin: str, year: int) -> Optional[FundYear]:
    """Show the inputs of one year. Return None while one of them is empty."""

    col1, col2, col3, col4 = st.columns(4, vertical_alignment="bottom")

    with col1:
        first_price = optional_number_input(
            f"Erster Kurs {year} (€)",
            key=f"first_price_{isin}_{year}",
            min_value=0.0001,
            help_text=FIRST_PRICE_HELP
        )

    with col2:
        last_price = optional_number_input(
            f"Letzter Kurs {year} (€)",
            key=f"last_price_{isin}_{year}",
            min_value=0.0001,
            help_text=PRICE_HELP
        )

    with col3:
        distributions = optional_number_input(
            f"Ausschüttungen {year} je Anteil (€)",
            key=f"distributions_{isin}_{year}",
            default=0.0,
            min_value=0.0,
            help_text=(
                "Geld, das dir der Fonds in diesem Jahr je Anteil ausgezahlt "
                "hat. Bei thesaurierenden Fonds 0, sie behalten ihre Erträge "
                "ein. Im Namen steht dann oft „Acc“."
            )
        )

    with col4:
        basiszins_percent = optional_number_input(
            f"Basiszins {year} (%)",
            key=f"basiszins_{isin}_{year}",
            default=BASISZINS_PERCENT.get(year),
            help_text=(
                "Zinssatz, aus dem sich die Vorabpauschale berechnet. Das "
                "Bundesfinanzministerium veröffentlicht ihn jeden Januar."
            )
        )

    if (
        basiszins_percent is None
        or first_price is None
        or last_price is None
        or distributions is None
    ):
        return None

    return FundYear(
        basiszins_percent,
        first_price,
        last_price,
        distributions
    )


def has_missing_figures(isin: str, years: Sequence[int]) -> bool:
    """Tell whether the user still has to enter figures of a given year."""

    remembered = get_remembered_inputs()

    return any(
        remembered.get(f"{name}_{isin}_{year}") is None
        for year in years
        for name in ("first_price", "last_price", "basiszins")
        if name != "basiszins" or year not in BASISZINS_PERCENT
    )


def has_missing_lot_prices(
    isin: str,
    lots_without_price: pd.DataFrame
) -> bool:
    """Tell whether the user still has to enter the price of a lot."""

    remembered = get_remembered_inputs()

    return any(
        remembered.get(get_lot_price_key(isin, lot)) is None
        and pd.isna(lot["price"])
        for _, lot in lots_without_price.iterrows()
    )


def read_fund(
    isin: str,
    transactions: pd.DataFrame,
    sale_year: int,
    title: str = "Fondsdaten"
) -> Fund:
    """
    Ask for the prices of a fund that the CSV does not contain.

    These are the prices of merged shares, and the first and last price
    of every year with a Vorabpauschale.
    """

    lots = get_remaining_buys(transactions)

    lots_without_price = get_lots_without_price(transactions, lots)

    years = get_vorabpauschale_years(lots, sale_year)

    contents = [
        *([] if lots_without_price.empty else ["MERGER-Preis"]),
        *(["Kurse für die Vorabpauschale"] if years else [])
    ]

    if not contents:
        return Fund(isin, transactions, {}, [])

    # Decided once, so that the inputs do not close while the user types.
    expanded = st.session_state.setdefault(
        f"prices_open_{st.session_state['upload_number']}_{isin}_{sale_year}",
        has_missing_figures(isin, years)
        or has_missing_lot_prices(isin, lots_without_price)
    )

    with st.expander(
        f"{title}: {join_words(contents)}",
        expanded=expanded
    ):

        transactions = read_lot_prices(
            isin,
            transactions,
            lots_without_price
        )

        fund_years = read_fund_years(isin, years)

    return Fund(
        isin,
        transactions,
        vorabpauschale_by_year={
            year: calculate_vorabpauschale_per_share(fund_year)
            for year, fund_year in fund_years.items()
            if fund_year is not None
        },
        missing_years=[
            year
            for year, fund_year in fund_years.items()
            if fund_year is None
        ]
    )


def get_lots(fund: Fund) -> pd.DataFrame:
    """Return the remaining lots of a fund with their Vorabpauschalen."""

    return add_vorabpauschalen(
        get_remaining_buys(fund.transactions),
        fund.vorabpauschale_by_year
    )


def show_vorabpauschale_warning(fund: Fund) -> None:
    """Warn if the result lacks a part of the Vorabpauschalen."""

    if fund.missing_years:

        years = join_words([str(year) for year in fund.missing_years])

        st.warning(
            f"Bei {fund.isin} fehlen noch Angaben für {years}. Bis du sie "
            f"bei den Fondsdaten einträgst, rechnet die App dort ohne "
            f"Vorabpauschale."
        )

    if get_remaining_buys(fund.transactions)["date"].isna().any():

        st.warning(
            f"Ohne Kaufdatum lässt sich die Vorabpauschale von {fund.isin} "
            f"nicht berechnen, das Ergebnis berücksichtigt sie deshalb "
            f"nicht. Die CSV braucht dafür eine Spalte date im Format "
            f"JJJJ-MM-TT."
        )


# ------------------------------------------------------------
# SALE OF ONE FUND
# ------------------------------------------------------------

def show_sale_page(trades: pd.DataFrame, settings: Settings) -> None:
    """Show how many shares of one fund use up the Freistellungsauftrag."""

    funds = list_funds(trades)

    col1, col2, col3 = st.columns([5, 3, 4], vertical_alignment="bottom")

    with col1:
        isin = read_isin(funds)

    with col2:
        current_price = optional_number_input(
            "Aktueller Kurs (€)",
            key=f"current_price_{isin}",
            min_value=0.0,
            help_text=CURRENT_PRICE_HELP
        )

    with col3:
        freistellungsauftrag = read_freistellungsauftrag()

    fund = read_fund(
        isin,
        filter_asset(trades, isin),
        settings.sale_year
    )

    lots = get_lots(fund)

    # The container keeps the tabs below at the same place in the page.
    # Otherwise Streamlit switches back to the first tab with every new hint.
    with st.container():
        sold_lots = show_result(
            fund,
            lots,
            current_price,
            freistellungsauftrag,
            settings
        )

    show_details(fund, lots, sold_lots, settings)


def show_result(
    fund: Fund,
    lots: pd.DataFrame,
    current_price: Optional[float],
    freistellungsauftrag: Optional[float],
    settings: Settings
) -> Optional[pd.DataFrame]:
    """
    Show the proposed sale and the gain of the whole position.

    Returns the part of each lot to sell, or None without a proposal.
    """

    if lots["shares"].sum() < MIN_SHARES:
        st.info("Von diesem Fonds hast du laut CSV keine Anteile mehr.")
        return None

    show_missing_inputs(lots, current_price, freistellungsauftrag)

    if not current_price or lots["price"].isna().any():
        return None

    sold_lots = None

    if freistellungsauftrag is not None:
        sold_lots = show_proposal(
            fund,
            lots,
            current_price,
            freistellungsauftrag,
            settings
        )

    show_position(lots, current_price)

    return sold_lots


def show_missing_inputs(
    lots: pd.DataFrame,
    current_price: Optional[float],
    freistellungsauftrag: Optional[float]
) -> None:
    """Name the inputs without which there is no proposal."""

    missing_inputs = [
        f"Preis für {describe_lot(lot)}"
        for _, lot in lots[lots["price"].isna()].iterrows()
    ]

    if not current_price:
        missing_inputs.append("Aktueller Kurs")

    if freistellungsauftrag is None:
        missing_inputs.append("Verbleibender Freistellungsauftrag")

    if not missing_inputs:
        return

    st.info(
        f"Für den Verkaufsvorschlag fehlt noch: {join_words(missing_inputs)}."
    )


def show_proposal(
    fund: Fund,
    lots: pd.DataFrame,
    current_price: float,
    freistellungsauftrag: float,
    settings: Settings
) -> Optional[pd.DataFrame]:
    """
    Show the sale that uses up the Freistellungsauftrag.

    Returns the part of each lot to sell, or None if no sale makes sense.
    """

    st.markdown(
        "#### Verkaufsvorschlag",
        help=(
            f"So viele Anteile kannst du verkaufen, bis dein "
            f"Freistellungsauftrag aufgebraucht ist.\n\n{FIFO}"
        )
    )

    show_vorabpauschale_warning(fund)

    (
        shares_to_sell,
        _,
        _,
        taxable_gain
    ) = calculate_shares_to_sell_for_freistellungsauftrag(
        lots,
        current_price,
        freistellungsauftrag,
        settings.teilfreistellung,
        settings.sale_fee
    )

    if shares_to_sell <= 0:

        st.info(
            "Der Freistellungsauftrag ist schon ausgeschöpft."
            if freistellungsauftrag <= 0
            else "Zu diesem Kurs bringt kein Verkauf einen steuerlichen "
            "Gewinn. Der Freistellungsauftrag lässt sich mit diesem Fonds "
            "deshalb gerade nicht nutzen."
        )

        return None

    total_shares = lots["shares"].sum()

    col1, col2 = st.columns(2)

    with col1, st.container(border=True):

        show_main_number(
            "Anteile zu verkaufen",
            format_shares(shares_to_sell),
            "alle Anteile im Depot"
            if shares_to_sell > total_shares - MIN_SHARES
            else f"von {format_shares(total_shares)} im Depot"
        )

        show_metrics(
            {
                "Verkaufswert": format_euro(shares_to_sell * current_price),
                "Steuerlicher Gewinn": format_euro(taxable_gain)
            },
            columns=2
        )

        st.progress(
            round(min(1.0, taxable_gain / freistellungsauftrag), 2),
            text=(
                f"{format_euro(taxable_gain)} von "
                f"{format_euro(freistellungsauftrag)} "
                f"Freistellungsauftrag genutzt"
            )
        )

        st.caption(
            f"Danach bleiben "
            f"{format_euro(max(0.0, freistellungsauftrag - taxable_gain))} "
            f"übrig."
        )

    with col2, st.container(border=True):
        show_statement(lots, shares_to_sell, current_price, settings)

    show_saved_tax(min(taxable_gain, freistellungsauftrag))

    show_earlier_sales_hint(fund.transactions, settings.sale_year)

    show_losing_lots_hint(lots, shares_to_sell, current_price, settings)

    show_january_hint(fund, settings)

    return add_taxable_gain(
        get_sold_lots(lots, shares_to_sell),
        current_price,
        settings.teilfreistellung
    )


def show_saved_tax(used_allowance: float) -> None:
    """Show the benefit of the proposed sale in euros."""

    st.success(
        f"**Du sparst {format_euro(calculate_tax(used_allowance))} Steuern.** "
        f"So viel würde dein Broker ohne Freistellungsauftrag für diesen "
        f"Verkauf einbehalten. Gerechnet mit {format_percent(TAX_RATE, 3)} "
        f"(Abgeltungsteuer und Solidaritätszuschlag, ohne Kirchensteuer)."
    )


def show_statement(
    lots: pd.DataFrame,
    shares_to_sell: float,
    current_price: float,
    settings: Settings
) -> None:
    """Show the proposed sale step by step, like the broker's statement."""

    (
        sale_value,
        acquisition_cost,
        vorabpauschalen,
        gain
    ) = calculate_sale_gain(
        lots,
        shares_to_sell,
        current_price,
        settings.sale_fee
    )

    teilfreistellung = settings.teilfreistellung

    taxable_gain = calculate_taxable_gain(
        gain,
        vorabpauschalen,
        teilfreistellung
    )

    steps = {
        "Verkaufswert": sale_value,
        "Anschaffungskosten": -acquisition_cost,
        "Gebühr": -settings.sale_fee,
        "Bruttogewinn": gain,
        f"Teilfreistellung ({format_percent(teilfreistellung)})": (
            -gain * teilfreistellung
        ),
        "Abzug der Vorabpauschalen": (
            -vorabpauschalen * (1 - teilfreistellung)
        ),
        "Steuerlicher Gewinn": taxable_gain
    }

    show_steps(steps, totals=("Bruttogewinn", "Steuerlicher Gewinn"))

    st.caption("So liest du den Rechenweg", help=STATEMENT_HELP)


def show_earlier_sales_hint(
    transactions: pd.DataFrame,
    sale_year: int
) -> None:
    """Point out that the proposal comes on top of sales in the same year."""

    sales = transactions[
        (transactions["type"] == "SELL")
        & (transactions["date"].dt.year == sale_year)
    ]

    if sales.empty:
        return

    sale_value = (sales["shares"].abs() * sales["price"]).sum()

    st.info(
        f"Die CSV enthält für {sale_year} schon Verkäufe dieses Fonds über "
        f"{format_euro(sale_value)}. Der Vorschlag kommt dazu. Trag oben "
        f"deshalb den Freistellungsauftrag ein, der danach noch übrig ist."
    )


def show_losing_lots_hint(
    lots: pd.DataFrame,
    shares_to_sell: float,
    current_price: float,
    settings: Settings
) -> None:
    """Point out that a smaller sale would use more of the allowance."""

    most_profitable_lots = get_most_profitable_lots(
        lots,
        current_price,
        sale_fee=settings.sale_fee
    )

    shares = most_profitable_lots["shares"].sum()

    # The tolerance covers rounding errors.
    if shares_to_sell <= shares + MIN_SHARES:
        return

    _, _, vorabpauschalen, gain = calculate_sale_gain(
        most_profitable_lots,
        shares,
        current_price,
        settings.sale_fee
    )

    taxable_gain = calculate_taxable_gain(
        gain,
        vorabpauschalen,
        settings.teilfreistellung
    )

    st.info(
        f"Auch alle Anteile zusammen schöpfen den Freistellungsauftrag "
        f"nicht aus. Deine neuesten Käufe liegen zusammen im Minus und "
        f"senken den steuerlichen Gewinn. Am höchsten wäre er mit "
        f"{format_shares(shares)} Anteilen, nämlich "
        f"{format_euro(taxable_gain)}."
    )


def show_january_hint(fund: Fund, settings: Settings) -> None:
    """
    Point out a Vorabpauschale that is still to be charged.

    The broker charges it in January against the allowance of the sale year.
    """

    next_settlement_year = get_next_settlement_year(get_today())

    if settings.sale_year < next_settlement_year:
        return

    last_year = settings.sale_year - 1

    taxable_total = calculate_yearly_totals(
        fund.transactions,
        fund.vorabpauschale_by_year
    ).get(last_year, 0.0) * (1 - settings.teilfreistellung)

    if taxable_total <= 0:
        return

    page_note = (
        f" Hast du mehrere Fonds, zeigt dir „{JANUARY_PAGE}“ oben die Summe."
    )

    st.info(
        f"Die Vorabpauschale dieses Fonds für {last_year} verbraucht im "
        f"Januar {settings.sale_year} selbst {format_euro(taxable_total)} "
        f"Freistellungsauftrag. Zieh diesen Betrag oben ab, solange dein "
        f"Broker ihn noch nicht verrechnet hat."
        + (page_note if settings.sale_year == next_settlement_year else "")
    )


def show_position(lots: pd.DataFrame, current_price: float) -> None:
    """Show all remaining shares and their gain, without the fee."""

    total_shares, _, average_price = calculate_position_cost(lots)

    (
        total_value,
        acquisition_cost,
        vorabpauschalen,
        gain
    ) = calculate_sale_gain(lots, total_shares, current_price)

    col1, col2 = st.columns([2, 5])

    with col1:

        st.markdown("#### Aktuelle Position")

        with st.container(border=True):
            show_metrics(
                {
                    "Anteile": format_shares(total_shares),
                    "Ø Kaufpreis": format_euro(average_price, 4)
                },
                columns=1
            )

    with col2:

        st.markdown("#### Gesamter aktueller Gewinn")

        with st.container(border=True):
            show_metrics(
                {
                    "Wert aller Anteile (€)": format_euro(total_value),
                    "Anschaffungskosten": format_euro(acquisition_cost),
                    "Gewinn": format_euro(gain),
                    "Vorabpauschalen": format_euro(vorabpauschalen),
                    "Gewinn abzüglich Vorabpauschalen": format_euro(
                        gain - vorabpauschalen
                    )
                },
                columns=3
            )


# ------------------------------------------------------------
# DETAILS OF ONE FUND
# ------------------------------------------------------------

def show_details(
    fund: Fund,
    lots: pd.DataFrame,
    sold_lots: Optional[pd.DataFrame],
    settings: Settings
) -> None:
    """Show the tables behind the result."""

    lots_tab, vorabpauschale_tab, transactions_tab = st.tabs(
        ["Kauf-Lots", "Vorabpauschale", "Transaktionen"]
    )

    with lots_tab:
        show_lots(lots, sold_lots, settings)

    with vorabpauschale_tab:
        show_yearly_totals(fund, settings.teilfreistellung)

    with transactions_tab:
        show_transactions(fund.transactions)


def show_lots(
    lots: pd.DataFrame,
    sold_lots: Optional[pd.DataFrame],
    settings: Settings
) -> None:
    """Show the remaining lots and what the proposed sale takes from them."""

    if lots.empty:
        st.write("Es sind keine Anteile mehr übrig.")
        return

    table = pd.DataFrame({
        "Kaufdatum": lots["date"],
        "Art": lots["type"].replace(TYPE_NAMES),
        "Preis (€)": lots["price"],
        "Vorabpauschalen je Anteil (€)": lots["vorabpauschalen"],
        "Anteile": lots["shares"]
    })

    decimals = {
        "Preis (€)": 4,
        "Vorabpauschalen je Anteil (€)": 4,
        "Anteile": 6
    }

    dash_columns = ["Preis (€)", "Vorabpauschalen je Anteil (€)"]

    if sold_lots is None:
        show_table(table, decimals, dash_columns)
        return

    show_table(
        table.assign(**{
            "Davon verkaufen": sold_lots["shares"],
            "Steuerlicher Gewinn (€)": sold_lots["taxable_gain"]
        }),
        {
            **decimals,
            "Davon verkaufen": 6,
            "Steuerlicher Gewinn (€)": 2
        },
        [*dash_columns, "Davon verkaufen", "Steuerlicher Gewinn (€)"]
    )

    show_lots_note(lots, settings)


def show_lots_note(lots: pd.DataFrame, settings: Settings) -> None:
    """Explain the table of the lots."""

    fee_effect = settings.sale_fee * (1 - settings.teilfreistellung)

    fee_note = (
        f" Die Gebühr gilt für den ganzen Verkauf und ist hier nicht "
        f"aufgeteilt, sie senkt den steuerlichen Gewinn um "
        f"{format_euro(fee_effect)}."
    )

    merger_note = " Den Preis eines MERGER änderst du oben bei den Fondsdaten."

    st.caption(
        "Jede Zeile ist ein Kauf, von dem du noch Anteile hast. Die ältesten "
        "Käufe werden zuerst verkauft (FIFO)."
        + (fee_note if settings.sale_fee > 0 else "")
        + (merger_note if "MERGER" in lots["type"].tolist() else ""),
        help=FIFO
    )


def show_yearly_totals(fund: Fund, teilfreistellung: float) -> None:
    """Show the Vorabpauschale of each year for comparison with the broker."""

    if not fund.vorabpauschale_by_year:
        st.write(
            "Für diese Anteile ist noch keine Vorabpauschale berechnet."
        )
        return

    totals = calculate_yearly_totals(
        fund.transactions,
        fund.vorabpauschale_by_year
    )

    show_table(
        pd.DataFrame({
            "Jahr": [str(year) for year in totals],
            "Vorabpauschale je Anteil (€)": list(
                fund.vorabpauschale_by_year.values()
            ),
            "Gesamte Vorabpauschale (€)": list(totals.values()),
            "Davon steuerpflichtig (€)": [
                total * (1 - teilfreistellung)
                for total in totals.values()
            ]
        }),
        {
            "Vorabpauschale je Anteil (€)": 4,
            "Gesamte Vorabpauschale (€)": 2,
            "Davon steuerpflichtig (€)": 2
        }
    )

    st.caption(
        "Berechnet für alle Anteile, die am jeweiligen Jahresende im Depot "
        "waren. Der steuerpflichtige Teil sollte zur Abrechnung deines "
        "Brokers passen.",
        help=VORABPAUSCHALE
    )


def show_transactions(transactions: pd.DataFrame) -> None:
    """Show the purchases, mergers and sales of a fund."""

    show_table(
        pd.DataFrame({
            "Datum": transactions["date"],
            "Art": transactions["type"].replace(TYPE_NAMES),
            "Anteile": transactions["shares"],
            "Preis (€)": transactions["price"]
        }),
        {
            "Anteile": 6,
            "Preis (€)": 4
        },
        dash_columns=["Preis (€)"]
    )


# ------------------------------------------------------------
# REBALANCING
# ------------------------------------------------------------

ETF_DEFAULTS: List[EtfInput] = [
    {
        "ISIN": "IE0009DRDY20",
        "Kurs": 40.660,
        "Zielgewicht": 70.0
    },
    {
        "ISIN": "LU2300295123",
        "Kurs": 24.270,
        "Zielgewicht": 30.0
    }
]

EMPTY_ETF: EtfInput = {
    "ISIN": "",
    "Kurs": 0.0,
    "Zielgewicht": 0.0
}


def show_rebalancing_page(trades: pd.DataFrame, settings: Settings) -> None:
    """Show how to reach the target weights and use the allowance."""

    owned_funds = list_funds(trades)

    col1, col2 = st.columns(2, vertical_alignment="bottom")

    with col1:
        freistellungsauftrag = read_freistellungsauftrag()

    with col2:
        etf_count = st.number_input(
            "Wie viele ETFs stehen zur Verfügung?",
            min_value=1,
            max_value=20,
            step=1,
            key=prepare_input("anzahl_etfs", 2),
            help="Zähle auch ETFs mit, die du erst noch kaufen willst."
        )

    etfs = [read_etf(number) for number in range(int(etf_count))]

    show_etf_hints(etfs, owned_funds.index.tolist())

    names = {
        etf["ISIN"]: get_fund_name(etf["ISIN"], owned_funds)
        for etf in etfs
        if etf["ISIN"]
    }

    funds = {
        isin: read_fund(
            isin,
            filter_asset(trades, isin),
            settings.sale_year,
            title=f"Fondsdaten {name}"
        )
        for isin, name in names.items()
    }

    if freistellungsauftrag is None:
        st.info(
            "Für das Rebalancing fehlt noch: "
            "Verbleibender Freistellungsauftrag."
        )
        return

    for fund in funds.values():
        show_vorabpauschale_warning(fund)

    try:
        show_rebalancing(
            etfs,
            names,
            funds,
            freistellungsauftrag,
            settings
        )

    except ValueError as error:
        st.warning(str(error))


def read_etf(number: int) -> EtfInput:
    """Ask for one ETF of the portfolio."""

    defaults = (
        ETF_DEFAULTS[number]
        if number < len(ETF_DEFAULTS)
        else EMPTY_ETF
    )

    # The labels of the first row are enough.
    label_visibility: Literal["visible", "collapsed"] = (
        "visible" if number == 0 else "collapsed"
    )

    col1, col2, col3 = st.columns(3)

    with col1:
        isin = st.text_input(
            "ISIN",
            key=prepare_input(f"isin_{number}", defaults["ISIN"]),
            help=(
                "Kennnummer des ETFs mit zwölf Zeichen. Sie steht bei deinem "
                "Broker in den Details des ETFs."
            ),
            label_visibility=label_visibility
        )

    with col2:
        price = st.number_input(
            "Kurs pro Anteil (€)",
            min_value=0.0,
            step=0.01,
            format=PRICE_FORMAT,
            key=prepare_input(f"wert_{number}", defaults["Kurs"]),
            help=CURRENT_PRICE_HELP,
            label_visibility=label_visibility
        )

    with col3:
        target_weight = st.number_input(
            "Zielgewicht (%)",
            min_value=0.0,
            max_value=100.0,
            step=1.0,
            key=prepare_input(f"gewicht_{number}", defaults["Zielgewicht"]),
            help="So viel Prozent deines Geldes sollen in diesem ETF stecken.",
            label_visibility=label_visibility
        )

    return {
        "ISIN": isin.strip().upper(),
        "Kurs": price,
        "Zielgewicht": target_weight
    }


def show_etf_hints(
    etfs: Sequence[EtfInput],
    owned_isins: Sequence[str]
) -> None:
    """Point out ETFs without shares and weights that are not 100 percent."""

    unknown_isins = [
        etf["ISIN"]
        for etf in etfs
        if etf["ISIN"] and etf["ISIN"] not in owned_isins
    ]

    if unknown_isins:
        st.caption(
            f"Nicht in deinen Transaktionen, zählt als 0 Anteile: "
            f"{join_words(unknown_isins)}."
        )

    total_weight = sum(etf["Zielgewicht"] for etf in etfs)

    if total_weight > 0 and not math.isclose(total_weight, 100):
        st.caption(
            f"Die Zielgewichte ergeben zusammen "
            f"{format_number(total_weight)} %. "
            f"Die App rechnet sie auf 100 % um."
        )


def show_rebalancing(
    etfs: Sequence[EtfInput],
    names: Mapping[str, str],
    funds: Mapping[str, Fund],
    freistellungsauftrag: float,
    settings: Settings
) -> None:
    """Show the orders for the target weights and their tax effect."""

    (
        portfolio,
        portfolio_value,
        purchase_volume,
        sale_volume,
        gain,
        taxable_gain,
        used_allowance,
        remaining_allowance
    ) = calculate_portfolio_rebalancing(
        etfs,
        {isin: fund.transactions for isin, fund in funds.items()},
        freistellungsauftrag,
        settings.teilfreistellung,
        {isin: fund.vorabpauschale_by_year for isin, fund in funds.items()},
        settings.sale_fee
    )

    etf_names = portfolio["ISIN"].map(names)

    st.markdown("#### Rebalancing-Empfehlung")

    show_table(
        pd.DataFrame({
            "ETF": etf_names,
            "Handlung": portfolio["Handlung"],
            "Anteile verkaufen": portfolio["Anteile verkaufen"],
            "Anteile kaufen": portfolio["Anteile kaufen"],
            "Verkaufswert (€)": portfolio["Verkaufswert"]
        }),
        {
            "Anteile verkaufen": 6,
            "Anteile kaufen": 6,
            "Verkaufswert (€)": 2
        },
        dash_columns=[
            "Anteile verkaufen",
            "Anteile kaufen",
            "Verkaufswert (€)"
        ]
    )

    with st.container(border=True):

        show_metrics(
            {
                "Verkaufsvolumen": format_euro(sale_volume),
                "Kaufvolumen": format_euro(purchase_volume),
                "Realisierter Gewinn": format_euro(gain),
                "Vorabpauschalen": format_euro(
                    portfolio["Vorabpauschalen"].sum()
                ),
                "Steuerlicher Gewinn": format_euro(taxable_gain),
                "Freistellungsauftrag genutzt": format_euro(used_allowance),
                "Freistellungsauftrag übrig": format_euro(
                    remaining_allowance
                ),
                "Gesparte Steuer": format_euro(calculate_tax(used_allowance))
            },
            columns=4
        )

    st.markdown("#### Portfolio-Allokation")

    show_table(
        pd.DataFrame({
            "ETF": etf_names,
            "Aktueller Wert (€)": portfolio["Aktueller Wert"],
            "Aktuelles Gewicht (%)": portfolio["Aktuelles Gewicht (%)"],
            "Zielgewicht (%)": portfolio["Zielgewicht (%)"],
            "Zielwert (€)": portfolio["Zielwert"]
        }),
        {
            "Aktueller Wert (€)": 2,
            "Aktuelles Gewicht (%)": 2,
            "Zielgewicht (%)": 2,
            "Zielwert (€)": 2
        }
    )

    st.caption(f"Gesamtwert des Portfolios: {format_euro(portfolio_value)}")


# ------------------------------------------------------------
# VORABPAUSCHALE IN JANUARY
# ------------------------------------------------------------

NEW_ALLOWANCE_HELP = (
    f"{FREISTELLUNGSAUFTRAG}\n\n"
    f"Trag hier den Betrag ein, der bei deinem Broker im neuen Jahr gilt. "
    f"Hast du mehrere Banken oder Broker, teilst du die 1.000\u00a0€ unter "
    f"ihnen auf."
)


def show_january_page(trades: pd.DataFrame, settings: Settings) -> None:
    """
    Show how much of the new Freistellungsauftrag the Vorabpauschale uses.

    The broker charges it in January, for all shares that were held
    at the end of the year before.
    """

    january_year = get_next_settlement_year(get_today())
    year = january_year - 1

    st.markdown(
        f"Im Januar {january_year} rechnet dein Broker die Vorabpauschale "
        f"für {year} ab. Sie verbraucht einen Teil deines neuen "
        f"Freistellungsauftrags, auch wenn du nichts verkaufst.",
        help=VORABPAUSCHALE
    )

    if trades["date"].isna().any():
        st.warning(
            "Ohne Kaufdatum lässt sich die Vorabpauschale nicht berechnen. "
            "Die CSV braucht dafür eine Spalte date im Format JJJJ-MM-TT."
        )
        return

    funds = list_year_end_funds(trades, year)

    if funds.empty:
        st.info(f"Laut deiner Datei hast du Ende {year} keine Anteile.")
        return

    # As wide as two of the four inputs below.
    column, _ = st.columns(2)

    with column:
        allowance = st.number_input(
            f"Freistellungsauftrag für {january_year} (€)",
            min_value=0.0,
            step=100.0,
            key=prepare_input("new_freistellungsauftrag", SPARER_PAUSCHBETRAG),
            help=NEW_ALLOWANCE_HELP
        )

    show_settlement(
        add_year_end_vorabpauschalen(
            funds,
            trades,
            read_year_end_figures(funds, year),
            year
        ),
        allowance,
        year,
        settings.teilfreistellung
    )


def list_year_end_funds(trades: pd.DataFrame, year: int) -> pd.DataFrame:
    """List the funds with shares left at the end of a year, like list_funds."""

    funds = list_funds(trades[trades["date"].dt.year <= year])

    return funds[funds["shares"] >= MIN_SHARES]


def read_year_end_figures(
    funds: pd.DataFrame,
    year: int
) -> Dict[str, Optional[FundYear]]:
    """Ask for the figures of one year for all given funds."""

    # Decided once, so that the inputs do not close while the user types.
    expanded = st.session_state.setdefault(
        f"january_open_{st.session_state['upload_number']}_{year}",
        any(has_missing_figures(isin, [year]) for isin in funds.index)
    )

    with st.expander(f"Fondsdaten: Kurse {year}", expanded=expanded):

        st.write(
            f"Trag für jeden Fonds den ersten und letzten Kurs {year} ein, "
            f"bei ausschüttenden Fonds auch die Ausschüttungen. "
            f"{describe_basiszins([year])} Steht der letzte Kurs noch nicht "
            f"fest, nimm den aktuellen, dann ist das Ergebnis eine Schätzung. "
            f"Für einzelne Aktien gibt es keine Vorabpauschale, lass sie leer."
        )

        return {
            isin: read_named_fund_year(isin, get_fund_name(isin, funds), year)
            for isin in funds.index
        }


def read_named_fund_year(
    isin: str,
    name: str,
    year: int
) -> Optional[FundYear]:
    """Like read_fund_year, below the name of the fund."""

    st.markdown(f"**{name}**")

    return read_fund_year(isin, year)


def add_year_end_vorabpauschalen(
    funds: pd.DataFrame,
    trades: pd.DataFrame,
    fund_years: Mapping[str, Optional[FundYear]],
    year: int
) -> pd.DataFrame:
    """
    Add the Vorabpauschale of all shares to the list of funds.

    It is missing for a fund without complete figures.
    """

    totals = {
        isin: calculate_yearly_totals(
            filter_asset(trades, isin),
            {year: calculate_vorabpauschale_per_share(fund_year)}
        )[year]
        for isin, fund_year in fund_years.items()
        if fund_year is not None
    }

    return funds.assign(
        name=[get_fund_name(isin, funds) for isin in funds.index],
        vorabpauschale=pd.Series(totals, dtype=float)
    )


def show_settlement(
    funds: pd.DataFrame,
    allowance: float,
    year: int,
    teilfreistellung: float
) -> None:
    """Show the Vorabpauschale of all funds and what it leaves over."""

    missing_funds = funds.loc[funds["vorabpauschale"].isna(), "name"].tolist()

    funds = funds.dropna(subset=["vorabpauschale"])

    if funds.empty:
        st.info(
            "Für das Ergebnis fehlen noch Angaben. Trag bei den Fondsdaten "
            "alle Werte für mindestens einen Fonds ein."
        )
        return

    total = funds["vorabpauschale"].sum()
    taxable = total * (1 - teilfreistellung)
    used_allowance = min(taxable, allowance)
    tax = calculate_tax(taxable - used_allowance)

    st.markdown(f"#### Vorabpauschale im Januar {year + 1}")

    col1, col2 = st.columns(2)

    with col1, st.container(border=True):

        show_main_number(
            "Vom neuen Freistellungsauftrag verbraucht",
            format_euro(used_allowance),
            f"von {format_euro(allowance)}"
        )

        st.progress(
            round(used_allowance / allowance, 2) if allowance > 0 else 0.0
        )

        st.caption(
            f"Für Verkäufe, Zinsen und Dividenden bleiben {year + 1} noch "
            f"{format_euro(allowance - used_allowance)}."
        )

    with col2, st.container(border=True):
        show_steps(
            {
                f"Vorabpauschale {year}": total,
                f"Teilfreistellung ({format_percent(teilfreistellung)})": (
                    -total * teilfreistellung
                ),
                "Steuerpflichtig": taxable,
                "Freistellungsauftrag": -used_allowance,
                "Zu versteuern": taxable - used_allowance,
                f"Steuer ({format_percent(TAX_RATE, 3)})": tax
            },
            totals=("Steuerpflichtig", "Zu versteuern")
        )

    if tax > 0:
        st.warning(
            f"Dein Freistellungsauftrag reicht dafür nicht aus. Dein Broker "
            f"bucht im Januar voraussichtlich {format_euro(tax)} Steuern von "
            f"deinem Konto ab, mit Kirchensteuer etwas mehr."
        )

    if missing_funds:
        st.info(
            f"Nicht enthalten, weil noch Angaben fehlen: "
            f"{join_words(missing_funds)}."
        )

    show_table(
        pd.DataFrame({
            "Fonds": funds["name"],
            "Anteile": funds["shares"],
            "Vorabpauschale (€)": funds["vorabpauschale"],
            "Davon steuerpflichtig (€)": (
                funds["vorabpauschale"] * (1 - teilfreistellung)
            )
        }),
        {
            "Anteile": 6,
            "Vorabpauschale (€)": 2,
            "Davon steuerpflichtig (€)": 2
        }
    )

    st.caption(
        f"Es zählen die Anteile, die laut deiner Datei am 31.12.{year} im "
        f"Depot sind. Für Anteile, die du vorher verkaufst, fällt keine "
        f"Vorabpauschale an. Für alle Fonds gilt die Teilfreistellung, die "
        f"links eingestellt ist."
    )


# ------------------------------------------------------------
# PAGE
# ------------------------------------------------------------

def show_welcome() -> None:
    """Explain the steps and the tax terms while there is no data."""

    with st.container(border=True):

        st.markdown(
            "**So geht es**\n"
            "1. Lade links die Transaktions-CSV von Trade Republic hoch. Du "
            "erstellst sie in der App in deinem Profil unter „Kontoauszüge“ "
            "und „Transaktionsexport“. Hast du deine Daten schon einmal "
            "exportiert, nimm die JSON-Datei.\n"
            "2. Wähle den Fonds und trag den aktuellen Kurs und deinen "
            "verbleibenden Freistellungsauftrag ein.\n"
            "3. Lies ab, wie viele Anteile du verkaufen kannst."
        )

        # The example replaces all inputs. An export without transactions
        # can already have filled some, which must not get lost.
        if not get_remembered_inputs():
            st.write(
                "Noch keine Datei? Das Beispiel zeigt dir den Rechner mit "
                "erfundenen Fonds und Zahlen."
            )
            st.button("Beispiel laden", on_click=load_example)

    st.markdown("#### Kurz erklärt")

    show_explanation("Warum überhaupt verkaufen?", WHY_SELL)

    terms = list(TERMS.items())

    for start in range(0, len(terms), 2):

        row = terms[start:start + 2]

        for column, (term, explanation) in zip(st.columns(2), row):
            with column:
                show_explanation(term, explanation)


def show_explanation(title: str, explanation: str) -> None:
    """Show one of the explanations for beginners."""

    with st.container(border=True):
        st.markdown(f"**{title}**\n\n{explanation}")


def show_example_note() -> None:
    """Tell that the numbers are invented and how to remove them."""

    col1, col2 = st.columns([4, 1], vertical_alignment="center")

    with col1:
        st.info(
            f"Das ist ein Beispiel mit erfundenen Fonds und Zahlen, Stand "
            f"{EXAMPLE_DATE:%d.%m.%Y}. Es verschwindet, sobald du links deine "
            f"eigene Datei lädst."
        )

    with col2:
        st.button("Beispiel schließen", on_click=close_example)


def read_page() -> str:
    """
    Let the user choose one of the pages.

    An exported file only knows whether it is the rebalancing.
    """

    remembered = get_remembered_inputs()

    if "page" not in st.session_state:
        st.session_state["page"] = (
            REBALANCING_PAGE if remembered.get("rebalancing") else SALE_PAGE
        )

    page = st.radio(
        "Berechnung",
        options=list(PAGES),
        captions=list(PAGES.values()),
        key="page",
        horizontal=True,
        label_visibility="collapsed"
    )

    remembered["rebalancing"] = page == REBALANCING_PAGE

    return page


def main() -> None:
    """Show data and settings on the left and the calculation beside them."""

    st.set_page_config(
        page_title="ETF Steuerrechner",
        layout="wide",
        initial_sidebar_state="expanded"
    )

    st.markdown(STYLE, unsafe_allow_html=True)

    remember_inputs()

    with st.sidebar:
        st.header("Daten")
        trades = read_trades()
        export_area = st.container()

    st.title("ETF Steuerrechner")

    st.write(
        "Berechnet, wie viele Anteile du verkaufen kannst, um deinen "
        "Freistellungsauftrag auszunutzen."
    )

    if trades is None:
        show_welcome()
        return

    if st.session_state.get("example_loaded"):
        show_example_note()

    with st.sidebar:
        st.header("Einstellungen")
        settings = read_settings()

    page = read_page()

    if page == REBALANCING_PAGE:
        show_rebalancing_page(trades, settings)
    elif page == JANUARY_PAGE:
        show_january_page(trades, settings)
    else:
        show_sale_page(trades, settings)

    # Last, so that the file contains all inputs of this run.
    with export_area:
        show_export(trades)


if __name__ == "__main__":
    main()
