"""
Short explanations for people who are new to the tax rules on funds.

The start page shows the general ones. The info fields of the app repeat
them next to the input or result they belong to.
"""

from typing import Dict


# \u00a0 is a space that keeps a number and its unit on the same line.

WHY_SELL = (
    "Gewinne versteuerst du erst, wenn du verkaufst. Verkaufst du jedes Jahr "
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
    "verkaufst. Die Vorabpauschale ist der Betrag, der dafür als Gewinn "
    "zählt. Dein Broker rechnet sie im Januar für das Vorjahr ab. Beim "
    "Verkauf wird sie vom Gewinn abgezogen, damit du nichts doppelt "
    "versteuerst. Hat der Fonds im Jahr nicht an Wert gewonnen, entfällt sie."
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
    "Verkaufswert": "So viel bringt der Verkauf, bevor die Gebühr abgeht.",
    "Steuerlicher Gewinn": (
        "Der Teil des Gewinns, auf den Steuern anfallen. Teilfreistellung "
        "und Vorabpauschalen sind schon abgezogen. Nur dieser Betrag "
        "verbraucht deinen Freistellungsauftrag."
    ),
    "Gesparte Steuer": (
        "So viel weniger behält dein Broker durch den Freistellungsauftrag "
        "ein. Gerechnet mit 25\u00a0% Abgeltungsteuer und darauf "
        "5,5\u00a0% Solidaritätszuschlag, ohne Kirchensteuer."
    ),
    "Ø Kaufpreis": (
        "Durchschnitt aller Anteile, die du noch hast. Für die Steuer zählt "
        "dagegen der Preis der ältesten Anteile, weil sie zuerst verkauft "
        "werden."
    ),
    "Anschaffungskosten": "So viel hast du für diese Anteile bezahlt.",
    "Vorabpauschalen": (
        "Beträge, die für diese Anteile schon in früheren Jahren als "
        "Gewinn gezählt haben. Sie werden abgezogen, damit du nichts "
        "doppelt versteuerst."
    )
}

# The lines of the calculation beside the proposed sale.
STATEMENT_HELP = (
    "- **Anschaffungskosten:** was du für die verkauften Anteile bezahlt "
    "hast\n"
    "- **Bruttogewinn:** was nach Kaufpreis und Gebühr übrig bleibt\n"
    "- **Teilfreistellung:** der Teil, der bei diesem Fonds steuerfrei ist\n"
    "- **Abzug der Vorabpauschalen:** was in früheren Jahren schon als "
    "Gewinn gezählt hat, gekürzt um die Teilfreistellung\n"
    "- **Steuerlicher Gewinn:** was deinen Freistellungsauftrag verbraucht"
)
