"""
Short explanations for people who are new to the tax rules on funds.

The start page shows the general ones. The info fields of the app repeat
them next to the input or result they belong to.
"""

from typing import Dict


# \u00a0 is a space that keeps a number and its unit on the same line.

WHY_SELL = (
    "Steuern auf Kursgewinne werden erst bei einem Verkauf berücksichtigt, "
    "abgesehen von der Vorabpauschale. Verkaufst du jedes Jahr "
    "nur so viele Anteile, dass der Gewinn in deinen Freistellungsauftrag "
    "passt, zahlst du darauf keine Steuern. Willst du investiert bleiben, "
    "kaufst du die Anteile danach wieder. Beim nächsten Verkauf zählt dann "
    "der neue, höhere Kaufpreis, und dein Gewinn ist kleiner."
)

FREISTELLUNGSAUFTRAG = (
    "Auf Gewinne, Zinsen und Dividenden zahlst du rund 26\u00a0% Steuern. "
    "Die ersten 1.000\u00a0€ im Jahr bleiben steuerfrei, bei Ehepaaren "
    "zusammen 2.000\u00a0€. Damit dein Broker das berücksichtigt, erteilst "
    "du ihm einen Freistellungsauftrag. Was du bis Silvester nicht nutzt, "
    "verfällt."
)

VORABPAUSCHALE = (
    "Fonds werden meist jedes Jahr ein wenig besteuert, auch wenn du nichts "
    "verkaufst, die sogenannte Vorabpauschale. Die Vorabpauschale geschieht "
    "im Januar des Jahres. Die Grundlage für die Berechnung ist der Kursverlauf "
    "vom Fonds im Vorjahr, war er positiv, so fällt eine Vorabpauschale an "
    "(für 2026 bei Aktienfonds ca. 41\u00a0€ / 10.000\u00a0€ Steuern)."
)

TEILFREISTELLUNG = (
    "Bei vielen Fonds ist ein Teil des Gewinns immer steuerfrei, weil der "
    "Fonds selbst schon Steuern zahlt. Bei Aktienfonds sind es 30\u00a0%, "
    "bei Mischfonds 15\u00a0%. Von 100\u00a0€ Gewinn mit einem Aktien-ETF "
    "versteuerst du also nur 70\u00a0€."
)

FIFO = (
    "Beim Verkauf gelten immer deine ältesten Anteile als zuerst verkauft. "
    "Das nennt man FIFO, kurz für „first in, first out“. Für deinen Gewinn "
    "zählt deshalb, was du damals für genau diese Anteile bezahlt hast, und "
    "nicht dein durchschnittlicher Kaufpreis."
)

# The terms on the start page, in the order of reading.
TERMS: Dict[str, str] = {
    "Freistellungsauftrag": FREISTELLUNGSAUFTRAG,
    "Vorabpauschale": VORABPAUSCHALE,
    "Teilfreistellung": TEILFREISTELLUNG,
    "FIFO": FIFO
}

# Info fields of the results, by the label of the result.
RESULT_HELP: Dict[str, str] = {
    "Verkaufswert": "Gesamtwert des Verkaufs vor Verkaufsgebühren.",
    "Steuerlicher Gewinn": (
        "Der Teil des Gewinns, auf den Steuern anfallen. Teilfreistellung "
        "und Vorabpauschalen sind schon abgezogen. Nur dieser Betrag "
        "verbraucht den Freistellungsauftrag."
    ),
    "Gesparte Steuer": (
        "So viel weniger behält der Broker durch den Freistellungsauftrag "
        "ein. Gerechnet mit 25\u00a0% Abgeltungsteuer und darauf "
        "5,5\u00a0% Solidaritätszuschlag, ohne Kirchensteuer."
    ),
    "Ø Kaufpreis": (
        "Durchschnittlicher Kaufpreis aller Anteile. "
    ),
    "Anschaffungskosten": "Summe der Einkaufspreise der Anteile. ",
    "Vorabpauschalen": (
        "Beträge, die für diese Anteile schon in früheren Jahren als "
        "Gewinn gezählt haben. Sie werden abgezogen, da nicht doppelt besteuert wird. "
    )
}

# The lines of the calculation beside the proposed sale.
STATEMENT_HELP = (
    "- **Anschaffungskosten:** Summe der Einkaufspreise der Anteile\n"
    "- **Bruttogewinn:** Gewinn nach Anschaffungskosten und Gebühren\n"
    "- **Teilfreistellung:** der Teil, der bei diesem Fonds steuerfrei ist\n"
    "- **Abzug der Vorabpauschalen:** Anteile, die in Vorjahren mit der Vorabpauschale "
    "besteuert wurden, werden nicht doppelt besteuert. Er ist gekürzt um die Teilfreistellung\n"
    "- **Steuerlicher Gewinn:** was den Freistellungsauftrag verbraucht"
)
