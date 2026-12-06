"""Inventaire local des decks solo. Usage : python -m hearthforge.solo_audit."""

from collections import Counter

from hearthforge.core.database import Database
from hearthforge.core.solo_readiness import inspect_deck


def build_report(database: Database) -> str:
    decks = database.list_decks()
    catalog = database.all_cards()
    lines = ["Compatibilité des decks solo", ""]
    blocked_decks = 0
    recurring = Counter()
    for deck in decks:
        _, issues, _ = inspect_deck(deck, catalog)
        blocked_decks += bool(issues)
        copies = Counter(deck.card_ids)
        blocked = sum(copies[key] for key in issues)
        lines.append(f"{deck.name} — {blocked}/{len(deck.card_ids)} cartes bloquées")
        for key, issue in issues.items():
            if key == "deck":
                lines.append(f"  {issue}")
                continue
            card = catalog.get(key)
            lines.append(f"  {copies[key]} × {card.name if card else key} [{key}] — {issue}")
            recurring[key] += 1
        lines.append("")
    lines.extend((f"Decks prêts : {len(decks) - blocked_decks}/{len(decks)}", "", "Blocages communs"))
    for key, count in recurring.most_common():
        if count > 1:
            card = catalog.get(key)
            lines.append(f"  {count} decks — {card.name if card else key} [{key}]")
    return "\n".join(lines)


def main() -> None:
    database = Database(readonly=True)
    try:
        print(build_report(database))
    finally:
        database.close()


if __name__ == "__main__":
    main()
