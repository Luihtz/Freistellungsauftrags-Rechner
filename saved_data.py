"""
Export the inputs and transactions of the app to one JSON file
and read them back.
"""

import json
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Union

import pandas as pd


InputValue = Union[str, int, float, bool, None]

FILE_FORMAT = "freistellungsauftragsrechner"

# Version 1 had a single price instead of one per fund, and no fund names.
FILE_VERSION = 2
READABLE_VERSIONS = (1, 2)

REQUIRED_COLUMNS = ["type", "symbol", "shares", "price", "date"]
TRADE_COLUMNS = [*REQUIRED_COLUMNS, "name"]

# Inputs that do not hold a number, by the start of their key.
TEXT_INPUTS = ("asset", "teilfreistellung", "isin_")
CHECKBOX_INPUTS = ("rebalancing",)


@dataclass(frozen=True)
class SavedData:
    """All inputs by key, and the transactions if a CSV was loaded."""

    inputs: Dict[str, InputValue]
    trades: Optional[pd.DataFrame]


def create_export(saved_data: SavedData) -> str:
    """Write the filled inputs and the transactions as JSON."""

    return json.dumps(
        {
            "format": FILE_FORMAT,
            "version": FILE_VERSION,
            "inputs": {
                key: value
                for key, value in saved_data.inputs.items()
                if value is not None
            },
            "transactions": serialize_trades(saved_data.trades)
        },
        indent=2,
        ensure_ascii=False
    )


def serialize_trades(
    trades: Optional[pd.DataFrame]
) -> Optional[List[Dict[str, InputValue]]]:
    """Turn the transactions into JSON rows, with null for missing values."""

    if trades is None:
        return None

    rows = trades[TRADE_COLUMNS].assign(
        date=trades["date"].dt.strftime("%Y-%m-%d")
    )

    return [
        {
            column: None if pd.isna(row[column]) else row[column]
            for column in TRADE_COLUMNS
        }
        for row in rows.to_dict("records")
    ]


def read_export(content: bytes) -> SavedData:
    """
    Read an exported file.

    Raises a ValueError that names the problem if the file is unusable.
    """

    try:
        data: object = json.loads(content.decode("utf-8-sig"))

    except UnicodeDecodeError as error:
        raise ValueError("Die Datei ist keine Textdatei.") from error

    except json.JSONDecodeError as error:
        raise ValueError(
            f"Die Datei ist kein gültiges JSON (Zeile {error.lineno})."
        ) from error

    if not isinstance(data, dict) or data.get("format") != FILE_FORMAT:
        raise ValueError("Die Datei ist kein Export dieser App.")

    if data.get("version") not in READABLE_VERSIONS:
        raise ValueError(
            f"Die Datei hat die Version {data.get('version')}, "
            f"diese App liest nur Versionen bis {FILE_VERSION}."
        )

    return SavedData(
        inputs=assign_price_to_fund(read_inputs(data.get("inputs"))),
        trades=read_trades(data.get("transactions"))
    )


def read_inputs(values: object) -> Dict[str, InputValue]:
    """Check the type of every input."""

    if not isinstance(values, dict):
        raise ValueError("In der Datei fehlen die Eingaben.")

    for key, value in values.items():

        if not has_expected_type(key, value):
            raise ValueError(
                f"In der Datei ist der Wert für {key} ungültig: {value}"
            )

    return values


def assign_price_to_fund(
    inputs: Dict[str, InputValue]
) -> Dict[str, InputValue]:
    """Turn the single price of version 1 into the price of its fund."""

    if "current_price" not in inputs:
        return inputs

    isin = str(inputs.get("asset", "")).strip().upper()

    other_inputs = {
        key: value
        for key, value in inputs.items()
        if key != "current_price"
    }

    return {
        **other_inputs,
        "asset": isin,
        f"current_price_{isin}": inputs["current_price"]
    }


def has_expected_type(key: str, value: object) -> bool:
    """Tell whether a value fits the kind of input its key belongs to."""

    if key.startswith(TEXT_INPUTS):
        return isinstance(value, str)

    if key in CHECKBOX_INPUTS:
        return isinstance(value, bool)

    # A bool also counts as an int in Python.
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def read_trades(rows: object) -> Optional[pd.DataFrame]:
    """Turn the JSON rows back into the transactions table."""

    if rows is None:
        return None

    if not isinstance(rows, list) or not all(
        isinstance(row, dict) and row.keys() >= set(REQUIRED_COLUMNS)
        for row in rows
    ):
        raise ValueError(
            "In der Datei sind die Transaktionen unvollständig."
        )

    trades = pd.DataFrame(rows, columns=TRADE_COLUMNS)

    try:
        return trades.assign(
            date=pd.to_datetime(trades["date"], format="%Y-%m-%d"),
            shares=trades["shares"].astype(float),
            price=trades["price"].astype(float)
        )

    except (TypeError, ValueError) as error:
        raise ValueError(
            "In der Datei ist ein Datum oder eine Zahl "
            "bei den Transaktionen ungültig."
        ) from error
